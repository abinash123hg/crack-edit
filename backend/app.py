from __future__ import annotations

import json
import shutil
import time
import uuid
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from .core.audio import detect_beats
from .core.hardware import detect_profile, get_ffmpeg_settings
from .core.media import AUDIO_EXTS, MAX_UPLOAD_BYTES, MediaError, check_video, probe, validate_upload
from .core.planner import build_plan
from .core.render import render_video

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"
WORK = ROOT / "tmp"
WORK.mkdir(exist_ok=True)

MAX_JOBS = 8
JOB_MAX_AGE_SECONDS = 30 * 60  # 30 minutes – friendly for low-storage student laptops

app = FastAPI(
    title="CRACK EDIT",
    version="0.4.0",
    description="Local prompt-assisted short video editor",
)
app.mount("/static", StaticFiles(directory=FRONTEND), name="static")


def _cleanup_old_jobs() -> None:
    try:
        folders = [p for p in WORK.iterdir() if p.is_dir()]
        now = time.time()
        for folder in folders:
            try:
                if now - folder.stat().st_mtime > JOB_MAX_AGE_SECONDS:
                    shutil.rmtree(folder, ignore_errors=True)
            except OSError:
                pass
        folders = sorted(
            [p for p in WORK.iterdir() if p.is_dir()],
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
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
    settings = get_ffmpeg_settings()
    return {
        "status": "ok",
        "version": "0.4.0",
        "max_video_seconds": 30,
        "local_only": True,
        "hardware": {
            "mode": profile["mode"],
            "ram_gb": profile["ram_gb"],
            "has_nvenc": profile["has_nvenc"],
            "has_amf": profile["has_amf"],
            "label": settings["label"],
        },
    }


async def save_upload(upload: UploadFile, folder: Path, kind: str) -> Path:
    name = Path(upload.filename or "").name
    ext = Path(name).suffix.lower()
    if ext not in (AUDIO_EXTS if kind == "audio" else {".mp4", ".mov", ".mkv", ".webm", ".m4v"}):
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
    validate_upload(name, total, kind)
    return destination


@app.post("/api/analyze")
async def analyze(
    video: UploadFile = File(...),
    audio: UploadFile | None = File(None),
    prompt: str = Form(""),
):
    _cleanup_old_jobs()
    job_id = uuid.uuid4().hex
    folder = WORK / job_id
    folder.mkdir(parents=True)
    try:
        video_path = await save_upload(video, folder, "video")
        info = check_video(video_path)
        audio_path = await save_upload(audio, folder, "audio") if audio and audio.filename else None
        if audio_path:
            audio_info = probe(audio_path)
            beats = detect_beats(audio_path, min(info["duration"], audio_info["duration"], 30.0))
            audio_source = "uploaded_track"
        else:
            has_audio = any(s.get("codec_type") == "audio" for s in info["streams"])
            beats = detect_beats(video_path, info["duration"]) if has_audio else []
            audio_source = "video_audio" if has_audio else "none"
        plan = build_plan(info["duration"], prompt, beats)
        (folder / "plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
        return {
            "job_id": job_id,
            "duration": info["duration"],
            "audio_source": audio_source,
            "beat_markers": beats,
            "plan": plan,
        }
    except (MediaError, OSError) as exc:
        shutil.rmtree(folder, ignore_errors=True)
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/render")
async def render(
    video: UploadFile = File(...),
    audio: UploadFile | None = File(None),
    prompt: str = Form(""),
    plan: str = Form(""),
    mode: str = Form("auto"),
):
    _cleanup_old_jobs()
    job_id = uuid.uuid4().hex
    folder = WORK / job_id
    folder.mkdir(parents=True)
    try:
        video_path = await save_upload(video, folder, "video")
        info = check_video(video_path)
        audio_path = await save_upload(audio, folder, "audio") if audio and audio.filename else None
        if plan:
            try:
                edit_plan = json.loads(plan)
                if not isinstance(edit_plan, dict) or float(edit_plan.get("duration", 0)) > 30:
                    raise ValueError("Invalid duration")
            except (json.JSONDecodeError, ValueError, TypeError) as exp:
                raise MediaError("Invalid edit plan. Analyse again before rendering.") from exp
        else:
            if audio_path:
                beats = detect_beats(
                    audio_path, min(info["duration"], probe(audio_path)["duration"], 30.0)
                )
            else:
                has_audio = any(s.get("codec_type") == "audio" for s in info["streams"])
                beats = detect_beats(video_path, info["duration"]) if has_audio else []
            edit_plan = build_plan(info["duration"], prompt, beats)

        # Resolve hardware mode
        forced = None if mode in ("", "auto") else mode
        hw = get_ffmpeg_settings(forced)
        edit_plan["hardware"] = hw

        output = folder / "crack-edit-export.mp4"
        render_video(video_path, audio_path, output, edit_plan)
        return {
            "job_id": job_id,
            "download_url": f"/api/download/{job_id}",
            "filename": output.name,
            "size_bytes": output.stat().st_size,
            "plan": edit_plan,
            "hardware_mode": hw["mode"],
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
    return FileResponse(
        output,
        media_type="video/mp4",
        filename="crack-edit-export.mp4",
    )
