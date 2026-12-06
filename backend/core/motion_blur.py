"""Shutter-angle motion blur and directional smear (CPU only).

What was wrong before
---------------------
``vfx.motion_blur`` mapped a shutter angle onto a frame count and then mixed
those frames 1:0.35. Two problems:

* A 180 degree shutter on 30 fps is a 1/60 s exposure, i.e. **half** a frame.
  Mixing two whole frames at 1:0.35 is a 3.5x longer exposure (a ~630 degree
  shutter), so fast action ghosted instead of smearing.
* Frame mixing is a box average in time at full frame steps. Real shutter blur
  is an integral over a *fraction* of a frame, which needs temporal
  supersampling, not two full frames.

How this module does it
-----------------------
``build_shutter_blur`` interpolates to ``fps * supersample`` first (cheap
``blend`` mode: sub-frame samples do not need motion compensation to be time
accurate), then averages exactly the samples covered by the shutter interval
with uniform weights (a rectangular exposure), then returns to the target fps::

    minterpolate(fps*2..4) -> tmix(frames=N, weights=1/N ...) -> fps

``build_directional_blur`` uses FFmpeg's ``dblur`` for a true directional kernel.
``dblur`` is a discrete box, so it is applied ``passes`` times at
``radius / passes`` to approximate a smoother directional falloff.

Neither path is a replacement for rendering at a higher frame rate with a real
shutter; both are approximations that stay inside one CPU FFmpeg process.
"""
from __future__ import annotations

from typing import Any

from .filter_utils import FilterError, clamp

__all__ = [
    "build_directional_blur",
    "build_motion_blur",
    "build_shutter_blur",
    "exposure_frames",
    "shutter_weights",
]

MAX_TEMPORAL_SAMPLES = 8


def exposure_plan(shutter_angle: float, supersample: int) -> tuple[int, list[float]]:
    """Frame count and per-sample coverage for a rectangular shutter.

    The exposure length in *sample intervals* is ``L = angle/360 * supersample``.
    A sample ``i`` covers the interval ``[i, i+1)``, so its weight is how much of
    that interval falls inside ``[0, L)``. Normalising those weights gives a
    true box integral over the shutter window instead of an integer frame count
    rounded to the nearest whole frame.

    This is what makes a 180 degree request actually measure 180 degrees: at
    ``supersample=3`` the window is 1.5 intervals, so the newest sample gets
    weight 1.0 and the next 0.5 - not "three equal frames" (which would be a
    240 degree exposure).
    """
    angle = clamp(shutter_angle, 1.0, 360.0, "shutter_angle")
    samples = max(1, int(supersample))
    length = angle / 360.0 * samples
    frames = max(2, min(MAX_TEMPORAL_SAMPLES, int(length) + 2 if length > int(length) else int(length) + 1))
    weights: list[float] = []
    for index in range(frames):
        overlap = max(0.0, min(float(index + 1), length) - float(index))
        weights.append(overlap)
    while len(weights) > 2 and weights[-1] <= 1e-9:
        weights.pop()
    total = sum(weights) or 1.0
    return len(weights), [w / total for w in weights]


def exposure_frames(shutter_angle: float, supersample: int) -> int:
    """Number of temporal samples the exposure window touches."""
    return exposure_plan(shutter_angle, supersample)[0]


def shutter_weights(frames: int) -> str:
    """Uniform weights for the legacy explicit ``frames`` override."""
    count = max(1, int(frames))
    weight = 1.0 / count
    return " ".join(f"{weight:.4f}" for _ in range(count))


def _weight_string(weights: list[float]) -> str:
    return " ".join(f"{max(0.0, w):.4f}" for w in weights)


def build_shutter_blur(
    *,
    fps: int = 30,
    shutter_angle: float = 180.0,
    supersample: int = 4,
    output_fps: int | None = None,
    quality: str = "fast",
    pre_sampled: bool = False,
) -> tuple[str, dict[str, Any]]:
    """Build a shutter-accurate temporal blur chain plus its audit record.

    ``pre_sampled=True`` means the caller already produced sub-frame samples
    (the speed ramp interpolates to ``capture_fps * factor`` first). In that case
    no second interpolation runs: ``fps`` is the *sample* rate and
    ``supersample`` is how many samples exist per real capture frame, which is
    what makes the equivalent shutter angle honest.
    """
    from .optical_flow import ffmpeg_has_filter

    base = max(12, int(fps))
    target = max(12, int(output_fps or base))
    info: dict[str, Any] = {
        "mode": "shutter",
        "shutter_angle": round(float(shutter_angle), 1),
        "supersample": 1,
        "frames": 0,
        "equivalent_shutter_degrees": 0.0,
    }
    angle = clamp(shutter_angle, 1.0, 360.0, "shutter_angle")

    if pre_sampled and base > target:
        samples = max(1, int(supersample))
        frames, weights = exposure_plan(angle, samples)
        chain = (
            f"tmix=frames={frames}:weights='{_weight_string(weights)}',"
            f"fps={target}"
        )
        info.update(
            supersample=samples,
            frames=frames,
            weights=[round(w, 4) for w in weights],
            sample_fps=base,
            pre_sampled=True,
            equivalent_shutter_degrees=round(angle, 1),
            filter=chain,
        )
        return chain, info

    # A 180 degree shutter needs the exposure (half a frame) to cover more than
    # one sample period, so 2x supersampling cannot blur it at all.
    can_supersample = (
        int(supersample) >= 2
        and ffmpeg_has_filter("minterpolate")
        and ffmpeg_has_filter("tmix")
        and str(quality).lower() != "off"
    )
    if can_supersample:
        samples = max(1, int(supersample))
        frames, weights = exposure_plan(angle, samples)
        mode = "blend" if str(quality).lower() == "fast" else "mci"
        interp = f"minterpolate=fps={base * samples}:mi_mode={mode}"
        if mode == "mci":
            interp += ":mc_mode=aobmc:vsbmc=1"
        chain = (
            f"{interp},tmix=frames={frames}:weights='{_weight_string(weights)}',"
            f"fps={target}"
        )
        info.update(
            supersample=samples,
            frames=frames,
            weights=[round(w, 4) for w in weights],
            sample_fps=base * samples,
            equivalent_shutter_degrees=round(angle, 1),
            filter=chain,
        )
        return chain, info

    # Fallback: no sub-frame sampling available. The exposure is still the right
    # length in time (fractional edge weights), it just cannot show motion that
    # happened inside one captured frame.
    frames, weights = exposure_plan(angle, 1)
    if frames < 2 or weights[-1] <= 1e-6:
        # A shutter shorter than one sample interval cannot be represented with
        # whole frames: the nearest honest average is two frames, i.e. a full
        # frame of exposure. Over-blur is visible; a zero-weight second sample
        # would silently disable the effect while claiming it ran.
        frames, weights = 2, [0.5, 0.5]
    chain = (
        f"tmix=frames={frames}:weights='{_weight_string(weights)}',fps={target}"
    )
    info.update(
        frames=frames,
        weights=[round(w, 4) for w in weights],
        fallback="whole-frame samples only (sub-frame interpolation unavailable)",
        equivalent_shutter_degrees=(
            round((frames - 1) * 360.0, 1) if frames > 0 else 0.0
        ),
        filter=chain,
    )
    return chain, info


def build_directional_blur(
    *,
    angle: float = 0.0,
    radius: float = 8.0,
    passes: int = 2,
) -> tuple[str, dict[str, Any]]:
    """Directional smear with FFmpeg ``dblur`` (0 deg = horizontal, 90 = down)."""
    from .optical_flow import ffmpeg_has_filter

    info: dict[str, Any] = {
        "mode": "directional",
        "angle": round(float(angle), 1),
        "radius": round(float(radius), 2),
        "passes": 0,
    }
    if not ffmpeg_has_filter("dblur"):
        info["fallback"] = "dblur filter unavailable in this FFmpeg build"
        return "", info
    r = clamp(radius, 0.5, 200.0, "radius")
    count = int(clamp(passes, 1, 4, "passes"))
    step = r / count
    chain = ",".join(
        f"dblur=angle={float(angle) % 360:.2f}:radius={step:.2f}:planes=15"
        for _ in range(count)
    )
    info.update(passes=count, filter=chain)
    return chain, info


def build_motion_blur(
    *,
    fps: int = 30,
    output_fps: int | None = None,
    shutter_angle: float = 180.0,
    directional: bool = False,
    angle: float | None = None,
    radius: float | None = None,
    supersample: int = 4,
    quality: str = "fast",
    mode: str | None = None,
    pre_sampled: bool = False,
) -> tuple[str, dict[str, Any]]:
    """Combine shutter and directional blur into one chain.

    ``mode`` may be ``shutter``, ``directional`` or ``combined``. A non-``None``
    ``angle`` implies directional (that is how the VFX planner passes it).
    """
    chosen = str(mode or "").strip().lower()
    if not chosen:
        if directional or angle is not None:
            chosen = "directional" if radius is not None else "combined"
        else:
            chosen = "shutter"
    if chosen not in {"shutter", "directional", "combined", "off"}:
        raise FilterError("motion blur mode must be shutter, directional, combined or off")
    if chosen == "off":
        return "", {"mode": "off"}

    parts: list[str] = []
    info: dict[str, Any] = {"mode": chosen}
    if chosen in {"shutter", "combined"}:
        chain, shutter_info = build_shutter_blur(
            fps=fps,
            shutter_angle=shutter_angle,
            supersample=supersample,
            output_fps=output_fps,
            quality=quality,
            pre_sampled=pre_sampled,
        )
        if chain:
            parts.append(chain)
        info["shutter"] = shutter_info
    if chosen in {"directional", "combined"}:
        chain, dir_info = build_directional_blur(
            angle=0.0 if angle is None else angle,
            radius=12.0 if radius is None else radius,
        )
        if chain:
            parts.append(chain)
        info["directional"] = dir_info
    info["filter"] = ",".join(parts)
    return info["filter"], info
