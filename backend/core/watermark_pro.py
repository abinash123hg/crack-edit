"""Pro watermark / logo animation helpers.

All helpers take the logo as an extra input (``logo_label``, default ``1:v``)
and overlay it on ``[0:v]``.  CPU only.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

from .filter_utils import (
    FilterError,
    clamp,
    coerce_params,
    font_path,
    graph,
    segment,
)

__all__ = [
    "brand_logo_png",
    "corner_lock",
    "vertical_corner_lock",
    "logo_reveal",
    "logo_shine",
    "pulsing_watermark",
    "sliding_watermark",
]


def brand_logo_png(text: str, workdir: str | Path, *, width: int = 360) -> Path:
    """Render a brand wordmark to a transparent PNG usable as a logo input."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError as exc:  # pragma: no cover - Pillow is optional
        raise FilterError("brand_logo_png needs Pillow.") from exc
    label = str(text or "BRAND").strip()[:28] or "BRAND"
    folder = Path(workdir)
    folder.mkdir(parents=True, exist_ok=True)
    size = max(18, int(width / max(4, len(label)) * 1.6))
    try:
        font = ImageFont.truetype(font_path(), size)
    except OSError:  # pragma: no cover - font fallback
        font = ImageFont.load_default()
    probe = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    box = probe.textbbox((0, 0), label, font=font, stroke_width=2)
    height = max(16, box[3] - box[1] + 8)
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    painter = ImageDraw.Draw(image)
    painter.text(
        (4 - box[0], 4 - box[1]),
        label,
        font=font,
        fill=(255, 255, 255, 235),
        stroke_width=2,
        stroke_fill=(0, 0, 0, 200),
    )
    path = folder / "brand_logo.png"
    image.save(path)
    return path

_CORNERS = {
    "tl": ("w*0.04", "h*0.04"),
    "tr": ("w-w*0.04-w", "h*0.04"),
    "bl": ("w*0.04", "h-h*0.04-h"),
    "br": ("w-w*0.04-w", "h-h*0.04-h"),
}


def _logo_chain(p: Mapping[str, Any], *, default_opacity: float = 0.85) -> list[str]:
    """Shared logo treatment: opacity and a fade-in (both optional)."""
    opacity = clamp(p.get("opacity", default_opacity), 0.0, 1.0, "opacity")
    fade = clamp(p.get("fade", 0.0), 0.0, 5.0, "fade")
    chain = ["format=rgba", f"colorchannelmixer=aa={opacity:.2f}"]
    if fade > 0:
        chain.append(f"fade=t=in:st=0:d={fade:.2f}:alpha=1")
    return chain


def corner_lock(params: Mapping[str, Any] | None = None) -> str:
    """Static logo in a corner. Params: ``corner`` (tl/tr/bl/br), ``margin``
    (0–200), ``opacity`` (0–1), ``logo_label``, ``logo_width`` (0 = source)."""
    p = coerce_params(params)
    in_label = str(p.get("in_label") or "0:v").strip("[]")
    out_label = str(p.get("out_label") or "vout").strip("[]")
    logo_label = str(p.get("logo_label") or "1:v").strip("[]")
    corner = str(p.get("corner") or "br").lower()
    if corner not in _CORNERS:
        raise FilterError("corner_lock corner must be tl, tr, bl or br.")
    margin = clamp(p.get("margin", 40), 0.0, 200.0, "margin")
    opacity = clamp(p.get("opacity", 0.85), 0.0, 1.0, "opacity")
    logo_width = int(clamp(p.get("logo_width", 0), 0, 1080, "logo_width"))
    x = {"tl": f"{margin:.0f}", "tr": f"W-w-{margin:.0f}",
         "bl": f"{margin:.0f}", "br": f"W-w-{margin:.0f}"}[corner]
    y = {"tl": f"{margin:.0f}", "tr": f"{margin:.0f}",
         "bl": f"H-h-{margin:.0f}", "br": f"H-h-{margin:.0f}"}[corner]
    logo_chain = _logo_chain(p, default_opacity=opacity)
    if logo_width:
        logo_chain.insert(1, f"scale={logo_width}:-1")
    return graph(
        segment(logo_label, logo_chain, "wm_logo"),
        segment(in_label, ["format=yuv420p"], "wm_base"),
        f"[wm_base][wm_logo]overlay=x={x}:y={y}:format=auto,format=yuv420p["
        f"{out_label}]",
    )


def sliding_watermark(params: Mapping[str, Any] | None = None) -> str:
    """Slide the logo between two points over ``duration``.

    Params: ``duration`` (s), ``from``/``to`` (``[x, y]`` in pixels),
    ``opacity``, ``logo_label``.
    """
    p = coerce_params(params)
    in_label = str(p.get("in_label") or "0:v").strip("[]")
    out_label = str(p.get("out_label") or "vout").strip("[]")
    logo_label = str(p.get("logo_label") or "1:v").strip("[]")
    duration = clamp(p.get("duration", 3.0), 0.2, 120.0, "duration")
    start = p.get("from") or [40, 40]
    end = p.get("to") or [40, 1880]
    if not (isinstance(start, (list, tuple)) and len(start) == 2):
        raise FilterError("sliding_watermark from must be [x, y].")
    if not (isinstance(end, (list, tuple)) and len(end) == 2):
        raise FilterError("sliding_watermark to must be [x, y].")
    x_expr = f"{float(start[0]):.1f}+({float(end[0]) - float(start[0]):.1f})*t/{duration:.3f}"
    y_expr = f"{float(start[1]):.1f}+({float(end[1]) - float(start[1]):.1f})*t/{duration:.3f}"
    return graph(
        segment(logo_label, _logo_chain(p, default_opacity=0.8), "sw_logo"),
        segment(in_label, ["format=yuv420p"], "sw_base"),
        f"[sw_base][sw_logo]overlay=x='{x_expr}':y='{y_expr}':format=auto,"
        f"format=yuv420p[{out_label}]",
    )


def pulsing_watermark(params: Mapping[str, Any] | None = None) -> str:
    """Scale the logo up on every beat.

    Params: ``beats`` (list), ``pulse`` (0.02–0.4), ``logo_label``,
    ``duration`` (s, for the decay).
    """
    p = coerce_params(params)
    in_label = str(p.get("in_label") or "0:v").strip("[]")
    out_label = str(p.get("out_label") or "vout").strip("[]")
    logo_label = str(p.get("logo_label") or "1:v").strip("[]")
    beats = [float(b) for b in (p.get("beats") or []) if isinstance(b, (int, float))][:32]
    if not beats:
        raise FilterError("pulsing_watermark needs at least one beat.")
    pulse = clamp(p.get("pulse", 0.12), 0.02, 0.4, "pulse")
    gate = "+".join(f"between(t,{b:.3f},{b + 0.18:.3f})" for b in beats)
    scale_expr = f"1+{pulse:.3f}*min(1,({gate}))"
    return graph(
        segment(
            logo_label,
            [
                *_logo_chain(p, default_opacity=0.85),
                f"scale=w='iw*({scale_expr})':h=-1:eval=frame",
                "setsar=1",
            ],
            "pw_logo",
        ),
        segment(in_label, ["format=yuv420p"], "pw_base"),
        f"[pw_base][pw_logo]overlay=x='W-w-40':y='H-h-40':format=auto,"
        f"format=yuv420p[{out_label}]",
    )


def logo_reveal(params: Mapping[str, Any] | None = None) -> str:
    """Reveal the logo by wipe (``method="wipe"``) or stroke outline.

    Params: ``method`` (wipe/stroke), ``duration`` (reveal seconds),
    ``logo_label``, ``margin``.
    """
    p = coerce_params(params)
    in_label = str(p.get("in_label") or "0:v").strip("[]")
    out_label = str(p.get("out_label") or "vout").strip("[]")
    logo_label = str(p.get("logo_label") or "1:v").strip("[]")
    method = str(p.get("method") or "wipe").lower()
    if method not in {"wipe", "stroke"}:
        raise FilterError("logo_reveal method must be wipe or stroke.")
    reveal = clamp(p.get("duration", 0.8), 0.1, 8.0, "duration")
    margin = clamp(p.get("margin", 40), 0.0, 200.0, "margin")
    chain = _logo_chain(p, default_opacity=0.9)
    if method == "stroke":
        chain = ["format=gray", "edgedetect=mode=wires:high=0.9:low=0.1",
                 "format=rgba", f"colorchannelmixer=aa={clamp(p.get('opacity', 0.9), 0.0, 1.0, 'opacity'):.2f}"]
    x_expr = f"if(lt(t,{reveal:.3f}),-w+(w+{margin:.0f})*(t/{reveal:.3f}),{margin:.0f})"
    return graph(
        segment(logo_label, chain, "lr_logo"),
        segment(in_label, ["format=yuv420p"], "lr_base"),
        f"[lr_base][lr_logo]overlay=x='{x_expr}':y='H-h-{margin:.0f}':format=auto,"
        f"format=yuv420p[{out_label}]",
    )


def logo_shine(params: Mapping[str, Any] | None = None) -> str:
    """Sweep a light band across the frame (screen blend).

    Params: ``shine_label`` (gradient input, default ``2:v``), ``duration``
    (sweep seconds), ``x0``/``x1`` (start/end x), ``angle`` (kept for API
    symmetry; the gradient image itself defines the angle).
    """
    p = coerce_params(params)
    in_label = str(p.get("in_label") or "0:v").strip("[]")
    out_label = str(p.get("out_label") or "vout").strip("[]")
    shine_label = str(p.get("shine_label") or "2:v").strip("[]")
    duration = clamp(p.get("duration", 1.2), 0.2, 30.0, "duration")
    x0 = clamp(p.get("x0", -400), -4000.0, 4000.0, "x0")
    x1 = clamp(p.get("x1", 1400), -4000.0, 4000.0, "x1")
    x_expr = f"{x0:.0f}+({x1 - x0:.0f})*t/{duration:.3f}"
    return graph(
        segment(shine_label, _logo_chain(p, default_opacity=0.55), "ls_shine"),
        segment(in_label, ["format=yuv420p"], "ls_base"),
        f"[ls_base][ls_shine]overlay=x='{x_expr}':y=0:format=auto,"
        f"format=yuv420p[{out_label}]",
    )

def vertical_corner_lock(params: Mapping[str, Any] | None = None) -> str:
    """Vertical brand watermark: text rotated 90 degrees, bottom-left, 60% opacity."""
    from .filter_utils import FilterError, coerce_params, graph, segment
    p = coerce_params(params)
    in_label = str(p.get("in_label") or "0:v").strip("[]")
    out_label = str(p.get("out_label") or "vout").strip("[]")
    logo_label = str(p.get("logo_label") or "1:v").strip("[]")
    opacity = clamp(p.get("opacity", 0.60), 0.0, 1.0, "opacity")
    # Safe zone: left >= 13%, bottom >= 22% (measured from frame edges).
    # Overlay expressions reference main_w/main_h (frame) and overlay_w/overlay_h (clip).
    # x = left safe-zone: 13% of frame width.
    # y = above bottom 22%: frame height minus overlay height minus 22% of frame height.
    x_expr = "main_w*0.13"
    y_expr = "main_h - overlay_h - main_h*0.22"
    chain = ["format=rgba", "transpose=1", f"colorchannelmixer=aa={opacity:.2f}"]
    logo_width = int(clamp(p.get("logo_width", 0), 0, 1080, "logo_width"))
    if logo_width:
        chain.insert(2, f"scale={logo_width}:-1")
    fade = clamp(p.get("fade", 0.0), 0.0, 5.0, "fade")
    if fade > 0:
        chain.append(f"fade=t=in:st=0:d={fade:.2f}:alpha=1")
    return graph(
        segment(logo_label, chain, "vwm_logo"),
        segment(in_label, ["format=yuv420p"], "vwm_base"),
        f"[vwm_base][vwm_logo]overlay=x={x_expr}:y={y_expr}:format=auto,format=yuv420p[{out_label}]",
    )
