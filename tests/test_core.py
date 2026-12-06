import unittest
from pathlib import Path

from backend.core.planner import build_plan, validate_edit_plan
from backend.core.pro_pipeline import is_valid_vertical_resolution
from backend.core.media import MediaError
from backend.core.media import snap_duration_to_beat
from backend.core.speed_ramp import generate_bezier_speed_ramp_filter, cubic_bezier_ease
from backend.core.camera_fx import build_ae_camera_rig_filter
from backend.core.render import build_master_viral_filtergraph
from backend.core.text_templates import build_text_filtergraph, list_templates, needs_subject_mask


class PlannerTests(unittest.TestCase):
    def test_duration_is_capped(self):
        self.assertLessEqual(build_plan(59.5, "cinematic", [])["duration"], 60)

    def test_60_second_duration_is_supported(self):
        self.assertEqual(build_plan(59.5, "cinematic", [])["duration"], 59.5)

    def test_beat_prompt_creates_cuts(self):
        plan = build_plan(10, "fast beat sync reel", [1, 2, 3, 4])
        self.assertEqual(plan["beat_cuts"], [1, 2, 3, 4])
        self.assertGreater(len(plan["segments"]), 1)

    def test_prompt_selects_professional_transition(self):
        self.assertEqual(build_plan(10, "beat sync cross dissolve", [1, 2, 3])["transition"], "dissolve")
        self.assertEqual(build_plan(10, "beat sync wipe", [1, 2, 3])["transition"], "wipe")

    def test_effects_are_selected(self):
        plan = build_plan(8, "cinematic punch zoom sharpen fade out", [])
        for effect in ("subtle_punch_zoom", "contrast", "sharpen", "fade_out"):
            self.assertIn(effect, plan["effects"])

    def test_zoom_out_does_not_enable_zoom_in(self):
        effects = build_plan(8, "zoom out slowly", [])["effects"]
        self.assertIn("zoom_out", effects)
        self.assertNotIn("subtle_punch_zoom", effects)

    def test_title_parsing(self):
        self.assertEqual(build_plan(8, "title: 'AIFLUX'", [])["title"], "AIFLUX")
        self.assertEqual(build_plan(8, 'title "Hello World"', [])["title"], "Hello World")

    def test_tiny_duration_still_has_segment(self):
        self.assertEqual(len(build_plan(0.1, "fast", [])["segments"]), 1)

    def test_creator_effect_names_are_prompt_selectable(self):
        prompt = (
            "dot-reveal locked-on huge-strike lineup glass-widgets rabbit-hole "
            "pause-point apple-toggles messages swipe shortcut-rain check-pills "
            "led-sign reel-frame"
        )
        effects = build_plan(10, prompt, [])["effects"]
        for effect in (
            "dot_reveal", "locked_on", "huge_strike", "lineup", "glass_widgets",
            "rabbit_hole", "pause_point", "apple_toggles", "messages", "swipe",
            "shortcut_rain", "check_pills", "led_sign", "reel_frame",
        ):
            self.assertIn(effect, effects)

    def test_new_creator_effects(self):
        prompt = "camera punch whip pan kinetic type depth reveal organic tactile soft glow impact flash lens blur"
        effects = build_plan(12, prompt, [1, 2, 3])["effects"]
        for effect in ("camera_punch", "whip_pan", "kinetic_type", "depth_reveal", "organic_motion", "tactile", "soft_glow", "impact_flash", "lens_blur"):
            self.assertIn(effect, effects)

    def test_older_creator_effect_aliases_are_supported(self):
        effects = build_plan(10, "backdrop-word spotlight lean-in match-cut slow-push wave-trim", [1, 2, 3])["effects"]
        for effect in ("backdrop_word", "spotlight", "lean_in", "match_cut", "slow_push", "wave_trim"):
            self.assertIn(effect, effects)

    def test_clip_duration_snaps_down_to_full_beats(self):
        self.assertEqual(snap_duration_to_beat(5.9, 0.5), 5.5)
        self.assertEqual(snap_duration_to_beat(5.2, 0.5), 5.0)

    def test_clip_duration_never_expands(self):
        self.assertEqual(snap_duration_to_beat(0.3, 0.5), 0.3)


class ValidationTests(unittest.TestCase):
    def test_valid_plan_is_accepted(self):
        plan = build_plan(8, "cinematic", [])
        self.assertEqual(validate_edit_plan(plan, 8)["duration"], 8)

    def test_plan_cannot_exceed_source_duration(self):
        plan = build_plan(9, "cinematic", [])
        with self.assertRaises(MediaError):
            validate_edit_plan(plan, 8)

    def test_plan_rejects_non_finite_boundaries(self):
        plan = build_plan(8, "cinematic", [])
        plan["segments"][0]["end"] = float("nan")
        with self.assertRaises(MediaError):
            validate_edit_plan(plan, 8)

    def test_plan_rejects_unknown_effects(self):
        plan = build_plan(8, "cinematic", [])
        plan["effects"].append("arbitrary_filter")
        with self.assertRaises(MediaError):
            validate_edit_plan(plan, 8)

    def test_low_ram_portrait_export_passes_resolution_check(self):
        self.assertTrue(is_valid_vertical_resolution(480, 854))

    def test_landscape_or_too_small_export_fails_resolution_check(self):
        self.assertFalse(is_valid_vertical_resolution(854, 480))
        self.assertFalse(is_valid_vertical_resolution(320, 568))

    def test_plan_rejects_non_string_transition(self):
        plan = build_plan(8, "cinematic", [])
        plan["transition"] = []
        with self.assertRaises(MediaError):
            validate_edit_plan(plan, 8)


class SpeedRampTests(unittest.TestCase):
    def test_speed_ramp_prompt_builds_eased_keyframes(self):
        plan = build_plan(10, "phonk beat sync with smooth speed ramping", [1, 2, 3])
        ramp = plan["speed_ramp"]
        self.assertTrue(ramp["enabled"])
        self.assertEqual(ramp["keyframes"][0], {"time": 0.0, "speed": 1.0})
        self.assertEqual(ramp["keyframes"][-1], {"time": 1.0, "speed": 1.0})
        self.assertTrue(any(point["speed"] > 1.0 for point in ramp["keyframes"]))
        self.assertTrue(any(point["speed"] < 1.0 for point in ramp["keyframes"]))

    def test_speed_ramp_keyframes_survive_plan_validation(self):
        plan = build_plan(10, "smooth speed ramp", [])
        checked = validate_edit_plan(plan, 10)
        self.assertEqual(checked["speed_ramp"]["keyframes"], plan["speed_ramp"]["keyframes"])

    def test_speed_ramp_rejects_out_of_range_speed(self):
        plan = build_plan(10, "smooth speed ramp", [])
        plan["speed_ramp"]["keyframes"][2]["speed"] = 8.0
        with self.assertRaises(MediaError):
            validate_edit_plan(plan, 10)

    def test_speed_ramp_rejects_unsorted_keyframes(self):
        plan = build_plan(10, "smooth speed ramp", [])
        plan["speed_ramp"]["keyframes"][2]["time"] = 0.1
        with self.assertRaises(MediaError):
            validate_edit_plan(plan, 10)

    def test_cubic_bezier_ease_bounds(self):
        self.assertAlmostEqual(cubic_bezier_ease(0.0), 0.0)
        self.assertAlmostEqual(cubic_bezier_ease(1.0), 1.0)
        self.assertGreater(cubic_bezier_ease(0.5), 0.4)
        self.assertLess(cubic_bezier_ease(0.5), 0.6)

    def test_generate_bezier_speed_ramp_filter_syntax(self):
        filt = generate_bezier_speed_ramp_filter([1.0, 2.5], enable_optical_flow=True)
        self.assertIn("setpts=", filt)
        self.assertIn("minterpolate=", filt)
        self.assertIn("tmix=", filt)
        # 1/2.4 ≈ 0.417 appears as the fast-speed multiplier
        self.assertIn("0.417", filt)

    def test_generate_bezier_empty_beats(self):
        filt = generate_bezier_speed_ramp_filter([], enable_optical_flow=False)
        self.assertIn("setpts=", filt)
        self.assertNotIn("minterpolate", filt)


class CameraFxTests(unittest.TestCase):
    def test_camera_rig_pulse_mode(self):
        filt = build_ae_camera_rig_filter([1.2, 3.0], zoom_mode="pulse_in_out")
        self.assertIn("scale=", filt)
        self.assertIn("crop=", filt)
        self.assertIn("cos(2*PI*t/3.0)", filt)

    def test_camera_rig_no_beats(self):
        filt = build_ae_camera_rig_filter([], zoom_mode="zoom_in")
        self.assertIn("scale=", filt)


class ViralFiltergraphTests(unittest.TestCase):
    def test_master_filtergraph_contains_watermark(self):
        graph = build_master_viral_filtergraph([1.0], watermark_text="TEST BRAND")
        self.assertIn("drawtext=", graph)
        self.assertIn("TEST BRAND", graph)
        self.assertIn("1080:1920", graph)
        self.assertIn("fps=60", graph)

    def test_master_filtergraph_rgb_split(self):
        graph = build_master_viral_filtergraph([0.5, 1.5])
        self.assertIn("rgbashift=", graph)


class TextTemplateTests(unittest.TestCase):
    def test_list_templates(self):
        items = list_templates()
        self.assertGreaterEqual(len(items), 8)
        ids = {t["id"] for t in items}
        self.assertIn("royal_gold", ids)
        self.assertIn("kinetic_viral_pop", ids)

    def test_build_filtergraph_basic(self):
        graph = build_text_filtergraph("HELLO", template_id="royal_gold")
        self.assertIn("[0:v]", graph)
        self.assertIn("[vtext]", graph)
        self.assertIn("drawtext=", graph)
        self.assertIn("HELLO", graph)

    def test_per_word_kinetic(self):
        graph = build_text_filtergraph(
            "ONE TWO THREE",
            template_id="kinetic_viral_pop",
            beat_times=[0.5, 1.0, 1.5, 2.0],
            sync_to_beats=True,
            duration=5.0,
        )
        self.assertIn("enable=", graph)
        self.assertIn("ONE", graph)
        self.assertIn("TWO", graph)

    def test_needs_subject_mask(self):
        self.assertTrue(needs_subject_mask("behind_subject_3d", "center_3d"))
        self.assertTrue(needs_subject_mask("royal_gold", "behind_subject"))
        self.assertFalse(needs_subject_mask("royal_gold", "center_3d"))


    def test_detect_drops_synthetic(self):
        import wave, numpy as np, tempfile, os
        sr = 22050
        dur = 12.0
        t = np.arange(int(sr * dur)) / sr
        sig = np.where(t < 8.0, 0.02 * np.random.RandomState(1).randn(len(t)),
                       0.2 * np.random.RandomState(2).randn(len(t)))
        pcm = (sig * 32767).astype(np.int16)
        fd, path = tempfile.mkstemp(suffix=".wav")
        os.close(fd)
        with wave.open(path, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
            w.writeframes(pcm.tobytes())
        try:
            from backend.core import audio
            drops = audio.detect_drops(Path(path), dur)
            self.assertTrue(len(drops) >= 1)
            self.assertAlmostEqual(drops[0], 8.0, delta=0.3)
        finally:
            os.unlink(path)


if __name__ == "__main__":
    unittest.main()
