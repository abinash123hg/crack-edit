"""Tests for backend.core.vfx (real FFmpeg runs, tiny fixtures)."""
from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

from _fx import assert_graph_ok, make_clip, make_png

from backend.core import vfx
from backend.core.filter_utils import FilterError


class VfxTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.clip = make_clip(self.tmp / "in.mp4")
        self.clip_b = make_clip(self.tmp / "b.mp4", color="blue")
        self.png = make_png(self.tmp / "flare.png", width=64, height=64)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_glow(self):
        graph = vfx.glow({"intensity": 0.6})
        self.assertIn("blend=all_mode=screen:all_opacity=0.600", graph)
        assert_graph_ok(self, graph, self.tmp / "glow.mp4", inputs=[self.clip])

    def test_glow_preserves_hue(self):
        """Regression: screening yuv420p chroma turned green footage magenta."""
        from PIL import Image
        from _fx import make_clip

        green = make_clip(self.tmp / "green.mp4", color="green")
        graph = vfx.glow({"intensity": 0.6, "sigma": 8})
        frame = self.tmp / "glow-green.png"
        cmd = [
            "ffmpeg", "-y", "-v", "error", "-i", str(green),
            "-filter_complex", graph, "-map", "[vout]",
            "-frames:v", "1", str(frame),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        self.assertEqual(proc.returncode, 0, proc.stderr[-800:])
        pixels = Image.open(frame).convert("RGB").resize((32, 32)).getdata()
        red = sum(p[0] for p in pixels) / len(pixels)
        green_mean = sum(p[1] for p in pixels) / len(pixels)
        blue = sum(p[2] for p in pixels) / len(pixels)
        self.assertGreater(green_mean, red + 20, (red, green_mean, blue))
        self.assertGreater(green_mean, blue + 20, (red, green_mean, blue))

    def test_motion_blur(self):
        # A 180 degree shutter is half a frame of exposure. At 4x sub-frame
        # sampling that is an even mix of two samples, not the old 1:0.35 ghost
        # over five whole frames (which was a ~900 degree shutter).
        graph = vfx.motion_blur({"shutter_angle": 180})
        self.assertIn("minterpolate=fps=120", graph)
        self.assertIn("tmix=frames=2", graph)
        self.assertIn("0.5000 0.5000", graph)
        assert_graph_ok(self, graph, self.tmp / "blur.mp4", inputs=[self.clip])

    def test_motion_blur_directional_and_legacy(self):
        directional = vfx.motion_blur({"mode": "directional", "angle": 20, "radius": 12})
        self.assertIn("dblur=", directional)
        legacy = vfx.motion_blur({"frames": 3})
        self.assertIn("tmix=frames=3", legacy)
        self.assertIn("0.3333", legacy)

    def test_echo_trail(self):
        graph = vfx.echo_trail({"fade": 0.6, "frames": 3})
        self.assertIn("lagfun=decay=0.600", graph)
        assert_graph_ok(self, graph, self.tmp / "echo.mp4", inputs=[self.clip])

    def test_freeze_mb(self):
        graph = vfx.freeze_mb({"direction": "right", "amount": 10, "opacity": 0.5})
        self.assertIn("all_opacity=0.500", graph)
        self.assertIn("crop=iw-10:ih:0:0", graph)
        assert_graph_ok(self, graph, self.tmp / "freezemb.mp4", inputs=[self.clip])
        with self.assertRaises(FilterError):
            vfx.freeze_mb({"direction": "sideways"})

    def test_ripple_and_turbulence(self):
        ripple = vfx.ripple({"strength": 6, "radius": 120})
        self.assertIn("geq=lum=", ripple)
        assert_graph_ok(self, ripple, self.tmp / "ripple.mp4", inputs=[self.clip])
        turb = vfx.turbulent_displace({"scale": 12, "speed": 1})
        self.assertIn("geq=lum=", turb)
        assert_graph_ok(self, turb, self.tmp / "turb.mp4", inputs=[self.clip])

    def test_blinds_scanlines_and_grain(self):
        blinds = vfx.venetian_blinds({"slats": 8, "opacity": 0.3})
        self.assertIn("drawgrid=w=0:h=", blinds)
        assert_graph_ok(self, blinds, self.tmp / "blinds.mp4", inputs=[self.clip])
        scan = vfx.scanlines({"spacing": 4, "opacity": 0.12})
        assert_graph_ok(self, scan, self.tmp / "scan.mp4", inputs=[self.clip])
        grain = vfx.grain({"amount": 12})
        self.assertIn("noise=alls=12.0:allf=t+u", grain)
        assert_graph_ok(self, grain, self.tmp / "grain.mp4", inputs=[self.clip])

    def test_chromatic_and_vignette(self):
        ca = vfx.chromatic_aberration({"offset": 4})
        self.assertIn("rgbashift=rh=4:bh=-4", ca)
        assert_graph_ok(self, ca, self.tmp / "ca.mp4", inputs=[self.clip])
        vig = vfx.vignette({"intensity": 0.7})
        self.assertIn("vignette=angle=", vig)
        assert_graph_ok(self, vig, self.tmp / "vig.mp4", inputs=[self.clip])

    def test_lens_flare_and_drop_shadow(self):
        flare = vfx.lens_flare({"intensity": 0.4})
        self.assertIn("[lf_flare]", flare)
        assert_graph_ok(
            self, flare, self.tmp / "flare.mp4",
            inputs=[self.clip, self.png],
            extra_input_args=[[], ["-loop", "1"]],
        )
        shadow = vfx.drop_shadow({"offset_x": 6, "offset_y": 6, "blur": 4})
        self.assertIn("gblur=sigma=4.00", shadow)
        assert_graph_ok(self, shadow, self.tmp / "shadow.mp4", inputs=[self.clip])

    def test_split_screen_and_edges(self):
        split = vfx.split_screen({"split": "horizontal", "width": 256, "height": 456})
        self.assertIn("vstack=inputs=2", split)
        assert_graph_ok(
            self, split, self.tmp / "split.mp4", inputs=[self.clip, self.clip_b]
        )
        edges = vfx.find_edges()
        self.assertIn("edgedetect=mode=wires", edges)
        assert_graph_ok(self, edges, self.tmp / "edges.mp4", inputs=[self.clip])

    def test_rejects_bad_params(self):
        with self.assertRaises(FilterError):
            vfx.split_screen({"split": "diagonal"})
        with self.assertRaises(FilterError):
            vfx.glow("not-a-dict")


if __name__ == "__main__":
    unittest.main()
