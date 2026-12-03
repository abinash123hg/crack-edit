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
        ``fit`` (default False) — when True the tail after the trap is
            speed-compensated so the output keeps exactly ``duration`` seconds.
            Use this for music-led edits: the beat grid is preserved, so the
            picture never drifts against the song and no tail is lost.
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
    if bool(p.get("fit", False)):
        # Output budget for the trapped window is ramp/slow; compress the rest
        # so head + window + tail still lands exactly on ``duration``.
        slow_window = ramp / slow
        max_ramp = max(0.05, (duration - beat - 0.05) * slow)
        if ramp > max_ramp:
            ramp = max_ramp
            end = beat + ramp
            slow_window = ramp / slow
        tail_in = duration - end
        tail_out = duration - beat - slow_window
        if tail_in <= 0.02 or tail_out <= 0.02:
            raise FilterError("trap_edit fit needs room for a tail after the trap.")
        speed_up = tail_in / tail_out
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
                    f"setpts=(PTS-STARTPTS)/{speed_up:.6f}",
                    f"fps={int(fps)}",
                    "format=yuv420p",
                ],
                "te_tail",
            ),
            f"[te_head][te_trap][te_tail]concat=n=3:v=1:a=0,setsar=1[{out_label}]",
        )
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
