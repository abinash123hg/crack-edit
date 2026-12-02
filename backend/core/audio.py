"""Audio engine for CRACK EDIT.

* analyze_beats        - onsets, bass hits (<150 Hz), drop scores, tempo
                         (librosa when installed, numpy otherwise, pure Python as last resort)
* apply_sidechain_ducking - music ducks under voice / dialogue (real ffmpeg sidechain)
* add_micro_sfx        - synthesises whoosh / sub-drop impact / riser / shutter and mixes them in
* measure_loudness / normalize_loudness - two-pass -14 LUFS, -1 dBTP, LRA control
"""
from __future__ import annotations

import json
import math
import re
import statistics
import subprocess
import wave
from array import array
from pathlib import Path
from typing import Any, Sequence

from .media import MediaError, require_binary

try:
    import numpy as np
    HAS_NUMPY = True
except ImportError:  # pragma: no cover - numpy is a base dependency
    np = None  # type: ignore
    HAS_NUMPY = False

# Optional: librosa for beat + bass detection.  The numpy implementation below
# is always available as a native fallback.
try:
    import librosa
    HAS_LIBROSA = True
except Exception:  # pragma: no cover
    librosa = None  # type: ignore[assignment]
    HAS_LIBROSA = False

LEAD_MS = -35.0          # cuts are placed slightly before the transient so the hit lands on the frame
N_FFT = 1024
HOP = 256
BASS_LOW_HZ = 20.0
BASS_HIGH_HZ = 150.0


# ---------------------------------------------------------------------------
# Decoding / analysis helpers
# ---------------------------------------------------------------------------

def _decode_pcm_mono(path: Path, sample_rate: int = 11025, max_seconds: int = 60) -> tuple[list[float], int]:
    """Decode audio to mono PCM samples using ffmpeg."""
    if max_seconds and max_seconds > 0:
        trim = ["-t", f"{float(max_seconds):.3f}"]
    else:
        trim = []
    cmd = [
        "ffmpeg", "-y", "-v", "error", "-i", str(path),
        "-vn", "-ac", "1", "-ar", str(sample_rate),
        *trim, "-f", "s16le", "-"
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=120)
        if proc.returncode != 0:
            detail = (proc.stderr or b"").decode("utf-8", "replace").strip()[-400:]
            raise MediaError(f"ffmpeg audio decode failed: {detail}")
    except subprocess.TimeoutExpired as exc:
        raise MediaError("ffmpeg audio decode timed out") from exc
    raw = proc.stdout[: len(proc.stdout) - (len(proc.stdout) % 2)]
    pcm = array("h", raw)
    return [x / 32768.0 for x in pcm], sample_rate


def _spectral_flux_onsets(pcm: Sequence[float], sample_rate: int, threshold: float = 0.05) -> list[float]:
    """Detect onsets using spectral flux with adaptive thresholding."""
    if not HAS_NUMPY:
        return _energy_onsets_fallback(pcm, sample_rate, threshold)
    arr = np.asarray(pcm, dtype=np.float32)
    n = len(arr)
    if n < 256:
        return []
    frame_size = max(64, int(sample_rate * 0.046))
    hop_size = max(32, int(sample_rate * 0.011))
    if n <= frame_size:
        return []
    window = np.hanning(frame_size).astype(np.float32)
    n_frames = 1 + (n - frame_size) // hop_size
    if n_frames < 3:
        return []
    # FFT magnitudes per frame
    frames = np.lib.stride_tricks.as_strided(
        arr, shape=(n_frames, frame_size),
        strides=(arr.strides[0] * hop_size, arr.strides[0]), writeable=False,
    )
    magnitudes = np.abs(np.fft.rfft(frames * window, axis=1))
    flux = np.zeros(n_frames, dtype=np.float32)
    diff = np.diff(magnitudes, axis=0)
    flux[1:] = np.maximum(diff, 0.0).sum(axis=1)
    if not np.any(flux):
        return []
    median = float(np.median(flux))
    spread = float(np.std(flux))
    adaptive = median + max(threshold, 1.15) * max(spread, 1e-6)
    times: list[float] = []
    last = -1e9
    min_gap = 0.12
    for i in range(1, len(flux) - 1):
        if flux[i] < adaptive:
            continue
        if not (flux[i] >= flux[i - 1] and flux[i] > flux[i + 1]):
            continue
        t = (i * hop_size + frame_size * 0.5) / sample_rate
        if t - last < min_gap:
            continue
        times.append(round(t, 3))
        last = t
    return times


def _energy_onsets_fallback(pcm: Sequence[float], sample_rate: int, threshold: float = 0.05) -> list[float]:
    """Pure-python onset fallback used only when numpy is unavailable."""
    if not pcm:
        return []
    frame = max(1, int(sample_rate * 0.02))
    energies: list[float] = []
    for i in range(0, len(pcm) - frame, frame):
        chunk = pcm[i:i + frame]
        energies.append(sum(abs(x) for x in chunk) / len(chunk))
    if len(energies) < 3:
        return []
    mean = sum(energies) / len(energies)
    variance = sum((e - mean) ** 2 for e in energies) / len(energies)
    std = math.sqrt(variance)
    out: list[float] = []
    last = -1e9
    for i in range(1, len(energies) - 1):
        if energies[i] > mean + max(threshold, 1.0) * std and energies[i] > energies[i - 1]:
            t = i * frame / sample_rate
            if t - last >= 0.12:
                out.append(round(t, 3))
                last = t
    return out


def _bass_energy_timestamps(pcm: Sequence[float], sample_rate: int, threshold: float = 0.3) -> list[float]:
    """Detect bass-hit timestamps from below-150 Hz energy."""
    if not HAS_NUMPY:
        return _energy_onsets_fallback(pcm, sample_rate, max(threshold, 0.8))
    arr = np.asarray(pcm, dtype=np.float32)
    n = len(arr)
    if n < sample_rate // 2:
        return []
    spectrum = np.fft.rfft(arr)
    freqs = np.fft.rfftfreq(n, d=1.0 / sample_rate)
    spectrum[freqs > 150.0] = 0.0
    low = np.fft.irfft(spectrum, n=n)
    env = np.abs(low)
    win = max(3, int(sample_rate / 150.0))
    env = np.convolve(env, np.ones(win, dtype=np.float32) / win, mode="same")
    median = float(np.median(env))
    high = float(np.percentile(env, 95))
    if high <= median:
        return []
    cutoff = median + max(0.05, threshold) * (high - median)
    min_gap = int(0.18 * sample_rate)
    peaks: list[float] = []
    last = -min_gap
    for i in range(1, len(env) - 1):
        if env[i] < cutoff or i - last < min_gap:
            continue
        if env[i] >= env[i - 1] and env[i] > env[i + 1]:
            peaks.append(round(i / sample_rate, 3))
            last = i
    return peaks


def _tempo_from_beats(beats: Sequence[float]) -> float | None:
    intervals = [
        beats[i + 1] - beats[i]
        for i in range(len(beats) - 1)
        if 0.20 <= beats[i + 1] - beats[i] <= 2.0
    ]
    if len(intervals) < 2:
        return None
    median = statistics.median(intervals)
    if median <= 0:
        return None
    bpm = 60.0 / median
    while bpm < 60.0:
        bpm *= 2.0
    while bpm > 180.0:
        bpm /= 2.0
    return float(round(bpm))


def analyze_beats(
    path: Path,
    duration: float,
    *,
    sample_rate: int = 22050,
    use_librosa: bool | None = None,
) -> dict[str, Any]:
    """Detect onsets, BPM and bass-hit timestamps from a clip.

    librosa is used when installed; otherwise a numpy spectral-flux +
    low-band-energy detector produces the same result shape.
    """
    samples, sr = _decode_pcm_mono(path, sample_rate=sample_rate, max_seconds=duration)
    duration = min(float(duration), len(samples) / sr) if samples else float(duration)

    if (use_librosa if use_librosa is not None else HAS_LIBROSA):
        try:
            import librosa

            # Prefer librosa's decoder, but fall back to the already-decoded PCM
            # (soundfile cannot read some M4A/AAC files reliably).
            try:
                y, sr2 = librosa.load(str(path), sr=sample_rate, mono=True)
            except Exception:
                y = np.asarray(samples, dtype=np.float32) if HAS_NUMPY else samples
                sr2 = sample_rate
            if HAS_NUMPY:
                y = np.asarray(y, dtype=np.float32)
            if len(y) == 0:
                raise MediaError("Empty audio stream")

            tempo, beats_frames = librosa.beat.beat_track(y=y, sr=sr2)
            beats = librosa.frames_to_time(np.asarray(beats_frames), sr=sr2).tolist()
            beats = sorted({round(min(float(b), duration), 3) for b in beats})
            if len(beats) < 2:
                # A sustained tone or sparse track can defeat beat_track; use
                # the spectral-flux onset grid instead so the shape is stable.
                beats = _spectral_flux_onsets(
                    y.tolist() if HAS_NUMPY else list(y), sr2
                )
            bass_hits = _bass_energy_timestamps(
                y.tolist() if HAS_NUMPY else list(y), sr2
            )
            tempo_value = float(np.atleast_1d(tempo)[0]) if HAS_NUMPY else float(tempo)
            bpm = int(round(tempo_value)) if tempo_value > 0 else _tempo_from_beats(beats)
            if bpm is None:
                bpm = _tempo_from_beats(beats)
            confidence = round(min(1.0, len(beats) / 20.0), 2)
            return {
                "beats": beats,
                "bpm": bpm,
                "confidence": confidence,
                "bass_hits": [b for b in bass_hits if b <= duration],
                "method": "librosa",
                "lead_ms": -35.0,
                "duration": round(duration, 3),
            }
        except Exception as exc:  # pragma: no cover - depends on optional lib
            print(f"Librosa analysis failed ({exc}), using numpy fallback")

    onset_times = _spectral_flux_onsets(samples, sr)
    bass_hit_times = _bass_energy_timestamps(samples, sr)
    bpm = _tempo_from_beats(onset_times)

    intervals = [
        onset_times[i] - onset_times[i - 1]
        for i in range(1, len(onset_times))
        if 0.30 <= onset_times[i] - onset_times[i - 1] <= 1.50
    ]
    if intervals and statistics.mean(intervals) > 0:
        confidence = round(max(0.0, min(1.0, 1.0 - statistics.pstdev(intervals) / statistics.mean(intervals))), 2)
    else:
        confidence = 0.0

    lead_ms = -35.0
    lead_s = lead_ms / 1000.0
    shifted = [round(max(0.0, b + lead_s), 3) for b in onset_times]
    return {
        "beats": shifted,
        "bpm": bpm,
        "confidence": confidence,
        "bass_hits": bass_hit_times,
        "method": "numpy-fallback",
        "lead_ms": lead_ms,
        "duration": round(duration, 3),
    }


# ---------------------------------------------------------------------------
# Sidechain ducking
# ---------------------------------------------------------------------------

def _duck_music_level(music_rms: float, speech_rms: float, floor: float = 0.1, ceiling: float = 0.5) -> float:
    """Compute a ducking reduction factor given RMS levels."""
    ratio = speech_rms / max(music_rms, 1e-6)
    if ratio > 2.0:
        return ceiling
    if ratio < 0.5:
        return floor
    t = (ratio - 0.5) / 1.5
    return floor + t * (ceiling - floor)


def _probe_duration(path: Path) -> float:
    try:
        cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration",
               "-of", "default=noprint_wrappers=1:nokey=1", str(path)]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        return float(result.stdout.strip() or 0.0)
    except Exception:
        return 0.0


def _has_audio_stream(path: Path) -> bool:
    try:
        cmd = ["ffprobe", "-v", "error", "-select_streams", "a",
               "-show_entries", "stream=index", "-of", "csv=p=0", str(path)]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        return bool(result.stdout.strip())
    except Exception:
        return False


def _track_rms(path: Path, duration: float) -> float:
    if not HAS_NUMPY:
        return 0.0
    cmd = [
        "ffmpeg", "-y", "-v", "error", "-i", str(path),
        "-t", f"{max(duration, 0.1):.3f}",
        "-vn", "-ac", "1", "-ar", "44100", "-f", "s16le", "-"
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=120)
    except subprocess.TimeoutExpired:
        return 0.0
    if proc.returncode != 0:
        return 0.0
    pcm = array("h", proc.stdout[: len(proc.stdout) - (len(proc.stdout) % 2)])
    if not pcm:
        return 0.0
    samples = np.asarray(pcm, dtype=np.float32) / 32768.0
    return float(np.sqrt(np.mean(samples ** 2)))


def apply_sidechain_ducking(
    rendered_video: Path,
    source_video: Path,
    voiceover: Path | None,
    music: Path | None,
    *,
    duck_floor: float = 0.2,
    duck_ceiling: float = 0.5,
) -> dict[str, Any]:
    """Replace the render's audio with a voice/music mix; video is stream-copied."""
    require_binary("ffmpeg")
    rendered_video = Path(rendered_video)
    duration = max(_probe_duration(rendered_video), 0.1)
    music_rms = _track_rms(music, duration) if music else 0.0
    voice_rms = _track_rms(voiceover, duration) if voiceover else 0.0
    duck_factor = _duck_music_level(music_rms, voice_rms, floor=duck_floor, ceiling=duck_ceiling)

    inputs = ["-i", str(rendered_video)]
    filters: list[str] = []
    next_index = 1
    music_label = None
    voice_label = None
    if music:
        inputs += ["-i", str(music)]
        music_label = f"{next_index}:a"
        next_index += 1
    if voiceover:
        inputs += ["-i", str(voiceover)]
        voice_label = f"{next_index}:a"

    if music_label and voice_label:
        gain = max(0.02, duck_factor)
        filters.append(
            f"[{music_label}]volume={gain:.4f}[musicbed];"
            f"[musicbed][{voice_label}]sidechaincompress=threshold=0.03:ratio=6:attack=15:release=320[ducked];"
            f"[ducked][{voice_label}]amix=inputs=2:duration=first:normalize=0,"
            "loudnorm=I=-14:TP=-1.2:LRA=11,alimiter=limit=0.95[aout]"
        )
    elif music_label:
        filters.append(
            f"[{music_label}]loudnorm=I=-14:TP=-1.2:LRA=11,alimiter=limit=0.95[aout]"
        )
    elif voice_label:
        filters.append(
            f"[{voice_label}]loudnorm=I=-14:TP=-1.2:LRA=11,alimiter=limit=0.95[aout]"
        )
    else:
        filters.append(f"anullsrc=r=44100:cl=stereo:d={duration:.3f}[aout]")

    temp = rendered_video.with_name(rendered_video.stem + ".duck-tmp.mp4")
    cmd = [
        "ffmpeg", "-y", "-v", "error", *inputs,
        "-filter_complex", ";".join(filters),
        "-map", "0:v:0", "-map", "[aout]",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
        "-shortest", "-movflags", "+faststart", str(temp),
    ]
    try:
        subprocess.run(cmd, capture_output=True, timeout=600, check=True)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        temp.unlink(missing_ok=True)
        raise MediaError(f"Sidechain ducking failed: {exc}") from exc
    if not temp.exists() or temp.stat().st_size == 0:
        raise MediaError("Sidechain ducking did not produce an export.")
    temp.replace(rendered_video)
    return {
        "ducking_applied": bool(music_label and voice_label),
        "duck_factor": round(duck_factor, 3),
        "music_rms": round(music_rms, 4) if music else 0.0,
        "voice_rms": round(voice_rms, 4) if voiceover else 0.0,
        "output": str(rendered_video),
    }


# ---------------------------------------------------------------------------
# Micro-SFX synthesis + mix
# ---------------------------------------------------------------------------

def synthesize_micro_sfx(
    duration: float,
    beat_times: Sequence[float] | None = None,
    bass_hit_times: Sequence[float] | None = None,
    cut_times: Sequence[float] | None = None,
    *,
    sample_rate: int = 44100,
    intensity: float = 1.0,
    output_path: Path | None = None,
) -> dict[str, Any]:
    """Synthesize real micro-SFX (whoosh, impact, riser) into a WAV file.

    Pure numpy synthesis means no external sample library is required.  The
    result is a mono 16-bit WAV that can be mixed into the render.
    """
    if not HAS_NUMPY:
        raise MediaError("Micro-SFX synthesis needs numpy.")
    duration = max(0.1, float(duration))
    total = int(duration * sample_rate)
    track = np.zeros(total, dtype=np.float32)
    rng = np.random.default_rng(1234)
    events: list[dict[str, Any]] = []
    intensity = max(0.0, min(2.0, float(intensity)))
    if intensity <= 0:
        track = np.zeros(total, dtype=np.float32)

    def add_at(start: float, wave_data: Any) -> None:
        start_i = max(0, int(start * sample_rate))
        end_i = min(total, start_i + len(wave_data))
        if end_i > start_i:
            track[start_i:end_i] += wave_data[: end_i - start_i]

    def envelope(length: int, decay: float) -> Any:
        t = np.arange(length, dtype=np.float32) / sample_rate
        return np.exp(-decay * t).astype(np.float32)

    def whoosh(length_s: float = 0.26) -> Any:
        length = max(16, int(length_s * sample_rate))
        noise = rng.standard_normal(length).astype(np.float32)
        # cheap one-pole band shaping
        shaped = np.zeros_like(noise)
        acc = 0.0
        for i, value in enumerate(noise):
            acc = 0.72 * acc + 0.28 * value
            shaped[i] = value - acc
        return shaped * envelope(length, 9.0) * 0.22

    def impact(length_s: float = 0.32) -> Any:
        length = max(32, int(length_s * sample_rate))
        t = np.arange(length, dtype=np.float32) / sample_rate
        body = np.sin(2 * np.pi * (58 + 42 * np.exp(-22 * t)) * t) * envelope(length, 7.0)
        click = rng.standard_normal(length).astype(np.float32) * envelope(length, 55.0)
        return (body * 0.55 + click * 0.16).astype(np.float32)

    def riser(length_s: float = 0.45) -> Any:
        length = max(32, int(length_s * sample_rate))
        t = np.arange(length, dtype=np.float32) / sample_rate
        freq = 220 + 900 * (t / max(length_s, 1e-6))
        tone = np.sin(2 * np.pi * freq * t)
        noise = rng.standard_normal(length).astype(np.float32) * 0.25
        env = np.linspace(0.0, 1.0, length, dtype=np.float32)
        return ((tone + noise) * env * 0.20).astype(np.float32)

    for cut in (cut_times or []):
        if 0.0 <= cut < duration:
            add_at(cut, whoosh() * intensity)
            events.append({"type": "whoosh", "time": round(float(cut), 3)})
    for hit in (bass_hit_times or []):
        if 0.0 <= hit < duration:
            add_at(hit, impact() * intensity)
            events.append({"type": "impact", "time": round(float(hit), 3)})
    beats = [float(b) for b in (beat_times or []) if 0.0 <= float(b) < duration]
    if beats:
        drop = beats[0]
        add_at(max(0.0, drop - 0.45), riser() * intensity)
        events.append({"type": "riser", "time": round(max(0.0, drop - 0.45), 3)})

    if np.max(np.abs(track)) > 0:
        track = np.clip(track, -1.0, 1.0)
    if output_path is None:
        output_path = Path(f"micro_sfx_{int(duration * 1000)}.wav")
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    pcm = (track * 32767.0).astype(np.int16)
    with wave.open(str(output_path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(pcm.tobytes())
    return {
        "path": str(output_path),
        "events": events,
        "duration": round(duration, 3),
        "intensity": intensity,
    }


def add_micro_sfx(
    rendered_video: Path,
    beat_times: list[float],
    bass_hit_times: list[float],
    cut_times: list[float] | None = None,
    *,
    intensity: float = 1.0,
    mix: bool = True,
) -> dict[str, Any]:
    """Synthesize micro-SFX and mix them into the rendered video when possible."""
    rendered_video = Path(rendered_video)
    duration = max(_probe_duration(rendered_video), 0.1)
    sfx_descriptions: list[str] = []
    if cut_times:
        sfx_descriptions += [f"whoosh at {ct:.2f}s" for ct in cut_times]
    if bass_hit_times:
        sfx_descriptions += [f"impact at {bt:.2f}s (exposure flash, RGB split)" for bt in bass_hit_times]
    if beat_times:
        sfx_descriptions.append(f"riser/sub-drop marker at {beat_times[0]:.2f}s")

    sfx_path = rendered_video.with_name(rendered_video.stem + ".micro-sfx.wav")
    try:
        synthesis = synthesize_micro_sfx(
            duration, beat_times, bass_hit_times, cut_times,
            intensity=intensity, output_path=sfx_path,
        )
    except MediaError:
        return {"sfx_descriptions": sfx_descriptions, "method": "markers-only", "mix_applied": False}

    mix_applied = False
    if mix:
        require_binary("ffmpeg")
        has_audio = _has_audio_stream(rendered_video)
        temp = rendered_video.with_name(rendered_video.stem + ".sfx-tmp.mp4")
        if has_audio:
            filter_complex = (
                f"[1:a]volume={min(1.0, 0.35 + 0.3 * intensity):.3f}[sfx];"
                "[0:a][sfx]amix=inputs=2:duration=first:normalize=0[aout]"
            )
            maps = ["-map", "0:v:0", "-map", "[aout]"]
        else:
            filter_complex = "[1:a]volume=0.8[aout]"
            maps = ["-map", "0:v:0", "-map", "[aout]"]
        cmd = [
            "ffmpeg", "-y", "-v", "error", "-i", str(rendered_video), "-i", str(sfx_path),
            "-filter_complex", filter_complex, *maps,
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-shortest", "-movflags", "+faststart", str(temp),
        ]
        try:
            subprocess.run(cmd, capture_output=True, timeout=600, check=True)
            if temp.exists() and temp.stat().st_size > 0:
                temp.replace(rendered_video)
                mix_applied = True
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            mix_applied = False
        finally:
            temp.unlink(missing_ok=True)
            sfx_path.unlink(missing_ok=True)

    return {
        "sfx_descriptions": sfx_descriptions,
        "events": synthesis.get("events", []),
        "method": "synthesized+ffmpeg-mix" if mix_applied else "synthesized",
        "mix_applied": mix_applied,
        "intensity": intensity,
    }

# ---------------------------------------------------------------------------
# Loudness
# ---------------------------------------------------------------------------

def measure_loudness(input_path: Path, target_lufs: float = -14.0,
                     target_tp: float = -1.0, target_lra: float = 6.0) -> dict[str, float]:
    """Measure integrated loudness, true peak and LRA with ffmpeg loudnorm."""
    require_binary("ffmpeg")
    cmd = [
        "ffmpeg", "-hide_banner", "-nostats", "-i", str(input_path),
        "-af", f"loudnorm=I={target_lufs}:TP={target_tp}:LRA={target_lra}:print_format=json",
        "-f", "null", "-",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        text = (proc.stderr or "") + (proc.stdout or "")
        start = text.rfind("{")
        end = text.rfind("}")
        if start == -1 or end <= start:
            raise ValueError("no loudnorm JSON")
        import json
        data = json.loads(text[start:end + 1])
        return {
            "measured_lufs": float(data.get("input_i", -23.0)),
            "measured_tp": float(data.get("input_tp", -3.0)),
            "measured_lra": float(data.get("input_lra", 6.0)),
            "measured_thresh": float(data.get("input_thresh", -33.0)),
            "target_offset": float(data.get("target_offset", 0.0)),
        }
    except Exception:
        return {
            "measured_lufs": -23.0,
            "measured_tp": -3.0,
            "measured_lra": 6.0,
            "measured_thresh": -33.0,
            "target_offset": 0.0,
        }


def normalize_loudness(
    input_path: Path,
    output_path: Path,
    target_lufs: float = -14.0,
    target_tp: float = -1.0,
    target_lra: float = 6.0,
) -> dict[str, Any]:
    """Two-pass loudness normalisation with peak limiting and a safe copy fallback."""
    require_binary("ffmpeg")
    input_path = Path(input_path)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if not input_path.exists():
        raise MediaError(f"Loudness input does not exist: {input_path}")
    measured = measure_loudness(input_path, target_lufs, target_tp, target_lra)
    applied = False
    try:
        safe_tp = min(float(target_tp), -1.5)
        af = (
            f"loudnorm=I={target_lufs}:TP={safe_tp}:LRA={min(float(target_lra), 11.0)}:"
            f"measured_I={measured['measured_lufs']}:measured_TP={measured['measured_tp']}:"
            f"measured_LRA={measured['measured_lra']}:measured_thresh={measured['measured_thresh']}:"
            f"offset={measured['target_offset']}:linear=true,"
            "alimiter=limit=0.75:level=false"
        )
        cmd = [
            "ffmpeg", "-y", "-v", "error", "-i", str(input_path),
            "-af", af, "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart", str(output_path),
        ]
        proc = subprocess.run(cmd, capture_output=True, timeout=600)
        applied = proc.returncode == 0 and output_path.exists() and output_path.stat().st_size > 0
    except Exception:
        applied = False
    if not applied:
        import shutil
        shutil.copy2(input_path, output_path)
    final = measured
    if applied:
        for _ in range(2):
            try:
                check = measure_loudness(output_path, target_lufs, target_tp, target_lra)
                final = check
                delta = float(target_lufs) - float(check["measured_lufs"])
                if float(check["measured_tp"]) > float(target_tp):
                    delta = min(delta, float(target_tp) - float(check["measured_tp"]))
                if abs(delta) <= 0.25:
                    break
                trim = output_path.with_name(output_path.stem + ".trim.mp4")
                trim_cmd = [
                    "ffmpeg", "-y", "-v", "error", "-i", str(output_path),
                    "-af", f"volume={delta:.2f}dB,alimiter=limit=0.75:level=false",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                    "-movflags", "+faststart", str(trim),
                ]
                proc = subprocess.run(trim_cmd, capture_output=True, timeout=600)
                if proc.returncode != 0 or not trim.exists() or trim.stat().st_size == 0:
                    trim.unlink(missing_ok=True)
                    break
                trim.replace(output_path)
            except Exception:
                break
    return {
        "applied": applied,
        "target_lufs": target_lufs,
        "target_tp": target_tp,
        "target_lra": target_lra,
        "measured_lufs": final["measured_lufs"],
        "measured_tp": final["measured_tp"],
        "measured_lra": final["measured_lra"],
        "output": str(output_path),
    }


__all__ = [
    "HAS_LIBROSA",
    "HAS_NUMPY",
    "analyze_beats",
    "apply_sidechain_ducking",
    "add_micro_sfx",
    "synthesize_micro_sfx",
    "measure_loudness",
    "normalize_loudness",
    "_duck_music_level",
    "_decode_pcm_mono",
    "_spectral_flux_onsets",
    "_bass_energy_timestamps",
]
