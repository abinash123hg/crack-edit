"""Tests for backend.core.watermark_pro."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from _fx import assert_graph_ok, make_clip, make_png

from backend.core import watermark_pro
from backend.core.filter_utils import FilterError


class WatermarkProTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.clip = make_clip(self.tmp / "in.mp4")
        self.logo = make_png(self.tmp / "logo.png", width=64, height=64, color="gold")
        self.shine = make_png(self.tmp / "shine.png", width=60, height=456, color="white")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_corner_lock(self):
        graph = watermark_pro.corner_lock({"corner": "br", "margin": 12})
        self.assertIn("overlay=x=W-w-12:y=H-h-12", graph)
        assert_graph_ok(
            self, graph, self.tmp / "corner.mp4",
            inputs=[self.clip, self.logo],
            extra_input_args=[[], ["-loop", "1"]],
        )
        with self.assertRaises(FilterError):
            watermark_pro.corner_lock({"corner": "middle"})

    def test_opacity_and_fade_params(self):
        graph = watermark_pro.corner_lock(
            {"corner": "tl", "opacity": 0.42, "fade": 0.4}
        )
        self.assertIn("colorchannelmixer=aa=0.42", graph)
        self.assertIn("fade=t=in:st=0:d=0.40:alpha=1", graph)
        slide = watermark_pro.sliding_watermark(
            {"duration": 0.6, "opacity": 0.5, "fade": 0.2}
        )
        self.assertIn("colorchannelmixer=aa=0.50", slide)
        self.assertIn("fade=t=in:st=0:d=0.20:alpha=1", slide)

    def test_sliding_watermark(self):
        graph = watermark_pro.sliding_watermark(
            {"duration": 0.6, "from": [10, 10], "to": [100, 300]}
        )
        self.assertIn("overlay=x='10.0+(90.0)*t/0.600'", graph)
        assert_graph_ok(
            self, graph, self.tmp / "slide.mp4",
            inputs=[self.clip, self.logo],
            extra_input_args=[[], ["-loop", "1"]],
        )

    def test_pulsing_watermark(self):
        graph = watermark_pro.pulsing_watermark({"beats": [0.1, 0.3], "pulse": 0.1})
        self.assertIn("between(t,0.100,0.280)", graph)
        assert_graph_ok(
            self, graph, self.tmp / "pulse.mp4",
            inputs=[self.clip, self.logo],
            extra_input_args=[[], ["-loop", "1"]],
        )
        with self.assertRaises(FilterError):
            watermark_pro.pulsing_watermark({"beats": []})

    def test_logo_reveal(self):
        wipe = watermark_pro.logo_reveal({"method": "wipe"})
        assert_graph_ok(
            self, wipe, self.tmp / "wipe.mp4",
            inputs=[self.clip, self.logo],
            extra_input_args=[[], ["-loop", "1"]],
        )
        stroke = watermark_pro.logo_reveal({"method": "stroke"})
        self.assertIn("edgedetect=mode=wires", stroke)
        assert_graph_ok(
            self, stroke, self.tmp / "stroke.mp4",
            inputs=[self.clip, self.logo],
            extra_input_args=[[], ["-loop", "1"]],
        )

    def test_logo_shine(self):
        graph = watermark_pro.logo_shine({"shine_label": "2:v", "duration": 0.6})
        self.assertIn("overlay=x=", graph)
        assert_graph_ok(
            self, graph, self.tmp / "shine.mp4",
            inputs=[self.clip, self.logo, self.shine],
            extra_input_args=[[], ["-loop", "1"], ["-loop", "1"]],
        )


if __name__ == "__main__":
    unittest.main()
