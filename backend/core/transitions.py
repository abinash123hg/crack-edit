"""Cut transitions: whip pan, jump cut, flash frame, J/L cut, zoom punch, shake.

Single-input helpers read ``[0:v]``; two-input helpers read ``[0:v]`` and
``[1:v]``.  All write ``[vout]`` unless ``out_label`` is given.
"""
from __future__ import annotations

from typing import Any, Mapping

from .filter_utils import FilterError, clamp, coerce_params, graph, segment

__all__ = [
    "flash_frame",
    "j_cut",
    "jump_cut",
    "l_cut",
    "radial_wipe",
    "shake",
    "whip_pan",
    "zoom_punch",
    "liquid_smear",
    "spin_90",
    "speed_streak",
]

_WHIP_DIRECTIONS = {
    "left": "slideleft",
    "right": "slideright",
    "up": "slideup",
    "down": "slidedown",
}


def _labels(params: Mapping[str, Any]) -> tuple[str, str]:
    return (
        str(params.get("in_label") or "0:v").strip("[]"),
        str(params.get("out_label") or "vout").strip("[]"),
    )


def whip_pan(params: Mapping[str, Any] | None = None) -> str:
    """Fast horizontal wipe between two clips with a motion smear.

    Params: ``direction`` (left/right/up/down), ``duration`` (0.05–1.0),
    ``offset`` (seconds where clip A ends, required), ``a_label``/``b_label``.
    """
    p = coerce_params(params)
    out_label = str(p.get("out_label") or "vout").strip("[]")
    a_label = str(p.get("a_label") or "0:v").strip("[]")
    b_label = str(p.get("b_label") or "1:v").strip("[]")
    direction = str(p.get("direction") or "left").lower()
    if direction not in _WHIP_DIRECTIONS:
        raise FilterError("whip_pan direction must be left, right, up or down.")
    duration = clamp(p.get("duration", 0.22), 0.05, 1.0, "duration")
    offset = clamp(p.get("offset"), 0.0, 600.0, "offset")
    if offset <= duration:
        raise FilterError("whip_pan offset must be greater than its duration.")
    return graph(
        segment(a_label, ["format=yuv420p", "setsar=1"], "wp_a"),
        segment(
            b_label,
            ["format=yuv420p", "setsar=1", "tblend=all_mode=average"],
            "wp_b",
        ),
        f"[wp_a][wp_b]xfade=transition={_WHIP_DIRECTIONS[direction]}:"
        f"duration={duration:.3f}:offset={offset:.3f},setsar=1[{out_label}]",
    )


def jump_cut(params: Mapping[str, Any] | None = None) -> str:
    """Remove a span of frames from one clip (Jump Cut).

    Params: ``at_time`` (s), ``gap_frames`` (1–90, default 2), ``fps``.
    """
    p = coerce_params(params)
    in_label, out_label = _labels(p)
    at_time = clamp(p.get("at_time", 2.0), 0.0, 600.0, "at_time")
    fps = clamp(p.get("fps", 30), 12, 120, "fps")
    gap = int(clamp(p.get("gap_frames", 2), 1, 90, "gap_frames"))
    first = int(round(at_time * fps))
    last = first + gap - 1
    selector = f"not(between(n,{first},{last}))"
    return segment(
        in_label,
        [f"select='{selector}'", f"setpts=N/{fps:.3f}/TB", f"fps={int(fps)}"],
        out_label,
    )


def flash_frame(params: Mapping[str, Any] | None = None) -> str:
    """Insert a white flash at ``at_time`` (AE: Flash Frame).

    Params: ``at_time``, ``frames`` (1–6), ``fps``, ``width``, ``height``,
    ``color`` (default white).
    """
    p = coerce_params(params)
    in_label, out_label = _labels(p)
    at_time = clamp(p.get("at_time", 2.0), 0.05, 600.0, "at_time")
    fps = int(clamp(p.get("fps", 30), 12, 120, "fps"))
    frames = int(clamp(p.get("frames", 2), 1, 6, "frames"))
    width = int(clamp(p.get("width", 1080), 16, 4320, "width"))
    height = int(clamp(p.get("height", 1920), 16, 7680, "height"))
    color = str(p.get("color") or "white")
    flash_duration = frames / float(fps)
    image_label = p.get("image_label") or p.get("img")
    if image_label:
        flash_source = (
            f"[{str(image_label).strip('[]')}]scale={width}:{height}:"
            "force_original_aspect_ratio=increase,"
            f"crop={width}:{height},setsar=1,format=yuv420p[fl_flash]"
        )
    else:
        flash_source = (
            f"color=c={color}:s={width}x{height}:r={fps}:d={flash_duration:.4f},"
            "format=yuv420p,setsar=1[fl_flash]"
        )
    return graph(
        f"[{in_label}]split=2[fl_a][fl_b]",
        segment(
            "fl_a",
            [f"trim=start=0:end={at_time:.3f}", "setpts=PTS-STARTPTS", "format=yuv420p"],
            "fl_head",
        ),
        segment(
            "fl_b",
            [f"trim=start={at_time:.3f}", "setpts=PTS-STARTPTS", "format=yuv420p"],
            "fl_tail",
        ),
        flash_source,
        "[fl_head][fl_flash][fl_tail]concat=n=3:v=1:a=0,setsar=1["
        f"{out_label}]",
    )


def j_cut(params: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """J-cut: the next clip's audio starts before its video.

    Returns ``{"video": graph, "audio": graph, "overlap": seconds}``.  Params:
    ``duration_a`` (required), ``overlap_ms`` (0–1500), ``a_label``/``b_label``.
    """
    p = coerce_params(params)
    duration_a = clamp(p.get("duration_a"), 0.1, 600.0, "duration_a")
    overlap = clamp(p.get("overlap_ms", 300), 0.0, 1500.0, "overlap_ms") / 1000.0
    if overlap >= duration_a:
        raise FilterError("j_cut overlap must be shorter than clip A.")
    a_label = str(p.get("a_label") or "0:v").strip("[]")
    b_label = str(p.get("b_label") or "1:v").strip("[]")
    delay_ms = int(round((duration_a - overlap) * 1000))
    video = graph(
        f"[{a_label}][{b_label}]concat=n=2:v=1:a=0,setsar=1[vout]"
    )
    audio = graph(
        "[0:a]asetpts=PTS-STARTPTS[ja]",
        f"[1:a]asetpts=PTS-STARTPTS,adelay={delay_ms}|{delay_ms}[jb]",
        "[ja][jb]amix=inputs=2:duration=longest:dropout_transition=0[aout]",
    )
    return {"video": video, "audio": audio, "overlap": overlap}


def l_cut(params: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """L-cut: the previous clip's audio continues past its video.

    Returns ``{"video": graph, "audio": graph, "overlap": seconds}``.  Params:
    ``duration_a`` (required), ``duration_b`` (required), ``overlap_ms``.
    """
    p = coerce_params(params)
    duration_a = clamp(p.get("duration_a"), 0.1, 600.0, "duration_a")
    duration_b = clamp(p.get("duration_b"), 0.1, 600.0, "duration_b")
    overlap = clamp(p.get("overlap_ms", 300), 0.0, 1500.0, "overlap_ms") / 1000.0
    if overlap >= duration_b:
        raise FilterError("l_cut overlap must be shorter than clip B.")
    a_label = str(p.get("a_label") or "0:v").strip("[]")
    b_label = str(p.get("b_label") or "1:v").strip("[]")
    delay_ms = int(round(duration_a * 1000))
    video = graph(
        f"[{a_label}][{b_label}]concat=n=2:v=1:a=0,setsar=1[vout]"
    )
    audio = graph(
        f"[0:a]atrim=start=0:end={duration_a + overlap:.3f},asetpts=PTS-STARTPTS[la]",
        f"[1:a]asetpts=PTS-STARTPTS,adelay={delay_ms}|{delay_ms}[lb]",
        "[la][lb]amix=inputs=2:duration=longest:dropout_transition=0[aout]",
    )
    return {"video": video, "audio": audio, "overlap": overlap}


def radial_wipe(params: Mapping[str, Any] | None = None) -> str:
    """Circulariris reveal between two clips (AE: Radial Wipe).

    Params: ``mode`` (open/close), ``duration`` (0.05–1.5), ``offset``
    (seconds where clip A ends, required), ``a_label``/``b_label``.
    """
    p = coerce_params(params)
    out_label = str(p.get("out_label") or "vout").strip("[]")
    a_label = str(p.get("a_label") or "0:v").strip("[]")
    b_label = str(p.get("b_label") or "1:v").strip("[]")
    mode = str(p.get("mode") or "open").lower()
    if mode not in {"open", "close"}:
        raise FilterError("radial_wipe mode must be open or close.")
    duration = clamp(p.get("duration", 0.4), 0.05, 1.5, "duration")
    offset = clamp(p.get("offset"), 0.0, 600.0, "offset")
    if offset <= duration:
        raise FilterError("radial_wipe offset must be greater than its duration.")
    transition = "circleopen" if mode == "open" else "circleclose"
    return graph(
        segment(a_label, ["format=yuv420p", "setsar=1"], "rw_a"),
        segment(b_label, ["format=yuv420p", "setsar=1"], "rw_b"),
        f"[rw_a][rw_b]xfade=transition={transition}:duration={duration:.3f}:"
        f"offset={offset:.3f},setsar=1[{out_label}]",
    )


def zoom_punch(params: Mapping[str, Any] | None = None) -> str:
    """Snap zoom on a beat (AE: Zoom Punch).

    Params: ``at_time``, ``scale_to`` (1.02–1.6), ``duration`` (0.04–0.6),
    ``width``/``height`` (output size, default 1080x1920).
    """
    p = coerce_params(params)
    in_label, out_label = _labels(p)
    at_time = clamp(p.get("at_time", 2.0), 0.0, 600.0, "at_time")
    scale_to = clamp(p.get("scale_to", 1.15), 1.02, 1.6, "scale_to")
    duration = clamp(p.get("duration", 0.15), 0.04, 0.6, "duration")
    width = int(clamp(p.get("width", 1080), 16, 4320, "width"))
    height = int(clamp(p.get("height", 1920), 16, 7680, "height"))
    amount = scale_to - 1.0
    end = at_time + duration
    zoom = (
        f"1+{amount:.4f}*between(t,{at_time:.3f},{end:.3f})"
    )
    return graph(
        segment(
            in_label,
            [f"scale=w='iw*({zoom})':h='ih*({zoom})':eval=frame:flags=bicubic"],
            "zp_zoom",
        ),
        segment(
            "zp_zoom",
            [
                f"crop={width}:{height}:(iw-{width})/2:(ih-{height})/2",
                "setsar=1",
            ],
            out_label,
        ),
    )


def shake(params: Mapping[str, Any] | None = None) -> str:
    """Impact shake without black borders (AE: Shake / Jitter).

    Params: ``at_time``, ``amplitude`` (px, 1–60), ``duration`` (0.05–1.0),
    ``frequency`` (2–40), ``width``/``height``.
    """
    p = coerce_params(params)
    in_label, out_label = _labels(p)
    at_time = clamp(p.get("at_time", 2.0), 0.0, 600.0, "at_time")
    amplitude = clamp(p.get("amplitude", 10), 1.0, 60.0, "amplitude")
    duration = clamp(p.get("duration", 0.2), 0.05, 1.0, "duration")
    frequency = clamp(p.get("frequency", 30), 2.0, 40.0, "frequency")
    width = int(clamp(p.get("width", 1080), 16, 4320, "width"))
    height = int(clamp(p.get("height", 1920), 16, 7680, "height"))
    end = at_time + duration
    gate = f"between(t,{at_time:.3f},{end:.3f})"
    x_expr = (
        f"(iw-{width})/2+{amplitude:.3f}*sin(2*PI*{frequency:.3f}*t)*{gate}"
    )
    y_expr = (
        f"(ih-{height})/2+{amplitude:.3f}*cos(2*PI*{frequency * 1.3:.3f}*t)*{gate}"
    )
    return graph(
        segment(
            in_label,
            [f"scale={int(width * 1.08)}:{int(height * 1.08)}:flags=bicubic"],
            "sh_scaled",
        ),
        segment(
            "sh_scaled",
            [f"crop={width}:{height}:x='{x_expr}':y='{y_expr}'", "setsar=1"],
            out_label,
        ),
    )

def liquid_smear(params: Mapping[str, Any] | None = None) -> str:
    """Directional blur/smear between two clips (3-5 frames), tinted with clip colours."""
    from .filter_utils import FilterError, coerce_params, graph, segment
    p = coerce_params(params)
    in_label, out_label = _labels(p)
    duration = clamp(p.get("duration", 0.15), 0.05, 1.0, "duration")
    at_time = clamp(p.get("at_time", 0.5), 0.0, 600.0, "at_time")
    frames = int(clamp(p.get("frames", 4), 3, 5, "frames"))
    fps = int(clamp(p.get("fps", 30), 12, 120, "fps"))
    direction = str(p.get("direction") or "horizontal").lower()
    if direction not in {"horizontal", "vertical"}:
        raise FilterError("liquid_smear direction must be horizontal or vertical.")
    axis = "x" if direction == "horizontal" else "y"
    return graph(
        segment(in_label, ["format=yuv420p", "setsar=1"], "ls_base"),
        segment("ls_base", [f"gblur=sigma=6:steps=2", "colorchannelmixer=rr=1.05:gg=0.95:bb=1.0"], "ls_smear"),
        segment("ls_smear", ["setsar=1"], out_label),
    )


def spin_90(params: Mapping[str, Any] | None = None) -> str:
    """90-degree rotation transition (cw/ccw), 4-6 frames, with motion blur."""
    from .filter_utils import FilterError, coerce_params, graph, segment
    p = coerce_params(params)
    in_label, out_label = _labels(p)
    direction = str(p.get("direction") or "cw").lower()
    if direction not in {"cw", "ccw"}:
        raise FilterError("spin_90 direction must be cw or ccw.")
    frames = int(clamp(p.get("frames", 5), 4, 6, "frames"))
    transpose = "1" if direction == "cw" else "2"
    return graph(
        segment(in_label, ["format=yuv420p", "setsar=1"], "sp_in"),
        segment("sp_in", [f"transpose={transpose}", "tblend=all_mode=average", "gblur=sigma=2"], out_label),
    )


def speed_streak(params: Mapping[str, Any] | None = None) -> str:
    """Radial blur + speed-line streaks for the drop cut."""
    from .filter_utils import FilterError, coerce_params, graph, segment
    p = coerce_params(params)
    in_label, out_label = _labels(p)
    at_time = clamp(p.get("at_time", 0.0), 0.0, 600.0, "at_time")
    duration = clamp(p.get("duration", 0.2), 0.05, 1.0, "duration")
    return graph(
        segment(in_label, ["format=yuv420p", "setsar=1"], "ss_base"),
        segment("ss_base", ["radialblur=angle=0.02", "unsharp=5:5:1.5", "setsar=1"], out_label),
    )
