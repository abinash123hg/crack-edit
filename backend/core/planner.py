from __future__ import annotations

import re
from typing import Any


def build_plan(duration: float, prompt: str, beats: list[float]) -> dict[str, Any]:
    duration = max(0.1, min(float(duration), 30.0))
    text = (prompt or "").lower()
    zoom_out = "zoom out" in text or "pull out" in text
    zoom_in = ("zoom" in text or "punch" in text) and not zoom_out
    fast = any(word in text for word in ("fast", "beat", "energetic", "dynamic", "reel"))
    cinematic = "cinematic" in text
    title_match = re.search(r'(?:title|text|caption)\s*[:=]\s*["\']([^"\']{1,70})["\']', prompt or "", re.I)

    cuts = [t for t in beats if 0.65 <= t < duration - 0.45] if fast else []
    cuts = cuts[:18]
    points = [0.0] + cuts + [round(duration, 3)]
    segments = []
    for start, end in zip(points, points[1:]):
        if end - start >= 0.18:
            segments.append({"start": round(start, 3), "end": round(end, 3), "duration": round(end-start, 3)})
    if not segments:
        segments = [{"start": 0.0, "end": round(duration, 3), "duration": round(duration, 3)}]

    effects = []
    if zoom_in:
        effects.append("subtle_punch_zoom")
    if zoom_out:
        effects.append("zoom_out")
    if cinematic:
        effects.extend(["contrast", "saturation", "vignette"])
    if "sharpen" in text or "crisp" in text:
        effects.append("sharpen")
    if "fade" in text:
        effects.append("fade_out")
    if "black and white" in text or "monochrome" in text:
        effects.append("monochrome")
    if "green screen" in text or "chroma" in text:
        effects.append("green_screen_key")
    if "blue screen" in text:
        effects.append("blue_screen_key")

    return {
        "version": 1,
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
            "Chroma key removes green/blue screen to a black background; AI person cutout is not included."
        ]
    }
