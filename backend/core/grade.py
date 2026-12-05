from __future__ import annotations

import math
import subprocess
from pathlib import Path
from typing import Any

from .media import MediaError, require_binary


# Niche look presets: .cube LUT path or FFmpeg eq/colorbalance/curves fallback
NICHE_LOOKS: dict[str, dict[str, str]] = {
    "velocity_punch": {
        "lut": "",
        "eq": "contrast=1.15:saturation=1.3",
        "colorbalance": "rs=0.02:gs=0.0:bs=-0.02",
        "description": "High-energy automotive/phonk: punchy contrast, saturated colors",
    },
    "docu_storytelling": {
        "lut": "",
        "eq": "contrast=1.05:saturation=0.9",
        "colorbalance": "rs=-0.01:gs=0.0:bs=0.01",
        "description": "Documentary/essay: natural, slightly desaturated",
    },
    "saas_motion": {
        "lut": "",
        "eq": "contrast=1.0:saturation=1.0",
        "colorbalance": "rs=0.0:gs=0.0:bs=0.0",
        "description": "SaaS/motion graphics: clean, neutral",
    },
    "anime_amv": {
        "lut": "",
        "eq": "contrast=1.2:saturation=1.4",
        "colorbalance": "rs=0.03:gs=-0.01:bs=-0.03",
        "description": "Anime/gaming AMV: high contrast, vivid colors",
    },
    "cinematic_luxury": {
        "lut": "",
        "eq": "contrast=1.1:saturation=0.85",
        "colorbalance": "rs=-0.02:gs=0.01:bs=0.02",
        "description": "Luxury reels: muted, sophisticated tones",
    },
}

# --- 50 Most-Used CC Presets data-driven registry ---
CC_PRESETS: dict[str, dict[str, Any]] = {
    "obsidian_phonk": {"eq": "contrast=1.25:saturation=0.9:gamma=0.9", "colorbalance": "rs=0.03:gs=-0.02:bs=-0.03", "description": "Crushed blacks, cold steel highlights, deep micro-contrast"},
    "midnight_teal": {"eq": "contrast=1.15:saturation=0.8:gamma=0.95", "colorbalance": "rs=-0.01:gs=0.02:bs=-0.01", "description": "Deep teal shadows, muted highlights, dark mood"},
    "abyss_cobalt": {"eq": "contrast=1.3:saturation=0.7:gamma=0.85", "colorbalance": "rs=-0.02:gs=0.01:bs=0.03", "description": "Deep cobalt/navy shadows, crisp white peaks, low midtone saturation"},
    "blood_moon": {"eq": "contrast=1.4:saturation=0.5:gamma=0.8", "colorbalance": "rs=0.05:gs=-0.01:bs=-0.04", "description": "Desaturated darks with deep crimson/red boost and hard contrast"},
    "shadow_chrome": {"eq": "contrast=1.5:saturation=0.4:gamma=0.7", "colorbalance": "rs=0.01:gs=0.01:bs=0.01", "description": "Metallic silver-grey monochrome-leaning grade with sharp edge clarity"},
    "dark_emerald_noir": {"eq": "contrast=1.2:saturation=0.6:gamma=0.8", "colorbalance": "rs=-0.02:gs=0.03:bs=-0.01", "description": "Moody forest-green shadows, desaturated skin/midtones, dark vignette"},
    "graphite_matte": {"eq": "contrast=1.15:saturation=0.5:gamma=0.85", "colorbalance": "rs=0.0:gs=0.0:bs=0.0", "description": "Lifted charcoal blacks, flat cinematic highlights, cool grey cast"},
    "crimson_night": {"eq": "contrast=1.35:saturation=0.6:gamma=0.75", "colorbalance": "rs=0.06:gs=-0.02:bs=-0.04", "description": "Deep black crush with warm red highlights and cold blue shadows"},
    "cold_steel_4k": {"eq": "contrast=1.4:saturation=0.5:gamma=0.8", "colorbalance": "rs=-0.01:gs=0.02:bs=-0.01", "description": "High-clarity icy blue-grey grade built for car edits and phonk reels"},
    "void_contrast": {"eq": "contrast=1.6:saturation=0.3:gamma=0.5", "colorbalance": "rs=0.0:gs=0.0:bs=0.0", "description": "Extreme S-curve contrast, deep blacks, isolated bright highlights"},
    }
# --- end CC PRESETS registry ---

    "vintage_vhs_90s": {"eq": "contrast=1.0:saturation=0.5:gamma=0.85", "colorbalance": "rs=0.02:gs=-0.03:bs=0.01", "description": "Lifted faded blacks, warm amber cast, soft analog roll-off"},
    "bleach_bypass_cinema": {"eq": "contrast=1.5:saturation=0.2:gamma=0.5", "colorbalance": "rs=0.0:gs=0.0:bs=0.0", "description": "Desaturated, gritty high-contrast silver-retention cinema look"},
    "bw_noir_silver": {"eq": "", "colorbalance": "rs=0.0:gs=0.0:bs=0.0", "description": "High-contrast classic black-and-white with deep blacks and silver highlights"},
    "bw_soft_documentary": {"eq": "", "colorbalance": "rs=0.0:gs=0.0:bs=0.0", "description": "Smooth tonal range monochrome with lifted film shadows"},
    "sepia_archive": {"eq": "contrast=1.0:saturation=0.5:gamma=0.9", "colorbalance": "rs=0.05:gs=-0.03:bs=0.0", "description": "Warm antique bronze/sepia tint with soft faded edges"},
    "retro_70s_sunfade": {"eq": "contrast=1.1:saturation=0.4:gamma=0.8", "colorbalance": "rs=0.04:gs=-0.04:bs=-0.02", "description": "Warm yellow-orange highlights, faded teal shadows, low contrast"},
    "obsidian_phonk": {"eq": "contrast=1.25:saturation=0.9:gamma=0.9", "colorbalance": "rs=0.03:gs=-0.02:bs=-0.03", "description": "Crushed blacks, cold steel highlights, deep micro-contrast"},
    "midnight_teal": {"eq": "contrast=1.15:saturation=0.8:gamma=0.95", "colorbalance": "rs=-0.01:gs=0.02:bs=-0.01", "description": "Deep teal shadows, muted highlights, dark mood"},
    "abyss_cobalt": {"eq": "contrast=1.3:saturation=0.7:gamma=0.85", "colorbalance": "rs=-0.02:gs=0.01:bs=0.03", "description": "Deep cobalt/navy shadows, crisp white peaks, low midtone saturation"},
    "blood_moon": {"eq": "contrast=1.4:saturation=0.5:gamma=0.8", "colorbalance": "rs=0.05:gs=-0.01:bs=-0.04", "description": "Desaturated darks with deep crimson/red boost and hard contrast"},

def _clamp_intensity(intensity: float | None = None) -> float:
    if intensity is None or intensity == 1.0:
        return 1.0
    try:
        val = float(intensity)
    except (TypeError, ValueError):
        val = 1.0
    return max(0.0, min(1.0, val))

def _base_cc_filter(preset_id: str, intensity: float) -> str:
    preset = CC_PRESETS.get(preset_id, CC_PRESETS["obsidian_phonk"])
    intensity = _clamp_intensity(intensity)
    parts: list[str] = []
    eq_str = preset.get("eq", "")
    if eq_str:
        eq_parts = []
        for token in eq_str.split(":"):
            if "=" in token:
                key, val = token.split("=", 1)
                try:
                    num = float(val) * intensity
                    eq_parts.append(f"{key}={num}")
                except ValueError:
                    eq_parts.append(token)
            else:
                eq_parts.append(token)
        parts.append(f"eq={':'.join(eq_parts)}")
    cb_str = preset.get("colorbalance", "")
    if cb_str:
        cb_parts = []
        for token in cb_str.split(":"):
            if "=" in token:
                key, val = token.split("=", 1)
                try:
                    num = float(val) * intensity
                    cb_parts.append(f"{key}={num}")
                except ValueError:
                    cb_parts.append(token)
            else:
                cb_parts.append(token)
        parts.append(f"colorbalance={':'.join(cb_parts)}")
    return ",".join(parts)

def _4k_clarity_enhance(intensity: float) -> str:
    k = _clamp_intensity(intensity)
    return (
        f"unsharp_mask=5:5:{2 * k + 0.5}:{2 * k + 0.5}"
        f",unsharp_mask=5:5:{4 * k + 1.0}:{4 * k + 1.0}"
    )

def _highlight_halation(intensity: float) -> str:
    k = _clamp_intensity(intensity)
    return (
        f"colorchannelmixer=1.3:{0.7*k}:{0.5*k}:0:0.3:{0.4*k}:0.3*k:0:0.3:{0.4*k}:0.3*k:0,"
        f"gblur=sigma={4 * k},"
        f"blend= mode=screen"
    )

def _denoise_smooth(intensity: float) -> str:
    k = _clamp_intensity(intensity)
    return f"hqdn3d={3 * k + 1}:{3 * k + 1}:{6 * k + 3}:{6 * k + 3}"

def _deband_clean() -> str:
    return "deband"

def _film_grain(intensity: float) -> str:
    k = _clamp_intensity(intensity)
    return f"noise=alls={10 * k}:allf=t"

def _cinematic_vignette(intensity: float) -> str:
    k = _clamp_intensity(intensity)
    return f"vignette=D={0.5 * k}:I={0.8 * k}"

def build_cc_grade_filter(
    preset_id: str = "obsidian_phonk",
    intensity: float = 1.0,
    *,
    enable_4k_clarity: bool = False,
    enable_halation: bool = False,
    enable_denoise: bool = True,
    enable_deband: bool = False,
    enable_film_grain: bool = False,
    enable_vignette: bool = False,
) -> str:
    intensity = _clamp_intensity(intensity)
    filter_parts: list[str] = []

    if enable_denoise:
        filter_parts.append(_denoise_smooth(intensity))

    base = _base_cc_filter(preset_id, intensity)
    if base:
        filter_parts.append(base)

    if enable_4k_clarity:
        filter_parts.append(_4k_clarity_enhance(intensity))

    if enable_halation:
        filter_parts.append(_highlight_halation(intensity))

    if enable_deband:
        filter_parts.append(_deband_clean())

    if enable_film_grain:
        filter_parts.append(_film_grain(intensity))

    if enable_vignette:
        filter_parts.append(_cinematic_vignette(intensity))

    return ",".join(filter_parts)

def _has_cube_lut(lut_path: str) -> bool:


def _has_cube_lut(lut_path: str) -> bool:
    """Check if a .cube LUT file exists."""
    return Path(lut_path).exists() if lut_path else False


def _cube_to_ffmpeg_eq(lut_path: str) -> str:
    """Convert a .cube LUT to FFmpeg lut3d filter string.

    Returns an empty string if the LUT file doesn't exist.
    """
    if not _has_cube_lut(lut_path):
        return ""
    return f"lut3d={lut_path}"


def build_grade_filter(
    style: str = "cinematic_luxury",
    lut_path: str = "",
    *,
    enable_halation: bool = False,
    enable_film_grain: bool = False,
    skin_tone_protection: bool = True,
    denoise: bool = True,
) -> str:
    """Build the per-niche FFmpeg filter chain with an explicit fallback chain.

    Order: denoise -> .cube LUT (or eq/colorbalance fallback) -> skin-tone
    protection -> highlight roll-off -> halation -> film grain.
    """
    look = NICHE_LOOKS.get(style, NICHE_LOOKS["cinematic_luxury"])
    filter_parts: list[str] = []
    if denoise:
        filter_parts.append("hqdn3d=1.5:1.5:6:6")
    lut_filter = _cube_to_ffmpeg_eq(lut_path)
    if lut_filter:
        filter_parts.append(lut_filter)
    else:
        eq_str = look.get("eq", "")
        cb_str = look.get("colorbalance", "")
        if eq_str:
            filter_parts.append(f"eq={eq_str}")
        if cb_str:
            filter_parts.append(f"colorbalance={cb_str}")
    if skin_tone_protection:
        filter_parts.append("curves=master='0/0 0.25/0.22 0.5/0.5 0.75/0.78 1/1'")
    filter_parts.append("eq=gamma=0.95")
    if enable_halation:
        filter_parts.append("colorchannelmixer=0.3:0.4:0.3:0:0.3:0.4:0.3:0:0.3:0.4:0.3:0")
    if enable_film_grain:
        filter_parts.append("noise=alls=5:allf=t")
    return ",".join(filter_parts)


def apply_niche_look(
    input_video: Path,
    output_video: Path,
    style: str = "cinematic_luxury",
    lut_path: str = "",
    *,
    enable_halation: bool = False,
    enable_film_grain: bool = False,
    skin_tone_protection: bool = True,
    denoise: bool = True,
    sharpen_cap: float = 0.5,
) -> dict[str, Any]:
    """Apply a per-niche colour grade with fallback chain.

    Order: denoise -> .cube LUT (if present) -> eq/colorbalance ->
    skin-tone protection -> highlight roll-off -> halation -> film grain.

    Every step has an automatic fallback; the pipeline never crashes
    if an optional feature is unavailable.
    """
    require_binary("ffmpeg")

    input_video = Path(input_video)
    output_video = Path(output_video)
    output_video.parent.mkdir(parents=True, exist_ok=True)
    look = NICHE_LOOKS.get(style, NICHE_LOOKS["cinematic_luxury"])
    lut_used = _has_cube_lut(lut_path)
    filter_graph = build_grade_filter(
        style, lut_path,
        enable_halation=enable_halation,
        enable_film_grain=enable_film_grain,
        skin_tone_protection=skin_tone_protection,
        denoise=denoise,
    )

    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-i", str(input_video),
        "-vf", filter_graph,
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "18",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        "-c:a", "copy",
        str(output_video),
    ]
    try:
        subprocess.run(cmd, capture_output=True, timeout=600)
    except subprocess.TimeoutExpired:
        raise MediaError("Grade encode timed out")

    if not output_video.exists() or output_video.stat().st_size == 0:
        raise MediaError("Grade did not produce output")

    return {
        "style": style,
        "lut_used": lut_used,
        "denoise": denoise,
        "skin_tone_protection": skin_tone_protection,
        "halation": enable_halation,
        "film_grain": enable_film_grain,
        "filter": filter_graph,
        "output": str(output_video),
    }


def get_niche_look_params(style: str) -> dict[str, str]:
    """Return the FFmpeg eq/colorbalance params for a niche style."""
    return NICHE_LOOKS.get(style, NICHE_LOOKS["cinematic_luxury"])


def list_niche_looks() -> list[dict[str, str]]:
    """Return the available look presets for the API/UI."""
    return [
        {
            "id": key,
            "label": key.replace("_", " ").title(),
            "description": value.get("description", ""),
            "fallback": "lut3d -> eq/colorbalance -> neutral",
        }
        for key, value in NICHE_LOOKS.items()
    ]


__all__ = [
    "NICHE_LOOKS",
    "CC_PRESETS",
    "build_cc_grade_filter",
    "apply_cc_grade",
    "get_cc_preset_params",
    "list_cc_presets",
    "_clamp_intensity",
]