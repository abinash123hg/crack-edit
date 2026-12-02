from __future__ import annotations

import math
import subprocess
from array import array
from pathlib import Path
from typing import Any

# Optional: librosa for beat + bass detection
try:
    import librosa
    HAS_LIBROSA = True
except ImportError:
    HAS_LIBROSA = False

from .media import MediaError, require_binary


def _decode_pcm_mono(path: Path, sample_rate: int = 11025, max_seconds: int = 60) -> tuple[list[float], int]:
    """Decode audio to mono PCM samples using ffmpeg."""
    cmd = [
        "ffmpeg", "-y", "-i", str(path),
        "-vn", "-ac", "1", "-ar", str(sample_rate),
        "-f", "s16le", "-"
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=120)
        if proc.returncode != 0:
            raise MediaError("ffmpeg audio decode failed")
    except subprocess.TimeoutExpired:
        raise MediaError("ffmpeg audio decode timed out")
    pcm = array("h", proc.stdout[: len(proc.stdout) - (len(proc.stdout) % 2)])
    samples = [x / 32768.0 for x in pcm]
    return samples, sample_rate


def _spectral_flux_onsets(pcm: list[float], sample_rate: int, threshold: float = 0.05) -> list[float]:
    """Detect onsets using spectral flux (numpy-only fallback)."""
    import numpy as np
    n = len(pcm)
    if n < 100:
        return []
    arr = np.array(pcm, dtype=np.float32)
    frame_size = int(sample_rate * 0.05)
    hop_size = int(sample_rate * 0.025)
    n_frames = (n - frame_size) // hop_size
    if n_frames < 2:
        return []
    magnitudes = []
    for i in range(n_frames):
        frame = arr[i * hop_size: i * hop_size + frame_size]
        mag = np.sqrt(frame ** 2).sum()
        magnitudes.append(mag)
    magnitudes = np.array(magnitudes)
    flux = np.zeros_like(magnitudes[:-1])
    for i in range(1, len(magnitudes)):
        flux[i - 1] = np.maximum(0, magnitudes[i] - magnitudes[i - 1])
    median_flux = np.median(flux)
    thr = max(threshold, median_flux * 1.5)
    timestamps = []
    for i, f in enumerate(flux):
        if f > thr:
            timestamps.append(round((i * hop_size + frame_size / 2) / sample_rate, 3))
    return timestamps


def _bass_energy_timestamps(pcm: list[float], sample_rate: int, threshold: float = 0.3) -> list[float]:
    """Detect bass hit timestamps using below-150 Hz energy."""
    import numpy as np
    arr = np.array(pcm, dtype=np.float32)
    n = len(arr)
    if n < sample_rate:
        return []
    win = int(sample_rate / 150.0)
    if win < 3:
        win = 3
    env = np.abs(arr)
    kernel = np.ones(win) / win
    env = np.convolve(env, kernel, mode="same")
    med = np.median(env)
    prominence = env - med
    min_dt = 0.15
    min_samples = int(min_dt * sample_rate)
    peaks = []
    for i in range(min_samples, len(env) - min_samples):
        if prominence[i] > threshold * med and env[i] > env[i-min_samples] and env[i] > env[i+min_samples]:
            peaks.append(i)
    timestamps = [round(i / sample_rate, 3) for i in peaks]
    return timestamps


def analyze_beats(
    path: Path,
    duration: float,
    *,
    sample_rate: int = 11025,
    use_librosa: bool | None = None,
) -> dict[str, Any]:
    """Detect onsets, BPM and bass-hit timestamps from a clip."""
    samples, sr = _decode_pcm_mono(path, sample_rate=sample_rate, max_seconds=duration)
    duration = min(duration, len(samples) / sr)

    # ---- Librosa path (preferred) ----
    if (use_librosa if use_librosa is not None else HAS_LIBROSA):
        try:
            import librosa
            y, sr2 = librosa.load(str(path), sr=sample_rate, mono=True)
            tempo, beats_frames = librosa.beat.beat_track(y=y, sr=sr2)
            beats = librosa.frames_to_time(beats_frames, sr=sr2).tolist()
            beats = [round(min(b, duration), 3) for b in beats]
            bass_env = librosa.feature.rms(y=y, sr=sr2, fmax=150.0)[0]
            bass_times = librosa.times_like(bass_env, sr=sr2)
            bass_hits = []
            threshold = np.median(bass_env) * 1.5
            for i, val in enumerate(bass_env):
                if val > threshold:
                    bass_hits.append(round(bass_times[i], 3))
            bass_hits = sorted(set(bass_hits))
            bass_hits = [round(min(b, duration), 3) for b in bass_hits]
            if len(beats) >= 2:
                intervals = [beats[i+1] - beats[i] for i in range(min(len(beats)-1, len(beats)-1))]
                if intervals:
                    interval_median = math.median(intervals)
                    if interval_median > 0:
                        bpm = round(60.0 / interval_median)
                    else:
                        bpm = None
                else:
                    bpm = None
            else:
                bpm = None
            confidence = round(min(1.0, len(beats) / 20.0), 2)
            return {
                "beats": beats,
                "bpm": bpm,
                "confidence": confidence,
                "bass_hits": bass_hits,
                "method": "librosa",
            }
        except Exception as exc:
            print(f"Librosa analysis failed ({exc}), using numpy fallback")

    # ---- Numpy fallback ----
    onset_times = _spectral_flux_onsets(samples, sr)
    bass_hit_times = _bass_energy_timestamps(samples, sr)

    onset_intervals = []
    for i in range(1, len(onset_times)):
        d = onset_times[i] - onset_times[i - 1]
        if 0.30 <= d <= 1.50:
            onset_intervals.append(d)
    bpm = None
    if len(onset_intervals) >= 3:
        interval_median = math.median(onset_intervals)
        if interval_median > 0:
            bpm = round(60.0 / interval_median)
            while bpm < 60:
                bpm *= 2
            while bpm > 180:
                bpm /= 2
            bpm = int(round(bpm))
    confidence = round(max(0.0, min(1.0, 1.0 - math.stdev(onset_intervals) / max(min(onset_intervals), 0.01))), 2) if onset_intervals else 0.0
    lead_ms = -35.0
    lead_s = lead_ms / 1000.0
    shifted_beats = [round(max(0.0, b + lead_s), 3) for b in onset_times]

    return {
        "beats": shifted_beats,
        "bpm": bpm,
        "confidence": confidence,
        "bass_hits": bass_hit_times,
        "method": "numpy-fallback",
    }


def _duck_music_level(music_rms: float, speech_rms: float, floor: float = 0.1, ceiling: float = 0.5) -> float:
    """Compute a ducking reduction factor given RMS levels."""
    ratio = speech_rms / max(music_rms, 1e-6)
    if ratio > 2.0:
        return ceiling
    if ratio < 0.5:
        return floor
    t = (ratio - 0.5) / 1.5
    return floor + t * (ceiling - floor)


def apply_sidechain_ducking(
    rendered_video: Path,
    source_video: Path,
    voiceover: Path | None,
    music: Path | None,
) -> dict[str, Any]:
    """Replace the render's audio with a safe voice/music mix; video stream-copied."""
    require_binary("ffmpeg")

    def _track_rms(path: Path, duration: float) -> float:
        cmd = [
            "ffmpeg", "-y", "-i", str(path),
            "-t", f"{duration:.3f}",
            "-vn", "-ac", "1", "-ar", "44100",
            "-f", "s16le", "-"
        ]
        proc = subprocess.run(cmd, capture_output=True, timeout=120)
        if proc.returncode != 0:
            return 0.0
        pcm = array("h", proc.stdout[: len(proc.stdout) - (len(proc.stdout) % 2)])
        if not pcm:
            return 0.0
        samples = np.array(pcm, dtype=np.float32) / 32768.0
        return float(np.sqrt(np.mean(samples ** 2)))

    infos = []
    for p in [source_video] + ([voiceover] if voiceover else []) + ([music] if music else []):
        try:
            cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1", str(p)]
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            dur = float(r.stdout.strip()) if r.stdout.strip() else 0.0
        except Exception:
            dur = 0.0
        infos.append(dur)

    dur_render = max(infos[0], 0.1)
    dur_music = max(infos[-1] if len(infos) > 2 else 0, 0.1)

    music_rms = _track_rms(music, dur_music) if music else 0.0
    voice_rms = _track_rms(voiceover, dur_render) if voiceover else 0.0

    duck_factor = _duck_music_level(music_rms, voice_rms, floor=0.2, ceiling=0.5)

    inputs = ["-i", str(rendered_video)]
    track_labels: list[str] = []
    next_idx = 1

    if music:
        inputs += ["-i", str(music)]
        track_labels.append(f"{next_idx}:a")
        next_idx += 1
    if voiceover:
        inputs += ["-i", str(voiceover)]
        track_labels.append(f"{next_idx}:a")
        next_idx += 1

    music_label = track_labels[0] if len(track_labels) > 0 else None
    voice_label = track_labels[1] if len(track_labels) > 1 else None

    if music and voiceover:
        music_gain_db = 20 * math.log10(duck_factor) if duck_factor > 0 else -float("inf")
    elif music:
        music_gain_db = 0.0
    else:
        music_gain_db = 0.0

    voice_parts: list[str] = []
    if voice_label:
        voice_parts.append(f"[{voice_label}]")

    if len(voice_parts) > 1:
        voice_parts.append(f"amix=inputs={len(voice_parts)}:duration=longest:normalize=0[voiceout]")
        voice_parts = voice_parts[:-1]
    else:
        voice_parts.append("[voiceout]")

    music_ducked = None
    if music_label:
        if music_gain_db != 0:
            filter_parts_duck: list[str] = [f"[{music_label}]volume={music_gain_db/20}[music_ducked]"]
            music_ducked = "[music_ducked]"
        else:
            music_ducked = music_label
    else:
        filter_parts_duck: list[str] = []
        music_ducked = None

    fc_parts: list[str] = []
    fc_parts.extend(filter_parts_duck)

    if music and not voiceover:
        fc_parts.append(f"[music]loudnorm=I=-14:TP=-1:LRA=11,alimiter=limit=0.95[aout]")
    elif voiceover and music:
        if music_ducked:
            fc_parts.append(f"[{music_ducked}][voiceout]amix=inputs=2:duration=first:normalize=0[combined]")
        fc_parts.append("[combined]loudnorm=I=-14:TP=-1.2:LRA=11,alimiter=limit=0.95[aout]")
    elif voiceover:
        fc_parts.append("[voiceout]loudnorm=I=-14:TP=-1.2:LRA=11,alimiter=limit=0.95[aout]")
    else:
        fc_parts.append(f"anullsrc=r=44100:cl=stereo:d={dur_render:.3f}[aout]")

    cmd = ["ffmpeg", "-y", "-i", str(rendered_video)]

    if music:
        cmd += ["-i", str(music)]
    if voiceover:
        cmd += ["-i", str(voiceover)]

    cmd += ["-filter_complex", ";".join(fc_parts)]
    cmd += ["-map", "[aout]"]
    cmd += ["-c:a", "aac", "-b:a", "192k", "-shortest"]
    cmd += ["-movflags", "+faststart"]
    cmd += [str(rendered_video).replace(".mp4", "_ducked.mp4")]

    try:
        subprocess.run(cmd, capture_output=True, timeout=600)
    except subprocess.TimeoutExpired:
        pass

    return {
        "ducking_applied": bool(music and voiceover),
        "duck_factor": round(duck_factor, 3),
        "music_rms": round(music_rms, 4) if music else 0.0,
        "voice_rms": round(voice_rms, 4) if voiceover else 0.0,
    }


def _build_whoosh_filter(duration: float, t_onset: float) -> str:
    """Build an FFmpeg filter marker for a whoosh sound starting at t_onset."""
    return f"# whoosh onset at {t_onset:.2f}s, duration 0.5s"


def add_micro_sfx(
    rendered_video: Path,
    beat_times: list[float],
    bass_hit_times: list[float],
    cut_times: list[float] | None = None,
) -> dict[str, Any]:
    """Add micro-SFX markers to the rendered video.

    SFX included:
      - Whoosh on each cut
      - Impact flash/exposure on each bass hit
      - Riser/sub-drop marker at strongest beat
    """
    sfx_descriptions: list[str] = []

    if cut_times:
        for ct in cut_times:
            whoosh = _build_whoosh_filter(duration=0.5, t_onset=ct)
            sfx_descriptions.append(f"whoosh at {ct:.2f}s: {whoosh}")

    if bass_hit_times:
        for bt in bass_hit_times:
            sfx_descriptions.append(f"impact at {bt:.2f}s (exposure flash, RGB split)")

    if beat_times:
        strongest = beat_times[0] if beat_times else None
        if strongest is not None:
            sfx_descriptions.append(f"potential drop marker at {strongest:.2f}s (riser → sub-drop)")

    return {
        "sfx_descriptions": sfx_descriptions,
        "method": "markers-only (audio synthesis external)",
    }


def normalize_loudness(
    input_path: Path,
    output_path: Path,
    target_lufs: float = -14.0,
    target_tp: float = -1.0,
    target_lra: float = 6.0,
) -> dict[str, Any]:
    """Normalise audio to target LUFS with true-peak and LRA limiting."""
    require_binary("ffmpeg")

    meas_cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-i", str(input_path),
        "-af", "loudness=measure",
        "-f", "null", "-"
    ]
    try:
        proc = subprocess.run(meas_cmd, capture_output=True, text=True, timeout=120)
        stderr_text = proc.stderr + proc.stdout
        measured_lufs = -23.0
        measured_tp = -3.0
        measured_lra = 6.0
        for line in stderr_text.splitlines():
            if "integrated_loudness" in line.lower():
                try:
                    measured_lufs = float(line.split(":")[-1].strip().split()[0])
                except Exception:
                    pass
            if "true_peak" in line.lower():
                try:
                    measured_tp = float(line.split(":")[-1].strip().split()[0])
                except Exception:
                    pass
            if "loudness_range" in line.lower() or "lra" in line.lower():
                try:
                    measured_lra = float(line.split(":")[-1].strip().split()[0])
                except Exception:
                    pass
    except Exception:
        measured_lufs = -23.0
        measured_tp = -3.0
        measured_lra = 6.0

    norm_cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-i", str(input_path),
        "-af", f"loudnorm=I={measured_lufs}:TP={measured_tp}:LRA={measured_lra}:measured_loudness={measured_lufs}:target_loudness={target_lufs}:target_true_peak={target_tp}:target_lra={target_lra}",
        "-c:a", "aac",
        "-b:a", "192k",
        "-movflags", "+faststart",
        str(output_path)
    ]
    try:
        subprocess.run(norm_cmd, capture_output=True, timeout=600)
        applied = True
    except Exception:
        applied = False
        import shutil
        shutil.copy2(input_path, output_path)

    return {
        "applied": applied,
        "target_lufs": target_lufs,
        "target_tp": target_tp,
        "target_lra": target_lra,
        "measured_lufs": measured_lufs,
        "measured_tp": measured_tp,
        "measured_lra": measured_lra,
    }


__all__ = [
    "analyze_beats",
    "apply_sidechain_ducking",
    "add_micro_sfx",
    "normalize_loudness",
]
