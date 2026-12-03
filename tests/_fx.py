"""Shared helpers for the effect-module tests: real FFmpeg validation."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Iterable, Sequence

# ``python tests/test_x.py`` puts only tests/ on sys.path; make ``backend`` importable.
_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

WIDTH, HEIGHT, FPS = 256, 456, 15
CLIP_SECONDS = 0.6


def make_clip(path: Path, *, seconds: float = CLIP_SECONDS, color: str = "red",
              width: int = WIDTH, height: int = HEIGHT, fps: int = FPS) -> Path:
    """Render a tiny deterministic clip with ffmpeg's lavfi sources."""
    path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", f"color=c={color}:s={width}x{height}:r={fps}:d={seconds}",
        "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-shortest", str(path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if proc.returncode != 0 or not path.exists():
        raise AssertionError(f"fixture clip failed: {proc.stderr[-800:]}")
    return path


def make_png(path: Path, *, width: int = 120, height: int = 120,
             color: str = "white") -> Path:
    """Write a tiny PNG (logo / matte / flare input)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", f"color=c={color}:s={width}x{height}:d=1",
        "-frames:v", "1", str(path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if proc.returncode != 0 or not path.exists():
        raise AssertionError(f"fixture png failed: {proc.stderr[-800:]}")
    return path


def run_graph(
    graph: str,
    output: Path,
    *,
    inputs: Sequence[Path] = (),
    extra_input_args: Sequence[Iterable[str]] = (),
    map_label: str = "vout",
    duration: float | None = CLIP_SECONDS,
) -> subprocess.CompletedProcess:
    """Run a filter_complex graph end to end; return the finished process."""
    output.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
    for index, item in enumerate(inputs):
        args: list[str] = []
        if index < len(extra_input_args):
            args = list(extra_input_args[index])
        cmd.extend(args)
        cmd.extend(["-i", str(item)])
    cmd.extend(["-filter_complex", graph, "-map", f"[{map_label}]",
                "-frames:v", "8", "-c:v", "libx264", "-preset", "ultrafast",
                "-pix_fmt", "yuv420p", str(output)])
    return subprocess.run(cmd, capture_output=True, text=True, timeout=180)


def assert_graph_ok(testcase, graph: str, output: Path, **kwargs) -> None:
    """Assert the graph runs in FFmpeg and produced a non-empty file."""
    proc = run_graph(graph, output, **kwargs)
    testcase.assertEqual(
        proc.returncode, 0, msg=f"ffmpeg rejected the graph:\n{graph}\n{proc.stderr[-1500:]}"
    )
    testcase.assertTrue(output.exists() and output.stat().st_size > 0)
