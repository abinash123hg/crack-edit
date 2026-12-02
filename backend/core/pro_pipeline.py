from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from .media import MediaError, probe, require_binary, run


def _has_audio(path: Path) -> bool:
    try:
        return any(s.get("codec_type") == "audio" for s in probe(path)["streams"])
    except MediaError:
        return False


def _audio_chain(label: str, out: str, duration: float, *, voice: bool) -> str:
    filters = [
        f"[{label}]atrim=duration={duration:.3f}",
        "asetpts=PTS-STARTPTS",
        "aresample=44100",
        "highpass=f=75" if voice else "volume=0.28",
        f"apad=whole_dur={duration:.3f}",
    ]
    if voice:
        filters.extend(["lowpass=f=16000", "loudnorm=I=-17:TP=-2:LRA=10"])
    return ",".join(filters) + f"[{out}]"


def mix_audio_tracks(
    rendered_video: Path,
    source_video: Path,
    voiceover: Path | None,
    music: Path | None,
    *,
    beat_times: list[float] | None = None,
    bass_hit_times: list[float] | None = None,
    cut_times: list[float] | None = None,
    intensity: float = 1.0,
) -> dict[str, Any]:
    """Master the render's audio: ducking + micro-SFX + two-pass loudness.

    Uses the real audio engine (sidechain ducking, synthesised SFX, two-pass
    -14 LUFS mastering) and falls back to the previous one-pass ffmpeg mix if
    any stage is unavailable.
    """
    require_binary("ffmpeg")
    rendered_video = Path(rendered_video)
    source_video = Path(source_video)
    info = probe(rendered_video)
    duration = float(info["duration"])
    source_has_audio = _has_audio(source_video)

    work = rendered_video.with_name(rendered_video.stem + ".audio-work.mp4")
    mastered = rendered_video.with_name(rendered_video.stem + ".audio-master.mp4")
    extracted = rendered_video.with_name(rendered_video.stem + ".source-voice.m4a")
    duck: dict[str, Any] = {}
    sfx: dict[str, Any] = {"mix_applied": False}
    loudness: dict[str, Any] = {"applied": False}
    try:
        from .audio import (
            add_micro_sfx,
            apply_sidechain_ducking,
            normalize_loudness,
        )

        shutil.copy2(rendered_video, work)
        voice_track = voiceover
        if voice_track is None and source_has_audio:
            # Keep the source's dialogue/location audio as the voice track so
            # the music still ducks under it.
            run(
                [
                    "ffmpeg", "-y", "-v", "error", "-i", str(source_video),
                    "-vn", "-ac", "2", "-ar", "44100", str(extracted),
                ],
                timeout=300,
            )
            voice_track = extracted

        duck = apply_sidechain_ducking(work, source_video, voice_track, music)

        if any((beat_times, bass_hit_times, cut_times)):
            sfx = add_micro_sfx(
                work,
                list(beat_times or []),
                list(bass_hit_times or []),
                list(cut_times or []),
                intensity=intensity,
            )

        loudness = normalize_loudness(work, mastered, target_lufs=-14.0)
        if not mastered.exists() or mastered.stat().st_size == 0:
            raise MediaError("Loudness mastering produced no export.")
        mastered.replace(rendered_video)
        return {
            "source_audio": source_has_audio,
            "voiceover": voiceover is not None,
            "music": music is not None,
            "ducking": bool(duck.get("ducking_applied")),
            "duck_factor": duck.get("duck_factor"),
            "micro_sfx": sfx,
            "loudness": loudness,
            "target_loudness_lufs": -14,
            "method": "sidechain+micro-sfx+two-pass-loudnorm",
        }
    except Exception:
        # Real fallback: restore the untouched render, then use the original
        # one-pass ffmpeg ducking mix.
        try:
            mastered.unlink(missing_ok=True)
        except OSError:
            pass
        return _legacy_mix_audio_tracks(
            rendered_video, source_video, voiceover, music
        )
    finally:
        for temp in (work, extracted):
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                pass


def _legacy_mix_audio_tracks(
    rendered_video: Path,
    source_video: Path,
    voiceover: Path | None,
    music: Path | None,
) -> dict[str, Any]:
    """Original one-pass ffmpeg mix kept as a guaranteed fallback."""
    require_binary("ffmpeg")
    info = probe(rendered_video)
    duration = float(info["duration"])
    source_has_audio = _has_audio(source_video)
    tracks: list[tuple[str, str]] = []
    inputs = ["-i", str(rendered_video)]
    next_index = 1
    if source_has_audio:
        inputs += ["-i", str(source_video)]
        tracks.append((f"{next_index}:a", "source_voice"))
        next_index += 1
    if voiceover:
        inputs += ["-i", str(voiceover)]
        tracks.append((f"{next_index}:a", "voiceover"))
        next_index += 1
    if music:
        inputs += ["-i", str(music)]
        tracks.append((f"{next_index}:a", "music"))
        next_index += 1

    filters: list[str] = []
    voices: list[str] = []
    has_music = False
    for input_label, kind in tracks:
        if kind == "music":
            filters.append(_audio_chain(input_label, "music", duration, voice=False))
            has_music = True
        else:
            output_label = f"v{len(voices)}"
            filters.append(_audio_chain(input_label, output_label, duration, voice=True))
            voices.append(output_label)

    if voices:
        if len(voices) == 1:
            filters.append(f"[{voices[0]}]anull[voice]")
        else:
            joined = "".join(f"[{x}]" for x in voices)
            filters.append(f"{joined}amix=inputs={len(voices)}:duration=longest:normalize=0[voice]")
    if voices and has_music:
        filters.extend([
            "[music][voice]sidechaincompress=threshold=0.025:ratio=7:attack=18:release=360[ducked]",
            "[voice][ducked]amix=inputs=2:duration=first:dropout_transition=2:weights=1 0.75,"
            "loudnorm=I=-14:TP=-1.2:LRA=11,alimiter=limit=0.95[aout]",
        ])
    elif voices:
        filters.append("[voice]loudnorm=I=-14:TP=-1.2:LRA=11,alimiter=limit=0.95[aout]")
    elif has_music:
        filters.append("[music]loudnorm=I=-14:TP=-1.2:LRA=11,alimiter=limit=0.95[aout]")
    else:
        filters.append(f"anullsrc=r=44100:cl=stereo:d={duration:.3f}[aout]")

    temp = rendered_video.with_name(rendered_video.stem + ".audio-tmp.mp4")
    command = [
        "ffmpeg", "-y", "-v", "error", "-i", str(rendered_video),
        *inputs[2:], "-filter_complex", ";".join(filters),
        "-map", "0:v:0", "-map", "[aout]", "-c:v", "copy",
        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(temp),
    ]
    try:
        run(command, timeout=600)
        if not temp.exists() or temp.stat().st_size == 0:
            raise MediaError("Audio finishing did not produce an export.")
        temp.replace(rendered_video)
    finally:
        temp.unlink(missing_ok=True)
    return {
        "source_audio": source_has_audio,
        "voiceover": voiceover is not None,
        "music": music is not None,
        "ducking": bool(voices and has_music),
        "target_loudness_lufs": -14,
        "method": "legacy-one-pass-fallback",
    }


def transcribe_to_srt(
    media_path: Path, output_srt: Path, language: str = "auto", model_name: str = "base"
) -> dict[str, Any]:
    """Optional CPU transcription. Install requirements-pro.txt to enable captions."""
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise MediaError(
            "Hindi/English auto-captions need the optional package. "
            "Run: pip install -r requirements-pro.txt"
        ) from exc

    model = WhisperModel(model_name, device="cpu", compute_type="int8")
    lang = None if language in ("", "auto") else language
    segments, info = model.transcribe(str(media_path), language=lang, vad_filter=True)
    rows: list[str] = []
    count = 0
    for segment in segments:
        text = re.sub(r"\s+", " ", segment.text).strip()
        if not text:
            continue
        count += 1
        start = max(0.0, float(segment.start))
        end = max(start + 0.08, float(segment.end))
        rows.extend([str(count), f"{_srt_time(start)} --> {_srt_time(end)}", text, ""])
    if not rows:
        raise MediaError("No speech was detected; no subtitle file was created.")
    output_srt.write_text("\n".join(rows), encoding="utf-8-sig")
    return {"language": getattr(info, "language", language), "segments": count, "file": str(output_srt)}


def _srt_time(seconds: float) -> str:
    ms = int(round(seconds * 1000))
    hours, ms = divmod(ms, 3_600_000)
    minutes, ms = divmod(ms, 60_000)
    secs, ms = divmod(ms, 1000)
    return f"{hours:02}:{minutes:02}:{secs:02},{ms:03}"


def burn_subtitles(video_path: Path, srt_path: Path) -> None:
    require_binary("ffmpeg")
    escaped = srt_path.resolve().as_posix().replace(":", r"\:").replace("'", r"\'")
    temp = video_path.with_name(video_path.stem + ".caption-tmp.mp4")
    command = [
        "ffmpeg", "-y", "-v", "error", "-i", str(video_path),
        "-vf", f"subtitles='{escaped}':force_style='FontName=Arial,FontSize=22,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=2,Shadow=1,Alignment=2,MarginV=110'",
        "-map", "0:v:0", "-map", "0:a?", "-c:v", "libx264", "-preset", "ultrafast",
        "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart",
        str(temp),
    ]
    try:
        run(command, timeout=900)
        if not temp.exists() or temp.stat().st_size == 0:
            raise MediaError("Subtitle burn-in did not produce an export.")
        temp.replace(video_path)
    finally:
        temp.unlink(missing_ok=True)


def is_valid_vertical_resolution(width: int, height: int) -> bool:
    """Accept the supported 480p, 720p and 1080p portrait export profiles."""
    return width >= 360 and height >= 640


def quality_check(video_path: Path, expected_duration: float | None = None) -> dict[str, Any]:
    info = probe(video_path)
    streams = info["streams"]
    video = next((s for s in streams if s.get("codec_type") == "video"), {})
    audio = next((s for s in streams if s.get("codec_type") == "audio"), {})
    duration = float(info["duration"])
    checks = {
        "video_stream": bool(video),
        "audio_stream": bool(audio),
        "h264_or_h265": video.get("codec_name") in ("h264", "hevc"),
        "audio_aac": audio.get("codec_name") == "aac",
        "duration_valid": duration > 0 and (
            expected_duration is None or abs(duration - expected_duration) <= max(1.0, expected_duration * 0.08)
        ),
        "resolution_valid": is_valid_vertical_resolution(int(video.get("width") or 0), int(video.get("height") or 0)),
    }
    return {
        "status": "PASS" if all(checks.values()) else "WARN",
        "checks": checks,
        "duration_seconds": round(duration, 2),
        "resolution": f"{video.get('width', 0)}x{video.get('height', 0)}",
        "video_codec": video.get("codec_name"),
        "audio_codec": audio.get("codec_name"),
    }
