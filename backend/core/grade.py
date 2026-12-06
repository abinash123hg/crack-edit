"""Colour grading: per-niche looks, 50 CC presets and the Enhance Suite.

Three layers live here:

* ``NICHE_LOOKS`` - the original five per-niche fallbacks (kept stable).
* ``CC_PRESETS`` - the 50 most-used editor CCs, grouped in five categories and
  scaled by a single ``intensity`` value in ``0.0 .. 1.0``.
* ``ENHANCERS`` - six composable quality controls that stack on any preset.

Presets are plain data. Every FFmpeg filter string is generated here, so the
syntax is defined once instead of being copy-pasted per preset.
"""
from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any, Iterable, Mapping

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


# ---------------------------------------------------------------------------
# CC preset registry
# ---------------------------------------------------------------------------

CC_CATEGORIES: list[dict[str, str]] = [
    {"id": "dark_moody_phonk", "label": "Dark, Moody & Phonk"},
    {"id": "gaming_4k", "label": "Gaming, Fragmovie & High-Contrast 4K"},
    {"id": "anime_amv", "label": "Anime / AMV & Velocity Edits"},
    {"id": "cinematic_social", "label": "Cinematic Reels, Vlogs & Social Viral"},
    {"id": "film_vintage", "label": "Film Emulation, Vintage & Retro"},
]

_CATEGORY_LABELS = {item["id"]: item["label"] for item in CC_CATEGORIES}

# ``eq`` values are absolute targets; ``intensity`` blends each one from its
# neutral value (contrast 1.0, saturation 1.0, brightness 0.0, gamma 1.0).
# ``cb`` is FFmpeg colorbalance: rs/gs/bs shadows, rm/gm/bm midtones,
# rh/gh/bh highlights, each in -1.0 .. 1.0.
CC_PRESETS: dict[str, dict[str, Any]] = {
    # -- 1. Dark, Moody & Phonk ------------------------------------------------
    "obsidian_phonk": {
        "label": "Obsidian Phonk", "category": "dark_moody_phonk",
        "description": "Crushed blacks, cold steel highlights, deep micro-contrast",
        "eq": {"contrast": 1.28, "saturation": 0.88, "gamma": 0.92},
        "cb": {"rs": 0.02, "bs": -0.02, "rh": -0.03, "bh": 0.05},
    },
    "midnight_teal": {
        "label": "Midnight Teal", "category": "dark_moody_phonk",
        "description": "Deep teal shadows, muted highlights, dark mood",
        "eq": {"contrast": 1.15, "saturation": 0.82, "gamma": 0.96},
        "cb": {"rs": -0.06, "gs": 0.05, "bs": 0.04, "rh": -0.02, "bh": 0.02},
    },
    "abyss_cobalt": {
        "label": "Abyss Cobalt", "category": "dark_moody_phonk",
        "description": "Deep cobalt/navy shadows, crisp white peaks, low midtone saturation",
        "eq": {"contrast": 1.30, "saturation": 0.70, "gamma": 0.86},
        "cb": {"rs": -0.05, "bs": 0.10, "rh": 0.01, "bh": 0.04},
    },
    "blood_moon": {
        "label": "Blood Moon", "category": "dark_moody_phonk",
        "description": "Desaturated darks with deep crimson/red boost and hard contrast",
        "eq": {"contrast": 1.42, "saturation": 0.55, "gamma": 0.80},
        "cb": {"rs": 0.10, "gs": -0.04, "bs": -0.06, "rh": 0.08, "bh": -0.05},
    },
    "shadow_chrome": {
        "label": "Shadow Chrome", "category": "dark_moody_phonk",
        "description": "Metallic silver-grey monochrome-leaning grade with sharp edge clarity",
        "eq": {"contrast": 1.45, "saturation": 0.35, "gamma": 0.78},
        "cb": {"rs": 0.01, "gs": 0.01, "bs": 0.02, "rh": 0.02, "gh": 0.02, "bh": 0.03},
    },
    "dark_emerald_noir": {
        "label": "Dark Emerald Noir", "category": "dark_moody_phonk",
        "description": "Moody forest-green shadows, desaturated skin/midtones, dark vignette",
        "eq": {"contrast": 1.20, "saturation": 0.62, "gamma": 0.82},
        "cb": {"rs": -0.04, "gs": 0.10, "bs": -0.02, "rh": -0.02, "gh": 0.02},
    },
    "graphite_matte": {
        "label": "Graphite Matte", "category": "dark_moody_phonk",
        "description": "Lifted charcoal blacks, flat cinematic highlights, cool grey cast",
        "eq": {"contrast": 1.08, "brightness": 0.06, "saturation": 0.55, "gamma": 0.90},
        "cb": {"rs": -0.02, "bs": 0.03},
    },
    "crimson_night": {
        "label": "Crimson Night", "category": "dark_moody_phonk",
        "description": "Deep black crush with warm red highlights and cold blue shadows",
        "eq": {"contrast": 1.35, "saturation": 0.68, "gamma": 0.76},
        "cb": {"rs": -0.06, "bs": 0.10, "rh": 0.12, "gh": -0.01, "bh": -0.04},
    },
    "cold_steel_4k": {
        "label": "Cold Steel 4K", "category": "dark_moody_phonk",
        "description": "High-clarity icy blue-grey grade built for car edits and phonk reels",
        "eq": {"contrast": 1.36, "saturation": 0.55, "gamma": 0.84},
        "cb": {"rs": -0.04, "bs": 0.06, "rh": -0.02, "bh": 0.06},
    },
    "void_contrast": {
        "label": "Void Contrast", "category": "dark_moody_phonk",
        "description": "Extreme S-curve contrast, deep blacks, isolated bright highlights",
        "eq": {"contrast": 1.62, "saturation": 0.32, "gamma": 0.62},
        "cb": {},
    },

    # -- 2. Gaming, Fragmovie & High-Contrast 4K ------------------------------
    "valorant_neon": {
        "label": "Valorant Neon", "category": "gaming_4k",
        "description": "Punchy cyan/magenta separation, lifted vibrance, crisp unsharp mask",
        "eq": {"contrast": 1.22, "saturation": 1.32},
        "cb": {"rs": -0.02, "bs": 0.05, "rh": -0.04, "gh": 0.02, "bh": 0.08},
    },
    "4k_crystal_sharp": {
        "label": "4K Crystal Sharp", "category": "gaming_4k",
        "description": "Neutral white balance, S-curve contrast, strong local clarity",
        "eq": {"contrast": 1.18, "saturation": 1.05, "gamma": 1.02},
        "cb": {},
    },
    "hyper_saturation": {
        "label": "Hyper Saturation", "category": "gaming_4k",
        "description": "High-energy montage grade with rich primaries and protected whites",
        "eq": {"contrast": 1.30, "saturation": 1.55},
        "cb": {"rh": 0.02, "gh": 0.02, "bh": 0.02},
    },
    "cyber_glitch_violet": {
        "label": "Cyber Glitch Violet", "category": "gaming_4k",
        "description": "Electric blue/violet split-toning with high contrast",
        "eq": {"contrast": 1.40, "saturation": 1.15},
        "cb": {"rs": -0.05, "gs": -0.04, "bs": 0.12, "rh": 0.08, "gh": -0.03, "bh": 0.10},
    },
    "esports_broadcast": {
        "label": "Esports Broadcast", "category": "gaming_4k",
        "description": "Clean tournament-grade contrast, lifted shadow detail, crisp edges",
        "eq": {"contrast": 1.12, "brightness": 0.03, "saturation": 1.08, "gamma": 1.05},
        "cb": {"rs": -0.02, "bs": 0.02},
    },
    "warzone_tactical": {
        "label": "Warzone Tactical", "category": "gaming_4k",
        "description": "Gritty olive/amber desaturated combat tone with high midtone clarity",
        "eq": {"contrast": 1.25, "saturation": 0.72, "gamma": 0.94},
        "cb": {"rs": 0.04, "gs": 0.05, "bs": -0.05, "rm": 0.04, "gm": 0.03, "bm": -0.04},
    },
    "apex_vibrant": {
        "label": "Apex Vibrant", "category": "gaming_4k",
        "description": "Warm highlights, cool sky blues, high dynamic pop",
        "eq": {"contrast": 1.24, "saturation": 1.28},
        "cb": {"rs": -0.03, "bs": 0.06, "rh": 0.08, "gh": 0.03, "bh": -0.06},
    },
    "neon_overdrive": {
        "label": "Neon Overdrive", "category": "gaming_4k",
        "description": "Boosted cyan, lime, and magenta accents for fast-paced fragmovies",
        "eq": {"contrast": 1.35, "saturation": 1.45},
        "cb": {"rs": -0.06, "gs": 0.06, "bs": 0.10, "rh": 0.02, "gh": 0.10, "bh": -0.02},
    },
    "ultra_hdr_pop": {
        "label": "Ultra HDR Pop", "category": "gaming_4k",
        "description": "Simulated HDR tone-mapping with deep shadows and glowing highlights",
        "eq": {"contrast": 1.50, "saturation": 1.20, "gamma": 0.88},
        "cb": {"rs": -0.02, "bs": 0.02, "rh": 0.04, "gh": 0.03, "bh": 0.04},
    },
    "clean_montage_pro": {
        "label": "Clean Montage Pro", "category": "gaming_4k",
        "description": "Balanced natural colors with extra punch and micro-contrast",
        "eq": {"contrast": 1.15, "brightness": 0.02, "saturation": 1.12},
        "cb": {},
    },

    # -- 3. Anime / AMV & Velocity Edits --------------------------------------
    "amv_dream_glow": {
        "label": "AMV Dream Glow", "category": "anime_amv",
        "description": "Soft highlight bloom, pastel-boosted highlights, deep ink blacks",
        "eq": {"contrast": 1.12, "saturation": 1.25, "gamma": 1.06},
        "cb": {"rh": 0.05, "gh": 0.02, "bh": 0.06},
    },
    "sakura_warmth": {
        "label": "Sakura Warmth", "category": "anime_amv",
        "description": "Soft pink/magenta highlight tint, warm golden midtones, smooth roll-off",
        "eq": {"contrast": 1.08, "saturation": 1.18, "gamma": 1.05},
        "cb": {"rm": 0.06, "gm": -0.01, "bm": 0.02, "rh": 0.07, "gh": 0.01, "bh": 0.03},
    },
    "emerald_aura": {
        "label": "Emerald Aura", "category": "anime_amv",
        "description": "Rich emerald/jade greens with warm skin preservation and crisp line contrast",
        "eq": {"contrast": 1.25, "saturation": 1.30},
        "cb": {"rm": -0.02, "gm": 0.08, "rh": 0.02, "gh": 0.05},
    },
    "velvet_violet": {
        "label": "Velvet Violet", "category": "anime_amv",
        "description": "Deep purple shadows, luminous lavender highlights, glossy contrast curve",
        "eq": {"contrast": 1.30, "saturation": 1.15, "gamma": 0.92},
        "cb": {"rs": 0.02, "gs": -0.05, "bs": 0.10, "rh": 0.06, "bh": 0.08},
    },
    "manga_ink_contrast": {
        "label": "Manga Ink Contrast", "category": "anime_amv",
        "description": "Ultra-crisp line contrast, selective color pop, deep black point",
        "eq": {"contrast": 1.55, "saturation": 1.10, "gamma": 0.85},
        "cb": {},
    },
    "shonen_fire": {
        "label": "Shonen Fire", "category": "anime_amv",
        "description": "Fiery orange/gold highlights, deep warm shadows, high-impact contrast",
        "eq": {"contrast": 1.40, "saturation": 1.35, "gamma": 0.90},
        "cb": {"rs": 0.06, "bs": -0.05, "rh": 0.14, "gh": 0.04, "bh": -0.08},
    },
    "icy_katana": {
        "label": "Icy Katana", "category": "anime_amv",
        "description": "Crisp cyan/white highlights, desaturated background tones, sharp edges",
        "eq": {"contrast": 1.30, "saturation": 0.85, "gamma": 0.94},
        "cb": {"rs": -0.03, "bs": 0.10, "rh": -0.02, "gh": 0.02, "bh": 0.08},
    },
    "sunset_nostalgia_amv": {
        "label": "Sunset Nostalgia AMV", "category": "anime_amv",
        "description": "Warm amber-pink gradient cast with soft lifted shadows",
        "eq": {"contrast": 1.10, "brightness": 0.04, "saturation": 1.10, "gamma": 1.02},
        "cb": {"rm": 0.07, "bm": -0.02, "rh": 0.10, "gh": 0.02, "bh": -0.05},
    },
    "cyber_tokyo_night": {
        "label": "Cyber Tokyo Night", "category": "anime_amv",
        "description": "Neon pink/cyan night city split-tone with deep contrast",
        "eq": {"contrast": 1.42, "saturation": 1.28, "gamma": 0.88},
        "cb": {"rs": -0.05, "gs": -0.04, "bs": 0.12, "rh": 0.12, "bh": 0.10},
    },
    "pastel_cloud": {
        "label": "Pastel Cloud", "category": "anime_amv",
        "description": "Airy lifted shadows, soft candy highlights, gentle low contrast",
        "eq": {"contrast": 1.02, "brightness": 0.08, "saturation": 1.05, "gamma": 1.12},
        "cb": {"rh": 0.05, "gh": 0.02, "bh": 0.05},
    },

    # -- 4. Cinematic Reels, Vlogs & Social Viral -----------------------------
    "teal_and_orange_pro": {
        "label": "Teal & Orange Pro", "category": "cinematic_social",
        "description": "Blockbuster skin-tone isolation with cool cyan shadows",
        "eq": {"contrast": 1.20, "saturation": 1.05},
        "cb": {"rs": -0.06, "bs": 0.07, "rh": 0.10, "gh": 0.03, "bh": -0.06},
    },
    "clean_luxury_reel": {
        "label": "Clean Luxury Reel", "category": "cinematic_social",
        "description": "Bright, airy exposure, clean whites, subtle warm skin glow",
        "eq": {"contrast": 1.06, "brightness": 0.06, "saturation": 1.0, "gamma": 1.04},
        "cb": {"rh": 0.03, "gh": 0.02, "bh": 0.01},
    },
    "golden_hour_glow": {
        "label": "Golden Hour Glow", "category": "cinematic_social",
        "description": "Rich warm sunset tones, creamy highlights, soft shadow warmth",
        "eq": {"contrast": 1.10, "brightness": 0.03, "saturation": 1.15, "gamma": 1.03},
        "cb": {"rm": 0.07, "gm": 0.03, "bm": -0.04, "rh": 0.09, "gh": 0.04, "bh": -0.05},
    },
    "moody_travel_vlog": {
        "label": "Moody Travel Vlog", "category": "cinematic_social",
        "description": "Earthy desaturated greens, warm amber skin tones, rich contrast",
        "eq": {"contrast": 1.28, "saturation": 0.86, "gamma": 0.94},
        "cb": {"rs": 0.02, "gs": 0.03, "bs": -0.03, "rh": 0.04, "gh": 0.02, "bh": -0.02},
    },
    "arctic_clean": {
        "label": "Arctic Clean", "category": "cinematic_social",
        "description": "Crisp cool whites, clean blues, high clarity for tech/desk/car reels",
        "eq": {"contrast": 1.15, "brightness": 0.05, "saturation": 0.90, "gamma": 1.02},
        "cb": {"rs": -0.02, "bs": 0.05, "rh": -0.01, "bh": 0.04},
    },
    "warm_coffee_aesthetic": {
        "label": "Warm Coffee Aesthetic", "category": "cinematic_social",
        "description": "Cozy brown/amber midtones, soft lifted blacks, gentle contrast",
        "eq": {"contrast": 1.08, "brightness": 0.03, "saturation": 0.95, "gamma": 1.04},
        "cb": {"rm": 0.08, "gm": 0.03, "bm": -0.05, "rh": 0.04, "bh": -0.03},
    },
    "sunset_drive": {
        "label": "Sunset Drive", "category": "cinematic_social",
        "description": "Warm magenta-orange highlights with deep indigo shadows",
        "eq": {"contrast": 1.30, "saturation": 1.15, "gamma": 0.90},
        "cb": {"rs": 0.02, "bs": 0.10, "rh": 0.12, "gh": 0.02, "bh": -0.05},
    },
    "editorial_fashion": {
        "label": "Editorial Fashion", "category": "cinematic_social",
        "description": "Neutral-cool skin tones, high-fashion contrast, clean highlights",
        "eq": {"contrast": 1.32, "saturation": 0.72, "gamma": 0.96},
        "cb": {"rs": -0.02, "bs": 0.04, "rh": 0.01, "gh": 0.02, "bh": 0.03},
    },
    "tropical_aqua": {
        "label": "Tropical Aqua", "category": "cinematic_social",
        "description": "Vibrant turquoise/aqua blues and lush warm greens for travel clips",
        "eq": {"contrast": 1.18, "saturation": 1.35},
        "cb": {"rs": -0.04, "gs": 0.06, "bs": 0.09, "gh": 0.04, "bh": 0.02},
    },
    "soft_portrait_skin": {
        "label": "Soft Portrait Skin", "category": "cinematic_social",
        "description": "Smooth highlight roll-off, natural warm skin tones, subtle contrast",
        "eq": {"contrast": 1.05, "brightness": 0.04, "saturation": 1.02, "gamma": 1.06},
        "cb": {"rm": 0.04, "gm": 0.02, "rh": 0.03, "gh": 0.02, "bh": 0.01},
    },

    # -- 5. Film Emulation, Vintage & Retro -----------------------------------
    "kodak_gold_2383": {
        "label": "Kodak Gold 2383", "category": "film_vintage",
        "description": "Classic warm golden highlights, rich teal-green shadows",
        "eq": {"contrast": 1.15, "saturation": 1.08},
        "cb": {"rs": -0.03, "gs": 0.02, "bs": 0.03, "rm": 0.05, "gm": 0.03, "bm": -0.04,
               "rh": 0.05, "gh": 0.03, "bh": -0.03},
    },
    "kodak_portra_400": {
        "label": "Kodak Portra 400", "category": "film_vintage",
        "description": "Natural pastel skin tones, soft contrast, warm airy highlights",
        "eq": {"contrast": 1.06, "brightness": 0.03, "saturation": 0.98, "gamma": 1.05},
        "cb": {"rm": 0.04, "gm": 0.02, "bm": 0.01, "rh": 0.03, "gh": 0.02},
    },
    "cinestill_800t": {
        "label": "CineStill 800T", "category": "film_vintage",
        "description": "Cool tungsten shadows with warm red/amber halation-friendly highlights",
        "eq": {"contrast": 1.18, "saturation": 0.92, "gamma": 0.96},
        "cb": {"rs": -0.05, "bs": 0.08, "rh": 0.10, "gh": 0.02, "bh": -0.04},
    },
    "fuji_superia_400": {
        "label": "Fuji Superia 400", "category": "film_vintage",
        "description": "Crisp greens, slightly magenta shadows, nostalgic film contrast",
        "eq": {"contrast": 1.20, "saturation": 1.06},
        "cb": {"rs": 0.03, "gs": 0.02, "bs": -0.02, "rm": -0.02, "gm": 0.05},
    },
    "vintage_vhs_90s": {
        "label": "Vintage VHS 90s", "category": "film_vintage",
        "description": "Lifted faded blacks, warm amber cast, soft analog roll-off",
        "eq": {"contrast": 1.02, "brightness": 0.07, "saturation": 0.82, "gamma": 1.10},
        "cb": {"rm": 0.06, "gm": 0.02, "bm": -0.04, "rh": 0.05, "bh": -0.02},
    },
    "bleach_bypass_cinema": {
        "label": "Bleach Bypass Cinema", "category": "film_vintage",
        "description": "Desaturated, gritty high-contrast silver-retention cinema look",
        "eq": {"contrast": 1.55, "saturation": 0.30, "gamma": 0.72},
        "cb": {},
    },
    "bw_noir_silver": {
        "label": "BW Noir Silver", "category": "film_vintage",
        "description": "High-contrast classic black-and-white with deep blacks and silver highlights",
        "eq": {"contrast": 1.50, "saturation": 0.0, "gamma": 0.80},
        "cb": {},
    },
    "bw_soft_documentary": {
        "label": "BW Soft Documentary", "category": "film_vintage",
        "description": "Smooth tonal range monochrome with lifted film shadows",
        "eq": {"contrast": 1.08, "brightness": 0.05, "saturation": 0.0, "gamma": 1.08},
        "cb": {},
    },
    "sepia_archive": {
        "label": "Sepia Archive", "category": "film_vintage",
        "description": "Warm antique bronze/sepia tint with soft faded edges",
        "eq": {"contrast": 1.05, "saturation": 0.0, "gamma": 1.02},
        "cb": {"rm": 0.10, "gm": 0.04, "bm": -0.07, "rh": 0.08, "gh": 0.03, "bh": -0.05},
    },
    "retro_70s_sunfade": {
        "label": "Retro 70s Sunfade", "category": "film_vintage",
        "description": "Warm yellow-orange highlights, faded teal shadows, low contrast",
        "eq": {"contrast": 1.0, "brightness": 0.06, "saturation": 0.78, "gamma": 1.08},
        "cb": {"rs": -0.02, "gs": 0.04, "bs": 0.06, "rh": 0.10, "gh": 0.06, "bh": -0.06},
    },
}

DEFAULT_CC_PRESET = "obsidian_phonk"

_EQ_NEUTRAL = {"contrast": 1.0, "brightness": 0.0, "saturation": 1.0, "gamma": 1.0}
_EQ_ORDER = ("contrast", "brightness", "saturation", "gamma")
_CB_ORDER = ("rs", "gs", "bs", "rm", "gm", "bm", "rh", "gh", "bh")


# ---------------------------------------------------------------------------
# Enhance Suite
# ---------------------------------------------------------------------------

ENHANCERS: dict[str, dict[str, Any]] = {
    "4k_clarity_enhance": {
        "label": "4K Clarity", "kind": "amount", "default": 0.6,
        "description": "Multi-scale unsharp mask + micro-contrast for a crisp 4K feel",
    },
    "highlight_halation": {
        "label": "Glow / Halation", "kind": "amount", "default": 0.45,
        "description": "Soft warm highlight bloom (gblur + screen blend)",
    },
    "denoise_smooth": {
        "label": "Denoise", "kind": "amount", "default": 0.35,
        "description": "Light hqdn3d denoise for compressed social/anime footage",
    },
    "deband_clean": {
        "label": "Deband", "kind": "bool", "default": 1.0,
        "description": "FFmpeg deband to kill banding in dark gradients",
    },
    "film_grain": {
        "label": "Film Grain", "kind": "amount", "default": 0.25,
        "description": "Organic luminance grain for film/vintage CCs",
    },
    "cinematic_vignette": {
        "label": "Vignette", "kind": "amount", "default": 0.35,
        "description": "Smooth edge darkening to focus attention on the subject",
    },
}

ENHANCER_ORDER = (
    "denoise_smooth",
    "deband_clean",
    "4k_clarity_enhance",
    "highlight_halation",
    "film_grain",
    "cinematic_vignette",
)

# Short aliases accepted from plans, prompts and the API.
_ENHANCER_ALIASES = {
    "4k": "4k_clarity_enhance",
    "4k_clarity": "4k_clarity_enhance",
    "clarity": "4k_clarity_enhance",
    "sharp": "4k_clarity_enhance",
    "halation": "highlight_halation",
    "glow": "highlight_halation",
    "denoise": "denoise_smooth",
    "deband": "deband_clean",
    "grain": "film_grain",
    "film_grain": "film_grain",
    "vignette": "cinematic_vignette",
}


def canonical_enhancer(name: str) -> str:
    """Map a short enhancer alias to its canonical key (or return it unchanged)."""
    key = str(name or "").strip().lower()
    if key in ENHANCERS:
        return key
    return _ENHANCER_ALIASES.get(key, key)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _clamp_intensity(intensity: float | None = None) -> float:
    """Clamp an intensity to ``0.0 .. 1.0`` (``None`` means full strength)."""
    if intensity is None:
        return 1.0
    try:
        value = float(intensity)
    except (TypeError, ValueError):
        return 1.0
    if value != value:  # NaN
        return 1.0
    return max(0.0, min(1.0, value))


def _fmt(number: float) -> str:
    text = f"{float(number):.4f}".rstrip("0").rstrip(".")
    return text or "0"


def _blend(target: float, neutral: float, intensity: float) -> float:
    return neutral + (float(target) - neutral) * intensity


def _enhancer_amount(value: Any, default: float) -> float:
    """Accept ``True``/``False``/``None`` or a ``0..1`` slider value."""
    if value is None or value is False:
        return 0.0
    if value is True:
        return _clamp_intensity(default)
    try:
        return _clamp_intensity(float(value))
    except (TypeError, ValueError):
        return 0.0


def get_cc_preset(preset_id: str | None) -> dict[str, Any]:
    """Return a preset by id, falling back to the default preset."""
    return CC_PRESETS.get(str(preset_id or ""), CC_PRESETS[DEFAULT_CC_PRESET])


def is_cc_preset(preset_id: str | None) -> bool:
    return str(preset_id or "") in CC_PRESETS


def get_cc_preset_params(preset_id: str = DEFAULT_CC_PRESET) -> dict[str, Any]:
    """Return the raw data for one preset (never ``None``)."""
    return dict(get_cc_preset(preset_id))


def cc_preset_ids() -> list[str]:
    return list(CC_PRESETS)


def list_cc_categories() -> list[dict[str, Any]]:
    """Categories with the preset ids that belong to each one."""
    grouped: dict[str, list[str]] = {item["id"]: [] for item in CC_CATEGORIES}
    for preset_id, preset in CC_PRESETS.items():
        grouped.setdefault(str(preset.get("category")), []).append(preset_id)
    return [
        {"id": item["id"], "label": item["label"], "presets": grouped.get(item["id"], [])}
        for item in CC_CATEGORIES
    ]


def list_cc_presets() -> list[dict[str, Any]]:
    """Return the 50 presets for the API/UI, in category order."""
    order = {item["id"]: index for index, item in enumerate(CC_CATEGORIES)}
    presets = [
        {
            "id": preset_id,
            "label": str(preset.get("label") or preset_id.replace("_", " ").title()),
            "category": str(preset.get("category") or ""),
            "category_label": _CATEGORY_LABELS.get(str(preset.get("category")), "Other"),
            "description": str(preset.get("description") or ""),
            "enhancers": [],
        }
        for preset_id, preset in CC_PRESETS.items()
    ]
    presets.sort(key=lambda item: (order.get(item["category"], 99), item["id"]))
    return presets


def _base_cc_filter(preset_id: str, intensity: float) -> str:
    """Build the plain comma chain for one preset at the given intensity."""
    preset = get_cc_preset(preset_id)
    k = _clamp_intensity(intensity)
    if k <= 0.0:
        return ""
    parts: list[str] = []

    eq_src: Mapping[str, Any] = preset.get("eq") or {}
    eq_parts = [
        f"{key}={_fmt(_blend(eq_src[key], _EQ_NEUTRAL[key], k))}"
        for key in _EQ_ORDER
        if key in eq_src
    ]
    if eq_parts:
        parts.append("eq=" + ":".join(eq_parts))

    cb_src: Mapping[str, Any] = preset.get("cb") or {}
    cb_parts = [
        f"{key}={_fmt(_blend(cb_src[key], 0.0, k))}"
        for key in _CB_ORDER
        if key in cb_src and float(cb_src[key]) != 0.0
    ]
    if cb_parts:
        parts.append("colorbalance=" + ":".join(cb_parts))

    return ",".join(parts)


def _4k_clarity_filter(amount: float) -> str:
    if amount <= 0.0:
        return ""
    coarse = 0.4 + 1.1 * amount
    fine = 0.2 + 0.6 * amount
    return f"unsharp=5:5:{_fmt(coarse)}:5:5:0,unsharp=3:3:{_fmt(fine)}:3:3:0"


def _halation_filter(amount: float) -> str:
    if amount <= 0.0:
        return ""
    sigma = 6.0 + 14.0 * amount
    opacity = 0.12 + 0.5 * amount
    return (
        "split[hl_base][hl_blur];"
        f"[hl_blur]gblur=sigma={_fmt(sigma)}[hl_glow];"
        f"[hl_base][hl_glow]blend=all_mode=screen:all_opacity={_fmt(opacity)}"
    )


def _denoise_filter(amount: float) -> str:
    if amount <= 0.0:
        return ""
    luma = 1.0 + 2.5 * amount
    chroma = 3.0 + 5.0 * amount
    return f"hqdn3d={_fmt(luma)}:{_fmt(luma)}:{_fmt(chroma)}:{_fmt(chroma)}"


def _deband_filter() -> str:
    return "deband=1thr=0.02:2thr=0.02:3thr=0.02:range=16"


def _film_grain_filter(amount: float) -> str:
    if amount <= 0.0:
        return ""
    strength = 2.0 + 12.0 * amount
    return f"noise=alls={int(round(strength))}:allf=t+u"


def _vignette_filter(amount: float) -> str:
    if amount <= 0.0:
        return ""
    # Smaller lens angle = wider vignette = stronger darkening, so start at the
    # FFmpeg default (PI/5) and tighten toward PI/2.8 at full strength.
    angle = 5.0 - 2.2 * amount
    return f"vignette=angle=PI/{_fmt(angle)}"


# ---------------------------------------------------------------------------
# Tone shaping, split toning, LUTs and secondary correction
# ---------------------------------------------------------------------------

def _filter_available(name: str) -> bool:
    """Cached FFmpeg filter probe (delegated to :mod:`optical_flow`)."""
    try:
        from .optical_flow import ffmpeg_has_filter

        return ffmpeg_has_filter(name)
    except Exception:  # pragma: no cover - defensive
        return False


def _tone_curve_filter(amount: float) -> str:
    """Film-style S-curve: hold the toe down, roll the shoulder off.

    ``eq=contrast`` is a linear gain around mid-grey, which clips both ends.
    A master curve moves the quarter tones instead, so shadows keep detail and
    highlights stop at the shoulder - the single biggest "graded" vs "filtered"
    difference in a look.
    """
    a = max(0.0, min(1.0, float(amount)))
    if a <= 0.0:
        return ""
    toe = 0.05 + 0.11 * a
    shoulder = 0.04 + 0.10 * a
    points = (
        f"0/0 0.25/{_fmt(0.25 - toe)} 0.5/0.5 "
        f"0.75/{_fmt(0.75 + shoulder)} 1/1"
    )
    return f"curves=master='{points}'"


def _split_tone_filter(cb: Mapping[str, Any], amount: float) -> str:
    """Separate shadow and highlight colour (the classic teal/orange split).

    ``colorbalance`` only shifts channels; ``colorcontrast`` pushes the opponent
    pairs apart (red-cyan, green-magenta, blue-yellow) while preserving
    lightness, which reads as true split toning instead of a flat colour cast.
    """
    if amount <= 0.0 or not cb or not _filter_available("colorcontrast"):
        return ""

    def shift(highlight: str, shadow: str) -> float:
        return float(cb.get(highlight, 0.0)) - float(cb.get(shadow, 0.0))

    rc = max(-0.6, min(0.6, shift("rh", "rs") * 2.2 * amount))
    gm = max(-0.6, min(0.6, shift("gh", "gm") * 2.2 * amount))
    by = max(-0.6, min(0.6, shift("bh", "bs") * 2.2 * amount))
    if max(abs(rc), abs(gm), abs(by)) < 0.03:
        return ""
    return (
        f"colorcontrast=rc={rc:.3f}:gm={gm:.3f}:by={by:.3f}:pl=0.35"
    )


def _lut3d_filter(lut_path: Any) -> str:
    """Use a real .cube LUT when the caller supplies an existing file."""
    if not lut_path:
        return ""
    path = Path(str(lut_path))
    if not path.exists() or not _filter_available("lut3d"):
        return ""
    safe = str(path).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
    return f"lut3d=file='{safe}'"


#: Secondary corrections: CMYK pushes applied to one colour family only.
#: Values are ``cyan magenta yellow black`` adjustments in relative mode.
_SECONDARY_MODES: dict[str, str] = {
    "skin": "reds=0.05 -0.03 0.02 0:yellows=0.03 -0.02 0.02 0",
    "sky": "blues=0.01 0.02 0.07 0.01:cyans=0 0.02 0.04 0",
    "foliage": "greens=0.03 0 -0.03 0:yellows=0.02 0 -0.02 0",
    "neon": "magentas=0 0.04 0 0:cyans=0.05 0 0 0",
}


def _secondary_filter(mode: Any) -> str:
    """Secondary colour correction for one colour family.

    ``mode`` is ``skin``, ``sky``, ``foliage`` or ``neon``. Unlike a global
    saturation change this leaves every other hue untouched, so skin can be
    calmed without flattening a sunset and a sky can be deepened without
    shifting skin.
    """
    key = str(mode or "").strip().lower()
    if not key or key in {"none", "off"} or not _filter_available("selectivecolor"):
        return ""
    body = _SECONDARY_MODES.get(key)
    if not body:
        return ""
    return f"selectivecolor=correction_method=relative:{body}"


# ---------------------------------------------------------------------------
# Public builders
# ---------------------------------------------------------------------------

def build_cc_grade_filter(
    preset_id: str = DEFAULT_CC_PRESET,
    intensity: float = 1.0,
    *,
    enable_4k_clarity: Any = False,
    enable_halation: Any = False,
    enable_denoise: Any = False,
    enable_deband: Any = False,
    enable_film_grain: Any = False,
    enable_vignette: Any = False,
    enable_tone_curve: Any = "auto",
    enable_split_tone: Any = "auto",
    secondary: Any = None,
    lut_path: Any = None,
) -> str:
    """Return one FFmpeg filter chain for a CC preset plus Enhance Suite parts.

    ``intensity`` (``0.0 .. 1.0``) scales the grade toward neutral. Each
    enhancer accepts ``True``/``False`` or a ``0.0 .. 1.0`` amount; ``True``
    uses the enhancer's default strength. A graph is only as long as the parts
    that were actually enabled, so ``""`` means "no processing".

    Tone controls (documented because they change the look):

    ``enable_tone_curve``
        ``"auto"`` (default) derives an S-curve strength from the preset's own
        contrast, so low-contrast presets stay flat and punchy ones get real
        toe/shoulder shaping. ``True``/``False`` or ``0.0 .. 1.0`` override it.
    ``enable_split_tone``
        ``"auto"`` extracts an opponent-colour split from the preset's
        ``colorbalance`` data. ``False`` disables the extra pass.
    ``secondary``
        ``skin``/``sky``/``foliage``/``neon`` runs a selective-colour pass for
        that one hue family (secondary colour correction).
    ``lut_path``
        Optional ``.cube`` file applied with ``lut3d`` before the numeric grade.
    """
    k = _clamp_intensity(intensity)
    chain: list[str] = []

    denoise = _enhancer_amount(enable_denoise, ENHANCERS["denoise_smooth"]["default"])
    clarity = _enhancer_amount(enable_4k_clarity, ENHANCERS["4k_clarity_enhance"]["default"])
    halation = _enhancer_amount(enable_halation, ENHANCERS["highlight_halation"]["default"])
    grain = _enhancer_amount(enable_film_grain, ENHANCERS["film_grain"]["default"])
    vignette = _enhancer_amount(enable_vignette, ENHANCERS["cinematic_vignette"]["default"])
    deband = _enhancer_amount(enable_deband, ENHANCERS["deband_clean"]["default"]) > 0.0

    look = get_cc_preset(preset_id)
    eq_src: Mapping[str, Any] = look.get("eq") or {}
    cb_src: Mapping[str, Any] = look.get("cb") or {}
    effective_contrast = _blend(float(eq_src.get("contrast", 1.0)), 1.0, k)
    if str(enable_tone_curve).lower() == "auto":
        curve = max(0.0, min(0.9, (effective_contrast - 1.12) * 1.6))
    else:
        curve = _enhancer_amount(enable_tone_curve, 0.5)
    if str(enable_split_tone).lower() == "auto":
        split = k
    else:
        split = _enhancer_amount(enable_split_tone, 0.5)

    # Denoise first so later sharpening does not amplify compression noise.
    if denoise:
        chain.append(_denoise_filter(denoise))

    lut = _lut3d_filter(lut_path)
    if lut:
        chain.append(lut)

    base = _base_cc_filter(preset_id, k)
    if base:
        chain.append(base)

    tone = _tone_curve_filter(curve)
    if tone:
        chain.append(tone)
    tone_split = _split_tone_filter(cb_src, split)
    if tone_split:
        chain.append(tone_split)
    secondary_filter = _secondary_filter(secondary)
    if secondary_filter:
        chain.append(secondary_filter)

    if deband:
        chain.append(_deband_filter())
    if clarity:
        chain.append(_4k_clarity_filter(clarity))
    if halation:
        chain.append(_halation_filter(halation))
    if grain:
        chain.append(_film_grain_filter(grain))
    if vignette:
        chain.append(_vignette_filter(vignette))

    return ",".join(part for part in chain if part)


def apply_cc_grade(
    input_video: str | Path,
    output_video: str | Path,
    preset_id: str = DEFAULT_CC_PRESET,
    intensity: float = 1.0,
    *,
    enhancers: Iterable[str] | None = None,
    secondary: Any = None,
    lut_path: Any = None,
    **enhancer_amounts: Any,
) -> dict[str, Any]:
    """Render ``input_video`` through a CC preset + enhancers with FFmpeg."""
    require_binary("ffmpeg")
    source = Path(input_video)
    destination = Path(output_video)
    if not source.exists():
        raise MediaError(f"Input does not exist: {source}")
    destination.parent.mkdir(parents=True, exist_ok=True)

    enabled = {canonical_enhancer(name) for name in (enhancers or ())}
    flags: dict[str, Any] = {
        "enable_denoise": "denoise_smooth" in enabled,
        "enable_deband": "deband_clean" in enabled,
        "enable_4k_clarity": "4k_clarity_enhance" in enabled,
        "enable_halation": "highlight_halation" in enabled,
        "enable_film_grain": "film_grain" in enabled,
        "enable_vignette": "cinematic_vignette" in enabled,
    }
    for key, value in enhancer_amounts.items():
        key = canonical_enhancer(key)
        if key in ("denoise_smooth",):
            flags["enable_denoise"] = value
        elif key in ENHANCERS:
            flags[f"enable_{key}"] = value

    graph = build_cc_grade_filter(
        preset_id, intensity, secondary=secondary, lut_path=lut_path, **flags
    )
    if not graph:
        raise MediaError("Nothing to grade: intensity is 0 and no enhancers are on.")

    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(source),
        "-vf", graph,
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        "-c:a", "copy",
        str(destination),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    except subprocess.TimeoutExpired as exc:
        raise MediaError("CC grade encode timed out") from exc
    if proc.returncode != 0:
        raise MediaError(f"CC grade encode failed: {(proc.stderr or '').strip()[-400:]}")
    if not destination.exists() or destination.stat().st_size == 0:
        raise MediaError("CC grade did not produce output")

    return {
        "cc_preset": preset_id,
        "intensity": _clamp_intensity(intensity),
        "enhancers": sorted(enabled),
        "filter": graph,
        "output": str(destination),
    }


# ---------------------------------------------------------------------------
# Legacy per-niche grade (unchanged behaviour)
# ---------------------------------------------------------------------------

def _has_cube_lut(lut_path: str) -> bool:
    """Check if a .cube LUT file exists."""
    return Path(lut_path).exists() if lut_path else False


def _cube_to_ffmpeg_eq(lut_path: str) -> str:
    """Convert a .cube LUT path to an FFmpeg lut3d filter string.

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
    except subprocess.TimeoutExpired as exc:
        raise MediaError("Grade encode timed out") from exc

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
    "CC_CATEGORIES",
    "DEFAULT_CC_PRESET",
    "ENHANCERS",
    "ENHANCER_ORDER",
    "build_grade_filter",
    "build_cc_grade_filter",
    "apply_niche_look",
    "apply_cc_grade",
    "canonical_enhancer",
    "cc_preset_ids",
    "get_cc_preset",
    "get_cc_preset_params",
    "get_niche_look_params",
    "is_cc_preset",
    "list_cc_categories",
    "list_cc_presets",
    "list_niche_looks",
    "_clamp_intensity",
]
