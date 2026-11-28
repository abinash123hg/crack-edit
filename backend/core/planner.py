from __future__ import annotations

import re
from typing import Any


CREATOR_EFFECTS = {
    # Original set
    "dot_reveal": ("dot-reveal", "dot reveal", "dotted reveal"),
    "locked_on": ("locked-on", "locked on", "lock-on", "lock on"),
    "huge_strike": ("huge-strike", "huge strike", "impact title"),
    "lineup": ("lineup", "line-up", "stacked lineup"),
    "glass_widgets": ("glass-widgets", "glass widgets", "glass ui", "glass cards"),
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
    # New free-tier creator effects (inspired by high-retention YouTube styles)
    "camera_punch": ("camera punch", "camera-punch", "punch zoom", "hard punch"),
    "whip_pan": ("whip pan", "whip-pan", "whip", "swipe pan"),
    "kinetic_type": ("kinetic", "kinetic type", "kinetic typography", "kinetic text"),
    "depth_reveal": ("depth reveal", "depth-reveal", "depth"),
    "organic_motion": ("organic", "organic motion", "liquid", "ripple"),
    "tactile": ("tactile", "tactile texture", "film look", "cinematic grain"),
    "soft_glow": ("glow", "soft glow", "bloom"),
    "impact_flash": ("flash", "impact flash", "white flash", "hit flash"),
    "lens_blur": ("lens blur", "lens-blur", "shallow depth"),
    "speed_feel": ("speed ramp", "speed-ramp", "speed feel", "time remap"),
}


def build_plan(duration: float, prompt: str, beats: list[float]) -> dict[str, Any]:
    duration = max(0.1, min(float(duration), 30.0))
    text = (prompt or "").lower()

    zoom_out = "zoom out" in text or "pull out" in text
    # Explicit camera_punch takes priority over generic zoom
    hard_punch = any(a in text for a in ("camera punch", "camera-punch", "hard punch"))
    zoom_in = (
        ("zoom" in text or "punch" in text or "lean-in" in text or "lean in" in text)
        and not zoom_out
        and not hard_punch
    )

    fast = any(
        word in text
        for word in (
            "fast",
            "beat",
            "energetic",
            "dynamic",
            "reel",
            "match-cut",
            "match cut",
            "whip",
            "kinetic",
        )
    )
    cinematic = "cinematic" in text or "documentary" in text or "essay" in text

    # Title parsing
    title_match = re.search(
        r'(?:title|text|caption)\s*[:=]\s*["\']([^"\']{1,70})["\']',
        prompt or "",
        re.I,
    )
    if not title_match:
        title_match = re.search(
            r'(?:title|text|caption)\s+["\']([^"\']{1,70})["\']',
            prompt or "",
            re.I,
        )

    cuts = [t for t in beats if 0.65 <= t < duration - 0.45] if fast else []
    cuts = cuts[:18]
    points = [0.0] + cuts + [round(duration, 3)]
    segments = [
        {"start": round(s, 3), "end": round(e, 3), "duration": round(e - s, 3)}
        for s, e in zip(points, points[1:])
        if e - s >= 0.18
    ]
    if not segments:
        segments = [
            {
                "start": 0.0,
                "end": round(duration, 3),
                "duration": round(duration, 3),
            }
        ]

    effects: list[str] = []

    if hard_punch:
        effects.append("camera_punch")
    if zoom_in:
        effects.append("subtle_punch_zoom")
    if zoom_out:
        effects.append("zoom_out")

    if cinematic:
        effects.extend(["contrast", "vignette"])
        if "tactile" not in text and "grain" not in text:
            effects.append("film_grain")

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
    if "film grain" in text or ("grain" in text and "tactile" not in text):
        effects.append("film_grain")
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

    # Match-cut forces tighter beat cuts
    if "match_cut" in effects:
        cuts = [t for t in beats if 0.45 <= t < duration - 0.35][:18]
        points = [0.0] + cuts + [round(duration, 3)]
        segments = [
            {
                "start": round(s, 3),
                "end": round(e, 3),
                "duration": round(e - s, 3),
            }
            for s, e in zip(points, points[1:])
            if e - s >= 0.18
        ]
        if not segments:
            segments = [
                {
                    "start": 0.0,
                    "end": round(duration, 3),
                    "duration": round(duration, 3),
                }
            ]

    return {
        "version": 3,
        "duration": round(duration, 3),
        "prompt": (prompt or "")[:500],
        "beat_count": len(beats),
        "beat_cuts": cuts,
        "segments": segments,
        "effects": effects,
        "title": title_match.group(1) if title_match else None,
        "profile": "cinematic" if cinematic else ("energetic" if fast else "clean"),
        "notes": [
            "Beat markers are estimates from audio energy, not guaranteed musical downbeats.",
            "Review beat cuts before export.",
            "Creator overlays are original FFmpeg graphics; they are not copied templates.",
            "Green/blue chroma key is basic color removal, not AI person segmentation.",
            "Only one zoom / camera motion style is applied even if multiple keywords appear.",
            "New free-tier effects: camera-punch, whip-pan, kinetic-type, depth-reveal, organic, tactile, glow, impact-flash, lens-blur.",
        ],
    }
