"""Synthetic-clip end-to-end wiring tests for the crack-edit render path.

These exercise the real backend modules with real FFmpeg renders: audio
mastering, speed ramp, bass camera suite, grade, text templates and the API
text fields.  They are slower than the unit suite but prove the features are
actually called from render_video().
"""
from __future__ import annotations

import inspect
import json
import math
import re
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

from backend.core import audio, masking, render
from backend.core.audio import analyze_beats, measure_loudness
from backend.core.planner import NICHE_STYLES, build_plan, validate_edit_plan
from backend.core.pro_pipeline import mix_audio_tracks


PROMPTS = {
    "velocity_punch": "fast beat sync camera punch impact flash speed ramp",
    "docu_storytelling": "documentary slow push contrast speed ramp",
    "saas_motion": "saas product demo clean beat sync speed ramp",
    "anime_amv": "anime amv saber beat sync impact flash speed ramp",
    "cinematic_luxury": "cinematic luxury film look beat sync speed ramp",
}

TEXT_TEMPLATES = {
    "velocity_punch": "kinetic_viral_pop",
    "docu_storytelling": "classic_cinema",
    "saas_motion": "luxury_glass",
    "anime_amv": "saber_fire_text",
    "cinematic_luxury": "royal_gold",
}


def _ffmpeg() -> str | None:
    import shutil

    return shutil.which("ffmpeg")


def _write_click_track(path: Path, duration: float = 4.0, sr: int = 44100) -> None:
    """Write a real bass-heavy click track with numpy (no external assets)."""
    import numpy as np

    total = int(duration * sr)
    track = np.zeros(total, dtype=np.float32)
    hits = [round(0.2 + 0.3 * i, 3) for i in range(int((duration - 0.2) / 0.3) + 1)]
    for hit in hits:
        start = int(hit * sr)
        length = min(total - start, int(0.18 * sr))
        t = np.arange(length, dtype=np.float32) / sr
        track[start:start + length] += (
            0.8 * np.sin(2 * math.pi * 80 * t) * np.exp(-18 * t)
        )
    pcm = (np.clip(track, -1.0, 1.0) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sr)
        handle.writeframes(pcm.tobytes())


def _make_clip(path: Path, duration: float = 4.0) -> None:
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", f"testsrc2=size=320x568:rate=12:duration={duration}",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path),
        ],
        check=True,
        capture_output=True,
        timeout=120,
    )


class SyntheticClipE2E(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not _ffmpeg():
            raise unittest.SkipTest("FFmpeg is required for e2e render tests")
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.clip = cls.root / "clip.mp4"
        cls.music = cls.root / "music.wav"
        _make_clip(cls.clip, 4.0)
        _write_click_track(cls.music, 4.0)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_render_wires_audio_speed_camera_grade_and_text_for_every_niche(self):
        beats_info = analyze_beats(self.music, 4.0)
        beats = beats_info.get("beats") or [round(0.3 + 0.3 * i, 2) for i in range(12)]
        bass = beats_info.get("bass_hits") or beats
        self.assertIsInstance(NICHE_STYLES, dict)

        for style, prompt in PROMPTS.items():
            with self.subTest(style=style):
                plan = build_plan(
                    4.0, prompt, beats,
                    bass_hits=bass, style=style,
                )
                plan["video_text"] = "OWN THE MOMENT"
                plan["text_template"] = TEXT_TEMPLATES[style]
                plan["text_placement"] = "lower_third_royal"
                plan["sync_text_to_beats"] = True
                plan["beat_times"] = beats
                plan = validate_edit_plan(plan, 4.0)

                out = self.root / f"{style}.mp4"
                result = render.render_video(
                    self.clip, self.music, out, plan, "student",
                    quality="480p", hardware_accel=False, output_fps=12,
                )

                # Speed ramp really ran and kept the duration.
                self.assertTrue(result["speed_ramp"]["enabled"], style)
                self.assertAlmostEqual(result["duration"], 4.0, delta=0.3)

                # Full bass camera suite ran.
                self.assertTrue(result["camera_fx"].get("applied"), style)
                chain = result["camera_fx"].get("filter", "")
                for token in ("zoompan=", "eq=brightness", "rgbashift=",
                              "lenscorrection=", "rotate=", "hflip="):
                    self.assertIn(token, chain, f"{style}: {token}")
                camera_validation = result["camera_fx"].get("validation") or {}
                self.assertTrue(camera_validation.get("valid"), f"{style}: {camera_validation}")
                self.assertLessEqual(
                    float(camera_validation.get("max_rotation_seconds") or 0.0), 0.3, style
                )

                # Grade + text ran. On the Student profile the text stage uses
                # the cheap drawtext path by design (the Pillow plate engine is
                # opt-out there), so the engine is asserted rather than a single
                # hard-coded non-fallback path.
                finish = result.get("finish") or {}
                self.assertTrue(finish.get("applied"), style)
                self.assertTrue(finish.get("grade"), style)
                self.assertTrue(finish.get("text"), style)
                self.assertIn(finish.get("text_engine"), {"pillow", "drawtext"}, style)
                if finish.get("text_engine") == "drawtext":
                    self.assertTrue(finish.get("fallback_text"), style)

                # Real audio mastering (ducking chain + SFX + two-pass loudness).
                mix = mix_audio_tracks(
                    out, self.clip, None, self.music,
                    beat_times=beats,
                    bass_hit_times=bass,
                    cut_times=[float(s["start"]) for s in plan["segments"]
                               if float(s["start"]) > 0],
                    intensity=1.0,
                )
                self.assertTrue(mix.get("method", "").startswith("sidechain+micro-sfx"), style)
                self.assertTrue(mix.get("loudness", {}).get("applied"), style)
                loud = measure_loudness(out)
                self.assertLessEqual(abs(float(loud["measured_lufs"]) + 14.0), 1.0, style)
                self.assertLessEqual(float(loud["measured_tp"]), -1.0, style)

                # The project QA gate runs against the real render with its
                # shipped thresholds (never loosened here).
                from tools.qa.gate import evaluate_video

                report = evaluate_video(
                    out, plan, beats=beats, bass_hits=bass,
                    report_path=self.root / f"{style}-qa.json",
                )
                self.assertEqual(report["status"], "PASS", f"{style}: {report['failures']}")
                self.assertEqual(report["checks"]["black_frames"]["value"], 0.0, style)
                self.assertGreaterEqual(report["metrics"]["cut_to_onset_sync_pct"], 85.0, style)


class ApiTextFieldCoverage(unittest.TestCase):
    FRONTEND_FIELDS = (
        "video_text",
        "text_template",
        "text_placement",
        "sync_text_to_beats",
    )

    def test_every_frontend_form_field_is_accepted_by_the_render_endpoint(self):
        from backend import app as appmod

        frontend = Path(__file__).resolve().parents[1] / "frontend" / "app.js"
        source = frontend.read_text(encoding="utf-8")
        sent = sorted(set(re.findall(r'data\.append\("([a-z_]+)"', source)))
        self.assertTrue(sent, "frontend sends no form fields")
        for field in self.FRONTEND_FIELDS:
            self.assertIn(field, sent, f"frontend no longer sends {field}")

        render_params = inspect.signature(appmod.render).parameters
        ignored = [field for field in sent if field not in render_params]
        self.assertEqual(ignored, [], f"/api/render ignores frontend fields: {ignored}")

        for endpoint in (appmod.analyze, appmod.render, appmod.edit):
            params = inspect.signature(endpoint).parameters
            for field in self.FRONTEND_FIELDS:
                self.assertIn(field, params, f"{endpoint.__name__} ignores {field}")

    def test_text_options_land_in_the_plan(self):
        from backend import app as appmod

        plan = {"segments": []}
        updated = appmod._apply_text_options(
            plan, "HOOK TEXT", "cyber_decode", "top_header", False,
            [0.2, 0.5, 0.8],
        )
        self.assertEqual(updated["video_text"], "HOOK TEXT")
        self.assertEqual(updated["text_template"], "cyber_decode")
        self.assertEqual(updated["text_placement"], "top_header")
        self.assertFalse(updated["sync_text_to_beats"])
        self.assertEqual(updated["beat_times"], [0.2, 0.5, 0.8])


class FallbackCoverage(unittest.TestCase):
    def test_analyze_without_librosa_uses_native_fallback(self):
        with tempfile.TemporaryDirectory() as temp:
            music = Path(temp) / "music.wav"
            _write_click_track(music, 1.0)
            with mock.patch.object(audio, "HAS_LIBROSA", False), \
                    mock.patch.object(audio, "librosa", None):
                result = analyze_beats(music, 1.0)
        self.assertIn("beats", result)
        self.assertIn("bass_hits", result)

    def test_without_opencv_masking_raises_instead_of_faking(self):
        with mock.patch.object(masking, "HAS_OPENCV", False):
            with self.assertRaises(Exception):
                masking.create_subject_mask(None, "contour")

    def test_without_gpu_encoder_uses_cpu(self):
        with mock.patch.object(render, "_available_encoders", return_value=frozenset({"libx264"})):
            info = render.detect_hardware_encoder()
        self.assertEqual(info["encoder"], "libx264")
        self.assertFalse(info["hardware"])


class ApiRenderPathE2E(unittest.TestCase):
    """The /api/render endpoint itself must drive every new feature."""

    @classmethod
    def setUpClass(cls):
        if not _ffmpeg():
            raise unittest.SkipTest("FFmpeg is required for e2e render tests")
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.clip = cls.root / "clip.mp4"
        cls.music = cls.root / "music.wav"
        _make_clip(cls.clip, 3.0)
        _write_click_track(cls.music, 3.0)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_render_endpoint_drives_text_speed_camera_grade_and_audio(self):
        from fastapi.testclient import TestClient

        from backend import app as appmod

        client = TestClient(appmod.app)
        with self.clip.open("rb") as video, self.music.open("rb") as music:
            response = client.post(
                "/api/render",
                files={
                    "video": ("clip.mp4", video, "video/mp4"),
                    "audio": ("music.wav", music, "audio/wav"),
                },
                data={
                    "prompt": "fast beat sync speed ramp impact flash",
                    "style": "velocity_punch",
                    "niche": "velocity_punch",
                    "performance_mode": "student",
                    "quality": "480p",
                    "hardware_accel": "false",
                    "reframe": "false",
                    "video_text": "API TEXT",
                    "text_template": "cyber_decode",
                    "text_placement": "top_header",
                    "sync_text_to_beats": "true",
                    "enable_bezier_ramp": "true",
                },
            )
        self.assertEqual(response.status_code, 200, response.text[:600])
        body = response.json()

        # Item 6: the four frontend text fields reach the validated plan.
        self.assertEqual(body["plan"]["video_text"], "API TEXT")
        self.assertEqual(body["plan"]["text_template"], "cyber_decode")
        self.assertEqual(body["plan"]["text_placement"], "top_header")
        self.assertTrue(body["plan"]["sync_text_to_beats"])
        self.assertEqual(body["text"]["video_text"], "API TEXT")
        self.assertEqual(body["text"]["template"], "cyber_decode")

        performance = body["performance"]
        # Items 4 + 5: real grade and text-template passes ran on the render.
        self.assertTrue(performance["finish"]["applied"])
        self.assertTrue(performance["finish"]["grade"])
        self.assertTrue(performance["finish"]["text"])
        # The engine depends on the profile: Student keeps the drawtext fallback.
        self.assertIn(
            performance["finish"].get("text_engine"), {"pillow", "drawtext"}
        )
        if performance["finish"].get("text_engine") == "drawtext":
            self.assertTrue(performance["finish"]["fallback_text"])
        # Item 2: the plan.speed_ramp was applied, with the frontend easing.
        self.assertTrue(performance["speed_ramp"]["enabled"])
        self.assertEqual(performance["speed_ramp"]["easing"], "bezier")
        # Item 3: bass camera suite ran on the analysed bass hits.
        self.assertTrue(body["beats"]["bass_hits"])
        self.assertTrue(performance["camera_fx"]["applied"])
        self.assertTrue(performance["camera_fx"]["validation"]["valid"])
        # The whole export is one ffmpeg graph, not a staged re-encode chain.
        self.assertEqual(performance.get("pipeline"), "single")
        self.assertTrue(performance["camera_fx"].get("single_pass"))
        self.assertTrue(performance["speed_ramp"].get("single_pass"))
        self.assertTrue(performance["fx"]["single_pass"])
        # Item 1: audio mastering used the real engine, not the legacy fallback.
        self.assertTrue(
            body["audio_mix"]["method"].startswith("sidechain+micro-sfx"),
            body["audio_mix"],
        )
        self.assertTrue(body["audio_mix"]["loudness"]["applied"])
        # The shipped QA gate passes on this API render unchanged.
        self.assertEqual(body["qa_report"]["status"], "PASS", body["qa_report"]["failures"])

        download = client.get(body["download_url"])
        self.assertEqual(download.status_code, 200)
        self.assertGreater(len(download.content), 1000)


class PerSegmentSpeedRampE2E(unittest.TestCase):
    """Per-segment speed_keyframes must survive validation and reach render."""

    @classmethod
    def setUpClass(cls):
        if not _ffmpeg():
            raise unittest.SkipTest("FFmpeg is required for e2e render tests")
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.clip = cls.root / "clip.mp4"
        _make_clip(cls.clip, 4.0)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_segment_keyframes_survive_validation_and_render(self):
        keyframes = [
            {"time": 0.0, "speed": 1.0},
            {"time": 0.5, "speed": 2.0},
            {"time": 1.0, "speed": 1.0},
        ]
        plan = build_plan(4.0, "beat sync", [], style="saas_motion")
        self.assertGreaterEqual(len(plan["segments"]), 2)
        plan["speed_ramp"] = None
        for segment in plan["segments"]:
            segment["speed_keyframes"] = [dict(point) for point in keyframes]

        checked = validate_edit_plan(plan, 4.0)
        self.assertEqual(checked["segments"][0]["speed_ramp"]["keyframes"], keyframes)
        self.assertEqual(len(checked["segments"][1]["speed_ramp"]["keyframes"]), 3)

        out = self.root / "segment-ramp.mp4"
        result = render.render_video(
            self.clip, None, out, checked, "student",
            quality="480p", hardware_accel=False, output_fps=12,
        )
        self.assertTrue(result["speed_ramp"]["enabled"], result["speed_ramp"])
        self.assertEqual(result["speed_ramp"]["easing"], "smoothstep")
        self.assertAlmostEqual(result["duration"], 4.0, delta=0.3)

    def test_segment_keyframes_are_rejected_when_invalid(self):
        plan = build_plan(4.0, "beat sync", [], style="saas_motion")
        plan["segments"][0]["speed_ramp"] = {
            "enabled": True,
            "keyframes": [{"time": 0.0, "speed": 9.0}, {"time": 1.0, "speed": 1.0}],
        }
        with self.assertRaises(Exception):
            validate_edit_plan(plan, 4.0)


class TextFallbackTests(unittest.TestCase):
    def test_missing_text_helper_falls_back_to_drawtext(self):
        plan = {
            "video_text": "FALLBACK TEXT",
            "duration": 4.0,
            "text_template": "royal_gold",
            "text_placement": "center_3d",
            "enable_grade": False,
            # Force the plain-text path: the premium Pillow engine is the
            # default now, so a fallback test must ask for drawtext explicitly.
            "text_engine": "drawtext",
        }
        with mock.patch.object(render, "build_text_filtergraph", None), \
                mock.patch.object(render, "check_text_layout", None):
            graph, info, _inputs = render._build_finish_graph(plan, 1920, 4.0)
        self.assertIn("drawtext=", graph)
        self.assertTrue(info["text"])
        self.assertTrue(info["fallback_text"])


if __name__ == "__main__":
    unittest.main()
