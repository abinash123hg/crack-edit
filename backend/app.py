from __future__ import annotations

import json
import shutil
import time
import uuid
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from .core.audio import analyze_beats
from .core.media import (
    AUDIO_EXTS, MAX_CLIPS, MAX_COMBINED_SECONDS, MAX_UPLOAD_BYTES, MIN_CLIPS,
    MediaError, check_video, join_video_clips, probe, require_binary, run, validate_upload,
)
from .core.planner import build_plan, validate_edit_plan
from .core.render import render_video
from .core.speed_ramp import apply_speed_ramp
from .core.pro_pipeline import burn_subtitles, mix_audio_tracks, quality_check, transcribe_to_srt
from .core.text_templates import build_text_filtergraph, list_templates, needs_subject_mask
from .hardware_profile import detect_profile

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"
WORK = ROOT / "tmp"
WORK.mkdir(exist_ok=True)
MAX_JOBS = 10
JOB_MAX_AGE_SECONDS = 30 * 60

app = FastAPI(title="CRACK EDIT", version="0.9.2", description="Local CPU-only multi-clip short video editor with studio viral FX & 3D typography.")
app.mount("/static", StaticFiles(directory=FRONTEND), name="static")


def _cleanup_old_jobs() -> None:
    try:
        now = time.time()
        for folder in list(WORK.iterdir()):
            if folder.is_dir():
                try:
                    if now - folder.stat().st_mtime > JOB_MAX_AGE_SECONDS:
                        shutil.rmtree(folder, ignore_errors=True)
                except OSError:
                    pass
        folders = sorted([p for p in WORK.iterdir() if p.is_dir()], key=lambda p: p.stat().st_mtime, reverse=True)
        for folder in folders[MAX_JOBS:]:
            shutil.rmtree(folder, ignore_errors=True)
    except OSError:
        pass


@app.get("/", response_class=HTMLResponse)
def home():
    return (FRONTEND / "index.html").read_text(encoding="utf-8")


@app.get("/api/health")
def health():
    profile = detect_profile()
    return {
        "status": "ok", "version": "0.9.2", "max_video_seconds": 72,
        "min_clips": MIN_CLIPS, "max_clips": MAX_CLIPS,
        "max_combined_seconds": MAX_COMBINED_SECONDS,
        "local_only": True, "cpu_only": True, "detected_mode": profile["mode"],
        "ram_gb": profile["ram_gb"], "cores": profile["cores"],
        "studio_fx": ["watermark", "text_behind", "camera_rig", "bezier_ramp", "text_templates", "per_word_kinetic"],
        "text_templates": list_templates(),
    }


@app.get("/api/profile")
def get_profile(mode: str = "auto"):
    return detect_profile(None if mode == "auto" else mode)


async def save_upload(upload: UploadFile, folder: Path, kind: str) -> Path:
    name = Path(upload.filename or "").name
    ext = Path(name).suffix.lower()
    allowed = AUDIO_EXTS if kind in ("audio", "voiceover") else {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
    if ext not in allowed:
        raise MediaError(f"Unsupported {kind} file extension.")
    destination = folder / f"{kind}{ext}"
    total = 0
    try:
        with destination.open("wb") as target:
            while chunk := await upload.read(1024 * 1024):
                total += len(chunk)
                if total > MAX_UPLOAD_BYTES:
                    raise MediaError("Each upload must be 250 MB or smaller.")
                target.write(chunk)
    finally:
        await upload.close()
    validate_upload(name, total, "audio" if kind in ("audio", "voiceover") else "video")
    return destination


async def prepare_inputs(
    video: UploadFile | None, clips: list[UploadFile] | None, folder: Path
) -> tuple[Path, list[Path], float]:
    selected = [item for item in (clips or []) if item and item.filename]
    if selected:
        if video and video.filename:
            raise MediaError("Choose either one source video or multiple raw clips, not both.")
        if not MIN_CLIPS <= len(selected) <= MAX_CLIPS:
            raise MediaError(f"Select {MIN_CLIPS} to {MAX_CLIPS} raw clips for Quick Edit.")
        paths = []
        total = 0.0
        for index, upload in enumerate(selected, start=1):
            path = await save_upload(upload, folder, f"clip_{index}")
            info = check_video(path)
            if info["duration"] > 6.15:
                raise MediaError(f"Clip {index} is {info['duration']:.1f}s. Each raw clip must be 6 seconds or shorter.")
            total += info["duration"]
            paths.append(path)
        if total > MAX_COMBINED_SECONDS:
            raise MediaError(f"All clips together must be {int(MAX_COMBINED_SECONDS)} seconds or shorter.")
        return paths[0], paths, total
    if video and video.filename:
        path = await save_upload(video, folder, "video")
        info = check_video(path)
        return path, [], float(info["duration"])
    raise MediaError(f"Choose {MIN_CLIPS} to {MAX_CLIPS} short clips first.")


async def build_source(
    video: UploadFile | None,
    clips: list[UploadFile] | None,
    audio: UploadFile | None,
    folder: Path,
    performance_mode: str | None = None,
) -> tuple[Path, Path | None, Path | None, dict, dict]:
    first_path, clip_paths, raw_duration = await prepare_inputs(video, clips, folder)
    audio_path = await save_upload(audio, folder, "audio") if audio and audio.filename else None
    beat_report = {"beats": [], "bpm": None, "confidence": 0.0}
    if audio_path:
        beat_report = analyze_beats(audio_path, min(raw_duration, 72.0))
    if clip_paths:
        if not audio_path:
            raise MediaError("Add one phonk/music track to use the multi-clip Quick Edit workflow.")
        interval = (60.0 / beat_report["bpm"]) if beat_report.get("bpm") else None
        joined = folder / "joined-source.mp4"
        source_profile = detect_profile(None if performance_mode in (None, "", "auto") else performance_mode)
        join_report = join_video_clips(
            clip_paths, joined, interval,
            width=source_profile["width"], height=source_profile["height"], fps=source_profile["fps"],
        )
        info = check_video(joined)
        return joined, audio_path, None, beat_report, {"clip_count": len(clip_paths), **join_report}
    info = check_video(first_path)
    return first_path, audio_path, None, beat_report, {"clip_count": 1, "duration": info["duration"], "beat_synced": False}


def _apply_text_template(
    video_path: Path,
    text: str,
    template_id: str,
    placement: str,
    beat_times: list[float],
    sync_to_beats: bool,
    duration: float,
    profile: dict,
) -> dict:
    if not text.strip():
        return {"enabled": False}
    require_binary("ffmpeg")
    graph = build_text_filtergraph(
        text=text.strip(),
        template_id=template_id,
        placement=placement,
        beat_times=beat_times,
        sync_to_beats=sync_to_beats,
        duration=duration,
    )
    temp = video_path.with_name(video_path.stem + ".text-tmp.mp4")
    cmd = [
        "ffmpeg", "-y", "-v", "error", "-i", str(video_path),
        "-filter_complex", graph,
        "-map", "[vtext]", "-map", "0:a?",
        "-c:v", "libx264", "-preset", profile.get("preset", "veryfast"),
        "-crf", str(profile.get("crf", 20)), "-pix_fmt", "yuv420p",
        "-c:a", "copy", "-movflags", "+faststart", str(temp),
    ]
    try:
        run(cmd, timeout=600)
        if temp.exists() and temp.stat().st_size > 0:
            temp.replace(video_path)
            return {
                "enabled": True,
                "template": template_id,
                "placement": placement,
                "text": text[:80],
                "per_word_kinetic": template_id in ("kinetic_viral_pop", "cyber_decode"),
            }
        return {"enabled": False, "error": "text render produced empty file"}
    except Exception as exc:
        return {"enabled": False, "error": str(exc)}
    finally:
        temp.unlink(missing_ok=True)


@app.post("/api/analyze")
async def analyze(
    video: UploadFile | None = File(None),
    clips: list[UploadFile] | None = File(None),
    audio: UploadFile | None = File(None),
    prompt: str = Form(""),
    performance_mode: str = Form("auto"),
):
    _cleanup_old_jobs()
    folder = WORK / uuid.uuid4().hex
    folder.mkdir(parents=True)
    try:
        source, audio_path, _, beat_report, source_report = await build_source(
            video, clips, audio, folder, performance_mode
        )
        info = check_video(source)
        if audio_path:
            beat_report = analyze_beats(audio_path, min(info["duration"], 72.0))
        else:
            has_audio = any(s.get("codec_type") == "audio" for s in info["streams"])
            if has_audio:
                beat_report = analyze_beats(source, info["duration"])
        style_prompt = prompt or ("phonk beat sync, fast, camera punch, impact flash, sharpen, fade out" if source_report["clip_count"] > 1 else "")
        plan = build_plan(info["duration"], style_prompt, beat_report["beats"])
        plan["clip_count"] = source_report["clip_count"]
        plan["bpm"] = beat_report.get("bpm")
        plan["beat_synced_clip_boundaries"] = source_report.get("beat_synced", False)
        (folder / "plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
        (folder / "analysis.json").write_text(json.dumps({
            "source_name": source.name,
            "audio_name": audio_path.name if audio_path else None,
            "beat_report": beat_report,
            "source_report": source_report,
        }), encoding="utf-8")
        return {
            "job_id": folder.name, "duration": info["duration"], "source": source_report,
            "audio_source": "uploaded_music" if audio_path else "video_audio",
            "beat_markers": beat_report["beats"], "bpm_estimate": beat_report["bpm"],
            "beat_confidence": beat_report["confidence"], "plan": plan,
        }
    except (MediaError, OSError) as exc:
        shutil.rmtree(folder, ignore_errors=True)
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/render")
async def render(
    video: UploadFile | None = File(None),
    clips: list[UploadFile] | None = File(None),
    audio: UploadFile | None = File(None),
    prompt: str = Form(""),
    plan: str = Form(""),
    performance_mode: str = Form("auto"),
    voiceover: UploadFile | None = File(None),
    captions: bool = Form(False),
    caption_language: str = Form("auto"),
    watermark_brand: str = Form("EMERALD PULSE"),
    watermark_style: str = Form("chroma_red_green"),
    camera_mode: str = Form("pulse_in_out"),
    enable_bezier_ramp: bool = Form(True),
    enable_text_behind: bool = Form(False),
    enable_neon_outline: bool = Form(True),
    behind_text: str = Form("UNSTOPPABLE"),
    video_text: str = Form(""),
    text_template: str = Form("royal_gold"),
    text_placement: str = Form("center_3d"),
    sync_text_to_beats: bool = Form(True),
    job_id: str = Form(""),
):
    _cleanup_old_jobs()
    reuse_analysis = bool(job_id)
    if reuse_analysis and (not job_id.isalnum() or len(job_id) != 32):
        raise HTTPException(status_code=400, detail="Invalid analysis job. Analyse your clips again.")
    folder = WORK / job_id if reuse_analysis else WORK / uuid.uuid4().hex
    if reuse_analysis:
        if not folder.is_dir():
            raise HTTPException(status_code=410, detail="Analysis expired. Analyse your clips again.")
    else:
        folder.mkdir(parents=True)
    try:
        if reuse_analysis:
            metadata_path = folder / "analysis.json"
            if not metadata_path.is_file():
                raise MediaError("Analysis data is missing. Analyse your clips again.")
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            source = folder / Path(metadata["source_name"]).name
            audio_name = metadata.get("audio_name")
            audio_path = folder / Path(audio_name).name if audio_name else None
            if not source.is_file() or (audio_path and not audio_path.is_file()):
                raise MediaError("Analysed media is missing. Analyse your clips again.")
            beat_report = metadata.get("beat_report") or {"beats": [], "bpm": None, "confidence": 0.0}
            source_report = metadata.get("source_report") or {"clip_count": 1}
        else:
            source, audio_path, _, beat_report, source_report = await build_source(
                video, clips, audio, folder, performance_mode
            )
        info = check_video(source)
        voiceover_path = await save_upload(voiceover, folder, "voiceover") if voiceover and voiceover.filename else None
        if plan:
            try:
                edit_plan = json.loads(plan)
                if not isinstance(edit_plan, dict):
                    raise ValueError("The edit plan must be an object.")
                edit_plan = validate_edit_plan(edit_plan, float(info["duration"]))
            except (json.JSONDecodeError, ValueError, TypeError) as exc:
                raise MediaError("Invalid edit plan. Analyse again before rendering.") from exc
        else:
            style_prompt = prompt or ("phonk beat sync, fast, camera punch, impact flash, sharpen, fade out" if source_report["clip_count"] > 1 else "")
            edit_plan = build_plan(info["duration"], style_prompt, beat_report["beats"])
            edit_plan = validate_edit_plan(edit_plan, float(info["duration"]))

        auto_mask = bool(video_text.strip()) and needs_subject_mask(text_template, text_placement)
        run_text_behind = enable_text_behind or auto_mask
        mask_text = (video_text.strip() or behind_text)[:32] if auto_mask else behind_text[:32]

        edit_plan["studio"] = {
            "watermark_brand": watermark_brand[:40],
            "watermark_style": watermark_style,
            "camera_mode": camera_mode,
            "enable_bezier_ramp": enable_bezier_ramp,
            "enable_text_behind": run_text_behind,
            "enable_neon_outline": enable_neon_outline,
            "behind_text": mask_text,
            "auto_mask_from_template": auto_mask,
        }
        edit_plan["text_template"] = {
            "text": video_text[:200],
            "template": text_template,
            "placement": text_placement,
            "sync_to_beats": sync_text_to_beats,
        }

        force = None if performance_mode in ("", "auto") else performance_mode
        output = folder / "crack-edit-export.mp4"
        used_profile = render_video(source, None, output, edit_plan, force)

        text_behind_report = None
        if run_text_behind:
            try:
                from .core.masking import render_text_behind_subject
                behind_out = folder / "text-behind.mp4"
                text_behind_report = render_text_behind_subject(
                    output, behind_out,
                    behind_text=mask_text,
                    add_neon_outline=enable_neon_outline,
                )
                if behind_out.exists() and behind_out.stat().st_size > 0:
                    behind_out.replace(output)
            except Exception as exc:
                text_behind_report = {"enabled": False, "error": str(exc)}

        text_report = None
        if video_text.strip() and not auto_mask:
            text_report = _apply_text_template(
                output,
                text=video_text,
                template_id=text_template,
                placement=text_placement,
                beat_times=beat_report.get("beats") or [],
                sync_to_beats=sync_text_to_beats,
                duration=float(info["duration"]),
                profile=used_profile,
            )
        elif video_text.strip() and auto_mask:
            text_report = {"enabled": True, "via": "masking_text_behind", "template": text_template}

        speed_ramp_report = apply_speed_ramp(output, edit_plan.get("speed_ramp"), used_profile)
        audio_report = mix_audio_tracks(output, source, voiceover_path, audio_path)
        caption_report = None
        if captions:
            speech_source = voiceover_path or source
            srt_path = folder / "captions.srt"
            caption_report = transcribe_to_srt(speech_source, srt_path, caption_language, model_name="tiny")
            burn_subtitles(output, srt_path)
        expected_duration = float(edit_plan["duration"])
        if edit_plan.get("transition", "cut") in ("fade", "dissolve", "wipe", "slide"):
            segments = edit_plan.get("segments", [])
            if len(segments) > 1:
                shortest = min(float(s["end"]) - float(s["start"]) for s in segments)
                expected_duration -= min(0.25, max(0.06, shortest * 0.35)) * (len(segments) - 1)
        qc_report = quality_check(output, expected_duration)
        return {
            "job_id": folder.name, "download_url": f"/api/download/{folder.name}",
            "filename": output.name, "size_bytes": output.stat().st_size,
            "plan": edit_plan, "source": source_report, "performance": used_profile,
            "audio_mix": audio_report, "speed_ramp": speed_ramp_report,
            "captions": caption_report, "quality_check": qc_report,
            "studio": {**edit_plan["studio"], "text_behind": text_behind_report},
            "text_template": text_report,
        }
    except (MediaError, OSError) as exc:
        shutil.rmtree(folder, ignore_errors=True)
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/download/{job_id}")
def download(job_id: str):
    if not job_id.isalnum() or len(job_id) != 32:
        raise HTTPException(status_code=404, detail="Export not found.")
    output = WORK / job_id / "crack-edit-export.mp4"
    if not output.is_file():
        raise HTTPException(status_code=404, detail="Export not found or temporary job expired.")
    return FileResponse(output, media_type="video/mp4", filename="crack-edit-export.mp4")
