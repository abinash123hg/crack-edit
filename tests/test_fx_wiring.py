"""Wiring tests: the new effect modules must run on the real render path.

Covers ``planner.clean_fx`` validation, the render filter chain order, a real
``render_video`` export with effects, and the ``/api/render`` ``fx_json`` field.
"""
from __future__ import annotations

import subprocess
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

from _fx import make_clip

from backend.core import render
from backend.core.media import probe
from backend.core.planner import build_plan, clean_fx, validate_edit_plan
from backend.core.grade import apply_cc_grade
from backend.core.media import MediaError
from backend.core.render import _grade_filter_for_plan


def _click_track(path: Path, duration: float = 3.0, bpm: float = 120.0) -> None:
    sample_rate = 44100
    samples = int(sample_rate * duration)
    audio = np.zeros(samples, dtype=np.float32)
    beat = 60.0 / bpm
    t = 0.0
    while t < duration:
        index = int(t * sample_rate)
        length = min(samples - index, int(0.03 * sample_rate))
        if length > 0:
            audio[index:index + length] = np.hanning(length) * 0.8
        t += beat
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes((audio * 32767).astype("<i2").tobytes())


class FxValidationTests(unittest.TestCase):
    def test_clean_fx_accepts_module_keys(self):
        clean = clean_fx(
            {
                "glow": {"intensity": 0.6},
                "trap_edit": {"beat_time": 1.0, "slow_speed": 0.1},
                "rain": True,
                "ping_pong": False,
            }
        )
        self.assertEqual(set(clean), {"glow", "trap_edit", "rain"})
        self.assertEqual(clean["glow"]["intensity"], 0.6)

    def test_clean_fx_rejects_unknown_and_bad_shapes(self):
        with self.assertRaises(MediaError):
            clean_fx({"not_an_effect": {}})
        with self.assertRaises(MediaError):
            clean_fx("glow")
        with self.assertRaises(MediaError):
            clean_fx({"glow": "bright"})
        with self.assertRaises(MediaError):
            clean_fx({f"k{i}": {} for i in range(17)})

    def test_validate_plan_carries_fx(self):
        plan = build_plan(3.0, "fast beat edit", [0.5, 1.0, 1.5, 2.0, 2.5])
        plan["fx"] = {"glow": {"intensity": 0.4}, "grain": {"amount": 8}}
        plan["effects"] = list(plan.get("effects") or []) + ["glow", "grain"]
        clean = validate_edit_plan(plan, 3.0)
        self.assertEqual(clean["fx"]["glow"]["intensity"], 0.4)
        self.assertIn("glow", clean["effects"])


class FxGraphChainTests(unittest.TestCase):
    def test_chain_links_modules_and_reports_skips(self):
        plan = {
            "fx": {
                "glow": {"intensity": 0.5},
                "grain": {"amount": 10},
                "blend_mode": {"mode": "screen"},
            },
            "video_text": "CHAIN",
        }
        graph, inputs, applied, skipped = render._build_fx_graph(
            plan, render._FX_VISUAL_GROUP,
            width=256, height=456, fps=15, duration=1.0,
            workdir=Path(tempfile.mkdtemp()),
        )
        self.assertEqual(applied, ["glow", "grain"])
        self.assertEqual(inputs, [])
        self.assertTrue(graph.startswith("[0:v]"))
        self.assertIn("[fx0_stage_0]", graph)
        self.assertIn("[fx0_stage_1]", graph)
        self.assertTrue(graph.endswith("[vout]"))
        self.assertEqual(skipped, [])

    def test_brand_logo_is_generated_for_corner_lock(self):
        workdir = Path(tempfile.mkdtemp())
        plan = {"fx": {"corner_lock": {"corner": "br", "brand_text": "CRACK"}}}
        graph, inputs, applied, skipped = render._build_fx_graph(
            plan, render._FX_OVERLAY_GROUP,
            width=256, height=456, fps=15, duration=1.0, workdir=workdir,
        )
        self.assertEqual(applied, ["corner_lock"])
        self.assertEqual(len(inputs), 1)
        self.assertTrue((workdir / "brand_logo.png").exists())
        self.assertIn("overlay=", graph)
        self.assertEqual(skipped, [])


class FxRenderPathE2E(unittest.TestCase):
    """A real export must run the effect modules and keep the duration."""

    def test_render_video_applies_visual_and_overlay_effects(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        clip = make_clip(root / "clip.mp4", seconds=3.0, width=270, height=480,
                         fps=15, color="teal")
        music = root / "music.wav"
        _click_track(music, 3.0)

        plan = build_plan(3.0, "fast beat sync", [0.4, 0.8, 1.2, 1.6, 2.0, 2.4])
        plan["fx"] = {
            "glow": {"intensity": 0.45},
            "grain": {"amount": 8},
            "vignette": {"intensity": 0.4},
            "kinetic_text": {"style": "pop", "fontsize": 28},
            "rain": {"count": 18, "fps": 10},
            "corner_lock": {"corner": "br", "brand_text": "CRACK"},
        }
        plan = validate_edit_plan(plan, 3.0)

        output = root / "out.mp4"
        result = render.render_video(
            clip, music, output, plan,
            performance_mode="ultra_low",
            hardware_accel=False,
            quality="480p",
        )

        self.assertTrue(output.exists() and output.stat().st_size > 0)
        self.assertEqual(result["fx"]["visual"]["effects"], ["glow", "grain", "vignette", "kinetic_text"])
        self.assertTrue(result["fx"]["visual"]["applied"])
        self.assertEqual(
            result["fx"]["overlay"]["effects"], ["rain", "corner_lock"]
        )
        self.assertTrue(result["fx"]["overlay"]["applied"])
        duration = float(probe(output).get("duration") or 0.0)
        self.assertLess(abs(duration - 3.0), 0.6)


def _write_clicks(path: Path, times: list[float], duration: float = 2.0) -> None:
    """Click track with hits at explicit times (asymmetric by design)."""
    sample_rate = 44100
    samples = int(sample_rate * duration)
    audio = np.zeros(samples, dtype=np.float32)
    for when in times:
        index = int(when * sample_rate)
        length = min(samples - index, int(0.03 * sample_rate))
        if length > 0:
            audio[index:index + length] = np.hanning(length) * 0.9
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes((audio * 32767).astype("<i2").tobytes())


def _extract_mono(video: Path, wav: Path) -> Path:
    subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
         "-i", str(video), "-vn", "-ac", "1", "-ar", "44100", str(wav)],
        check=True,
    )
    return wav


def _click_times(wav: Path, threshold_ratio: float = 0.35) -> list[float]:
    with wave.open(str(wav), "rb") as handle:
        rate = handle.getframerate()
        frames = handle.getnframes()
        raw = handle.readframes(frames)
    data = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    peak = float(np.abs(data).max()) if data.size else 0.0
    if peak <= 1e-4:
        return []
    threshold = peak * threshold_ratio
    times: list[float] = []
    last = -1.0
    for index in np.where(np.abs(data) > threshold)[0]:
        moment = index / rate
        if moment - last > 0.08:
            times.append(round(float(moment), 3))
            last = moment
    return times


class TimeWarpSyncE2E(unittest.TestCase):
    """Music must follow reversed picture, and trap edits must not drift."""

    def _render(self, fx: dict, root: Path) -> Path:
        clip = make_clip(root / "clip.mp4", seconds=2.0, width=270, height=480,
                         fps=15, color="teal")
        music = root / "clicks.wav"
        _write_clicks(music, [0.2, 0.6, 1.4], 2.0)

        plan = build_plan(2.0, "fast beat sync", [0.2, 0.6, 1.0, 1.4, 1.8])
        plan["fx"] = fx
        # Silence the music ducking/SFX so click positions are measurable.
        plan["audio_mix"] = {"enabled": False}
        plan = validate_edit_plan(plan, 2.0)
        output = root / "out.mp4"
        result = render.render_video(
            clip, music, output, plan,
            performance_mode="ultra_low",
            hardware_accel=False,
            quality="480p",
        )
        self.assertTrue(output.exists() and output.stat().st_size > 0)
        self.assertTrue(result["fx"]["single_pass"])
        self.assertEqual(result["fx"]["skipped"], [])
        return output

    def test_reverse_flips_picture_and_music_together(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        output = self._render({"time_reverse": {"audio_mode": "reverse"}}, root)
        wav = _extract_mono(output, root / "audio.wav")
        detected = _click_times(wav)
        self.assertGreaterEqual(len(detected), 2, detected)
        mirrored = sorted(round(2.0 - t, 3) for t in (0.2, 0.6, 1.4))
        for expected in mirrored:
            self.assertTrue(
                any(abs(found - expected) < 0.12 for found in detected),
                f"missing mirrored click {expected}s in {detected}",
            )

    def test_trap_edit_keeps_the_beat_grid(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        output = self._render(
            {
                "trap_edit": {"beat_time": 0.8, "slow_speed": 0.25, "ramp": 0.2},
                "glow": {"intensity": 0.4},
            },
            root,
        )
        duration = float(probe(output).get("duration") or 0.0)
        self.assertLess(abs(duration - 2.0), 0.25, duration)
        wav = _extract_mono(output, root / "audio.wav")
        detected = _click_times(wav)
        for expected in (0.2, 0.6, 1.4):
            self.assertTrue(
                any(abs(found - expected) < 0.12 for found in detected),
                f"missing click {expected}s in {detected}",
            )

    def test_per_clip_reverse_runs_inside_the_timeline(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        clip = make_clip(root / "clip.mp4", seconds=2.0, width=270, height=480,
                         fps=15, color="navy")
        music = root / "clicks.wav"
        _write_clicks(music, [0.3, 0.9], 2.0)
        plan = build_plan(2.0, "fast beat sync", [0.3, 0.6, 0.9, 1.2])
        for segment in plan["segments"][:2]:
            segment["fx"] = {"reverse": True}
        plan = validate_edit_plan(plan, 2.0)
        self.assertTrue(plan["segments"][0]["fx"]["reverse"])
        with self.assertRaises(MediaError):
            bad = build_plan(2.0, "fast", [0.5, 1.0, 1.5])
            bad["segments"][0]["fx"] = {"speed": 2.0}
            validate_edit_plan(bad, 2.0)


class ApiFxJsonE2E(unittest.TestCase):
    """The frontend's fx_json field must reach the real /api/render path."""

    def test_render_endpoint_honours_fx_json(self):
        from fastapi.testclient import TestClient

        from backend import app as appmod

        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        clip = make_clip(root / "clip.mp4", seconds=2.0, width=270, height=480,
                         fps=15, color="maroon")
        music = root / "music.wav"
        _click_track(music, 2.0)

        client = TestClient(appmod.app)
        with clip.open("rb") as video, music.open("rb") as audio:
            response = client.post(
                "/api/render",
                files={
                    "video": ("clip.mp4", video, "video/mp4"),
                    "audio": ("music.wav", audio, "audio/wav"),
                },
                data={
                    "prompt": "fast beat sync",
                    "quality": "480p",
                    "hardware_accel": "false",
                    "reframe": "false",
                    "fx_json": '{"glow": {"intensity": 0.5}, "scanlines": {"spacing": 4}}',
                },
            )
        self.assertEqual(response.status_code, 200, response.text[:800])
        body = response.json()
        self.assertEqual(body["plan"]["fx"]["glow"]["intensity"], 0.5)
        self.assertIn("glow", body["performance"]["fx"]["visual"]["effects"])
        self.assertIn("scanlines", body["performance"]["fx"]["visual"]["effects"])
        self.assertTrue(body["performance"]["fx"]["visual"]["applied"])

    def test_invalid_fx_json_is_rejected(self):
        from fastapi.testclient import TestClient

        from backend import app as appmod

        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        clip = make_clip(root / "clip.mp4", seconds=1.0, width=270, height=480,
                         fps=15, color="olive")
        music = root / "music.wav"
        _click_track(music, 1.0)

        client = TestClient(appmod.app)
        with clip.open("rb") as video, music.open("rb") as audio:
            response = client.post(
                "/api/render",
                files={
                    "video": ("clip.mp4", video, "video/mp4"),
                    "audio": ("music.wav", audio, "audio/wav"),
                },
                data={
                    "prompt": "cut",
                    "quality": "480p",
                    "reframe": "false",
                    "fx_json": '{"explode_everything": {}}',
                },
            )
        self.assertEqual(response.status_code, 400)
        self.assertIn("not supported", response.json()["detail"])




class CCGradeRenderTests(unittest.TestCase):
    """The CC pack + Enhance Suite must run on the real FFmpeg path."""

    def test_cc_grade_with_every_enhancer_renders(self):
        with tempfile.TemporaryDirectory() as tmp:
            clip = make_clip(Path(tmp) / "in.mp4")
            out = Path(tmp) / "out.mp4"
            result = apply_cc_grade(
                clip, out, "obsidian_phonk", 0.8,
                enhancers=[
                    "deband", "4k_clarity", "halation",
                    "film_grain", "vignette", "denoise",
                ],
            )
            self.assertTrue(out.exists() and out.stat().st_size > 0)
            self.assertIn("deband=", result["filter"])
            self.assertIn("unsharp=", result["filter"])
            self.assertGreater(float(probe(out)["duration"]), 0)

    def test_plan_cc_replaces_the_niche_grade(self):
        graph = _grade_filter_for_plan(
            {
                "cc": {
                    "preset": "teal_and_orange_pro",
                    "intensity": 1.0,
                    "enhancers": {"deband_clean": 1.0},
                }
            }
        )
        self.assertIn("deband=", graph)
        self.assertIn("colorbalance=", graph)

    def test_plan_without_cc_keeps_the_niche_look(self):
        graph = _grade_filter_for_plan({"style": "cinematic_luxury"})
        self.assertIn("curves=", graph)


if __name__ == "__main__":
    unittest.main()
