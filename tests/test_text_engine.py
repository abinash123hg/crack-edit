"""Tests for the Pillow text plate engine and its render wiring."""
from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from backend.core import render
from backend.core.text_engine import (
    STYLES,
    TEXT_STYLES,
    TextEngineError,
    list_text_styles,
    plan_text_engine,
    render_text_frames,
)


class TextEngineRenderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="texteng-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_every_style_renders_real_alpha_frames(self):
        self.assertEqual(len(TEXT_STYLES), 11)
        self.assertEqual({item["id"] for item in list_text_styles()}, set(STYLES))
        for style in TEXT_STYLES:
            with self.subTest(style=style):
                info = render_text_frames(
                    text="OWN THE MOMENT",
                    style=style,
                    width=320,
                    height=568,
                    fps=12,
                    duration=1.0,
                    workdir=self.tmp / style,
                    beats=[0.1, 0.4, 0.7],
                )
                frames = sorted(Path(info["frames_dir"]).glob("*.png"))
                self.assertEqual(len(frames), info["count"])
                self.assertGreater(info["count"], 2)
                from PIL import Image

                frame = Image.open(frames[len(frames) // 2])
                self.assertEqual(frame.mode, "RGBA")
                alpha = frame.split()[3]
                self.assertIsNotNone(alpha.getbbox(), f"{style}: plate is empty")

    def test_frames_differ_over_time(self):
        info = render_text_frames(
            text="IMPACT", style="impact", width=320, height=568,
            fps=15, duration=1.2, workdir=self.tmp / "motion",
        )
        frames = sorted(Path(info["frames_dir"]).glob("*.png"))
        first = frames[1].read_bytes()
        middle = frames[len(frames) // 2].read_bytes()
        self.assertNotEqual(first, middle, "animation produced identical plates")

    def test_empty_text_is_rejected_cleanly(self):
        with self.assertRaises(TextEngineError):
            render_text_frames(text="   ", width=320, height=568, workdir=self.tmp)


class TextEngineDecisionTests(unittest.TestCase):
    def test_profile_decides_engine(self):
        self.assertEqual(plan_text_engine({"mode": "student"}, "auto")["engine"], "drawtext")
        self.assertEqual(plan_text_engine({"mode": "ultra_low"}, "auto")["engine"], "drawtext")
        self.assertEqual(plan_text_engine({"mode": "gaming"}, "auto")["engine"], "pillow")
        self.assertEqual(plan_text_engine({"mode": "student"}, "pillow")["engine"], "pillow")
        self.assertEqual(plan_text_engine({"mode": "gaming"}, "drawtext")["engine"], "drawtext")

    def test_stage_builds_overlay_graph_and_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = {
                "video_text": "OWN THE MOMENT",
                "text_style": "gold_luxe",
                "beat_times": [0.2, 0.6, 1.0],
                "sync_text_to_beats": True,
            }
            graph, inputs, info = render._build_text_stage(
                plan, width=320, height=568, duration=3.0, fps=15,
                workdir=Path(tmp), in_label="0:v", out_label="stage_text",
                input_index=1, profile={"mode": "gaming"},
            )
            self.assertEqual(info["engine"], "pillow")
            self.assertIn("overlay=", graph)
            self.assertIn("tpad=stop_mode=clone", graph)
            self.assertEqual(len(inputs), 1)
            self.assertTrue(inputs[0][-1].endswith("%04d.png"))

    def test_stage_falls_back_to_drawtext_for_student(self):
        plan = {"video_text": "STUDENT TEXT", "text_template": "royal_gold"}
        graph, inputs, info = render._build_text_stage(
            plan, width=1080, height=1920, duration=3.0, fps=30,
            workdir=Path(tempfile.gettempdir()), in_label="0:v",
            out_label="stage_text", input_index=1, profile={"mode": "student"},
        )
        self.assertEqual(info["engine"], "drawtext")
        self.assertTrue(info["fallback_text"])
        self.assertEqual(inputs, [])
        self.assertIn("drawtext=", graph)

    def test_plate_graph_compiles_and_composites(self):
        if not shutil.which("ffmpeg"):
            self.skipTest("ffmpeg is required")
        with tempfile.TemporaryDirectory() as tmp:
            plan = {"video_text": "OWN THE MOMENT", "text_style": "neon_tube"}
            graph, inputs, info = render._build_text_stage(
                plan, width=320, height=568, duration=2.0, fps=12,
                workdir=Path(tmp), in_label="0:v", out_label="vout",
                input_index=1, profile={"mode": "gaming"},
            )
            self.assertEqual(info["engine"], "pillow")
            out = Path(tmp) / "out.mp4"
            cmd = [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-f", "lavfi", "-i", "color=c=0x203040:s=320x568:r=12:d=2",
                *inputs[0],
                "-filter_complex", graph,
                "-map", "[vout]", "-t", "2", "-frames:v", "6",
                "-c:v", "libx264", "-preset", "ultrafast", str(out),
            ]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
            self.assertEqual(proc.returncode, 0, proc.stderr[-600:])
            self.assertGreater(out.stat().st_size, 0)


if __name__ == "__main__":
    unittest.main()
