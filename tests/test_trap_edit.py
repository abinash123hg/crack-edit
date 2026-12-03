"""Tests for backend.core.trap_edit."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from _fx import assert_graph_ok, make_clip

from backend.core import trap_edit
from backend.core.filter_utils import FilterError


class TrapEditTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.clip = make_clip(self.tmp / "in.mp4", seconds=1.0)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_graph_shape(self):
        graph = trap_edit.trap_edit(
            {"beat_time": 0.4, "duration": 1.0, "slow_speed": 0.1, "ramp": 0.15}
        )
        self.assertIn("trim=start=0:end=0.400", graph)
        self.assertIn("setpts=(PTS-STARTPTS)/0.1000", graph)
        self.assertIn("trim=start=0.400:end=0.550", graph)
        self.assertIn("trim=start=0.550", graph)
        self.assertIn("concat=n=3", graph)

    def test_render(self):
        graph = trap_edit.trap_edit(
            {"beat_time": 0.4, "duration": 1.0, "slow_speed": 0.25, "ramp": 0.2}
        )
        assert_graph_ok(self, graph, self.tmp / "trap.mp4", inputs=[self.clip])

    def test_fit_compensates_the_tail(self):
        graph = trap_edit.trap_edit(
            {
                "beat_time": 0.8,
                "duration": 2.0,
                "slow_speed": 0.25,
                "ramp": 0.2,
                "fit": True,
            }
        )
        # tail_in=1.0s must fit into tail_out=0.4s → 2.5x speed-up.
        self.assertIn("setpts=(PTS-STARTPTS)/2.500000", graph)
        self.assertIn("concat=n=3", graph)

    def test_rejects_bad_params(self):
        with self.assertRaises(FilterError):
            trap_edit.trap_edit({})
        with self.assertRaises(FilterError):
            trap_edit.trap_edit(
                {"beat_time": 0.9, "duration": 0.95, "ramp": 0.5}
            )


if __name__ == "__main__":
    unittest.main()
