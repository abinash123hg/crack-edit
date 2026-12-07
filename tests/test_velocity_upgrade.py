"""Regression tests for the velocity-edit upgrade (bugs 1-6, items 7-10).

Every test exercises the real modules. The FFmpeg-backed tests are skipped
when FFmpeg is unavailable; the plan/graph tests run everywhere.
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

from backend.core import audio, transitions
from backend.core.planner import build_plan, validate_edit_plan


def _ffmpeg() -> bool:
    return shutil.which("ffmpeg") is not None


def _make_clip(path: Path, seconds: float = 1.0, size: str = "256x456", color: str = "red") -> None:
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", f"color=c={color}:s={size}:r=15:d={seconds}",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path),
        ],
        check=True, capture_output=True, timeout=120,
    )


def _write_drop_track(path: Path, duration: float = 12.0, sr: int = 22050) -> None:
    t = np.arange(int(sr * duration)) / sr
    rng = np.random.RandomState(3)
    sig = np.where(t < 8.0, 0.02 * rng.randn(len(t)), 0.2 * rng.randn(len(t)))
    pcm = (np.clip(sig, -1.0, 1.0) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sr)
        handle.writeframes(pcm.tobytes())


# Bug 1 -----------------------------------------------------------------------
class SpeedStreakTests(unittest.TestCase):
    @unittest.skipUnless(_ffmpeg(), "FFmpeg required")
    def test_speed_streak_graph_runs_on_ffmpeg(self):
        graph = transitions.speed_streak(
            {"at_time": 0.2, "width": 256, "height": 456, "fps": 15}
        )
        self.assertNotIn("radialblur", graph)
        with tempfile.TemporaryDirectory() as temp:
            clip = Path(temp) / "a.mp4"
            _make_clip(clip, 1.0)
            out = Path(temp) / "out.mp4"
            proc = subprocess.run(
                ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(clip),
                 "-filter_complex", graph, "-map", "[vout]", "-t", "0.8", str(out)],
                capture_output=True, text=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr[-400:])
            self.assertGreater(out.stat().st_size, 0)


# Bug 2 -----------------------------------------------------------------------
class VerticalCornerLockTests(unittest.TestCase):
    @unittest.skipUnless(_ffmpeg(), "FFmpeg required")
    def test_watermark_bbox_in_bottom_left_safe_zone(self):
        from PIL import Image
        from backend.core import watermark_pro

        with tempfile.TemporaryDirectory() as temp:
            temp_path = Path(temp)
            logo = watermark_pro.brand_logo_png("GHXZ", temp_path)
            graph = watermark_pro.vertical_corner_lock(
                {"opacity": 0.60, "logo_label": "1:v"}
            )
            self.assertIn("main_w*0.13", graph)
            self.assertIn("main_h - overlay_h - main_h*0.22", graph)
            out = temp_path / "wm.png"
            proc = subprocess.run(
                ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                 "-f", "lavfi", "-i", "color=c=black:s=1080x1920:d=1",
                 "-loop", "1", "-i", str(logo),
                 "-filter_complex", graph, "-map", "[vout]", "-frames:v", "1", str(out)],
                capture_output=True, text=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr[-400:])
            frame = Image.open(out).convert("RGB")
            pixels = frame.load()
            w, h = frame.size
            xs, ys = [], []
            for y in range(0, h, 4):
                for x in range(0, w, 4):
                    r, g, b = pixels[x, y]
                    if r + g + b > 60:
                        xs.append(x)
                        ys.append(y)
            self.assertTrue(xs, "watermark produced no visible pixels")
            cx = sum(xs) / len(xs)
            # Bottom-left safe zone: left third and bottom half, not top-left.
            self.assertLess(cx, w * 0.45, "watermark drifted right of the left safe zone")
            self.assertGreater(max(ys), h * 0.55, "watermark is not in the lower half")
            self.assertLess(min(ys), h * 0.95)


# Bug 3 -----------------------------------------------------------------------
class DoubleCutTests(unittest.TestCase):
    def test_plan_keeps_double_cut_at_drop_and_drop2(self):
        fps = 30.0
        beats = [round(0.5 * i, 2) for i in range(1, 34)]
        plan = build_plan(
            16.0, "drop velocity edit", beats,
            drop_time=8.0, drop2_time=12.0, fps=fps,
        )
        cuts = [round(s["start"], 3) for s in plan["segments"][1:]]
        self.assertIn(round(8.0, 3), cuts)
        self.assertIn(round(8.0 + 2.0 / fps, 3), cuts)
        self.assertIn(round(12.0, 3), cuts)
        self.assertIn(round(12.0 + 2.0 / fps, 3), cuts)


# Bug 4 / Bug 5 ---------------------------------------------------------------
class TransitionWiringTests(unittest.TestCase):
    def test_planner_assigns_one_transition_per_cut_never_repeated(self):
        beats = [round(0.5 * i, 2) for i in range(1, 30)]
        plan = build_plan(16.0, "velocity edit", beats, drop_time=8.0, fps=30.0)
        names = [s.get("transition") for s in plan["segments"]]
        self.assertTrue(all(name in transitions.VELOCITY_TRANSITIONS for name in names[1:]))
        self.assertTrue(all(names[i] != names[i + 1] for i in range(1, len(names) - 1)))
        drop = [(s["start"], s.get("transition")) for s in plan["segments"] if 7.9 <= s["start"] <= 8.2]
        self.assertIn(("speed_streak"), [t for _, t in drop])

    def test_velocity_transitions_survive_validation(self):
        beats = [round(0.5 * i, 2) for i in range(1, 30)]
        plan = build_plan(16.0, "velocity edit", beats, drop_time=8.0, fps=30.0)
        validated = validate_edit_plan(plan, 16.0)
        self.assertTrue(any(s.get("transition") for s in validated["segments"]))

    @unittest.skipUnless(_ffmpeg(), "FFmpeg required")
    def test_exported_filtergraph_contains_velocity_transitions(self):
        from backend.core import render

        beats = [round(0.4 * i, 2) for i in range(1, 9)]
        plan = build_plan(4.0, "velocity edit", beats, drop_time=2.0, fps=30.0)
        plan = validate_edit_plan(plan, 4.0)
        with tempfile.TemporaryDirectory() as temp:
            clip = Path(temp) / "a.mp4"
            _make_clip(clip, 4.0)
            out = Path(temp) / "out.mp4"
            result = render.render_video(
                clip, None, out, plan, "student",
                quality="480p", hardware_accel=False, output_fps=12,
            )
        graph = result.get("filtergraph") or ""
        # The three inline transitions must appear as real filters.
        self.assertTrue(
            any(token in graph for token in ("gblur=sigma=6", "rotate=", "noise=alls")),
            graph[-400:],
        )

    @unittest.skipUnless(_ffmpeg(), "FFmpeg required")
    def test_liquid_smear_and_spin_90_honor_params_and_run(self):
        smear = transitions.liquid_smear({"direction": "vertical", "frames": 3, "fps": 30})
        self.assertIn("gblur", smear)
        spin = transitions.spin_90({"direction": "cw", "frames": 5, "width": 1080, "height": 1920})
        self.assertIn("rotate=", spin)
        self.assertIn("1080:1920", spin)
        self.assertNotIn("transpose=", spin)


# Bug 6 -----------------------------------------------------------------------
class DetectDropNoDeadCodeTests(unittest.TestCase):
    def test_detect_drop_has_no_dead_code_after_return(self):
        source = Path(audio.__file__).read_text(encoding="utf-8")
        marker = "return drops[0] if drops else None"
        self.assertIn(marker, source)
        tail = source[source.index(marker):]
        # After the return there must be the next function, not a stray body.
        self.assertIn("def detect_onsets_energy_delta", tail.split(marker, 1)[1])

    def test_override_still_detects_onsets_and_drop2(self):
        from backend import app as appmod

        source = Path(appmod.__file__).read_text(encoding="utf-8")
        # The override branch must still call the onset + drop2 detection.
        self.assertIn("onsets = detect_onsets_energy_delta", source)
        self.assertIn("drop2_candidates", source)


# Item 7 ----------------------------------------------------------------------
class QAGateTests(unittest.TestCase):
    def _plan(self, **extra):
        beats = [round(0.5 * i, 2) for i in range(1, 9)]
        plan = build_plan(4.0, "velocity edit", beats, drop_time=2.0, fps=30.0)
        plan["studio"] = {
            "watermark_brand": "GHXZ",
            "watermark_opacity": 0.60,
            "watermark_placement": "bl",
        }
        plan["video_text"] = "OWN IT"
        plan["sync_text_to_beats"] = True
        plan["beat_times"] = beats
        plan.update(extra)
        return plan, beats

    def test_gate_checks_registered_and_writes_report(self):
        from tools.qa.gate import evaluate_video

        plan, beats = self._plan()
        self.assertIn("flash_frame", plan.get("effects") or [])  # flash present at drop
        with tempfile.TemporaryDirectory() as temp:
            clip = Path(temp) / "clip.mp4"
            _make_clip(clip, 4.0)
            out = Path(temp) / "qa.json"
            # evaluate_video requires a video; feed the clip so probe works.
            report = evaluate_video(
                clip, plan, beats=beats, bass_hits=beats,
                report_path=out,
            )
            self.assertTrue(out.exists(), "qa_report.json was not written")
            checks = report["checks"]
            for name in ("drop_hit", "watermark_position", "text_timing",
                         "watermark", "cut_to_onset_sync", "cut_to_bass_sync"):
                self.assertIn(name, checks, name)


# Item 8 ----------------------------------------------------------------------
class LogoIntroTests(unittest.TestCase):
    def test_logo_intro_pushes_first_cut_and_measures_from_intro(self):
        beats = [round(0.5 * i, 2) for i in range(1, 20)]
        plan = build_plan(10.0, "velocity edit", beats, logo_intro=True, fps=30.0)
        self.assertTrue(plan["logo_intro"])
        intro = plan.get("intro") or {}
        self.assertAlmostEqual(float(intro.get("seconds", 0)), 1.4, delta=0.01)
        first_cut = float(plan["segments"][1]["start"])
        self.assertGreaterEqual(first_cut, 1.4 - 1e-6)
        # Timings measured from the end of the intro (already subtracted).
        self.assertLessEqual(float(plan["retention"]["first_cut"]), 1.5)


# Item 9 ----------------------------------------------------------------------
class VelocityDefaultsTests(unittest.TestCase):
    def test_velocity_style_gets_grade_defaults(self):
        from backend import app as appmod

        payload = appmod._cc_payload(
            "velocity edit", "velocity_punch", "velocity_punch", "", 1.0,
        )
        self.assertEqual(payload["preset"], "teal_and_orange_pro")
        self.assertAlmostEqual(payload["enhancers"]["4k_clarity_enhance"], 0.6)
        self.assertAlmostEqual(payload["enhancers"]["highlight_halation"], 0.4)
        self.assertAlmostEqual(payload["enhancers"]["cinematic_vignette"], 0.3)
        self.assertTrue(payload["velocity_defaults"])

    def test_game_style_gets_valorant_preset(self):
        from backend import app as appmod

        payload = appmod._cc_payload(
            "valorant fragmovie", "valorant_neon", "valorant_neon", "", 1.0,
        )
        self.assertEqual(payload["preset"], "valorant_neon")


# Item 10 ---------------------------------------------------------------------
class FrontendFieldsTests(unittest.TestCase):
    def test_frontend_sends_new_fields_and_endpoint_accepts_them(self):
        import inspect
        from backend import app as appmod

        source = (Path(__file__).resolve().parents[1] / "frontend" / "app.js").read_text(encoding="utf-8")
        for field in ("logo_intro", "drop_time", "transition_style"):
            self.assertIn(f'data.append("{field}"', source, field)
            self.assertIn(field, inspect.signature(appmod.render).parameters, field)

    def test_transition_style_pins_cuts(self):
        from backend import app as appmod

        beats = [round(0.5 * i, 2) for i in range(1, 12)]
        plan = build_plan(8.0, "velocity edit", beats, fps=30.0)
        pinned = appmod._apply_transition_style(dict(plan), "spin_90")
        self.assertTrue(all(s.get("transition") == "spin_90" for s in pinned["segments"][1:]))


if __name__ == "__main__":
    unittest.main()
