from __future__ import annotations

import math
import re
from typing import Any

from .media import MediaError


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


def build_plan(duration: float, prompt: str, beats: list[float]) -> dict[str, Any]:
    duration = max(0.1, min(float(duration), 60.0))
    text = (prompt or "").lower()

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

    cuts = [t for t in beats if 0.65 <= t < duration - 0.45] if fast else []
    cuts = cuts[:18]
    points = [0.0] + cuts + [round(duration, 3)]
    segments = [
        {"start": round(s, 3), "end": round(e, 3), "duration": round(e - s, 3)}
        for s, e in zip(points, points[1:]) if e - s >= 0.18
    ]
    if not segments:
        segments = [{"start": 0.0, "end": round(duration, 3), "duration": round(duration, 3)}]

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

    # Smart defaults for popular styles
    if "glass" in text and "glass_widgets" not in effects:
        effects.append("glass_widgets")
    if "neon" in text and "led_sign" not in effects:
        effects.append("led_sign")
        effects.append("soft_glow")

    if "match_cut" in effects:
        cuts = [t for t in beats if 0.45 <= t < duration - 0.35][:18]
        points = [0.0] + cuts + [round(duration, 3)]
        segments = [
            {"start": round(s, 3), "end": round(e, 3), "duration": round(e - s, 3)}
            for s, e in zip(points, points[1:]) if e - s >= 0.18
        ]
        if not segments:
            segments = [{"start": 0.0, "end": round(duration, 3), "duration": round(duration, 3)}]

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

    return {
        "version": 7,
        "duration": round(duration, 3),
        "prompt": (prompt or "")[:500],
        "beat_count": len(beats),
        "beat_cuts": cuts,
        "segments": segments,
        "effects": effects,
        "title": title_match.group(1) if title_match else None,
        "profile": profile,
        "transition": transition,
        "speed_ramp": speed_ramp,
        "notes": [
            "Beat markers are estimates from audio energy.",
            "Only one camera/zoom style is applied.",
            "Green/blue key is basic colour removal, not AI cutout.",
            "v0.9.3 — lead_ms beat grid, expanded transitions, wired studio controls.",
        ],
    }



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
    if not isinstance(segments, list) or not segments or len(segments) > 19:
        raise MediaError("Edit plan must contain between 1 and 19 timeline segments.")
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
    allowed_effects = set(CREATOR_EFFECTS) | {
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

    clean = dict(plan)
    clean["speed_ramp"] = speed_ramp
    clean["duration"] = round(duration, 3)
    clean["transition"] = transition
    clean["effects"] = list(dict.fromkeys(effects))
    clean["segments"] = [
        {"start": round(float(item["start"]), 3), "end": round(float(item["end"]), 3)}
        for item in segments
    ]
    return clean
