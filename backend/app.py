from __future__ import annotations

import asyncio
import json
import shutil
import sys
import time
import uuid
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from .progress import ProgressMiddleware, report, router as progress_router

from .core.audio import (
    analyze_beats,
    detect_drops,
    detect_onsets_energy_delta,
    select_cut_points,
)
from .core.grade import (
    CC_PRESETS,
    ENHANCERS,
    ENHANCER_ORDER,
    canonical_enhancer,
    list_cc_categories,
    list_cc_presets,
    list_niche_looks,
)
from .core.masking import list_cutout_modes, mask_video, render_text_behind_subject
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
from .core.planner import (
    VELOCITY_TRANSITIONS,
    CC_ENHANCE_DEFAULTS,
    NICHE_STYLES,
    build_plan,
    resolve_cc_preset,
    resolve_style,
    validate_edit_plan,
    write_retention_plan,
)
from .core.reframe import reframe_to_portrait
from .core.visual_analysis import (
    plan_long_video_shots,
    plan_shot_selection,
    trim_window,
)
from .core.render import detect_hardware_encoder, make_proxy, render_video, resolve_quality
from .core.speed_ramp import apply_speed_ramp
from .core.pro_pipeline import burn_subtitles, mix_audio_tracks, quality_check, transcribe_to_srt
from .core.text_templates import build_text_filtergraph, list_templates, needs_subject_mask
from .hardware_profile import detect_profile

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# A single upload at least this long is treated as a "long video" and split
# into 8–9 strong short clips instead of being used as one flat timeline.
LONG_VIDEO_MIN_SECONDS = 8.0

from tools.qa.gate import evaluate_video  # noqa: E402

FRONTEND = ROOT / "frontend"
WORK = ROOT / "tmp"
WORK.mkdir(exist_ok=True)
MAX_JOBS = 10
JOB_MAX_AGE_SECONDS = 30 * 60
VERSION = "0.9.4"
QUALITY_OPTIONS = ["auto", "1080p60", "1080p30", "720p", "480p", "proxy"]

app = FastAPI(
    title="CRACK EDIT",
    version=VERSION,
    description="Local CPU-only multi-clip short video editor with studio viral FX & 3D typography.",
)
app.mount("/static", StaticFiles(directory=FRONTEND), name="static")
app.include_router(progress_router)
app.add_middleware(ProgressMiddleware)


def _looks_like_job(folder: Path) -> bool:
    name = folder.name
    if len(name) == 12 and all(ch in "0123456789abcdef-" for ch in name):
        return True
    return False


def _cleanup_old_jobs() -> None:
    try:
        now = time.time()
        for folder in list(WORK.iterdir()):
            if folder.is_dir() and _looks_like_job(folder):
                try:
                    if now - folder.stat().st_mtime > JOB_MAX_AGE_SECONDS:
                        shutil.rmtree(folder, ignore_errors=True)
                except OSError:
                    pass
        folders = sorted(
            [p for p in WORK.iterdir() if p.is_dir() and _looks_like_job(p)],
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
        "version": VERSION,
        "max_video_seconds": 72,
        "min_clips": MIN_CLIPS,
        "max_clips": MAX_CLIPS,
        "max_combined_seconds": MAX_COMBINED_SECONDS,
        "local_only": True,
        "cpu_only": True,
        "detected_mode": profile["mode"],
        "ram_gb": profile["ram_gb"],
        "cores": profile["cores"],
        "hardware_encoder": detect_hardware_encoder()["encoder"],
        "quality_options": QUALITY_OPTIONS,
        "niche_presets": sorted(NICHE_STYLES),
        "cutout_modes": list_cutout_modes(),
        "grade_looks": list_niche_looks(),
        "studio_fx": [
            "watermark",
            "text_behind",
            "camera_rig",
            "bezier_ramp",
            "text_templates",
            "per_word_kinetic",
            "bass_camera_fx",
            "hardware_encoder_fallback",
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
    *,
    style: str = "velocity_punch",
    smart_shot_selection: bool = True,
    long_video_mode: str = "auto",
    beat_interval: float | None = None,
    beat_cuts: list[float] | None = None,
) -> tuple[Path, float, dict]:
    """Join the uploads into one silent source and pick the best window per clip.

    Three paths:

    * **multiple short clips** – each contributes its highest-scoring
      1.2–2.8 s window (``plan_shot_selection``);
    * **one long video** – `long_video_mode` (``auto``/``on``) splits it into 8–9
      non-overlapping strong clips of ~1.5–2.5 s (``plan_long_video_shots``),
      trimmed in playback order so cuts fall on ``beat_cuts``;
    * **anything else** – the original full-length join, so a render never
      breaks over analysis.

    Every path trims with ``-an`` and joins with ``-an``; the original audio is
    dropped here so the music track is the only sound in the export.
    """
    source, clip_paths, total = await prepare_inputs(video, clips, folder)

    # ---- Multi-clip path (unchanged behaviour) --------------------------
    if clip_paths and len(clip_paths) >= 2:
        joined = folder / "joined.mp4"
        selection: dict = {"enabled": False, "reason": "disabled"}
        if smart_shot_selection:
            try:
                selection = plan_shot_selection(
                    clip_paths, style=style, max_total=MAX_COMBINED_SECONDS
                )
                shots_dir = folder / "shots"
                trimmed: list[Path] = []
                for shot in selection.get("shots") or []:
                    trimmed.append(
                        trim_window(
                            shot["clip"],
                            shots_dir / f"shot_{shot['index'] + 1:02d}.mp4",
                            float(shot["start"]),
                            float(shot["duration"]),
                        )
                    )
                if len(trimmed) >= 2:
                    join_video_clips(trimmed, joined)
                    info = probe(joined)
                    selection["enabled"] = True
                    return joined, float(info["duration"]), selection
            except Exception as exc:  # analysis must never block an edit
                selection = {"enabled": False, "reason": "fallback", "error": str(exc)[:200]}

        join_video_clips(clip_paths, joined)
        info = probe(joined)
        return joined, float(info["duration"]), selection

    # ---- Long-video path: split ONE long upload into short strong clips --
    if video and video.filename and not clip_paths:
        try:
            source_duration = float(probe(source).get("duration") or total)
        except Exception:
            source_duration = float(total)
        wants_split = (
            str(long_video_mode).lower() == "on"
            or (
                str(long_video_mode).lower() not in ("off", "multi_clip")
                and source_duration >= LONG_VIDEO_MIN_SECONDS
            )
        )
        if wants_split and source_duration >= 4.0:
            try:
                selection = plan_long_video_shots(
                    source,
                    style=style,
                    beat_interval=beat_interval,
                    beat_cuts=beat_cuts,
                )
                shots_dir = folder / "shots"
                trimmed = []
                for shot in selection.get("shots") or []:
                    trimmed.append(
                        trim_window(
                            shot["clip"],
                            shots_dir / f"shot_{shot['index'] + 1:02d}.mp4",
                            float(shot["start"]),
                            float(shot["duration"]),
                        )
                    )
                if len(trimmed) >= 3:
                    joined = folder / "joined.mp4"
                    # -an in both the trim and the join removes the source audio.
                    join_video_clips(trimmed, joined)
                    info = probe(joined)
                    cuts: list[float] = []
                    cursor = 0.0
                    for shot in selection.get("shots") or []:
                        cursor += float(shot["duration"])
                        cuts.append(round(cursor, 3))
                    selection["timeline_cuts"] = cuts
                    selection["enabled"] = True
                    return joined, float(info["duration"]), selection
            except Exception as exc:  # never block an edit on the splitter
                return source, source_duration, {
                    "enabled": False,
                    "long_video": True,
                    "reason": "long_video_fallback",
                    "error": str(exc)[:200],
                }

        return source, source_duration, {"enabled": False, "reason": "single_source"}

    return source, total, {"enabled": False, "reason": "single_source"}


def _analysis_file(folder: Path) -> Path:
    return folder / "analysis.json"


def _write_analysis(folder: Path, payload: dict) -> None:
    _analysis_file(folder).write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _read_analysis(folder: Path) -> dict | None:
    path = _analysis_file(folder)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _resolve_requested_style(prompt: str, style: str, niche: str, preset: str) -> str:
    explicit = (style or niche or preset or "").strip()
    return resolve_style(prompt, explicit or None)


def _apply_transition_style(plan: dict, transition_style: str) -> dict:
    """Pin every cut to one velocity transition when the picker asks for it.

    ``auto`` (or empty) leaves the planner's per-cut palette in place.  A named
    velocity transition overrides each cut; ``speed_streak`` keeps the flash on
    the drop double cut.
    """
    style = (transition_style or "").strip().lower()
    if style in ("", "auto"):
        return plan
    if style not in VELOCITY_TRANSITIONS:
        return plan
    segments = plan.get("segments") or []
    for i, seg in enumerate(segments):
        if i == 0:
            continue
        seg["transition"] = style
    return plan


def _adjust_plan_for_qa(
    plan: dict,
    beats: list[float],
    bass_hits: list[float],
) -> dict | None:
    """Adjust an edit plan after a QA miss, so the render can be retried once.

    Snaps each segment boundary onto the nearest onset (within 40 ms), keeps
    the timeline contiguous, forces a flash at the drop, and clears any
    non-velocity named transition that may have produced a black gap.  Returns
    a validated-ready plan, or ``None`` when there is nothing to adjust.
    """
    segments = plan.get("segments") or []
    if len(segments) < 2:
        return None
    tol = 0.04
    onsets = sorted(float(b) for b in beats) if beats else []
    changed = False
    new_segments = [dict(segments[0])]
    for seg in segments[1:]:
        start = float(seg.get("start") or 0.0)
        if onsets:
            nearest = min(onsets, key=lambda b: abs(b - start))
            if abs(nearest - start) <= tol and abs(nearest - start) > 1e-6:
                start = round(nearest, 3)
                changed = True
        new_segments.append({**seg, "start": start})
    # Rebuild contiguous start/end/duration.
    for i, seg in enumerate(new_segments):
        if i and float(seg["start"]) <= float(new_segments[i - 1]["start"]):
            new_segments[i]["start"] = round(float(new_segments[i - 1]["start"]) + 0.05, 3)
            changed = True
        new_segments[i]["end"] = new_segments[i + 1]["start"] if i + 1 < len(new_segments) else float(plan.get("duration") or seg.get("end") or 0)
        new_segments[i]["duration"] = round(max(0.05, new_segments[i]["end"] - seg["start"]), 3)
    # Force a flash at the drop and drop any non-velocity transition.
    effects = list(plan.get("effects") or [])
    if plan.get("drop_time") is not None and "flash_frame" not in effects:
        effects.append("flash_frame")
        changed = True
    if not changed:
        return None
    adjusted = dict(plan)
    adjusted["segments"] = new_segments
    adjusted["effects"] = effects
    return adjusted


def _cc_payload(
    prompt: str,
    style: str,
    niche: str,
    cc_preset: str,
    cc_intensity: float,
    *,
    clarity: float = -1.0,
    halation: float = -1.0,
    denoise: float = -1.0,
    deband: float = -1.0,
    grain: float = -1.0,
    vignette: float = -1.0,
) -> dict:
    """Resolve the CC preset and Enhance Suite amounts for one job.

    Any enhancer sent as ``-1`` (the UI's "auto") keeps the planner default
    for the chosen preset; ``0.0`` switches it off explicitly.
    """
    preset_id, auto_enhancers = resolve_cc_preset(prompt, style=style, niche=niche)
    explicit = (cc_preset or "").strip()
    if explicit in CC_PRESETS:
        preset_id = explicit

    amounts = {name: 0.0 for name in ENHANCER_ORDER}
    for name in auto_enhancers:
        key = canonical_enhancer(name)
        if key in amounts:
            amounts[key] = float(ENHANCERS[key]["default"])
    for key, value in (
        ("4k_clarity_enhance", clarity),
        ("highlight_halation", halation),
        ("denoise_smooth", denoise),
        ("deband_clean", deband),
        ("film_grain", grain),
        ("cinematic_vignette", vignette),
    ):
        try:
            number = float(value)
        except (TypeError, ValueError):
            continue
        if number < 0:
            continue
        amounts[key] = max(0.0, min(1.0, number))

    # Velocity-edit look defaults (item 9): teal_and_orange_pro for live
    # action, valorant_neon / cyber_tokyo_night for game footage; clarity 0.6,
    # halation 0.4, vignette 0.3.  An explicit preset or a user value wins.
    velocity_styles = {"velocity_punch", "anime_amv"}
    game_styles = {"valorant_neon", "esports_broadcast", "warzone_tactical",
                   "apex_vibrant", "neon_overdrive"}
    velocity = (str(style or "").lower() in velocity_styles
                or str(niche or "").lower() in velocity_styles)
    game = (str(style or "").lower() in game_styles
            or str(niche or "").lower() in game_styles)
    if velocity or game:
        if not explicit:
            preset_id = "valorant_neon" if game else (
                "cyber_tokyo_night" if niche == "anime_amv" else "teal_and_orange_pro"
            )
            if preset_id in CC_PRESETS:
                amounts.setdefault("4k_clarity_enhance", 0.0)
                amounts.setdefault("highlight_halation", 0.0)
                amounts.setdefault("cinematic_vignette", 0.0)
        for key, default in (
            ("4k_clarity_enhance", 0.6),
            ("highlight_halation", 0.4),
            ("cinematic_vignette", 0.3),
        ):
            provided = {
                "4k_clarity_enhance": clarity,
                "highlight_halation": halation,
                "cinematic_vignette": vignette,
            }[key]
            try:
                user_value = float(provided)
            except (TypeError, ValueError):
                user_value = -1.0
            if user_value < 0 and amounts.get(key, 0.0) <= 0.0:
                amounts[key] = default

    try:
        strength = max(0.0, min(1.0, float(cc_intensity)))
    except (TypeError, ValueError):
        strength = 1.0

    return {
        "preset": preset_id,
        "intensity": strength,
        "enhancers": amounts,
        "explicit_preset": bool(explicit),
        "auto_enhancers": list(auto_enhancers),
        "velocity_defaults": bool(velocity or game),
    }


def _studio_payload(
    watermark_brand: str,
    watermark_style: str,
    camera_mode: str,
    cutout_mode: str,
    punch_intensity: float,
    safe_zone_preset: str,
    reframe: bool,
    behind_text: str,
    enable_text_behind: bool,
) -> dict:
    return {
        "watermark_brand": (watermark_brand or "EMERALD PULSE")[:40],
        "watermark_style": watermark_style or "chroma_red_green",
        "watermark_opacity": 0.6,
        "camera_mode": camera_mode or "pulse_in_out",
        "cutout_mode": cutout_mode or "auto",
        "punch_intensity": max(0.0, min(2.0, float(punch_intensity))),
        "safe_zone_preset": safe_zone_preset if safe_zone_preset in ("standard", "compact") else "standard",
        "reframe": bool(reframe),
        "behind_text": (behind_text or "UNSTOPPABLE")[:70],
        "enable_text_behind": bool(enable_text_behind),
    }


def _apply_plan_options(plan: dict, studio: dict, quality: str) -> dict:
    plan["studio"] = studio
    params = plan.setdefault("niche_params", {})
    params["camera_impact_strength"] = round(1.0 * float(studio.get("punch_intensity", 1.0)), 3)
    params["safe_zone_preset"] = studio.get("safe_zone_preset", "standard")
    params["reframe"] = bool(studio.get("reframe", True))
    params["cutout_mode"] = studio.get("cutout_mode", "auto")
    plan["safe_zone_preset"] = params["safe_zone_preset"]
    plan["reframe"] = params["reframe"]
    plan["cutout_mode"] = params["cutout_mode"]
    plan["quality"] = quality
    if studio.get("behind_text"):
        plan["title"] = plan.get("title") or studio["behind_text"]
        plan["text_placement"] = "behind_subject" if studio.get("enable_text_behind") else plan.get("text_placement", "center_3d")
    return plan


def _apply_text_options(
    plan: dict,
    video_text: str,
    text_template: str,
    text_placement: str,
    sync_text_to_beats: bool | None,
    beats: list[float] | None = None,
) -> dict:
    """Consume the four frontend text fields into the render plan."""
    if (video_text or "").strip():
        plan["video_text"] = (video_text or "").strip()[:70]
    if (text_template or "").strip():
        plan["text_template"] = (text_template or "").strip()
    if (text_placement or "").strip():
        plan["text_placement"] = (text_placement or "").strip()
    if sync_text_to_beats is not None:
        plan["sync_text_to_beats"] = bool(sync_text_to_beats)
    if beats:
        plan["beat_times"] = [round(float(value), 3) for value in beats][:200]
    return plan


def _apply_speed_options(plan: dict, enable_bezier_ramp: bool) -> dict:
    """Consume the frontend's bezier-ramp toggle into the render plan."""
    plan["enable_bezier_ramp"] = bool(enable_bezier_ramp)
    plan["speed_ramp_easing"] = "bezier" if enable_bezier_ramp else "smoothstep"
    return plan


def _apply_per_clip_fx(plan: dict, spec: str) -> dict:
    """Consume the editor's ``1:reverse,3:reverse`` per-clip time toggles."""
    raw = (spec or "").strip()
    if not raw:
        return plan
    segments = plan.get("segments") or []
    for token in raw.split(","):
        token = token.strip()
        if not token:
            continue
        if ":" not in token:
            raise MediaError("per_clip_fx must look like 1:reverse,3:reverse.")
        index_text, name = token.split(":", 1)
        try:
            index = int(index_text) - 1
        except ValueError as exc:
            raise MediaError("per_clip_fx clip numbers must be integers.") from exc
        if name.strip().lower() != "reverse":
            raise MediaError("per_clip_fx only supports reverse.")
        if not 0 <= index < len(segments):
            raise MediaError("per_clip_fx clip number is out of range.")
        segments[index]["fx"] = {"reverse": True}
    plan["segments"] = segments
    return plan


def _apply_fx_options(plan: dict, fx_json: str) -> dict:
    """Consume the frontend's effect-module JSON into the render plan."""
    raw = (fx_json or "").strip()
    if not raw or raw in ("{}", "null"):
        return plan
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise MediaError("fx_json is not valid JSON.") from exc
    if not isinstance(data, dict):
        raise MediaError("fx_json must be a JSON object.")
    plan["fx"] = data
    return plan


def _build_analysis_response(
    job_id: str,
    folder: Path,
    source: Path,
    duration: float,
    clip_count: int,
    audio_path: Path | None,
    beats_info: dict,
    plan: dict,
    studio: dict,
    shot_selection: dict | None = None,
) -> dict:
    plan = _apply_plan_options(plan, studio, str(plan.get("quality") or "auto"))
    validated = validate_edit_plan(plan, duration)
    write_retention_plan(validated, folder / "retention_plan.json")
    payload = {
        "job_id": job_id,
        "shot_selection": shot_selection or {"enabled": False},
        "source": {
            "path": str(source),
            "duration": round(duration, 3),
            "clip_count": clip_count,
            "beat_synced": bool(beats_info.get("beats")),
            "resolution": "auto",
            "shot_selection": shot_selection or {"enabled": False},
        },
        "analysis_path": str(_analysis_file(folder)),
        "plan": validated,
        "beats": beats_info,
        "drop_time": beats_info.get("drop_time"),
        "drop2_time": beats_info.get("drop2_time"),
        "onsets": beats_info.get("onsets") or [],
        "beat_markers": beats_info.get("beats") or [],
        "bpm_estimate": beats_info.get("bpm"),
        "beat_confidence": beats_info.get("confidence"),
        "style": validated.get("style"),
        "niche_params": validated.get("niche_params"),
        "retention": validated.get("retention"),
        "studio": studio,
        "presets": sorted(NICHE_STYLES),
        "cutout_modes": list_cutout_modes(),
        "quality_options": QUALITY_OPTIONS,
        "retention_plan_path": str(folder / "retention_plan.json"),
    }
    _write_analysis(folder, {
        "job_id": job_id,
        "source": str(source),
        "duration": duration,
        "clip_count": clip_count,
        "audio": str(audio_path) if audio_path else None,
        "beats": beats_info,
        "plan": validated,
        "studio": studio,
        "shot_selection": shot_selection or {"enabled": False},
    })
    return payload


async def _analyze_inputs(
    video: UploadFile | None,
    clips: list[UploadFile] | None,
    audio: UploadFile | None,
    folder: Path,
    prompt: str,
    style: str,
    niche: str,
    preset: str,
    wm_brand: str,
    wm_style: str,
    camera_mode: str,
    cutout_mode: str,
    punch_intensity: float,
    safe_zone_preset: str,
    reframe: bool,
    behind_text: str,
    enable_text_behind: bool,
    quality: str,
    smart_shot_selection: bool = True,
    drop_time_override: float | None = None,
    logo_intro: bool = False,
    long_video_mode: str = "auto",
) -> tuple[Path, float, int, Path | None, dict, dict, dict, dict]:
    clip_count = len([c for c in (clips or []) if c and c.filename]) or 1
    chosen_style = _resolve_requested_style(prompt, style, niche, preset)

    # Save the music first.  A long single video is split into short clips whose
    # lengths come from this track's strong beats, so the beat analysis has to
    # run before the source is built (it used to run after).
    audio_path = None
    if audio and audio.filename:
        audio_path = await save_upload(audio, folder, "audio")
    report("Upload received", 8, "Saving uploads")
    beats_info = {"beats": [], "bass_hits": [], "bpm": None, "confidence": 0.0, "lead_ms": -35.0}
    drop_time = None
    drop2_time = None
    onsets: list[float] = []
    beat_interval: float | None = None
    music_cut_points: list[float] = []
    if audio_path:
        try:
            music_duration = float(probe(audio_path).get("duration") or MAX_COMBINED_SECONDS)
        except Exception:
            music_duration = float(MAX_COMBINED_SECONDS)
        report("Beat analysis", 15, "Detecting BPM, drops and onsets")
        try:
            beats_info = analyze_beats(audio_path, music_duration)
        except Exception:
            beats_info = {"beats": [], "bass_hits": [], "bpm": None, "confidence": 0.0, "lead_ms": -35.0}
        try:
            grid = beats_info.get("grid") or {}
            beat_interval = float(grid.get("step") or 0.0) or (
                60.0 / float(beats_info["bpm"]) if beats_info.get("bpm") else None
            )
        except Exception:
            beat_interval = None
        try:
            onsets = detect_onsets_energy_delta(audio_path, music_duration)
            if drop_time_override is not None:
                drop_time = float(drop_time_override)
                # Still detect drop2 from the track
                try:
                    all_drops = detect_drops(audio_path, music_duration)
                    # If there's a second drop not near the override, use it
                    drop2_candidates = [d for d in all_drops if abs(d - drop_time) > 3.0]
                    drop2_time = drop2_candidates[0] if drop2_candidates else (all_drops[1] if len(all_drops) > 1 else None)
                except Exception:
                    drop2_time = None
            else:
                drops = beats_info.get("drops")
                if drops is None:
                    drops = detect_drops(audio_path, music_duration)
                drop_time = drops[0] if drops else None
                drop2_time = drops[1] if len(drops) > 1 else None
        except Exception:
            onsets = []
            drop_time = drop_time_override if drop_time_override is not None else None
            drop2_time = None
        # Strong cut points: ~1.7 s apart, each on the strongest (kick) beat, so
        # a phonk track yields 8–9 shots instead of a per-beat strobe.
        try:
            music_cut_points = select_cut_points(
                beats_info.get("quantized") or beats_info.get("beats") or [],
                beats_info.get("bass_hits") or [],
                duration=music_duration,
                drop_times=[t for t in (drop_time, drop2_time) if t is not None],
                max_points=9,
            )
        except Exception:
            music_cut_points = []
        report("Beat analysis", 30, f"BPM {beats_info.get('bpm')} · drop {drop_time}")
        beats_info["drop_time"] = drop_time
        beats_info["drop2_time"] = drop2_time
        beats_info["onsets"] = onsets
        beats_info["strong_beats"] = beats_info.get("strong_beats") or music_cut_points
        # Cut on the union of detected beats and energy-delta onsets so quiet
        # sections still get on-grid cuts (and the QA gate scores them against
        # the same grid).  This keeps cut-to-onset sync high end to end.
        merged = sorted(
            {round(float(b), 3) for b in (beats_info.get("beats") or [])}
            | {round(float(o), 3) for o in onsets}
        )
        if merged:
            beats_info["beats"] = merged

    report("Shot selection", 35, "Selecting best shots per clip")
    source, duration, shot_selection = await build_source(
        video,
        clips,
        folder,
        style=chosen_style,
        smart_shot_selection=smart_shot_selection,
        long_video_mode=long_video_mode,
        beat_interval=beat_interval,
        beat_cuts=music_cut_points,
    )
    report("Shot selection", 45, "Shots selected")
    long_video = bool(shot_selection.get("long_video"))
    cut_points: list[float] | None = None
    if long_video:
        boundaries = [float(c) for c in shot_selection.get("timeline_cuts") or []]
        # Internal cuts only; build_plan appends the timeline end itself.
        cut_points = boundaries[:-1] if len(boundaries) > 1 else None
        # A drop outside the ~15 s excerpt cannot be cut on; ignore it.
        if drop_time is not None and drop_time >= duration - 0.1:
            drop_time = None
        if drop2_time is not None and drop2_time >= duration - 0.1:
            drop2_time = None

    report("Planning", 55, "Building edit plan and timeline")
    plan = build_plan(
        duration,
        prompt,
        beats_info.get("beats") or [],
        bass_hits=beats_info.get("bass_hits") or [],
        style=chosen_style,
        retention_path=folder / "retention_plan.json",
        drop_time=drop_time,
        drop2_time=drop2_time,
        logo_intro=bool(logo_intro),
        cut_points=cut_points,
        beat_locked=long_video,
    )
    studio = _studio_payload(
        wm_brand, wm_style, camera_mode, cutout_mode, punch_intensity,
        safe_zone_preset, reframe, behind_text, enable_text_behind,
    )
    plan["quality"] = quality or "auto"
    plan["shot_selection"] = {
        "enabled": bool(shot_selection.get("enabled")),
        "long_video": long_video,
        "method": shot_selection.get("method"),
        "style": shot_selection.get("style"),
        "total": shot_selection.get("total"),
        "shots": shot_selection.get("shots") or [],
    }
    return source, duration, clip_count, audio_path, beats_info, plan, studio, shot_selection


@app.post("/api/analyze")
async def analyze(
    video: UploadFile | None = File(None),
    clips: list[UploadFile] | None = File(None),
    audio: UploadFile | None = File(None),
    prompt: str = Form("cinematic short"),
    performance_mode: str = Form("auto"),
    style: str = Form(""),
    niche: str = Form(""),
    preset: str = Form(""),
    watermark_brand: str = Form("EMERALD PULSE"),
    watermark_style: str = Form("chroma_red_green"),
    camera_mode: str = Form("pulse_in_out"),
    cutout_mode: str = Form("auto"),
    punch_intensity: float = Form(1.0),
    safe_zone_preset: str = Form("standard"),
    reframe: bool = Form(True),
    behind_text: str = Form("UNSTOPPABLE"),
    enable_text_behind: bool = Form(False),
    quality: str = Form("auto"),
    video_text: str = Form(""),
    text_template: str = Form(""),
    text_placement: str = Form(""),
    sync_text_to_beats: bool | None = Form(None),
    enable_bezier_ramp: bool = Form(False),
    fx_json: str = Form("{}"),
    per_clip_fx: str = Form(""),
    smart_shot_selection: bool = Form(True),
    drop_time: float | None = Form(None),
    logo_intro: bool = Form(False),
    long_video_mode: str = Form("auto"),
    transition_style: str = Form(""),
    cc_preset: str = Form(""),
    cc_intensity: float = Form(1.0),
    enhance_4k_clarity: float = Form(-1.0),
    enhance_halation: float = Form(-1.0),
    enhance_denoise: float = Form(-1.0),
    enhance_deband: float = Form(-1.0),
    enhance_film_grain: float = Form(-1.0),
    enhance_vignette: float = Form(-1.0),
):
    _cleanup_old_jobs()
    job_id = str(uuid.uuid4())[:12]
    folder = WORK / job_id
    folder.mkdir(parents=True, exist_ok=True)
    try:
        report("Upload received", 5, "Files received")
        (source, duration, clip_count, audio_path, beats_info, plan, studio,
         shot_selection) = await _analyze_inputs(
            video, clips, audio, folder, prompt, style, niche, preset,
            watermark_brand, watermark_style, camera_mode, cutout_mode,
            punch_intensity, safe_zone_preset, reframe, behind_text,
            enable_text_behind, quality, smart_shot_selection,
            drop_time_override=drop_time,
            logo_intro=logo_intro,
            long_video_mode=long_video_mode,
        )
        plan = _apply_text_options(
            plan, video_text, text_template, text_placement,
            sync_text_to_beats, beats_info.get("beats") or [],
        )
        plan = _apply_speed_options(plan, enable_bezier_ramp)
        plan = _apply_fx_options(plan, fx_json)
        plan = _apply_per_clip_fx(plan, per_clip_fx)
        plan = _apply_transition_style(plan, transition_style)
        plan["cc"] = _cc_payload(
            prompt, style, niche, cc_preset, cc_intensity,
            clarity=enhance_4k_clarity, halation=enhance_halation,
            denoise=enhance_denoise, deband=enhance_deband,
            grain=enhance_film_grain, vignette=enhance_vignette,
        )
        report("Planning", 65, "Plan ready")
        report("Done", 100, "Analysis complete", done=True)
        return _build_analysis_response(
            job_id, folder, source, duration, clip_count, audio_path,
            beats_info, plan, studio, shot_selection,
        )
    except MediaError as exc:
        report("Failed", 0, str(exc), error=str(exc))
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        report("Failed", 0, str(exc), error=f"Analysis failed: {exc}")
        raise HTTPException(status_code=500, detail=f"Analysis failed: {exc}") from exc


@app.post("/api/render")
async def render(
    video: UploadFile | None = File(None),
    clips: list[UploadFile] | None = File(None),
    audio: UploadFile | None = File(None),
    voiceover: UploadFile | None = File(None),
    job_id: str = Form(""),
    plan: str = Form(""),
    prompt: str = Form("cinematic short"),
    performance_mode: str = Form("auto"),
    style: str = Form(""),
    niche: str = Form(""),
    preset: str = Form(""),
    watermark_brand: str = Form("EMERALD PULSE"),
    watermark_style: str = Form("chroma_red_green"),
    camera_mode: str = Form("pulse_in_out"),
    cutout_mode: str = Form("auto"),
    punch_intensity: float = Form(1.0),
    safe_zone_preset: str = Form("standard"),
    reframe: bool = Form(True),
    behind_text: str = Form("UNSTOPPABLE"),
    enable_text_behind: bool = Form(False),
    enable_neon_outline: bool = Form(True),
    quality: str = Form("auto"),
    hardware_accel: bool = Form(True),
    proxy: bool = Form(False),
    output_fps: int = Form(0),
    captions: bool = Form(False),
    caption_language: str = Form("auto"),
    video_text: str = Form(""),
    text_template: str = Form(""),
    text_placement: str = Form(""),
    sync_text_to_beats: bool | None = Form(None),
    enable_bezier_ramp: bool = Form(False),
    fx_json: str = Form("{}"),
    per_clip_fx: str = Form(""),
    smart_shot_selection: bool = Form(True),
    drop_time: float | None = Form(None),
    logo_intro: bool = Form(False),
    long_video_mode: str = Form("auto"),
    transition_style: str = Form(""),
    cc_preset: str = Form(""),
    cc_intensity: float = Form(1.0),
    enhance_4k_clarity: float = Form(-1.0),
    enhance_halation: float = Form(-1.0),
    enhance_denoise: float = Form(-1.0),
    enhance_deband: float = Form(-1.0),
    enhance_film_grain: float = Form(-1.0),
    enhance_vignette: float = Form(-1.0),
):
    _cleanup_old_jobs()
    folder = WORK / job_id if job_id else WORK / str(uuid.uuid4())[:12]
    folder.mkdir(parents=True, exist_ok=True)
    try:
        report("Upload received", 2, "Preparing render")
        analysis = _read_analysis(folder) if job_id else None
        if analysis:
            source = Path(analysis["source"])
            duration = float(analysis["duration"])
            clip_count = int(analysis.get("clip_count", 1))
            audio_path = Path(analysis["audio"]) if analysis.get("audio") else None
            beats_info = analysis.get("beats") or {}
            base_plan = analysis.get("plan") or {}
            studio = analysis.get("studio") or {}
            # Form values win over saved analysis values.
            studio.update(_studio_payload(
                watermark_brand, watermark_style, camera_mode, cutout_mode,
                punch_intensity, safe_zone_preset, reframe, behind_text,
                enable_text_behind,
            ))
            if not source.exists():
                raise MediaError("The analysed source has expired. Analyse the clips again.")
        else:
            (source, duration, clip_count, audio_path, beats_info, base_plan,
             studio, shot_selection) = await _analyze_inputs(
                video, clips, audio, folder, prompt, style, niche, preset,
                watermark_brand, watermark_style, camera_mode, cutout_mode,
                punch_intensity, safe_zone_preset, reframe, behind_text,
                enable_text_behind, quality, smart_shot_selection,
                drop_time_override=drop_time,
                logo_intro=logo_intro,
                long_video_mode=long_video_mode,
            )

        edit_plan = base_plan
        if plan.strip():
            try:
                edit_plan = json.loads(plan)
            except json.JSONDecodeError as exc:
                raise MediaError("The edit plan is not valid JSON.") from exc
        edit_plan = _apply_plan_options(dict(edit_plan), studio, quality)
        edit_plan = _apply_text_options(
            edit_plan, video_text, text_template, text_placement,
            sync_text_to_beats, beats_info.get("beats") or [],
        )
        edit_plan = _apply_speed_options(edit_plan, enable_bezier_ramp)
        edit_plan = _apply_fx_options(edit_plan, fx_json)
        edit_plan = _apply_per_clip_fx(edit_plan, per_clip_fx)
        edit_plan = _apply_transition_style(edit_plan, transition_style)
        edit_plan["cc"] = _cc_payload(
            prompt, style, niche, cc_preset, cc_intensity,
            clarity=enhance_4k_clarity, halation=enhance_halation,
            denoise=enhance_denoise, deband=enhance_deband,
            grain=enhance_film_grain, vignette=enhance_vignette,
        )
        edit_plan = validate_edit_plan(edit_plan, duration)

        render_source = source
        reframe_result = None
        if studio.get("reframe"):
            try:
                if quality and quality not in ("", "auto"):
                    dims = resolve_quality(quality) or {}
                    target_w = int(dims.get("width") or 1080)
                    target_h = int(dims.get("height") or 1920)
                    target_fps = int(dims.get("fps") or 30)
                else:
                    profile = detect_profile(None if performance_mode == "auto" else performance_mode)
                    target_w = int(profile["width"])
                    target_h = int(profile["height"])
                    target_fps = int(profile["fps"])
                report("Joining clips", 15, "Reframing to portrait")
                reframed = folder / "reframed.mp4"
                reframe_result = await asyncio.to_thread(
                    reframe_to_portrait, source, reframed, target_w, target_h, target_fps
                )
                render_source = reframed
            except MediaError as exc:
                reframe_result = {"error": str(exc), "method": "skipped"}

        voiceover_path = None
        if voiceover and voiceover.filename:
            voiceover_path = await save_upload(voiceover, folder, "voiceover")

        out = folder / ("proxy_preview.mp4" if proxy else "final.mp4")

        def _render_pass(plan_obj: dict) -> tuple[dict, dict, dict, dict]:
            """Render + audio-mix + QA once, returning (result, audio, qa, qc)."""
            res = render_video(
                render_source,
                audio_path,
                out,
                plan_obj,
                performance_mode=None if performance_mode == "auto" else performance_mode,
                hardware_accel=hardware_accel,
                proxy=proxy,
                quality=None if quality in ("", "auto") else quality,
                output_fps=output_fps or None,
            )
            if enable_text_behind and cutout_mode not in ("none", ""):
                masked = folder / "cutout_tmp.mp4"
                cut = render_text_behind_subject(
                    out, masked,
                    behind_text or plan_obj.get("title") or "UNSTOPPABLE",
                    enable_neon_outline,
                    cutout_mode=cutout_mode,
                )
                masked.replace(out)
                plan_obj["cutout"] = cut
            if audio_path or voiceover_path:
                try:
                    mix = mix_audio_tracks(
                        out,
                        render_source,
                        voiceover_path,
                        audio_path,
                        beat_times=list(beats_info.get("beats") or []),
                        bass_hit_times=list(beats_info.get("bass_hits") or []),
                        cut_times=[
                            float(seg.get("start") or 0)
                            for seg in (plan_obj.get("segments") or [])
                            if float(seg.get("start") or 0) > 0
                        ],
                        intensity=float(
                            (plan_obj.get("niche_params") or {}).get(
                                "sound_design_intensity", 1.0
                            )
                        ),
                    )
                except MediaError:
                    mix = {"source_audio": False, "voiceover": bool(voiceover_path), "music": bool(audio_path), "ducking": False, "target_loudness_lufs": -14}
            else:
                mix = {"source_audio": False, "voiceover": False, "music": False, "ducking": False, "target_loudness_lufs": -14}
            qc_obj = quality_check(out, expected_duration=float(plan_obj.get("duration") or duration))
            try:
                qa = evaluate_video(
                    out, plan_obj,
                    beats=beats_info.get("beats") or [],
                    bass_hits=beats_info.get("bass_hits") or [],
                    report_path=folder / "qa_report.json",
                )
            except MediaError as exc:
                qa = {"status": "WARN", "passed": False, "failures": [str(exc)], "checks": {}}
            return res, mix, qa, qc_obj

        report("Effects & speed ramps", 30, "Applying effects, ramps, text")
        report("Encoding", 40, "Rendering video with FFmpeg")
        result, audio_mix, qa_report, qc = await asyncio.to_thread(_render_pass, edit_plan)
        report("Audio mix", 75, "Mixing audio tracks")
        cutout_result = edit_plan.get("cutout")

        # QA gate: on a miss the planner adjusts (snap cuts to onsets, force a
        # flash at the drop) and re-renders exactly once; the response reports
        # the final result either way.
        qa_adjustment = None
        if not qa_report.get("passed") and qa_report.get("status") != "WARN":
            adjusted = _adjust_plan_for_qa(
                dict(edit_plan),
                beats_info.get("beats") or [],
                beats_info.get("bass_hits") or [],
            )
            if adjusted is not None:
                try:
                    adjusted = validate_edit_plan(adjusted, duration)
                    edit_plan = adjusted
                    report("Encoding", 85, "Re-rendering after QA adjustment")
                    result, audio_mix, qa_report, qc = await asyncio.to_thread(_render_pass, edit_plan)
                    cutout_result = edit_plan.get("cutout")
                    qa_adjustment = {"applied": True, "attempt": 1}
                    qa_report = dict(qa_report)
                    qa_report["readjusted"] = True
                except Exception as exc:  # noqa: BLE001
                    qa_adjustment = {"applied": False, "error": str(exc)[:200]}

        report("Quality check", 92, "Running quality check & QA gate")
        info = probe(out)
        report("Done", 100, "Export ready", done=True)
        response = {
            "job_id": folder.name,
            "plan": edit_plan,
            "source": {
                "clip_count": clip_count,
                "duration": round(duration, 3),
                "beat_synced": bool(beats_info.get("beats")),
            },
            "performance": result,
            "reframe": reframe_result,
            "speed_ramp": edit_plan.get("speed_ramp"),
            "audio_mix": audio_mix,
            "quality_check": qc,
            "qa_report": qa_report,
            "qa_adjustment": qa_adjustment,
            "studio": studio,
            "cutout": cutout_result,
            "text": {
                "video_text": edit_plan.get("video_text") or edit_plan.get("title"),
                "template": edit_plan.get("text_template"),
                "placement": edit_plan.get("text_placement"),
                "sync_to_beats": edit_plan.get("sync_text_to_beats", True),
            },
            "text_template": edit_plan.get("text_template"),
            "beats": beats_info,
            "size_bytes": out.stat().st_size,
            "download_url": f"/api/download/{folder.name}",
        }
        _write_analysis(folder, {
            "job_id": folder.name,
            "source": str(source),
            "duration": duration,
            "clip_count": clip_count,
            "audio": str(audio_path) if audio_path else None,
            "beats": beats_info,
            "plan": edit_plan,
            "studio": studio,
        })
        return response
    except MediaError as exc:
        report("Failed", 0, str(exc), error=str(exc))
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        report("Failed", 0, str(exc), error=f"Render failed: {exc}")
        raise HTTPException(status_code=500, detail=f"Render failed: {exc}") from exc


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
    style: str = Form(""),
    niche: str = Form(""),
    preset: str = Form(""),
    cutout_mode: str = Form("auto"),
    punch_intensity: float = Form(1.0),
    safe_zone_preset: str = Form("standard"),
    reframe: bool = Form(True),
    quality: str = Form("auto"),
    hardware_accel: bool = Form(True),
    proxy: bool = Form(False),
    video_text: str = Form(""),
    text_template: str = Form(""),
    text_placement: str = Form(""),
    sync_text_to_beats: bool | None = Form(None),
    enable_bezier_ramp: bool = Form(False),
    fx_json: str = Form("{}"),
    per_clip_fx: str = Form(""),
    smart_shot_selection: bool = Form(True),
    drop_time: float | None = Form(None),
    logo_intro: bool = Form(False),
    long_video_mode: str = Form("auto"),
    transition_style: str = Form(""),
    cc_preset: str = Form(""),
    cc_intensity: float = Form(1.0),
    enhance_4k_clarity: float = Form(-1.0),
    enhance_halation: float = Form(-1.0),
    enhance_denoise: float = Form(-1.0),
    enhance_deband: float = Form(-1.0),
    enhance_film_grain: float = Form(-1.0),
    enhance_vignette: float = Form(-1.0),
):
    _cleanup_old_jobs()
    job_id = str(uuid.uuid4())[:12]
    folder = WORK / job_id
    folder.mkdir(parents=True, exist_ok=True)

    try:
        # build_source returns (source, duration, shot_selection); keep the
        # legacy /api/edit route working and let a long upload split too.
        source, duration, _shot_selection = await build_source(
            video, clips, folder, long_video_mode=long_video_mode
        )
        audio_path = None
        if audio and audio.filename:
            audio_path = await save_upload(audio, folder, "audio")

        beats_info = {"beats": [], "bass_hits": [], "lead_ms": -35}
        if audio_path:
            try:
                beats_info = analyze_beats(audio_path, duration)
            except Exception:
                pass

        chosen_style = _resolve_requested_style(prompt, style, niche, preset)
        edit_plan = build_plan(
            duration,
            prompt,
            beats_info.get("beats") or [],
            bass_hits=beats_info.get("bass_hits") or [],
            style=chosen_style,
            retention_path=folder / "retention_plan.json",
        )
        edit_plan = _apply_text_options(
            edit_plan, video_text, text_template, text_placement,
            sync_text_to_beats, beats_info.get("beats") or [],
        )
        edit_plan = _apply_speed_options(edit_plan, enable_bezier_ramp)
        edit_plan = _apply_fx_options(edit_plan, fx_json)
        edit_plan = _apply_per_clip_fx(edit_plan, per_clip_fx)
        edit_plan["cc"] = _cc_payload(
            prompt, style, niche, cc_preset, cc_intensity,
            clarity=enhance_4k_clarity, halation=enhance_halation,
            denoise=enhance_denoise, deband=enhance_deband,
            grain=enhance_film_grain, vignette=enhance_vignette,
        )
        edit_plan = validate_edit_plan(edit_plan, duration)
        studio = _studio_payload(
            watermark_brand, watermark_style, camera_mode, cutout_mode,
            punch_intensity, safe_zone_preset, reframe, "UNSTOPPABLE", False,
        )
        edit_plan = _apply_plan_options(edit_plan, studio, quality)

        out = folder / ("preview.mp4" if preview else "final.mp4")
        result = render_video(
            source,
            audio_path,
            out,
            edit_plan,
            performance_mode=None if performance_mode == "auto" else performance_mode,
            hardware_accel=hardware_accel,
            proxy=bool(preview or proxy),
            quality=None if quality in ("", "auto") else quality,
        )
        try:
            qa_report = evaluate_video(
                out, edit_plan,
                beats=beats_info.get("beats") or [],
                bass_hits=beats_info.get("bass_hits") or [],
                report_path=folder / "qa_report.json",
            )
        except MediaError as exc:
            qa_report = {"status": "WARN", "passed": False, "failures": [str(exc)], "checks": {}}

        return {
            "job_id": job_id,
            "plan": edit_plan,
            "result": result,
            "beats": beats_info,
            "studio": studio,
            "qa_report": qa_report,
            "download": f"/api/download/{job_id}",
        }
    except MediaError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Render failed: {exc}") from exc



def _managed_job_folders():
    """Yield only real job directories owned by this application's workspace."""
    try:
        for folder in WORK.iterdir():
            if (
                folder.is_dir()
                and not folder.is_symlink()
                and len(folder.name) == 12
                and all(char in "0123456789abcdef" for char in folder.name)
            ):
                yield folder
    except OSError:
        return


def _folder_size_bytes(folder: Path) -> int:
    total = 0
    for path in folder.rglob("*"):
        try:
            if path.is_file() and not path.is_symlink():
                total += path.stat().st_size
        except OSError:
            continue
    return total


def _get_managed_job_folder(job_id: str) -> Path:
    # Job IDs are generated as the first 12 hexadecimal characters of a UUID.
    # Never accept a caller-supplied filesystem path.
    if len(job_id) != 12 or any(char not in "0123456789abcdef" for char in job_id):
        raise HTTPException(status_code=404, detail="Generated edit not found.")
    folder = WORK / job_id
    if folder.is_symlink() or not folder.is_dir():
        raise HTTPException(status_code=404, detail="Generated edit not found.")
    try:
        if folder.resolve(strict=True).parent != WORK.resolve(strict=True):
            raise HTTPException(status_code=404, detail="Generated edit not found.")
    except OSError as exc:
        raise HTTPException(status_code=404, detail="Generated edit not found.") from exc
    return folder


@app.get("/api/storage")
def storage_summary():
    """Report disk use for CRACK EDIT's generated-job workspace only."""
    folders = list(_managed_job_folders())
    used = sum(_folder_size_bytes(folder) for folder in folders)
    return {
        "job_count": len(folders),
        "bytes_used": used,
        "megabytes_used": round(used / (1024 * 1024), 2),
    }


@app.delete("/api/jobs/{job_id}")
def delete_job(job_id: str):
    """Delete one generated edit and every input/intermediate file in its job folder."""
    folder = _get_managed_job_folder(job_id)
    bytes_freed = _folder_size_bytes(folder)
    try:
        shutil.rmtree(folder)
    except OSError as exc:
        raise HTTPException(
            status_code=409,
            detail="Could not remove every job file. Close any file using this edit and retry.",
        ) from exc
    return {"deleted": True, "job_id": job_id, "bytes_freed": bytes_freed}


@app.post("/api/storage/cleanup")
def cleanup_generated_storage():
    """Remove all generated job folders without touching source code or user folders."""
    deleted_jobs = 0
    bytes_freed = 0
    failed_jobs = []
    for folder in list(_managed_job_folders()):
        size = _folder_size_bytes(folder)
        try:
            shutil.rmtree(folder)
            deleted_jobs += 1
            bytes_freed += size
        except OSError:
            failed_jobs.append(folder.name)
    return {
        "deleted_jobs": deleted_jobs,
        "bytes_freed": bytes_freed,
        "failed_jobs": failed_jobs,
    }


@app.get("/api/download/{job_id}")
def download(job_id: str):
    folder = WORK / job_id
    for name in ("final.mp4", "preview.mp4", "proxy_preview.mp4"):
        path = folder / name
        if path.exists():
            return FileResponse(path, media_type="video/mp4", filename=name)
    raise HTTPException(status_code=404, detail="Job not found or expired.")


@app.get("/api/templates")
def templates():
    return list_templates()


@app.get("/api/presets")
def presets():
    # Capability catalogue for agents/plugins (Claude): everything the renderer
    # can be asked to do without reading the source.
    from .core.layers import BLEND_MODES
    from .core.optical_flow import MINTERPOLATE_TIERS
    from .core.text_engine import list_text_styles

    return {
        "text_styles": list_text_styles(),
        "text_animations": [
            "pop", "slam", "tracking", "fade_up", "blur_in", "typewriter",
            "karaoke", "glitch", "wave", "flip", "burn",
            "scatter_in", "stretch_slam", "wipe_reveal", "bend_snap", "reveal_lr",
        ],
        "text_engines": ["auto", "pillow", "drawtext"],
        "blend_modes": sorted(BLEND_MODES),
        "optical_flow_tiers": sorted(MINTERPOLATE_TIERS),
        "shutter_angles": [90, 180, 270, 360],
        "render_profiles": [
            {"id": "auto", "label": "Full Quality", "width": 1080, "height": 1920, "fps": 30}
        ],
        "niche_presets": [
            {"id": key, **value} for key, value in sorted(NICHE_STYLES.items())
        ],
        "transitions": [
            "liquid_smear",
            "spin_90",
            "speed_streak",
            "flash_frame",
            "j_cut",
            "jump_cut",
            "l_cut",
            "radial_wipe",
            "shake",
            "whip_pan",
            "zoom_punch",
        ],
        "cutout_modes": list_cutout_modes(),
        "quality_options": QUALITY_OPTIONS,
        "grade_looks": list_niche_looks(),
        "safe_zone_presets": ["standard", "compact"],
        "cc_presets": [
            {**preset, "enhancers": list(CC_ENHANCE_DEFAULTS.get(preset["id"], []))}
            for preset in list_cc_presets()
        ],
        "cc_categories": list_cc_categories(),
        "cc_enhancers": [
            {"id": key, **ENHANCERS[key]} for key in ENHANCER_ORDER
        ],
    }
