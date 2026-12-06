"""Tests for the Tier-1 quality upgrades.

Covers the optical-flow ordering fix (interpolate before retime), shutter-angle
motion blur calibration, directional blur, optional RIFE plumbing, the new
grading tone/secondary/LUT controls and the planner validation that carries
those parameters through ``/api/render``.
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from backend.core import vfx
from backend.core.grade import CC_PRESETS, build_cc_grade_filter
from backend.core.motion_blur import (
    build_directional_blur,
    build_motion_blur,
    build_shutter_blur,
    exposure_plan,
)
from backend.core.optical_flow import (
    build_flow_speed_chain,
    build_interpolation_filter,
    build_rife_command,
    detect_rife,
    ffmpeg_has_filter,
    interpolation_factor,
    plan_optical_flow,
)
from backend.core.planner import _clean_cc_block, validate_edit_plan

KEYFRAMES = [
    {"time": 0.0, "speed": 1.0},
    {"time": 0.4, "speed": 0.35},
    {"time": 1.0, "speed": 1.0},
]


class OpticalFlowOrderTests(unittest.TestCase):
    def test_interpolation_factor_follows_slowest_keyframe(self):
        self.assertEqual(interpolation_factor(KEYFRAMES, 30, 30), 3)
        self.assertEqual(interpolation_factor([{"time": 0, "speed": 1.0}], 30, 30), 1)
        # 0.25x at 60 fps output needs 4x, and the cap is respected.
        self.assertEqual(interpolation_factor([{"time": 0, "speed": 0.25}], 30, 60), 4)
        self.assertEqual(
            interpolation_factor([{"time": 0, "speed": 0.1}], 30, 120, max_factor=4), 4
        )

    def test_chain_interpolates_before_retiming(self):
        chain, info = build_flow_speed_chain(
            expression="T",
            duration_scale=1.0,
            source_fps=30,
            output_fps=30,
            quality="best",
            keyframes=KEYFRAMES,
            shutter_angle=180.0,
        )
        minterpolate = chain.index("minterpolate=")
        setpts = chain.index("setpts=")
        self.assertLess(minterpolate, setpts, "interpolation must run before setpts")
        self.assertIn("fps=90", chain)  # 30 fps * factor 3
        self.assertEqual(info["order"], "interpolate-before-retime")
        self.assertEqual(info["engine"], "minterpolate")
        self.assertEqual(info["factor"], 3)
        # The blur integrates the 90 fps samples instead of interpolating again.
        self.assertNotIn("minterpolate", info["motion_blur"]["filter"])
        self.assertEqual(info["motion_blur"]["shutter"]["equivalent_shutter_degrees"], 180.0)

    def test_quality_off_skips_interpolation(self):
        chain, info = build_flow_speed_chain(
            expression="T",
            duration_scale=1.0,
            source_fps=30,
            output_fps=30,
            quality="off",
            keyframes=KEYFRAMES,
        )
        self.assertNotIn("minterpolate", chain)
        self.assertEqual(info["factor"], 1)
        # Whole-frame fallback: the smallest representable exposure is two
        # frames, so the blur still runs instead of silently disappearing.
        self.assertIn("tmix=frames=2", chain)
        self.assertIn("0.5000 0.5000", chain)

    def test_interpolation_filter_tiers(self):
        self.assertIn("mi_mode=blend", build_interpolation_filter(60, "fast"))
        self.assertIn("mi_mode=mci", build_interpolation_filter(60, "balanced"))
        best = build_interpolation_filter(90, "best")
        self.assertIn("mc_mode=aobmc", best)
        self.assertIn("scd=fdiff", best)
        self.assertEqual(build_interpolation_filter(60, "off"), "")

    def test_profiles_no_longer_downgrade_optical_flow(self):
        # The hardware tiers are gone: request quality, not hardware.
        for mode in ("student", "ultra_low", "gaming", "high", "auto"):
            decision = plan_optical_flow({"mode": mode}, "auto", keyframes=KEYFRAMES)
            self.assertTrue(decision["enabled"], mode)
            self.assertEqual(decision["quality"], "balanced", mode)
        forced = plan_optical_flow({"mode": "student"}, "best", keyframes=KEYFRAMES)
        self.assertEqual(forced["quality"], "best")
        off = plan_optical_flow({"mode": "gaming"}, "off", keyframes=KEYFRAMES)
        self.assertFalse(off["enabled"])
        self.assertEqual(off["quality"], "off")


class ShutterBlurTests(unittest.TestCase):
    def test_exposure_plan_is_a_fractional_box_integral(self):
        frames, weights = exposure_plan(180.0, 3)
        self.assertEqual(frames, 2)
        self.assertAlmostEqual(sum(weights), 1.0, places=6)
        self.assertAlmostEqual(weights[0], 2 / 3, places=4)
        frames, weights = exposure_plan(360.0, 2)
        self.assertEqual(frames, 2)
        self.assertAlmostEqual(weights[0], 0.5, places=4)
        frames, weights = exposure_plan(360.0, 4)
        self.assertEqual(frames, 4)
        self.assertAlmostEqual(sum(weights), 1.0, places=6)

    def test_180_degree_request_measures_180_degrees(self):
        chain, info = build_shutter_blur(
            fps=30, shutter_angle=180.0, supersample=2, output_fps=30
        )
        self.assertIn("tmix=frames=", chain)
        self.assertEqual(info["equivalent_shutter_degrees"], 180.0)
        self.assertAlmostEqual(sum(info["weights"]), 1.0, places=3)

    def test_pre_sampled_ramp_does_not_interpolate_twice(self):
        chain, info = build_shutter_blur(
            fps=90, shutter_angle=180.0, supersample=3, output_fps=30, pre_sampled=True
        )
        self.assertNotIn("minterpolate", chain)
        self.assertTrue(info["pre_sampled"])
        self.assertEqual(info["equivalent_shutter_degrees"], 180.0)

    def test_directional_blur_uses_dblur_passes(self):
        chain, info = build_directional_blur(angle=15.0, radius=20.0, passes=2)
        if not chain:
            self.skipTest("this FFmpeg build has no dblur filter")
        self.assertEqual(chain.count("dblur="), 2)
        self.assertIn("angle=15.00", chain)
        self.assertAlmostEqual(info["radius"], 20.0)

    def test_vfx_motion_blur_keeps_legacy_and_new_modes(self):
        legacy = vfx.motion_blur({"frames": 3})
        self.assertIn("tmix=frames=3", legacy)
        directional = vfx.motion_blur({"mode": "directional", "angle": 30, "radius": 10})
        self.assertIn("dblur=", directional)


class RifePlumbingTests(unittest.TestCase):
    def test_detect_rife_honours_env_override(self):
        with tempfile.TemporaryDirectory() as folder:
            fake = Path(folder) / "rife-ncnn-vulkan"
            fake.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            import os

            previous = os.environ.get("CRACK_EDIT_RIFE")
            os.environ["CRACK_EDIT_RIFE"] = str(fake)
            try:
                found = detect_rife()
            finally:
                if previous is None:
                    os.environ.pop("CRACK_EDIT_RIFE", None)
                else:
                    os.environ["CRACK_EDIT_RIFE"] = previous
        self.assertTrue(found["available"])
        self.assertEqual(Path(found["binary"]).name, "rife-ncnn-vulkan")

    def test_rife_command_shape(self):
        cmd = build_rife_command(
            "rife", Path("in"), Path("out"), model="models/rife", factor=3, gpu=0
        )
        self.assertEqual(cmd[0], "rife")
        self.assertIn("-n", cmd)
        self.assertEqual(cmd[cmd.index("-n") + 1], "3")
        self.assertEqual(cmd[cmd.index("-m") + 1], "models/rife")


class GradingUpgradeTests(unittest.TestCase):
    def test_contrasty_preset_gets_a_tone_curve(self):
        graph = build_cc_grade_filter("void_contrast", 1.0)
        self.assertIn("curves=master=", graph)
        # The split-tone pass needs colour-balance data to derive from.
        self.assertIn(
            "colorcontrast=",
            build_cc_grade_filter("teal_and_orange_pro", 1.0),
        )

    def test_tone_curve_can_be_switched_off(self):
        graph = build_cc_grade_filter("clean_montage_pro", 1.0, enable_tone_curve=False)
        self.assertIn("eq=", graph)
        self.assertNotIn("curves=master=", graph)

    def test_secondary_correction_is_one_hue_family(self):
        graph = build_cc_grade_filter("teal_and_orange_pro", 0.9, secondary="sky")
        self.assertIn("selectivecolor=", graph)
        self.assertIn("blues=", graph)
        self.assertNotIn("reds=", graph)
        self.assertNotIn("selectivecolor", build_cc_grade_filter("teal_and_orange_pro", 0.9))

    def test_lut3d_applied_only_for_existing_cube(self):
        with tempfile.TemporaryDirectory() as folder:
            cube = Path(folder) / "identity.cube"
            cube.write_text(
                'TITLE "Identity"\nLUT_3D_SIZE 2\n'
                "0 0 0\n1 0 0\n0 1 0\n1 1 0\n0 0 1\n1 0 1\n0 1 1\n1 1 1\n",
                encoding="utf-8",
            )
            graph = build_cc_grade_filter("kodak_portra_400", 1.0, lut_path=str(cube))
            self.assertIn("lut3d=file=", graph)
        missing = build_cc_grade_filter("kodak_portra_400", 1.0, lut_path="/no/such.cube")
        self.assertNotIn("lut3d", missing)

    def test_cc_plan_block_keeps_secondary_and_cube_only(self):
        block = _clean_cc_block(
            {
                "preset": "teal_and_orange_pro",
                "intensity": 0.8,
                "secondary": "skin",
                "lut_path": "looks/teal.cube",
            }
        )
        self.assertEqual(block["secondary"], "skin")
        self.assertEqual(block["lut_path"], "looks/teal.cube")
        dropped = _clean_cc_block(
            {"preset": "teal_and_orange_pro", "lut_path": "C:/Windows/not-a-lut.txt"}
        )
        self.assertNotIn("lut_path", dropped)

    def test_planner_validates_new_ramp_parameters(self):
        plan = {
            "duration": 1.0,
            "segments": [{"start": 0.0, "end": 1.0}],
            "transition": "cut",
            "effects": [],
            "optical_flow_quality": "best",
            "shutter_angle": 180,
        }
        checked = validate_edit_plan(plan, 1.0)
        self.assertEqual(checked["optical_flow_quality"], "best")
        self.assertEqual(checked["shutter_angle"], 180.0)

        bad_quality = dict(plan, optical_flow_quality="twixtor")
        with self.assertRaises(Exception):
            validate_edit_plan(bad_quality, 1.0)
        bad_shutter = dict(plan, shutter_angle=999)
        with self.assertRaises(Exception):
            validate_edit_plan(bad_shutter, 1.0)

    def test_every_preset_still_compiles_with_new_tone_stage(self):
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            self.skipTest("ffmpeg is not installed")
        for preset_id in list(CC_PRESETS)[:6]:
            graph = build_cc_grade_filter(preset_id, 1.0)
            proc = subprocess.run(
                [
                    ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i", "color=c=red:s=64x112:r=10:d=0.2",
                    "-vf", graph, "-frames:v", "1", "-f", "null", "-",
                ],
                capture_output=True, text=True, timeout=120,
            )
            self.assertEqual(proc.returncode, 0, f"{preset_id}: {proc.stderr[-300:]}")

    def test_flow_chain_compiles_in_ffmpeg(self):
        if not (shutil.which("ffmpeg") and ffmpeg_has_filter("minterpolate")):
            self.skipTest("ffmpeg with minterpolate is required")
        chain, _info = build_flow_speed_chain(
            expression="T", duration_scale=1.0, source_fps=30, output_fps=30,
            quality="balanced", keyframes=KEYFRAMES, shutter_angle=180.0,
        )
        proc = subprocess.run(
            [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-f", "lavfi", "-i", "testsrc2=s=128x228:r=30:d=1",
                "-vf", chain, "-frames:v", "6", "-f", "null", "-",
            ],
            capture_output=True, text=True, timeout=240,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr[-400:])


if __name__ == "__main__":
    unittest.main()
