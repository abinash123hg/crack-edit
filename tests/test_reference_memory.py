"""Tests for reference/memory.py — the reference-edit style memory.

The pure helpers run everywhere; the analysis test builds a synthetic 3-shot
clip with ffmpeg and is skipped when ffmpeg is missing.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from reference import memory


def _profile(**overrides):
    base = {
        "id": "t",
        "file": "t.mp4",
        "transcript": "",
        "duration": 18.0,
        "width": 720,
        "height": 1280,
        "fps": 30.0,
        "portrait": True,
        "megapixels": 0.92,
        "video_codec": "h264",
        "has_audio": True,
        "cut_count": 18,
        "cuts": [],
        "cut_scores": [],
        "shot_stats": {"count": 18, "min": 0.2, "max": 2.0, "mean": 1.0, "median": 0.9},
        "flash_frames": 0,
        "cuts_per_second": 1.0,
        "first_cut": 0.8,
        "colour": None,
        "first_cut_ok": True,
        "gap_stats": {"count": 17},
        "gap_median": 0.9,
        "gap_regularity": 0.5,
        "dialogue_driven": False,
        "bpm": 145,
        "beat_confidence": 0.6,
        "beat_count": 40,
        "beat_sync": 0.7,
        "strong_beat_sync": 0.05,
        "bass_sync": 0.7,
        "strong_beat_coverage": 0.8,
        "drops": [],
        "planner_cut_points": [],
        "cut_to_beat_offset_ms": 30.0,
    }
    base.update(overrides)
    return base


class MatchRateTests(unittest.TestCase):
    def test_exact_hits(self):
        self.assertEqual(memory._match_rate([1.0, 2.0, 3.0], [1.0, 2.0, 3.0], 0.08), 1.0)

    def test_tolerance_is_inclusive(self):
        self.assertEqual(memory._match_rate([1.04], [1.0], 0.08), 1.0)
        self.assertEqual(memory._match_rate([1.2], [1.0], 0.08), 0.0)

    def test_empty_inputs_are_zero(self):
        self.assertEqual(memory._match_rate([], [1.0], 0.08), 0.0)
        self.assertEqual(memory._match_rate([1.0], [], 0.08), 0.0)


class SummaryTests(unittest.TestCase):
    def test_dialogue_refs_do_not_set_pacing(self):
        """Three slow dialogue refs and one fast music ref: use the music ref."""
        slow = [_profile(id=f"d{i}", transcript="line", cuts_per_second=0.5,
                         shot_stats={"count": 5, "min": 1.0, "max": 5.0,
                                     "mean": 3.0, "median": 2.5},
                         dialogue_driven=True) for i in range(3)]
        fast = _profile(id="m", cuts_per_second=1.4,
                        shot_stats={"count": 20, "min": 0.2, "max": 2.0,
                                    "mean": 0.7, "median": 0.6})
        summary = memory.summarise([*slow, fast])
        self.assertEqual(summary["music_refs"], 1)
        self.assertEqual(summary["dialogue_refs"], 3)
        self.assertEqual(summary["music_cuts_per_second"], 1.4)
        self.assertEqual(summary["music_avg_shot_seconds"], 0.7)
        # 18 s / 0.7 s is 26 cuts, clamped to the 12-clip media limit.
        self.assertEqual(summary["shots"], 12)

    def test_no_references_is_empty(self):
        self.assertEqual(memory.summarise([]), {})


class SettingsTests(unittest.TestCase):
    def test_dense_music_edit_gets_velocity_punch(self):
        settings = memory.to_edit_settings({"music_cuts_per_second": 1.1,
                                           "target_seconds": 18.0, "shots": 12})
        self.assertEqual(settings["style"], "velocity_punch")
        self.assertEqual(settings["pacing_density"], "dense")
        self.assertEqual(settings["cut_on"], "strong_beats")

    def test_very_dense_edit_gets_amv_pacing(self):
        settings = memory.to_edit_settings({"music_cuts_per_second": 1.4,
                                           "target_seconds": 16.0, "shots": 12})
        self.assertEqual(settings["style"], "anime_amv")
        self.assertEqual(settings["pacing_density"], "very_dense")

    def test_sparse_edit_gets_cinematic(self):
        """A slow rate must not inherit a default shot length and read as dense."""
        settings = memory.to_edit_settings({"music_cuts_per_second": 0.2,
                                           "target_seconds": 30.0, "shots": 6})
        self.assertEqual(settings["style"], "cinematic_luxury")
        self.assertEqual(settings["pacing_density"], "moderate_sparse")

    def test_max_shot_is_bounded(self):
        settings = memory.to_edit_settings({"music_avg_shot_seconds": 5.0})
        self.assertLessEqual(settings["max_shot_seconds"], 2.5)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg required")
class AnalyzeReferenceTests(unittest.TestCase):
    def _three_shot_clip(self, folder: Path) -> Path:
        out = folder / "three_shots.mp4"
        # Solid colours score inconsistently on ffmpeg's scene detector; three
        # visually distinct sources give two unambiguous hard cuts at 1 s and 2 s.
        cmd = [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", "mandelbrot=s=320x240:r=30",
            "-f", "lavfi", "-i", "testsrc=s=320x240:r=30",
            "-f", "lavfi", "-i", "smptebars=s=320x240:r=30",
            "-filter_complex",
            "[0:v]trim=duration=1,setpts=PTS-STARTPTS[a];"
            "[1:v]trim=duration=1,setpts=PTS-STARTPTS[b];"
            "[2:v]trim=duration=1,setpts=PTS-STARTPTS[c];"
            "[a][b][c]concat=n=3:v=1:a=0[v]",
            "-map", "[v]", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(out),
        ]
        subprocess.run(cmd, check=True, capture_output=True, timeout=120)
        return out

    def test_hard_cuts_are_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            clip = self._three_shot_clip(Path(tmp))
            profile = memory.analyze_reference(clip)
        self.assertAlmostEqual(profile["duration"], 3.0, delta=0.15)
        self.assertEqual(profile["cut_count"], 2)
        self.assertEqual(profile["width"], 320)
        self.assertFalse(profile["portrait"])
        self.assertFalse(profile["has_audio"])
        self.assertEqual(profile["shot_stats"]["count"], 3)
        for cut, expected in zip(profile["cuts"], (1.0, 2.0)):
            self.assertAlmostEqual(cut, expected, delta=0.12)
        self.assertEqual(profile["dialogue_driven"], False)


class TranscriptTests(unittest.TestCase):
    def test_transcripts_stored_and_loadable(self):
        for ref_id in ("ref01_spiderman_dialogue", "ref02_cap_hero_dialogue",
                       "ref03_i_will_find_you"):
            payload = memory.load_transcript(ref_id)
            self.assertIsNotNone(payload, ref_id)
            self.assertIn("segments", payload)

    def test_dialogue_stats_counts(self):
        payload = memory.load_transcript("ref02_cap_hero_dialogue")
        stats = memory.dialogue_stats(payload)
        self.assertEqual(stats["segments"], 5)
        self.assertEqual(stats["words"], 23)
        self.assertGreater(stats["words_per_second"], 0)
        self.assertGreater(stats["median_segment_seconds"], 0)

    def test_dialogue_stats_empty(self):
        self.assertEqual(memory.dialogue_stats(None), None)
        empty = memory.dialogue_stats({"segments": []})
        self.assertEqual(empty["segments"], 0)


class StyleTests(unittest.TestCase):
    def test_style_vote_majority(self):
        profiles = [
            _profile(id="a", style={"watermark_text": "GNMS EDITZ",
                                    "text_style": "impact"}),
            _profile(id="b", style={"watermark_text": "GNMS EDITZ",
                                    "text_style": "impact"}),
            _profile(id="c", style={"watermark_text": "X",
                                    "text_style": "gold_luxe"}),
        ]
        target = memory.style_target(profiles)
        self.assertEqual(target["watermark_text"], "GNMS EDITZ")
        self.assertEqual(target["text_style"], "impact")

    def test_edit_settings_watermark_brand(self):
        profiles = [_profile(id="a", style={"watermark_text": "GNMS EDITZ"})]
        summary = memory.summarise(profiles)
        settings = memory.to_edit_settings(summary)
        self.assertEqual(settings["watermark_brand"], "GNMS EDITZ")

    def test_stored_refs_have_style(self):
        stored = memory.load_references()
        refs = stored.get("references", [])
        self.assertGreater(len(refs), 0)
        for ref in refs:
            self.assertIn("style", ref)
            self.assertIsNotNone(ref["style"])


if __name__ == "__main__":
    unittest.main()
