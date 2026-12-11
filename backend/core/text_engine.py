"""Premium text engine: Pillow-rendered transparent text plates.

Why this exists
---------------
The renderer used to draw every title with FFmpeg ``drawtext``: one flat font
raster per string, no per-glyph transform, no gradients, no real glow, and
``extrude_3d`` faked depth with eight offset copies.  That is the single largest
visual gap to After Effects / CapCut-style titles.

This module renders the whole text layer with Pillow instead: each glyph is
rasterised once, tinted (solid or gradient), stroked, shadowed and glowed, then
transformed per frame (position, scale, rotation, opacity, tracking, blur) and
composited onto a transparent full-frame RGBA plate.  The plates are written as
a PNG sequence and composited by FFmpeg with a single ``overlay``.

Design guarantees
-----------------
* **Bounded cost**: only the reveal plus ``hold_seconds`` are rendered (max
  ``MAX_FRAMES``). The overlay branch clones the last frame with ``tpad`` so the
  title stays up for the rest of the clip without extra frames.
* **Bounded memory**: frames stream from disk, one at a time; nothing is kept
  in RAM between frames.
* **Clean fallback**: :func:`plan_text_engine` keeps ``drawtext`` for Student /
  Ultra Low-RAM profiles and for any caller that explicitly asks for it, and
  :func:`render_text_frames` raises :class:`TextEngineError` (never a crash in
  the middle of a filtergraph) when Pillow or a font is unavailable.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Mapping, Sequence

__all__ = [
    "MAX_FRAMES",
    "STYLES",
    "TEXT_STYLES",
    "TextEngineError",
    "list_text_styles",
    "plan_text_engine",
    "render_text_frames",
]

MAX_FRAMES = 240
HOLD_SECONDS = 3.0


class TextEngineError(RuntimeError):
    """Raised when a text plate cannot be rendered (Pillow/font missing)."""


# ---------------------------------------------------------------------------
# Style data
# ---------------------------------------------------------------------------

#: ``gradient`` stops run top -> bottom; ``align`` is vertical alignment of the
#: block inside the frame (0 = top, 1 = bottom) and ``y`` overrides it.
STYLES: dict[str, dict[str, Any]] = {
    "gold_luxe": {
        "label": "Gold Luxe",
        # Five stops with the specular band *inside* the glyph (35% height), the
        # way a real gold bevel reads, instead of a white-to-brown wash.
        "gradient": ("#7A4A12", "#D99A2B", "#FFF3C4", "#E0A63C", "#6B3D0C"),
        "stroke": "#2A1906", "stroke_width": 2,
        "shadow": ("#000000", 0.55, 6), "glow": ("#FFC65C", 0.55, 10),
        "animation": "pop", "y": 0.46, "tracking": 0.02,
    },
    "neon_tube": {
        "label": "Neon Tube",
        "gradient": ("#F2FEFF", "#9BF3FF", "#25D8F5"),
        "stroke": "#04222B", "stroke_width": 1,
        "shadow": ("#000000", 0.35, 8), "glow": ("#22E1FF", 0.85, 18),
        "animation": "fade_up", "y": 0.47, "tracking": 0.06,
    },
    "chrome": {
        "label": "Chrome",
        "gradient": ("#F2F7FF", "#7F97B0", "#FFFFFF", "#3E556E", "#DCE9F5"),
        "stroke": "#0D141C", "stroke_width": 2,
        "shadow": ("#000010", 0.5, 7), "glow": ("#9FD8FF", 0.25, 8),
        "animation": "tracking", "y": 0.46, "tracking": 0.03,
    },
    "fire_burn": {
        "label": "Fire Burn",
        "gradient": ("#FFE08A", "#FF8A00", "#FFF3C0", "#D93A00", "#5A0F00"),
        "stroke": "#2B0700", "stroke_width": 2,
        "shadow": ("#1A0000", 0.6, 9), "glow": ("#FF6A00", 0.8, 16),
        "animation": "slam", "y": 0.47, "tracking": 0.01,
    },
    "glitch": {
        "label": "Glitch",
        "gradient": ("#FFFFFF", "#DCE9F5", "#9FB4C7"),
        "stroke": "#000000", "stroke_width": 2,
        "shadow": ("#000000", 0.45, 4), "glow": ("#00FFF0", 0.35, 6),
        "animation": "glitch", "y": 0.46, "tracking": 0.01,
    },
    "karaoke_caption": {
        "label": "Karaoke Caption",
        "gradient": ("#FFFFFF", "#FFFFFF", "#FFFFFF"),
        "stroke": "#000000", "stroke_width": 3,
        "shadow": ("#000000", 0.6, 6), "glow": None,
        "animation": "karaoke", "y": 0.78, "tracking": 0.0,
        "accent": "#FFD400", "box": ("#000000", 0.55),
    },
    "impact": {
        "label": "Impact",
        "gradient": ("#FFFFFF", "#FFFFFF", "#FFFFFF"),
        "stroke": "#000000", "stroke_width": 4,
        "shadow": ("#000000", 0.75, 5), "glow": None,
        "animation": "slam", "y": 0.44, "tracking": 0.0,
    },
    "editorial": {
        "label": "Editorial",
        "gradient": ("#FFFFFF", "#F3F3F3", "#DFE3E6"),
        "stroke": None, "stroke_width": 0,
        "shadow": ("#000000", 0.4, 10), "glow": None,
        "animation": "fade_up", "y": 0.44, "tracking": 0.10,
    },
    "gradient_sunset": {
        "label": "Gradient Sunset",
        "gradient": ("#FFE29A", "#FF5FA2", "#6A5CFF"),
        "stroke": "#2A0B2E", "stroke_width": 2,
        "shadow": ("#000000", 0.5, 8), "glow": ("#FF7BC0", 0.4, 12),
        "animation": "pop", "y": 0.46, "tracking": 0.02,
    },
    "holographic": {
        "label": "Holographic",
        "gradient": ("#A6F7FF", "#FFB3F0", "#C8FF55"),
        "stroke": "#101B22", "stroke_width": 2,
        "shadow": ("#000000", 0.4, 6), "glow": ("#B9F3FF", 0.55, 12),
        "animation": "wave", "y": 0.46, "tracking": 0.04,
    },
    "minimal": {
        "label": "Minimal",
        "gradient": ("#FFFFFF", "#FFFFFF", "#F0F0F0"),
        "stroke": None, "stroke_width": 0,
        "shadow": ("#000000", 0.45, 12), "glow": None,
        "animation": "fade_up", "y": 0.5, "tracking": 0.0,
    },
    # --- AE LIKE TEXT PACK (MD JONAYET), ported from Alight Motion XML ---
    "ridge_red_3d": {
        "label": "Ridge Red 3D (AE pack)",
        # ridges2 grey->red noise fill + white edge glow + red drop shadow
        "gradient": ("#FF5A5A", "#323232", "#FF1A1A", "#3A3A3A", "#8A0000"),
        "stroke": "#FFFFFF", "stroke_width": 1,
        "shadow": ("#FF0000", 0.44, 8), "glow": ("#FFFFFF", 0.6, 9),
        "animation": "scatter_in", "y": 0.46, "tracking": 0.07,
    },
    "stark_thunder": {
        "label": "Stark Thunder (AE pack)",
        "gradient": ("#FF7070", "#323232", "#FF4444", "#2A2A2A", "#7A1010"),
        "stroke": "#FFFFFF", "stroke_width": 1,
        "shadow": ("#F4B446", 0.44, 10), "glow": ("#FFFFFF", 0.55, 10),
        "animation": "bend_snap", "y": 0.46, "tracking": 0.04,
    },
    "ridge_amber": {
        "label": "Ridge Amber (AE pack)",
        "gradient": ("#FFFFFF", "#E8B060", "#FFFFFF", "#A96200"),
        "stroke": "#1A0E00", "stroke_width": 1,
        "shadow": ("#000000", 0.45, 6), "glow": ("#FFB347", 0.35, 8),
        "animation": "wipe_reveal", "y": 0.47, "tracking": 0.16,
    },
    "ridge_ice": {
        "label": "Ridge Ice (AE pack)",
        "gradient": ("#FFFFFF", "#7FDFFF", "#FFFFFF", "#00C0FF"),
        "stroke": "#001A26", "stroke_width": 1,
        "shadow": ("#000000", 0.45, 6), "glow": ("#00C0FF", 0.4, 9),
        "animation": "wipe_reveal", "y": 0.47, "tracking": 0.16,
    },
    "edge_blue_glow": {
        "label": "Edge Blue Glow (AE pack)",
        # white text, blue edge glow (spread 3), white soft shadow, orange deep glow
        "gradient": ("#FFFFFF", "#FFFFFF", "#EAF4FF"),
        "stroke": "#0088FF", "stroke_width": 2,
        "shadow": ("#FFFFFF", 0.5, 8), "glow": ("#0088FF", 0.95, 20),
        "animation": "reveal_lr", "y": 0.47, "tracking": 0.05,
    },
    "red_punch": {
        "label": "Red Punch (AE pack)",
        "gradient": ("#FF2A2A", "#FF0000", "#C40000"),
        "stroke": "#000000", "stroke_width": 2,
        "shadow": ("#000000", 0.6, 6), "glow": ("#FF0000", 0.45, 10),
        "animation": "stretch_slam", "y": 0.46, "tracking": 0.0,
    },
}

TEXT_STYLES = tuple(STYLES)

_ANIMATIONS = {
    "pop", "slam", "tracking", "fade_up", "blur_in",
    "typewriter", "karaoke", "glitch", "wave", "flip", "burn",
    # AE LIKE TEXT PACK animations
    "scatter_in", "stretch_slam", "wipe_reveal", "bend_snap", "reveal_lr",
}

#: Animations whose glyph order is shuffled (Alight "randomOrder").
_RANDOM_ORDER = {"scatter_in"}

def list_text_styles() -> list[dict[str, str]]:
    """Public style catalogue for ``/api/presets``."""
    return [
        {
            "id": key,
            "label": str(value["label"]),
            "animation": str(value["animation"]),
        }
        for key, value in STYLES.items()
    ]


def plan_text_engine(
    profile: Mapping[str, Any] | None,
    requested: str = "auto",
) -> dict[str, Any]:
    """Decide between the Pillow plate engine and plain ``drawtext``.

    ``auto`` now always renders plates: the hardware tiers no longer downgrade
    quality. ``drawtext`` remains available as an explicit opt-out for callers
    that want the cheap flat path (or for debugging), and is the automatic
    fallback when Pillow or a font is missing.
    """
    mode = str((profile or {}).get("mode") or "").lower()
    choice = str(requested or "auto").strip().lower()
    if choice not in {"auto", "pillow", "drawtext"}:
        choice = "auto"
    engine = "pillow" if choice == "auto" else choice
    return {
        "engine": engine,
        "requested": requested,
        "profile_mode": mode or "unknown",
        "reason": "requested drawtext" if engine == "drawtext" else "pillow plates",
    }


# ---------------------------------------------------------------------------
# Colour / easing helpers
# ---------------------------------------------------------------------------

def _rgb(value: str) -> tuple[int, int, int]:
    text = str(value or "#FFFFFF").strip()
    if text.startswith("0x"):
        text = "#" + text[2:]
    if not text.startswith("#"):
        text = "#FFFFFF"
    text = text[1:]
    if len(text) == 3:
        text = "".join(char * 2 for char in text)
    try:
        return int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16)
    except ValueError:
        return (255, 255, 255)


def _ease_out_cubic(t: float) -> float:
    return 1.0 - (1.0 - t) ** 3


def _ease_out_expo(t: float) -> float:
    return 1.0 if t >= 1.0 else 1.0 - 2 ** (-10 * t)


def _ease_out_back(t: float, overshoot: float = 1.70158) -> float:
    c = overshoot
    return 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


# ---------------------------------------------------------------------------
# Font / glyph rasterising
# ---------------------------------------------------------------------------

def _font(size: int, bold: bool = True):
    from PIL import ImageFont

    from .filter_utils import font_path

    candidates: list[str] = []
    base = str(font_path())
    candidates.append(base)
    lowered = base.lower()
    if bold:
        for stem, bold_name in (
            ("arial.ttf", "arialbd.ttf"),
            ("ariblk.ttf", "ariblk.ttf"),
            ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf"),
        ):
            if stem.lower() in lowered:
                candidates.insert(0, base.replace(stem, bold_name))
    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    try:
        return ImageFont.truetype("arialbd.ttf", size)
    except OSError:
        return ImageFont.load_default()


def _gradient(size: tuple[int, int], stops: Sequence[str]):
    """Vertical multi-stop gradient, top -> bottom."""
    from PIL import Image

    width, height = size
    height = max(1, height)
    image = Image.new("RGBA", (width, height))
    pixels = image.load()
    colors = [_rgb(stop) for stop in stops] or [(255, 255, 255)]
    segments = max(1, len(colors) - 1)
    for y in range(height):
        position = (y / max(1, height - 1)) * segments
        index = min(segments - 1, int(position))
        local = position - index
        start, end = colors[index], colors[min(len(colors) - 1, index + 1)]
        row = (
            int(_lerp(start[0], end[0], local)),
            int(_lerp(start[1], end[1], local)),
            int(_lerp(start[2], end[2], local)),
        )
        for x in range(width):
            pixels[x, y] = (*row, 255)
    return image


def _glyph_tile(char: str, style: Mapping[str, Any], size: int, font):
    """Rasterise one character: gradient/solid fill + stroke, tightly cropped.

    Returns ``{"image", "dx", "dy"}`` where ``dx``/``dy`` are the cropped
    tile's offset from the text origin. Anchoring every glyph by its own bbox
    (instead of centring on the advance width) is what stops capitals, x-height
    letters and descenders from bobbing against each other.
    """
    from PIL import Image, ImageDraw

    pad = int(size * 0.35) + int(style.get("stroke_width") or 0) + 4
    canvas = Image.new("RGBA", (size * 2 + pad * 2, size * 2 + pad * 2), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    origin = (pad, pad)
    draw.text(origin, char, font=font, fill=(255, 255, 255, 255))

    mask = canvas.split()[3]
    box = mask.getbbox() or (0, 0, 1, 1)
    width = max(1, box[2] - box[0])
    height = max(1, box[3] - box[1])
    fill = _gradient((width, height), style.get("gradient") or ("#FFFFFF",))
    fill.putalpha(mask.crop(box))

    tile = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    tile.alpha_composite(fill)

    stroke = style.get("stroke")
    stroke_width = int(style.get("stroke_width") or 0)
    if stroke and stroke_width > 0:
        overlay = Image.new("RGBA", (size * 2 + pad * 2, size * 2 + pad * 2), (0, 0, 0, 0))
        stroke_draw = ImageDraw.Draw(overlay)
        stroke_draw.text(
            origin, char, font=font, fill=(0, 0, 0, 0),
            stroke_width=stroke_width, stroke_fill=(*_rgb(stroke), 255),
        )
        stroke_mask = overlay.split()[3].crop(box)
        tint = Image.new("RGBA", (width, height), (*_rgb(stroke), 255))
        tint.putalpha(stroke_mask)
        merged = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        merged.alpha_composite(tint)
        merged.alpha_composite(tile)
        tile = merged
    return {"image": tile, "dx": box[0] - pad, "dy": box[1] - pad}


def _tint(tile, color: tuple[int, int, int], opacity: float):
    """Colourise an alpha tile (used by shadow/glow/accent passes)."""
    from PIL import Image

    out = Image.new("RGBA", tile.size, (*color, 255))
    alpha = tile.split()[3]
    if opacity < 1.0:
        alpha = alpha.point(lambda value: int(value * max(0.0, min(1.0, opacity))))
    out.putalpha(alpha)
    return out


# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------

def _layout_lines(text: str, font, max_width: int) -> list[list[str]]:
    """Wrap into lines of characters that fit ``max_width``."""
    lines: list[list[str]] = []
    for raw in text.split("\n"):
        words = raw.split(" ")
        current: list[str] = []
        for word in words:
            trial = current + ([" "] if current else []) + list(word)
            width = sum(font.getlength(char) for char in trial)
            if current and width > max_width:
                lines.append(current)
                current = list(word)
            else:
                current = trial
        if current:
            lines.append(current)
    return lines or [[" "]]


def _animation_state(
    animation: str,
    progress: float,
    index: int,
    count: int,
    time: float,
    char: str,
) -> dict[str, float]:
    """Per-glyph transform for one moment of the timeline."""
    state = {
        "dx": 0.0, "dy": 0.0, "sx": 1.0, "sy": 1.0,
        "rotation": 0.0, "alpha": 1.0, "blur": 0.0,
    }
    p = _clamp01(progress)
    if animation == "pop":
        scale = _ease_out_back(min(1.0, p / 0.75))
        state["sx"] = state["sy"] = max(0.01, 0.55 + 0.45 * scale)
        state["alpha"] = _clamp01(p * 3.0)
        state["dy"] = 12.0 * (1.0 - _ease_out_cubic(p))
    elif animation == "slam":
        eased = _ease_out_expo(p)
        state["sx"] = state["sy"] = _lerp(1.62, 1.0, eased)
        state["dy"] = _lerp(-46.0, 0.0, eased)
        state["alpha"] = _clamp01(p * 2.5)
        state["blur"] = _lerp(7.0, 0.0, eased)
    elif animation == "tracking":
        eased = _ease_out_cubic(p)
        state["alpha"] = _clamp01(p * 2.0)
        state["sx"] = _lerp(1.14, 1.0, eased)
        state["dy"] = _lerp(10.0, 0.0, eased)
    elif animation == "fade_up":
        eased = _ease_out_cubic(p)
        state["dy"] = _lerp(26.0, 0.0, eased)
        state["alpha"] = _clamp01(p * 1.8)
    elif animation == "blur_in":
        eased = _ease_out_cubic(p)
        state["blur"] = _lerp(9.0, 0.0, eased)
        state["alpha"] = _clamp01(p * 1.4)
        state["sx"] = state["sy"] = _lerp(1.06, 1.0, eased)
    elif animation == "typewriter":
        state["alpha"] = 1.0 if p > 0 else 0.0
    elif animation == "wave":
        settle = _clamp01(p * 2.0)
        state["alpha"] = settle
        state["dy"] = math.sin(time * 2.4 - index * 0.55) * 14.0 * settle
        state["rotation"] = math.sin(time * 1.9 - index * 0.4) * 0.02 * settle
    elif animation == "flip":
        eased = _ease_out_cubic(p)
        state["sy"] = max(0.02, abs(math.cos((1.0 - eased) * math.pi * 0.5)))
        state["alpha"] = _clamp01(p * 2.2)
    elif animation == "glitch":
        eased = _ease_out_cubic(p)
        state["alpha"] = _clamp01(p * 2.0)
        jitter = 0.0 if p >= 0.999 else math.sin(time * 41.0 + index) * 6.0
        state["dx"] = jitter * (1.0 - eased)
        state["dy"] = 0.0
    elif animation == "burn":
        eased = _ease_out_cubic(p)
        state["alpha"] = _clamp01(p * 1.6)
        state["dy"] = _lerp(-18.0, 0.0, eased)
        state["blur"] = _lerp(5.0, 0.0, eased)
    elif animation == "karaoke":
        state["alpha"] = _clamp01(p * 4.0)
    elif animation == "scatter_in":
        # texttransform offset (0,173) + angle 102 deg, random order, with the
        # 3D-extrude tilt/scale 0.39 -> 1.14 -> 1.0 settle.
        eased = _ease_out_back(min(1.0, p / 0.8), 1.2)
        state["dy"] = _lerp(173.0, 0.0, _ease_out_cubic(p))
        state["rotation"] = _lerp(1.79, 0.0, _ease_out_cubic(p))
        state["sx"] = state["sy"] = max(0.01, _lerp(0.39, 1.0, eased))
        state["alpha"] = _clamp01(p * 2.5)
        state["blur"] = _lerp(4.0, 0.0, _ease_out_cubic(p))
    elif animation == "stretch_slam":
        # scale keys: (0.74,0.74) -> (1.25,0.74) -> (1.19,10.5) -> (0.17,9.2) -> settle
        if p < 0.25:
            k = p / 0.25
            state["sx"], state["sy"] = _lerp(0.17, 1.25, k), _lerp(9.0, 0.74, k)
        else:
            k = _ease_out_back(min(1.0, (p - 0.25) / 0.75))
            state["sx"], state["sy"] = _lerp(1.25, 1.0, k), _lerp(0.74, 1.0, k)
        state["alpha"] = _clamp01(p * 6.0)
    elif animation == "wipe_reveal":
        # letterspacing 0.25 -> 0.02 while a hard wipe reveals left -> right
        eased = _ease_out_expo(p)
        centre = (count - 1) / 2.0
        state["dx"] = (index - centre) * 22.0 * (1.0 - eased)
        state["alpha"] = 1.0 if p > 0.02 else 0.0
    elif animation == "bend_snap":
        # bendwarp 180 -> 0 then a slow cubic-bezier push-in (1.99 -> 2.62 scale)
        eased = _ease_out_expo(p)
        state["rotation"] = _lerp(0.6 if index % 2 else -0.6, 0.0, eased)
        state["sy"] = max(0.05, _lerp(0.2, 1.0, eased))
        push = 1.0 + 0.12 * _clamp01(time / 3.0)
        state["sx"] = push
        state["sy"] *= push
        state["alpha"] = _clamp01(p * 3.0)
    elif animation == "reveal_lr":
        # texttransform end 0.186 -> 1.0: soft left-to-right alpha reveal
        state["alpha"] = _clamp01(p * 1.5)
        state["dx"] = _lerp(-8.0, 0.0, _ease_out_cubic(p))
    return state


# ---------------------------------------------------------------------------
# Main renderer
# ---------------------------------------------------------------------------

def render_text_frames(
    *,
    text: str,
    style: str = "gold_luxe",
    width: int = 1080,
    height: int = 1920,
    fps: int = 30,
    duration: float = 4.0,
    workdir: str | Path,
    font_size: int | None = None,
    beats: Sequence[float] | None = None,
    sync_to_beats: bool = True,
    animation: str | None = None,
    tracking: float | None = None,
    max_chars: int = 90,
) -> dict[str, Any]:
    """Render the premium text layer as an RGBA PNG sequence.

    Returns ``{"frames_dir", "count", "fps", "duration", "render_seconds",
    "style", "animation", "width", "height"}``. Raises :class:`TextEngineError`
    when Pillow/fonts are unavailable so callers can fall back to ``drawtext``.
    """
    try:
        from PIL import Image, ImageDraw, ImageFilter  # noqa: F401
    except ImportError as exc:  # pragma: no cover - Pillow is a base requirement
        raise TextEngineError("Pillow is required for the premium text engine.") from exc

    text = str(text or "").strip()[:max_chars]
    if not text:
        raise TextEngineError("No text to render.")
    preset = STYLES.get(str(style or ""), STYLES["gold_luxe"])
    motion = str(animation or preset.get("animation") or "pop").lower()
    if motion not in _ANIMATIONS:
        motion = "pop"

    fps = max(12, min(60, int(fps)))
    duration = max(0.2, float(duration))
    width = max(240, int(width))
    height = max(240, int(height))
    render_seconds = min(duration, HOLD_SECONDS + 1.2)
    count = max(2, min(MAX_FRAMES, int(round(render_seconds * fps))))

    size = int(font_size or max(28, int(width * 0.115)))
    size = max(16, min(int(height * 0.22), size))
    font = _font(size, bold=True)
    spacing = float(tracking if tracking is not None else preset.get("tracking") or 0.0) * size
    max_line_width = int(width * 0.88)

    lines = _layout_lines(text, font, max_line_width)
    line_height = int(size * 1.16)
    total_height = line_height * len(lines)
    block_y = float(preset.get("y") or 0.46) * height - total_height / 2

    # Flatten to glyph records with their resting positions. Every glyph keeps
    # its word index so karaoke highlighting follows words, not glyph slots
    # (line wrapping must not shift the highlight).
    glyphs: list[dict[str, Any]] = []
    word_cursor = -1
    previous_was_space = True
    for line_index, chars in enumerate(lines):
        line_width = sum(font.getlength(char) for char in chars) + spacing * max(0, len(chars) - 1)
        x = (width - line_width) / 2
        y = block_y + line_index * line_height
        for char in chars:
            advance = font.getlength(char)
            if char == " ":
                previous_was_space = True
            else:
                if previous_was_space:
                    word_cursor += 1
                previous_was_space = False
                glyphs.append(
                    {
                        "char": char,
                        "x": x,
                        "y": y,
                        "advance": advance,
                        "word": word_cursor,
                    }
                )
            x += advance + spacing
    if not glyphs:
        raise TextEngineError("Text has no drawable characters.")

    total_glyphs = len(glyphs)
    beat_list = sorted(float(b) for b in (beats or []) if float(b) >= 0.0)
    words = text.split()

    # Per-glyph start times: beat-locked when beats exist, otherwise staggered.
    stagger = 0.045 if motion in {"typewriter", "karaoke"} else 0.06
    starts: list[float] = []
    for index, glyph in enumerate(glyphs):
        if motion == "typewriter" or motion == "karaoke":
            slot = duration / max(1, total_glyphs)
            starts.append(min(duration - 0.06, index * slot))
        elif sync_to_beats and beat_list:
            starts.append(min(duration - 0.06, beat_list[min(index, len(beat_list) - 1)]))
        else:
            starts.append(min(duration - 0.06, index * stagger))
    if motion in _RANDOM_ORDER and not (sync_to_beats and beat_list):
        import random as _random
        order = list(range(total_glyphs))
        _random.Random(13).shuffle(order)
        starts = [min(duration - 0.06, order[i] * stagger) for i in range(total_glyphs)]
    if motion == "karaoke" and sync_to_beats and beat_list:
        starts = [
            min(duration - 0.06, beat_list[min(index, len(beat_list) - 1)])
            for index in range(total_glyphs)
        ]

    tiles: dict[str, Any] = {}
    for glyph in glyphs:
        char = glyph["char"]
        if char not in tiles:
            tiles[char] = _glyph_tile(char, preset, size, font)

    frames_dir = Path(workdir) / "text-frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    for stale in frames_dir.glob("*.png"):
        stale.unlink(missing_ok=True)

    highlight_color = _rgb(str(preset.get("accent") or "#FFD400"))
    active_word = -1

    for frame_index in range(count):
        time = frame_index / fps
        plate = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        glow_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        shadow_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))

        if motion == "karaoke" and words:
            # Words advance evenly across the render window, or on beats when
            # the caller supplied them.
            if sync_to_beats and beat_list:
                active_word = max(
                    index for index, beat in enumerate(beat_list) if beat <= time
                ) if any(beat <= time for beat in beat_list) else 0
            else:
                slot = max(1e-3, min(duration, HOLD_SECONDS + 1.2) / len(words))
                active_word = min(len(words) - 1, int(time / slot))

        for index, glyph in enumerate(glyphs):
            progress = (time - starts[index]) / 0.42
            state = _animation_state(
                motion, progress, index, total_glyphs, time, glyph["char"]
            )
            if state["alpha"] <= 0.003:
                continue
            entry = tiles[glyph["char"]]
            tile = entry["image"]
            store_width = tile.width
            store_height = tile.height
            scale_x = max(0.02, state["sx"])
            scale_y = max(0.02, state["sy"])
            target_w = max(1, int(tile.width * scale_x))
            target_h = max(1, int(tile.height * scale_y))
            working = tile.resize((target_w, target_h), Image.BICUBIC)
            if abs(state["rotation"]) > 0.001:
                working = working.rotate(
                    math.degrees(state["rotation"]), resample=Image.BICUBIC, expand=True
                )
            if state["blur"] > 0.2:
                working = working.filter(ImageFilter.GaussianBlur(state["blur"]))
            if state["alpha"] < 1.0:
                alpha = working.split()[3].point(
                    lambda value: int(value * state["alpha"])
                )
                working.putalpha(alpha)

            # Anchor at the glyph's real bbox corner inside the line box.
            base_x = glyph["x"] + entry["dx"] * scale_x + state["dx"]
            base_y = glyph["y"] + entry["dy"] * scale_y + state["dy"]
            left = int(round(base_x - (working.width - store_width) / 2))
            top = int(round(base_y - (working.height - store_height) / 2))

            if preset.get("shadow"):
                color, opacity, blur = preset["shadow"]
                shadow = _tint(working, _rgb(color), opacity)
                if blur:
                    shadow = shadow.filter(ImageFilter.GaussianBlur(float(blur) * 0.6))
                offset = int(size * 0.035) + 2
                shadow_layer.alpha_composite(shadow, (left + offset, top + offset))
            if preset.get("glow"):
                color, opacity, blur = preset["glow"]
                glow = _tint(working, _rgb(color), opacity)
                glow = glow.filter(ImageFilter.GaussianBlur(float(blur) * 0.7))
                glow_layer.alpha_composite(glow, (left, top))

            if motion == "karaoke" and active_word >= 0:
                # Recolour only the glyphs of the active word.
                if glyph.get("word") == active_word:
                    working = _tint(working, highlight_color, 1.0)

            plate.alpha_composite(working, (left, top))

        if motion == "glitch" and frame_index % 3 == 0:
            plate = _glitch_slices(plate, frame_index)
            plate = _channel_split(plate, 3 + (frame_index % 4))

        plate.alpha_composite(shadow_layer.filter(ImageFilter.GaussianBlur(1.2)))
        plate.alpha_composite(glow_layer)
        plate.save(frames_dir / f"{frame_index:04d}.png")

    return {
        "frames_dir": str(frames_dir),
        "count": count,
        "fps": fps,
        "render_seconds": round(count / fps, 3),
        "duration": round(duration, 3),
        "hold_seconds": round(max(0.0, duration - count / fps), 3),
        "style": str(style),
        "animation": motion,
        "width": width,
        "height": height,
        "font_size": size,
        "glyphs": total_glyphs,
        "engine": "pillow",
    }


def _glitch_slices(image, seed: int):
    """Offset a few horizontal bands (cheap, reads as a real glitch)."""
    from PIL import Image

    width, height = image.size
    out = image.copy()
    for band in range(3):
        top = int(height * (0.18 + 0.23 * band)) + (seed * 7) % 11
        band_height = max(4, int(height * 0.035))
        strip = image.crop((0, top, width, min(height, top + band_height)))
        shift = int(math.sin(seed * 1.7 + band) * width * 0.02)
        out.paste(strip, (shift, top))
    return out


def _channel_split(image, offset: int):
    """Cyan/red channel offset, the classic chroma-glitch look."""
    from PIL import Image

    red, green, blue, alpha = image.split()
    shifted_r = Image.new("L", image.size, 0)
    shifted_b = Image.new("L", image.size, 0)
    shifted_r.paste(red, (offset, 0))
    shifted_b.paste(blue, (-offset, 0))
    merged = Image.merge("RGBA", (shifted_r, green, shifted_b, alpha))
    return merged
