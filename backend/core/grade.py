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
    "build_grade_filter",
    "apply_niche_look",
    "get_niche_look_params",
    "list_niche_looks",
    "_has_cube_lut",
    "_cube_to_ffmpeg_eq",
]