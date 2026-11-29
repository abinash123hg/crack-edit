"""
After Effects style Camera Rig helpers for FFmpeg.
Smooth exponential / cosine zoom + bass-reactive shake without black borders.
"""
from __future__ import annotations

from typing import Sequence


def build_ae_camera_rig_filter(
    beat_times: Sequence[float] | None = None,
    zoom_mode: str = "pulse_in_out",
    shake_intensity: float = 14.0,
) -> str:
    """
    Simulates an After Effects Null Object Camera Rig:
    - Smooth exponential / cosine zoom-in / zoom-out breathing
    - Bass-drop impact shake without black borders (overscale + crop)

    Returns a single FFmpeg filter string ready to be inserted into a filtergraph.
    """
    beat_times = list(beat_times or [])

    # Smooth continuous breathing zoom (1.00x to ~1.12x)
    if zoom_mode == "pulse_in_out":
        zoom_expr = "1.06+0.06*cos(2*PI*t/3.0)"
    elif zoom_mode == "zoom_in":
        zoom_expr = "min(1.22,1.0+0.04*t)"
    elif zoom_mode == "zoom_out":
        zoom_expr = "max(1.0,1.22-0.04*t)"
    else:
        zoom_expr = "1.0"

    # Trigger sharp camera shake for ~0.15s on every bass hit
    if beat_times:
        beat_cond = "+".join(
            f"between(t,{b:.3f},{b + 0.15:.3f})" for b in beat_times
        )
        shake_x = f"if(({beat_cond}),{shake_intensity}*sin(t*95),2*sin(t*2.1))"
        shake_y = f"if(({beat_cond}),{shake_intensity}*cos(t*110),2*cos(t*1.7))"
    else:
        shake_x = "2*sin(t*2.1)"
        shake_y = "2*cos(t*1.7)"

    # Scale slightly up before crop so camera shake never reveals black edges
    return (
        f"scale=iw*({zoom_expr})*1.06:ih*({zoom_expr})*1.06:flags=lanczos,"
        f"crop=iw/1.06:ih/1.06:"
        f"(iw-ow)/2+({shake_x}):(ih-oh)/2+({shake_y})"
    )


def build_whip_pan_filter(
    direction: str = "left",
    intensity: float = 40.0,
    duration_hint: float = 0.35,
) -> str:
    """Simple directional whip-pan with mirrored edges (Motion Tile style)."""
    if direction == "right":
        x_expr = f"iw/2-(iw/zoom/2)-sin(on/{max(4, int(duration_hint * 30))})*{intensity}"
    else:
        x_expr = f"iw/2-(iw/zoom/2)+sin(on/{max(4, int(duration_hint * 30))})*{intensity}"

    return (
        f"zoompan=z='min(zoom+0.0028,1.18)':"
        f"x='{x_expr}':y='ih/2-(ih/zoom/2)':d=1:s=iw x ih"
    )
