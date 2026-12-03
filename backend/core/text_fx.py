"""Advanced text: kinetic type, scramble, text on a circle, lower thirds,
karaoke caption sync and per-character reveals.

Every helper returns an FFmpeg ``filter_complex`` string reading ``[0:v]`` and
writing ``[vout]``.  Text is escaped for drawtext; fonts are resolved through
:func:`backend.core.filter_utils.font_path`.
"""
from __future__ import annotations

import math
import random
from pathlib import Path
from typing import Any, Mapping, Sequence

from .filter_utils import (
    FilterError,
    clamp,
    coerce_params,
    escape_text,
    ffmpeg_escape_path,
    font_path,
    graph,
)

__all__ = [
    "caption_sync",
    "kinetic_text",
    "lower_third",
    "per_char_reveal",
    "scramble_text",
    "text_on_circle",
]

_ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789#@%&*"


def _labels(params: Mapping[str, Any]) -> tuple[str, str]:
    return (
        str(params.get("in_label") or "0:v").strip("[]"),
        str(params.get("out_label") or "vout").strip("[]"),
    )


def _font(p: Mapping[str, Any]) -> str:
    """Resolve ``font_path`` (preferred) or ``font``; fall back to a system font."""
    chosen = p.get("font_path") or p.get("font") or font_path()
    path = Path(str(chosen))
    if str(chosen) not in {"Sans", "serif"} and path.exists():
        return ffmpeg_escape_path(path)
    return str(chosen)


def _common(p: Mapping[str, Any], *, size: int, color: str) -> str:
    return (
        f"fontfile='{_font(p)}':fontsize={size}:fontcolor={color}:"
        "borderw=2:bordercolor=black@0.7:shadowcolor=black@0.6:shadowx=3:shadowy=3"
    )


def _words(text: Any, limit: int = 12) -> list[str]:
    return [word for word in str(text or "").split() if word][:limit] or ["TEXT"]


def kinetic_text(params: Mapping[str, Any] | None = None) -> str:
    """Word-by-word kinetic typography driven by beat times.

    Params: ``text``, ``beats`` (list), ``style`` (pop/slam/fade),
    ``x``/``y`` expressions (default centred), ``fontsize`` (20–200),
    ``color``, ``duration`` (s, default 4).
    """
    p = coerce_params(params)
    in_label, out_label = _labels(p)
    beats = [float(b) for b in (p.get("beats") or []) if isinstance(b, (int, float))]
    words = _words(p.get("text"))
    style = str(p.get("style") or "pop").lower()
    if style not in {"pop", "slam", "fade"}:
        raise FilterError("kinetic_text style must be pop, slam or fade.")
    size = int(clamp(p.get("fontsize", 72), 20, 200, "fontsize"))
    color = str(p.get("color") or "white")
    duration = clamp(p.get("duration", 4.0), 0.4, 60.0, "duration")
    x_expr = str(p.get("x") or "(w-text_w)/2")
    y_base = str(p.get("y") or "h*0.45")

    filters: list[str] = []
    per_word = duration / max(1, len(words))
    for index, word in enumerate(words):
        start = beats[index] if index < len(beats) else index * per_word
        start = max(0.0, min(start, duration - 0.05))
        end = beats[index + 1] if index + 1 < len(beats) else duration
        end = max(start + 0.08, min(end, duration))
        if style == "pop":
            y_expr = f"{y_base}-28*exp(-10*(t-{start:.3f}))"
            alpha = f"if(lt(t,{start:.3f}),0,1)"
        elif style == "slam":
            y_expr = f"{y_base}+40*exp(-18*(t-{start:.3f}))"
            alpha = f"if(lt(t,{start:.3f}),0,1)"
        else:
            y_expr = y_base
            alpha = (
                f"if(lt(t,{start:.3f}),0,min(1,(t-{start:.3f})/0.18))"
            )
        filters.append(
            f"drawtext={_common(p, size=size, color=color)}:"
            f"text='{escape_text(word.upper())}':x='{x_expr}':y='{y_expr}':"
            f"alpha='{alpha}':enable='between(t,{start:.3f},{end:.3f})'"
        )
    return graph(f"[{in_label}]" + ",".join(filters) + f",format=yuv420p[{out_label}]")


def scramble_text(params: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Decode/scramble reveal rendered as a Pillow PNG sequence.

    Params: ``text``, ``duration`` (s, default 1.5), ``fps``, ``width``,
    ``height``, ``workdir`` (required), ``fontsize``, ``color``, ``fill``.
    Returns ``{"graph", "frames_dir", "fps", "count"}``.
    """
    p = coerce_params(params)
    in_label, out_label = _labels(p)
    raw_dir = p.get("workdir")
    if not raw_dir:
        raise FilterError("scramble_text needs a workdir for its frames.")
    workdir = Path(raw_dir)
    workdir.mkdir(parents=True, exist_ok=True)
    text = str(p.get("text") or "CRACK EDIT")[:40]
    duration = clamp(p.get("duration", 1.5), 0.2, 10.0, "duration")
    fps = int(clamp(p.get("fps", 24), 6, 60, "fps"))
    width = int(clamp(p.get("width", 1080), 16, 4320, "width"))
    height = int(clamp(p.get("height", 1920), 16, 7680, "height"))
    size = int(clamp(p.get("fontsize", max(28, width // 12)), 10, 400, "fontsize"))
    color = str(p.get("color") or "#FFFFFF")
    count = max(2, int(round(duration * fps)))

    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError as exc:  # pragma: no cover - Pillow is optional at runtime
        raise FilterError("scramble_text needs Pillow to generate frames.") from exc

    try:
        font = ImageFont.truetype(font_path(), size)
    except OSError:  # pragma: no cover - font fallback
        font = ImageFont.load_default()

    frames_dir = workdir / "scramble"
    frames_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(7)
    for index in range(count):
        progress = index / (count - 1)
        revealed = int(len(text) * progress)
        shown = ""
        for position, char in enumerate(text):
            if position < revealed or char == " ":
                shown += char
            else:
                shown += rng.choice(_ALPHABET)
        image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        box = draw.textbbox((0, 0), shown, font=font)
        draw.text(
            ((width - (box[2] - box[0])) / 2, height * 0.45),
            shown,
            font=font,
            fill=color,
            stroke_width=2,
            stroke_fill="#000000",
        )
        image.save(frames_dir / f"{index:04d}.png")

    return {
        "graph": graph(
            f"[{in_label}]format=yuv420p[sc_base]",
            f"[{str(p.get('frames_label') or '1:v').strip('[]')}]format=rgba[sc_text]",
            f"[sc_base][sc_text]overlay=x=0:y=0:format=auto,format=yuv420p[{out_label}]",
        ),
        "frames_dir": str(frames_dir),
        "fps": fps,
        "count": count,
    }


def text_on_circle(params: Mapping[str, Any] | None = None) -> str:
    """Characters laid out on a circle (text on a path).

    Params: ``text``, ``radius`` (40–900), ``cx``/``cy`` (default centre),
    ``rotation`` (rad/s, -2–2), ``fontsize``, ``color``.
    """
    p = coerce_params(params)
    in_label, out_label = _labels(p)
    text = str(p.get("text") or "CRACK EDIT")[:24]
    radius = clamp(p.get("radius", 300), 40.0, 900.0, "radius")
    rotation = clamp(p.get("rotation", 0.3), -2.0, 2.0, "rotation")
    size = int(clamp(p.get("fontsize", 56), 12, 200, "fontsize"))
    color = str(p.get("color") or "white")
    cx = str(p.get("cx") or "w/2")
    cy = str(p.get("cy") or "h/2")
    count = max(1, len(text))
    filters: list[str] = []
    for index, char in enumerate(text):
        if char == " ":
            continue
        angle = 2 * math.pi * index / count
        x_expr = f"({cx})+{radius:.2f}*cos({angle:.6f}+{rotation:.3f}*t)-text_w/2"
        y_expr = f"({cy})+{radius:.2f}*sin({angle:.6f}+{rotation:.3f}*t)-text_h/2"
        filters.append(
            f"drawtext={_common(p, size=size, color=color)}:"
            f"text='{escape_text(char)}':x='{x_expr}':y='{y_expr}'"
        )
    if not filters:
        raise FilterError("text_on_circle needs at least one visible character.")
    return graph(f"[{in_label}]" + ",".join(filters) + f",format=yuv420p[{out_label}]")


def lower_third(params: Mapping[str, Any] | None = None) -> str:
    """Animated lower-third with a name and a title.

    Params: ``name``, ``title``, ``duration`` (s, default 3), ``color``,
    ``accent`` (hex), ``fontsize``.
    """
    p = coerce_params(params)
    in_label, out_label = _labels(p)
    name = escape_text(p.get("name") or "NAME")
    title = escape_text(p.get("title") or "")
    duration = clamp(p.get("duration", 3.0), 0.5, 30.0, "duration")
    size = int(clamp(p.get("fontsize", 46), 16, 160, "fontsize"))
    accent = str(p.get("accent") or "0xC8FF55").replace("#", "0x")
    fade_in = 0.35
    bar = (
        f"drawbox=x=iw*0.08:y=ih*0.80:w=iw*0.02:h=ih*0.09:color={accent}@0.95:t=fill:"
        f"enable='lte(t,{duration:.2f})'"
    )
    name_text = (
        f"drawtext={_common(p, size=size, color='white')}:"
        f"text='{name}':x='w*0.12':y='h*0.80':"
        f"alpha='min(1,(t)/{fade_in})':enable='lte(t,{duration:.2f})'"
    )
    parts = [bar, name_text]
    if title:
        parts.append(
            f"drawtext={_common(p, size=max(16, int(size * 0.6)), color='0xDDDDDD')}:"
            f"text='{title}':x='w*0.12':y='h*0.80+{int(size * 1.35)}':"
            f"alpha='min(1,max(0,(t-0.2)/{fade_in}))':enable='lte(t,{duration:.2f})'"
        )
    return graph(f"[{in_label}]" + ",".join(parts) + f",format=yuv420p[{out_label}]")


def caption_sync(params: Mapping[str, Any] | None = None) -> str:
    """Karaoke captions: one line per window with the active word boxed.

    Params: ``text_lines`` (list of strings), ``word_times`` (list of seconds
    aligned with all words across lines), ``fontsize``, ``color``,
    ``highlight`` (hex), ``duration`` (s).
    """
    p = coerce_params(params)
    in_label, out_label = _labels(p)
    lines = p.get("text_lines") or []
    if isinstance(lines, str):
        lines = [lines]
    if not isinstance(lines, (list, tuple)) or not lines:
        raise FilterError("caption_sync needs text_lines.")
    times = [float(t) for t in (p.get("word_times") or []) if isinstance(t, (int, float))]
    size = int(clamp(p.get("fontsize", 56), 16, 200, "fontsize"))
    color = str(p.get("color") or "white")
    highlight = str(p.get("highlight") or "0xFFD700").replace("#", "0x")
    duration = clamp(p.get("duration", 8.0), 0.5, 120.0, "duration")
    cursor = 0
    filters: list[str] = []
    for line_index, line in enumerate(lines[:12]):
        words = _words(line, 24)
        starts = [times[cursor + i] if cursor + i < len(times) else None for i in range(len(words))]
        cursor += len(words)
        start = starts[0] if starts[0] is not None else line_index * (duration / 12)
        following = [t for t in starts if t is not None and t > start]
        end = min(duration, following[0]) if following else min(duration, start + 3.0)
        filters.append(
            f"drawtext={_common(p, size=size, color=color)}:"
            f"text='{escape_text(' '.join(words))}':x='(w-text_w)/2':y='h*0.78':"
            f"enable='between(t,{start:.3f},{end:.3f})'"
        )
        char_width = size * 0.62
        for index, word in enumerate(words):
            word_start = starts[index]
            if word_start is None:
                continue
            word_end = min(end, word_start + max(0.18, (end - start) / max(1, len(words))))
            offset = index * (char_width * (len(words[index]) + 1))
            total_width = len(" ".join(words)) * char_width
            filters.append(
                f"drawbox=x='(w-{total_width:.1f})/2+{offset:.1f}':y=h*0.845:"
                f"w={max(8.0, len(word) * char_width):.1f}:h=6:color={highlight}@0.95:"
                f"t=fill:enable='between(t,{word_start:.3f},{word_end:.3f})'"
            )
    return graph(f"[{in_label}]" + ",".join(filters) + f",format=yuv420p[{out_label}]")


def per_char_reveal(params: Mapping[str, Any] | None = None) -> str:
    """Reveal one character at a time (Range Selector, characters based on).

    Params: ``text``, ``chars`` (list of start seconds), ``fontsize``,
    ``color``, ``x``/``y``, ``stagger`` (s, used when ``chars`` is empty).
    """
    p = coerce_params(params)
    in_label, out_label = _labels(p)
    text = str(p.get("text") or "CRACK")[:40]
    size = int(clamp(p.get("fontsize", 64), 12, 220, "fontsize"))
    color = str(p.get("color") or "white")
    stagger = clamp(p.get("stagger", 0.06), 0.01, 1.0, "stagger")
    starts = [float(v) for v in (p.get("chars") or []) if isinstance(v, (int, float))]
    x = str(p.get("x") or "(w-text_w)/2")
    y = str(p.get("y") or "h*0.5")
    char_width = size * 0.62
    filters: list[str] = []
    for index, char in enumerate(text):
        if char == " ":
            continue
        start = starts[index] if index < len(starts) else index * stagger
        filters.append(
            f"drawtext={_common(p, size=size, color=color)}:"
            f"text='{escape_text(char)}':x='{x}+{index * char_width:.1f}':y='{y}':"
            f"alpha='if(lt(t,{start:.3f}),0,1)'"
        )
    if not filters:
        raise FilterError("per_char_reveal needs at least one visible character.")
    return graph(f"[{in_label}]" + ",".join(filters) + f",format=yuv420p[{out_label}]")
