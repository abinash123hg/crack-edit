"""Advanced compositing: keys, mattes, blend modes, adjustment layers,
content-aware fill, mask feather and mask expansion.

CPU only, pure FFmpeg filter graphs.
"""
from __future__ import annotations

from typing import Any, Mapping

from .filter_utils import FilterError, clamp, coerce_params, graph, normalize_color, segment

__all__ = [
    "adjustment_layer",
    "blend_mode",
    "chroma_key",
    "content_aware_fill",
    "luma_key",
    "mask_expansion",
    "mask_feather",
    "track_matte",
]

_BLEND_MODES = {
    "normal", "multiply", "screen", "overlay", "difference", "addition",
    "subtract", "lighten", "darken", "hardlight", "softlight", "burn",
    "dodge", "exclusion", "grainextract", "hardmix", "linearlight",
    "pinlight", "reflect", "vividlight",
}


def chroma_key(params: Mapping[str, Any] | None = None) -> str:
    """Remove a key colour and emit alpha (AE: Keylight).

    Params: ``color`` (green/blue/hex), ``similarity`` (0–1),
    ``blend`` (0–1), ``despill`` (bool).
    """
    p = coerce_params(params)
    in_label = str(p.get("in_label") or "0:v").strip("[]")
    out_label = str(p.get("out_label") or "vout").strip("[]")
    color = normalize_color(p.get("color"), "0x00FF00")
    similarity = clamp(p.get("similarity", 0.1), 0.0, 1.0, "similarity")
    blend = clamp(p.get("blend", 0.2), 0.0, 1.0, "blend")
    chain = [
        f"chromakey=color={color}:similarity={similarity:.3f}:blend={blend:.3f}",
    ]
    if bool(p.get("despill", True)):
        chain.insert(0, "despill=type=green" if color == "0x00FF00" else "despill=type=blue")
    chain.extend(["format=yuva420p", "setsar=1"])
    return segment(in_label, chain, out_label)


def luma_key(params: Mapping[str, Any] | None = None) -> str:
    """Key out dark or bright pixels (AE: Luma Matte).

    Params: ``mode`` (white/black), ``threshold`` (0–1), ``tolerance`` (0–1),
    ``softness`` (0–1).
    """
    p = coerce_params(params)
    in_label = str(p.get("in_label") or "0:v").strip("[]")
    out_label = str(p.get("out_label") or "vout").strip("[]")
    mode = str(p.get("mode") or "white").lower()
    if mode not in {"white", "black"}:
        raise FilterError("luma_key mode must be white or black.")
    threshold = clamp(p.get("threshold", 0.1), 0.0, 1.0, "threshold")
    tolerance = clamp(p.get("tolerance", 0.2), 0.0, 1.0, "tolerance")
    softness = clamp(p.get("softness", 0.0), 0.0, 1.0, "softness")
    key = f"lumakey=threshold={threshold:.3f}:tolerance={tolerance:.3f}"
    if mode == "black":
        key += ":softness=0"
        chain = ["negate", key, "negate"]
    else:
        chain = [key]
    if softness > 0:
        chain.append(f"gblur=sigma={softness * 4:.2f}")
    chain.extend(["format=yuva420p", "setsar=1"])
    return segment(in_label, chain, out_label)


def track_matte(params: Mapping[str, Any] | None = None) -> str:
    """Use one clip's alpha/luma as the matte for another (Track Matte).

    Params: ``fg_label`` (default 0:v), ``matte_label`` (default 1:v),
    ``mode`` (alpha/luma).
    """
    p = coerce_params(params)
    fg_label = str(p.get("fg_label") or "0:v").strip("[]")
    matte_label = str(p.get("matte_label") or "1:v").strip("[]")
    out_label = str(p.get("out_label") or "vout").strip("[]")
    mode = str(p.get("mode") or "alpha").lower()
    if mode not in {"alpha", "luma"}:
        raise FilterError("track_matte mode must be alpha or luma.")
    matte_chain = ["format=gray", "format=gray"]
    if mode == "luma":
        matte_chain.append("lutyuv=y='if(gt(val,80),255,0)'")
    return graph(
        segment(fg_label, ["format=yuva420p", "setsar=1"], "tm_fg"),
        segment(matte_label, matte_chain, "tm_raw"),
        # scale2ref scales the matte (first input) to the foreground's size.
        "[tm_raw][tm_fg]scale2ref=w=iw:h=ih[tm_matte][tm_ref]",
        "[tm_ref][tm_matte]alphamerge,setsar=1[" + out_label + "]",
    )


def blend_mode(params: Mapping[str, Any] | None = None) -> str:
    """Blend two clips (AE: Blend Modes).

    Params: ``mode`` (screen/multiply/overlay/...), ``opacity`` (0–1),
    ``bg_label`` (default 0:v), ``fg_label`` (default 1:v).
    """
    p = coerce_params(params)
    mode = str(p.get("mode") or "screen").lower()
    if mode not in _BLEND_MODES:
        raise FilterError(f"blend_mode mode '{mode}' is not supported.")
    opacity = clamp(p.get("opacity", 1.0), 0.0, 1.0, "opacity")
    bg_label = str(p.get("bg_label") or "0:v").strip("[]")
    fg_label = str(p.get("fg_label") or "1:v").strip("[]")
    out_label = str(p.get("out_label") or "vout").strip("[]")
    return graph(
        segment(bg_label, ["format=gbrp", "setsar=1"], "bm_bg"),
        segment(fg_label, ["format=gbrp", "setsar=1"], "bm_fg"),
        f"[bm_bg][bm_fg]blend=all_mode={mode}:all_opacity={opacity:.3f},"
        f"format=yuv420p,setsar=1[{out_label}]",
    )


def adjustment_layer(params: Mapping[str, Any] | None = None) -> str:
    """Apply an effect chain to the base and composite a top layer over it.

    Params: ``effect`` (FFmpeg filter chain string, e.g. ``"eq=contrast=1.1"``),
    ``top_label`` (optional overlay input), ``in_label``, ``out_label``.
    """
    p = coerce_params(params)
    in_label = str(p.get("in_label") or "0:v").strip("[]")
    out_label = str(p.get("out_label") or "vout").strip("[]")
    effect = str(p.get("effect") or "null")
    if any(ch in effect for ch in ";[]"):
        raise FilterError("adjustment_layer effect must be a plain filter chain.")
    parts = [segment(in_label, [effect], "adj_base")]
    top = p.get("top_label")
    if top:
        parts.append(segment(str(top).strip("[]"), ["format=yuva420p"], "adj_top"))
        parts.append(
            f"[adj_base][adj_top]overlay=x=0:y=0:format=auto,format=yuv420p["
            f"{out_label}]"
        )
    else:
        parts.append(segment("adj_base", ["format=yuv420p"], out_label))
    return graph(*parts)


def content_aware_fill(params: Mapping[str, Any] | None = None) -> str:
    """Cover a region with a blur-based delogo fill.

    Params: ``x``/``y`` (top-left), ``width``/``height`` (>0),
    ``show`` (bool, default False).
    """
    p = coerce_params(params)
    in_label = str(p.get("in_label") or "0:v").strip("[]")
    out_label = str(p.get("out_label") or "vout").strip("[]")
    x = int(clamp(p.get("x", 0), 0, 4320, "x"))
    y = int(clamp(p.get("y", 0), 0, 7680, "y"))
    width = int(clamp(p.get("width", 120), 1, 4320, "width"))
    height = int(clamp(p.get("height", 120), 1, 7680, "height"))
    show = 1 if bool(p.get("show", False)) else 0
    return segment(
        in_label,
        [f"delogo=x={x}:y={y}:w={width}:h={height}:show={show}", "format=yuv420p"],
        out_label,
    )


def mask_feather(params: Mapping[str, Any] | None = None) -> str:
    """Soften a mask edge. Params: ``amount`` (0–60 px sigma)."""
    p = coerce_params(params)
    in_label = str(p.get("in_label") or "0:v").strip("[]")
    out_label = str(p.get("out_label") or "vout").strip("[]")
    amount = clamp(p.get("amount", 6), 0.0, 60.0, "amount")
    chain = ["format=gray"]
    if amount > 0:
        chain.append(f"gblur=sigma={amount:.2f}")
    return segment(in_label, chain, out_label)


def mask_expansion(params: Mapping[str, Any] | None = None) -> str:
    """Grow (positive) or shrink (negative) a mask.

    Params: ``pixels`` (-40–40), ``threshold`` (0–255, default 40).
    """
    p = coerce_params(params)
    in_label = str(p.get("in_label") or "0:v").strip("[]")
    out_label = str(p.get("out_label") or "vout").strip("[]")
    pixels = int(clamp(p.get("pixels", 4), -40, 40, "pixels"))
    threshold = int(clamp(p.get("threshold", 40), 0, 255, "threshold"))
    radius = min(20, abs(pixels) or 1)
    if pixels >= 0:
        blur = f"boxblur={radius}:{radius}:1"
        level = f"if(gt(val,{threshold}),255,0)"
    else:
        blur = f"boxblur={radius}:{radius}:1"
        level = f"if(gt(val,{min(254, threshold + 60)}),255,0)"
    return segment(
        in_label,
        ["format=gray", blur, f"lutyuv=y='{level}'"],
        out_label,
    )
