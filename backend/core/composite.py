"""Advanced compositing: keys, mattes, blend modes, adjustment layers,
content-aware fill, mask feather and mask expansion.

CPU only, pure FFmpeg filter graphs.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

from .filter_utils import FilterError, clamp, coerce_params, graph, normalize_color, segment

__all__ = [
    "adjustment_layer",
    "blend_mode",
    "chroma_key",
    "content_aware_fill",
    "build_inpaint_patch",
    "expand_mask_png",
    "luma_key",
    "luma_matte",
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


def luma_matte(params: Mapping[str, Any] | None = None) -> str:
    """Build a black/white matte from a clip's luma (AE: Luma Matte).

    Output is a grayscale mask suitable for ``track_matte(matte_label=...)``.
    Params: ``threshold`` (0–255), ``invert`` (bool), ``feather`` (0–40 px).
    """
    p = coerce_params(params)
    in_label = str(p.get("in_label") or "0:v").strip("[]")
    out_label = str(p.get("out_label") or "vout").strip("[]")
    threshold = int(clamp(p.get("threshold", 80), 0, 255, "threshold"))
    feather = clamp(p.get("feather", 0), 0.0, 40.0, "feather")
    level = f"if(gt(val,{threshold}),255,0)"
    chain = ["format=gray", f"lutyuv=y='{level}'"]
    if bool(p.get("invert", False)):
        chain.append("negate")
    if feather > 0:
        chain.append(f"gblur=sigma={feather:.2f}")
    return segment(in_label, chain, out_label)


def build_inpaint_patch(
    video_path: str | Path,
    box: tuple[int, int, int, int],
    output: str | Path,
    *,
    at_time: float = 0.0,
) -> Path:
    """Cut a region out of one frame and inpaint it with OpenCV (static patch)."""
    try:
        import cv2  # type: ignore
        import numpy as np  # type: ignore
    except ImportError as exc:  # pragma: no cover - optional dependency
        raise FilterError("Inpainting needs opencv-python-headless.") from exc
    x, y, width, height = (int(v) for v in box)
    if width <= 0 or height <= 0 or x < 0 or y < 0:
        raise FilterError("Inpaint box must be positive and inside the frame.")
    capture = cv2.VideoCapture(str(video_path))
    if not capture.isOpened():
        raise FilterError(f"Could not open {video_path} for inpainting.")
    try:
        if at_time > 0:
            capture.set(cv2.CAP_PROP_POS_MSEC, at_time * 1000)
        ok, frame = capture.read()
    finally:
        capture.release()
    if not ok or frame is None:
        raise FilterError("Could not read a frame to inpaint.")
    frame_height, frame_width = frame.shape[:2]
    x2 = min(frame_width, x + width)
    y2 = min(frame_height, y + height)
    mask = np.zeros((frame_height, frame_width), dtype=np.uint8)
    mask[y:y2, x:x2] = 255
    patch = cv2.inpaint(frame, mask, 3, cv2.INPAINT_TELEA)
    patch = patch[y:y2, x:x2]
    target = Path(output)
    target.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(target), patch)
    return target


def expand_mask_png(source: str | Path, output: str | Path, pixels: int) -> Path:
    """Grow (positive) or shrink (negative) a mask PNG with OpenCV morphology."""
    try:
        import cv2  # type: ignore
        import numpy as np  # type: ignore
    except ImportError as exc:  # pragma: no cover - optional dependency
        raise FilterError("Mask morphology needs opencv-python-headless.") from exc
    image = cv2.imread(str(source), cv2.IMREAD_GRAYSCALE)
    if image is None:
        raise FilterError(f"Could not read mask {source}.")
    amount = abs(int(pixels))
    if amount == 0:
        kernel = np.ones((1, 1), np.uint8)
    else:
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (amount * 2 + 1,) * 2)
    operation = cv2.dilate if pixels >= 0 else cv2.erode
    result = operation(image, kernel, iterations=1)
    target = Path(output)
    target.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(target), result)
    return target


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

    Time range: pass ``start`` and ``end`` (seconds) **and** ``duration`` to
    restrict the effect to that window (AE adjustment layer over a range).
    Without them the effect runs for the whole clip, as before.
    """
    p = coerce_params(params)
    in_label = str(p.get("in_label") or "0:v").strip("[]")
    out_label = str(p.get("out_label") or "vout").strip("[]")
    effect = str(p.get("effect") or "null")
    if any(ch in effect for ch in ";[]"):
        raise FilterError("adjustment_layer effect must be a plain filter chain.")
    if p.get("duration") is not None and (
        p.get("start") is not None or p.get("end") is not None
    ):
        from .layers import adjustment_layer_range

        return adjustment_layer_range(
            effect=effect,
            duration=float(p["duration"]),
            start=float(p.get("start") or 0.0),
            end=p.get("end"),
            in_label=in_label,
            out_label=out_label,
        )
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
    """Cover a region with delogo or an OpenCV-inpainted patch.

    Params: ``x``/``y`` (top-left), ``width``/``height`` (>0),
    ``show`` (bool), ``method`` (delogo/inpaint).  ``inpaint`` needs
    ``patch_path`` (see :func:`build_inpaint_patch`) and overlays that patch.
    """
    p = coerce_params(params)
    in_label = str(p.get("in_label") or "0:v").strip("[]")
    out_label = str(p.get("out_label") or "vout").strip("[]")
    x = int(clamp(p.get("x", 0), 0, 4320, "x"))
    y = int(clamp(p.get("y", 0), 0, 7680, "y"))
    width = int(clamp(p.get("width", 120), 1, 4320, "width"))
    height = int(clamp(p.get("height", 120), 1, 7680, "height"))
    method = str(p.get("method") or "delogo").lower()
    if method not in {"delogo", "inpaint"}:
        raise FilterError("content_aware_fill method must be delogo or inpaint.")
    if method == "inpaint":
        patch = p.get("patch_path")
        label = p.get("patch_label")
        if not patch and not label:
            raise FilterError("inpaint fill needs patch_path or patch_label.")
        patch_label = str(label).strip("[]") if label else "1:v"
        return graph(
            f"[{patch_label}]format=rgba,scale={width}:{height}[caf_patch]",
            segment(in_label, ["format=yuv420p"], "caf_base"),
            f"[caf_base][caf_patch]overlay=x={x}:y={y}:format=auto,"
            f"format=yuv420p[{out_label}]",
        )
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
