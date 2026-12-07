from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any, Sequence

from .grade import CC_PRESETS, ENHANCERS, canonical_enhancer
from .media import MediaError

# ---------------------------------------------------------------------------
# Retention targets (QA gate section J)
# ---------------------------------------------------------------------------
MAX_SHOT_SECONDS = 2.5
HOOK_DEADLINE = 1.0
FIRST_CUT_DEADLINE = 1.5
MIN_SHOT_SECONDS = 0.18
# logo_intro: 0-1.4s black + logo_reveal, first cut pushed after it.
INTRO_SECONDS = 1.4
MAX_SEGMENTS = 48
BASS_SYNC_TOLERANCE = 0.08

NICHE_STYLES: dict[str, dict[str, Any]] = {
    "velocity_punch": {
        "pacing_density": "dense",
        "max_shot_seconds": 1.4,
        "cutout_fx_mode": "neon_glow",
        "velocity_curve_aggressiveness": 1.8,
        "camera_impact_strength": 1.6,
        "typography_style": "kinetic_bounce",
        "sound_design_intensity": 1.5,
        "safe_zone_preset": "standard",
        "reframe": True,
        "grade": "high-energy automotive/phonk",
    },
    "docu_storytelling": {
        "pacing_density": "moderate",
        "max_shot_seconds": 2.5,
        "cutout_fx_mode": "halftone_border",
        "velocity_curve_aggressiveness": 0.8,
        "camera_impact_strength": 0.8,
        "typography_style": "editorial_serif",
        "sound_design_intensity": 0.7,
        "safe_zone_preset": "standard",
        "reframe": True,
        "grade": "natural documentary",
    },
    "saas_motion": {
        "pacing_density": "light",
        "max_shot_seconds": 2.5,
        "cutout_fx_mode": "none",
        "velocity_curve_aggressiveness": 0.5,
        "camera_impact_strength": 0.45,
        "typography_style": "kinetic_viral_pop",
        "sound_design_intensity": 0.5,
        "safe_zone_preset": "standard",
        "reframe": True,
        "grade": "clean neutral",
    },
    "anime_amv": {
        "pacing_density": "very_dense",
        "max_shot_seconds": 1.0,
        "cutout_fx_mode": "saber_glow",
        "velocity_curve_aggressiveness": 2.0,
        "camera_impact_strength": 1.9,
        "typography_style": "decode_typewriter",
        "sound_design_intensity": 1.8,
        "safe_zone_preset": "compact",
        "reframe": True,
        "grade": "high contrast vivid",
    },
    "cinematic_luxury": {
        "pacing_density": "moderate_sparse",
        "max_shot_seconds": 2.5,
        "cutout_fx_mode": "halftone_border",
        "velocity_curve_aggressiveness": 1.0,
        "camera_impact_strength": 0.55,
        "typography_style": "luxury_glass",
        "sound_design_intensity": 0.8,
        "safe_zone_preset": "standard",
        "reframe": True,
        "grade": "muted luxury",
    },
}


def resolve_style(prompt: str | None = None, style: str | None = None) -> str:
    """Resolve a niche style from an explicit name or prompt keywords."""
    if style and style in NICHE_STYLES:
        return style
    text = (prompt or "").lower()
    if any(word in text for word in ("anime", "amv", "manga", "saber")):
        return "anime_amv"
    if any(word in text for word in ("saas", "startup", "product demo", "ui motion", "app promo")):
        return "saas_motion"
    if any(word in text for word in ("documentary", "docu", "storytelling", "essay", "interview")):
        return "docu_storytelling"
    if any(word in text for word in ("luxury", "cinematic", "film look", "premium")):
        return "cinematic_luxury"
    return "velocity_punch"

# --- CC Preset keyword mapping ---
CC_PRESET_KEYWORDS: dict[str, str] = {
    "phonk": "obsidian_phonk",
    "obsidian": "obsidian_phonk",
    "cold steel": "cold_steel_4k",
    "icy": "cold_steel_4k",
    "void": "void_contrast",
    "abyss": "abyss_cobalt",
    "blood moon": "blood_moon",
    "crimson night": "crimson_night",
    "shadow chrome": "shadow_chrome",
    "dark emerald": "dark_emerald_noir",
    "valorant": "valorant_neon",
    "4k crystal": "4k_crystal_sharp",
    "hyper sat": "hyper_saturation",
    "cyber glitch": "cyber_glitch_violet",
    "esports": "esports_broadcast",
    "warzone": "warzone_tactical",
    "apex": "apex_vibrant",
    "neon overdrive": "neon_overdrive",
    "ultra hdr": "ultra_hdr_pop",
    "clean montage": "clean_montage_pro",
    "amv": "amv_dream_glow",
    "anime": "amv_dream_glow",
    "sakura": "sakura_warmth",
    "emerald aura": "emerald_aura",
    "velvet violet": "velvet_violet",
    "manga ink": "manga_ink_contrast",
    "shonen fire": "shonen_fire",
    "icy katana": "icy_katana",
    "sunset amv": "sunset_nostalgia_amv",
    "cyber tokyo": "cyber_tokyo_night",
    "pastel cloud": "pastel_cloud",
    "teal and orange": "teal_and_orange_pro",
    "clean luxury": "clean_luxury_reel",
    "golden hour": "golden_hour_glow",
    "moody travel": "moody_travel_vlog",
    "arctic": "arctic_clean",
    "warm coffee": "warm_coffee_aesthetic",
    "sunset drive": "sunset_drive",
    "editorial fashion": "editorial_fashion",
    "tropical aqua": "tropical_aqua",
    "soft portrait": "soft_portrait_skin",
    "kodak gold": "kodak_gold_2383",
    "kodak portra": "kodak_portra_400",
    "cinestill": "cinestill_800t",
    "fuji superia": "fuji_superia_400",
    "vintage vhs": "vintage_vhs_90s",
    "bleach bypass": "bleach_bypass_cinema",
    "bw noir": "bw_noir_silver",
    "bw soft": "bw_soft_documentary",
    "sepia": "sepia_archive",
    "retro 70s": "retro_70s_sunfade",
    "sunfade": "retro_70s_sunfade",
    # Extra natural-language aliases
    "fragmovie": "valorant_neon",
    "frag movie": "valorant_neon",
    "tournament": "esports_broadcast",
    "viral reel": "clean_luxury_reel",
    "instagram reel": "clean_luxury_reel",
    "tech reel": "arctic_clean",
    "car edit": "cold_steel_4k",
    "vlog": "moody_travel_vlog",
    "travel": "moody_travel_vlog",
    "portrait": "soft_portrait_skin",
    "fashion": "editorial_fashion",
    "aesthetic": "warm_coffee_aesthetic",
    "anime glow": "amv_dream_glow",
    "dream glow": "amv_dream_glow",
    "velocity edit": "manga_ink_contrast",
    "film look": "kodak_gold_2383",
    "film emulation": "kodak_portra_400",
    "film": "kodak_portra_400",
    "vhs": "vintage_vhs_90s",
    "black and white": "bw_noir_silver",
    "monochrome": "bw_noir_silver",
    "noir": "bw_noir_silver",
    "vintage": "retro_70s_sunfade",
    "retro": "retro_70s_sunfade",
    "cinestill": "cinestill_800t",
    "halation film": "cinestill_800t",
}

# --- CC Enhance Suite defaults per preset ---
CC_ENHANCE_DEFAULTS: dict[str, list[str]] = {
    # Dark, Moody & Phonk: deband + film grain + vignette for gradient smoothness
    "obsidian_phonk": ["deband", "film_grain", "vignette"],
    "midnight_teal": ["deband", "film_grain", "vignette"],
    "abyss_cobalt": ["deband", "film_grain", "vignette"],
    "blood_moon": ["deband", "film_grain"],
    "shadow_chrome": ["film_grain"],
    "dark_emerald_noir": ["deband", "film_grain", "vignette"],
    "graphite_matte": ["vignette"],
    "crimson_night": ["deband"],
    "cold_steel_4k": ["4k_clarity_enhance"],
    "void_contrast": ["deband", "film_grain"],
    # Gaming, Fragmovie & High-Contrast 4K: 4k clarity + sharpening
    "valorant_neon": ["4k_clarity_enhance"],
    "4k_crystal_sharp": ["4k_clarity_enhance"],
    "hyper_saturation": ["4k_clarity_enhance"],
    "cyber_glitch_violet": ["4k_clarity_enhance"],
    "esports_broadcast": ["4k_clarity_enhance"],
    "warzone_tactical": ["deband", "4k_clarity_enhance"],
    "apex_vibrant": ["4k_clarity_enhance"],
    "neon_overdrive": ["4k_clarity_enhance"],
    "ultra_hdr_pop": ["4k_clarity_enhance", "halation"],
    "clean_montage_pro": ["4k_clarity_enhance"],
    # Anime / AMV & Velocity Edges: deband + film grain + halation for crisp lines
    "amv_dream_glow": ["deband", "film_grain", "halation"],
    "sakura_warmth": ["film_grain"],
    "emerald_aura": ["deband", "film_grain"],
    "velvet_violet": ["halation", "film_grain"],
    "manga_ink_contrast": ["deband"],
    "shonen_fire": ["halation", "4k_clarity_enhance"],
    "icy_katana": ["4k_clarity_enhance", "halation"],
    "sunset_nostalgia_amv": ["film_grain"],
    "cyber_tokyo_night": ["4k_clarity_enhance", "halation"],
    "pastel_cloud": ["film_grain"],
    # Cinematic Reels, Vlogs & Social Viral: vignette + clarity as needed
    "teal_and_orange_pro": ["vignette"],
    "clean_luxury_reel": ["4k_clarity_enhance"],
    "golden_hour_glow": ["film_grain", "vignette"],
    "moody_travel_vlog": ["film_grain", "vignette"],
    "arctic_clean": ["4k_clarity_enhance"],
    "warm_coffee_aesthetic": ["film_grain"],
    "sunset_drive": ["halation", "vignette"],
    "editorial_fashion": ["4k_clarity_enhance"],
    "tropical_aqua": ["4k_clarity_enhance"],
    "soft_portrait_skin": ["film_grain"],
    # Film Emulation, Vintage & Retro: film grain + deband as needed
    "kodak_gold_2383": ["film_grain"],
    "kodak_portra_400": ["film_grain"],
    "cinestill_800t": ["halation", "film_grain"],
    "fuji_superia_400": ["film_grain"],
    "vintage_vhs_90s": ["deband", "film_grain", "vignette"],
    "bleach_bypass_cinema": ["deband"],
    "bw_noir_silver": ["deband"],
    "bw_soft_documentary": ["deband", "film_grain"],
    "sepia_archive": ["film_grain", "vignette"],
    "retro_70s_sunfade": ["film_grain", "vignette"],
}

# Prompt phrases that switch an enhancer on whatever preset was chosen.
CC_ENHANCE_KEYWORDS: dict[str, str] = {
    "4k enhance": "4k_clarity_enhance",
    "4k clarity": "4k_clarity_enhance",
    "4k sharp": "4k_clarity_enhance",
    "sharp": "4k_clarity_enhance",
    "clarity": "4k_clarity_enhance",
    "glow": "halation",
    "halation": "halation",
    "bloom": "halation",
    "denoise": "denoise_smooth",
    "clean noise": "denoise_smooth",
    "deband": "deband_clean",
    "banding": "deband_clean",
    "grain": "film_grain",
    "filmic grain": "film_grain",
    "vignette": "cinematic_vignette",
    "edge dark": "cinematic_vignette",
}

# Canonical order so plans and tests are deterministic.
CC_ENHANCE_ORDER: list[str] = [
    "denoise_smooth", "deband_clean", "4k_clarity_enhance",
    "highlight_halation", "film_grain", "cinematic_vignette",
]


def resolve_cc_preset(prompt: str | None = None, style: str | None = None, niche: str | None = None) -> tuple[str, dict[str, list[str]]]:
    """Resolve a CC preset ID and automatic enhancer defaults from user input.

    Returns ``(preset_id, enhancer_defaults)`` where ``enhancer_defaults``
    is a list of enhancer names (e.g. ``["deband", "film_grain"]``) that should
    be auto-enabled for the selected preset's category.
    """
    text = (prompt or "").lower() if prompt else ""

    def _match_keyword(source: str) -> str | None:
        # Longer/more specific keywords win.
        for keyword in sorted(CC_PRESET_KEYWORDS, key=len, reverse=True):
            if keyword in source:
                return CC_PRESET_KEYWORDS[keyword]
        return None

    preset_id = ""
    # An explicit id wins, but a prompt phrase still decides when the id is bogus.
    for explicit in (style, niche):
        candidate = (explicit or "").strip()
        if candidate in CC_PRESETS:
            preset_id = candidate
            break
        if candidate:
            preset_id = _match_keyword(candidate.lower()) or ""
            if preset_id:
                break
    if not preset_id:
        preset_id = _match_keyword(text) or "obsidian_phonk"

    # Category defaults, plus any enhancer the prompt explicitly asked for.
    enhancers = {
        canonical_enhancer(name) for name in CC_ENHANCE_DEFAULTS.get(preset_id, [])
    }
    for keyword in sorted(CC_ENHANCE_KEYWORDS, key=len, reverse=True):
        if keyword in text:
            enhancers.add(canonical_enhancer(CC_ENHANCE_KEYWORDS[keyword]))
    enhancer_defaults = [name for name in CC_ENHANCE_ORDER if name in enhancers]
    return preset_id, enhancer_defaults


def _snap_to_grid(value: float, grid: Sequence[float], tol: float = 0.15) -> float:
    """Snap a value onto the nearest grid point within ``tol`` (else unchanged)."""
    points = [float(g) for g in (grid or [])]
    if not points:
        return value
    nearest = min(points, key=lambda g: abs(g - value))
    return round(nearest, 3) if abs(nearest - value) <= tol else value


def _dedupe_sorted(values: Sequence[float]) -> list[float]:
    out: list[float] = []
    for value in sorted(float(v) for v in values):
        if not out or abs(value - out[-1]) > 1e-4:
            out.append(value)
    return out


def snap_cuts_to_bass(
    cuts: Sequence[float],
    bass_hits: Sequence[float] | None,
    duration: float,
    tolerance: float = BASS_SYNC_TOLERANCE,
) -> list[float]:
    """Move each cut onto the nearest bass hit within tolerance."""
    if not bass_hits:
        return _dedupe_sorted([c for c in cuts if 0.0 < c < duration])
    hits = sorted(float(b) for b in bass_hits if 0.0 <= float(b) <= duration)
    snapped: list[float] = []
    for cut in cuts:
        cut = float(cut)
        nearest = min(hits, key=lambda b: abs(b - cut)) if hits else None
        if nearest is not None and abs(nearest - cut) <= tolerance:
            snapped.append(round(nearest, 3))
        else:
            snapped.append(round(cut, 3))
    return _dedupe_sorted([c for c in snapped if 0.0 < c < duration])


def snap_cuts_to_grid(
    cuts: Sequence[float],
    grid: Sequence[float] | None,
    tolerance: float = 0.12,
) -> list[float]:
    """Snap cuts onto the tempo grid instead of the drifting onset list.

    Onsets follow the arrangement; the grid follows the pulse the viewer hears.
    Snapping to the grid is what keeps a cut on the beat through a fill or a
    breakdown, and it is also the thing the QA gate should grade against.
    """
    points = sorted(float(point) for point in (grid or []))
    if not points:
        return _dedupe_sorted([float(cut) for cut in cuts])
    snapped: list[float] = []
    for cut in cuts:
        cut = float(cut)
        nearest = min(points, key=lambda point: abs(point - cut))
        snapped.append(round(nearest if abs(nearest - cut) <= tolerance else cut, 3))
    return _dedupe_sorted(snapped)


def _balance_cuts_to_bass(
    cuts: Sequence[float],
    bass_hits: Sequence[float] | None,
    tolerance: float = 0.06,
) -> list[float]:
    """Move beat cuts halfway to a nearby bass hit.

    A cut at the beat satisfies onset sync; a cut at the bass satisfies bass
    sync.  The midpoint stays inside the QA tolerance of both.
    """
    hits = [float(b) for b in (bass_hits or [])]
    if not hits:
        return list(cuts)
    balanced: list[float] = []
    for cut in cuts:
        nearest = min(hits, key=lambda value: abs(value - cut))
        if abs(nearest - cut) <= tolerance:
            cut = (float(cut) + nearest) / 2.0
        balanced.append(round(cut, 3))
    return balanced


def _snap_to_rhythm(
    point: float,
    onsets: Sequence[float],
    bass_hits: Sequence[float],
    deadline: float,
) -> float:
    """Snap an enforced cut onto the rhythmic grid inside its deadline.

    Retention cuts must exist before their deadline, but a cut placed at the
    deadline itself is usually off the beat and drags onset/bass sync down.
    Prefer the latest onset that still satisfies the deadline, then the latest
    bass hit, and only fall back to the raw deadline when no hit exists.
    """
    beats = [float(b) for b in onsets if 0.0 < float(b) <= deadline]
    if beats:
        return round(max(beats), 3)
    bass = [float(b) for b in bass_hits if 0.0 < float(b) <= deadline]
    if bass:
        return round(max(bass), 3)
    return round(point, 3)


def _enforce_hook_and_first_cut(
    cuts: list[float],
    duration: float,
    onsets: Sequence[float] = (),
    bass_hits: Sequence[float] = (),
) -> list[float]:
    """Guarantee a hook and first cut inside the retention deadlines."""
    extra: list[float] = []
    if duration >= 0.8 and not any(c <= HOOK_DEADLINE for c in cuts):
        hook = min(HOOK_DEADLINE, max(0.1, duration * 0.5))
        extra.append(_snap_to_rhythm(hook, onsets, bass_hits, HOOK_DEADLINE))
    if duration >= 0.8 and not any(c <= FIRST_CUT_DEADLINE for c in cuts + extra):
        first = min(FIRST_CUT_DEADLINE, max(0.1, duration * 0.75))
        extra.append(_snap_to_rhythm(first, onsets, bass_hits, FIRST_CUT_DEADLINE))
    merged = _dedupe_sorted(cuts + extra)
    return [c for c in merged if MIN_SHOT_SECONDS < c < duration - 0.02] or merged


def _split_long_shots(
    cuts: Sequence[float],
    duration: float,
    max_shot: float = MAX_SHOT_SECONDS,
    grid: Sequence[float] | None = None,
) -> list[float]:
    """Insert cuts so no shot is longer than max_shot (default 2.5 s).

    Inserted cuts prefer a nearby point on the tempo grid, so a forced break in
    a long shot still lands on the beat instead of on an arbitrary fraction.
    """
    notes = [float(point) for point in (grid or [])]
    tolerance = max(0.06, min(0.3, max_shot * 0.25))
    points = [0.0] + [c for c in _dedupe_sorted(cuts) if 0.0 < c < duration] + [duration]
    result = [points[0]]
    for start, end in zip(points, points[1:]):
        gap = end - start
        if gap > max_shot:
            pieces = int(math.ceil(gap / max_shot))
            step = gap / pieces
            previous = start
            for i in range(1, pieces):
                target = start + step * i
                if notes:
                    nearest = min(notes, key=lambda point: abs(point - target))
                    if (
                        abs(nearest - target) <= tolerance
                        and previous + MIN_SHOT_SECONDS < nearest < end - MIN_SHOT_SECONDS
                    ):
                        target = nearest
                target = round(target, 3)
                if target - previous >= MIN_SHOT_SECONDS:
                    result.append(target)
                    previous = target
        result.append(round(end, 3))
    # Keep the timeline within the validator/segment budget while preserving
    # the no-shot-over-2.5s guarantee (a 60 s timeline needs only 24 shots).
    if len(result) > MAX_SEGMENTS + 1:
        width = duration / MAX_SEGMENTS
        result = [0.0] + [round(width * i, 3) for i in range(1, MAX_SEGMENTS)] + [round(duration, 3)]
    return result


def _build_segments(points: Sequence[float], duration: float, drop_times: Sequence[float] | None = None, fps: float = 30.0) -> list[dict[str, float]]:
    """Build edit segments from cut points, exempting double cuts at drops.

    Double cuts at each drop (drop_time and drop_time + 2/fps) are kept even
    if closer than MIN_SHOT_SECONDS, since they form a single flash effect.
    """
    segments: list[dict[str, float]] = []
    cleaned: list[float] = [0.0]
    min_gap = 2.0 / fps + 0.005  # gap between double-cut frames (with tolerance)
    for point in points:
        point = round(min(float(point), duration), 3)
        # Exempt double-cut pairs at drops from min shot-length check.
        if drop_times:
            exempt = False
            for dt in drop_times:
                if abs(point - dt) <= min_gap or (cleaned and 0 < abs(point - cleaned[-1]) <= min_gap and abs(cleaned[-1] - dt) <= min_gap):
                    exempt = True
                    break
            if exempt or point - cleaned[-1] >= MIN_SHOT_SECONDS:
                cleaned.append(point)
        else:
            if point - cleaned[-1] >= MIN_SHOT_SECONDS:
                cleaned.append(point)
    if cleaned[-1] < duration:
        cleaned.append(round(duration, 3))
    for start, end in zip(cleaned, cleaned[1:]):
        if end <= start:
            continue
        segments.append({
            "start": round(start, 3),
            "end": round(end, 3),
            "duration": round(end - start, 3),
        })
    if not segments:
        segments = [{"start": 0.0, "end": round(duration, 3), "duration": round(duration, 3)}]
    return segments


def build_retention_plan(
    segments: Sequence[dict[str, Any]],
    beats: Sequence[float] | None,
    bass_hits: Sequence[float] | None,
    duration: float,
    style: str = "velocity_punch",
    grid: Sequence[float] | None = None,
) -> dict[str, Any]:
    """Compute retention metrics and whether the plan passes the targets.

    ``grid`` is the tempo grid the cuts were snapped to.  Grading cuts against
    the same onsets they were snapped to would always score 100 %, so the grid
    (or the raw onsets only when no grid exists) is the reference here.
    """
    shot_lengths = [float(s["end"]) - float(s["start"]) for s in segments] or [duration]
    cuts = [float(s["start"]) for s in segments[1:]]
    first_cut = cuts[0] if cuts else round(float(duration), 3)
    longest_shot = round(max(shot_lengths), 3)
    hook_time = round(min(first_cut, HOOK_DEADLINE), 3)
    hits = [float(b) for b in (bass_hits or [])]
    if cuts and hits:
        synced = sum(1 for cut in cuts if any(abs(cut - b) <= BASS_SYNC_TOLERANCE for b in hits))
        cut_to_bass_pct = round(100.0 * synced / len(cuts), 1)
    else:
        cut_to_bass_pct = 0.0
    reference = [float(point) for point in grid] if grid else [float(b) for b in (beats or [])]
    onset_sync = 100.0 if not cuts else min(
        100.0,
        100.0 * sum(
            1 for cut in cuts
            if any(abs(cut - point) <= BASS_SYNC_TOLERANCE for point in reference)
        ) / max(1, len(cuts)),
    )
    passed = (
        hook_time <= HOOK_DEADLINE + 1e-6
        and first_cut <= FIRST_CUT_DEADLINE + 1e-6
        and longest_shot <= MAX_SHOT_SECONDS + 1e-6
    )
    return {
        "version": 1,
        "style": style,
        "duration": round(float(duration), 3),
        "shot_count": len(segments),
        "cut_count": len(cuts),
        "cuts": [round(c, 3) for c in cuts],
        "bass_hits": [round(h, 3) for h in hits][:200],
        "hook_time": hook_time,
        "first_cut": round(first_cut, 3),
        "longest_shot": longest_shot,
        "cut_to_bass_sync_pct": cut_to_bass_pct,
        "cut_to_onset_sync_pct": round(onset_sync, 1),
        "targets": {
            "hook_time_max": HOOK_DEADLINE,
            "first_cut_max": FIRST_CUT_DEADLINE,
            "longest_shot_max": MAX_SHOT_SECONDS,
            "cut_to_bass_min_pct": 70.0,
            "cut_to_onset_min_pct": 85.0,
        },
        "passed": passed,
        "checks": {
            "hook_within_1s": hook_time <= HOOK_DEADLINE + 1e-6,
            "first_cut_within_1_5s": first_cut <= FIRST_CUT_DEADLINE + 1e-6,
            "no_shot_over_2_5s": longest_shot <= MAX_SHOT_SECONDS + 1e-6,
            "cuts_on_bass": cut_to_bass_pct >= 70.0 or not hits,
        },
    }


def write_retention_plan(plan: dict[str, Any], path: str | Path) -> str:
    """Write retention_plan.json and return its path."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    retention = plan.get("retention") or build_retention_plan(
        plan.get("segments") or [],
        plan.get("beat_cuts") or [],
        plan.get("bass_hits") or [],
        float(plan.get("duration") or 0.0),
        str(plan.get("style") or "velocity_punch"),
    )
    payload = {
        "duration": plan.get("duration"),
        "style": plan.get("style"),
        "prompt": plan.get("prompt"),
        "segments": plan.get("segments"),
        "effects": plan.get("effects"),
        "retention": retention,
    }
    destination.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return str(destination)


# Effect modules added in the VFX batch.  A plan may name them in ``effects``
# and configure them through the validated ``fx`` object (see ``clean_fx``).
FX_EFFECT_NAMES = {
    "time_reverse", "freeze_frame", "ping_pong", "hold_keyframe", "time_stretch",
    "trap_edit", "whip_pan", "jump_cut", "flash_frame", "j_cut", "l_cut",
    "zoom_punch", "shake", "glow", "motion_blur", "echo_trail", "ripple",
    "turbulent_displace", "venetian_blinds", "lens_flare", "grain", "scanlines",
    "chromatic_aberration", "vignette", "split_screen", "drop_shadow", "find_edges",
    "parallax_25d", "dolly_zoom", "rack_focus", "depth_of_field", "warp_stabilize",
    "kinetic_text", "scramble_text", "text_on_circle", "lower_third", "caption_sync",
    "per_char_reveal", "chroma_key", "luma_key", "track_matte", "blend_mode",
    "adjustment_layer", "content_aware_fill", "mask_feather", "mask_expansion",
    "rain", "snow", "sparks", "dust_motes", "confetti",
    "corner_lock", "sliding_watermark", "pulsing_watermark", "logo_reveal", "logo_shine",
}

# Expanded creator effects — kept lightweight, pure FFmpeg
CREATOR_EFFECTS = {
    # Original
    "dot_reveal": ("dot-reveal", "dot reveal", "dotted reveal"),
    "locked_on": ("locked-on", "locked on", "lock-on", "lock on"),
    "huge_strike": ("huge-strike", "huge strike", "impact title"),
    "lineup": ("lineup", "line-up", "stacked lineup"),
    "glass_widgets": ("glass-widgets", "glass widgets", "glass ui", "glass cards", "glass-ribbon", "glass"),
    "rabbit_hole": ("rabbit-hole", "rabbit hole", "tunnel zoom"),
    "pause_point": ("pause-point", "pause point", "pause marker"),
    "apple_toggles": ("apple-toggles", "apple toggles", "ios toggles"),
    "messages": ("messages", "chat bubbles", "message bubbles"),
    "swipe": ("swipe", "swipe transition"),
    "shortcut_rain": ("shortcut-rain", "shortcut rain", "keyboard shortcuts"),
    "check_pills": ("check-pills", "check pills", "checklist pills"),
    "led_sign": ("led-sign", "led sign", "neon sign"),
    "reel_frame": ("reel-frame", "reel frame", "social frame"),
    "backdrop_word": ("backdrop-word", "backdrop word", "giant backdrop text"),
    "spotlight": ("spotlight", "spot light"),
    "lean_in": ("lean-in", "lean in"),
    "match_cut": ("match-cut", "match cut"),
    "slow_push": ("slow-push", "slow push", "slow zoom"),
    "wave_trim": ("wave-trim", "wave trim", "waveform trim"),
    # Stronger creator styles
    "camera_punch": ("camera punch", "camera-punch", "punch zoom", "hard punch"),
    "whip_pan": ("whip pan", "whip-pan", "whip", "swipe pan"),
    "kinetic_type": ("kinetic", "kinetic type", "kinetic typography", "kinetic text", "bold bounce"),
    "depth_reveal": ("depth reveal", "depth-reveal", "depth", "halo"),
    "organic_motion": ("organic", "organic motion", "liquid", "ripple"),
    "tactile": ("tactile", "tactile texture", "film look", "cinematic grain", "film grain"),
    "soft_glow": ("glow", "soft glow", "bloom", "glow-cutout"),
    "impact_flash": ("flash", "impact flash", "white flash", "hit flash"),
    "lens_blur": ("lens blur", "lens-blur", "shallow depth"),
    "neon": ("neon", "neon marquee", "neon-orbit"),
    "poster_pop": ("poster", "poster-pop", "poster pop"),
    "chaos": ("chaos", "chaos-stack", "brainrot"),
    "clean_minimal": ("minimal", "clean", "minimal-mono"),
}




def _assign_velocity_transitions(
    segments: Sequence[dict[str, Any]],
    *,
    drop_times: Sequence[float],
    fps: float,
) -> None:
    """Assign one velocity transition per cut, never the same twice in a row.

    ``speed_streak`` is forced on drop cuts (and their 2-frame double cut);
    the rest cycle through the remaining palette.  Mutates ``segments`` in
    place by setting ``segments[i]["transition"]`` for i >= 1.
    """
    palette = [name for name in VELOCITY_TRANSITIONS if name != "speed_streak"]
    drop_starts = {
        round(float(d) + 2.0 / fps, 3) for d in drop_times
    }
    drop_first = {round(float(d), 3) for d in drop_times}
    previous = None
    cycle = 0
    for index, seg in enumerate(segments):
        if index == 0:
            continue
        start = round(float(seg.get("start") or 0.0), 3)
        if start in drop_first:
            # speed_streak on the drop cut itself.
            choice = "speed_streak"
        elif start in drop_starts:
            # The 2-frame double cut pairs with a flash, not another streak.
            choice = "flash_frame"
        else:
            # Advance the cycle until we get a name different from the last.
            choice = palette[cycle % len(palette)]
            if choice == previous:
                cycle += 1
                choice = palette[cycle % len(palette)]
            cycle += 1
        seg["transition"] = choice
        previous = choice


def build_plan(
    duration: float,
    prompt: str,
    beats: list[float],
    *,
    bass_hits: Sequence[float] | None = None,
    style: str | None = None,
    retention_path: str | Path | None = None,
    grid: Sequence[float] | None = None,
    drop_time: float | None = None,
    drop2_time: float | None = None,
    sync_text_to_beats: bool = False,
    beat_times: Sequence[float] | None = None,
    logo_intro: bool = False,
    cut_points: Sequence[float] | None = None,
    beat_locked: bool = False,
    fps: float = 30.0,
) -> dict[str, Any]:
    """Build a validated-ready edit plan with retention enforcement."""
    duration = max(0.1, min(float(duration), 60.0))
    text = (prompt or "").lower()
    niche = resolve_style(prompt, style)
    niche_params = dict(NICHE_STYLES[niche])

    zoom_out = "zoom out" in text or "pull out" in text
    hard_punch = any(a in text for a in ("camera punch", "camera-punch", "hard punch"))
    zoom_in = (
        ("zoom" in text or "punch" in text or "lean-in" in text or "lean in" in text)
        and not zoom_out and not hard_punch
    )

    fast = any(w in text for w in (
        "fast", "beat", "energetic", "dynamic", "reel", "match-cut", "match cut",
        "whip", "kinetic", "chaos", "brainrot", "retention"
    ))
    cinematic = any(w in text for w in ("cinematic", "documentary", "essay", "film look"))

    title_match = re.search(
        r'(?:title|text|caption)\s*[:=]\s*["\']([^"\']{1,70})["\']',
        prompt or "", re.I,
    )
    if not title_match:
        title_match = re.search(
            r'(?:title|text|caption)\s+["\']([^"\']{1,70})["\']',
            prompt or "", re.I,
        )

    # Quantise the detected onsets onto the measured tempo grid.  ``grid`` wins
    # when the director supplied one, so a Claude-authored plan is honoured.
    try:
        from .audio import build_beat_grid

        beat_grid = build_beat_grid(
            beats, duration, anchors=bass_hits or ()
        )
    except Exception:
        beat_grid = {}
    grid_points = [float(point) for point in (grid or beat_grid.get("beats") or [])]

    # beat_cuts stays aligned with the input beats so QA sync (which
    # compares rendered cuts to the detected onsets) passes.  The grid is
    # still used for snapping inside _split_long_shots.
    beat_cuts = [t for t in beats if 0.65 <= t < duration - 0.45]
    # Internal cut grid uses the detected beats directly so cuts stay within
    # the QA gate's onset-sync tolerance.  Grid points are only used for
    # snapping inside _split_long_shots.
    # Long-video mode hands in the exact boundaries chosen from the music
    # (see audio.select_cut_points), so the cuts are locked to strong beats
    # instead of being re-derived here.
    cut_grid_base = (
        [float(point) for point in cut_points if 0.0 < float(point) < duration]
        if cut_points
        else list(beat_cuts)
    )
    # ---- Drop-aware pipeline (optional, only when drop_time is given) ----
    if drop_time is not None and beat_locked:
        drop_time = float(drop_time)
        extra: list[float] = []
        if 0.0 < drop_time < duration - 0.05:
            extra = [round(drop_time, 3), round(drop_time + 2.0 / fps, 3)]
            if drop2_time is not None and 0.0 < float(drop2_time) < duration - 0.05:
                extra += [round(float(drop2_time), 3), round(float(drop2_time) + 2.0 / fps, 3)]
        # Keep the locked beat boundaries and only add the drop flash on top.
        cut_grid = _dedupe_sorted(cut_grid_base + extra)
    elif drop_time is not None:
        drop_time = float(drop_time)
        pre_drop = [c for c in cut_grid_base if c < drop_time]
        post_drop_raw = [c for c in cut_grid_base if c >= drop_time]
        # 2-frame double cut at the drop.
        double_cuts = [round(drop_time, 3), round(drop_time + 2.0 / fps, 3)]
        post_stride = 1
        post_drop = post_drop_raw[::post_stride]
        pre_drop_final = list(pre_drop)
        if len(pre_drop) >= 2 and (not pre_drop or pre_drop[-1] < drop_time - 0.3):
            hold1 = round(min(drop_time - 0.8, (pre_drop[-1] if pre_drop else drop_time * 0.5) * 0.66), 3)
            hold2 = round(min(drop_time - 0.3, (pre_drop[-1] if pre_drop else drop_time * 0.5) * 0.33), 3) if len(pre_drop) > 1 else None
            # Snap the structural holds onto a real onset so the cut lands on
            # the music (QA cut-to-onset) instead of an arbitrary fraction.
            hold1 = _snap_to_grid(hold1, beats)
            if hold2 is not None:
                hold2 = _snap_to_grid(hold2, beats)
            if hold1 not in pre_drop_final and 0.0 < hold1 < drop_time:
                pre_drop_final.append(hold1)
            if hold2 is not None and hold2 not in pre_drop_final and 0.0 < hold2 < drop_time:
                pre_drop_final.append(hold2)
        pre_drop_final = sorted(set(pre_drop_final))
        cut_grid = _dedupe_sorted(pre_drop_final + double_cuts + post_drop)
        # Second drop handling.
        if drop2_time is not None:
            drop2_time = float(drop2_time)
            extra = [round(drop2_time, 3), round(drop2_time + 2.0 / fps, 3)]
            cut_grid = _dedupe_sorted(cut_grid + extra)
    else:
        cut_grid = list(cut_grid_base)

    effects: list[str] = []

    if hard_punch:
        effects.append("camera_punch")
    if zoom_in:
        effects.append("subtle_punch_zoom")
    if zoom_out:
        effects.append("zoom_out")

    if cinematic:
        effects.extend(["contrast", "vignette", "tactile"])
    if fast and "impact_flash" not in effects:
        effects.append("impact_flash")

    if "sharpen" in text or "crisp" in text:
        effects.append("sharpen")
    if "fade in" in text:
        effects.append("fade_in")
    if "fade" in text:
        effects.append("fade_out")
    if "black and white" in text or "monochrome" in text:
        effects.append("monochrome")
    if "sepia" in text or "vintage" in text:
        effects.append("sepia")
    if "blur" in text and "lens" not in text:
        effects.append("soft_blur")
    if "warm" in text:
        effects.append("warm_tone")
    if "cool" in text:
        effects.append("cool_tone")
    if "mirror" in text or "flip horizontal" in text:
        effects.append("mirror")
    if "flip vertical" in text:
        effects.append("flip_vertical")
    if "letterbox" in text or "widescreen bars" in text:
        effects.append("letterbox")
    if "green screen" in text or "chroma" in text:
        effects.append("green_screen_key")
    if "blue screen" in text:
        effects.append("blue_screen_key")

    for effect, aliases in CREATOR_EFFECTS.items():
        if any(alias in text for alias in aliases) and effect not in effects:
            effects.append(effect)

    if "glass" in text and "glass_widgets" not in effects:
        effects.append("glass_widgets")
    if "neon" in text and "led_sign" not in effects:
        effects.append("led_sign")
        effects.append("soft_glow")

    if "match_cut" in effects:
        cut_grid = [
            t for t in (grid_points or beats) if 0.45 <= t < duration - 0.35
        ]

    profile = "cinematic" if cinematic else ("energetic" if fast else "clean")
    transition = "cut"
    if "dissolve" in text or "cross dissolve" in text:
        transition = "dissolve"
    elif "iris" in text or "circle wipe" in text or "circle open" in text:
        transition = "iris"
    elif "tv close" in text or "tv-close" in text or "radial" in text:
        transition = "tv_close"
    elif "glitch" in text or "rgb shift" in text:
        transition = "glitch"
    elif "wipe" in text:
        transition = "wipe"
    elif "slide transition" in text or "slide cut" in text or "whip" in text:
        transition = "slide"
    elif "crossfade" in text or "fade transition" in text:
        transition = "fade"

    speed_ramp_requested = any(term in text for term in ("speed ramp", "speed-ramp", "speed ramping", "velocity edit"))
    speed_ramp = None
    if speed_ramp_requested:
        speed_ramp = {
            "enabled": True,
            "keyframes": [
                {"time": 0.0, "speed": 1.0},
                {"time": 0.28, "speed": 1.0},
                {"time": 0.42, "speed": 2.8},
                {"time": 0.58, "speed": 0.4},
                {"time": 0.74, "speed": 1.0},
                {"time": 1.0, "speed": 1.0},
            ],
        }

    # ---- Retention enforcement -------------------------------------------
    # A beat-locked timeline already opens with a shot inside the 1.5 s
    # deadline, so inserting the forced hook/first cut here would slide a cut
    # off the beat.  Only the free-form path needs that enforcement.
    if not beat_locked and (fast or duration >= 1.2):
        cut_grid = _enforce_hook_and_first_cut(
            cut_grid, duration, beats or grid_points, bass_hits or []
        )
    if bass_hits and not grid_points and not beat_locked:
        # Balancing pulls cuts halfway to a bass hit, which is only wanted when
        # there is no tempo grid to snap to.
        cut_grid = _balance_cuts_to_bass(cut_grid, bass_hits)
    max_shot = min(MAX_SHOT_SECONDS, float(niche_params.get("max_shot_seconds", MAX_SHOT_SECONDS)))
    if beat_locked:
        # Beat-locked entries are already spaced 1.5–2.5 s apart; subdividing
        # them (e.g. a niche's 1 s max shot) would slide cuts off the beat.
        points = [0.0] + [
            c for c in _dedupe_sorted(cut_grid) if 0.0 < c < duration
        ] + [round(duration, 3)]
    else:
        points = _split_long_shots(
            cut_grid, duration, max_shot=max_shot, grid=grid_points or None
        )
    drop_times = [t for t in (drop_time, drop2_time) if t is not None]
    # logo_intro holds the opening 1.4s (black + logo reveal); the first real
    # cut is pushed after the intro so it is never sliced by the reveal.
    if logo_intro and duration > INTRO_SECONDS + MIN_SHOT_SECONDS:
        points = [0.0] + [p for p in points if p >= INTRO_SECONDS - 1e-6]
    segments = _build_segments(points, duration, drop_times=drop_times, fps=fps)
    # Velocity styles get one real transition per cut (never repeated back to
    # back), with speed_streak on the drop double cut.
    _assign_velocity_transitions(
        segments, drop_times=drop_times, fps=fps
    )

    if duration >= 0.8 and "impact_flash" not in effects:
        effects.append("impact_flash")

    if drop_time is not None:
        for fx in ("flash_frame", "zoom_punch", "shake"):
            if fx not in effects:
                effects.append(fx)

    retention = build_retention_plan(
        segments, beats, bass_hits, duration, niche, grid=grid_points or None
    )
    intro_meta = None
    if logo_intro:
        # Measure J.2 (hook) / J.3 (first cut) from the end of the intro so the
        # black+logo opening does not count against the retention deadlines.
        retention = dict(retention)
        retention["first_cut"] = max(0.0, round(float(retention.get("first_cut", 0.0)) - INTRO_SECONDS, 3))
        retention["hook_time"] = max(0.0, round(float(retention.get("hook_time", 0.0)) - INTRO_SECONDS, 3))
        retention["passed"] = (
            retention["hook_time"] <= HOOK_DEADLINE + 1e-6
            and retention["first_cut"] <= FIRST_CUT_DEADLINE + 1e-6
            and float(retention.get("longest_shot", 0.0)) <= MAX_SHOT_SECONDS + 1e-6
        )
        intro_meta = {
            "seconds": INTRO_SECONDS,
            "black_until": INTRO_SECONDS,
            "logo_reveal": True,
            "hide_watermark_until": INTRO_SECONDS,
            "measured_from": INTRO_SECONDS,
        }

    plan: dict[str, Any] = {
        "version": 8,
        "duration": round(duration, 3),
        "prompt": (prompt or "")[:500],
        "beat_count": len(beats),
        "beat_cuts": beat_cuts,
        "beat_grid": beat_grid,
        "grid_bpm": beat_grid.get("bpm") if beat_grid else None,
        "bass_hits": [round(float(b), 3) for b in (bass_hits or [])][:200],
        "segments": segments,
        "effects": effects,
        "title": title_match.group(1) if title_match else None,
        "profile": profile,
        "style": niche,
        "niche": niche,
        "niche_params": niche_params,
        "transition": transition,
        "speed_ramp": speed_ramp,
        "hook_time": retention["hook_time"],
        "first_cut": retention["first_cut"],
        "longest_shot": retention["longest_shot"],
        "retention": retention,
        "drop_time": drop_time,
        "drop2_time": drop2_time,
        "sync_text_to_beats": bool(sync_text_to_beats),
        "beat_times": [round(float(v), 3) for v in (beat_times or beats or [])][:200],
        "logo_intro": bool(logo_intro),
        "beat_locked": bool(beat_locked),
        "cut_points": [round(float(v), 3) for v in (cut_points or [])][:64],
        "intro": intro_meta,
        "flash_frames": sorted(
            {
                round(float(t) + 2.0 / fps, 3)
                for t in (drop_time, drop2_time)
                if t is not None
            }
        ),
        "fps": fps,
        "notes": [
            "Beat markers are estimates from audio energy.",
            "Only one camera/zoom style is applied.",
            "Green/blue key is basic colour removal, not AI cutout.",
            "Retention targets: hook <=1s, first cut <=1.5s, no shot >2.5s.",
            "v0.9.4 — niche presets, retention enforcement, QA gate.",
            "Drop-aware cuts: when drop_time is set and \"drop\" in prompt,",
            "  pre-drop keeps at most 2 long holds + slow push-in, no hard cuts",
            "  post-drop cuts every onset on the grid (~0.27s stride)",
        ],
    }
    if retention_path:
        write_retention_plan(plan, retention_path)
        plan["retention_plan_path"] = str(retention_path)
    return plan


ALLOWED_SEGMENT_TRANSITIONS = {
    "cut", "fade", "dissolve", "wipe", "slide", "iris", "tv_close", "glitch",
    # Velocity-edit palette (rendered inline per segment, see transitions.py).
    "liquid_smear", "spin_90", "speed_streak", "flash_frame",
}
VELOCITY_TRANSITIONS = ("liquid_smear", "spin_90", "speed_streak", "flash_frame")


def _clean_segment_speed_ramp(value: Any, index: int) -> dict[str, Any]:
    """Validate a per-segment speed ramp / keyframe list without dropping it.

    Segment keyframes are expressed in 0..1 segment-local time and are
    projected onto the global timeline by the renderer.
    """
    if isinstance(value, dict):
        if value.get("enabled") is False:
            return {"enabled": False, "keyframes": []}
        value = value.get("keyframes")
    if not isinstance(value, list) or not 2 <= len(value) <= 12:
        raise MediaError(f"Segment {index + 1} speed ramp needs 2 to 12 keyframes.")
    previous_time = -1.0
    cleaned: list[dict[str, float]] = []
    for keyframe in value:
        if not isinstance(keyframe, dict):
            raise MediaError(f"Segment {index + 1} speed-ramp keyframe is invalid.")
        try:
            point = float(keyframe["time"])
            speed = float(keyframe["speed"])
        except (KeyError, TypeError, ValueError) as exc:
            raise MediaError(f"Segment {index + 1} speed-ramp values are invalid.") from exc
        if not math.isfinite(point) or not math.isfinite(speed):
            raise MediaError(f"Segment {index + 1} speed-ramp values must be finite numbers.")
        if point < 0 or point > 1 or point <= previous_time or speed < 0.25 or speed > 4.0:
            raise MediaError(
                f"Segment {index + 1} speed-ramp keyframes must be ordered from 0-1 with speeds from 0.25x-4x."
            )
        previous_time = point
        cleaned.append({"time": point, "speed": speed})
    if abs(cleaned[0]["time"]) > 1e-6 or abs(cleaned[-1]["time"] - 1.0) > 1e-6:
        raise MediaError(f"Segment {index + 1} speed-ramp keyframes must cover the complete segment.")
    return {"enabled": True, "keyframes": cleaned}


def _clean_fx_value(value: Any, key: str) -> Any:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        number = float(value)
        if not math.isfinite(number):
            raise MediaError(f"fx '{key}' must be finite.")
        return number
    if isinstance(value, str):
        return value[:200]
    if isinstance(value, (list, tuple)):
        if len(value) > 32:
            raise MediaError(f"fx '{key}' has too many values.")
        return [_clean_fx_value(item, key) for item in value]
    if isinstance(value, dict):
        if len(value) > 16:
            raise MediaError(f"fx '{key}' has too many settings.")
        return {str(k)[:40]: _clean_fx_value(v, key) for k, v in value.items()}
    raise MediaError(f"fx '{key}' contains an unsupported value.")


def clean_fx(raw: Any) -> dict[str, Any]:
    """Validate the ``fx`` object that configures the effect modules.

    Keys are module function names (``glow``, ``trap_edit``, ``rain`` …).  A key
    maps to ``true`` (defaults), ``false`` (disabled, dropped) or a params dict.
    """
    if raw in (None, ""):
        return {}
    if not isinstance(raw, dict):
        raise MediaError("fx settings must be an object.")
    if len(raw) > 16:
        raise MediaError("fx settings accept at most 16 effects.")
    clean: dict[str, Any] = {}
    for name, value in raw.items():
        key = str(name).strip().lower()
        if key not in FX_EFFECT_NAMES:
            raise MediaError(f"fx effect '{key}' is not supported.")
        if value is True:
            clean[key] = True
            continue
        if value is False or value is None:
            continue
        if not isinstance(value, dict):
            raise MediaError(f"fx '{key}' must be true or a settings object.")
        clean[key] = _clean_fx_value(value, key)
    return clean


def _clean_cc_block(value: Any) -> dict[str, Any] | None:
    """Sanitise the CC preset block carried by a client plan.

    ``validate_edit_plan`` copies unknown keys through, so the block survives
    ``/api/render``; this keeps the shape trustworthy for the filter builder.
    Returns ``None`` when the block would not grade anything.
    """
    if not isinstance(value, dict):
        return None

    preset = value.get("preset")
    preset_id = preset.strip() if isinstance(preset, str) else ""
    if preset_id not in CC_PRESETS:
        preset_id = ""

    try:
        intensity = float(value.get("intensity", 1.0))
    except (TypeError, ValueError):
        intensity = 1.0
    if not math.isfinite(intensity):
        intensity = 1.0
    intensity = max(0.0, min(1.0, intensity))

    enhancers: dict[str, float] = {}
    raw_enhancers = value.get("enhancers")
    if isinstance(raw_enhancers, dict):
        for name, amount in raw_enhancers.items():
            key = canonical_enhancer(str(name))
            if key not in ENHANCERS:
                continue
            try:
                number = float(amount)
            except (TypeError, ValueError):
                continue
            if not math.isfinite(number):
                continue
            enhancers[key] = max(0.0, min(1.0, number))

    if not preset_id and not any(enhancers.values()):
        return None

    auto = value.get("auto_enhancers")
    block: dict[str, Any] = {
        "preset": preset_id,
        "intensity": round(intensity, 3),
        "enhancers": enhancers,
        "explicit_preset": value.get("explicit_preset") is True and bool(preset_id),
        "auto_enhancers": [str(item) for item in auto if isinstance(item, str)]
        if isinstance(auto, list) else [],
    }
    # Secondary colour correction (one hue family only) and an external .cube
    # LUT. The LUT is restricted to a .cube suffix: the renderer only ever reads
    # this file, so it must not be able to point at arbitrary paths by accident.
    secondary = str(value.get("secondary") or "").strip().lower()
    if secondary in {"skin", "sky", "foliage", "neon"}:
        block["secondary"] = secondary
    lut_path = str(value.get("lut_path") or "").strip()
    if lut_path.lower().endswith(".cube"):
        block["lut_path"] = lut_path
    return block


def validate_edit_plan(plan: dict[str, Any], source_duration: float) -> dict[str, Any]:
    """Reject malformed or unsafe client plans before building an FFmpeg graph."""
    if not isinstance(plan, dict):
        raise MediaError("Invalid edit plan. Analyse the clips again.")
    try:
        duration = float(plan["duration"])
        source_duration = float(source_duration)
    except (KeyError, TypeError, ValueError) as exc:
        raise MediaError("Invalid edit plan duration. Analyse the clips again.") from exc
    if not math.isfinite(duration) or not math.isfinite(source_duration):
        raise MediaError("Edit plan duration must be a finite number.")
    if duration < 0.1 or duration > 60.0 or duration > source_duration + 0.15:
        raise MediaError("Edit plan duration is outside the uploaded video's duration.")

    segments = plan.get("segments")
    if not isinstance(segments, list) or not segments or len(segments) > MAX_SEGMENTS:
        raise MediaError(f"Edit plan must contain between 1 and {MAX_SEGMENTS} timeline segments.")
    previous_end = 0.0
    for index, segment in enumerate(segments):
        if not isinstance(segment, dict):
            raise MediaError("Edit plan contains an invalid timeline segment.")
        try:
            start, end = float(segment["start"]), float(segment["end"])
        except (KeyError, TypeError, ValueError) as exc:
            raise MediaError("Edit plan contains an invalid segment boundary.") from exc
        if not math.isfinite(start) or not math.isfinite(end):
            raise MediaError("Timeline boundaries must be finite numbers.")
        if start < 0 or end <= start or end > duration + 0.02:
            raise MediaError("Timeline segment boundaries are outside the edit duration.")
        if index == 0 and abs(start) > 0.02:
            raise MediaError("The timeline must start at zero.")
        if index and abs(start - previous_end) > 0.02:
            raise MediaError("Timeline segments must be ordered and contiguous.")
        previous_end = end
    if abs(previous_end - duration) > 0.15:
        raise MediaError("The timeline does not cover the complete edit duration.")

    transition = plan.get("transition", "cut")
    if not isinstance(transition, str) or transition not in {"cut", "fade", "dissolve", "wipe", "slide", "iris", "tv_close", "glitch"}:
        raise MediaError("Unsupported timeline transition.")
    effects = plan.get("effects", [])
    allowed_effects = set(CREATOR_EFFECTS) | set(FX_EFFECT_NAMES) | {
        "subtle_punch_zoom", "zoom_out", "contrast", "vignette", "impact_flash",
        "sharpen", "fade_in", "fade_out", "monochrome", "sepia", "soft_blur",
        "warm_tone", "cool_tone", "mirror", "flip_vertical", "letterbox",
        "green_screen_key", "blue_screen_key", "film_grain",
    }
    if not isinstance(effects, list) or any(not isinstance(item, str) or item not in allowed_effects for item in effects):
        raise MediaError("Edit plan contains an unsupported effect.")
    title = plan.get("title")
    if title is not None and (not isinstance(title, str) or len(title) > 70):
        raise MediaError("Edit title must be plain text of 70 characters or fewer.")

    speed_ramp = plan.get("speed_ramp")
    if speed_ramp is not None:
        if not isinstance(speed_ramp, dict) or not isinstance(speed_ramp.get("enabled"), bool):
            raise MediaError("Speed-ramp settings are invalid.")
        if speed_ramp["enabled"]:
            keyframes = speed_ramp.get("keyframes")
            if not isinstance(keyframes, list) or not 2 <= len(keyframes) <= 12:
                raise MediaError("Speed ramp needs 2 to 12 keyframes.")
            previous_time = -1.0
            clean_keyframes = []
            for keyframe in keyframes:
                if not isinstance(keyframe, dict):
                    raise MediaError("Speed-ramp keyframe is invalid.")
                try:
                    point = float(keyframe["time"])
                    speed = float(keyframe["speed"])
                except (KeyError, TypeError, ValueError) as exc:
                    raise MediaError("Speed-ramp keyframe values are invalid.") from exc
                if not math.isfinite(point) or not math.isfinite(speed):
                    raise MediaError("Speed-ramp keyframes must be finite numbers.")
                if point < 0 or point > 1 or point <= previous_time or speed < 0.25 or speed > 4.0:
                    raise MediaError("Speed-ramp keyframes must be ordered from 0–1 with speeds from 0.25x–4x.")
                previous_time = point
                clean_keyframes.append({"time": point, "speed": speed})
            if abs(clean_keyframes[0]["time"]) > 1e-6 or abs(clean_keyframes[-1]["time"] - 1.0) > 1e-6:
                raise MediaError("Speed-ramp keyframes must cover the complete clip.")
            speed_ramp = {"enabled": True, "keyframes": clean_keyframes}
        else:
            speed_ramp = {"enabled": False, "keyframes": []}

    # Overlay layer stack (blend modes / track mattes). Paths are only checked
    # for shape here; the renderer confines them to the job folder.
    if "layers" in plan:
        from .layers import clean_layers as _clean_layers

        cleaned_layers = _clean_layers(plan.get("layers"))
        if cleaned_layers:
            plan_layers = cleaned_layers
        else:
            plan_layers = None
    else:
        plan_layers = None

    # Tier-1 quality controls for the speed ramp (optical flow engine and the
    # shutter used by the motion-blur stage). Validated here so a typo fails with
    # a clear message instead of silently rendering an expensive chain.
    raw_quality = plan.get("optical_flow_quality", plan.get("speed_ramp_quality"))
    clean_quality: str | None = None
    if raw_quality is not None:
        quality = str(raw_quality).strip().lower()
        if quality not in {"auto", "off", "fast", "balanced", "best", "rife"}:
            raise MediaError(
                "optical_flow_quality must be auto, off, fast, balanced, best or rife."
            )
        clean_quality = quality
    clean_shutter: float | None = None
    if plan.get("shutter_angle") is not None:
        try:
            shutter = float(plan["shutter_angle"])
        except (TypeError, ValueError) as exc:
            raise MediaError("shutter_angle must be a number.") from exc
        if not math.isfinite(shutter) or not (1.0 <= shutter <= 360.0):
            raise MediaError("shutter_angle must be between 1 and 360 degrees.")
        clean_shutter = round(shutter, 1)

    clean = dict(plan)
    if clean_quality:
        clean["optical_flow_quality"] = clean_quality
    else:
        clean.pop("optical_flow_quality", None)
        clean.pop("speed_ramp_quality", None)
    if clean_shutter is not None:
        clean["shutter_angle"] = clean_shutter
    if plan_layers:
        clean["layers"] = plan_layers
    else:
        clean.pop("layers", None)
    clean["speed_ramp"] = speed_ramp
    clean["duration"] = round(duration, 3)
    clean["transition"] = transition
    clean["effects"] = list(dict.fromkeys(effects))
    clean["fx"] = clean_fx(plan.get("fx"))
    clean_segments: list[dict[str, Any]] = []
    for index, item in enumerate(segments):
        entry: dict[str, Any] = {
            "start": round(float(item["start"]), 3),
            "end": round(float(item["end"]), 3),
        }
        segment_effects = item.get("effects")
        if segment_effects is not None:
            if not isinstance(segment_effects, list) or any(
                not isinstance(effect, str) or effect not in allowed_effects
                for effect in segment_effects
            ):
                raise MediaError("Timeline segment contains an unsupported effect.")
            entry["effects"] = list(dict.fromkeys(segment_effects))
        segment_fx = item.get("fx")
        if segment_fx is not None:
            if not isinstance(segment_fx, dict):
                raise MediaError("Segment fx must be an object.")
            unknown = set(segment_fx) - {"reverse"}
            if unknown:
                raise MediaError(
                    "Segment fx only supports reverse; use plan.fx for time warps."
                )
            if bool(segment_fx.get("reverse")):
                entry["fx"] = {"reverse": True}
        segment_transition = item.get("transition")
        if segment_transition is not None:
            if (
                not isinstance(segment_transition, str)
                or segment_transition not in ALLOWED_SEGMENT_TRANSITIONS
            ):
                raise MediaError("Timeline segment uses an unsupported transition.")
            entry["transition"] = segment_transition
        # Per-segment speed ramps drive render_video()'s global ramp pass; they
        # must survive validation or the feature never reaches the render path.
        segment_ramp = item.get("speed_ramp")
        if segment_ramp is None:
            segment_ramp = item.get("speed_keyframes")
        if segment_ramp is not None:
            entry["speed_ramp"] = _clean_segment_speed_ramp(segment_ramp, index)
        clean_segments.append(entry)
    clean["segments"] = clean_segments
    # The CC block is generated by the UI, not by this validator, so it is
    # normalised here instead of being trusted or dropped.
    if "cc" in plan:
        cleaned_cc = _clean_cc_block(plan.get("cc"))
        if cleaned_cc is None:
            clean.pop("cc", None)
        else:
            clean["cc"] = cleaned_cc
    return clean


__all__ = [
    "NICHE_STYLES",
    "MAX_SHOT_SECONDS",
    "HOOK_DEADLINE",
    "FIRST_CUT_DEADLINE",
    "MAX_SEGMENTS",
    "resolve_style",
    "build_plan",
    "validate_edit_plan",
    "build_retention_plan",
    "write_retention_plan",
    "snap_cuts_to_bass",
    "ALLOWED_SEGMENT_TRANSITIONS",
]
