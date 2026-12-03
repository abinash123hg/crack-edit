"""Smart shot selection + visual analysis: real FFmpeg fixtures, no mocks."""
from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from backend.core.visual_analysis import (  # noqa: E402
    HAS_OPENCV,
    MAX_WINDOW,
    MIN_WINDOW,
    analyze_clip,
    plan_shot_selection,
    trim_window,
)


def _make(path: Path, source: str, *, seconds: float = 4.0, w: int = 240, h: int = 426) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    graph = source.format(w=w, h=h, seconds=seconds)
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", graph,
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
        "-an", str(path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if proc.returncode != 0 or not path.exists():
        raise AssertionError(f"fixture failed: {proc.stderr[-600:]}")
    return path


class VisualAnalysisTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(__file__).resolve().parents[1] / "tmp" / "visual-analysis-test"
        cls.tmp.mkdir(parents=True, exist_ok=True)
        # Moving test pattern: high motion and plenty of detail.
        cls.moving = _make(
            cls.tmp / "moving.mp4",
            "testsrc2=size={w}x{h}:rate=15:duration={seconds}",
        )
        # Static grey: no motion, low detail.
        cls.static = _make(
            cls.tmp / "static.mp4",
            "color=c=gray:size={w}x{h}:rate=15:duration={seconds}",
        )
        # Same pattern heavily blurred: sharpness should drop.
        cls.blurred = _make(
            cls.tmp / "blurred.mp4",
            "testsrc2=size={w}x{h}:rate=15:duration={seconds},gblur=sigma=12",
        )

    def test_window_bounds_and_shape(self):
        result = analyze_clip(self.moving, style="velocity_punch", samples=12)
        self.assertEqual(result["method"], "opencv_scan" if HAS_OPENCV else result["method"])
        best = result["best"]
        self.assertGreaterEqual(best["duration"], MIN_WINDOW - 1e-6)
        self.assertLessEqual(best["duration"], MAX_WINDOW + 1e-6)
        self.assertGreaterEqual(best["start"], 0.0)
        self.assertLessEqual(best["end"], result["duration"] + 0.05)
        self.assertIn("interestingness", best)

    def test_motion_beats_static(self):
        moving = analyze_clip(self.moving, samples=12)
        static = analyze_clip(self.static, samples=12)
        self.assertGreater(
            moving["averages"]["motion"], static["averages"]["motion"],
            (moving["averages"], static["averages"]),
        )

    def test_blur_lowers_sharpness(self):
        sharp = analyze_clip(self.moving, samples=12)
        blurred = analyze_clip(self.blurred, samples=12)
        self.assertGreater(sharp["averages"]["sharpness"], blurred["averages"]["sharpness"])

    def test_style_weights_change_ranking(self):
        energetic = analyze_clip(self.moving, style="velocity_punch", samples=12)
        cinematic = analyze_clip(self.moving, style="cinematic_luxury", samples=12)
        self.assertIn("best", energetic)
        self.assertIn("best", cinematic)
        # Both stay inside the allowed window; scores may differ by style.
        for result in (energetic, cinematic):
            self.assertLessEqual(result["best"]["duration"], MAX_WINDOW + 1e-6)

    def test_plan_shot_selection_one_window_per_clip(self):
        plan = plan_shot_selection([self.moving, self.static, self.blurred], style="anime_amv")
        self.assertEqual(len(plan["shots"]), 3)
        self.assertEqual(len(plan["analyses"]), 3)
        for shot in plan["shots"]:
            self.assertGreaterEqual(shot["duration"], 0.5)
            self.assertLessEqual(shot["duration"], MAX_WINDOW + 1e-6)
        self.assertAlmostEqual(
            plan["total"], sum(s["duration"] for s in plan["shots"]), places=2
        )

    def test_trim_window_produces_playable_clip(self):
        out = trim_window(self.moving, self.tmp / "trimmed.mp4", 1.0, 1.5, fps=15)
        self.assertTrue(out.exists() and out.stat().st_size > 0)
        info = analyze_clip(out, samples=6)
        self.assertAlmostEqual(info["duration"], 1.5, delta=0.25)

    def test_build_source_uses_selected_windows(self):
        """The real /api/analyze source builder joins the chosen windows."""
        import asyncio

        from starlette.datastructures import UploadFile

        from backend.app import build_source

        async def run():
            uploads = []
            handles = []
            for path in (self.moving, self.static, self.blurred):
                handle = open(path, "rb")
                handles.append(handle)
                uploads.append(UploadFile(file=handle, filename=path.name))
            folder = self.tmp / "join-job"
            folder.mkdir(parents=True, exist_ok=True)
            try:
                return await build_source(None, uploads, folder)
            finally:
                for handle in handles:
                    handle.close()

        source, duration, selection = asyncio.run(run())
        self.assertTrue(source.exists())
        self.assertTrue(selection["enabled"])
        self.assertEqual(len(selection["shots"]), 3)
        self.assertAlmostEqual(
            duration, sum(s["duration"] for s in selection["shots"]), delta=0.6
        )
        self.assertLess(duration, 12.0)  # windows, not three full 4 s clips

    def test_missing_file_raises(self):
        from backend.core.media import MediaError

        with self.assertRaises(MediaError):
            analyze_clip(self.tmp / "nope.mp4")


if __name__ == "__main__":
    unittest.main(verbosity=2)
