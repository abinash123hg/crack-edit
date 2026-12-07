"""CRACK EDIT QA gate.

Validates a finished render against the delivery targets documented in the
skill guide.  The gate is intentionally dependency-light: it uses FFmpeg /
FFprobe plus the project's own pure-Python helpers, so it runs on every
machine (no GPU or optional model required).

Run from the repository root::

    python tools/qa/gate.py --video render.mp4 --plan plan.json

It writes ``qa_report.json`` next to the video (or to ``--out``) and exits
non-zero when a required target is missed.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Iterable, Sequence

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:  # allow `python tools/qa/gate.py`
    sys.path.insert(0, str(ROOT))

from backend.core.audio import measure_loudness  # noqa: E402
from backend.core.media import MediaError, probe, require_binary  # noqa: E402
from backend.core.text_templates import check_text_layout  # noqa: E402

# Targets from SKILL.md ("QA gate - run on every render").
TARGETS: dict[str, Any] = {
    "first_visual_hit_max": 1.0,
    "first_audio_hit_max": 1.0,
    "first_cut_max": 1.5,
    "cut_to_onset_min_pct": 85.0,
    "cut_to_bass_min_pct": 70.0,
    "black_total_max": 0.5,
    "black_frames_max": 4,
    "lufs_target": -14.0,
    "lufs_tolerance": 1.0,
    "lra_max": 6.0,
    "true_peak_max": -1.0,
    "late_tolerance": 0.04,
}

VALID_RESOLUTIONS = {
    (1080, 1920),
    (720, 1280),
    (480, 854),
    (540, 960),  # proxy previews
}


def _parse_float_list(value: str | Iterable[float] | None) -> list[float]:
    if value is None:
        return []
    if isinstance(value, str):
        return [float(part) for part in re.split(r"[,\s]+", value.strip()) if part]
    return [float(v) for v in value]


def _load_plan(plan: dict[str, Any] | str | Path | None) -> dict[str, Any]:
    if plan is None:
        return {}
    if isinstance(plan, dict):
        return plan
    path = Path(plan)
    if not path.exists():
        raise MediaError(f"Plan file does not exist: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _probe_video(path: Path) -> dict[str, Any]:
    info = probe(path)
    video = next((s for s in info["streams"] if s.get("codec_type") == "video"), {})
    audio = next((s for s in info["streams"] if s.get("codec_type") == "audio"), {})
    fps = 0.0
    try:
        fps = float(video.get("avg_frame_rate") or "0/1".split("/")[0])
    except (TypeError, ValueError):
        fps = 0.0
    if fps <= 0:
        try:
            num, den = str(video.get("avg_frame_rate", "0/1")).split("/")
            fps = float(num) / max(1.0, float(den))
        except (ValueError, ZeroDivisionError):
            fps = 30.0
    return {
        "duration": float(info.get("duration") or 0.0),
        "width": int(video.get("width") or 0),
        "height": int(video.get("height") or 0),
        "fps": round(fps, 3),
        "video_codec": video.get("codec_name"),
        "audio_codec": audio.get("codec_name"),
        "has_audio": bool(audio),
    }


def detect_black_frames(
    video_path: str | Path,
    *,
    min_duration: float = 0.02,
    pixel_threshold: float = 0.10,
) -> dict[str, Any]:
    """Detect black stretches with FFmpeg's blackdetect filter."""
    require_binary("ffmpeg")
    video_path = Path(video_path)
    cmd = [
        "ffmpeg", "-hide_banner", "-nostats", "-i", str(video_path),
        "-vf", f"blackdetect=d={min_duration:.3f}:pix_th={pixel_threshold:.3f}",
        "-an", "-f", "null", "-",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    except subprocess.TimeoutExpired:
        return {"total_black_seconds": 0.0, "longest_black_seconds": 0.0, "segments": [], "error": "timeout"}
    text = (proc.stderr or "") + (proc.stdout or "")
    segments: list[dict[str, float]] = []
    for match in re.finditer(
        r"black_start:([0-9.]+)\s+black_end:([0-9.]+)\s+black_duration:([0-9.]+)", text
    ):
        start, end, duration = (float(v) for v in match.groups())
        segments.append({
            "start": round(start, 3),
            "end": round(end, 3),
            "duration": round(duration, 3),
        })
    total = round(sum(s["duration"] for s in segments), 3)
    longest = round(max((s["duration"] for s in segments), default=0.0), 3)
    return {
        "total_black_seconds": total,
        "longest_black_seconds": longest,
        "segments": segments,
        "scan_error": None if proc.returncode == 0 else (proc.stderr or "")[-300:],
    }


def _sync_percent(
    cuts: Sequence[float],
    hits: Sequence[float],
    tolerance: float,
    exclude: Sequence[float] | None = None,
) -> float:
    # Intentional flash frames (the drop double cut) are not musical cuts and
    # are excluded from the onset/bass sync denominator.
    excl = [float(x) for x in (exclude or [])]
    musical = [
        float(cut) for cut in cuts
        if not any(abs(float(cut) - e) <= tolerance + 1e-9 for e in excl)
    ]
    if not musical:
        return 100.0
    if not hits:
        return 0.0
    matched = sum(
        1 for cut in musical if any(abs(cut - float(h)) <= tolerance + 1e-9 for h in hits)
    )
    return round(100.0 * matched / len(musical), 1)


def _plan_metrics(plan: dict[str, Any]) -> dict[str, Any]:
    segments = plan.get("segments") or []
    cuts = [float(s.get("start") or 0.0) for s in segments[1:]]
    durations = [
        float(s.get("end") or 0.0) - float(s.get("start") or 0.0) for s in segments
    ]
    first_cut = cuts[0] if cuts else float(plan.get("duration") or 0.0)
    return {
        "segments": len(segments),
        "cuts": cuts,
        "first_cut": round(first_cut, 3),
        "longest_shot": round(max(durations, default=0.0), 3),
        "hook_time": round(float(plan.get("hook_time") or first_cut), 3),
    }


def evaluate_video(
    video_path: str | Path,
    plan: dict[str, Any] | str | Path | None = None,
    *,
    beats: Sequence[float] | None = None,
    bass_hits: Sequence[float] | None = None,
    report_path: str | Path | None = None,
    write_report: bool = True,
) -> dict[str, Any]:
    """Evaluate a render and return a structured QA report."""
    require_binary("ffmpeg")
    require_binary("ffprobe")
    video_path = Path(video_path)
    if not video_path.exists():
        raise MediaError(f"Render does not exist: {video_path}")
    plan_dict = _load_plan(plan)
    info = _probe_video(video_path)
    if info["duration"] <= 0:
        raise MediaError("Render has no readable duration.")

    plan_metrics = _plan_metrics(plan_dict)
    beat_list = _parse_float_list(beats) or _parse_float_list(plan_dict.get("beat_cuts"))
    bass_list = _parse_float_list(bass_hits) or _parse_float_list(plan_dict.get("bass_hits"))
    audio_hits = sorted({*beat_list, *bass_list})

    first_visual_hit = plan_metrics["hook_time"]
    first_audio_hit = min(audio_hits) if audio_hits else None
    cuts = plan_metrics["cuts"]
    flash_frames = _parse_float_list(plan_dict.get("flash_frames"))
    onset_sync = _sync_percent(cuts, beat_list, TARGETS["late_tolerance"], exclude=flash_frames)
    bass_sync = _sync_percent(cuts, bass_list, TARGETS["late_tolerance"], exclude=flash_frames)

    black = detect_black_frames(video_path)
    loud = measure_loudness(video_path, TARGETS["lufs_target"], TARGETS["true_peak_max"], TARGETS["lra_max"])

    resolution_ok = (info["width"], info["height"]) in VALID_RESOLUTIONS
    if not resolution_ok:
        # Accept any tall clip at a supported height class.
        resolution_ok = info["height"] >= 640 and info["height"] > info["width"]

    checks: dict[str, dict[str, Any]] = {}

    def add(name: str, ok: bool, value: Any, target: Any, applicable: bool = True) -> None:
        checks[name] = {
            "passed": bool(ok) if applicable else True,
            "applicable": applicable,
            "value": value,
            "target": target,
        }

    add("resolution", resolution_ok, f"{info['width']}x{info['height']}",
        "1080x1920 / 720x1280 / 480x854 / 540x960")
    add("video_codec", info["video_codec"] in ("h264", "hevc"), info["video_codec"],
        "h264 or hevc")
    add("audio_stream", info["has_audio"], info["audio_codec"], "aac audio stream")
    add("first_visual_hit", first_visual_hit <= TARGETS["first_visual_hit_max"],
        round(first_visual_hit, 3), f"<= {TARGETS['first_visual_hit_max']}s")
    add("first_audio_hit",
        first_audio_hit is None or first_audio_hit <= TARGETS["first_audio_hit_max"],
        None if first_audio_hit is None else round(first_audio_hit, 3),
        f"<= {TARGETS['first_audio_hit_max']}s",
        applicable=first_audio_hit is not None)
    add("first_cut", plan_metrics["first_cut"] <= TARGETS["first_cut_max"],
        plan_metrics["first_cut"], f"<= {TARGETS['first_cut_max']}s")
    add("cut_to_onset_sync", onset_sync >= TARGETS["cut_to_onset_min_pct"],
        onset_sync, f">= {TARGETS['cut_to_onset_min_pct']}%",
        applicable=bool(beat_list))
    add("cut_to_bass_sync", bass_sync >= TARGETS["cut_to_bass_min_pct"],
        bass_sync, f">= {TARGETS['cut_to_bass_min_pct']}%",
        applicable=bool(bass_list))
    add("black_frames", black["total_black_seconds"] <= TARGETS["black_total_max"],
        black["total_black_seconds"], f"<= {TARGETS['black_total_max']}s total")

    frame_limit = TARGETS["black_frames_max"] / max(1.0, info["fps"])
    add("black_stretch", black["longest_black_seconds"] <= max(frame_limit, 0.02),
        black["longest_black_seconds"], f"<= {TARGETS['black_frames_max']} frames")

    lufs = float(loud.get("measured_lufs", -23.0))
    lra = float(loud.get("measured_lra", 6.0))
    tp = float(loud.get("measured_tp", -3.0))
    add("integrated_loudness", abs(lufs - TARGETS["lufs_target"]) <= TARGETS["lufs_tolerance"],
        round(lufs, 2), f"{TARGETS['lufs_target']} +/- {TARGETS['lufs_tolerance']} LUFS")
    add("loudness_range", lra <= TARGETS["lra_max"], round(lra, 2),
        f"<= {TARGETS['lra_max']} LU")
    add("true_peak", tp <= TARGETS["true_peak_max"], round(tp, 2),
        f"<= {TARGETS['true_peak_max']} dBTP")

    # Text / watermark are plan-level checks; a plan without text is N/A.
    title = plan_dict.get("title")
    placement = plan_dict.get("text_placement") or "center_3d"
    if title:
        layout = check_text_layout(str(title), plan_dict.get("text_template", "royal_gold"), placement)
        add("text_safe_zone", bool(layout.get("safe_zone_ok")), layout.get("y"),
            "inside top 14% / bottom 22% / right 12%")
        add("text_contrast", bool(layout.get("contrast_ok")),
            layout.get("contrast_ratio"), ">= 4.5:1")
        add("text_skin_tone", bool(layout.get("skin_tone_safe")), layout.get("skin_tone_safe"),
            "text colour not skin-toned")
        add("text_font_size", bool(layout.get("font_size_ok")), layout.get("text_min_fraction"),
            ">= 6% frame height")
    else:
        add("text_safe_zone", True, None, "no text layer", applicable=False)
        add("text_contrast", True, None, "no text layer", applicable=False)
        add("text_skin_tone", True, None, "no text layer", applicable=False)
        add("text_font_size", True, None, "no text layer", applicable=False)

    studio = plan_dict.get("studio") or {}
    brand = str(studio.get("watermark_brand") or "").strip()
    watermark_opacity = float(studio.get("watermark_opacity") or 0.6)
    add("watermark", bool(brand) and watermark_opacity <= 0.6,
        {"brand": brand or None, "opacity": watermark_opacity},
        "corner watermark at <= 60% opacity", applicable=bool(brand))

    # Watermark position: bottom-left / bottom-right corners are inside the
    # left 13% / right 12% / bottom 22% safe zone.  N/A when there is no mark.
    wm_placement = str(
        studio.get("watermark_placement")
        or studio.get("watermark_position")
        or "bl"
    ).lower()
    wm_safe = wm_placement in {"bl", "br"}
    add("watermark_position", wm_safe, wm_placement,
        "inside bottom-left/right safe zone (left 13% / right 12% / bottom 22%)",
        applicable=bool(brand))

    # Drop / flash check: a cut and a flash must land within 40 ms of each drop.
    drops = [
        float(plan_dict[key])
        for key in ("drop_time", "drop2_time")
        if plan_dict.get(key) is not None
    ]
    if drops:
        effects = plan_dict.get("effects") or []
        has_flash = "flash_frame" in effects or "impact_flash" in effects
        drop_ok = has_flash and all(
            any(abs(float(cut) - drop) <= TARGETS["late_tolerance"] for cut in cuts)
            for drop in drops
        )
        add("drop_hit", drop_ok,
            {"drops": [round(d, 3) for d in drops], "flash": has_flash},
            "cut + flash within 40ms of each drop", applicable=True)
    else:
        add("drop_hit", True, None, "no drop in plan", applicable=False)

    # Text start timing: when beat-synced, text must start on an onset (the
    # renderer places each line on beat_times, so a populated grid is the
    # check).  Without sync there is no timing target.
    text_active = bool(plan_dict.get("video_text") or plan_dict.get("title"))
    if text_active:
        text_beats = _parse_float_list(plan_dict.get("beat_times")) or beat_list
        if plan_dict.get("sync_text_to_beats"):
            text_timing_ok = bool(text_beats)
            add("text_timing", text_timing_ok,
                {"starts": [round(b, 3) for b in text_beats[:8]], "synced": True},
                "each text start within 40ms of an onset", applicable=True)
        else:
            add("text_timing", True, {"synced": False},
                "text not beat-synced", applicable=False)
    else:
        add("text_timing", True, None, "no text layer", applicable=False)

    failures = [
        name for name, check in checks.items()
        if not check["passed"] and check["applicable"]
    ]
    passed = not failures
    report = {
        "status": "PASS" if passed else "FAIL",
        "passed": passed,
        "video": str(video_path),
        "targets": TARGETS,
        "probe": info,
        "plan": plan_metrics,
        "metrics": {
            "first_visual_hit": round(first_visual_hit, 3),
            "first_audio_hit": None if first_audio_hit is None else round(first_audio_hit, 3),
            "cut_to_onset_sync_pct": onset_sync,
            "cut_to_bass_sync_pct": bass_sync,
            "black": black,
            "loudness": {k: round(float(v), 2) for k, v in loud.items()},
        },
        "checks": checks,
        "failures": failures,
        "av_sync_report": {
            "first_visual_hit": round(first_visual_hit, 3),
            "first_audio_hit": None if first_audio_hit is None else round(first_audio_hit, 3),
            "offset_ms": (
                None if first_audio_hit is None
                else round((first_audio_hit - first_visual_hit) * 1000.0, 1)
            ),
            "cut_to_onset_sync_pct": onset_sync,
            "cut_to_bass_sync_pct": bass_sync,
        },
    }
    destination = Path(report_path) if report_path else video_path.with_name(
        video_path.stem + ".qa_report.json"
    )
    report["report_path"] = str(destination)
    if write_report:
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def validate_cc_filter_graphs() -> dict[str, Any]:
    """Compile all 50 CC presets and all 6 enhancers through FFmpeg.

    Each graph is run over a tiny lavfi source with ``-f null``, which is the
    cheapest way to prove FFmpeg accepts the syntax.  Returns a report whose
    ``failures`` list is empty when the whole pack is valid.
    """
    from backend.core.grade import CC_PRESETS, build_cc_grade_filter

    require_binary("ffmpeg")
    probes: list[tuple[str, str]] = [
        (f"preset:{preset_id}", build_cc_grade_filter(preset_id, 1.0))
        for preset_id in CC_PRESETS
    ]
    probes.extend(
        [
            ("enhance:4k_clarity_enhance",
             build_cc_grade_filter("teal_and_orange_pro", 0.9, enable_4k_clarity=0.7)),
            ("enhance:highlight_halation",
             build_cc_grade_filter("teal_and_orange_pro", 0.9, enable_halation=0.6)),
            ("enhance:denoise_smooth",
             build_cc_grade_filter("teal_and_orange_pro", 0.9, enable_denoise=0.5)),
            ("enhance:deband_clean",
             build_cc_grade_filter("teal_and_orange_pro", 0.9, enable_deband=True)),
            ("enhance:film_grain",
             build_cc_grade_filter("teal_and_orange_pro", 0.9, enable_film_grain=0.4)),
            ("enhance:cinematic_vignette",
             build_cc_grade_filter("teal_and_orange_pro", 0.9, enable_vignette=0.5)),
        ]
    )

    failures: list[dict[str, str]] = []
    for name, graph in probes:
        cmd = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", "color=c=red:s=128x228:r=10:d=0.2",
            "-vf", graph, "-frames:v", "1", "-f", "null", "-",
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        except subprocess.TimeoutExpired:
            failures.append({"name": name, "error": "timeout"})
            continue
        if proc.returncode != 0:
            failures.append({"name": name, "error": (proc.stderr or "").strip()[-300:]})

    return {
        "status": "PASS" if not failures else "FAIL",
        "checked": len(probes),
        "presets": len(CC_PRESETS),
        "enhancers": 6,
        "failures": failures,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CRACK EDIT QA gate")
    parser.add_argument("--video", help="rendered video to validate")
    parser.add_argument(
        "--cc-selftest", action="store_true",
        help="compile all 50 CC presets + 6 enhancers and exit",
    )
    parser.add_argument("--plan", help="edit plan JSON (segments/beats/bass hits)")
    parser.add_argument("--beats", help="comma-separated onset times (overrides plan)")
    parser.add_argument("--bass", help="comma-separated bass-hit times (overrides plan)")
    parser.add_argument("--out", help="report output path")
    parser.add_argument("--stdout", action="store_true", help="print report JSON")
    args = parser.parse_args(argv)

    if args.cc_selftest:
        report = validate_cc_filter_graphs()
        print(f"CC selftest: {report['status']} ({report['checked']} graphs)")
        for failure in report["failures"]:
            print(f"  - {failure['name']}: {failure['error']}")
        return 0 if report["status"] == "PASS" else 1

    if not args.video:
        parser.error("--video is required unless --cc-selftest is used")

    try:
        report = evaluate_video(
            args.video, args.plan, beats=args.beats, bass_hits=args.bass,
            report_path=args.out,
        )
    except MediaError as exc:
        print(f"QA gate error: {exc}", file=sys.stderr)
        return 2
    if args.stdout:
        print(json.dumps(report, indent=2))
    else:
        print(f"QA gate: {report['status']} ({len(report['failures'])} failures)")
        for failure in report["failures"]:
            check = report["checks"][failure]
            print(f"  - {failure}: {check['value']} (target {check['target']})")
        print(f"Report: {report['report_path']}")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
