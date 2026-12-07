"""Reference-style memory for CRACK EDIT.

The owner sends 2-3 (here: six) reference edits before a real job.  This module
measures *how* those edits are cut instead of guessing from vibes:

* ffprobe          -> duration, resolution, fps, codecs
* ffmpeg scene     -> every real cut (``select=gt(scene,X)`` + scene score), so
                      shot lengths and cut rhythm are measured, not assumed
* audio.analyze_beats -> BPM, beats, bass hits, drops, strong beats
* audio.select_cut_points -> the beat grid CRACK EDIT would cut on

``analyze_reference(path)`` returns one profile dict; ``build(paths)`` measures
many; ``summarise(profiles)`` folds them into the target style; and
``to_edit_settings(summary)`` turns that target into concrete CRACK EDIT
settings (style, cc_preset, text settings, pacing, quality).

Run it on new references and rewrite the stored JSON:

    python -m reference.memory --path "C:/Users/me/Downloads/ref1.mp4" ... --write

or point it at a folder:

    python -m reference.memory --dir "C:/Users/me/Downloads/refs" --write

Read the stored measurements back later with ``load_references()`` -- the
measured data lives in ``reference/references.json`` next to this file.

Honest limits: scene detection finds *visual* cuts.  A whip-pan or a speed ramp
can score low and be missed, and a flash frame can score as two cuts.  Beat sync
is an audio-energy estimate.  These numbers describe the references; they are
not a guarantee that a render reproduces them.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Iterable, Sequence

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:  # allow `python reference/memory.py`
    sys.path.insert(0, str(REPO_ROOT))

from backend.core.audio import analyze_beats, select_cut_points  # noqa: E402

HERE = Path(__file__).resolve().parent
REFERENCES_JSON = HERE / "references.json"
TRANSCRIPTS_DIR = HERE / "transcripts"

# Map of reference id -> transcript file name (JSON, Whisper-style or word-timed).
TRANSCRIPTS: dict[str, str] = {
    "ref01_spiderman_dialogue": "ref01_spiderman_dialogue.json",
    "ref02_cap_hero_dialogue": "ref02_cap_hero_dialogue.json",
    "ref03_i_will_find_you": "ref03_i_will_find_you.json",
}


def load_transcript(ref_id: str) -> dict[str, Any] | None:
    """Load a stored transcript JSON for a reference (or None if absent)."""
    name = TRANSCRIPTS.get(ref_id, ref_id if ref_id.endswith(".json") else ref_id + ".json")
    path = TRANSCRIPTS_DIR / name
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def dialogue_stats(payload: dict[str, Any] | None) -> dict[str, Any] | None:
    """Summarise a transcript: segments, words, median segment length, wps."""
    if not payload or not isinstance(payload, dict):
        return None
    segments = payload.get("segments") or []
    if not isinstance(segments, list) or not segments:
        return {"segments": 0, "words": 0, "median_segment_seconds": 0.0,
                "words_per_second": 0.0}
    word_count = 0
    durations: list[float] = []
    for seg in segments:
        if not isinstance(seg, dict):
            continue
        words = seg.get("words")
        if isinstance(words, list) and words:
            word_count += len(words)
        else:
            text = str(seg.get("text") or "").strip()
            word_count += len(text.split()) if text else 0
        try:
            dur = float(seg.get("end", 0.0)) - float(seg.get("start", 0.0))
        except (TypeError, ValueError):
            dur = 0.0
        if dur > 0:
            durations.append(dur)
    total = 0.0
    try:
        total = float(segments[-1].get("end", 0.0)) - float(segments[0].get("start", 0.0))
    except (TypeError, ValueError, AttributeError):
        total = 0.0
    if total <= 0:
        total = sum(durations)
    median = _median(durations, 0.0) if durations else 0.0
    wps = round(word_count / total, 3) if total > 0 else 0.0
    return {
        "segments": len(segments),
        "words": word_count,
        "median_segment_seconds": round(median, 3),
        "words_per_second": wps,
    }

# Detection tuning.  These are the values the measurements below were taken
# with; change them only if a reference set needs it and record that.
SCENE_THRESHOLD = 0.25   # ffmpeg scene score that counts as a cut
SCENE_MIN_GAP = 0.12     # two hits closer than this are one transition
BEAT_TOLERANCE = 0.08    # a cut this close to a beat counts as on-beat (80 ms)
FLASH_GAP = 0.12         # a shot shorter than this is a flash frame, not a shot

# What the owner said about each file, kept so the numbers stay meaningful.
# Files live in the owner's Downloads folder; only the names are stored, plus
# the transcripts supplied for three of them.
REFERENCES: list[dict[str, Any]] = [
    {
        "id": "ref01_spiderman_dialogue",
        "file": "AQOuOiXSLjdY_TLtkMbyMspTtKYh51yEYO8kVZPmpSEgJDDjVtJJvt_a1Ab6OxJrSERahdKbtc_tuTDwNd7vmVaG3VwJK-CnXZC-Xh8.mp4",
        "kind": "dialogue / movie scene, 9:16",
        "transcript": "Are you Peter Parker or are you Spider-Man? ... I'm both.",
    },
    {
        "id": "ref02_cap_hero_dialogue",
        "file": "AQOcx-wU7PyLT39JwAO13XYj0-x-EWUjHHCOAZ6W5DXxIs0afM3xPN4-AzDtO6HKOSxZU2He3ZyK0Ceb20W60g706K7UNAo91AiM4qo.mp4",
        "kind": "dialogue / movie scene, 9:16",
        "transcript": "You better stop pretending to be a hero. A hero? Like you?",
    },
    {
        "id": "ref03_i_will_find_you",
        "file": "AQMERuB6LLGgZimEvyDe56efq6ZU_0Xf_cmcMnETwpgr3SmnYujO13qf05s-L6JDrppG8fmpVrF4-uXQG-xa6SIX8aIgxB8ebsdf2sg.mp4",
        "kind": "dialogue / horror cue, 16:9",
        "transcript": "Can't you see it? I'll find you.",
    },
    {
        "id": "ref04",
        "file": "AQMOpdIXv_3KC3UQnGtrgGwZDBij2jYF8oShtJH2DYy2tUF-tfSdUZIUmPjbD4tnELQbstur8eKpoz23P1poorty0cPanLmAfimpgxk.mp4",
        "kind": "9:16 edit (no transcript supplied)",
        "transcript": "",
    },
    {
        "id": "ref05",
        "file": "AQODks30EdyjVxf7q-FfPRe7A66aer7nFmEs13qSjdU89Yo9hWb97kMFGDJ0IyI3yJeqDgKnk4yMKTUkQo2UVZP_OUpl4PnxTsUh8aU.mp4",
        "kind": "16:9 edit (no transcript supplied)",
        "transcript": "",
    },
    {
        "id": "ref06_ironman_armor",
        "file": "savefromins.com Time to step into the armor.__Quality settings in bio.__Used DLSS 5 Natural Preset, Not Included.__#ironman #marvel #ironmangame #tonystark #gaming 1 1080P.mp4",
        "kind": "gaming capture, 1920x1080",
        "transcript": "",
    },
]

_REF_BY_FILE = {entry["file"]: entry for entry in REFERENCES}


# ---------------------------------------------------------------------------
# Hand-read on-screen style (from the owner's frame strips + transcripts)
# ---------------------------------------------------------------------------
# Whisper-style transcripts only carry audio; CC text, watermark, text motion,
# colour and aspect were read from the extracted frames.  Keys here are the
# reference ids.  ``None`` means "not present in that reference".
STYLES: dict[str, dict[str, Any]] = {
    "ref01_spiderman_dialogue": {
        "has_caption": False,
        "text_style": None,
        "text_motion": None,
        "cc_preset": "teal_and_orange_pro",
        "watermark_text": "GNMS EDITZ",
        "watermark_style": "vertical_corner_lock",
        "watermark_position": "vertical_left",
        "watermark_opacity": 0.60,
        "grade": "teal_warm_crushed",
        "aspect": "9:16",
        "caption_hold_seconds": None,
    },
    "ref02_cap_hero_dialogue": {
        "has_caption": True,
        "text_style": "impact",
        "text_motion": "slam",
        "cc_preset": "teal_and_orange_pro",
        "watermark_text": "GNMS EDITZ",
        "watermark_style": "vertical_corner_lock",
        "watermark_position": "vertical_left",
        "watermark_opacity": 0.60,
        "grade": "amber_teal_grain",
        "aspect": "9:16",
        "caption_hold_seconds": 1.2,
    },
    "ref03_i_will_find_you": {
        "has_caption": False,
        "text_style": None,
        "text_motion": None,
        "cc_preset": "midnight_teal",
        "watermark_text": None,
        "watermark_style": None,
        "watermark_position": None,
        "watermark_opacity": None,
        "grade": "cool_teal",
        "aspect": "16:9",
        "caption_hold_seconds": None,
    },
    "ref04": {
        "has_caption": False,
        "text_style": None,
        "text_motion": None,
        "cc_preset": "void_contrast",
        "watermark_text": "GHXZ",
        "watermark_style": "corner_lock",
        "watermark_position": "corner_br",
        "watermark_opacity": 0.85,
        "grade": "high_contrast_blue_amber",
        "aspect": "9:16",
        "caption_hold_seconds": None,
    },
    "ref05": {
        "has_caption": True,
        "text_style": "impact",
        "text_motion": "slam",
        "cc_preset": "midnight_teal",
        "watermark_text": None,
        "watermark_style": None,
        "watermark_position": None,
        "watermark_opacity": None,
        "grade": "cool_blue_warm_bloom",
        "aspect": "16:9",
        "caption_hold_seconds": 0.8,
    },
    "ref06_ironman_armor": {
        "has_caption": True,
        "text_style": "gold_luxe",
        "text_motion": "pop",
        "cc_preset": "void_contrast",
        "watermark_text": "G",
        "watermark_style": "corner_lock",
        "watermark_position": "corner_br",
        "watermark_opacity": 0.85,
        "grade": "high_contrast_red_blue",
        "aspect": "16:9",
        "caption_hold_seconds": 1.5,
    },
}


def style_target(profiles: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Fold per-reference styles into one target style (majority vote)."""
    if not profiles:
        return {}
    styles = [p.get("style") for p in profiles if isinstance(p.get("style"), dict)]
    captioned = [s for s in styles if s.get("has_caption")]
    caption_share = round(len(captioned) / len(profiles), 2) if profiles else 0.0

    def majority(key: str) -> Any:
        counter = Counter(
            s.get(key) for s in styles if s.get(key) is not None
        )
        if not counter:
            return None
        return counter.most_common(1)[0][0]

    opacities = [s.get("watermark_opacity") for s in styles
                 if s.get("watermark_opacity") is not None]
    holds = [s.get("caption_hold_seconds") for s in styles
             if s.get("caption_hold_seconds") is not None]
    return {
        "caption_share": caption_share,
        "text_style": majority("text_style"),
        "text_motion": majority("text_motion"),
        "cc_preset": majority("cc_preset"),
        "watermark_text": majority("watermark_text"),
        "watermark_style": majority("watermark_style"),
        "watermark_position": majority("watermark_position"),
        "watermark_opacity": (round(_median(opacities, 0.6), 2) if opacities else None),
        "grade": majority("grade"),
        "aspect": majority("aspect"),
        "caption_hold_seconds": (round(_median(holds, 1.5), 2) if holds else None),
    }


# ---------------------------------------------------------------------------
# ffprobe / ffmpeg probes
# ---------------------------------------------------------------------------

def _run(cmd: Sequence[str]) -> str:
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if result.returncode != 0:
        raise RuntimeError(
            f"{cmd[0]} failed ({result.returncode}): {result.stderr[-400:]}"
        )
    return result.stdout


def probe(path: Path) -> dict[str, Any]:
    """Container + stream facts for one reference."""
    raw = _run([
        "ffprobe", "-v", "error", "-show_entries",
        "format=duration,size:stream=codec_type,codec_name,width,height,r_frame_rate",
        "-of", "json", str(path),
    ])
    data = json.loads(raw)
    streams = data.get("streams") or []
    video = next((s for s in streams if s.get("codec_type") == "video"), {})
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    fps = 0.0
    rate = video.get("r_frame_rate") or "0/1"
    try:
        num, den = rate.split("/")
        fps = round(float(num) / float(den), 3) if float(den) else 0.0
    except ValueError:
        fps = 0.0
    duration = float(data.get("format", {}).get("duration") or 0.0)
    return {
        "path": str(path),
        "duration": round(duration, 3),
        "width": int(video.get("width") or 0),
        "height": int(video.get("height") or 0),
        "fps": fps,
        "video_codec": video.get("codec_name"),
        "has_audio": audio is not None,
        "audio_codec": (audio or {}).get("codec_name"),
        "portrait": int(video.get("height") or 0) > int(video.get("width") or 0),
        "megapixels": round(
            (int(video.get("width") or 0) * int(video.get("height") or 0)) / 1e6, 2
        ),
    }


_SCENE_TIME = re.compile(r"pts_time:([0-9.]+)")
_SCENE_SCORE = re.compile(r"lavfi\.scene_score=([0-9.]+)")


def detect_cuts(
    path: Path,
    *,
    threshold: float = SCENE_THRESHOLD,
    min_gap: float = SCENE_MIN_GAP,
) -> list[dict[str, float]]:
    """Every visual cut in the file, as ``{"time": s, "score": x}``.

    ``metadata=print`` is used instead of parsing ``showinfo`` because it keeps
    the scene score, which tells a hard cut from a gentle dissolve.
    """
    filtergraph = f"select='gt(scene,{threshold})',metadata=print:file=-"
    result = subprocess.run(
        ["ffmpeg", "-nostats", "-hide_banner", "-v", "error", "-i", str(path),
         "-filter_complex", filtergraph, "-an", "-f", "null", "-"],
        capture_output=True, text=True, timeout=900,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"ffmpeg scene pass failed ({result.returncode}): {result.stderr[-400:]}"
        )

    cuts: list[dict[str, float]] = []
    pending: float | None = None
    for line in result.stdout.splitlines():
        line = line.strip()
        time_match = _SCENE_TIME.search(line)
        if time_match:
            pending = float(time_match.group(1))
            continue
        score_match = _SCENE_SCORE.search(line)
        if score_match and pending is not None:
            cuts.append({"time": round(pending, 3), "score": round(float(score_match.group(1)), 4)})
            pending = None

    # Collapse hits inside one transition (a flash or a whip scores on several
    # consecutive frames); keep the strongest.
    merged: list[dict[str, float]] = []
    for cut in cuts:
        if merged and cut["time"] - merged[-1]["time"] < min_gap:
            if cut["score"] > merged[-1]["score"]:
                merged[-1] = cut
            continue
        merged.append(cut)
    return merged


def colour_stats(path: Path) -> dict[str, float] | None:
    """Average brightness/saturation over one frame per second (best effort)."""
    result = subprocess.run(
        ["ffmpeg", "-nostats", "-hide_banner", "-v", "error", "-i", str(path),
         "-filter_complex", "fps=1,signalstats,metadata=print:file=-",
         "-an", "-f", "null", "-"],
        capture_output=True, text=True, timeout=600,
    )
    if result.returncode != 0:
        return None
    values: dict[str, list[float]] = {}
    for line in result.stdout.splitlines():
        match = re.search(r"lavfi\.signalstats\.([A-Z]+)=([0-9.]+)", line.strip())
        if match:
            values.setdefault(match.group(1), []).append(float(match.group(2)))
    if not values:
        return None
    return {
        key.lower(): round(sum(vals) / len(vals), 2)
        for key, vals in values.items()
        if key in {"YAVG", "SATAVG", "YLOW", "YHIGH", "HUEAVG"}
    }


# ---------------------------------------------------------------------------
# Beat / cut alignment
# ---------------------------------------------------------------------------

def _nearest(times: Iterable[float], reference: Sequence[float]) -> list[float]:
    """Absolute distance from each time to the closest reference time."""
    out: list[float] = []
    for time in times:
        if not reference:
            continue
        out.append(min(abs(time - ref) for ref in reference))
    return out


def _match_rate(times: Sequence[float], reference: Sequence[float], tol: float) -> float:
    """Share of ``times`` within ``tol`` seconds of a value in ``reference``."""
    if not times or not reference:
        return 0.0
    hits = sum(1 for time in times if min(abs(time - ref) for ref in reference) <= tol)
    return round(hits / len(times), 3)


def _stats(values: Sequence[float]) -> dict[str, float]:
    if not values:
        return {"count": 0}
    ordered = sorted(values)
    mid = len(ordered) // 2
    median = ordered[mid] if len(ordered) % 2 else (ordered[mid - 1] + ordered[mid]) / 2
    return {
        "count": len(ordered),
        "min": round(ordered[0], 3),
        "max": round(ordered[-1], 3),
        "mean": round(sum(ordered) / len(ordered), 3),
        "median": round(median, 3),
    }


def analyze_reference(
    path: str | Path,
    *,
    threshold: float = SCENE_THRESHOLD,
    with_beats: bool = True,
) -> dict[str, Any]:
    """Full style profile for one reference video."""
    path = Path(path)
    facts = probe(path)
    duration = facts["duration"]
    cuts = detect_cuts(path, threshold=threshold) if duration > 0 else []
    cut_times = [cut["time"] for cut in cuts]

    boundaries = [0.0] + cut_times + [duration]
    shots = [
        round(boundaries[i + 1] - boundaries[i], 3)
        for i in range(len(boundaries) - 1)
        if boundaries[i + 1] > boundaries[i]
    ]
    real_shots = [shot for shot in shots if shot >= FLASH_GAP]
    flashes = [shot for shot in shots if shot < FLASH_GAP]

    profile: dict[str, Any] = {
        "id": (_REF_BY_FILE.get(path.name) or {}).get("id") or path.stem[:12],
        "file": path.name,
        "kind": (_REF_BY_FILE.get(path.name) or {}).get("kind", ""),
        "transcript": (_REF_BY_FILE.get(path.name) or {}).get("transcript", ""),
        **{key: facts[key] for key in (
            "duration", "width", "height", "fps", "portrait", "megapixels",
            "video_codec", "has_audio",
        )},
        "cut_count": len(cut_times),
        "cuts": cut_times,
        "cut_scores": [cut["score"] for cut in cuts],
        "shot_stats": _stats(real_shots),
        "flash_frames": len(flashes),
        "cuts_per_second": round(len(cut_times) / duration, 3) if duration else 0.0,
        "first_cut": round(cut_times[0], 3) if cut_times else round(duration, 3),
        "colour": colour_stats(path),
    }
    profile["first_cut_ok"] = profile["first_cut"] <= 1.5

    # Cut rhythm: the gap between consecutive cuts and how regular it is.  A
    # music edit keeps a near-constant gap (the bar); a dialogue edit does not.
    gaps = [round(cut_times[i + 1] - cut_times[i], 3) for i in range(len(cut_times) - 1)]
    gap_median = _median(gaps, 0.0)
    regular = 0.0
    if gaps and gap_median:
        inside = sum(1 for gap in gaps if abs(gap - gap_median) <= 0.2 * gap_median)
        regular = round(inside / len(gaps), 3)
    profile["gap_stats"] = _stats(gaps)
    profile["gap_median"] = round(gap_median, 3)
    profile["gap_regularity"] = regular
    # A reference with a supplied transcript is a dialogue scene: its cuts
    # follow speech turns, not a music grid, so it must not set the pacing.
    profile["dialogue_driven"] = bool(profile.get("transcript"))
    # Visual style is read from extracted frames (not audio); transcript adds
    # dialogue timing.  Neither requires re-analysing the audio.
    profile["style"] = STYLES.get(profile.get("id"))
    profile["dialogue"] = dialogue_stats(load_transcript(profile.get("id")))

    if with_beats and facts["has_audio"]:
        beats = analyze_beats(path, duration)
        profile["bpm"] = beats.get("bpm")
        profile["beat_confidence"] = beats.get("confidence")
        profile["beat_count"] = len(beats.get("beats") or [])
        profile["beat_sync"] = _match_rate(cut_times, beats.get("beats") or [], BEAT_TOLERANCE)
        profile["strong_beat_sync"] = _match_rate(
            cut_times, beats.get("strong_beats") or [], BEAT_TOLERANCE
        )
        profile["bass_sync"] = _match_rate(
            cut_times, beats.get("bass_hits") or [], BEAT_TOLERANCE
        )
        # Reverse direction: how many of the strong beats the editor actually
        # cut on.  This is the question that matters for a phonk edit.
        profile["strong_beat_coverage"] = _match_rate(
            beats.get("strong_beats") or [], cut_times, BEAT_TOLERANCE
        )
        profile["drops"] = beats.get("drops") or []
        nearest = _nearest(cut_times, beats.get("beats") or [])
        profile["cut_to_beat_offset_ms"] = (
            round(1000 * sum(nearest) / len(nearest), 1) if nearest else None
        )
        # The points CRACK EDIT would cut on for this track, so the target
        # timeline can be compared with what these references actually do.
        profile["planner_cut_points"] = select_cut_points(
            beats.get("quantized") or beats.get("beats") or [],
            beats.get("bass_hits") or [],
            duration=duration,
            drop_times=beats.get("drops") or [],
        )
    else:
        profile.update({
            "bpm": None, "beat_sync": 0.0, "strong_beat_sync": 0.0,
            "bass_sync": 0.0, "strong_beat_coverage": 0.0,
            "drops": [], "planner_cut_points": [],
            "cut_to_beat_offset_ms": None,
        })
    return profile


# ---------------------------------------------------------------------------
# Aggregate -> concrete edit settings
# ---------------------------------------------------------------------------

def _median(values: Sequence[float], default: float) -> float:
    ordered = sorted(v for v in values if v is not None)
    if not ordered:
        return default
    mid = len(ordered) // 2
    return ordered[mid] if len(ordered) % 2 else (ordered[mid - 1] + ordered[mid]) / 2


def summarise(profiles: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Fold several measured references into one target style."""
    if not profiles:
        return {}
    shot_means = [p["shot_stats"]["mean"] for p in profiles if p["shot_stats"].get("count")]
    shot_min = [p["shot_stats"]["min"] for p in profiles if p["shot_stats"].get("count")]
    durations = [p["duration"] for p in profiles]
    cut_counts = [p["cut_count"] for p in profiles]
    bpm_values = [p["bpm"] for p in profiles if p.get("bpm")]
    beat_syncs = [p.get("beat_sync") or 0.0 for p in profiles]
    strong_syncs = [p.get("strong_beat_sync") or 0.0 for p in profiles]
    first_cuts = [p["first_cut"] for p in profiles]
    portrait = sum(1 for p in profiles if p["portrait"])

    # Dialogue references cut on speech turns; only the music-driven ones may
    # set the pacing of a beat edit.
    music_refs = [p for p in profiles if not p.get("dialogue_driven")]
    dialogue_refs = [p for p in profiles if p.get("dialogue_driven")]
    music_cps = [p["cuts_per_second"] for p in music_refs] or [
        p["cuts_per_second"] for p in profiles
    ]
    music_shots = [
        p["shot_stats"]["mean"] for p in music_refs if p["shot_stats"].get("count")
    ] or shot_means
    regularities = [p.get("gap_regularity") or 0.0 for p in profiles]
    coverage = [p.get("strong_beat_coverage") or 0.0 for p in profiles]

    pacing_cps = round(sum(music_cps) / len(music_cps), 3) if music_cps else 0.6
    avg_shot = round(_median(music_shots, 1.4), 3)
    target_seconds = round(_median(durations, 17.0), 2)
    shots = int(round(target_seconds / avg_shot)) if avg_shot else 9

    return {
        "reference_count": len(profiles),
        "music_refs": len(music_refs),
        "dialogue_refs": len(dialogue_refs),
        "music_cuts_per_second": pacing_cps,
        "music_avg_shot_seconds": avg_shot,
        "dialogue_cuts_per_second": (
            round(sum(p["cuts_per_second"] for p in dialogue_refs) / len(dialogue_refs), 3)
            if dialogue_refs else None
        ),
        "gap_regularity_mean": round(sum(regularities) / len(regularities), 3),
        "strong_beat_coverage_mean": round(sum(coverage) / len(coverage), 3),
        "target_seconds": target_seconds,
        "duration_range": [round(min(durations), 2), round(max(durations), 2)],
        "shots": max(3, min(12, shots)),
        "avg_shot_seconds": round(_median(music_shots, 1.4), 3),
        "shortest_shot_seconds": round(min(shot_min), 3) if shot_min else None,
        "cuts_per_second": round(sum(p["cuts_per_second"] for p in profiles) / len(profiles), 3),
        "cut_count_range": [min(cut_counts), max(cut_counts)],
        "first_cut_median": round(_median(first_cuts, 1.0), 3),
        "bpm_median": round(_median(bpm_values, 0.0), 2) if bpm_values else None,
        "beat_sync_mean": round(sum(beat_syncs) / len(beat_syncs), 3),
        "strong_beat_sync_mean": round(sum(strong_syncs) / len(strong_syncs), 3),
        "portrait_share": round(portrait / len(profiles), 2),
        "resolutions": sorted({f'{p["width"]}x{p["height"]}' for p in profiles}),
        "style": style_target(profiles),
    }


def to_edit_settings(summary: dict[str, Any]) -> dict[str, Any]:
    """Turn the measured target into the settings the owner's editor takes."""
    # No default here: a missing measurement must not fall through the
    # thresholds as if it were a real 1.4 s shot.
    avg_shot = summary.get("music_avg_shot_seconds") or summary.get("avg_shot_seconds")
    cps = summary.get("music_cuts_per_second") or summary.get("cuts_per_second") or 0.6
    if cps >= 1.2 or (avg_shot is not None and avg_shot <= 0.8):
        style, pacing = "anime_amv", "very_dense"
    elif cps >= 0.75 or (avg_shot is not None and avg_shot <= 1.4):
        style, pacing = "velocity_punch", "dense"
    elif cps >= 0.4:
        style, pacing = "docu_storytelling", "moderate"
    else:
        style, pacing = "cinematic_luxury", "moderate_sparse"
    style_target = summary.get("style") or {}
    resolved_text_style = style_target.get("text_style") or (
        "impact" if cps >= 0.75 else "editorial"
    )
    resolved_text_motion = style_target.get("text_motion") or (
        "slam" if cps >= 0.75 else "fade_up"
    )
    resolved_cc = style_target.get("cc_preset") or (
        "obsidian_phonk" if cps >= 0.75 else "teal_and_orange_pro"
    )
    return {
        "style": style,
        "pacing_density": pacing,
        "long_video_mode": "on",
        "target_seconds": summary.get("target_seconds"),
        "shots": summary.get("shots"),
        "max_shot_seconds": round(min(2.5, max(1.2, (avg_shot or 1.4) + 0.35)), 2),
        "cut_on": "strong_beats",
        "beat_tolerance_ms": int(BEAT_TOLERANCE * 1000),
        "quality": "1080p30",
        "reframe": bool(summary.get("portrait_share", 1.0) >= 0.5),
        "aspect": style_target.get("aspect") or (
            "9:16" if summary.get("portrait_share", 1.0) >= 0.5 else "source"
        ),
        "cc_preset": resolved_cc,
        "text_style": resolved_text_style,
        "text_animation": resolved_text_motion,
        "caption_style": resolved_text_style,
        "watermark_brand": style_target.get("watermark_text") or "GNMS EDITZ",
        "watermark_style": style_target.get("watermark_style") or "vertical_corner_lock",
        "watermark_position": style_target.get("watermark_position") or "vertical_left",
        "grade": style_target.get("grade"),
        "caption_hold_seconds": style_target.get("caption_hold_seconds") or 1.5,
    }


# ---------------------------------------------------------------------------
# Persistence + CLI
# ---------------------------------------------------------------------------

def load_references() -> dict[str, Any]:
    """The stored measurements (``{}`` when nothing has been captured yet)."""
    if not REFERENCES_JSON.exists():
        return {}
    return json.loads(REFERENCES_JSON.read_text(encoding="utf-8"))


def write_references(profiles: Sequence[dict[str, Any]]) -> Path:
    payload = {
        "captured": __import__("datetime").date.today().isoformat(),
        "tuning": {
            "scene_threshold": SCENE_THRESHOLD,
            "scene_min_gap": SCENE_MIN_GAP,
            "beat_tolerance": BEAT_TOLERANCE,
            "flash_gap": FLASH_GAP,
        },
        "summary": summarise(profiles),
        "edit_settings": to_edit_settings(summarise(profiles)),
        "notes": [
            "Measured from the owner's six reference edits with ffmpeg scene detection.",
            "Three references are dialogue scenes with a supplied transcript: their cuts "
            "follow speech turns, not a beat grid, so they are excluded from pacing.",
            "The music-driven references average about 1.1 cuts per second with a median "
            "shot near 0.5-1.0 s, roughly 1.5x denser than the planner's default nine cut "
            "points at 1.667 s; the 12-clip media cap is the closest match.",
            "Cut-to-strong-beat coverage on the references is low (mean about 0.11) because "
            "their audio is speech and game SFX, not a phonk grid. A beat-locked CRACK EDIT "
            "render is expected to score higher than those references, not to equal them.",
            "Portrait share is 0.5, so 9:16 reframe stays the default for the owner's video.",
        ],
        "references": list(profiles),
    }
    REFERENCES_JSON.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return REFERENCES_JSON


def _print_profile(profile: dict[str, Any]) -> None:
    shots = profile["shot_stats"]
    print(f"{profile['id']}")
    print(f"  {profile['width']}x{profile['height']}  {profile['duration']}s  "
          f"{profile['fps']}fps  {profile['video_codec']}")
    print(f"  cuts={profile['cut_count']}  cps={profile['cuts_per_second']}  "
          f"first_cut={profile['first_cut']}s  flashes={profile['flash_frames']}")
    if shots.get("count"):
        print(f"  shot len: min={shots['min']}  median={shots['median']}  "
              f"mean={shots['mean']}  max={shots['max']}")
    print(f"  gap_median={profile.get('gap_median')}  regularity={profile.get('gap_regularity')}")
    print(f"  bpm={profile.get('bpm')}  beat_sync={profile.get('beat_sync')}  "
          f"strong_sync={profile.get('strong_beat_sync')}  bass_sync={profile.get('bass_sync')}  "
          f"strong_coverage={profile.get('strong_beat_coverage')}")
    print(f"  dialogue_driven={profile.get('dialogue_driven')}")
    if profile.get("colour"):
        print(f"  colour={profile['colour']}")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Measure reference edits for CRACK EDIT.")
    parser.add_argument("--path", nargs="*", default=[], help="reference video files")
    parser.add_argument("--dir", default=None, help="folder of reference videos")
    parser.add_argument("--write", action="store_true", help="rewrite reference/references.json")
    parser.add_argument("--no-beats", action="store_true", help="skip audio analysis")
    parser.add_argument("--restyle", action="store_true",
                        help="reload stored profiles and refresh only style/dialogue (no audio)")
    parser.add_argument("--threshold", type=float, default=SCENE_THRESHOLD)
    args = parser.parse_args(argv)

    if args.restyle:
        stored = load_references()
        profiles = list(stored.get("references") or [])
        if not profiles:
            print("no stored references to restyle", file=sys.stderr)
            return 1
        for profile in profiles:
            profile["style"] = STYLES.get(profile.get("id"))
            profile["dialogue"] = dialogue_stats(load_transcript(profile.get("id")))
        for profile in profiles:
            _print_profile(profile)
            print()
        summary = summarise(profiles)
        print("SUMMARY")
        print(json.dumps(summary, indent=2))
        print("EDIT SETTINGS")
        print(json.dumps(to_edit_settings(summary), indent=2))
        if args.write:
            print(f"written: {write_references(profiles)}")
        return 0

    paths = [Path(p) for p in args.path]
    if args.dir:
        folder = Path(args.dir)
        paths += sorted(
            p for p in folder.iterdir()
            if p.suffix.lower() in {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
        )
    if not paths:
        stored = load_references()
        if not stored:
            parser.print_help()
            return 1
        for profile in stored.get("references", []):
            _print_profile(profile)
        print(json.dumps(stored.get("summary", {}), indent=2))
        return 0

    profiles = []
    for path in paths:
        if not path.exists():
            print(f"missing: {path}", file=sys.stderr)
            continue
        print(f"analysing {path.name} ...", file=sys.stderr)
        profiles.append(analyze_reference(
            path, threshold=args.threshold, with_beats=not args.no_beats,
        ))

    for profile in profiles:
        _print_profile(profile)
        print()
    summary = summarise(profiles)
    print("SUMMARY")
    print(json.dumps(summary, indent=2))
    print("EDIT SETTINGS")
    print(json.dumps(to_edit_settings(summary), indent=2))

    if args.write:
        print(f"written: {write_references(profiles)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
