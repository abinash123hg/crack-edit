"""Tests for backend.core.composite."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from _fx import assert_graph_ok, make_clip, make_png

from backend.core import composite
from backend.core.filter_utils import FilterError


class CompositeTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.green = make_clip(self.tmp / "green.mp4", color="green")
        self.other = make_clip(self.tmp / "other.mp4", color="blue")
        self.matte = make_png(self.tmp / "matte.png", width=256, height=456, color="white")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_chroma_key(self):
        graph = composite.chroma_key({"color": "green", "similarity": 0.2})
        self.assertIn("chromakey=color=0x00FF00", graph)
        self.assertIn("format=yuva420p", graph)
        assert_graph_ok(self, graph, self.tmp / "chroma.mp4", inputs=[self.green])
        with self.assertRaises(FilterError):
            composite.luma_key({"mode": "pink"})

    def test_luma_key(self):
        graph = composite.luma_key({"mode": "white", "threshold": 0.2})
        self.assertIn("lumakey=threshold=0.200", graph)
        assert_graph_ok(self, graph, self.tmp / "luma.mp4", inputs=[self.green])

    def test_track_matte(self):
        graph = composite.track_matte({"mode": "alpha"})
        self.assertIn("alphamerge", graph)
        self.assertIn("scale2ref", graph)
        assert_graph_ok(
            self, graph, self.tmp / "matte.mp4",
            inputs=[self.green, self.matte],
            extra_input_args=[[], ["-loop", "1"]],
        )

    def test_luma_matte(self):
        graph = composite.luma_matte({"threshold": 100, "feather": 2})
        self.assertIn("lutyuv=y='if(gt(val,100),255,0)'", graph)
        self.assertIn("gblur=sigma=2.00", graph)
        assert_graph_ok(self, graph, self.tmp / "luma_matte.mp4", inputs=[self.green])

    def test_inpaint_patch_and_mask_morphology(self):
        try:
            import cv2  # noqa: F401
        except ImportError:
            self.skipTest("OpenCV is not installed")
        patch = composite.build_inpaint_patch(
            self.green, (20, 20, 60, 40), self.tmp / "patch.png"
        )
        self.assertTrue(patch.exists() and patch.stat().st_size > 0)
        graph = composite.content_aware_fill(
            {"x": 20, "y": 20, "width": 60, "height": 40,
             "method": "inpaint", "patch_label": "1:v"}
        )
        self.assertIn("overlay=x=20:y=20", graph)
        assert_graph_ok(
            self, graph, self.tmp / "inpainted.mp4",
            inputs=[self.green, patch],
            extra_input_args=[[], ["-loop", "1"]],
        )
        grown = composite.expand_mask_png(self.matte, self.tmp / "grown.png", 3)
        shrunk = composite.expand_mask_png(self.matte, self.tmp / "shrunk.png", -3)
        self.assertTrue(grown.exists() and shrunk.exists())
        with self.assertRaises(FilterError):
            composite.content_aware_fill({"method": "inpaint"})

    def test_blend_mode(self):
        graph = composite.blend_mode({"mode": "screen", "opacity": 0.7})
        self.assertIn("blend=all_mode=screen:all_opacity=0.700", graph)
        assert_graph_ok(
            self, graph, self.tmp / "blend.mp4", inputs=[self.other, self.green]
        )
        with self.assertRaises(FilterError):
            composite.blend_mode({"mode": "sparkle"})

    def test_adjustment_layer(self):
        graph = composite.adjustment_layer({"effect": "eq=contrast=1.1"})
        self.assertIn("eq=contrast=1.1", graph)
        assert_graph_ok(self, graph, self.tmp / "adjust.mp4", inputs=[self.green])
        with_top = composite.adjustment_layer(
            {"effect": "eq=brightness=0.05", "top_label": "1:v"}
        )
        self.assertIn("overlay=x=0:y=0", with_top)
        with self.assertRaises(FilterError):
            composite.adjustment_layer({"effect": "eq=contrast=1;[bad]"})

    def test_content_aware_fill(self):
        graph = composite.content_aware_fill(
            {"x": 20, "y": 20, "width": 60, "height": 40}
        )
        self.assertIn("delogo=x=20:y=20:w=60:h=40", graph)
        assert_graph_ok(self, graph, self.tmp / "delogo.mp4", inputs=[self.green])

    def test_mask_feather_and_expansion(self):
        feather = composite.mask_feather({"amount": 5})
        self.assertIn("gblur=sigma=5.00", feather)
        assert_graph_ok(self, feather, self.tmp / "feather.mp4", inputs=[self.matte])
        grow = composite.mask_expansion({"pixels": 4})
        self.assertIn("boxblur=", grow)
        assert_graph_ok(self, grow, self.tmp / "grow.mp4", inputs=[self.matte])
        shrink = composite.mask_expansion({"pixels": -4})
        self.assertIn("lutyuv=y=", shrink)


if __name__ == "__main__":
    unittest.main()
