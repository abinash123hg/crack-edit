"""Tests for the v0.9.4 feature set.

Covers the new audio/planner/masking/camera/grade/text/QA modules, one
end-to-end plan per niche, the render encoder fallback and the app API
surface.  These tests are fast: they do not encode full videos.
"""
from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from backend.core import masking, render
from backend.core.audio import _duck_music_level, _tempo_from_beats, synthesize_micro_sfx
from backend.core.camera_fx import (
    build_bass_camera_fx_filter,
    build_dolly_zoom_filter,
    build_dutch_angle_filter,
    build_mirrored_whip_pan_filter,
    validate_camera_filter,
)
from backend.core.grade import build_grade_filter, get_niche_look_params, list_niche_looks
from backend.core.media import MediaError
from backend.core.planner import (
    HOOK_DEADLINE,
    FIRST_CUT_DEADLINE,
    MAX_SHOT_SECONDS,
    NICHE_STYLES,
    build_plan,
    snap_cuts_to_bass,
    validate_edit_plan,
    write_retention_plan,
)
from backend.core.text_templates import (
    check_contrast,
    check_text_layout,
    is_skin_tone,
    safe_zone_violations,
)
from tools.qa import gate


class RetentionPlannerTests(unittest.TestCase):
    def test_all_niche_presets_have_required_controls(self):
        self.assertEqual(
            set(NICHE_STYLES),
            {"velocity_punch", "docu_storytelling", "saas_motion", "anime_amv", "cinematic_luxury"},
        )
        for params in NICHE_STYLES.values():
            for key in (
                "pacing_density", "max_shot_seconds", "cutout_fx_mode",
                "velocity_curve_aggressiveness", "camera_impact_strength",
                "typography_style", "sound_design_intensity", "safe_zone_preset", "reframe",
            ):
                self.assertIn(key, params)

    def test_retention_targets_hold_for_every_niche(self):
        beats = [round(0.5 + 0.25 * i, 3) for i in range(80)]
        bass = [round(0.5 + 0.5 * i, 3) for i in range(40)]
        prompt = "fast beat sync camera punch impact flash"
        for style in NICHE_STYLES:
            plan = build_plan(20, prompt, beats, bass_hits=bass, style=style)
            self.assertLessEqual(plan["hook_time"], HOOK_DEADLINE + 1e-6)
            self.assertLessEqual(plan["first_cut"], FIRST_CUT_DEADLINE + 1e-6)
            self.assertLessEqual(plan["longest_shot"], MAX_SHOT_SECONDS + 1e-6)
            self.assertTrue(plan["retention"]["passed"], style)
            validate_edit_plan(plan, 20)

    def test_snap_cuts_to_bass_moves_only_nearby_cuts(self):
        snapped = snap_cuts_to_bass([0.5, 1.0, 2.0], [0.52, 1.5, 2.4], 3.0, tolerance=0.05)
        self.assertEqual(snapped, [0.52, 1.0, 2.0])

    def test_retention_plan_is_written(self):
        plan = build_plan(8, "fast beat sync", [1, 2, 3], bass_hits=[1, 2, 3], style="anime_amv")
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "retention_plan.json"
            write_retention_plan(plan, path)
            payload = json.loads(path.read_text(encoding="utf-8"))
        self.assertIn("retention", payload)
        self.assertTrue(payload["retention"]["passed"])
        self.assertTrue(Path(plan["retention_plan_path"]).exists() if plan.get("retention_plan_path") else True)


class AudioTests(unittest.TestCase):
    def test_ducking_range(self):
        # Loud speech over quiet music clamps to the ceiling.
        self.assertAlmostEqual(_duck_music_level(0.2, 0.5, floor=0.1, ceiling=0.5), 0.5)
        # Quiet speech over loud music clamps to the floor.
        self.assertAlmostEqual(_duck_music_level(0.5, 0.1, floor=0.1, ceiling=0.5), 0.1)
        # Equal levels land inside the interpolation band.
        self.assertAlmostEqual(_duck_music_level(1.0, 1.0, floor=0.1, ceiling=0.5), 0.2333, places=3)

    def test_tempo_from_beats(self):
        self.assertEqual(_tempo_from_beats([0.0, 0.5, 1.0, 1.5]), 120)
        self.assertIsNone(_tempo_from_beats([1.0]))

    def test_micro_sfx_writes_real_wav(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "sfx.wav"
            result = synthesize_micro_sfx(
                1.0, beat_times=[0.2], bass_hit_times=[0.5], cut_times=[0.7],
                output_path=out,
            )
            self.assertTrue(out.exists())
            self.assertGreater(out.stat().st_size, 1000)
        self.assertGreaterEqual(len(result["events"]), 3)


class MaskingTests(unittest.TestCase):
    def test_cutout_modes_listed(self):
        ids = {item["id"] for item in masking.list_cutout_modes()}
        self.assertTrue({"auto", "mediapipe", "contour", "chroma", "none"} <= ids)

    def test_contour_mask_returns_soft_matte(self):
        if not masking.HAS_OPENCV:
            self.skipTest("OpenCV not installed")
        import cv2
        import numpy as np

        frame = np.zeros((240, 320, 3), dtype=np.uint8)
        cv2.rectangle(frame, (90, 40), (240, 220), (60, 180, 240), -1)
        matte = masking.build_contour_mask(frame)
        self.assertEqual(matte.shape, (240, 320))
        self.assertGreater(float(matte.max()), 0.5)
        self.assertGreater(float((matte > 0.5).mean()), 0.02)
        self.assertLess(float((matte > 0.5).mean()), 0.95)

    def test_missing_opencv_raises_instead_of_silent_placeholder(self):
        with mock.patch.object(masking, "HAS_OPENCV", False):
            with self.assertRaises(MediaError):
                masking.create_subject_mask(None, "contour")


class CameraFxSuiteTests(unittest.TestCase):
    def test_bass_suite_has_all_effects_and_is_valid(self):
        chain = build_bass_camera_fx_filter(
            [0.5, 1.2, 2.0], fps=30, width=480, height=854
        )
        for token in ("zoompan=", "eq=brightness", "rgbashift=", "lenscorrection=", "rotate="):
            self.assertIn(token, chain)
        report = validate_camera_filter(chain, 30)
        self.assertTrue(report["valid"], report["warnings"])
        self.assertLessEqual(report["max_rotation_seconds"], 0.3)
        self.assertTrue(report["has_overscale"])

    def test_whip_dolly_and_dutch_builders(self):
        whip = build_mirrored_whip_pan_filter(fps=30, width=480, height=854)
        self.assertIn("hflip=enable=", whip)
        dolly = build_dolly_zoom_filter(fps=30, width=480, height=854)
        self.assertIn("zoompan=", dolly)
        dutch = build_dutch_angle_filter([(1.0, 1.8)], fps=30, width=480, height=854)
        self.assertEqual(validate_camera_filter(dutch, 30)["max_rotation_seconds"], 0.3)

    def test_rig_expression_is_quoted_and_frame_evaluated(self):
        from backend.core.camera_fx import build_ae_camera_rig_filter

        filt = build_ae_camera_rig_filter([1.0, 2.0], zoom_mode="pulse_in_out")
        self.assertIn("eval=frame", filt)
        self.assertIn("'", filt)


class GradeTests(unittest.TestCase):
    def test_every_niche_builds_a_grade_with_fallback(self):
        for style in ("velocity_punch", "docu_storytelling", "saas_motion", "anime_amv", "cinematic_luxury"):
            filt = build_grade_filter(style, "", enable_halation=True, enable_film_grain=True)
            self.assertIn("hqdn3d", filt)
            self.assertIn("colorbalance", filt)
            self.assertIn("curves=", filt)
            self.assertIn("noise=", filt)

    def test_looks_expose_fallback_description(self):
        looks = list_niche_looks()
        self.assertEqual(len(looks), 5)
        self.assertTrue(all("fallback" in look for look in looks))
        self.assertIn("eq", get_niche_look_params("anime_amv"))


class TextLayoutTests(unittest.TestCase):
    def test_contrast_and_skin_tone(self):
        self.assertGreater(check_contrast("0xFFFFFF", "0x000000"), 20)
        self.assertTrue(is_skin_tone("0xFFDAB9"))
        self.assertFalse(is_skin_tone("0xFFFFFF"))

    def test_safe_zone_violations(self):
        self.assertTrue(safe_zone_violations(50, 1920, "standard", 120))
        self.assertFalse(safe_zone_violations(700, 1920, "standard", 120))

    def test_layout_validation(self):
        layout = check_text_layout("HELLO", "royal_gold", "center_3d")
        self.assertTrue(layout["safe_zone_ok"])
        self.assertTrue(layout["contrast_ok"])
        self.assertTrue(layout["skin_tone_safe"])
        self.assertTrue(layout["font_size_ok"])


class RenderFallbackTests(unittest.TestCase):
    def test_quality_presets(self):
        self.assertEqual(render.resolve_quality("1080p60")["fps"], 60)
        self.assertEqual(render.resolve_quality("720p")["width"], 720)
        self.assertEqual(render.resolve_quality(None, proxy=True)["width"], 540)

    def test_hardware_encoder_always_resolves(self):
        info = render.detect_hardware_encoder()
        self.assertIn("encoder", info)
        self.assertTrue(info["encoder"].startswith("h264_") or info["encoder"] == "libx264")

    def test_bogus_hardware_encoder_falls_back_to_cpu(self):
        plan = build_plan(2, "fast beat sync", [0.5, 1.0, 1.5])
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "out.mp4"
            calls: list[list[str]] = []

            def fake_run(command, timeout=None):
                calls.append(list(command))
                if "h264_bogus" in command:
                    raise MediaError("bogus encoder unavailable")
                Path(command[-1]).write_bytes(b"rendered")
                return subprocess.CompletedProcess(command, 0, "", "")

            with mock.patch.object(
                render, "detect_hardware_encoder",
                return_value={"encoder": "h264_bogus", "args": [], "hardware": True, "available": []},
            ), mock.patch.object(render, "run", side_effect=fake_run), mock.patch.object(
                render, "probe", return_value={"duration": 2.0, "streams": []}
            ):
                result = render.render_video(Path("source.mp4"), None, out, plan, "student")

        self.assertEqual(result["encoder"], "libx264")
        self.assertTrue(result["encoder_fallback"])
        self.assertFalse(result["hardware_accel"])
        self.assertEqual(len(result["encoder_failures"]), 1)
        self.assertTrue(any("h264_bogus" in call for call in calls))


class QAGateTests(unittest.TestCase):
    def test_sync_percentage(self):
        self.assertEqual(gate._sync_percent([1.0, 2.0], [1.02, 2.0], 0.04), 100.0)
        self.assertEqual(gate._sync_percent([1.0, 2.0], [1.1, 2.0], 0.04), 50.0)
        self.assertEqual(gate._sync_percent([], [], 0.04), 100.0)

    def test_plan_metrics(self):
        plan = {
            "duration": 3.0,
            "hook_time": 0.4,
            "segments": [
                {"start": 0.0, "end": 0.4},
                {"start": 0.4, "end": 2.0},
                {"start": 2.0, "end": 3.0},
            ],
        }
        metrics = gate._plan_metrics(plan)
        self.assertEqual(metrics["cuts"], [0.4, 2.0])
        self.assertEqual(metrics["first_cut"], 0.4)
        self.assertEqual(metrics["longest_shot"], 1.6)

    def test_blackdetect_parsing(self):
        fake = subprocess.CompletedProcess(
            [], 0, "", "black_start:0.5 black_end:1.0 black_duration:0.5\n"
        )
        with mock.patch.object(gate.subprocess, "run", return_value=fake):
            report = gate.detect_black_frames("fake.mp4")
        self.assertEqual(report["total_black_seconds"], 0.5)
        self.assertEqual(report["longest_black_seconds"], 0.5)

    def test_missing_render_raises(self):
        with self.assertRaises(MediaError):
            gate.evaluate_video("does-not-exist.mp4")


class EndToEndNicheTests(unittest.TestCase):
    PROMPTS = {
        "velocity_punch": "fast beat sync camera punch impact flash",
        "docu_storytelling": "documentary beat sync slow push contrast",
        "saas_motion": "saas product demo clean beat sync",
        "anime_amv": "anime amv saber beat sync impact flash",
        "cinematic_luxury": "cinematic luxury film look beat sync",
    }

    def test_each_niche_plans_validates_and_builds_filters(self):
        beats = [round(0.5 + 0.25 * i, 3) for i in range(40)]
        bass = beats[::2]
        for style, prompt in self.PROMPTS.items():
            plan = build_plan(12, prompt, beats, bass_hits=bass, style=style)
            checked = validate_edit_plan(plan, 12)
            self.assertEqual(checked["style"], style)
            self.assertTrue(checked["retention"]["passed"], style)
            self.assertGreater(len(checked["segments"]), 1)
            grade = build_grade_filter(style)
            self.assertTrue(grade)
            chain = build_bass_camera_fx_filter(
                bass[:3], fps=30, width=480, height=854,
                punch_scale=min(0.30, max(0.15, 0.12 + 0.06 * plan["niche_params"]["camera_impact_strength"])),
            )
            self.assertTrue(validate_camera_filter(chain, 30)["valid"])


class ApiSurfaceTests(unittest.TestCase):
    def test_routes_include_analyze_render_and_edit(self):
        from backend import app as appmod

        paths = {route.path for route in appmod.app.routes}
        for path in ("/api/analyze", "/api/render", "/api/edit", "/api/presets", "/api/health"):
            self.assertIn(path, paths)

    def test_new_options_are_parsed_and_clamped(self):
        from backend import app as appmod

        studio = appmod._studio_payload(
            "BRAND", "neon", "whip_pan", "contour", 9.9,
            "compact", True, "TEXT", True,
        )
        self.assertEqual(studio["punch_intensity"], 2.0)
        self.assertEqual(studio["safe_zone_preset"], "compact")
        self.assertTrue(studio["reframe"])
        self.assertTrue(studio["enable_text_behind"])
        self.assertEqual(appmod._resolve_requested_style("anime amv", "", "", ""), "anime_amv")

    def test_plan_options_apply_safe_zone_cutout_and_reframe(self):
        from backend import app as appmod

        plan = build_plan(8, "fast beat sync", [1, 2, 3])
        studio = appmod._studio_payload(
            "BRAND", "subtle", "pulse_in_out", "chroma", 1.5,
            "compact", False, "TITLE", False,
        )
        updated = appmod._apply_plan_options(plan, studio, "1080p60")
        self.assertEqual(updated["safe_zone_preset"], "compact")
        self.assertEqual(updated["cutout_mode"], "chroma")
        self.assertFalse(updated["reframe"])
        self.assertEqual(updated["quality"], "1080p60")


if __name__ == "__main__":
    unittest.main()
