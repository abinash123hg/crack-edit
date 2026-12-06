"""Tests for the layer stack: adjustment ranges, blend modes, track mattes."""
from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from backend.core import composite, render
from backend.core.layers import (
    BLEND_MODES,
    adjustment_layer_range,
    build_layer_stack,
    clean_layers,
)
from backend.core.planner import validate_edit_plan


def _png(path: Path, size=(160, 284), color=(255, 60, 60, 120)):
    from PIL import Image

    Image.new("RGBA", size, color).save(path)
    return path


class AdjustmentRangeTests(unittest.TestCase):
    def test_range_splits_the_timeline(self):
        graph = adjustment_layer_range(
            effect="eq=contrast=1.2", duration=6.0, start=1.0, end=4.0
        )
        self.assertIn("split=3", graph)
        self.assertIn("trim=start=1.000:end=4.000", graph)
        self.assertIn("concat=n=3", graph)
        # The effect sits only on the middle slice.
        middle = graph.split(";")[2]
        self.assertIn("eq=contrast=1.2", middle)
        self.assertIn("[adj_mid]", middle)

    def test_full_length_effect_stays_simple(self):
        graph = adjustment_layer_range(effect="eq=contrast=1.1", duration=4.0)
        self.assertNotIn("split=", graph)
        self.assertIn("[vout]", graph)

    def test_bad_effect_is_rejected(self):
        with self.assertRaises(Exception):
            adjustment_layer_range(effect="eq=1;[bad]", duration=2.0)
        with self.assertRaises(Exception):
            adjustment_layer_range(effect="eq=1", duration=2.0, start=3.0, end=2.0)

    def test_composite_adjustment_layer_accepts_range(self):
        graph = composite.adjustment_layer(
            {"effect": "eq=contrast=1.15", "duration": 5.0, "start": 1.0, "end": 3.0}
        )
        self.assertIn("trim=start=1.000:end=3.000", graph)

    def test_range_graph_compiles(self):
        if not shutil.which("ffmpeg"):
            self.skipTest("ffmpeg is required")
        graph = adjustment_layer_range(
            effect="eq=contrast=1.2,curves=master='0/0 0.5/0.55 1/1'",
            duration=3.0,
            start=1.0,
            end=2.0,
        )
        proc = subprocess.run(
            [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-f", "lavfi", "-i", "testsrc2=s=160x284:r=12:d=3",
                "-filter_complex", graph, "-map", "[vout]",
                "-frames:v", "4", "-f", "null", "-",
            ],
            capture_output=True, text=True, timeout=180,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr[-400:])


class LayerStackTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="layers-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_clean_layers_filters_and_clamps(self):
        cleaned = clean_layers(
            [
                {"asset": "logo.png", "mode": "screen", "opacity": 2, "start": -1},
                {"asset": "", "mode": "screen"},
                {"asset": "b.png", "mode": "nonsense", "matte": "m.png"},
            ]
        )
        self.assertEqual(len(cleaned), 2)
        self.assertEqual(cleaned[0]["opacity"], 1.0)
        self.assertNotIn("start", cleaned[0])  # negative start dropped
        self.assertEqual(cleaned[1]["mode"], "normal")
        self.assertEqual(cleaned[1]["matte"], "m.png")

    def test_blend_mode_catalogue_is_ffmpeg_modes(self):
        self.assertIn("screen", BLEND_MODES)
        self.assertIn("softlight", BLEND_MODES)

    def test_stack_builds_blend_and_overlay(self):
        logo = _png(self.tmp / "logo.png")
        layers = [
            {"asset": str(logo), "mode": "screen", "opacity": 0.7},
            {"asset": str(logo), "mode": "normal", "opacity": 0.5, "start": 1.0},
        ]
        graph, inputs, info = build_layer_stack(
            layers, width=160, height=284, fps=12, duration=2.0,
            resolve=lambda value: Path(value) if value and Path(value).exists() else None,
        )
        self.assertEqual(len(info["applied"]), 2)
        self.assertEqual(len(inputs), 2)
        self.assertIn("blend=all_mode=screen", graph)
        self.assertIn("overlay=", graph)
        self.assertIn("enable='between(t,1.000,2.000)'", graph)

    def test_track_matte_uses_alphamerge(self):
        logo = _png(self.tmp / "logo.png")
        matte = _png(self.tmp / "matte.png", color=(255, 255, 255, 255))
        graph, inputs, info = build_layer_stack(
            [{"asset": str(logo), "matte": str(matte), "matte_mode": "luma"}],
            width=160, height=284, fps=12, duration=2.0,
            resolve=lambda value: Path(value) if value and Path(value).exists() else None,
        )
        self.assertIn("alphamerge", graph)
        self.assertIn("lutyuv=", graph)
        self.assertEqual(len(inputs), 2)
        self.assertTrue(info["applied"][0]["matte"])

    def test_unresolved_asset_is_skipped_not_fatal(self):
        graph, inputs, info = build_layer_stack(
            [{"asset": "../../etc/passwd", "mode": "screen"}],
            width=160, height=284, fps=12, duration=2.0,
            resolve=lambda value: None,
        )
        self.assertEqual(graph, "")
        self.assertEqual(inputs, [])
        self.assertTrue(info["skipped"])

    def test_stack_graph_compiles(self):
        if not shutil.which("ffmpeg"):
            self.skipTest("ffmpeg is required")
        logo = _png(self.tmp / "logo.png")
        graph, inputs, info = build_layer_stack(
            [{"asset": str(logo), "mode": "screen", "opacity": 0.6}],
            width=160, height=284, fps=12, duration=2.0,
            resolve=lambda value: Path(value) if value and Path(value).exists() else None,
            in_label="0:v", out_label="vout",
        )
        self.assertTrue(info["applied"])
        flat = [part for group in inputs for part in group]
        proc = subprocess.run(
            [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-f", "lavfi", "-i", "testsrc2=s=160x284:r=12:d=2",
                *flat,
                "-filter_complex", graph, "-map", "[vout]",
                "-frames:v", "3", "-f", "null", "-",
            ],
            capture_output=True, text=True, timeout=180,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr[-500:])

    def test_planner_keeps_valid_layers_only(self):
        plan = {
            "duration": 1.0,
            "segments": [{"start": 0.0, "end": 1.0}],
            "transition": "cut",
            "effects": [],
            "layers": [
                {"asset": "overlay.png", "mode": "screen"},
                {"mode": "screen"},
            ],
        }
        checked = validate_edit_plan(plan, 1.0)
        self.assertEqual(len(checked["layers"]), 1)
        self.assertEqual(checked["layers"][0]["asset"], "overlay.png")

    def test_render_layer_stage_uses_safe_asset(self):
        job = self.tmp / "job"
        job.mkdir(exist_ok=True)
        logo = _png(job / "logo.png")
        plan = {"layers": [{"asset": str(logo), "mode": "screen"}]}
        graph, inputs, info = render._build_layer_stage(
            plan, width=160, height=284, fps=12, duration=2.0,
            workdir=self.tmp / "job", in_label="0:v", out_label="stage_layers",
            input_index=1,
        )
        self.assertTrue(info["applied"])
        self.assertIn("blend=all_mode=screen", graph)


if __name__ == "__main__":
    unittest.main()
