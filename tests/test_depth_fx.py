"""Tests for backend.core.depth_fx."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from _fx import assert_graph_ok, make_clip, make_png

from backend.core import depth_fx
from backend.core.filter_utils import FilterError


class DepthFxTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.clip = make_clip(self.tmp / "in.mp4")
        self.bg = make_png(self.tmp / "bg.png", width=256, height=456, color="navy")
        self.fg = make_png(self.tmp / "fg.png", width=120, height=200, color="white")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_parallax_25d(self):
        graph = depth_fx.parallax_25d(
            {
                "duration": 0.6,
                "width": 256,
                "height": 456,
                "fps": 15,
                "bg_label": "0:v",
                "fg_label": "1:v",
            }
        )
        self.assertIn("zoompan=z=", graph)
        self.assertIn("eval=frame", graph)
        assert_graph_ok(
            self, graph, self.tmp / "parallax.mp4",
            inputs=[self.bg, self.fg],
            extra_input_args=[["-loop", "1"], ["-loop", "1"]],
        )

    def test_parallax_layers(self):
        graph = depth_fx.parallax_25d(
            {
                "duration": 0.6,
                "width": 256,
                "height": 456,
                "fps": 15,
                "layers": [
                    {"label": "1:v", "speed": 1.1},
                    {"label": "2:v", "speed": 1.25},
                ],
            }
        )
        self.assertIn("p_layer0", graph)
        self.assertIn("p_layer1", graph)
        assert_graph_ok(
            self, graph, self.tmp / "layers.mp4",
            inputs=[self.bg, self.fg, self.fg],
            extra_input_args=[["-loop", "1"], ["-loop", "1"], ["-loop", "1"]],
        )
        with self.assertRaises(FilterError):
            depth_fx.parallax_25d({"duration": 1.0, "layers": []})

    def test_dolly_zoom(self):
        graph = depth_fx.dolly_zoom(
            {"duration": 0.6, "width": 256, "height": 456, "fps": 15}
        )
        self.assertIn("zoompan=z='1+", graph)
        assert_graph_ok(self, graph, self.tmp / "dolly.mp4", inputs=[self.clip])
        out = depth_fx.dolly_zoom({"zoom_in": False, "duration": 0.6,
                                   "width": 256, "height": 456, "fps": 15})
        self.assertIn("zoompan=z='1.1200-", out)

    def test_rack_focus(self):
        graph = depth_fx.rack_focus(
            {"transition_at": 0.3, "duration": 0.6, "focus_a": 0, "focus_b": 8}
        )
        self.assertEqual(graph.count("concat=n=2"), 1)
        self.assertIn("gblur=sigma=8.00", graph)
        assert_graph_ok(self, graph, self.tmp / "rack.mp4", inputs=[self.clip])

    def test_depth_of_field(self):
        graph = depth_fx.depth_of_field({"aperture": 6, "radius": 0.5})
        self.assertIn("maskedmerge", graph)
        assert_graph_ok(self, graph, self.tmp / "dof.mp4", inputs=[self.clip])

    def test_warp_stabilize_two_passes(self):
        trf = self.tmp / "transforms.trf"
        spec = depth_fx.warp_stabilize({"transforms_path": trf, "smoothing": 10})
        self.assertIn("vidstabdetect=shakiness=5", spec["detect"])
        self.assertIn("transforms.trf", spec["detect"])
        assert_graph_ok(
            self, spec["detect"], self.tmp / "detect.mp4",
            inputs=[self.clip], map_label="stab_detect",
        )
        self.assertTrue(trf.exists() and trf.stat().st_size > 0)
        assert_graph_ok(
            self, spec["transform"], self.tmp / "stable.mp4", inputs=[self.clip]
        )
        with self.assertRaises(FilterError):
            depth_fx.warp_stabilize({})


if __name__ == "__main__":
    unittest.main()
