"""Tests for backend.core.text_fx."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from _fx import assert_graph_ok, make_clip

from backend.core import text_fx
from backend.core.filter_utils import FilterError


class TextFxTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.clip = make_clip(self.tmp / "in.mp4")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_kinetic_text(self):
        graph = text_fx.kinetic_text(
            {"text": "CRACK EDIT", "beats": [0.0, 0.2, 0.4], "duration": 0.6,
             "fontsize": 32}
        )
        self.assertEqual(graph.count("drawtext="), 2)
        self.assertIn("enable='between(t,", graph)
        assert_graph_ok(self, graph, self.tmp / "kinetic.mp4", inputs=[self.clip])
        with self.assertRaises(FilterError):
            text_fx.kinetic_text({"text": "X", "style": "bounce"})

    def test_font_path_param_is_honoured(self):
        from backend.core.filter_utils import font_path

        chosen = font_path()
        if chosen == "Sans":
            self.skipTest("no system font available for drawtext")
        graph = text_fx.kinetic_text(
            {"text": "FONT", "fontsize": 24, "font_path": chosen}
        )
        name = Path(chosen).name.replace("\\", "/")
        self.assertIn(name, graph)

    def test_text_on_circle(self):
        graph = text_fx.text_on_circle(
            {"text": "CIRCLE", "radius": 90, "fontsize": 20}
        )
        self.assertIn("cos(", graph)
        self.assertIn("sin(", graph)
        assert_graph_ok(self, graph, self.tmp / "circle.mp4", inputs=[self.clip])

    def test_lower_third(self):
        graph = text_fx.lower_third(
            {"name": "ABINASH", "title": "EDITOR", "duration": 0.6, "fontsize": 24}
        )
        self.assertIn("drawbox=", graph)
        self.assertEqual(graph.count("drawtext="), 2)
        assert_graph_ok(self, graph, self.tmp / "lowerthird.mp4", inputs=[self.clip])

    def test_caption_sync(self):
        graph = text_fx.caption_sync(
            {"text_lines": ["HELLO WORLD", "SECOND LINE"],
             "word_times": [0.0, 0.15, 0.3, 0.45],
             "fontsize": 24, "duration": 0.6}
        )
        self.assertIn("drawtext=", graph)
        self.assertIn("drawbox=", graph)
        assert_graph_ok(self, graph, self.tmp / "captions.mp4", inputs=[self.clip])

    def test_per_char_reveal(self):
        graph = text_fx.per_char_reveal(
            {"text": "CRACK", "stagger": 0.05, "fontsize": 24}
        )
        self.assertEqual(graph.count("drawtext="), 5)
        assert_graph_ok(self, graph, self.tmp / "chars.mp4", inputs=[self.clip])

    def test_scramble_text_frames(self):
        spec = text_fx.scramble_text(
            {"text": "CRACK", "duration": 0.5, "fps": 10, "width": 128,
             "height": 228, "fontsize": 20, "workdir": self.tmp}
        )
        frames = sorted(Path(spec["frames_dir"]).glob("*.png"))
        self.assertEqual(len(frames), spec["count"])
        self.assertIn("overlay=", spec["graph"])
        assert_graph_ok(
            self, spec["graph"], self.tmp / "scramble.mp4",
            inputs=[self.clip, Path(spec["frames_dir"]) / "%04d.png"],
            extra_input_args=[[], ["-framerate", str(spec["fps"])]],
        )
        with self.assertRaises(FilterError):
            text_fx.scramble_text({"text": "X"})


if __name__ == "__main__":
    unittest.main()
