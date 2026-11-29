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

app = FastAPI(title="CRACK EDIT", version="0.9.3", description="Local CPU-only multi-clip short video editor with studio viral FX & 3D typography.")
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
        "status": "ok", "version": "0.9.3", "max_video_seconds": 72,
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
    folder: Path,
) -> tuple[Path, float]:
    source, clip_paths, combined = await prepare_inputs(video, clips, folder)
    if clip_paths and len(clip_paths) > 1:
        joined = folder / "joined.mp4"
        join_video_clips(clip_paths, joined)
        return joined, combined
    return source, combined


@app.post("/api/plan")
async def create_plan(
    video: UploadFile | None = File(None),
    clips: list[UploadFile] | None = File(None),
    audio: UploadFile | None = File(None),
    voiceover: UploadFile | None = File(None),
    prompt: str = Form(""),
    title: str = Form(""),
    style: str = Form("viral"),
    mode: str = Form("auto"),
    duration: float = Form(8.0),
    preview: bool = Form(False),
    watermark_brand: str = Form(""),
    watermark_style: str = Form("subtle"),
    camera_mode: str = Form(""),
    text_template: str = Form(""),
    bezier_ramp: bool = Form(False),
):
    _cleanup_old_jobs()
    job_id = str(uuid.uuid4())[:8]
    folder = WORK / job_id
    folder.mkdir(parents=True, exist_ok=True)
    try:
        source, src_duration = await build_source(video, clips, folder)
        audio_path = None
        if audio and audio.filename:
            audio_path = await save_upload(audio, folder, "audio")
        vo_path = None
        if voiceover and voiceover.filename:
            vo_path = await save_upload(voiceover, folder, "voiceover")

        beats = {}
        if audio_path:
            beats = analyze_beats(audio_path)

        profile = detect_profile(None if mode == "auto" else mode)
        studio = {
            "watermark_brand": watermark_brand.strip() or None,
            "watermark_style": watermark_style.strip() or "subtle",
            "camera_mode": camera_mode.strip() or None,
            "text_template": text_template.strip() or None,
            "bezier_ramp": bool(bezier_ramp),
            "title": title.strip() or None,
        }

        plan = build_plan(
            prompt=prompt,
            title=title,
            style=style,
            duration=min(float(duration), src_duration, 72.0),
            beats=beats,
            source_duration=src_duration,
            profile=profile,
            studio=studio,
        )
        plan["studio"] = studio
        plan["job_id"] = job_id
        plan["source"] = str(source)
        if audio_path:
            plan["audio"] = str(audio_path)
        if vo_path:
            plan["voiceover"] = str(vo_path)

        validate_edit_plan(plan)
        (folder / "plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
        return {"job_id": job_id, "plan": plan, "profile": profile}
    except MediaError as e:
        shutil.rmtree(folder, ignore_errors=True)
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        shutil.rmtree(folder, ignore_errors=True)
        raise HTTPException(status_code=500, detail=f"Plan failed: {e}")


@app.post("/api/render")
async def do_render(
    job_id: str = Form(...),
    preview: bool = Form(False),
):
    folder = WORK / job_id
    if not folder.exists():
        raise HTTPException(status_code=404, detail="Job not found or expired.")
    plan_path = folder / "plan.json"
    if not plan_path.exists():
        raise HTTPException(status_code=404, detail="Plan missing.")
    try:
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
        source = Path(plan["source"])
        audio_path = Path(plan["audio"]) if plan.get("audio") else None
        profile = detect_profile(plan.get("profile_mode"))
        out = folder / ("preview.mp4" if preview else "final.mp4")
        result = render_video(source, audio_path, plan, out, profile=profile, preview=preview)
        return {"job_id": job_id, "result": result, "download": f"/api/download/{job_id}?preview={str(preview).lower()}"}
    except MediaError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Render failed: {e}")


@app.get("/api/download/{job_id}")
def download(job_id: str, preview: bool = False):
    folder = WORK / job_id
    path = folder / ("preview.mp4" if preview else "final.mp4")
    if not path.exists():
        raise HTTPException(status_code=404, detail="Output not found.")
    return FileResponse(path, media_type="video/mp4", filename=path.name)


@app.get("/api/templates")
def templates():
    return {"templates": list_templates()}
