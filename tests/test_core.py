import unittest

from backend.core.planner import build_plan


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
        expected = (
            "dot_reveal",
            "locked_on",
            "huge_strike",
            "lineup",
            "glass_widgets",
            "rabbit_hole",
            "pause_point",
            "apple_toggles",
            "messages",
            "swipe",
            "shortcut_rain",
            "check_pills",
            "led_sign",
            "reel_frame",
        )
        for effect in expected:
            self.assertIn(effect, effects)

    def test_new_v03_effects(self):
        prompt = (
            "camera punch whip pan kinetic type depth reveal organic "
            "tactile soft glow impact flash lens blur"
        )
        effects = build_plan(12, prompt, [1, 2, 3])["effects"]
        for effect in (
            "camera_punch",
            "whip_pan",
            "kinetic_type",
            "depth_reveal",
            "organic_motion",
            "tactile",
            "soft_glow",
            "impact_flash",
            "lens_blur",
        ):
            self.assertIn(effect, effects)

    def test_older_creator_effect_aliases_are_supported(self):
        effects = build_plan(
            10,
            "backdrop-word spotlight lean-in match-cut slow-push wave-trim",
            [1, 2, 3],
        )["effects"]
        for effect in (
            "backdrop_word",
            "spotlight",
            "lean_in",
            "match_cut",
            "slow_push",
            "wave_trim",
        ):
            self.assertIn(effect, effects)


if __name__ == "__main__":
    unittest.main()
