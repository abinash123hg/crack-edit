import unittest

from backend.core.planner import build_plan


class PlannerTests(unittest.TestCase):
    def test_duration_is_capped(self):
        self.assertLessEqual(build_plan(29.5, "cinematic", [])["duration"], 30)

    def test_beat_prompt_creates_cuts(self):
        plan = build_plan(10, "fast beat sync reel", [1, 2, 3, 4])
        self.assertEqual(plan["beat_cuts"], [1, 2, 3, 4])
        self.assertGreater(len(plan["segments"]), 1)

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

    def test_tiny_duration_still_has_segment(self):
        self.assertEqual(len(build_plan(0.1, "fast", [])["segments"]), 1)


if __name__ == "__main__":
    unittest.main()
