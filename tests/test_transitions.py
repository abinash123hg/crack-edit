"""Tests for backend.core.transitions (real FFmpeg runs, tiny fixtures)."""
from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

from _fx import assert_graph_ok, make_clip

from backend.core import transitions
from backend.core.filter_utils import FilterError


class TransitionTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.clip_a = make_clip(self.tmp / "a.mp4", color="red")
        self.clip_b = make_clip(self.tmp / "b.mp4", color="blue")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_whip_pan(self):
        graph = transitions.whip_pan({"offset": 0.35, "duration": 0.2})
        self.assertIn("xfade=transition=slideleft", graph)
        self.assertIn("tblend=all_mode=average", graph)
        assert_graph_ok(
            self, graph, self.tmp / "whip.mp4", inputs=[self.clip_a, self.clip_b]
        )
        with self.assertRaises(FilterError):
            transitions.whip_pan({"offset": 0.1, "duration": 0.2})

    def test_jump_cut(self):
        graph = transitions.jump_cut({"at_time": 0.2, "gap_frames": 2, "fps": 15})
        self.assertIn("select='not(between(n,3,4))'", graph)
        assert_graph_ok(self, graph, self.tmp / "jump.mp4", inputs=[self.clip_a])

    def test_flash_frame(self):
        graph = transitions.flash_frame(
            {"at_time": 0.3, "frames": 1, "fps": 15, "width": 256, "height": 456}
        )
        self.assertIn("color=c=white", graph)
        self.assertIn("concat=n=3", graph)
        assert_graph_ok(self, graph, self.tmp / "flash.mp4", inputs=[self.clip_a])

    def test_radial_wipe(self):
        graph = transitions.radial_wipe({"offset": 0.35, "duration": 0.25})
        self.assertIn("xfade=transition=circleopen", graph)
        assert_graph_ok(
            self, graph, self.tmp / "radial.mp4", inputs=[self.clip_a, self.clip_b]
        )
        close = transitions.radial_wipe(
            {"offset": 0.35, "duration": 0.25, "mode": "close"}
        )
        self.assertIn("circleclose", close)
        with self.assertRaises(FilterError):
            transitions.radial_wipe({"offset": 0.1, "duration": 0.25})

    def test_flash_frame_with_image(self):
        png = self.tmp / "flash.png"
        subprocess.run(
            ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
             "-f", "lavfi", "-i", "color=c=white:s=256x456:d=1",
             "-frames:v", "1", str(png)],
            check=True,
        )
        graph = transitions.flash_frame(
            {"at_time": 0.3, "frames": 1, "fps": 15, "width": 256,
             "height": 456, "image_label": "1:v"}
        )
        self.assertIn("[1:v]scale=256:456", graph)
        assert_graph_ok(
            self, graph, self.tmp / "flashimg.mp4",
            inputs=[self.clip_a, png],
            extra_input_args=[[], ["-loop", "1"]],
        )

    def test_zoom_punch(self):
        graph = transitions.zoom_punch(
            {"at_time": 0.2, "scale_to": 1.2, "width": 256, "height": 456}
        )
        self.assertIn("eval=frame", graph)
        self.assertIn("crop=256:456", graph)
        assert_graph_ok(self, graph, self.tmp / "punch.mp4", inputs=[self.clip_a])

    def test_shake(self):
        graph = transitions.shake(
            {"at_time": 0.1, "amplitude": 8, "width": 256, "height": 456}
        )
        self.assertIn("sin(2*PI*30.000*t)", graph)
        assert_graph_ok(self, graph, self.tmp / "shake.mp4", inputs=[self.clip_a])

    def test_j_cut_and_l_cut_specs(self):
        j_cut = transitions.j_cut({"duration_a": 0.4, "overlap_ms": 200})
        self.assertIn("concat=n=2", j_cut["video"])
        self.assertIn("adelay=200|200", j_cut["audio"])
        self.assertAlmostEqual(j_cut["overlap"], 0.2)
        assert_graph_ok(
            self, j_cut["video"], self.tmp / "jcut.mp4",
            inputs=[self.clip_a, self.clip_b],
        )
        l_cut = transitions.l_cut(
            {"duration_a": 0.4, "duration_b": 0.4, "overlap_ms": 200}
        )
        self.assertIn("atrim=start=0:end=0.600", l_cut["audio"])
        self.assertIn("adelay=400|400", l_cut["audio"])
        with self.assertRaises(FilterError):
            transitions.l_cut({"duration_a": 0.4, "duration_b": 0.1, "overlap_ms": 900})


if __name__ == "__main__":
    unittest.main()
