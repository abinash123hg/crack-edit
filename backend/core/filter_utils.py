"""Shared helpers for the CPU-only FFmpeg effect modules.

Every effect module in :mod:`backend.core` returns one complete ``filter_complex``
string that starts at an input label (``[0:v]`` by default) and ends at an output
label (``[vout]`` by default).  Because the labels are parameters, two graphs can
be chained by pointing the second graph's ``in_label`` at the first graph's
output label.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

__all__ = [
    "FilterError",
    "clamp",
    "coerce_params",
    "escape_text",
    "font_path",
    "graph",
    "join_filters",
    "normalize_color",
    "segment",
    "timeline",
]

FONT_ENV = "CRACK_EDIT_FONT"

_FONT_CANDIDATES = (
    "C:/Windows/Fonts/arialbd.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
)


class FilterError(ValueError):
    """Raised when an effect receives parameters FFmpeg cannot accept."""


def coerce_params(params: Mapping[str, Any] | None) -> dict[str, Any]:
    """Return a plain dict for the ``params`` argument of every effect."""
    if params is None:
        return {}
    if not isinstance(params, Mapping):
        raise FilterError("Effect params must be a dict.")
    return dict(params)


def clamp(
    value: Any,
    low: float,
    high: float,
    name: str,
    *,
    default: float | None = None,
) -> float:
    """Clamp a numeric parameter into ``[low, high]`` with a clear error."""
    if value is None:
        if default is None:
            raise FilterError(f"{name} is required.")
        value = default
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise FilterError(f"{name} must be a number.") from exc
    if number != number or number in (float("inf"), float("-inf")):
        raise FilterError(f"{name} must be finite.")
    return max(float(low), min(float(high), number))


def normalize_color(value: Any, default: str = "0x00FF00") -> str:
    """Accept ``green``/``#00ff00``/``0x00FF00`` and return FFmpeg syntax."""
    named = {
        "green": "0x00FF00",
        "blue": "0x0000FF",
        "red": "0xFF0000",
        "white": "0xFFFFFF",
        "black": "0x000000",
    }
    text = str(value or default).strip().lower()
    if text in named:
        return named[text]
    if text.startswith("#") and len(text) == 7:
        return "0x" + text[1:].upper()
    if text.startswith("0x") and len(text) == 8:
        return text.upper()
    return default


def font_path() -> str:
    """Return a font file FFmpeg's drawtext can load, or ``"Sans"``."""
    override = os.environ.get(FONT_ENV)
    if override and Path(override).exists():
        return override
    for candidate in _FONT_CANDIDATES:
        if Path(candidate).exists():
            return candidate
    try:
        match = shutil.which("fc-match")
        if match:
            import subprocess

            out = subprocess.run(
                [match, "-f", "%{file}", "sans"], capture_output=True, text=True, timeout=5
            ).stdout.strip()
            if out and Path(out).exists():
                return out
    except (OSError, subprocess.SubprocessError):  # pragma: no cover - best effort
        pass
    return "Sans"


def escape_text(text: Any, *, limit: int = 120) -> str:
    """Escape a user string for use inside ``drawtext=text='...'``."""
    raw = str(text or "")[:limit]
    out = raw.replace("\\", "\\\\")
    for char in ("'", ":", ",", "[", "]", ";", "%"):
        out = out.replace(char, "\\" + char)
    return out.replace("\n", "\\n")


def join_filters(filters: Iterable[str]) -> str:
    """Join individual filters into one comma separated chain."""
    return ",".join(part.strip(",") for part in filters if part)


def segment(in_label: str, filters: Iterable[str], out_label: str) -> str:
    """Build one ``[in]f1,f2[out]`` graph segment."""
    body = join_filters(filters)
    if not body:
        body = "null"
    return f"[{in_label.strip('[]')}]{body}[{out_label.strip('[]')}]"


def graph(*segments: str) -> str:
    """Join graph segments with ``;`` (ignoring empty ones)."""
    return ";".join(item.strip().rstrip(";") for item in segments if item and item.strip())


def timeline(beats: Sequence[Any] | None, *, limit: int = 32) -> list[float]:
    """Return a sorted, de-duplicated list of beat times."""
    values: list[float] = []
    for item in beats or []:
        try:
            point = float(item)
        except (TypeError, ValueError):
            continue
        if point >= 0 and (not values or abs(point - values[-1]) > 1e-3):
            values.append(point)
    return values[:limit]


def ffmpeg_escape_path(path: str | Path) -> str:
    """Escape a path used as a filter argument (fontfile, movie=...)."""
    return str(path).replace("\\", "/").replace(":", "\\:")
