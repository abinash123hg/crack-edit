"""Particle generators (rain, snow, sparks, dust, confetti).

Frames are pre-rendered as an RGBA PNG sequence with Pillow and overlaid on the
video, which keeps the effect CPU-only and deterministic.  Each function
returns ``{"graph", "frames_dir", "fps", "count"}``; feed the sequence to
FFmpeg with ``-framerate <fps> -i <frames_dir>/%04d.png`` and map the extra
input to ``[1:v]`` (or ``frames_label``).
"""
from __future__ import annotations

import math
import random
from pathlib import Path
from typing import Any, Callable, Mapping

from .filter_utils import FilterError, clamp, coerce_params, graph

__all__ = ["confetti", "dust_motes", "rain", "snow", "sparks"]

_COLORS = {
    "white": (255, 255, 255),
    "gold": (255, 210, 80),
    "red": (255, 70, 70),
    "blue": (90, 160, 255),
    "green": (90, 255, 160),
    "pink": (255, 120, 200),
}


def _params(params: Mapping[str, Any] | None, default_count: int) -> dict[str, Any]:
    p = coerce_params(params)
    if not p.get("workdir"):
        raise FilterError("particles need a workdir to write their PNG sequence.")
    p["workdir"] = Path(p["workdir"])
    p["width"] = int(clamp(p.get("width", 1080), 16, 2160, "width"))
    p["height"] = int(clamp(p.get("height", 1920), 16, 3840, "height"))
    p["fps"] = int(clamp(p.get("fps", 15), 6, 60, "fps"))
    p["duration"] = clamp(p.get("duration", 3.0), 0.2, 30.0, "duration")
    p["count"] = int(clamp(p.get("count", default_count), 1, 400, "count"))
    p["seed"] = int(clamp(p.get("seed", 7), 0, 10**6, "seed"))
    p["label"] = str(p.get("frames_label") or "1:v").strip("[]")
    p["out_label"] = str(p.get("out_label") or "vout").strip("[]")
    p["in_label"] = str(p.get("in_label") or "0:v").strip("[]")
    return p


def _write_sequence(
    name: str,
    p: Mapping[str, Any],
    draw: Callable[[Any, Any, float], None],
) -> dict[str, Any]:
    try:
        from PIL import Image, ImageDraw
    except ImportError as exc:  # pragma: no cover - Pillow is optional
        raise FilterError("Particles need Pillow to generate frames.") from exc

    width, height, fps = p["width"], p["height"], p["fps"]
    count = max(2, int(round(p["duration"] * fps)))
    folder = Path(p["workdir"]) / name
    folder.mkdir(parents=True, exist_ok=True)
    rng = random.Random(p["seed"])
    state = {"rng": rng, "width": width, "height": height, "count": p["count"]}
    for index in range(count):
        image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        painter = ImageDraw.Draw(image)
        draw(painter, state, index / float(fps))
        image.save(folder / f"{index:04d}.png")
    return {
        "graph": graph(
            f"[{p['in_label']}]format=yuv420p[pt_base]",
            f"[{p['label']}]format=rgba[pt_layer]",
            f"[pt_base][pt_layer]overlay=x=0:y=0:format=auto,"
            f"format=yuv420p[{p['out_label']}]",
        ),
        "frames_dir": str(folder),
        "fps": fps,
        "count": count,
    }


def rain(params: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Falling rain streaks. Params: ``count``/``intensity``, ``duration``,
    ``fps``, ``width``, ``height``, ``workdir``, ``color``."""
    p = _params(params, 90)
    if p.get("intensity") is not None:
        p["count"] = int(clamp(p["intensity"], 1, 400, "intensity"))
    color = _COLORS.get(str(p.get("color") or "blue"), _COLORS["blue"])
    drops = [
        [p["width"] * random.Random(p["seed"] + i).random(),
         p["height"] * random.Random(p["seed"] + i + 1).random(),
         random.Random(p["seed"] + i + 2).uniform(0.55, 1.25),
         random.Random(p["seed"] + i + 3).uniform(18, 46)]
        for i in range(p["count"])
    ]

    def _draw(painter: Any, state: Mapping[str, Any], t: float) -> None:
        height = state["height"]
        for x, y, speed, length in drops:
            head = (y + speed * 900 * t) % (height + length)
            painter.line(
                [(x, head), (x + 3, head + length)],
                fill=color + (170,),
                width=2,
            )

    return _write_sequence("rain", p, _draw)


def snow(params: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Drifting snowflakes. Same params as :func:`rain`."""
    p = _params(params, 70)
    if p.get("intensity") is not None:
        p["count"] = int(clamp(p["intensity"], 1, 400, "intensity"))
    flakes = [
        [p["width"] * random.Random(p["seed"] + i * 7).random(),
         p["height"] * random.Random(p["seed"] + i * 7 + 1).random(),
         random.Random(p["seed"] + i * 7 + 2).uniform(40, 110),
         random.Random(p["seed"] + i * 7 + 3).uniform(2, 7),
         random.Random(p["seed"] + i * 7 + 4).uniform(0.5, 2.0)]
        for i in range(p["count"])
    ]

    def _draw(painter: Any, state: Mapping[str, Any], t: float) -> None:
        height, width = state["height"], state["width"]
        for x, y, speed, size, sway in flakes:
            cx = (x + math.sin(t * sway + x) * 26) % width
            cy = (y + speed * t) % height
            painter.ellipse(
                [cx - size, cy - size, cx + size, cy + size],
                fill=(255, 255, 255, 210),
            )

    return _write_sequence("snow", p, _draw)


def sparks(params: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Radial spark burst. Params: ``count``, ``x``/``y`` origin,
    ``direction`` (up/outward), ``color``, ``duration``..."""
    p = _params(params, 60)
    origin_x = clamp(p.get("x", p["width"] / 2), 0, p["width"], "x")
    origin_y = clamp(p.get("y", p["height"] / 2), 0, p["height"], "y")
    color = _COLORS.get(str(p.get("color") or "gold"), _COLORS["gold"])
    upward = str(p.get("direction") or "up").lower() == "up"
    rng = random.Random(p["seed"])
    bits = [
        [
            rng.uniform(0, math.tau) if not upward else rng.uniform(-1.1, 1.1) - math.pi / 2,
            rng.uniform(120, 620),
            rng.uniform(1.5, 4.5),
        ]
        for _ in range(p["count"])
    ]

    def _draw(painter: Any, state: Mapping[str, Any], t: float) -> None:
        for angle, speed, size in bits:
            distance = speed * t
            x = origin_x + math.cos(angle) * distance
            y = origin_y + math.sin(angle) * distance + 260 * t * t
            fade = max(0.0, 1.0 - t / 2.2)
            if fade <= 0:
                continue
            painter.ellipse(
                [x - size, y - size, x + size, y + size],
                fill=color + (int(255 * fade),),
            )

    return _write_sequence("sparks", p, _draw)


def dust_motes(params: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Slow floating dust. Params: ``count``, ``duration``, ``color``."""
    p = _params(params, 40)
    rng = random.Random(p["seed"])
    motes = [
        [rng.uniform(0, p["width"]), rng.uniform(0, p["height"]),
         rng.uniform(8, 30), rng.uniform(1.0, 3.2), rng.uniform(0, math.tau)]
        for _ in range(p["count"])
    ]

    def _draw(painter: Any, state: Mapping[str, Any], t: float) -> None:
        width, height = state["width"], state["height"]
        for x, y, speed, size, phase in motes:
            cx = (x + math.sin(t * 0.8 + phase) * 30) % width
            cy = (y - speed * t) % height
            painter.ellipse(
                [cx - size, cy - size, cx + size, cy + size],
                fill=(255, 250, 220, 120),
            )

    return _write_sequence("dust", p, _draw)


def confetti(params: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Falling confetti rectangles. Params: ``count``, ``colors`` (names or
    hex), ``duration``, ``fps``."""
    p = _params(params, 80)
    palette = []
    for name in p.get("colors") or ["red", "blue", "gold"]:
        key = str(name).lower()
        if key in _COLORS:
            palette.append(_COLORS[key])
        elif key.startswith("#") and len(key) == 7:
            palette.append((int(key[1:3], 16), int(key[3:5], 16), int(key[5:7], 16)))
    if not palette:
        palette = [_COLORS["gold"]]
    rng = random.Random(p["seed"])
    bits = [
        [
            rng.uniform(0, p["width"]),
            rng.uniform(-p["height"], p["height"]),
            rng.uniform(90, 260),
            rng.uniform(6, 14),
            rng.uniform(-2.0, 2.0),
            rng.choice(palette),
        ]
        for _ in range(p["count"])
    ]

    def _draw(painter: Any, state: Mapping[str, Any], t: float) -> None:
        height = state["height"]
        for x, y, speed, size, spin, color in bits:
            cy = (y + speed * t) % (height + 60)
            angle = spin * t
            dx = math.cos(angle) * size
            dy = math.sin(angle) * size * 0.5
            painter.polygon(
                [(x - dx, cy - dy), (x + dx, cy - dy),
                 (x + dx, cy + dy), (x - dx, cy + dy)],
                fill=color + (230,),
            )

    return _write_sequence("confetti", p, _draw)
