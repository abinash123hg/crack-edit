"""Tests for generate_assets.py and the particle asset cache."""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from _fx import make_clip  # noqa: F401  (ensures the repo root is importable)

import generate_assets
from backend.core import particles


class GenerateAssetsTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.out = self.tmp / "assets"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_builds_particle_sequences_and_extras(self):
        manifest = generate_assets.build_assets(
            self.out,
            width=96,
            height=160,
            fps=6,
            duration=0.5,
            count=5,
            kinds=("rain", "snow", "logo", "flare", "shine"),
        )
        self.assertEqual(set(manifest["kinds"]), {"rain", "snow", "logo", "flare", "shine"})
        self.assertTrue((self.out / "manifest.json").exists())
        self.assertTrue((self.out / "rain" / "0000.png").exists())
        self.assertTrue((self.out / "rain" / "meta.json").exists())
        self.assertTrue((self.out / "brand_logo.png").exists())
        self.assertTrue((self.out / "flare.png").exists())
        self.assertTrue((self.out / "shine.png").exists())
        on_disk = json.loads((self.out / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(on_disk["width"], 96)
        self.assertEqual(on_disk["kinds"]["rain"]["count"], 3)

    def test_second_run_reuses_assets(self):
        generate_assets.build_assets(
            self.out, width=64, height=96, fps=6, duration=0.5, kinds=("rain",)
        )
        again = generate_assets.build_assets(
            self.out, width=64, height=96, fps=6, duration=0.5, kinds=("rain",)
        )
        self.assertTrue(again["kinds"]["rain"]["cached"])

    def test_particle_module_reads_the_cache(self):
        generate_assets.build_assets(
            self.out, width=80, height=128, fps=6, duration=0.5, count=4, kinds=("snow",)
        )
        workdir = self.tmp / "job"
        workdir.mkdir()
        with mock.patch.dict(os.environ, {particles.ASSET_ENV: str(self.out)}):
            spec = particles.snow(
                {
                    "workdir": workdir,
                    "width": 80,
                    "height": 128,
                    "fps": 6,
                    "duration": 0.5,
                    "count": 4,
                }
            )
        self.assertTrue(spec["cached"])
        self.assertEqual(Path(spec["frames_dir"]), self.out / "snow")
        self.assertFalse((workdir / "snow").exists())

    def test_cache_misses_on_different_size(self):
        generate_assets.build_assets(
            self.out, width=80, height=128, fps=6, duration=0.5, kinds=("rain",)
        )
        with mock.patch.dict(os.environ, {particles.ASSET_ENV: str(self.out)}):
            spec = particles.rain(
                {
                    "workdir": self.tmp / "job",
                    "width": 96,
                    "height": 128,
                    "fps": 6,
                    "duration": 0.5,
                }
            )
        self.assertFalse(spec["cached"])

    def test_cli_runs(self):
        code = generate_assets.main(
            [
                "--out", str(self.out),
                "--size", "64x96",
                "--fps", "6",
                "--duration", "0.5",
                "--kinds", "rain,logo",
            ]
        )
        self.assertEqual(code, 0)
        self.assertTrue((self.out / "rain" / "0000.png").exists())

    def test_cli_rejects_unknown_kind(self):
        with self.assertRaises(SystemExit):
            generate_assets.main(["--out", str(self.out), "--kinds", "lava"])

    def test_parse_size_rejects_bad_values(self):
        with self.assertRaises(Exception):
            generate_assets.parse_size("wide")


if __name__ == "__main__":
    unittest.main()
