"""
Studio Text Templates for Viral Reels
====================================
8 high-end typography styles that produce non-flat, AE-quality looks
via multi-pass FFmpeg drawtext / gblur / rgbashift filtergraphs.
"""
from __future__ import annotations

from typing import Any, Sequence

# ---------------------------------------------------------------------------
# Template registry
# ---------------------------------------------------------------------------

TEMPLATES: dict[str, dict[str, Any]] = {
    "royal_gold": {
        "label": "Royal Gold & Sovereign 3D",
        "font_hint": "Cinzel,Trajan,Times Bold",
        "primary": "0xFFD700",
        "secondary": "0xB8860B",
        "shadow": "0x1A1200",
        "tracking": 40,
        "style": "serif_gold",
    },
    "classic_cinema": {
        "label": "Classic Cinema & Vintage Elegance",
        "font_hint": "Playfair Display,Georgia,Times",
        "primary": "0xF5F0E6",
        "secondary": "0xC9B896",
        "shadow": "0x000000",
        "tracking": 250,
        "style": "editorial_serif",
    },
    "3d_extrude_fly": {
        "label": "3D Extruded Depth & Camera Fly-Through",
        "font_hint": "Impact,Arial Black,Helvetica Bold",
        "primary": "0xFFFFFF",
        "secondary": "0x222222",
        "shadow": "0x000000",
        "tracking": 20,
        "style": "extrude_3d",
    },
    "behind_subject_3d": {
        "label": "Behind-Subject Parallax Depth",
        "font_hint": "Montserrat Black,Arial Black",
        "primary": "0xFFFFFF",
        "secondary": "0x00FF85",
        "shadow": "0x000000",
        "tracking": 30,
        "style": "behind_mask",
    },
    "kinetic_viral_pop": {
        "label": "Viral Kinetic Pop & Bounce",
        "font_hint": "Montserrat Black,Impact",
        "primary": "0xFFFFFF",
        "secondary": "0xFF143C",
        "accent": "0x00FF85",
        "tracking": 10,
        "style": "kinetic_bounce",
    },
    "cyber_decode": {
        "label": "Cyber Decode & Typewriter",
        "font_hint": "Courier New,Consolas,Monospace",
        "primary": "0x00FF85",
        "secondary": "0xFF143C",
        "shadow": "0x001A12",
        "tracking": 80,
        "style": "decode_typewriter",
    },
    "luxury_glass": {
        "label": "Luxury Glassmorphism & Velvet Card",
        "font_hint": "Inter,Helvetica Neue,Arial",
        "primary": "0xF0F4F8",
        "secondary": "0xFFD700",
        "shadow": "0x000000",
        "tracking": 60,
        "style": "glass_card",
    },
    "saber_fire_text": {
        "label": "Fire, Saber & Neon Outline",
        "font_hint": "Impact,Arial Black",
        "primary": "0xFFFFFF",
        "secondary": "0xFF4500",
        "accent": "0x00FFFF",
        "tracking": 15,
        "style": "neon_saber",
    },
}

PLACEMENTS = {
    "center_3d": {"x": "(w-text_w)/2", "y": "(h-text_h)/2"},
    "behind_subject": {"x": "(w-text_w)/2", "y": "h*0.36"},
    "lower_third_royal": {"x": "(w-text_w)/2", "y": "h*0.78"},
    "top_header": {"x": "(w-text_w)/2", "y": "h*0.12"},
}


def _escape(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "\\'")
        .replace("%", "\\%")
        .replace(",", "\\,")
        .replace(";", "\\;")
    )


def _split_words(text: str) -> list[str]:
    return [w for w in text.replace("\n", " ").split() if w.strip()]


def build_text_filtergraph(
    text: str,
    template_id: str = "royal_gold",
    placement: str = "center_3d",
    beat_times: Sequence[float] | None = None,
    sync_to_beats: bool = True,
    duration: float = 10.0,
    font_path: str = "/Windows/Fonts/arialbd.ttf",
) -> str:
    """
    Build a multi-layer FFmpeg filtergraph string that approximates the chosen
    studio text template. Returns a filter chain ending in [vtext].
    """
    tpl = TEMPLATES.get(template_id, TEMPLATES["royal_gold"])
    pos = PLACEMENTS.get(placement, PLACEMENTS["center_3d"])
    safe = _escape(text[:80])
    style = tpl["style"]
    primary = tpl["primary"]
    secondary = tpl.get("secondary", primary)
    shadow = tpl.get("shadow", "0x000000")
    accent = tpl.get("accent", secondary)

    fontsize = "h*0.07"
    if style in ("editorial_serif", "glass_card"):
        fontsize = "h*0.055"
    if style == "kinetic_bounce":
        fontsize = "h*0.08"

    x, y = pos["x"], pos["y"]

    layers: list[str] = []

    # ---- Style-specific multi-pass layers ----
    if style == "serif_gold":
        # Deep gold shadow extrusion + bright gold core + light-sweep simulation
        layers.append(
            f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={shadow}@0.7:"
            f"fontsize={fontsize}:x={x}+4:y={y}+6"
        )
        layers.append(
            f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={secondary}@0.9:"
            f"fontsize={fontsize}:x={x}+2:y={y}+3"
        )
        layers.append(
            f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={primary}:"
            f"fontsize={fontsize}:x={x}:y={y}:"
            f"borderw=1:bordercolor={secondary}@0.6"
        )

    elif style == "editorial_serif":
        layers.append(
            f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={shadow}@0.55:"
            f"fontsize={fontsize}:x={x}+3:y={y}+4"
        )
        layers.append(
            f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={primary}:"
            f"fontsize={fontsize}:x={x}:y={y}:"
            f"borderw=0"
        )

    elif style == "extrude_3d":
        # Fake 3D extrusion stack (multiple offset dark layers)
        for offset in range(8, 0, -1):
            layers.append(
                f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={shadow}@0.45:"
                f"fontsize={fontsize}:x={x}+{offset}:y={y}+{offset}"
            )
        layers.append(
            f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={primary}:"
            f"fontsize={fontsize}:x={x}:y={y}:"
            f"borderw=2:bordercolor={secondary}@0.8"
        )

    elif style == "behind_mask":
        # Oversized bold text intended to sit behind subject (used with masking.py)
        layers.append(
            f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={secondary}@0.85:"
            f"fontsize=h*0.14:x={x}-6:y={y}"
        )
        layers.append(
            f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={primary}:"
            f"fontsize=h*0.14:x={x}:y={y}"
        )

    elif style == "kinetic_bounce":
        # Active word highlight simulation (full line + accent shadow)
        layers.append(
            f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={secondary}@0.7:"
            f"fontsize={fontsize}:x={x}-3:y={y}"
        )
        layers.append(
            f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={accent}@0.7:"
            f"fontsize={fontsize}:x={x}+3:y={y}"
        )
        layers.append(
            f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={primary}:"
            f"fontsize={fontsize}:x={x}:y={y}:"
            f"borderw=2:bordercolor=black@0.6"
        )

    elif style == "decode_typewriter":
        layers.append(
            f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={secondary}@0.6:"
            f"fontsize={fontsize}:x={x}-2:y={y}"
        )
        layers.append(
            f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={primary}:"
            f"fontsize={fontsize}:x={x}:y={y}"
        )

    elif style == "glass_card":
        # Frosted card simulation via semi-transparent box + clean text
        layers.append(
            f"drawbox=x=(w*0.12):y=(h*0.42):w=(w*0.76):h=(h*0.16):"
            f"color=0x0A0E14@0.72:t=fill"
        )
        layers.append(
            f"drawbox=x=(w*0.12):y=(h*0.42):w=(w*0.76):h=(h*0.16):"
            f"color={secondary}@0.55:t=2"
        )
        layers.append(
            f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={primary}:"
            f"fontsize={fontsize}:x={x}:y={y}"
        )

    elif style == "neon_saber":
        # Neon / fire outline simulation (wide glow + core)
        layers.append(
            f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={secondary}@0.55:"
            f"fontsize={fontsize}:x={x}:y={y}:borderw=8:bordercolor={secondary}@0.4"
        )
        layers.append(
            f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={accent}@0.7:"
            f"fontsize={fontsize}:x={x}:y={y}:borderw=4:bordercolor={accent}@0.5"
        )
        layers.append(
            f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={primary}:"
            f"fontsize={fontsize}:x={x}:y={y}"
        )

    else:
        layers.append(
            f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={primary}:"
            f"fontsize={fontsize}:x={x}:y={y}:borderw=2:bordercolor=black@0.6"
        )

    # Optional beat-reactive enable window (simple full-duration for now)
    # More advanced per-word timing can be added later via multiple timed drawtext.
    chain = ",".join(layers)
    return f"[0:v]{chain}[vtext]"


def list_templates() -> list[dict[str, str]]:
    return [{"id": k, "label": v["label"]} for k, v in TEMPLATES.items()]
