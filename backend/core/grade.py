"""Colour grading: four pro CC pipelines and the Enhance Suite.

The grading registry is deliberately small and opinionated:

* ``vibrance_glow``      - sharp detail, punchy S-curve, vibrance and glow.
* ``haze_contrast``      - micro-contrast, filmic curve and atmospheric haze.
* ``dark_film_vignette`` - compressed highlights, glow, vignette and grain.
* ``warm_math_glow``     - warm channel balance, strong glow and vignette.

Each preset owns its FFmpeg graph construction here so the filter syntax lives
in one place.  The Enhance Suite (denoise / deband / clarity / halation / grain
/ vignette) can still be layered on top of any CC.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any, Iterable, Mapping

from .media import MediaError, require_binary


# ---------------------------------------------------------------------------
# CC preset registry
# ---------------------------------------------------------------------------

CC_CATEGORIES: list[dict[str, str]] = [
    {"id": "vibrance_glow", "label": "Vibrance Glow"},
    {"id": "haze_contrast", "label": "Haze Contrast"},
    {"id": "dark_film_vignette", "label": "Dark Film Vignette"},
    {"id": "warm_math_glow", "label": "Warm Math Glow"},
]

_CATEGORY_LABELS = {item["id"]: item["label"] for item in CC_CATEGORIES}

# ``eq``/``cb`` are display/planner metadata.  Each preset's pipeline function
# below builds the real FFmpeg graph, translated from the owner's After Effects
# `.ffx` stacks (sharpen / unsharp / looks / curves / glow / vignette).
CC_PRESETS: dict[str, dict[str, Any]] = {
    "vibrance_glow": {
        "label": "Vibrance Glow CC",
        "category": "vibrance_glow",
        "description": (
            "Crisp unsharp detail, punchy exposure/S-curve, boosted "
            "vibrance and a soft screen-blended highlight bloom."
        ),
        "pipeline": "vibrance_glow",
        "eq": {"contrast": 1.18, "brightness": 0.02, "saturation": 1.10},
        "cb": {},
        "params": {"sharpen_intensity": 0.85, "contrast_punch": 1.18, "highlight_glow": 0.22},
        "sliders": [
            {"id": "sharpen_intensity", "label": "Sharpen", "min": 0.0, "max": 2.0, "step": 0.05, "default": 0.85},
            {"id": "contrast_punch", "label": "Contrast Punch", "min": 0.9, "max": 1.5, "step": 0.01, "default": 1.18},
            {"id": "highlight_glow", "label": "Highlight Glow", "min": 0.0, "max": 0.6, "step": 0.01, "default": 0.22},
        ],
    },
    "haze_contrast": {
        "label": "Haze Contrast CC",
        "category": "haze_contrast",
        "description": (
            "Micro-contrast detail with a rich filmic curve and colour grade, "
            "finished with a subtle atmospheric highlight haze."
        ),
        "pipeline": "haze_contrast",
        "eq": {"contrast": 1.16, "brightness": 0.01, "saturation": 1.02},
        "cb": {"rs": -0.03, "bs": 0.05, "rh": 0.06, "gh": 0.02, "bh": -0.04},
        "params": {"sharpen_intensity": 0.90, "filmic_contrast": 1.16, "haze_amount": 0.18},
        "sliders": [
            {"id": "sharpen_intensity", "label": "Sharpen", "min": 0.0, "max": 2.0, "step": 0.05, "default": 0.90},
            {"id": "filmic_contrast", "label": "Filmic Contrast", "min": 0.9, "max": 1.5, "step": 0.01, "default": 1.16},
            {"id": "haze_amount", "label": "Haze", "min": 0.0, "max": 0.5, "step": 0.01, "default": 0.18},
        ],
    },
    "dark_film_vignette": {
        "label": "Dark Film Vignette CC",
        "category": "dark_film_vignette",
        "description": (
            "Dramatic high-contrast film look with compressed highlights, "
            "soft glow, edge vignette and organic film grain."
        ),
        "pipeline": "dark_film_vignette",
        "eq": {"contrast": 1.34, "brightness": -0.02, "saturation": 0.88, "gamma": 0.90},
        "cb": {"rs": -0.04, "bs": 0.04, "rh": -0.03, "bh": 0.03},
        "params": {"highlight_compression": 0.92, "glow_intensity": 0.14, "grain_amount": 6.0},
        "sliders": [
            {"id": "highlight_compression", "label": "Highlight Roll-off", "min": 0.80, "max": 1.0, "step": 0.01, "default": 0.92},
            {"id": "glow_intensity", "label": "Glow", "min": 0.0, "max": 0.4, "step": 0.01, "default": 0.14},
            {"id": "grain_amount", "label": "Film Grain", "min": 0.0, "max": 20.0, "step": 1.0, "default": 6.0},
        ],
    },
    "warm_math_glow": {
        "label": "Warm Math Glow CC",
        "category": "warm_math_glow",
        "description": (
            "Sharp detail with a strong warm highlight glow, golden channel "
            "balance shifts and a deep cinematic vignette."
        ),
        "pipeline": "warm_math_glow",
        "eq": {"contrast": 1.18, "brightness": 0.02, "saturation": 1.10},
        "cb": {
            "rs": 0.06, "bs": -0.03,
            "rm": 0.18, "gm": 0.06, "bm": -0.12,
            "rh": 0.16, "gh": 0.05, "bh": -0.10,
        },
        "params": {"golden_warmth": 1.0, "glow_intensity": 0.30, "vignette_strength": 0.85},
        "sliders": [
            {"id": "golden_warmth", "label": "Golden Warmth", "min": 0.0, "max": 1.5, "step": 0.05, "default": 1.0},
            {"id": "glow_intensity", "label": "Glow", "min": 0.0, "max": 0.6, "step": 0.01, "default": 0.30},
            {"id": "vignette_strength", "label": "Vignette", "min": 0.0, "max": 1.2, "step": 0.05, "default": 0.85},
        ],
    },
}

DEFAULT_CC_PRESET = "vibrance_glow"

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


def _number(value: Any, default: float, low: float, high: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if number != number:
        return default
    return max(low, min(high, number))


def get_cc_preset(preset_id: str | None) -> dict[str, Any]:
    """Return a preset by id, falling back to the default preset."""
    return CC_PRESETS.get(str(preset_id or ""), CC_PRESETS[DEFAULT_CC_PRESET])


def is_cc_preset(preset_id: str | None) -> bool:
    return str(preset_id or "") in CC_PRESETS


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", value.strip().lower()).strip("_")


def resolve_cc_name(value: str | None) -> str:
    """Resolve an id or human CC name (``Vibrance Glow``) to a preset id.

    Accepts the exact id, the display label, a slugged label, or the label
    with/without the trailing ``CC``.  Returns ``""`` when nothing matches.
    """
    text = str(value or "").strip()
    if not text:
        return ""
    lowered = text.lower()
    slug = _slug(text)
    if lowered in CC_PRESETS:
        return lowered
    if slug in CC_PRESETS:
        return slug
    for preset_id, preset in CC_PRESETS.items():
        label = str(preset.get("label") or "")
        label_slug = _slug(label)
        candidates = {label.lower(), label_slug}
        if label.lower().endswith(" cc"):
            candidates.add(label.lower()[:-3].strip())
        if slug.endswith(" cc"):
            candidates.add(slug[:-3].strip())
        if lowered in candidates or slug in candidates:
            return preset_id
    return ""


def get_cc_preset_params(preset_id: str = DEFAULT_CC_PRESET) -> dict[str, Any]:
    """Return the raw data for one preset (never ``None``)."""
    return dict(get_cc_preset(preset_id))


def normalize_cc_params(preset_id: str | None, params: Mapping[str, Any] | None) -> dict[str, float]:
    """Clamp user slider values to the preset's declared range."""
    preset = get_cc_preset(preset_id)
    values = dict(preset.get("params") or {})
    if isinstance(params, Mapping):
        for slider in preset.get("sliders") or ():
            key = str(slider.get("id") or "")
            if not key or key not in params:
                continue
            values[key] = _number(
                params.get(key), float(slider.get("default", values.get(key, 0.0))),
                float(slider.get("min", 0.0)), float(slider.get("max", 1.0)),
            )
    return {key: float(value) for key, value in values.items()}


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
    """Return the four presets for the API/UI, in category order."""
    order = {item["id"]: index for index, item in enumerate(CC_CATEGORIES)}
    presets = [
        {
            "id": preset_id,
            "label": str(preset.get("label") or preset_id.replace("_", " ").title()),
            "category": str(preset.get("category") or ""),
            "category_label": _CATEGORY_LABELS.get(str(preset.get("category")), "Other"),
            "description": str(preset.get("description") or ""),
            "enhancers": [],
            "params": dict(preset.get("params") or {}),
            "sliders": [dict(item) for item in (preset.get("sliders") or ())],
        }
        for preset_id, preset in CC_PRESETS.items()
    ]
    presets.sort(key=lambda item: (order.get(item["category"], 99), item["id"]))
    return presets


def _eq_filter(eq_src: Mapping[str, Any], intensity: float) -> str:
    parts = [
        f"{key}={_fmt(_blend(eq_src[key], _EQ_NEUTRAL[key], intensity))}"
        for key in _EQ_ORDER
        if key in eq_src
    ]
    return ("eq=" + ":".join(parts)) if parts else ""


def _cb_filter(cb_src: Mapping[str, Any], intensity: float) -> str:
    parts = [
        f"{key}={_fmt(_blend(cb_src[key], 0.0, intensity))}"
        for key in _CB_ORDER
        if key in cb_src and float(cb_src[key]) != 0.0
    ]
    return ("colorbalance=" + ":".join(parts)) if parts else ""


def _base_cc_filter(preset_id: str, intensity: float) -> str:
    """Build the plain eq/colorbalance chain for a preset."""
    preset = get_cc_preset(preset_id)
    return ",".join(part for part in (
        _eq_filter(preset.get("eq") or {}, intensity),
        _cb_filter(preset.get("cb") or {}, intensity),
    ) if part)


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
        "format=gbrp,split[hl_base][hl_hl];"
        "[hl_hl]curves=master='0/0 0.72/0 1/1',gblur=sigma="
        f"{_fmt(sigma)}[hl_glow];"
        "[hl_glow]colorbalance=rm=0.08:bm=-0.03[hl_warm];"
        f"[hl_base][hl_warm]blend=all_mode=screen:all_opacity={_fmt(opacity)}"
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
    """Film-style S-curve: hold the toe down, roll the shoulder off."""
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
    """Separate shadow and highlight colour (the classic teal/orange split)."""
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
_SECONDARY_MODES: dict[str, str] = {
    "skin": "reds=0.05 -0.03 0.02 0:yellows=0.03 -0.02 0.02 0",
    "sky": "blues=0.01 0.02 0.07 0.01:cyans=0 0.02 0.04 0",
    "foliage": "greens=0.03 0 -0.03 0:yellows=0.02 0 -0.02 0",
    "neon": "magentas=0 0.04 0 0:cyans=0.05 0 0 0",
}


def _secondary_filter(mode: Any) -> str:
    """Secondary colour correction for one colour family."""
    key = str(mode or "").strip().lower()
    if not key or key in {"none", "off"} or not _filter_available("selectivecolor"):
        return ""
    body = _SECONDARY_MODES.get(key)
    if not body:
        return ""
    return f"selectivecolor=correction_method=relative:{body}"


# ---------------------------------------------------------------------------
# The four custom CC pipelines (translated AE .ffx stacks)
# ---------------------------------------------------------------------------

def _vibrance_glow_filters(k: float, params: Mapping[str, float], tone: bool) -> list[str]:
    parts: list[str] = []
    if k <= 0:
        return parts
    p = params or {}
    sharpen = float(p.get("sharpen_intensity", 0.85))
    contrast = float(p.get("contrast_punch", 1.18))
    glow = float(p.get("highlight_glow", 0.22))
    parts.append(_eq_filter({"contrast": contrast, "brightness": 0.02, "saturation": 1.10}, k))
    if _filter_available("vibrance"):
        parts.append(f"vibrance=intensity={_fmt(0.28 * k)}")
    if tone:
        parts.append("curves=master='0/0 0.25/0.22 0.5/0.54 0.8/0.84 1/1'")
    parts.append(f"unsharp=3:3:{_fmt(sharpen * k)}:3:3:0")
    parts.append(
        "split[vib_base][vib_hl];"
        "[vib_hl]curves=master='0/0 0.72/0 1/1',gblur=sigma=18[vib_glow];"
        f"[vib_base][vib_glow]blend=all_mode=screen:all_opacity={_fmt(glow * k)}"
    )
    return parts


def _haze_contrast_filters(k: float, params: Mapping[str, float], tone: bool) -> list[str]:
    parts: list[str] = []
    if k <= 0:
        return parts
    p = params or {}
    sharpen = float(p.get("sharpen_intensity", 0.90))
    contrast = float(p.get("filmic_contrast", 1.16))
    haze = float(p.get("haze_amount", 0.18))
    parts.append(_eq_filter({"contrast": contrast, "brightness": 0.01, "saturation": 1.02}, k))
    parts.append(_cb_filter(
        {"rs": -0.03, "bs": 0.05, "rh": 0.06, "gh": 0.02, "bh": -0.04}, k
    ))
    if tone:
        parts.append("curves=master='0/0.04 0.22/0.18 0.5/0.54 0.78/0.80 1/0.96'")
    parts.append(f"unsharp=3:3:{_fmt(sharpen * k)}:3:3:0")
    parts.append(
        "split[haze_base][haze_hl];"
        "[haze_hl]curves=master='0/0 0.62/0 1/1',gblur=sigma=26,"
        "colorbalance=bs=0.08:bh=0.06[haze_glow];"
        f"[haze_base][haze_glow]blend=all_mode=screen:all_opacity={_fmt(haze * k)}"
    )
    return parts


def _dark_film_vignette_filters(k: float, params: Mapping[str, float], tone: bool) -> list[str]:
    parts: list[str] = []
    if k <= 0:
        return parts
    p = params or {}
    compression = float(p.get("highlight_compression", 0.92))
    glow = float(p.get("glow_intensity", 0.14))
    grain = float(p.get("grain_amount", 6.0))
    parts.append(_eq_filter(
        {"contrast": 1.34, "brightness": -0.02, "saturation": 0.88, "gamma": 0.90}, k
    ))
    parts.append(_cb_filter({"rs": -0.04, "bs": 0.04, "rh": -0.03, "bh": 0.03}, k))
    if tone:
        parts.append(
            "curves=master='0/0 0.18/0.12 0.5/0.49 0.8/0.78 "
            f"1/{_fmt(compression)}'"
        )
    parts.append(f"unsharp=3:3:{_fmt(1.0 * k)}:3:3:0")
    parts.append(
        "split[df_base][df_hl];"
        "[df_hl]curves=master='0/0 0.80/0 1/1',gblur=sigma=16,"
        "colorbalance=rm=0.05:bm=-0.02[df_glow];"
        f"[df_base][df_glow]blend=all_mode=screen:all_opacity={_fmt(glow * k)}"
    )
    parts.append(_vignette_filter(0.78 * k))
    if grain > 0:
        parts.append(f"noise=alls={_fmt(grain)}:allf=t+u")
    return parts


def _warm_math_glow_filters(k: float, params: Mapping[str, float], tone: bool) -> list[str]:
    parts: list[str] = []
    if k <= 0:
        return parts
    p = params or {}
    warmth = float(p.get("golden_warmth", 1.0))
    glow = float(p.get("glow_intensity", 0.30))
    vignette = float(p.get("vignette_strength", 0.85))
    parts.append(_eq_filter({"contrast": 1.18, "brightness": 0.02, "saturation": 1.10}, k))
    parts.append(_cb_filter(
        {
            "rs": 0.06 * warmth, "bs": -0.03 * warmth,
            "rm": 0.18 * warmth, "gm": 0.06 * warmth, "bm": -0.12 * warmth,
            "rh": 0.16 * warmth, "gh": 0.05 * warmth, "bh": -0.10 * warmth,
        },
        k,
    ))
    if tone:
        parts.append("curves=master='0/0 0.22/0.20 0.5/0.55 0.8/0.86 1/1'")
    parts.append(f"unsharp=3:3:{_fmt(1.0 * k)}:3:3:0")
    parts.append(
        "split[warm_base][warm_hl];"
        "[warm_hl]curves=master='0/0 0.72/0 1/1',gblur=sigma=22,"
        "colorbalance=rm=0.15:bm=-0.10[warm_glow];"
        f"[warm_base][warm_glow]blend=all_mode=screen:all_opacity={_fmt(glow * k)}"
    )
    if vignette > 0:
        parts.append(_vignette_filter(vignette * k))
    return parts


_CUSTOM_PIPELINES = {
    "vibrance_glow": _vibrance_glow_filters,
    "haze_contrast": _haze_contrast_filters,
    "dark_film_vignette": _dark_film_vignette_filters,
    "warm_math_glow": _warm_math_glow_filters,
}


# ---------------------------------------------------------------------------
# Public builders
# ---------------------------------------------------------------------------

def build_cc_grade_filter(
    preset_id: str = DEFAULT_CC_PRESET,
    intensity: float = 1.0,
    *,
    params: Mapping[str, Any] | None = None,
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

    ``params`` carries the per-preset sliders (optional per-preset sliders).  Missing or out-of-range values are clamped to the
    preset's declared defaults and bounds.
    """
    k = _clamp_intensity(intensity)
    preset_id = str(preset_id or "")
    if preset_id not in CC_PRESETS:
        preset_id = DEFAULT_CC_PRESET
    look = get_cc_preset(preset_id)
    resolved = normalize_cc_params(preset_id, params)

    denoise = _enhancer_amount(enable_denoise, ENHANCERS["denoise_smooth"]["default"])
    clarity = _enhancer_amount(enable_4k_clarity, ENHANCERS["4k_clarity_enhance"]["default"])
    halation = _enhancer_amount(enable_halation, ENHANCERS["highlight_halation"]["default"])
    grain = _enhancer_amount(enable_film_grain, ENHANCERS["film_grain"]["default"])
    vignette = _enhancer_amount(enable_vignette, ENHANCERS["cinematic_vignette"]["default"])
    deband = _enhancer_amount(enable_deband, ENHANCERS["deband_clean"]["default"]) > 0.0

    if str(enable_tone_curve).lower() == "auto":
        tone = True
    else:
        tone = _enhancer_amount(enable_tone_curve, 0.5) > 0.0
    if str(enable_split_tone).lower() == "auto":
        split = k
    else:
        split = _enhancer_amount(enable_split_tone, 0.5)

    chain: list[str] = []

    # Denoise first so later sharpening does not amplify compression noise.
    if denoise:
        chain.append(_denoise_filter(denoise))

    lut = _lut3d_filter(lut_path)
    if lut:
        chain.append(lut)

    pipeline = _CUSTOM_PIPELINES.get(str(look.get("pipeline") or ""))
    if pipeline is not None:
        chain.extend(pipeline(k, resolved, tone))
    else:
        base = _base_cc_filter(preset_id, k)
        if base:
            chain.append(base)
        tone_filter = _tone_curve_filter(split if tone else 0.0)
        if tone_filter:
            chain.append(tone_filter)
        tone_split = _split_tone_filter(look.get("cb") or {}, split)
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
    params: Mapping[str, Any] | None = None,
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
        preset_id, intensity, params=params, secondary=secondary,
        lut_path=lut_path, **flags,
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
        "params": normalize_cc_params(preset_id, params),
        "enhancers": sorted(enabled),
        "filter": graph,
        "output": str(destination),
    }


# ---------------------------------------------------------------------------
# Legacy wrappers (kept for the render pipeline / older callers)
# ---------------------------------------------------------------------------

def _has_cube_lut(lut_path: str) -> bool:
    """Check if a .cube LUT file exists."""
    return Path(lut_path).exists() if lut_path else False


def _cube_to_ffmpeg_eq(lut_path: str) -> str:
    """Convert a .cube LUT path to an FFmpeg lut3d filter string."""
    if not _has_cube_lut(lut_path):
        return ""
    return f"lut3d={lut_path}"


def build_grade_filter(
    style: str = DEFAULT_CC_PRESET,
    lut_path: str = "",
    *,
    enable_halation: bool = False,
    enable_film_grain: bool = False,
    skin_tone_protection: bool = True,
    denoise: bool = True,
) -> str:
    """Build a grade chain for older callers.

    The four CC pipelines are the only looks left, so any unknown legacy
    ``style`` name falls through to ``vibrance_glow``.
    """
    preset_id = style if style in CC_PRESETS else DEFAULT_CC_PRESET
    parts: list[str] = []
    if denoise:
        parts.append("hqdn3d=1.5:1.5:6:6")
    graph = build_cc_grade_filter(
        preset_id, 1.0, lut_path=lut_path,
        enable_halation=enable_halation, enable_film_grain=enable_film_grain,
    )
    if graph:
        parts.append(graph)
    if skin_tone_protection:
        parts.append("curves=master='0/0 0.25/0.22 0.5/0.5 0.75/0.78 1/1'")
    parts.append("eq=gamma=0.95")
    return ",".join(parts)


def apply_niche_look(
    input_video: Path,
    output_video: Path,
    style: str = DEFAULT_CC_PRESET,
    lut_path: str = "",
    *,
    enable_halation: bool = False,
    enable_film_grain: bool = False,
    skin_tone_protection: bool = True,
    denoise: bool = True,
    sharpen_cap: float = 0.5,
) -> dict[str, Any]:
    """Apply a CC look to a video file with FFmpeg."""
    require_binary("ffmpeg")
    input_video = Path(input_video)
    output_video = Path(output_video)
    output_video.parent.mkdir(parents=True, exist_ok=True)
    lut_used = _has_cube_lut(lut_path)
    preset_id = style if style in CC_PRESETS else DEFAULT_CC_PRESET
    filter_graph = build_grade_filter(
        preset_id, lut_path,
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
        "style": preset_id,
        "lut_used": lut_used,
        "denoise": denoise,
        "skin_tone_protection": skin_tone_protection,
        "halation": enable_halation,
        "film_grain": enable_film_grain,
        "filter": filter_graph,
        "output": str(output_video),
    }


def get_niche_look_params(style: str = DEFAULT_CC_PRESET) -> dict[str, Any]:
    """Return the data for a CC look (legacy alias)."""
    return dict(get_cc_preset(style))


def list_niche_looks() -> list[dict[str, Any]]:
    """Return the available CC looks for older API clients."""
    return [
        {
            "id": preset["id"],
            "label": preset["label"],
            "description": preset["description"],
            "fallback": "lut3d -> CC pipeline -> vibrance_glow",
        }
        for preset in list_cc_presets()
    ]


__all__ = [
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
    "normalize_cc_params",
    "resolve_cc_name",
    "_clamp_intensity",
]
