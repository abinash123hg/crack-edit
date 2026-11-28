import unittest

from backend.core.planner import build_plan


class PlannerTests(unittest.TestCase):
    def test_duration_is_capped(self):
        plan = build_plan(29.5, "cinematic", [])
        self.assertLessEqual(plan["duration"], 30)

    def test_beat_prompt_creates_cuts(self):
        plan = build_plan(10, "fast beat sync reel", [1, 2, 3, 4])
        self.assertEqual(plan["beat_cuts"], [1, 2, 3, 4])
        self.assertGreater(len(plan["segments"]), 1)

    def test_zoom_and_cinematic_effects(self):
        plan = build_plan(8, "cinematic punch zoom sharpen fade out", [])
        self.assertIn("subtle_punch_zoom", plan["effects"])
        self.assertIn("contrast", plan["effects"])
        self.assertIn("sharpen", plan["effects"])
        self.assertIn("fade_out", plan["effects"])

    def test_title_parsing(self):
        plan = build_plan(8, "title: 'AIFLUX'", [])
        self.assertEqual(plan["title"], "AIFLUX")

    def test_tiny_duration_still_has_segment(self):
        plan = build_plan(0.1, "fast", [])
        self.assertEqual(len(plan["segments"]), 1)


if __name__ == "__main__":
    unittest.main()
