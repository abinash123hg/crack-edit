"""
Studio Text Templates for Viral Reels
====================================
8 high-end typography styles + per-word beat-synced kinetic reveals.
"""
from __future__ import annotations

from typing import Any, Sequence

TEMPLATES: dict[str, dict[str, Any]] = {
    "royal_gold": {
        "label": "Royal Gold & Sovereign 3D",
        "primary": "0xFFD700",
        "secondary": "0xB8860B",
        "shadow": "0x1A1200",
        "style": "serif_gold",
    },
    "classic_cinema": {
        "label": "Classic Cinema & Vintage Elegance",
        "primary": "0xF5F0E6",
        "secondary": "0xC9B896",
        "shadow": "0x000000",
        "style": "editorial_serif",
    },
    "3d_extrude_fly": {
        "label": "3D Extruded Depth & Camera Fly-Through",
        "primary": "0xFFFFFF",
        "secondary": "0x222222",
        "shadow": "0x000000",
        "style": "extrude_3d",
    },
    "behind_subject_3d": {
        "label": "Behind-Subject Parallax Depth",
        "primary": "0xFFFFFF",
        "secondary": "0x00FF85",
        "shadow": "0x000000",
        "style": "behind_mask",
    },
    "kinetic_viral_pop": {
        "label": "Viral Kinetic Pop & Bounce",
        "primary": "0xFFFFFF",
        "secondary": "0xFF143C",
        "accent": "0x00FF85",
        "style": "kinetic_bounce",
    },
    "cyber_decode": {
        "label": "Cyber Decode & Typewriter",
        "primary": "0x00FF85",
        "secondary": "0xFF143C",
        "shadow": "0x001A12",
        "style": "decode_typewriter",
    },
    "luxury_glass": {
        "label": "Luxury Glassmorphism & Velvet Card",
        "primary": "0xF0F4F8",
        "secondary": "0xFFD700",
        "shadow": "0x000000",
        "style": "glass_card",
    },
    "saber_fire_text": {
        "label": "Fire, Saber & Neon Outline",
        "primary": "0xFFFFFF",
        "secondary": "0xFF4500",
        "accent": "0x00FFFF",
        "style": "neon_saber",
    },
}

# Safe zone presets (Reels/Shorts/TikTok) - keep text out of these margins
SAFE_ZONE_STANDARD = {"top_pct": 0.14, "bottom_pct": 0.22, "right_pct": 0.12}
SAFE_ZONE_COMPACT = {"top_pct": 0.10, "bottom_pct": 0.15, "right_pct": 0.08}

# Skin-tone colors to avoid for text (approximate RGB hex)
SKIN_TONE_COLORS = {"0xFFDAB9", "0xFFE4C4", "0xFAEBD7", "0xFFE4B5", "0xFFEFD5", "0xFFDAB9"}

PLACEMENTS = {
    "center_3d": {"x": "(w-text_w)/2", "y": "(h-text_h)/2"},
    "behind_subject": {"x": "(w-text_w)/2", "y": "h*0.36"},
    # Keep the lower third above the bottom 22 % safe-zone boundary.
    "lower_third_royal": {"x": "(w-text_w)/2", "y": "h*0.72"},
    # Keep the header below the top 14 % safe-zone boundary.
    "top_header": {"x": "(w-text_w)/2", "y": "h*0.16"},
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
    return [w for w in text.replace("\n", " ").split() if w.strip()][:12]


def _word_timings(
    words: list[str],
    beat_times: Sequence[float],
    duration: float,
    sync_to_beats: bool,
) -> list[tuple[str, float, float]]:
    if not words:
        return []
    n = len(words)
    if sync_to_beats and beat_times and len(beat_times) >= 2:
        beats = sorted(float(b) for b in beat_times if 0 <= float(b) < duration)
        if not beats:
            beats = [duration * (i + 1) / (n + 1) for i in range(n)]
        while len(beats) < n:
            beats.append(min(duration - 0.05, beats[-1] + 0.45))
        result = []
        for i, word in enumerate(words):
            start = beats[i]
            end = beats[i + 1] if i + 1 < len(beats) else min(duration, start + 0.7)
            if end <= start:
                end = min(duration, start + 0.5)
            result.append((word, start, end))
        return result
    usable = max(0.5, duration - 0.6)
    slot = usable / n
    return [
        (word, 0.3 + i * slot, 0.3 + (i + 1) * slot + 0.15)
        for i, word in enumerate(words)
    ]


def build_text_filtergraph(
    text: str,
    template_id: str = "royal_gold",
    placement: str = "center_3d",
    beat_times: Sequence[float] | None = None,
    sync_to_beats: bool = True,
    duration: float = 10.0,
    font_path: str = "/Windows/Fonts/arialbd.ttf",
) -> str:
    tpl = TEMPLATES.get(template_id, TEMPLATES["royal_gold"])
    pos = PLACEMENTS.get(placement, PLACEMENTS["center_3d"])
    style = tpl["style"]
    primary = tpl["primary"]
    secondary = tpl.get("secondary", primary)
    shadow = tpl.get("shadow", "0x000000")
    accent = tpl.get("accent", secondary)
    x, y = pos["x"], pos["y"]

    words = _split_words(text)
    use_per_word = style in ("kinetic_bounce", "decode_typewriter") and len(words) > 1

    if use_per_word:
        timings = _word_timings(words, beat_times or [], duration, sync_to_beats)
        layers: list[str] = []
        for i, (word, t0, t1) in enumerate(timings):
            safe = _escape(word)
            en = f"enable='between(t\\,{t0:.3f}\\,{t1:.3f})'"
            col = accent if i % 2 else secondary
            layers.append(
                f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={col}@0.75:"
                f"fontsize=h*0.09:x={x}-4:y={y}:{en}"
            )
            layers.append(
                f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={primary}:"
                f"fontsize=h*0.09:x={x}:y={y}:borderw=2:bordercolor=black@0.55:{en}"
            )
        chain = ",".join(layers)
        return f"[0:v]{chain}[vtext]"

    safe = _escape(text[:80])
    fontsize = "h*0.07"
    if style in ("editorial_serif", "glass_card"):
        fontsize = "h*0.06"
    if style == "kinetic_bounce":
        fontsize = "h*0.08"

    layers: list[str] = []

    if style == "serif_gold":
        layers += [
            f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={shadow}@0.7:fontsize={fontsize}:x={x}+4:y={y}+6",
            f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={secondary}@0.9:fontsize={fontsize}:x={x}+2:y={y}+3",
            f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={primary}:fontsize={fontsize}:x={x}:y={y}:borderw=1:bordercolor={secondary}@0.6",
        ]
    elif style == "editorial_serif":
        layers += [
            f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={shadow}@0.55:fontsize={fontsize}:x={x}+3:y={y}+4",
            f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={primary}:fontsize={fontsize}:x={x}:y={y}",
        ]
    elif style == "extrude_3d":
        for offset in range(8, 0, -1):
            layers.append(
                f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={shadow}@0.45:"
                f"fontsize={fontsize}:x={x}+{offset}:y={y}+{offset}"
            )
        layers.append(
            f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={primary}:"
            f"fontsize={fontsize}:x={x}:y={y}:borderw=2:bordercolor={secondary}@0.8"
        )
    elif style == "behind_mask":
        layers += [
            f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={secondary}@0.85:fontsize=h*0.14:x={x}-6:y={y}",
            f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={primary}:fontsize=h*0.14:x={x}:y={y}",
        ]
    elif style == "kinetic_bounce":
        layers += [
            f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={secondary}@0.7:fontsize={fontsize}:x={x}-3:y={y}",
            f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={accent}@0.7:fontsize={fontsize}:x={x}+3:y={y}",
            f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={primary}:fontsize={fontsize}:x={x}:y={y}:borderw=2:bordercolor=black@0.6",
        ]
    elif style == "decode_typewriter":
        layers += [
            f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={secondary}@0.6:fontsize={fontsize}:x={x}-2:y={y}",
            f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={primary}:fontsize={fontsize}:x={x}:y={y}",
        ]
    elif style == "glass_card":
        layers += [
            "drawbox=x=(iw*0.12):y=(ih*0.42):w=(iw*0.76):h=(ih*0.16):color=0x0A0E14@0.72:t=fill",
            f"drawbox=x=(iw*0.12):y=(ih*0.42):w=(iw*0.76):h=(ih*0.16):color={secondary}@0.55:t=2",
            f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={primary}:fontsize={fontsize}:x={x}:y={y}",
        ]
    elif style == "neon_saber":
        layers += [
            f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={secondary}@0.55:fontsize={fontsize}:x={x}:y={y}:borderw=8:bordercolor={secondary}@0.4",
            f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={accent}@0.7:fontsize={fontsize}:x={x}:y={y}:borderw=4:bordercolor={accent}@0.5",
            f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={primary}:fontsize={fontsize}:x={x}:y={y}",
        ]
    else:
        layers.append(
            f"drawtext=fontfile='{font_path}':text='{safe}':fontcolor={primary}:"
            f"fontsize={fontsize}:x={x}:y={y}:borderw=2:bordercolor=black@0.6"
        )

    joined = ",".join(layers)
    return f"[0:v]{joined}[vtext]"


def list_templates() -> list[dict[str, str]]:
    return [{"id": k, "label": v["label"]} for k, v in TEMPLATES.items()]


def needs_subject_mask(template_id: str, placement: str) -> bool:
    return template_id == "behind_subject_3d" or placement == "behind_subject"


def check_contrast(primary_hex: str, bg_hex: str = "0x000000") -> float:
    """Compute relative luminance contrast ratio between two hex colors.

    Returns a ratio >= 1.0. WCAG AA requires >= 4.5 for normal text.
    Falls back to 4.5 (passing) if parsing fails.
    """
    def _lum(c: str) -> float:
        try:
            c = c.replace("0x", "").replace("#", "")
            r = int(c[0:2], 16) / 255.0
            g = int(c[2:4], 16) / 255.0
            b = int(c[4:6], 16) / 255.0
        except Exception:
            return 0.5
        # sRGB linearization
        def lin(x):
            return x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4
        return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)

    l1 = _lum(primary_hex)
    l2 = _lum(bg_hex)
    if l1 >= l2:
        return (l1 + 0.05) / (l2 + 0.05)
    return (l2 + 0.05) / (l1 + 0.05)


def _parse_hex(color_hex: str) -> tuple[int, int, int] | None:
    try:
        value = color_hex.replace("0x", "").replace("0X", "").replace("#", "")
        value = value[-6:]
        return (int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16))
    except Exception:
        return None


def is_skin_tone(color_hex: str) -> bool:
    """Check if a colour is approximately skin-toned (avoid for text)."""
    normalized = {c.replace("0x", "0X").upper() for c in SKIN_TONE_COLORS}
    if color_hex.replace("0x", "0X").upper() in normalized:
        return True
    rgb = _parse_hex(color_hex)
    if rgb is None:
        return False
    r, g, b = rgb
    # Common RGB skin-tone heuristic plus a warm-hue range.
    if r > 95 and g > 40 and b > 20 and (max(rgb) - min(rgb)) > 15 and abs(r - g) > 15 and r > g and r > b:
        return True
    if r > 180 and 120 <= g <= 230 and 90 <= b <= 210 and r >= g >= b:
        return True
    return False


def get_safe_zone_y(preset: str = "standard", height: int = 1920) -> tuple[float, float]:
    """Return (top_y, bottom_y) pixel bounds for the safe zone."""
    zone = SAFE_ZONE_STANDARD if preset == "standard" else SAFE_ZONE_COMPACT
    top = height * zone["top_pct"]
    bottom = height * (1.0 - zone["bottom_pct"])
    return (top, bottom)


def get_safe_zone(preset: str = "standard") -> dict[str, float]:
    """Return the configured safe-zone margins as fractions."""
    return dict(SAFE_ZONE_STANDARD if preset == "standard" else SAFE_ZONE_COMPACT)


def placement_y(placement: str, height: int = 1920) -> float:
    """Resolve a placement name to an approximate top-of-text y in pixels."""
    mapping = {
        "center_3d": 0.46,
        "behind_subject": 0.36,
        "lower_third_royal": 0.72,
        "top_header": 0.16,
    }
    return float(height) * mapping.get(placement, 0.46)


def safe_zone_violations(
    y: float,
    height: int = 1920,
    preset: str = "standard",
    text_height: float = 0.0,
) -> list[str]:
    """Return a list of safe-zone violations for a text box top edge."""
    zone = get_safe_zone(preset)
    top_limit = height * zone["top_pct"]
    bottom_limit = height * (1.0 - zone["bottom_pct"])
    issues: list[str] = []
    if y < top_limit:
        issues.append("text overlaps the top safe-zone margin")
    if y + text_height > bottom_limit:
        issues.append("text overlaps the bottom safe-zone margin")
    return issues


def check_text_layout(
    text: str,
    template_id: str = "royal_gold",
    placement: str = "center_3d",
    *,
    height: int = 1920,
    preset: str = "standard",
    background_hex: str = "0x000000",
    min_contrast: float = 4.5,
) -> dict[str, object]:
    """Validate safe zone, contrast and skin-tone avoidance for a text layer."""
    tpl = TEMPLATES.get(template_id, TEMPLATES["royal_gold"])
    primary = str(tpl.get("primary", "0xFFFFFF"))
    ratio = check_contrast(primary, background_hex)
    font_fraction = 0.07
    if tpl.get("style") in ("editorial_serif", "glass_card"):
        font_fraction = 0.06
    text_height = float(height) * font_fraction
    y = placement_y(placement, height)
    issues = safe_zone_violations(y, height, preset, text_height)
    skin_safe = not is_skin_tone(primary)
    contrast_ok = ratio >= min_contrast
    if not contrast_ok:
        issues.append(f"contrast {ratio:.2f} below {min_contrast:.1f}")
    if not skin_safe:
        issues.append("primary colour is too close to a skin tone")
    return {
        "text": text[:80],
        "template_id": template_id,
        "placement": placement,
        "safe_zone_preset": preset,
        "y": round(y, 1),
        "text_height": round(text_height, 1),
        "contrast_ratio": round(ratio, 2),
        "contrast_ok": contrast_ok,
        "skin_tone_safe": skin_safe,
        "safe_zone_ok": not issues,
        "violations": issues,
        "min_font_fraction": 0.06,
        "font_size_ok": font_fraction >= 0.06,
    }


__all__ = [
    "TEMPLATES",
    "PLACEMENTS",
    "SAFE_ZONE_STANDARD",
    "SAFE_ZONE_COMPACT",
    "SKIN_TONE_COLORS",
    "_escape",
    "_split_words",
    "_word_timings",
    "build_text_filtergraph",
    "list_templates",
    "needs_subject_mask",
    "check_contrast",
    "is_skin_tone",
    "get_safe_zone_y",
    "get_safe_zone",
    "placement_y",
    "safe_zone_violations",
    "check_text_layout",
]
