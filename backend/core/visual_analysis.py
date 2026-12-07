"""Per-clip visual analysis and smart shot-window selection.

The Quick Edit pipeline used to keep the first ``duration`` seconds of every
clip.  That throws away the best part of most footage: the action usually
starts a beat or two in, and the opening frame is often a hand or a blur.

This module samples a clip with OpenCV (CPU-only, no model download) and scores
candidate windows on:

* **motion energy** – mean absolute difference between sampled frames,
* **sharpness** – Laplacian variance (focus / detail),
* **face presence** – Haar cascade hit ratio,
* **subject centrality** – how close the dominant subject is to frame centre,
* **interestingness** – a style-weighted blend of the above.

``select_best_window`` then returns the best 1.2–2.8 s window instead of the
clip start, and ``plan_shot_selection`` applies that to a batch of clips while
respecting the combined-duration budget.

Everything degrades gracefully: without OpenCV, or when a file cannot be
decoded, the full clip is returned with ``method="fallback"`` so callers never
need a second code path.
"""
from __future__ import annotations

import math
import statistics
import subprocess
from pathlib import Path
from typing import Any, Sequence

from .media import MediaError, probe

try:  # optional dependency, same policy as reframe.py
    import cv2
    HAS_OPENCV = True
except ImportError:  # pragma: no cover - depends on the install
    cv2 = None  # type: ignore
    HAS_OPENCV = False

MIN_WINDOW = 1.2
MAX_WINDOW = 2.8
DEFAULT_SAMPLES = 14
# Long videos are sampled more densely so a 1.5–2.5 s action peak is never
# missed between two samples.  Still CPU-friendly: one frame every ~0.5 s.
MAX_SAMPLES = 240

# Style weights: each tuple is (motion, sharpness, face, centrality).
# Energetic styles chase movement and faces; cinematic styles chase focus and
# composition; documentary styles chase the subject.
STYLE_WEIGHTS: dict[str, tuple[float, float, float, float]] = {
    "velocity_punch": (0.40, 0.20, 0.25, 0.15),
    "anime_amv": (0.38, 0.24, 0.23, 0.15),
    "cinematic_luxury": (0.15, 0.40, 0.30, 0.15),
    "saas_motion": (0.30, 0.35, 0.10, 0.25),
    "docu_storytelling": (0.10, 0.25, 0.45, 0.20),
    "balanced": (0.30, 0.25, 0.25, 0.20),
}


def _weights(style: str | None) -> tuple[float, float, float, float]:
    return STYLE_WEIGHTS.get(str(style or "").lower(), STYLE_WEIGHTS["balanced"])


def _face_cascade() -> Any:
    if not HAS_OPENCV:
        return None
    try:
        path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        cascade = cv2.CascadeClassifier(path)
        return None if cascade.empty() else cascade
    except Exception:  # pragma: no cover - broken OpenCV data
        return None


def _detect_faces(frame: Any) -> list[tuple[int, int, int, int]]:
    cascade = _face_cascade()
    if cascade is None:
        return []
    try:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = cascade.detectMultiScale(
            gray, scaleFactor=1.1, minNeighbors=5, minSize=(24, 24)
        )
        return [tuple(int(v) for v in face) for face in faces]
    except Exception:  # pragma: no cover - OpenCV edge case
        return []


def _sharpness(gray: Any) -> float:
    """Laplacian variance mapped to 0..1 (log scale, 2000 is very sharp)."""
    try:
        variance = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    except Exception:  # pragma: no cover - OpenCV edge case
        return 0.0
    return max(0.0, min(1.0, math.log1p(max(0.0, variance)) / math.log1p(2000.0)))


def _motion(gray: Any, previous: Any | None) -> float:
    if previous is None or gray.shape != previous.shape:
        return 0.0
    try:
        diff = cv2.absdiff(gray, previous)
        return max(0.0, min(1.0, float(diff.mean()) / 64.0))
    except Exception:  # pragma: no cover
        return 0.0


def _centrality(gray: Any, faces: Sequence[tuple[int, int, int, int]]) -> float:
    """1.0 when the subject is dead centre, 0.0 at the frame edge."""
    height, width = gray.shape[:2]
    if not height or not width:
        return 0.5
    if faces:
        x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
        cx = (x + w / 2.0) / width
        cy = (y + h / 2.0) / height
    else:
        # Gradient mass centre as a subject proxy when no face is found.
        try:
            import numpy as np

            gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
            gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
            mass = np.abs(gx) + np.abs(gy)
            total = float(mass.sum())
            if total <= 0:
                return 0.5
            columns = mass.sum(axis=0)
            rows = mass.sum(axis=1)
            cx = float((np.arange(width) * columns).sum() / total) / width
            cy = float((np.arange(height) * rows).sum() / total) / height
        except Exception:  # pragma: no cover
            return 0.5
    distance = math.hypot(cx - 0.5, cy - 0.5)
    return max(0.0, min(1.0, 1.0 - distance * 2.0))


def _sample_frames(path: Path, samples: int) -> tuple[list[dict[str, float]], float]:
    """Read evenly spaced frames and return per-frame metrics plus duration."""
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise MediaError(f"Could not open video for analysis: {path.name}")
    try:
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0) or 30.0
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        duration = total / fps if total > 0 else 0.0
        if duration <= 0:
            try:
                duration = float(probe(path).get("duration") or 0.0)
            except Exception:
                duration = 0.0
        if duration <= 0:
            raise MediaError(f"Could not read duration for {path.name}")
        samples = max(2, min(int(samples), MAX_SAMPLES))
        step = duration / samples
        frames: list[dict[str, float]] = []
        previous = None
        for index in range(samples):
            timestamp = min(duration - 0.01, index * step + step / 2.0)
            cap.set(cv2.CAP_PROP_POS_MSEC, max(0.0, timestamp) * 1000.0)
            ok, frame = cap.read()
            if not ok:
                continue
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = _detect_faces(frame)
            frames.append({
                "time": round(max(0.0, timestamp), 3),
                "motion": _motion(gray, previous),
                "sharpness": _sharpness(gray),
                "face": 1.0 if faces else 0.0,
                "centrality": _centrality(gray, faces),
            })
            previous = gray
        return frames, duration
    finally:
        cap.release()


def _normalise(values: Sequence[float]) -> list[float]:
    """Min-max normalise so each metric contributes fairly within one clip."""
    if not values:
        return []
    low, high = min(values), max(values)
    span = high - low
    if span < 1e-6:
        return [1.0 for _ in values]
    return [(value - low) / span for value in values]


def _score_windows(
    frames: Sequence[dict[str, float]],
    duration: float,
    style: str,
    min_window: float,
    max_window: float,
) -> list[dict[str, float]]:
    """Score every feasible window and return them sorted by interestingness."""
    if not frames:
        return []
    motion = _normalise([f["motion"] for f in frames])
    sharp = _normalise([f["sharpness"] for f in frames])
    centrality = _normalise([f["centrality"] for f in frames])
    faces = [f["face"] for f in frames]
    w_motion, w_sharp, w_face, w_centre = _weights(style)

    windows: list[dict[str, float]] = []
    for start_index in range(len(frames)):
        start = float(frames[start_index]["time"])
        for end_index in range(start_index, len(frames)):
            end = float(frames[end_index]["time"])
            length = end - start
            if length + 1e-6 < min_window:
                continue
            if length > max_window + 1e-6:
                break
            indices = range(start_index, end_index + 1)
            count = end_index - start_index + 1
            mean_motion = sum(motion[i] for i in indices) / count
            mean_sharp = sum(sharp[i] for i in indices) / count
            mean_face = sum(faces[i] for i in indices) / count
            mean_centre = sum(centrality[i] for i in indices) / count
            score = (
                w_motion * mean_motion
                + w_sharp * mean_sharp
                + w_face * mean_face
                + w_centre * mean_centre
            )
            windows.append({
                "start": round(start, 3),
                "end": round(min(duration, end), 3),
                "duration": round(min(duration, end) - start, 3),
                "motion": round(mean_motion, 4),
                "sharpness": round(mean_sharp, 4),
                "face": round(mean_face, 4),
                "centrality": round(mean_centre, 4),
                "interestingness": round(score, 4),
            })
    windows.sort(key=lambda w: (-w["interestingness"], w["start"]))
    return windows


def analyze_clip(
    path: str | Path,
    *,
    style: str = "velocity_punch",
    samples: int = DEFAULT_SAMPLES,
    min_window: float = MIN_WINDOW,
    max_window: float = MAX_WINDOW,
) -> dict[str, Any]:
    """Analyze one clip and return its best window plus the scoring detail.

    The return shape is stable whether or not OpenCV is installed:

    ``{clip, duration, best, windows, frames_sampled, method, style}``
    """
    clip = Path(path)
    min_window = max(0.4, float(min_window))
    max_window = max(min_window, float(max_window))
    if not clip.exists():
        raise MediaError(f"Clip does not exist: {clip.name}")
    if not HAS_OPENCV:
        try:
            duration = float(probe(clip).get("duration") or 0.0)
        except Exception:
            duration = 0.0
        return {
            "clip": str(clip),
            "duration": round(max(0.0, duration), 3),
            "best": {
                "start": 0.0,
                "end": round(max(0.0, duration), 3),
                "duration": round(max(0.0, duration), 3),
                "interestingness": 0.0,
            },
            "windows": [],
            "frames_sampled": 0,
            "method": "fallback_no_opencv",
            "style": style,
        }
    try:
        frames, duration = _sample_frames(clip, samples)
    except Exception as exc:
        try:
            duration = float(probe(clip).get("duration") or 0.0)
        except Exception:
            duration = 0.0
        return {
            "clip": str(clip),
            "duration": round(max(0.0, duration), 3),
            "best": {
                "start": 0.0,
                "end": round(max(0.0, duration), 3),
                "duration": round(max(0.0, duration), 3),
                "interestingness": 0.0,
            },
            "windows": [],
            "frames_sampled": 0,
            "method": "fallback_decode_error",
            "error": str(exc)[:200],
            "style": style,
        }

    if duration <= min_window:
        best = {
            "start": 0.0,
            "end": round(duration, 3),
            "duration": round(duration, 3),
            "interestingness": 0.0,
        }
        method = "full_clip"
        windows: list[dict[str, float]] = []
    else:
        windows = _score_windows(frames, duration, style, min_window, max_window)
        if windows:
            best = dict(windows[0])
            method = "opencv_scan"
        else:  # clip shorter than one full sample step
            best = {
                "start": 0.0,
                "end": round(duration, 3),
                "duration": round(duration, 3),
                "interestingness": 0.0,
            }
            method = "full_clip"

    return {
        "clip": str(clip),
        "duration": round(duration, 3),
        "best": best,
        "windows": windows[:20],
        "frames_sampled": len(frames),
        "method": method,
        "style": style,
        "averages": {
            "motion": round(statistics.mean(f["motion"] for f in frames), 4),
            "sharpness": round(statistics.mean(f["sharpness"] for f in frames), 4),
            "face": round(statistics.mean(f["face"] for f in frames), 4),
            "centrality": round(statistics.mean(f["centrality"] for f in frames), 4),
        },
    }


def trim_window(
    source: str | Path,
    output: str | Path,
    start: float,
    duration: float,
    *,
    fps: int = 30,
) -> Path:
    """Cut ``duration`` seconds from ``start`` and re-encode the window.

    Re-encoding (rather than stream copy) keeps the cut frame-accurate and
    gives every shot the same timebase before they are joined.
    """
    source = Path(source)
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    start = max(0.0, float(start))
    duration = max(0.05, float(duration))
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-ss", f"{start:.3f}", "-i", str(source),
        "-t", f"{duration:.3f}", "-an",
        "-vf", f"setpts=PTS-STARTPTS,fps={max(12, int(fps))}",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "24",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(output),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if proc.returncode != 0 or not output.exists() or output.stat().st_size == 0:
        raise MediaError(
            "Could not cut the selected shot window: " + (proc.stderr or "")[-600:]
        )
    return output


def plan_shot_selection(
    clips: Sequence[str | Path],
    *,
    style: str = "velocity_punch",
    min_window: float = MIN_WINDOW,
    max_window: float = MAX_WINDOW,
    samples: int = DEFAULT_SAMPLES,
    max_total: float = 72.0,
) -> dict[str, Any]:
    """Analyze a batch of clips and pick one window per clip.

    Returns ``{"shots": [...], "total": seconds, "style": style,
    "analyses": [...]}``.  Windows are shortened (never extended) when the
    combined budget would overflow.
    """
    shots: list[dict[str, Any]] = []
    analyses: list[dict[str, Any]] = []
    total = 0.0
    for index, clip in enumerate(clips):
        analysis = analyze_clip(
            clip, style=style, samples=samples,
            min_window=min_window, max_window=max_window,
        )
        analyses.append(analysis)
        best = analysis["best"]
        start = float(best.get("start") or 0.0)
        length = float(best.get("duration") or analysis["duration"])
        if max_total and total + length > max_total:
            length = max(min_window * 0.5, max_total - total)
        if length <= 0:
            continue
        shots.append({
            "index": index,
            "clip": str(clip),
            "start": round(start, 3),
            "end": round(start + length, 3),
            "duration": round(length, 3),
            "interestingness": best.get("interestingness", 0.0),
            "method": analysis["method"],
        })
        total += length
    return {
        "shots": shots,
        "total": round(total, 3),
        "style": style,
        "analyses": analyses,
    }


def _long_video_durations(
    duration: float,
    *,
    target_shots: int,
    target_duration: float,
    min_window: float,
    max_window: float,
    beat_interval: float | None,
    beat_cuts: Sequence[float] | None,
) -> list[float]:
    """Work out the length of every clip in the final ~15 s timeline.

    When ``beat_cuts`` is supplied (the strong beats picked from the music) the
    clip lengths are exactly the gaps between those beats, so every cut in the
    joined source lands on the music.  Without music we fall back to a uniform
    length (or a whole number of beats when a tempo is known).
    """
    if beat_cuts:
        boundaries = sorted({
            round(float(point), 3)
            for point in beat_cuts
            if 0.0 < float(point) < duration + 1e-6
        })
        durations: list[float] = []
        previous = 0.0
        for boundary in boundaries:
            gap = boundary - previous
            if gap >= 0.3:
                durations.append(round(gap, 3))
                previous = boundary
        if len(durations) >= 2:
            return durations

    count = max(3, min(int(target_shots), 12))
    if beat_interval and float(beat_interval) > 0:
        step = float(beat_interval)
        beats_per_clip = max(1, int(math.ceil(min_window / step)))
        if beats_per_clip * step > max_window:
            beats_per_clip = max(1, int(max_window / step))
        length = beats_per_clip * step
    else:
        length = float(target_duration) / count
    length = max(min_window, min(max_window, length))
    durations = [round(length, 3)] * count
    # The opening clip must break before the retention deadline (1.5 s) so the
    # plan keeps its "first cut" target without an off-beat forced cut.
    durations[0] = round(min(durations[0], 1.4), 3)
    return durations


def plan_long_video_shots(
    path: str | Path,
    *,
    style: str = "velocity_punch",
    target_shots: int = 9,
    target_duration: float = 15.0,
    min_window: float = 1.5,
    max_window: float = 2.5,
    beat_interval: float | None = None,
    beat_cuts: Sequence[float] | None = None,
    samples: int | None = None,
    max_total: float = 30.0,
) -> dict[str, Any]:
    """Cut one long video into 8–9 non-overlapping high-interest clips.

    This is the long-video branch of the pipeline: instead of keeping the first
    seconds of a 2–3 minute upload, sample the whole clip and choose the most
    interesting windows (motion + sharpness + faces + centrality, the same
    metrics ``analyze_clip`` uses).  Clip lengths are driven by ``beat_cuts``
    when music is present, so concatenating the windows produces a tight ~15 s
    timeline whose boundaries already sit on the strongest beats.

    Returns ``{shots, total, timeline_cuts, method, ...}``.  Shots are listed in
    playback order; ``timeline_cuts`` are the cumulative boundaries in the
    joined source (excluding 0), which the planner cuts on.
    """
    clip = Path(path)
    if not clip.exists():
        raise MediaError(f"Clip does not exist: {clip.name}")
    min_window = max(0.4, float(min_window))
    max_window = max(min_window, float(max_window))

    try:
        duration = float(probe(clip).get("duration") or 0.0)
    except Exception:
        duration = 0.0

    durations = _long_video_durations(
        duration, target_shots=target_shots, target_duration=target_duration,
        min_window=min_window, max_window=max_window,
        beat_interval=beat_interval, beat_cuts=beat_cuts,
    )
    total = round(sum(durations), 3)
    if max_total and total > max_total:
        scale = max_total / total
        durations = [round(d * scale, 3) for d in durations]
        total = round(sum(durations), 3)

    frames: list[dict[str, float]] = []
    method = "uniform_split"
    if HAS_OPENCV:
        try:
            count = samples or max(
                DEFAULT_SAMPLES,
                min(MAX_SAMPLES, int(max(24.0, duration * 2.0))),
            )
            frames, measured = _sample_frames(clip, count)
            if measured > 0:
                duration = measured
            method = "long_video_scan"
        except Exception:  # decoding must never block an edit
            frames = []

    shots: list[dict[str, Any]] = []
    if frames:
        times = [float(f["time"]) for f in frames]
        motion = _normalise([f["motion"] for f in frames])
        sharp = _normalise([f["sharpness"] for f in frames])
        centre = _normalise([f["centrality"] for f in frames])
        faces = [f["face"] for f in frames]
        w_motion, w_sharp, w_face, w_centre = _weights(style)
        starts = sorted({0.0, *times})

        def score(start: float, length: float) -> float | None:
            end = start + length
            picked = [
                i for i, t in enumerate(times) if start - 1e-6 <= t <= end + 1e-6
            ]
            if not picked:
                return None
            n = len(picked)
            return (
                w_motion * sum(motion[i] for i in picked) / n
                + w_sharp * sum(sharp[i] for i in picked) / n
                + w_face * sum(faces[i] for i in picked) / n
                + w_centre * sum(centre[i] for i in picked) / n
            )

        occupied: list[tuple[float, float]] = []
        for length in durations:
            best: tuple[float, float, float] | None = None
            for start in starts:
                if start + length > duration + 1e-6:
                    continue
                if any(start < e - 1e-6 and start + length > s + 1e-6 for s, e in occupied):
                    continue
                value = score(start, length)
                if value is None:
                    continue
                if best is None or value > best[2] + 1e-9:
                    best = (start, length, value)
            if best is None:
                # No free high-interest window: place it in the first gap.
                start = 0.0
                for s, e in sorted(occupied):
                    if start + length <= s + 1e-6:
                        break
                    start = max(start, e)
                if start + length > duration:
                    start = max(0.0, duration - length)
                best = (start, length, 0.0)
            occupied.append((best[0], best[0] + best[1]))
            shots.append({
                "start": round(best[0], 3),
                "end": round(best[0] + best[1], 3),
                "duration": round(best[1], 3),
                "interestingness": round(best[2], 4),
            })
        # Playback order front-loads the most interesting windows.
        shots.sort(key=lambda s: -s["interestingness"])
    else:
        # No OpenCV / decode failure: carve evenly spaced windows so the long
        # video is still split into short clips instead of one flat timeline.
        cursor = 0.0
        for length in durations:
            if cursor + length > duration:
                cursor = max(0.0, duration - length)
            shots.append({
                "start": round(cursor, 3),
                "end": round(cursor + length, 3),
                "duration": round(length, 3),
                "interestingness": 0.0,
            })
            cursor += length

    for index, shot in enumerate(shots):
        shot["clip"] = str(clip)
        shot["index"] = index
        shot["method"] = method

    timeline_cuts: list[float] = []
    cursor = 0.0
    for shot in shots:
        cursor += float(shot["duration"])
        timeline_cuts.append(round(cursor, 3))

    return {
        "enabled": True,
        "long_video": True,
        "method": method,
        "style": style,
        "shots": shots,
        "total": round(cursor, 3),
        "timeline_cuts": timeline_cuts,
        "target_duration": round(float(target_duration), 3),
        "shard_seconds": [round(float(s["duration"]), 3) for s in shots],
        "frames_sampled": len(frames),
        "source_duration": round(duration, 3),
    }


__all__ = [
    "analyze_clip",
    "plan_shot_selection",
    "plan_long_video_shots",
    "trim_window",
    "STYLE_WEIGHTS",
    "MIN_WINDOW",
    "MAX_WINDOW",
    "DEFAULT_SAMPLES",
    "MAX_SAMPLES",
    "HAS_OPENCV",
]
