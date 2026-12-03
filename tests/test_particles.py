"""Tests for backend.core.particles (Pillow PNG sequences + overlay)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from _fx import assert_graph_ok, make_clip

from backend.core import particles
from backend.core.filter_utils import FilterError


class ParticleTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.clip = make_clip(self.tmp / "in.mp4")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _common(self) -> dict:
        return {
            "duration": 0.6,
            "fps": 8,
            "width": 128,
            "height": 228,
            "workdir": self.tmp,
        }

    def _check(self, func, name: str) -> None:
        spec = func({**self._common(), "count": 12})
        frames = sorted(Path(spec["frames_dir"]).glob("*.png"))
        self.assertGreaterEqual(len(frames), 2)
        self.assertEqual(len(frames), spec["count"])
        self.assertIn("overlay=", spec["graph"])
        assert_graph_ok(
            self, spec["graph"], self.tmp / f"{name}.mp4",
            inputs=[self.clip, Path(spec["frames_dir"]) / "%04d.png"],
            extra_input_args=[[], ["-framerate", str(spec["fps"])]],
        )

    def test_rain(self):
        self._check(particles.rain, "rain")

    def test_snow(self):
        self._check(particles.snow, "snow")

    def test_sparks(self):
        self._check(particles.sparks, "sparks")

    def test_dust(self):
        self._check(particles.dust_motes, "dust")

    def test_confetti(self):
        self._check(particles.confetti, "confetti")

    def test_physics_params(self):
        spec = particles.rain(
            {
                **self._common(),
                "density": 14,
                "speed": 2.0,
                "size": 1.6,
                "wind": 120,
            }
        )
        self.assertEqual(spec["particles"], 14)
        assert_graph_ok(
            self, spec["graph"], self.tmp / "physics.mp4",
            inputs=[self.clip, Path(spec["frames_dir"]) / "%04d.png"],
            extra_input_args=[[], ["-framerate", str(spec["fps"])]],
        )
        with self.assertRaises(FilterError):
            particles.snow({**self._common(), "speed": "fast"})

    def test_requires_workdir(self):
        with self.assertRaises(FilterError):
            particles.rain({"duration": 0.3})


if __name__ == "__main__":
    unittest.main()
