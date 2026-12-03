"""Time operations: reverse, freeze, ping-pong, hold keyframes, time stretch.

Every function returns a complete FFmpeg ``filter_complex`` string that reads
``[0:v]`` and writes ``[vout]`` unless ``in_label``/``out_label`` are given.
CPU only, no GPU filters.
"""
from __future__ import annotations

from typing import Any, Mapping

from .filter_utils import FilterError, clamp, coerce_params, graph, segment

__all__ = [
    "freeze_frame",
    "hold_keyframe",
    "ping_pong",
    "pixel_motion",
    "time_reverse",
    "time_stretch",
]


def _labels(params: Mapping[str, Any]) -> tuple[str, str]:
    return (
        str(params.get("in_label") or "0:v").strip("[]"),
        str(params.get("out_label") or "vout").strip("[]"),
    )


def time_reverse(params: Mapping[str, Any] | None = None) -> str:
    """Reverse the clip (AE: Time Reverse Layer, Ctrl+Alt+R).

    Params: ``with_audio`` (default False) also reverses ``[0:a]`` into
    ``[aout]`` with ``areverse``.
    """
    p = coerce_params(params)
    in_label, out_label = _labels(p)
    # Trim both streams to the same window first: reversing a video frame range
    # and its audio sample range must start from identical boundaries or the
    # picture drifts against the music by up to a frame.
    duration = p.get("duration")
    trim = [f"trim=start=0:end={float(duration):.3f}"] if duration else []
    parts = [
        segment(in_label, [*trim, "setpts=PTS-STARTPTS", "reverse", "setpts=PTS-STARTPTS"], out_label)
    ]
    if bool(p.get("with_audio", p.get("audio", False))):
        in_audio = str(p.get("in_audio") or "0:a").strip("[]")
        out_audio = str(p.get("out_audio") or "aout").strip("[]")
        a_trim = [f"atrim=start=0:end={float(duration):.3f}"] if duration else []
        parts.append(
            segment(in_audio, [*a_trim, "asetpts=PTS-STARTPTS", "areverse", "asetpts=PTS-STARTPTS"], out_audio)
        )
    return graph(*parts)


def freeze_frame(params: Mapping[str, Any] | None = None) -> str:
    """Hold the frame at ``at_time`` for ``duration`` seconds (Freeze Frame).

    Params: ``at_time`` (s), ``duration`` (s, default 0.5), ``duration_total``
    (source length, optional).
    """
    p = coerce_params(params)
    in_label, out_label = _labels(p)
    at_time = clamp(p.get("at_time", p.get("at")), 0.0, 600.0, "at_time", default=0.0)
    hold = clamp(p.get("duration", 0.5), 0.04, 5.0, "duration")
    if at_time <= 0.0:
        raise FilterError("freeze_frame needs at_time greater than zero.")
    return graph(
        f"[{in_label}]split=2[ff_before][ff_after]",
        segment(
            "ff_before",
            [f"trim=start=0:end={at_time:.3f}", "setpts=PTS-STARTPTS"],
            "ff_head",
        ),
        segment(
            "ff_after",
            [
                f"trim=start={at_time:.3f}",
                "setpts=PTS-STARTPTS",
                f"tpad=start_mode=clone:start_duration={hold:.3f}",
            ],
            "ff_tail",
        ),
        f"[ff_head][ff_tail]concat=n=2:v=1:a=0,setsar=1[{out_label}]",
    )


def ping_pong(params: Mapping[str, Any] | None = None) -> str:
    """Play forward then backward (AE: loopOut("pingpong")).

    Params: ``drop_last`` (default True) avoids repeating the turnaround frame.
    """
    p = coerce_params(params)
    in_label, out_label = _labels(p)
    drop_last = bool(p.get("drop_last", True))
    reverse_chain = ["reverse"]
    if drop_last:
        reverse_chain = ["trim=start_frame=1", "setpts=PTS-STARTPTS", "reverse"]
    parts = [
        f"[{in_label}]split=2[pp_fwd][pp_rev]",
        segment("pp_rev", reverse_chain, "pp_back"),
        f"[pp_fwd][pp_back]concat=n=2:v=1:a=0,setsar=1[{out_label}]",
    ]
    if bool(p.get("with_audio", p.get("audio", False))):
        in_audio = str(p.get("in_audio") or "0:a").strip("[]")
        out_audio = str(p.get("out_audio") or "aout").strip("[]")
        parts.extend([
            f"[{in_audio}]asplit=2[pp_af][pp_ar]",
            segment("pp_ar", ["areverse", "asetpts=PTS-STARTPTS"], "pp_aback"),
            f"[pp_af][pp_aback]concat=n=2:v=0:a=1[{out_audio}]",
        ])
    return graph(*parts)


def hold_keyframe(params: Mapping[str, Any] | None = None) -> str:
    """Insert held (stepped) frames at ``times`` (AE: Hold Keyframes).

    Params: ``times`` (list of seconds, max 4), ``hold`` (seconds, default
    0.25), ``duration`` (source length, required), ``fps`` (default 30).
    """
    p = coerce_params(params)
    in_label, out_label = _labels(p)
    hold = clamp(p.get("hold", 0.25), 0.04, 3.0, "hold")
    duration = clamp(p.get("duration"), 0.1, 600.0, "duration")
    raw_times = p.get("times") or []
    if not isinstance(raw_times, (list, tuple)):
        raise FilterError("hold_keyframe times must be a list of seconds.")
    times: list[float] = []
    for item in raw_times:
        point = clamp(item, 0.04, duration - 0.04, "times[]")
        if not times or abs(point - times[-1]) > 0.01:
            times.append(point)
    if not times:
        raise FilterError("hold_keyframe needs at least one time.")
    if len(times) > 4:
        raise FilterError("hold_keyframe supports at most 4 hold points.")

    bounds = [0.0] + times + [duration]
    split_labels = "".join(f"[hk_split_{i}]" for i in range(len(bounds) - 1))
    segments = [f"[{in_label}]split={len(bounds) - 1}{split_labels}"]
    for index in range(len(bounds) - 1):
        start, end = bounds[index], bounds[index + 1]
        chain = [
            f"trim=start={start:.3f}:end={end:.3f}",
            "setpts=PTS-STARTPTS",
        ]
        if index > 0:
            chain.append(f"tpad=start_mode=clone:start_duration={hold:.3f}")
        segments.append(segment(f"hk_split_{index}", chain, f"hk_{index}"))
    concat_inputs = "".join(f"[hk_{i}]" for i in range(len(bounds) - 1))
    count = len(bounds) - 1
    segments.append(f"{concat_inputs}concat=n={count}:v=1:a=0,setsar=1[{out_label}]")
    return graph(*segments)


def time_stretch(params: Mapping[str, Any] | None = None) -> str:
    """Stretch or compress time (AE: Time Stretch, 50%=slow, 200%=fast).

    Params: ``factor`` (0.1–8), ``fps`` (optional output fps), ``reverse``
    (optional bool to also reverse the stretched clip).
    """
    p = coerce_params(params)
    in_label, out_label = _labels(p)
    try:
        factor = float(p.get("factor", 1.0))
    except (TypeError, ValueError) as exc:
        raise FilterError("time_stretch factor must be a number.") from exc
    if not (0.1 <= factor <= 8.0):
        raise FilterError("time_stretch factor must be between 0.1 and 8.")
    chain: list[str] = []
    if bool(p.get("reverse", False)):
        chain.append("reverse")
    if abs(factor - 1.0) > 1e-6:
        chain.append(f"setpts=(PTS-STARTPTS)/{factor:.6f}")
    else:
        chain.append("setpts=PTS-STARTPTS")
    fps = p.get("fps")
    if fps:
        chain.append(f"fps={int(clamp(fps, 12, 120, 'fps'))}")
    return segment(in_label, chain, out_label)


def pixel_motion(params: Mapping[str, Any] | None = None) -> str:
    """Optical-flow frame interpolation (AE: Pixel Motion).

    Params: ``target_fps`` (12–120, default 60), ``quality`` (fast/balanced/
    best).  ``best`` uses ``mci`` + ``aobmc`` + scene-change-aware masking.
    """
    p = coerce_params(params)
    in_label, out_label = _labels(p)
    target = int(clamp(p.get("target_fps", 60), 12, 120, "target_fps"))
    quality = str(p.get("quality") or "balanced").lower()
    if quality not in {"fast", "balanced", "best"}:
        raise FilterError("pixel_motion quality must be fast, balanced or best.")
    if quality == "best":
        chain = [
            f"minterpolate=fps={target}:mi_mode=mci:mc_mode=aobmc:vsbmc=1",
            f"fps={target}",
        ]
    elif quality == "balanced":
        chain = [f"minterpolate=fps={target}:mi_mode=mci", f"fps={target}"]
    else:
        chain = [f"minterpolate=fps={target}:mi_mode=blend", f"fps={target}"]
    return segment(in_label, chain, out_label)
