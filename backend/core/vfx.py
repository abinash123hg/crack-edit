"""Visual effects: glow, motion blur, echo, ripple, grain, CA, vignette, ...

All effects are pure FFmpeg filter graphs (CPU only).  Each public function
returns a complete ``filter_complex`` string reading ``[0:v]`` and writing
``[vout]`` unless the caller overrides the labels.
"""
from __future__ import annotations

from typing import Any, Mapping

from .filter_utils import (
    FilterError,
    clamp,
    coerce_params,
    escape_text,
    graph,
    segment,
)
from .motion_blur import build_motion_blur, shutter_weights

__all__ = [
    "chromatic_aberration",
    "drop_shadow",
    "echo_trail",
    "find_edges",
    "freeze_mb",
    "glow",
    "grain",
    "lens_flare",
    "motion_blur",
    "ripple",
    "scanlines",
    "split_screen",
    "turbulent_displace",
    "venetian_blinds",
    "vignette",
]


def _labels(params: Mapping[str, Any]) -> tuple[str, str]:
    return (
        str(params.get("in_label") or "0:v").strip("[]"),
        str(params.get("out_label") or "vout").strip("[]"),
    )


def glow(params: Mapping[str, Any] | None = None) -> str:
    """Luminous halo: blurred copy screened over the source.

    Params: ``intensity`` (0–1, default 0.5), ``sigma`` (2–40).
    """
    p = coerce_params(params)
    in_label, out_label = _labels(p)
    intensity = clamp(p.get("intensity", 0.5), 0.0, 1.0, "intensity")
    sigma = clamp(p.get("sigma", 10), 2.0, 40.0, "sigma")
    # Blend in planar RGB (gbrp): the blend filter converts to yuv420p by
    # default, and screening the U/V planes pushes chroma to its maximum,
    # which washes green footage magenta.
    return graph(
        f"[{in_label}]format=gbrp,split=2[gl_base][gl_hi]",
        segment(
            "gl_hi",
            [f"gblur=sigma={sigma:.2f}:steps=3", "format=gbrp"],
            "gl_blur",
        ),
        f"[gl_base][gl_blur]blend=all_mode=screen:all_opacity={intensity:.3f},"
        f"format=yuv420p[{out_label}]",
    )


def motion_blur(params: Mapping[str, Any] | None = None) -> str:
    """Shutter-angle and/or directional motion blur.

    Params: ``shutter_angle`` (1–360, default 180 = film), ``mode``
    (``shutter``/``directional``/``combined``), ``angle`` (0–360 deg, implies
    directional), ``radius`` (px), ``supersample`` (1–4 temporal samples per
    frame), ``quality`` (``fast`` blends sub-frames, ``balanced`` motion
    compensates them) and the legacy ``frames`` (2–8) override.

    The heavy lifting lives in :mod:`backend.core.motion_blur`: a real shutter
    integrates a *fraction* of a frame, which requires sub-frame samples. This
    function stays a thin, label-aware wrapper so existing plans keep working.
    """
    p = coerce_params(params)
    in_label, out_label = _labels(p)
    mode = p.get("mode")
    if p.get("frames") is not None and not mode:
        # Legacy explicit frame count: keep the smear, but average the frames
        # instead of the old 1:0.35 ghost mix.
        frames = int(clamp(p.get("frames"), 2, 8, "frames"))
        chain = f"tmix=frames={frames}:weights='{shutter_weights(frames)}'"
        return segment(in_label, [chain, "format=yuv420p"], out_label)
    chain, _info = build_motion_blur(
        fps=int(clamp(p.get("fps", 30), 12, 120, "fps")),
        shutter_angle=clamp(p.get("shutter_angle", 180), 1.0, 360.0, "shutter_angle"),
        directional=bool(p.get("directional", False)),
        angle=p.get("angle"),
        radius=p.get("radius"),
        # 4x is the minimum that can represent a 180 degree shutter: at 2x the
        # exposure equals exactly one sample period and produces no smear.
        supersample=int(clamp(p.get("supersample", 4), 1, 4, "supersample")),
        quality=str(p.get("quality") or "fast"),
        mode=mode,
    )
    if not chain:
        return segment(in_label, ["null"], out_label)
    return segment(in_label, [chain, "format=yuv420p"], out_label)


def echo_trail(params: Mapping[str, Any] | None = None) -> str:
    """Motion trail / afterimage.

    Params: ``delay`` (s, 0.02–0.5), ``fade`` (0–1 decay, default 0.7),
    ``frames`` (2–8).
    """
    p = coerce_params(params)
    in_label, out_label = _labels(p)
    fade = clamp(p.get("fade", 0.7), 0.0, 1.0, "fade")
    frames = int(clamp(p.get("frames", 4), 2, 8, "frames"))
    weights = " ".join(f"{max(0.05, fade) ** i:.3f}" for i in range(frames))
    return segment(
        in_label,
        [
            f"tmix=frames={frames}:weights='{weights}'",
            f"lagfun=decay={max(0.1, min(0.98, fade)):.3f}",
            "format=yuv420p",
        ],
        out_label,
    )


def freeze_mb(params: Mapping[str, Any] | None = None) -> str:
    """Directional motion smear (AE: Motion Blur at 0° / 90°).

    A shifted copy is blurred and screened over the source, which reads as a
    frozen-frame smear without needing optical flow.

    Params: ``direction`` (left/right/up/down), ``amount`` (2–40 px),
    ``opacity`` (0–1), ``sigma`` (0–20).
    """
    p = coerce_params(params)
    in_label, out_label = _labels(p)
    direction = str(p.get("direction") or "left").lower()
    if direction not in {"left", "right", "up", "down"}:
        raise FilterError("freeze_mb direction must be left, right, up or down.")
    amount = int(clamp(p.get("amount", 12), 2, 40, "amount"))
    opacity = clamp(p.get("opacity", 0.6), 0.0, 1.0, "opacity")
    sigma = clamp(p.get("sigma", max(0.5, amount / 4), ), 0.0, 20.0, "sigma")
    if direction == "left":
        geometry = f"crop=iw-{amount}:ih:{amount}:0,pad=iw+{amount}:ih:0:0:black@0"
    elif direction == "right":
        geometry = f"crop=iw-{amount}:ih:0:0,pad=iw+{amount}:ih:{amount}:0:black@0"
    elif direction == "up":
        geometry = f"crop=iw:ih-{amount}:0:{amount},pad=iw:ih+{amount}:0:0:black@0"
    else:
        geometry = f"crop=iw:ih-{amount}:0:0,pad=iw:ih+{amount}:0:{amount}:black@0"
    # Planar RGB blend, same chroma reason as glow().
    return graph(
        f"[{in_label}]format=gbrp,split=2[mb_base][mb_smear]",
        segment(
            "mb_smear",
            [geometry, f"gblur=sigma={sigma:.2f}:steps=2", "format=gbrp"],
            "mb_shifted",
        ),
        f"[mb_base][mb_shifted]blend=all_mode=screen:all_opacity={opacity:.3f},"
        f"format=yuv420p[{out_label}]",
    )


def ripple(params: Mapping[str, Any] | None = None) -> str:
    """Circular water ripple (GEQ radial displacement).

    Params: ``x``/``y`` (centre, default frame centre), ``radius`` (40–1000),
    ``strength`` (1–40).
    """
    p = coerce_params(params)
    in_label, out_label = _labels(p)
    strength = clamp(p.get("strength", 8), 1.0, 40.0, "strength")
    radius = clamp(p.get("radius", 200), 40.0, 1000.0, "radius")
    cx = str(p.get("x_expr") or "W/2")
    cy = str(p.get("y_expr") or "H/2")
    phase = f"(hypot(X-({cx}),Y-({cy}))/{radius:.2f}-T*6)"
    lum = f"p(X+{strength:.2f}*sin({phase})*8,Y+{strength:.2f}*cos({phase})*8)"
    return segment(
        in_label,
        [f"geq=lum='{lum}':cb='p(X,Y)':cr='p(X,Y)'", "format=yuv420p"],
        out_label,
    )


def turbulent_displace(params: Mapping[str, Any] | None = None) -> str:
    """Liquid / heat-haze warp (GEQ sinusoidal displacement).

    Params: ``scale`` (1–80 px), ``speed`` (0.1–5), ``frequency`` (1–20).
    """
    p = coerce_params(params)
    in_label, out_label = _labels(p)
    scale = clamp(p.get("scale", 30), 1.0, 80.0, "scale")
    speed = clamp(p.get("speed", 1), 0.1, 5.0, "speed")
    freq = clamp(p.get("frequency", 4), 1.0, 20.0, "frequency")
    lum = (
        f"p(X+{scale:.2f}*sin(Y/{max(1.0, scale):.2f}+T*{speed:.2f}),"
        f"Y+{scale:.2f}*cos(X/{max(1.0, scale):.2f}+T*{speed * freq:.2f}))"
    )
    return segment(
        in_label,
        [f"geq=lum='{lum}':cb='p(X,Y)':cr='p(X,Y)'", "format=yuv420p"],
        out_label,
    )


def venetian_blinds(params: Mapping[str, Any] | None = None) -> str:
    """Striped blind overlay. ``angle`` 0 = horizontal, 90 = vertical.

    Params: ``slats`` (3–40), ``angle`` (0 or 90), ``opacity`` (0–1).
    """
    p = coerce_params(params)
    in_label, out_label = _labels(p)
    slats = int(clamp(p.get("slats", 10), 3, 40, "slats"))
    angle = int(clamp(p.get("angle", 0), 0, 90, "angle"))
    opacity = clamp(p.get("opacity", 0.35), 0.0, 1.0, "opacity")
    thickness = max(1, int(1920 / slats))
    if angle >= 45:
        grid = f"drawgrid=w={thickness}:h=0:t=fill:color=black@{opacity:.2f}"
    else:
        grid = f"drawgrid=w=0:h={thickness}:t=fill:color=black@{opacity:.2f}"
    return segment(in_label, [grid, "format=yuv420p"], out_label)


def lens_flare(params: Mapping[str, Any] | None = None) -> str:
    """Screen-blend a generated lens-flare PNG over the frame.

    Params: ``flare_label`` (label of the extra input, default ``1:v``),
    ``x``/``y`` (top-left, default centre), ``intensity`` (0–1),
    ``flare_path`` (optional pre-rendered image; generated when missing).
    """
    p = coerce_params(params)
    in_label, out_label = _labels(p)
    flare_label = str(p.get("flare_label") or "1:v").strip("[]")
    intensity = clamp(p.get("intensity", 0.3), 0.0, 1.0, "intensity")
    x = str(p.get("x") or "(W-w)/2")
    y = str(p.get("y") or "(H-h)/2")
    return graph(
        segment(
            flare_label,
            [
                "format=rgba",
                f"colorchannelmixer=aa={intensity:.3f}",
                "scale=iw*1.4:ih*1.4",
            ],
            "lf_flare",
        ),
        segment(in_label, ["format=yuv420p"], "lf_base"),
        f"[lf_base][lf_flare]overlay=x={x}:y={y}:format=auto,format=yuv420p["
        f"{out_label}]",
    )


def grain(params: Mapping[str, Any] | None = None) -> str:
    """Temporal + uniform film grain. Params: ``amount`` (0–60)."""
    p = coerce_params(params)
    in_label, out_label = _labels(p)
    amount = clamp(p.get("amount", 10), 0.0, 60.0, "amount")
    return segment(
        in_label, [f"noise=alls={amount:.1f}:allf=t+u", "format=yuv420p"], out_label
    )


def scanlines(params: Mapping[str, Any] | None = None) -> str:
    """CRT scanlines. Params: ``spacing`` (2–12), ``opacity`` (0–1)."""
    p = coerce_params(params)
    in_label, out_label = _labels(p)
    spacing = int(clamp(p.get("spacing", 4), 2, 12, "spacing"))
    opacity = clamp(p.get("opacity", 0.1), 0.0, 1.0, "opacity")
    return segment(
        in_label,
        [
            f"drawgrid=w=0:h={spacing}:t=fill:color=black@{opacity:.2f}",
            "format=yuv420p",
        ],
        out_label,
    )


def chromatic_aberration(params: Mapping[str, Any] | None = None) -> str:
    """RGB channel split. Params: ``offset`` (1–20 px)."""
    p = coerce_params(params)
    in_label, out_label = _labels(p)
    offset = int(clamp(p.get("offset", 3), 1, 20, "offset"))
    return segment(
        in_label,
        [f"rgbashift=rh={offset}:bh=-{offset}", "format=yuv420p"],
        out_label,
    )


def vignette(params: Mapping[str, Any] | None = None) -> str:
    """Darken the corners. Params: ``intensity`` (0–1, default 0.5)."""
    p = coerce_params(params)
    in_label, out_label = _labels(p)
    intensity = clamp(p.get("intensity", 0.5), 0.0, 1.0, "intensity")
    angle = 3.14159265 / max(1.2, 1.0 + intensity * 4.0)
    return segment(
        in_label, [f"vignette=angle={angle:.4f}", "format=yuv420p"], out_label
    )


def split_screen(params: Mapping[str, Any] | None = None) -> str:
    """Stack two clips (vertical split) or place side by side.

    Params: ``split`` (horizontal/vertical, default horizontal),
    ``a_label``/``b_label``.  ``horizontal`` stacks top/bottom (a horizontal
    dividing line), matching AE's split-screen layouts.
    """
    p = coerce_params(params)
    out_label = str(p.get("out_label") or "vout").strip("[]")
    a_label = str(p.get("a_label") or "0:v").strip("[]")
    b_label = str(p.get("b_label") or "1:v").strip("[]")
    direction = str(p.get("split") or "horizontal").lower()
    if direction not in {"horizontal", "vertical"}:
        raise FilterError("split_screen split must be horizontal or vertical.")
    height = int(clamp(p.get("height", 1920), 16, 7680, "height"))
    width = int(clamp(p.get("width", 1080), 16, 4320, "width"))
    if direction == "horizontal":
        half_h = max(2, height // 2)
        chain = [
            f"scale={width}:{half_h}:force_original_aspect_ratio=increase",
            f"crop={width}:{half_h}",
            "setsar=1",
        ]
        return graph(
            segment(a_label, chain, "ss_a"),
            segment(b_label, chain, "ss_b"),
            f"[ss_a][ss_b]vstack=inputs=2,setsar=1[{out_label}]",
        )
    half_w = max(2, width // 2)
    chain = [
        f"scale={half_w}:{height}:force_original_aspect_ratio=increase",
        f"crop={half_w}:{height}",
        "setsar=1",
    ]
    return graph(
        segment(a_label, chain, "ss_a"),
        segment(b_label, chain, "ss_b"),
        f"[ss_a][ss_b]hstack=inputs=2,setsar=1[{out_label}]",
    )


def drop_shadow(params: Mapping[str, Any] | None = None) -> str:
    """Offset blurred shadow behind the frame.

    Params: ``offset_x``/``offset_y`` (0–60), ``blur`` (0–30), ``opacity``.
    """
    p = coerce_params(params)
    in_label, out_label = _labels(p)
    offset_x = int(clamp(p.get("offset_x", 10), 0, 60, "offset_x"))
    offset_y = int(clamp(p.get("offset_y", 10), 0, 60, "offset_y"))
    blur = clamp(p.get("blur", 5), 0.0, 30.0, "blur")
    opacity = clamp(p.get("opacity", 0.6), 0.0, 1.0, "opacity")
    return graph(
        f"[{in_label}]format=rgba,split=2[ds_base][ds_sh]",
        segment(
            "ds_sh",
            [
                "colorchannelmixer=rr=0:gg=0:bb=0:aa=1",
                f"pad=iw+{offset_x * 2}:ih+{offset_y * 2}:{offset_x}:{offset_y}:black@0",
                f"gblur=sigma={max(0.1, blur):.2f}",
                f"colorchannelmixer=aa={opacity:.2f}",
            ],
            "ds_shadow",
        ),
        segment(
            "ds_base",
            [f"pad=iw+{offset_x * 2}:ih+{offset_y * 2}:{offset_x}:{offset_y}:black@0"],
            "ds_flat",
        ),
        f"[ds_flat][ds_shadow]overlay=x=0:y=0:format=auto,format=yuv420p["
        f"{out_label}]",
    )


def find_edges(params: Mapping[str, Any] | None = None) -> str:
    """White wireframe outline (AE: Find Edges).

    Params: ``high`` (0–1), ``low`` (0–1).
    """
    p = coerce_params(params)
    in_label, out_label = _labels(p)
    high = clamp(p.get("high", 0.9), 0.0, 1.0, "high")
    low = clamp(p.get("low", 0.1), 0.0, 1.0, "low")
    return segment(
        in_label,
        [f"edgedetect=mode=wires:high={high:.2f}:low={low:.2f}", "format=yuv420p"],
        out_label,
    )
