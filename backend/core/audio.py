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
import shutil
import subprocess
import tempfile
from array import array
from pathlib import Path
from typing import Any, Sequence

from .media import MediaError, probe, require_binary

try:  # optional, never required
    import numpy as np

    HAS_NUMPY = True
except ImportError:  # pragma: no cover - exercised through the pure-python tests
    np = None  # type: ignore[assignment]
    HAS_NUMPY = False

try:  # optional, never required
    import librosa  # type: ignore

    HAS_LIBROSA = True
except Exception:  # pragma: no cover
    librosa = None  # type: ignore[assignment]
    HAS_LIBROSA = False

LEAD_MS = -35.0          # cuts are placed slightly before the transient so the hit lands on the frame
N_FFT = 1024
HOP = 256
BASS_LOW_HZ = 20.0
BASS_HIGH_HZ = 150.0


# --------------------------------------------------------------------------- helpers
def _run(cmd: list[str], timeout: int = 600) -> subprocess.CompletedProcess:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise MediaError("ffmpeg timed out while processing audio.") from exc
    if proc.returncode != 0:
        raise MediaError("ffmpeg audio step failed: " + (proc.stderr or "")[-400:])
    return proc


def _has_audio(path: Path) -> bool:
    try:
        return any(s.get("codec_type") == "audio" for s in probe(Path(path))["streams"])
    except MediaError:
        return False


def _duration(path: Path) -> float:
    try:
        return float(probe(Path(path))["duration"])
    except (MediaError, KeyError, TypeError, ValueError):
        return 0.0


def _decode_pcm_mono(path: Path, sample_rate: int = 22050, max_seconds: float = 120.0) -> tuple[array, int]:
    """Decode any media file to mono signed-16 PCM with ffmpeg."""
    require_binary("ffmpeg")
    cmd = [
        "ffmpeg", "-v", "error", "-i", str(path), "-t", f"{max(0.1, float(max_seconds)):.3f}",
        "-vn", "-ac", "1", "-ar", str(sample_rate), "-f", "s16le", "-",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=180)
    except subprocess.TimeoutExpired as exc:
        raise MediaError("Audio decode timed out.") from exc
    if proc.returncode != 0:
        raise MediaError("Audio decode failed: " + proc.stderr.decode("utf-8", "ignore")[-300:])
    raw = proc.stdout[: len(proc.stdout) - (len(proc.stdout) % 2)]
    pcm = array("h")
    pcm.frombytes(raw)
    return pcm, sample_rate


# --------------------------------------------------------------------------- numpy analysis
def _stft_mag(x: "np.ndarray", n: int = N_FFT, hop: int = HOP) -> "np.ndarray":
    if len(x) < n:
        x = np.pad(x, (0, n - len(x)))
    window = np.hanning(n).astype(np.float32)
    frames = 1 + (len(x) - n) // hop
    idx = np.arange(n)[None, :] + hop * np.arange(frames)[:, None]
    return np.abs(np.fft.rfft(x[idx] * window, axis=1)).astype(np.float32)


def _positive_flux(values: "np.ndarray") -> "np.ndarray":
    logged = np.log1p(values * 30.0)
    if logged.ndim == 1:
        d = np.maximum(0.0, np.diff(logged))
    else:
        d = np.maximum(0.0, np.diff(logged, axis=0)).sum(axis=1)
    return np.concatenate([[0.0], d])


def _normalise(env: "np.ndarray") -> "np.ndarray":
    top = float(np.percentile(env, 97)) if len(env) else 0.0
    return env / top if top > 1e-9 else env


def _pick_peaks(env: "np.ndarray", fs: float, min_gap_s: float, floor: float = 0.18, rel: float = 1.25) -> list[tuple[int, float]]:
    """Local maxima above an adaptive threshold, keeping the stronger of close peaks."""
    n = len(env)
    if n < 3:
        return []
    win = max(3, int(fs * 0.8))
    kernel = np.ones(win, dtype=np.float32) / win
    local = np.convolve(env, kernel, mode="same")
    cand = []
    for i in range(1, n - 1):
        if env[i] >= env[i - 1] and env[i] > env[i + 1] and env[i] > max(floor, local[i] * rel):
            cand.append((i, float(env[i])))
    min_gap = max(1, int(min_gap_s * fs))
    kept: list[tuple[int, float]] = []
    for i, v in cand:
        if kept and i - kept[-1][0] < min_gap:
            if v > kept[-1][1]:
                kept[-1] = (i, v)
            continue
        kept.append((i, v))
    return kept


def _frame_time(index: int, sr: int) -> float:
    # a transient first shows up in the early part of the analysis window
    return (index * HOP + N_FFT * 0.30) / sr


def _estimate_bpm(env: "np.ndarray", fs: float) -> tuple[int | None, float]:
    if len(env) < int(fs * 3):
        return None, 0.0
    x = env - float(np.mean(env))
    ac = np.correlate(x, x, mode="full")[len(x) - 1:]
    if ac[0] <= 1e-9:
        return None, 0.0
    lo = max(1, int(fs * 60.0 / 190.0))
    hi = min(len(ac) - 1, int(fs * 60.0 / 60.0))
    if hi <= lo:
        return None, 0.0
    lag = lo + int(np.argmax(ac[lo:hi]))
    bpm = 60.0 * fs / lag
    while bpm < 70:
        bpm *= 2
    while bpm > 180:
        bpm /= 2
    return int(round(bpm)), round(float(max(0.0, min(1.0, ac[lag] / ac[0]))), 2)


def _analyse_numpy(samples: "np.ndarray", sr: int, onset_override: list[float] | None, duration: float) -> dict[str, Any]:
    S = _stft_mag(samples)
    freqs = np.fft.rfftfreq(N_FFT, 1.0 / sr)
    bass_bins = (freqs >= BASS_LOW_HZ) & (freqs <= BASS_HIGH_HZ)
    fs = sr / HOP

    full_env = _normalise(_positive_flux(S))
    onset_peaks = _pick_peaks(full_env, fs, 0.09)
    beats_raw = [round(_frame_time(i, sr), 3) for i, _ in onset_peaks]
    if onset_override is not None:
        beats_raw = [round(float(t), 3) for t in onset_override]
    bpm, confidence = _estimate_bpm(full_env, fs)

    bass = S[:, bass_bins].sum(axis=1)
    bass_env = _normalise(_positive_flux(bass))
    bass_peaks = _pick_peaks(bass_env, fs, 0.16, floor=0.22)
    bass_hits = [round(_frame_time(i, sr), 3) for i, _ in bass_peaks]
    bass_strengths = [round(min(1.0, v), 3) for _, v in bass_peaks]

    # loudness envelope for drop scoring
    energy = np.sqrt((S ** 2).sum(axis=1))
    energy = np.convolve(energy, np.ones(max(1, int(fs * 0.12))) / max(1, int(fs * 0.12)), mode="same")

    def mean_between(a: float, b: float) -> float:
        i0, i1 = max(0, int(a * fs)), min(len(energy), int(b * fs))
        return float(np.mean(energy[i0:i1])) if i1 > i0 else 0.0

    scores = []
    for t, strength in zip(bass_hits, bass_strengths):
        pre = mean_between(t - 1.0, t - 0.08)
        post = mean_between(t + 0.04, t + 0.7)
        ratio = post / (pre + 1e-6)
        jump = max(0.0, min(1.0, math.log2(max(ratio, 1e-6)) / 2.5))
        scores.append(round(0.55 * jump + 0.45 * strength, 3))

    drops: list[float] = []
    for t, sc in sorted(zip(bass_hits, scores), key=lambda p: -p[1]):
        if sc >= 0.5 and all(abs(t - d) >= 2.0 for d in drops):
            drops.append(t)
        if len(drops) >= 4:
            break
    drops.sort()

    def clip(values: Sequence[float]) -> list[float]:
        return [v for v in values if v <= duration + 0.05]

    keep_bass = [i for i, t in enumerate(bass_hits) if t <= duration + 0.05]
    return {
        "beats_raw": clip(beats_raw),
        "bpm": bpm,
        "confidence": confidence,
        "bass_hits": [bass_hits[i] for i in keep_bass],
        "bass_strengths": [bass_strengths[i] for i in keep_bass],
        "drop_scores": [scores[i] for i in keep_bass],
        "drop_times": clip(drops),
    }


# --------------------------------------------------------------------------- pure python analysis
def _analyse_pure(pcm: array, sr: int, duration: float) -> dict[str, Any]:
    """Slow but dependency-free fallback: energy-envelope onsets plus a one-pole <150 Hz filter."""
    hop = max(1, int(sr * 0.010))
    alpha = 1.0 - math.exp(-2.0 * math.pi * BASS_HIGH_HZ / sr)
    low = 0.0
    full_env: list[float] = []
    bass_env: list[float] = []
    acc_f = acc_b = 0.0
    count = 0
    for s in pcm:
        x = s / 32768.0
        low += alpha * (x - low)
        acc_f += x * x
        acc_b += low * low
        count += 1
        if count == hop:
            full_env.append(math.sqrt(acc_f / hop))
            bass_env.append(math.sqrt(acc_b / hop))
            acc_f = acc_b = 0.0
            count = 0
    fs = sr / hop

    def peaks(env: list[float], gap_s: float, k: float) -> tuple[list[float], list[float]]:
        if len(env) < 5:
            return [], []
        flux = [0.0] + [max(0.0, env[i] - env[i - 1]) for i in range(1, len(env))]
        window = max(3, int(fs * 0.8))
        times, strengths = [], []
        top = sorted(flux)[int(len(flux) * 0.97)] or 1e-9
        i = 1
        while i < len(flux) - 1:
            lo, hi = max(0, i - window // 2), min(len(flux), i + window // 2)
            local = sum(flux[lo:hi]) / (hi - lo)
            if flux[i] >= flux[i - 1] and flux[i] > flux[i + 1] and flux[i] / top > 0.18 and flux[i] > local * k:
                t = round(i / fs, 3)
                if not times or t - times[-1] >= gap_s:
                    times.append(t)
                    strengths.append(round(min(1.0, flux[i] / top), 3))
                elif strengths and flux[i] / top > strengths[-1]:
                    times[-1] = t
                    strengths[-1] = round(min(1.0, flux[i] / top), 3)
            i += 1
        return times, strengths

    beats, _ = peaks(full_env, 0.09, 1.25)
    bass_hits, bass_strengths = peaks(bass_env, 0.16, 1.25)
    scores = [round(0.5 * s, 3) for s in bass_strengths]
    return {
        "beats_raw": [b for b in beats if b <= duration + 0.05],
        "bpm": None,
        "confidence": 0.0,
        "bass_hits": [b for b in bass_hits if b <= duration + 0.05],
        "bass_strengths": [s for b, s in zip(bass_hits, bass_strengths) if b <= duration + 0.05],
        "drop_scores": [s for b, s in zip(bass_hits, scores) if b <= duration + 0.05],
        "drop_times": [],
    }


def analyze_beats(
    path: Path,
    duration: float,
    *,
    sample_rate: int = 22050,
    use_librosa: bool | None = None,
) -> dict[str, Any]:
    """Return beats, bass hits, drop scores and tempo for a media file.

    Keys: beats (lead-shifted, ready to cut on), beats_raw, bpm, confidence, bass_hits,
    bass_strengths, drop_scores, drop_times, lead_ms, method.
    """
    duration = max(0.1, min(float(duration), 120.0))
    pcm, sr = _decode_pcm_mono(Path(path), sample_rate=sample_rate, max_seconds=duration)
    duration = min(duration, len(pcm) / sr) if len(pcm) else duration

    result: dict[str, Any] | None = None
    method = "pure-python"
    if HAS_NUMPY and len(pcm):
        samples = np.frombuffer(pcm.tobytes(), dtype=np.int16).astype(np.float32) / 32768.0
        onset_override = None
        method = "numpy"
        if (use_librosa if use_librosa is not None else HAS_LIBROSA) and HAS_LIBROSA:
            try:
                env = librosa.onset.onset_strength(y=samples, sr=sr, hop_length=HOP)
                onset_override = librosa.onset.onset_detect(
                    onset_envelope=env, sr=sr, hop_length=HOP, units="time"
                ).tolist()
                method = "librosa+numpy"
            except Exception:  # fall back silently to the numpy detector
                onset_override = None
                method = "numpy"
        result = _analyse_numpy(samples, sr, onset_override, duration)
    elif len(pcm):
        result = _analyse_pure(pcm, sr, duration)

    if result is None:
        result = {
            "beats_raw": [], "bpm": None, "confidence": 0.0, "bass_hits": [],
            "bass_strengths": [], "drop_scores": [], "drop_times": [],
        }
    lead = LEAD_MS / 1000.0
    result["beats"] = [round(max(0.0, b + lead), 3) for b in result["beats_raw"]]
    result["lead_ms"] = LEAD_MS
    result["method"] = method
    result["duration"] = round(duration, 3)
    return result


# --------------------------------------------------------------------------- loudness
_LOUD_I = re.compile(r"^\s*I:\s*(-?[\d.]+|-inf)\s*LUFS", re.M)
_LOUD_LRA = re.compile(r"^\s*LRA:\s*(-?[\d.]+)\s*LU", re.M)
_LOUD_PEAK = re.compile(r"^\s*Peak:\s*(-?[\d.]+|-inf)\s*dBFS", re.M)


def _num(text: str) -> float:
    return -70.0 if text == "-inf" else float(text)


def measure_loudness(path: Path) -> dict[str, Any]:
    """Integrated loudness (LUFS), loudness range (LU) and true peak (dBTP) via ebur128."""
    require_binary("ffmpeg")
    if not _has_audio(Path(path)):
        return {"has_audio": False, "integrated_lufs": None, "lra": None, "true_peak_db": None}
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"],
        capture_output=True, text=True, timeout=300,
    )
    summary = proc.stderr.split("Summary:")[-1]
    i_match, lra_match, peak_match = _LOUD_I.search(summary), _LOUD_LRA.search(summary), _LOUD_PEAK.search(summary)
    if not i_match:
        return {"has_audio": True, "integrated_lufs": None, "lra": None, "true_peak_db": None}
    return {
        "has_audio": True,
        "integrated_lufs": _num(i_match.group(1)),
        "lra": float(lra_match.group(1)) if lra_match else None,
        "true_peak_db": _num(peak_match.group(1)) if peak_match else None,
    }


def _loudnorm_json(path: Path, pre: str, target: float, tp: float, lra: float) -> dict[str, Any]:
    proc = subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-vn", "-af",
            f"{pre}loudnorm=I={target}:TP={tp}:LRA={lra}:print_format=json", "-f", "null", "-",
        ],
        capture_output=True, text=True, timeout=600,
    )
    match = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", proc.stderr, re.S)
    if not match:
        raise MediaError("Could not measure loudness for mastering.")
    data = json.loads(match.group(0))
    return {k: float(v) for k, v in data.items() if k.startswith(("input_", "target_offset"))}


def normalize_loudness(
    input_path: Path,
    output_path: Path,
    target_lufs: float = -14.0,
    target_tp: float = -1.0,
    target_lra: float = 6.0,
) -> dict[str, Any]:
    """Two-pass master: LRA squeeze (if needed) -> linear loudnorm -> -1 dBTP limiter. Video is copied."""
    require_binary("ffmpeg")
    input_path, output_path = Path(input_path), Path(output_path)
    before = measure_loudness(input_path)
    base = {
        "target_lufs": target_lufs, "target_tp": target_tp, "target_lra": target_lra,
        "measured_lufs": before.get("integrated_lufs"), "measured_tp": before.get("true_peak_db"),
        "measured_lra": before.get("lra"),
    }
    if not before.get("has_audio") or before.get("integrated_lufs") is None or before["integrated_lufs"] < -60:
        if input_path.resolve() != output_path.resolve():
            shutil.copy2(input_path, output_path)
        return {**base, "applied": False, "reason": "no usable audio", "after": before}

    pre = ""
    compressed = False
    if before["lra"] is not None and before["lra"] > target_lra:
        threshold = max(-45.0, before["integrated_lufs"] - 7.0)
        ratio = min(6.0, 2.0 + (before["lra"] - target_lra) / 2.0)
        pre = f"acompressor=threshold={threshold:.1f}dB:ratio={ratio:.1f}:attack=20:release=300:makeup=2,"
        compressed = True

    try:
        m = _loudnorm_json(input_path, pre, target_lufs, target_tp, target_lra)
        ln = (
            f"loudnorm=I={target_lufs}:TP={target_tp}:LRA={target_lra}:measured_I={m['input_i']}:"
            f"measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:"
            f"offset={m['target_offset']}:linear=true"
        )
    except (MediaError, KeyError, ValueError):
        ln = f"loudnorm=I={target_lufs}:TP={target_tp}:LRA={target_lra}"
    limit = round(10 ** (target_tp / 20.0), 3)
    chain = f"{pre}{ln},aresample=44100,alimiter=limit={limit}:level=disabled"

    in_place = input_path.resolve() == output_path.resolve()
    temp = output_path.with_name(output_path.stem + ".master-tmp.mp4") if in_place else output_path
    cmd = [
        "ffmpeg", "-y", "-v", "error", "-i", str(input_path), "-map", "0:v?", "-map", "0:a:0",
        "-af", chain, "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(temp),
    ]
    try:
        _run(cmd)
        if in_place:
            temp.replace(output_path)
    finally:
        if in_place:
            temp.unlink(missing_ok=True)
    after = measure_loudness(output_path)
    return {**base, "applied": True, "compressor": compressed, "after": after}


# --------------------------------------------------------------------------- ducking
def apply_sidechain_ducking(
    rendered_video: Path,
    source_video: Path | None,
    voiceover: Path | None,
    music: Path | None,
    *,
    threshold: float = 0.03,
    ratio: float = 8.0,
) -> dict[str, Any]:
    """Mix voice(s) and music into the rendered video; music ducks under the voice. Video is copied."""
    require_binary("ffmpeg")
    rendered_video = Path(rendered_video)
    duration = _duration(rendered_video)
    if duration <= 0:
        raise MediaError("Cannot duck audio: rendered video has no duration.")

    voices: list[Path] = []
    if source_video and Path(source_video).exists() and _has_audio(Path(source_video)):
        voices.append(Path(source_video))
    if voiceover and Path(voiceover).exists():
        voices.append(Path(voiceover))
    music_path = Path(music) if music and Path(music).exists() else None
    if not voices and not music_path:
        return {"ducking_applied": False, "reason": "no audio sources", "output": str(rendered_video)}

    inputs: list[str] = ["-i", str(rendered_video)]
    for path in voices + ([music_path] if music_path else []):
        inputs += ["-i", str(path)]

    def bed(index: int, label: str, voice: bool) -> str:
        parts = [f"[{index}:a]atrim=duration={duration:.3f}", "asetpts=PTS-STARTPTS", "aresample=44100"]
        parts.append("highpass=f=80" if voice else "volume=0.9")
        parts.append(f"apad=whole_dur={duration:.3f}")
        return ",".join(parts) + f"[{label}]"

    filters: list[str] = []
    for n in range(len(voices)):
        filters.append(bed(1 + n, f"v{n}", True))
    if music_path:
        filters.append(bed(1 + len(voices), "mus", False))

    if voices:
        if len(voices) == 1:
            filters.append("[v0]anull[voice]")
        else:
            joined = "".join(f"[v{n}]" for n in range(len(voices)))
            filters.append(f"{joined}amix=inputs={len(voices)}:duration=longest:normalize=0[voice]")
    if voices and music_path:
        filters += [
            "[voice]asplit=2[vkey][vmix]",
            f"[mus][vkey]sidechaincompress=threshold={threshold}:ratio={ratio}:attack=12:release=350[ducked]",
            "[vmix][ducked]amix=inputs=2:duration=first:normalize=0[mix]",
        ]
        final = "mix"
    elif voices:
        final = "voice"
    else:
        final = "mus"

    temp = rendered_video.with_name(rendered_video.stem + ".duck-tmp.mp4")
    cmd = [
        "ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", ";".join(filters),
        "-map", "0:v:0", "-map", f"[{final}]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart", str(temp),
    ]
    try:
        _run(cmd)
        if not temp.exists() or temp.stat().st_size == 0:
            raise MediaError("Ducking did not produce an export.")
        temp.replace(rendered_video)
    finally:
        temp.unlink(missing_ok=True)
    return {
        "ducking_applied": bool(voices and music_path),
        "voice_tracks": len(voices),
        "music": music_path is not None,
        "output": str(rendered_video),
    }


# --------------------------------------------------------------------------- micro SFX
_SFX_RECIPES: dict[str, tuple[list[str], str, float]] = {
    # name: (ffmpeg input args, audio filter chain, output gain)
    "whoosh": (
        ["-f", "lavfi", "-i", "anoisesrc=color=pink:d=0.60:a=0.8:r=44100"],
        "highpass=f=380,lowpass=f=7500,afade=t=in:st=0:d=0.32:curve=qsin,afade=t=out:st=0.34:d=0.26:curve=exp",
        0.55,
    ),
    "impact": (
        ["-f", "lavfi", "-i",
         "aevalsrc=0.95*sin(2*PI*(46+120*exp(-30*t))*t)*exp(-6.5*t)+0.30*sin(2*PI*210*t)*exp(-45*t):d=0.9:s=44100"],
        "anull",
        0.80,
    ),
    "riser": (
        ["-f", "lavfi", "-i", "anoisesrc=color=white:d=1.60:a=0.7:r=44100"],
        "highpass=f=300,lowpass=f=10000,afade=t=in:st=0:d=1.55:curve=exp,afade=t=out:st=1.55:d=0.05",
        0.40,
    ),
    "shutter": (
        ["-f", "lavfi", "-i", "anoisesrc=color=white:d=0.09:a=0.9:r=44100"],
        "highpass=f=1800,lowpass=f=9500,afade=t=in:st=0:d=0.004,afade=t=out:st=0.02:d=0.07",
        0.45,
    ),
}
_SFX_LEAD = {"whoosh": 0.22, "impact": 0.0, "riser": 1.5, "shutter": 0.0}
MAX_SFX_EVENTS = 48


def _synth_sfx(kind: str, folder: Path) -> Path:
    inputs, chain, _ = _SFX_RECIPES[kind]
    out = folder / f"{kind}.wav"
    _run(["ffmpeg", "-y", "-v", "error", *inputs, "-af", chain, "-ar", "44100", "-ac", "2", str(out)], timeout=60)
    return out


def plan_sfx_events(
    duration: float,
    bass_hit_times: Sequence[float],
    cut_times: Sequence[float] | None = None,
    drop_times: Sequence[float] | None = None,
    shutter_times: Sequence[float] | None = None,
) -> list[dict[str, Any]]:
    """Pure planning step (unit-testable): which SFX land where."""
    events: list[dict[str, Any]] = []
    for t in cut_times or []:
        events.append({"kind": "whoosh", "start": float(t) - _SFX_LEAD["whoosh"]})
    for t in bass_hit_times or []:
        events.append({"kind": "impact", "start": float(t)})
    for t in drop_times or []:
        events.append({"kind": "riser", "start": float(t) - _SFX_LEAD["riser"]})
    for t in shutter_times or []:
        events.append({"kind": "shutter", "start": float(t)})
    events = [e for e in events if -0.05 <= e["start"] < duration - 0.05]
    for e in events:
        e["start"] = round(max(0.0, e["start"]), 3)
    events.sort(key=lambda e: (e["start"], e["kind"]))
    # thin out events that sit on top of each other (same kind within 90 ms)
    thinned: list[dict[str, Any]] = []
    for e in events:
        if thinned and e["kind"] == thinned[-1]["kind"] and e["start"] - thinned[-1]["start"] < 0.09:
            continue
        thinned.append(e)
    return thinned[:MAX_SFX_EVENTS]


def add_micro_sfx(
    rendered_video: Path,
    beat_times: Sequence[float],
    bass_hit_times: Sequence[float],
    cut_times: Sequence[float] | None = None,
    *,
    drop_times: Sequence[float] | None = None,
    shutter_times: Sequence[float] | None = None,
    intensity: float = 1.0,
) -> dict[str, Any]:
    """Synthesise whooshes (on cuts), sub-drop impacts (on bass hits), risers (into drops) and
    camera shutters, then mix them into the video's audio. Video is stream-copied."""
    require_binary("ffmpeg")
    rendered_video = Path(rendered_video)
    duration = _duration(rendered_video)
    if drop_times is None:
        drop_times = []
    events = plan_sfx_events(duration, bass_hit_times, cut_times, drop_times, shutter_times)
    if not events or intensity <= 0:
        return {"applied": False, "events": [], "count": 0, "method": "synthesised", "output": str(rendered_video)}

    with tempfile.TemporaryDirectory(prefix="crack_sfx_") as tmp:
        folder = Path(tmp)
        kinds = sorted({e["kind"] for e in events})
        files = {k: _synth_sfx(k, folder) for k in kinds}
        has_base = _has_audio(rendered_video)

        inputs = ["-i", str(rendered_video)]
        for k in kinds:
            inputs += ["-i", str(files[k])]
        filters: list[str] = []
        if has_base:
            filters.append(f"[0:a]aresample=44100,atrim=duration={duration:.3f},asetpts=PTS-STARTPTS[base]")
        else:
            filters.append(f"anullsrc=r=44100:cl=stereo:d={duration:.3f}[base]")

        mix_inputs = ["[base]"]
        for ki, k in enumerate(kinds):
            kind_events = [e for e in events if e["kind"] == k]
            gain = _SFX_RECIPES[k][2] * min(2.0, max(0.1, intensity))
            if len(kind_events) == 1:
                filters.append(f"[{ki + 1}:a]anull[s_{k}0]")
            else:
                outs = "".join(f"[s_{k}{n}]" for n in range(len(kind_events)))
                filters.append(f"[{ki + 1}:a]asplit={len(kind_events)}{outs}")
            for n, e in enumerate(kind_events):
                ms = int(round(e["start"] * 1000))
                filters.append(f"[s_{k}{n}]adelay={ms}|{ms},volume={gain:.3f},apad=whole_dur={duration:.3f}[d_{k}{n}]")
                mix_inputs.append(f"[d_{k}{n}]")
        filters.append(
            "".join(mix_inputs) + f"amix=inputs={len(mix_inputs)}:duration=first:normalize=0,"
            "alimiter=limit=0.97:level=disabled[aout]"
        )
        temp = rendered_video.with_name(rendered_video.stem + ".sfx-tmp.mp4")
        cmd = [
            "ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", ";".join(filters),
            "-map", "0:v:0", "-map", "[aout]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart", str(temp),
        ]
        try:
            _run(cmd)
            if not temp.exists() or temp.stat().st_size == 0:
                raise MediaError("SFX mix did not produce an export.")
            temp.replace(rendered_video)
        finally:
            temp.unlink(missing_ok=True)
    return {
        "applied": True, "events": events, "count": len(events), "kinds": kinds,
        "method": "synthesised", "output": str(rendered_video),
    }


__all__ = [
    "analyze_beats",
    "apply_sidechain_ducking",
    "add_micro_sfx",
    "plan_sfx_events",
    "measure_loudness",
    "normalize_loudness",
]
