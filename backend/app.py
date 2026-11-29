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
    AUDIO_EXTS,
    MAX_CLIPS,
    MAX_COMBINED_SECONDS,
    MAX_UPLOAD_BYTES,
    MIN_CLIPS,
    MediaError,
    check_video,
    join_video_clips,
    probe,
    require_binary,
    run,
    validate_upload,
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

app = FastAPI(
    title="CRACK EDIT",
    version="0.9.3",
    description="Local CPU-only multi-clip short video editor with studio viral FX & 3D typography.",
)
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
    return {
        "status": "ok",
        "version": "0.9.3",
        "max_video_seconds": 72,
        "min_clips": MIN_CLIPS,
        "max_clips": MAX_CLIPS,
        "max_combined_seconds": MAX_COMBINED_SECONDS,
        "local_only": True,
        "cpu_only": True,
        "detected_mode": profile["mode"],
        "ram_gb": profile["ram_gb"],
        "cores": profile["cores"],
        "studio_fx": [
            "watermark",
            "text_behind",
            "camera_rig",
            "bezier_ramp",
            "text_templates",
            "per_word_kinetic",
        ],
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
                raise MediaError(
                    f"Clip {index} is {info['duration']:.1f}s. Each raw clip must be 6 seconds or shorter."
                )
            total += info["duration"]
            paths.append(path)
        if total > MAX_COMBINED_SECONDS:
            raise MediaError(
                f"All clips together must be {int(MAX_COMBINED_SECONDS)} seconds or shorter."
            )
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
    source, clip_paths, total = await prepare_inputs(video, clips, folder)
    if clip_paths and len(clip_paths) > 1:
        joined = folder / "joined.mp4"
        join_video_clips(clip_paths, joined)
        return joined, total
    return source, total


@app.post("/api/edit")
async def edit(
    video: UploadFile | None = File(None),
    clips: list[UploadFile] | None = File(None),
    audio: UploadFile | None = File(None),
    prompt: str = Form("cinematic short"),
    performance_mode: str = Form("auto"),
    watermark_brand: str = Form("EMERALD PULSE"),
    watermark_style: str = Form("chroma_red_green"),
    camera_mode: str = Form("pulse_in_out"),
    preview: bool = Form(False),
):
    _cleanup_old_jobs()
    job_id = str(uuid.uuid4())[:12]
    folder = WORK / job_id
    folder.mkdir(parents=True, exist_ok=True)

    try:
        source, duration = await build_source(video, clips, folder)
        audio_path = None
        if audio and audio.filename:
            audio_path = await save_upload(audio, folder, "audio")

        beats_info = {"beats": [], "lead_ms": -35}
        if audio_path:
            try:
                beats_info = analyze_beats(audio_path, duration)
            except Exception:
                pass

        edit_plan = build_plan(duration, prompt, beats_info.get("beats") or [])
        edit_plan = validate_edit_plan(edit_plan, duration)
        edit_plan["studio"] = {
            "watermark_brand": watermark_brand[:40],
            "watermark_style": watermark_style,
            "camera_mode": camera_mode,
        }

        out = folder / ("preview.mp4" if preview else "final.mp4")
        result = render_video(
            source,
            audio_path,
            out,
            edit_plan,
            performance_mode=None if performance_mode == "auto" else performance_mode,
        )

        return {
            "job_id": job_id,
            "plan": edit_plan,
            "result": result,
            "beats": beats_info,
            "studio": edit_plan["studio"],
            "download": f"/api/download/{job_id}",
        }
    except MediaError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Render failed: {exc}") from exc


@app.get("/api/download/{job_id}")
def download(job_id: str):
    folder = WORK / job_id
    for name in ("final.mp4", "preview.mp4"):
        path = folder / name
        if path.exists():
            return FileResponse(path, media_type="video/mp4", filename=name)
    raise HTTPException(status_code=404, detail="Job not found or expired.")


@app.get("/api/templates")
def templates():
    return list_templates()
