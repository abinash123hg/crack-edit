"""Trap edit: hard slow-down on the beat with an instant snap back.

AE equivalent: Time Remapping with hold-style keyframes (no easing).
"""
from __future__ import annotations

import math
from typing import Any, Mapping

from .filter_utils import FilterError, clamp, coerce_params, graph, segment

__all__ = ["trap_edit"]


def trap_edit(params: Mapping[str, Any] | None = None) -> str:
    """Slow the clip to near-freeze on ``beat_time`` then snap back.

    Params:
        ``beat_time`` (s, required) — the hit to trap on.
        ``duration`` (s) — source length; defaults to ``beat_time + ramp + 0.5``.
        ``slow_speed`` (0.05–1.0, default 0.1) — speed inside the trap.
        ``ramp`` (0.05–1.5, default 0.15) — trapped window length in seconds.
        ``fps`` (default 30), ``width``/``height`` (unused, API symmetry).
    """
    p = coerce_params(params)
    in_label = str(p.get("in_label") or "0:v").strip("[]")
    out_label = str(p.get("out_label") or "vout").strip("[]")
    beat = clamp(p.get("beat_time", p.get("beat")), 0.05, 600.0, "beat_time")
    slow = clamp(p.get("slow_speed", 0.1), 0.05, 1.0, "slow_speed")
    ramp = clamp(p.get("ramp", 0.15), 0.05, 1.5, "ramp")
    fps = clamp(p.get("fps", 30), 12, 120, "fps")
    raw_duration = p.get("duration")
    if raw_duration is None:
        duration = beat + ramp + 0.5
    else:
        try:
            duration = float(raw_duration)
        except (TypeError, ValueError) as exc:
            raise FilterError("trap_edit duration must be a number.") from exc
        if not math.isfinite(duration) or duration <= beat + ramp:
            raise FilterError("trap_edit needs duration greater than beat_time + ramp.")
    end = beat + ramp
    return graph(
        segment(
            in_label,
            [f"trim=start=0:end={beat:.3f}", "setpts=PTS-STARTPTS", "format=yuv420p"],
            "te_head",
        ),
        segment(
            in_label,
            [
                f"trim=start={beat:.3f}:end={end:.3f}",
                f"setpts=(PTS-STARTPTS)/{slow:.4f}",
                f"fps={int(fps)}",
                "format=yuv420p",
            ],
            "te_trap",
        ),
        segment(
            in_label,
            [
                f"trim=start={end:.3f}:end={duration:.3f}",
                "setpts=PTS-STARTPTS",
                "format=yuv420p",
            ],
            "te_tail",
        ),
        f"[te_head][te_trap][te_tail]concat=n=3:v=1:a=0,setsar=1[{out_label}]",
    )
