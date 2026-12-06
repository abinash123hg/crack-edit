"""Motion-compensated frame interpolation for speed ramps (CPU first).

Why this module exists
----------------------
The original ramp chain (``backend/core/speed_ramp.py::apply_speed_ramp``)
temporally retimed first and interpolated second::

    setpts=<curve>  ->  minterpolate=fps=30  ->  tmix

After ``setpts`` the same source frame appears at several output timestamps, so
``minterpolate`` only ever sees identical frame pairs.  It has nothing to
interpolate, slow motion stays stepped, and the following ``tmix`` then smears
those duplicates into a double image.  Interpolation must run **before** the
retime, at a frame rate high enough to cover the slowest keyframe::

    minterpolate(fps=source*N)  ->  setpts=<curve>  ->  motion blur  ->  fps

``N`` comes from the ramp itself (see :func:`interpolation_factor`), so a 0.4x
dip on 30 fps footage is interpolated at 90 fps instead of a hard-coded 30.

Two engines
-----------
* ``minterpolate`` - always available, pure FFmpeg, CPU only.
* RIFE (``rife-ncnn-vulkan`` / Practical-RIFE) - optional external binary. It is
  only used when :func:`detect_rife` finds it *and* the caller explicitly asks
  for ``quality="rife"``. Everything else keeps working without it.

This module never raises for a missing filter: every builder degrades to the
best chain the local FFmpeg supports, and reports what it chose in its info
dict so the render can be audited afterwards.
"""
from __future__ import annotations

import shutil
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from .media import MediaError, require_binary, run

__all__ = [
    "MINTERPOLATE_TIERS",
    "build_flow_speed_chain",
    "build_interpolation_filter",
    "build_rife_command",
    "detect_rife",
    "ffmpeg_has_filter",
    "interpolate_video",
    "interpolation_factor",
    "plan_optical_flow",
    "slowest_speed",
]

#: ``minterpolate`` settings per quality tier.
#:
#: ``blend`` is a cross-fade (cheap, no motion compensation, visible ghosting on
#: fast action). ``mci`` with ``aobmc``/``bidir``/``vsbmc`` is the real
#: motion-compensated path; it is roughly 10-25x slower than ``blend``, which is
#: why it is not the Student default.
MINTERPOLATE_TIERS: dict[str, dict[str, str]] = {
    "fast": {"mi_mode": "blend"},
    "balanced": {"mi_mode": "mci", "mc_mode": "obmc"},
    "best": {
        "mi_mode": "mci",
        "mc_mode": "aobmc",
        "me_mode": "bidir",
        "vsbmc": "1",
    },
    "rife": {"mi_mode": "mci", "mc_mode": "aobmc", "me_mode": "bidir", "vsbmc": "1"},
}

_QUALITY_ALIASES = {
    "auto": "balanced",
    "off": "off",
    "none": "off",
    "false": "off",
    "true": "balanced",
    "high": "best",
    "highest": "best",
    "medium": "balanced",
    "low": "fast",
    "twixtor": "best",
    "rife": "rife",
}


@lru_cache(maxsize=1)
def _filter_list() -> str:
    """``ffmpeg -filters`` output (cached; empty string when ffmpeg is absent)."""
    try:
        ffmpeg = require_binary("ffmpeg")
        proc = subprocess.run(
            [ffmpeg, "-hide_banner", "-filters"],
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (MediaError, OSError, subprocess.SubprocessError):
        return ""
    return (proc.stdout or "") + (proc.stderr or "")


def ffmpeg_has_filter(name: str) -> bool:
    """True when the local FFmpeg build exposes ``name``."""
    target = str(name or "").strip()
    if not target:
        return False
    text = _filter_list()
    if not text:
        return False
    return f" {target} " in text or f"\n {target} " in text


def normalize_quality(quality: str | None) -> str:
    """Map user/plan spellings onto ``off|fast|balanced|best|rife``."""
    key = str(quality or "auto").strip().lower()
    return _QUALITY_ALIASES.get(key, key if key in MINTERPOLATE_TIERS or key == "off" else "balanced")


def slowest_speed(keyframes: Sequence[Mapping[str, Any]] | None) -> float:
    """Smallest speed in a ramp (1.0 when no keyframes are given)."""
    speeds: list[float] = []
    for frame in keyframes or ():
        try:
            value = float(frame.get("speed"))
        except (AttributeError, TypeError, ValueError):
            continue
        if value > 0.0:
            speeds.append(value)
    return min(speeds) if speeds else 1.0


def interpolation_factor(
    keyframes: Sequence[Mapping[str, Any]] | None,
    source_fps: int,
    output_fps: int,
    *,
    max_factor: int = 4,
) -> int:
    """How many interpolated frames per source frame the ramp needs.

    A ramp that dips to ``s`` x plays each source frame for ``1/s`` output
    frames. To avoid repeats we need ``output_fps / (source_fps * s)`` extra
    frames; that ratio is rounded up and clamped to ``max_factor`` because
    ``minterpolate`` cost grows with the target frame rate.
    """
    fps_in = max(1, int(source_fps or output_fps or 30))
    fps_out = max(1, int(output_fps or fps_in))
    slow = max(0.05, min(1.0, slowest_speed(keyframes)))
    needed = int(-(-fps_out // max(1e-9, fps_in * slow)))
    return max(1, min(int(max_factor), needed))


def build_interpolation_filter(
    target_fps: int,
    quality: str = "balanced",
    *,
    scene_change: bool = True,
) -> str:
    """Return a single ``minterpolate`` filter at ``target_fps``.

    ``quality`` is one of ``fast``/``balanced``/``best``. ``scene_change`` adds
    FFmpeg's frame-difference scene cut detection so hard cuts are duplicated
    instead of being warped into a smear (only meaningful for ``mci`` modes).
    """
    tier = normalize_quality(quality)
    if tier in {"off", "rife"}:
        # "rife" also keeps a minterpolate chain: it is the fallback engine when
        # the external binary is missing.
        if tier == "off":
            return ""
        tier = "best"
    args = MINTERPOLATE_TIERS.get(tier, MINTERPOLATE_TIERS["balanced"])
    parts = [f"fps={max(12, int(target_fps))}"]
    parts.extend(f"{key}={value}" for key, value in args.items())
    if scene_change and args.get("mi_mode") == "mci":
        parts.extend(["scd=fdiff", "scd_threshold=5"])
    return "minterpolate=" + ":".join(parts)


def build_flow_speed_chain(
    *,
    expression: str,
    duration_scale: float,
    source_fps: int,
    output_fps: int,
    quality: str = "auto",
    keyframes: Sequence[Mapping[str, Any]] | None = None,
    motion_blur: bool = True,
    shutter_angle: float = 180.0,
    directional: bool = False,
    max_factor: int = 4,
) -> tuple[str, dict[str, Any]]:
    """Build the ordered speed-ramp chain and an audit record of it.

    Returns ``(chain, info)``. ``chain`` is comma-joined and ready to drop into
    an existing filtergraph; ``info`` records which engine/order was used so the
    API response can prove an export really used optical flow.
    """
    from .motion_blur import build_motion_blur

    fps_in = max(1, int(source_fps or output_fps or 30))
    fps_out = max(1, int(output_fps or fps_in))
    tier = normalize_quality(quality)

    info: dict[str, Any] = {
        "quality": tier,
        "source_fps": fps_in,
        "output_fps": fps_out,
        "order": "interpolate-before-retime",
        "factor": 1,
        "interpolated_fps": fps_in,
        "engine": "none",
    }

    parts: list[str] = []
    interp = ""
    if tier != "off" and ffmpeg_has_filter("minterpolate"):
        factor = interpolation_factor(keyframes, fps_in, fps_out, max_factor=max_factor)
        interp = build_interpolation_filter(fps_in * factor, tier)
        if interp:
            parts.append(interp)
            info.update(
                factor=factor,
                interpolated_fps=fps_in * factor,
                engine="minterpolate",
                minterpolate=interp,
            )
    elif tier != "off":
        info["fallback"] = "minterpolate filter unavailable in this FFmpeg build"

    parts.append(f"setpts='{expression}*{float(duration_scale):.12f}/TB'")

    if motion_blur:
        factor = max(1, int(info.get("factor") or 1))
        blur, blur_info = build_motion_blur(
            fps=fps_in * factor,
            output_fps=fps_out,
            shutter_angle=shutter_angle,
            directional=directional,
            # With a ramp factor above 1 the stream already carries `factor`
            # samples per capture frame: the blur integrates those instead of
            # interpolating twice. Without interpolation there is nothing
            # sub-frame to sample and whole-frame weights are the fallback.
            supersample=(
                factor
                if factor > 1
                else (2 if info.get("engine") == "minterpolate" else 1)
            ),
            pre_sampled=factor > 1,
        )
        if blur:
            parts.append(blur)
        info["motion_blur"] = blur_info

    if not parts[-1].endswith(f"fps={fps_out}"):
        parts.append(f"fps={fps_out}")
    return ",".join(parts), info


# ---------------------------------------------------------------------------
# Optional RIFE engine
# ---------------------------------------------------------------------------

_RIFE_BINARIES = ("rife-ncnn-vulkan", "rife-ncnn-vulkan.exe", "rife_ncnn_vulkan")


def detect_rife() -> dict[str, Any]:
    """Locate a RIFE binary and model directory, if the user installed one.

    Overrides: ``CRACK_EDIT_RIFE`` (binary path) and ``CRACK_EDIT_RIFE_MODEL``
    (model directory). Nothing is downloaded automatically - RIFE models are
    large and this project stays offline-first.
    """
    import os

    binary = os.environ.get("CRACK_EDIT_RIFE", "").strip()
    resolved = ""
    if binary and Path(binary).exists():
        resolved = binary
    else:
        for name in _RIFE_BINARIES:
            found = shutil.which(name)
            if found:
                resolved = found
                break
    model = os.environ.get("CRACK_EDIT_RIFE_MODEL", "").strip()
    if model and not Path(model).exists():
        model = ""
    return {
        "available": bool(resolved),
        "binary": resolved,
        "model": model,
        "env_binary": "CRACK_EDIT_RIFE",
        "env_model": "CRACK_EDIT_RIFE_MODEL",
    }


def build_rife_command(
    binary: str,
    frames_in: Path,
    frames_out: Path,
    *,
    model: str = "",
    factor: int = 2,
    gpu: int | None = None,
) -> list[str]:
    """Command line for ``rife-ncnn-vulkan`` frame-sequence interpolation."""
    cmd = [
        str(binary),
        "-i", str(frames_in),
        "-o", str(frames_out),
        "-n", str(max(2, int(factor))),
    ]
    if model:
        cmd.extend(["-m", str(model)])
    if gpu is not None:
        cmd.extend(["-g", str(int(gpu))])
    return cmd


def interpolate_video(
    input_video: str | Path,
    output_video: str | Path,
    *,
    target_fps: int = 60,
    quality: str = "balanced",
    crf: int = 18,
    preset: str = "medium",
    threads: int = 0,
    workdir: str | Path | None = None,
) -> dict[str, Any]:
    """Interpolate a whole clip to ``target_fps`` and re-encode it.

    Uses RIFE only when ``quality="rife"`` and :func:`detect_rife` succeeds;
    otherwise ``minterpolate``. The output is always a real file, and the info
    dict says which engine produced it.
    """
    require_binary("ffmpeg")
    source = Path(input_video)
    destination = Path(output_video)
    if not source.exists():
        raise MediaError(f"Input video does not exist: {source}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    tier = normalize_quality(quality)

    if tier == "rife":
        rife = detect_rife()
        if rife["available"]:
            try:
                return _interpolate_with_rife(
                    source, destination, rife=rife, target_fps=target_fps,
                    crf=crf, preset=preset, workdir=workdir,
                )
            except Exception as exc:  # keep the export alive
                tier = "best"
                rife_error = str(exc)[:300]
        else:
            tier = "best"
            rife_error = "rife binary not found (set CRACK_EDIT_RIFE)"
    else:
        rife_error = ""

    chain = build_interpolation_filter(target_fps, tier)
    if not chain:
        raise MediaError("This FFmpeg build has no usable interpolation filter.")
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(source),
        "-vf", f"{chain},format=yuv420p",
        "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
        "-threads", str(threads), "-pix_fmt", "yuv420p",
        "-c:a", "copy", "-movflags", "+faststart", str(destination),
    ]
    run(cmd, timeout=3600)
    if not destination.exists() or destination.stat().st_size == 0:
        raise MediaError("Frame interpolation did not produce an export.")
    return {
        "output": str(destination),
        "target_fps": int(target_fps),
        "engine": "minterpolate",
        "quality": tier,
        "filter": chain,
        "rife_error": rife_error,
    }


def _interpolate_with_rife(
    source: Path,
    destination: Path,
    *,
    rife: Mapping[str, Any],
    target_fps: int,
    crf: int,
    preset: str,
    workdir: str | Path | None,
) -> dict[str, Any]:
    """Extract -> RIFE -> re-encode. Returns the same shape as the CPU path."""
    info = _source_info(source)
    factor = max(1, int(-(-int(target_fps) // max(1, int(info["fps"])))))
    base = Path(workdir) if workdir else destination.parent
    frames_in = base / f"{destination.stem}.rife-in"
    frames_out = base / f"{destination.stem}.rife-out"
    for folder in (frames_in, frames_out):
        folder.mkdir(parents=True, exist_ok=True)
    try:
        run([
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(source), "-vsync", "0",
            str(frames_in / "%08d.png"),
        ], timeout=3600)
        cmd = build_rife_command(
            str(rife["binary"]), frames_in, frames_out,
            model=str(rife.get("model") or ""), factor=factor,
        )
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=7200)
        if proc.returncode != 0:
            raise MediaError((proc.stderr or "RIFE failed").strip()[-400:])
        out_fps = int(info["fps"]) * factor
        run([
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-framerate", str(out_fps), "-i", str(frames_out / "%08d.png"),
            "-i", str(source),
            "-map", "0:v:0", "-map", "1:a?",
            "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
            "-pix_fmt", "yuv420p", "-c:a", "copy",
            "-movflags", "+faststart", str(destination),
        ], timeout=3600)
    finally:
        shutil.rmtree(frames_in, ignore_errors=True)
        shutil.rmtree(frames_out, ignore_errors=True)
    if not destination.exists() or destination.stat().st_size == 0:
        raise MediaError("RIFE interpolation did not produce an export.")
    return {
        "output": str(destination),
        "target_fps": int(target_fps),
        "engine": "rife",
        "factor": factor,
        "filter": "",
        "rife": {"binary": str(rife["binary"]), "model": str(rife.get("model") or "")},
    }


def _source_info(path: Path) -> dict[str, Any]:
    from .media import probe

    info = probe(path)
    video = next(
        (s for s in info.get("streams", []) if s.get("codec_type") == "video"), {}
    )
    try:
        rate = str(video.get("avg_frame_rate") or "30/1")
        num, _, den = rate.partition("/")
        fps = float(num) / float(den or 1)
    except (TypeError, ValueError, ZeroDivisionError):
        fps = 30.0
    return {"fps": int(round(fps)) or 30, "duration": float(info.get("duration") or 0.0)}


def plan_optical_flow(
    profile: Mapping[str, Any] | None,
    requested: str = "auto",
    *,
    keyframes: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Decide whether optical flow runs, honouring the performance profile.

    ``auto`` keeps interpolation off in Student mode (``minterpolate`` is the
    single most expensive filter in this pipeline) and uses ``balanced``
    elsewhere. An explicit ``best``/``rife`` overrides the profile, because the
    caller asked for quality and cost is then their choice.
    """
    mode = str((profile or {}).get("mode") or "").lower()
    tier = normalize_quality(requested)
    slow = slowest_speed(keyframes)
    if tier != "off" and tier == "auto":
        tier = "off" if mode == "student" else "balanced"
    decision: dict[str, Any] = {
        "requested": requested,
        "quality": tier,
        "enabled": tier != "off",
        "profile_mode": mode or "unknown",
        "slowest_speed": round(slow, 3),
    }
    if tier != "off" and mode == "student" and normalize_quality(requested) in {"auto", "balanced", "fast"}:
        decision.update(quality="off", enabled=False, reason="student profile stays CPU-light")
    return decision
