"""Long-video pipeline: auto-split, strong beats, beat-locked timeline.

Covers the new branch added on top of the existing multi-clip flow:

* ``plan_long_video_shots`` turns one long upload into 8–9 short windows;
* ``select_cut_points`` picks strong (kick/drop) beats ~1.5–2.5 s apart;
* ``build_plan(cut_points=…, beat_locked=True)`` cuts exactly on them;
* ``build_source`` trims with ``-an`` so the original audio is dropped;
* ``/api/analyze`` honours the ``long_video_mode`` flag.
"""
from __future__ import annotations

import asyncio
import math
import shutil
import struct
import subprocess
import sys
import unittest
import wave
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from backend.core.audio import analyze_beats, select_cut_points  # noqa: E402
from backend.core.planner import build_plan  # noqa: E402
from backend.core.visual_analysis import plan_long_video_shots  # noqa: E402


def _make_video(path: Path, *, seconds: float = 20.0, w: int = 200, h: int = 354,
                fps: int = 10) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", f"testsrc2=size={w}x{h}:rate={fps}:duration={seconds}",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
        "-an", str(path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if proc.returncode != 0 or not path.exists():
        raise AssertionError(f"fixture video failed: {proc.stderr[-600:]}")
    return path


def _make_click_track(path: Path, *, seconds: float = 8.0, bpm: float = 120.0,
                      sr: int = 22050, drop_at: float = 4.0) -> Path:
    """Write a steady kick track (with one loud drop) for the beat analyser."""
    step = 60.0 / bpm
    frames = int(seconds * sr)
    data = [0.0] * frames
    click = int(0.09 * sr)
    t = 0.0
    while t < seconds:
        start = int(t * sr)
        amp = 0.95 if abs(t - drop_at) < 1e-6 else 0.55
        for i in range(click):
            if start + i < frames:
                env = math.exp(-30.0 * i / sr)
                data[start + i] += amp * env * math.sin(2.0 * math.pi * 55.0 * i / sr)
        t += step
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sr)
        handle.writeframes(b"".join(
            struct.pack("<h", int(max(-1.0, min(1.0, value)) * 32000)) for value in data
        ))
    return path


def _has_audio(path: Path) -> bool:
    proc = subprocess.run(
        [
            "ffprobe", "-v", "error", "-select_streams", "a",
            "-show_entries", "stream=index", "-of", "csv=p=0", str(path),
        ],
        capture_output=True, text=True, timeout=60,
    )
    return bool(proc.stdout.strip())


class LongVideoPipelineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
            raise unittest.SkipTest("ffmpeg/ffprobe are required")
        cls.tmp = _ROOT / "tmp" / "long-video-test"
        cls.tmp.mkdir(parents=True, exist_ok=True)
        cls.video = _make_video(cls.tmp / "long.mp4", seconds=20.0)
        cls.music = _make_click_track(cls.tmp / "click.wav", seconds=8.0)

    # ---- Step 3/4: strong beats ------------------------------------------
    def test_select_cut_points_spacing_drop_and_total(self):
        beats = [round(i * 0.5, 3) for i in range(1, 60)]  # 120 BPM grid
        points = select_cut_points(beats, beats, duration=30.0, drop_times=[6.0])
        self.assertLessEqual(len(points), 9)
        self.assertGreaterEqual(len(points), 7)
        self.assertLessEqual(points[0], 1.5 + 1e-6)                 # retention deadline
        for start, end in zip([0.0] + points, points):
            gap = end - start
            # A drop may shorten its lead-in shot for the punch; all other
            # shots stay in the 1.3–2.5 s band.
            near_drop = abs(end - 6.0) <= 0.1 or abs(start - 6.0) <= 0.1
            self.assertGreaterEqual(gap, 0.9 if near_drop else 1.3)
            self.assertLessEqual(gap, 2.5)
        self.assertAlmostEqual(points[-1], 15.0, delta=1.6)          # ~15 s timeline
        self.assertTrue(any(abs(p - 6.0) <= 0.1 for p in points))     # lands on the drop

    def test_select_cut_points_uniform_when_no_beats(self):
        points = select_cut_points([], [], duration=15.0)
        self.assertEqual(len(points), 9)
        self.assertAlmostEqual(points[0], 1.3, delta=0.05)
        self.assertAlmostEqual(points[-1], 15.0, delta=0.6)

    def test_analyze_beats_exposes_drops_and_strong_grid(self):
        info = analyze_beats(self.music, 8.0)
        for key in ("beats", "bass_hits", "bpm", "confidence", "drops",
                    "quantized", "strong_beats", "grid"):
            self.assertIn(key, info)
        self.assertIsInstance(info["drops"], list)
        self.assertIsInstance(info["quantized"], list)
        self.assertIsInstance(info["strong_beats"], list)
        self.assertGreaterEqual(info["confidence"], 0.0)
        self.assertLessEqual(info["confidence"], 1.0)
        self.assertGreaterEqual(len(info["bass_hits"]), 2)
        self.assertGreaterEqual(len(info["beats"]), 2)

    # ---- Step 4: beat-locked planner -------------------------------------
    def test_build_plan_uses_locked_cut_points(self):
        beats = [round(i * 0.5, 3) for i in range(1, 60)]
        points = select_cut_points(beats, beats, duration=30.0, drop_times=[6.0])
        cuts = points[:-1]
        plan = build_plan(
            15.0, "velocity edit", beats, bass_hits=beats,
            cut_points=cuts, beat_locked=True, drop_time=6.0,
        )
        starts = [seg["start"] for seg in plan["segments"]]
        self.assertTrue(plan["beat_locked"])
        for cut in cuts:
            self.assertTrue(any(abs(start - cut) <= 0.05 for start in starts), cut)
        self.assertLessEqual(plan["first_cut"], 1.5)
        self.assertLessEqual(plan["longest_shot"], 2.5)
        self.assertTrue(plan["retention"]["passed"])

    # ---- Step 1: long-video splitter -------------------------------------
    def test_plan_long_video_shots_non_overlapping(self):
        beats = [round(i * 0.5, 3) for i in range(1, 60)]
        cut_points = select_cut_points(beats, beats, duration=30.0, max_points=9)
        plan = plan_long_video_shots(
            self.video, style="velocity_punch", beat_cuts=cut_points,
        )
        shots = plan["shots"]
        self.assertTrue(plan["long_video"])
        self.assertEqual(len(shots), len(cut_points))
        self.assertAlmostEqual(plan["total"], cut_points[-1], delta=0.35)
        ordered = sorted(shots, key=lambda s: s["start"])
        for shot in shots:
            self.assertGreaterEqual(shot["start"], 0.0)
            self.assertLessEqual(shot["end"], plan["source_duration"] + 1e-6)
        for a, b in zip(ordered, ordered[1:]):
            self.assertLessEqual(a["end"], b["start"] + 1e-6)  # non-overlapping
        self.assertEqual(len(plan["timeline_cuts"]), len(shots))
        for cut in plan["timeline_cuts"]:
            self.assertGreater(cut, 0.0)

    # ---- Step 1 + 2: build_source split and mute -------------------------
    def _build_source(self, *, long_video_mode: str):
        from starlette.datastructures import UploadFile

        from backend.app import build_source

        beats = [round(i * 0.5, 3) for i in range(1, 60)]
        cut_points = select_cut_points(beats, beats, duration=30.0, max_points=9)

        async def run():
            handle = open(self.video, "rb")
            try:
                upload = UploadFile(file=handle, filename=self.video.name)
                folder = self.tmp / f"job-{long_video_mode}"
                folder.mkdir(parents=True, exist_ok=True)
                return await build_source(
                    upload, None, folder,
                    long_video_mode=long_video_mode,
                    beat_cuts=cut_points,
                )
            finally:
                handle.close()

        return asyncio.run(run())

    def test_build_source_splits_long_video_and_mutes_audio(self):
        source, duration, selection = self._build_source(long_video_mode="on")
        self.assertTrue(selection.get("long_video"))
        self.assertTrue(selection.get("enabled"))
        self.assertEqual(len(selection.get("shots")), 9)
        self.assertAlmostEqual(duration, 15.0, delta=0.6)   # tight ~15 s timeline
        self.assertLess(duration, 20.0)                     # not the whole upload
        self.assertEqual(len(selection.get("timeline_cuts")), 9)
        self.assertFalse(_has_audio(source))                # original audio removed

    def test_build_source_long_video_off_keeps_single_source(self):
        source, duration, selection = self._build_source(long_video_mode="off")
        self.assertFalse(selection.get("long_video"))
        self.assertGreater(duration, 18.0)                  # the full 20 s upload

    # ---- API wiring ------------------------------------------------------
    def test_api_analyze_honours_long_video_mode(self):
        from fastapi.testclient import TestClient

        from backend.app import app

        with TestClient(app) as client:
            with open(self.video, "rb") as handle:
                response = client.post(
                    "/api/analyze",
                    files={"video": (self.video.name, handle, "video/mp4")},
                    data={
                        "prompt": "velocity edit",
                        "long_video_mode": "on",
                        "smart_shot_selection": "true",
                    },
                )
        self.assertEqual(response.status_code, 200, response.text[:400])
        payload = response.json()
        self.assertTrue(payload["shot_selection"]["long_video"])
        self.assertTrue(payload["plan"]["beat_locked"])
        self.assertGreaterEqual(len(payload["shot_selection"]["shots"]), 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
