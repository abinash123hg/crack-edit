"""Tests for backend.core.time_ops (real FFmpeg runs, tiny fixtures)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from _fx import assert_graph_ok, make_clip

from backend.core import time_ops
from backend.core.filter_utils import FilterError


class TimeOpsTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.clip = make_clip(self.tmp / "in.mp4")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_time_reverse(self):
        graph = time_ops.time_reverse()
        self.assertIn("[0:v]", graph)
        self.assertIn("reverse", graph)
        self.assertIn("[vout]", graph)
        assert_graph_ok(self, graph, self.tmp / "reverse.mp4", inputs=[self.clip])
        with_audio = time_ops.time_reverse({"with_audio": True})
        self.assertIn("areverse", with_audio)
        self.assertIn("[aout]", with_audio)

    def test_freeze_frame(self):
        graph = time_ops.freeze_frame({"at_time": 0.2, "duration": 0.3})
        self.assertIn("trim=start=0:end=0.200", graph)
        self.assertIn("tpad=start_mode=clone:start_duration=0.300", graph)
        self.assertIn("concat=n=2", graph)
        assert_graph_ok(self, graph, self.tmp / "freeze.mp4", inputs=[self.clip])
        with self.assertRaises(FilterError):
            time_ops.freeze_frame({"at_time": 0})

    def test_ping_pong(self):
        graph = time_ops.ping_pong()
        self.assertIn("split=2", graph)
        self.assertIn("reverse", graph)
        self.assertIn("concat=n=2", graph)
        assert_graph_ok(self, graph, self.tmp / "pingpong.mp4", inputs=[self.clip])

    def test_hold_keyframe(self):
        graph = time_ops.hold_keyframe(
            {"times": [0.2, 0.4], "duration": 0.6, "hold": 0.2}
        )
        self.assertIn("split=3", graph)
        self.assertEqual(graph.count("tpad=start_mode=clone"), 2)
        self.assertIn("concat=n=3", graph)
        assert_graph_ok(self, graph, self.tmp / "hold.mp4", inputs=[self.clip])
        with self.assertRaises(FilterError):
            time_ops.hold_keyframe({"times": [], "duration": 0.6})

    def test_pixel_motion(self):
        graph = time_ops.pixel_motion({"target_fps": 24, "quality": "best"})
        self.assertIn("minterpolate=fps=24", graph)
        self.assertIn("vsbmc=1", graph)
        assert_graph_ok(self, graph, self.tmp / "pixel.mp4", inputs=[self.clip])
        with self.assertRaises(FilterError):
            time_ops.pixel_motion({"quality": "cinema"})

    def test_reverse_and_pingpong_pair_the_audio(self):
        reverse = time_ops.time_reverse({"with_audio": True, "duration": 0.6})
        self.assertIn("areverse", reverse)
        self.assertIn("atrim=start=0:end=0.600", reverse)
        self.assertIn("[aout]", reverse)
        ping_pong = time_ops.ping_pong({"with_audio": True})
        self.assertIn("asplit=2", ping_pong)
        self.assertIn("concat=n=2:v=0:a=1", ping_pong)

    def test_time_stretch(self):
        graph = time_ops.time_stretch({"factor": 2.0})
        self.assertIn("setpts=(PTS-STARTPTS)/2.000000", graph)
        assert_graph_ok(self, graph, self.tmp / "stretch.mp4", inputs=[self.clip])
        slowed = time_ops.time_stretch({"factor": 0.5, "reverse": True})
        self.assertIn("reverse", slowed)
        self.assertIn("/0.500000", slowed)
        with self.assertRaises(FilterError):
            time_ops.time_stretch({"factor": 50})


if __name__ == "__main__":
    unittest.main()
