"""
After Effects style Camera Rig helpers for FFmpeg.
Smooth exponential / cosine zoom + bass-reactive shake without black borders.
"""
from __future__ import annotations

import math

from typing import Sequence


def build_ae_camera_rig_filter(
    beat_times: Sequence[float] | None = None,
    zoom_mode: str = "pulse_in_out",
    shake_intensity: float = 14.0,
    *,
    easing: str = "smoothstep",
    easing_curve: tuple[float, float, float, float] = (0.16, 1.0, 0.3, 1.0),
    enable_optical_flow: bool = True,
) -> str:
    """
    Simulates an After Effects Null Object Camera Rig:
    - Smooth exponential / cosine zoom-in / zoom-out breathing
    - Bass-drop impact shake without black borders (overscale + crop)

    Returns a single FFmpeg filter string ready to be inserted into a filtergraph.
    """
    beat_times = list(beat_times or [])

    # ---- Zoom with selected easing ----
    if easing == "bezier":
        # Modulate the cosine amplitude with bezier ease
        amp = f"cubic_bezier_ease(t, {easing_curve[0]}, {easing_curve[1]}, {easing_curve[2]}, {easing_curve[3]})"
        zoom_expr = f"1.06+0.06*{amp}*cos(2*PI*t/3.0)"
    elif easing == "damped":
        # Stiff spring-like zoom that overshoots then settles
        omega = 3.0
        zeta = 0.5
        omega_d = omega * math.sqrt(max(0.0, 1.0 - zeta * zeta))
        exp_term = f"exp(-{zeta} * {omega} * t)"
        cos_term = f"cos({omega_d} * t)"
        zoom_expr = f"1.06 + 0.06 * {exp_term} * {cos_term}"
    else:
        # Original smoothstep / cosine behaviour (backward compatible)
        if zoom_mode == "pulse_in_out":
            zoom_expr = "1.06+0.06*cos(2*PI*t/3.0)"
        elif zoom_mode == "zoom_in":
            zoom_expr = "min(1.22,1.0+0.04*t)"
        elif zoom_mode == "zoom_out":
            zoom_expr = "max(1.0,1.22-0.04*t)"
        else:
            zoom_expr = "1.0"

    # ---- Shake with damped harmonic model ----
    if beat_times:
        beat_cond = "+".join(
            f"between(t,{b:.3f},{b + 0.15:.3f})" for b in beat_times
        )
        omega = 3.0
        zeta = 0.5
        omega_d = omega * math.sqrt(max(0.0, 1.0 - zeta * zeta))
        exp_decay = f"exp(-{zeta} * {omega} * t)"
        cos_term = f"cos({omega_d} * t)"
        amp = shake_intensity
        shake_x = f"if(({beat_cond}),{amp} * {exp_decay} * {cos_term}, 0)"
        shake_y = f"if(({beat_cond}),{amp} * {exp_decay} * sin({omega_d} * t), 0)"
    else:
        omega = 3.0
        zeta = 0.5
        omega_d = omega * math.sqrt(max(0.0, 1.0 - zeta * zeta))
        exp_decay = f"exp(-{zeta} * {omega} * t)"
        cos_term = f"cos({omega_d} * t)"
        shake_x = f"{shake_intensity} * {exp_decay} * {cos_term}"
        shake_y = f"{shake_intensity} * {exp_decay} * sin({omega_d} * t)"

    # Scale slightly up before crop so camera shake never reveals black edges
    scale_part = f"scale=iw*({zoom_expr})*1.06:ih*({zoom_expr})*1.06:flags=lanczos,"
    crop_part = f"crop=iw/1.06:ih/1.06:"
    shake_part = f"(iw-ow)/2+({shake_x}):(ih-oh)/2+({shake_y})"

    # ---- Optional optical flow minterpolate for slow-motion segments ----
    if enable_optical_flow:
        optical_flow = "minterpolate=fps=30:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1"
    else:
        optical_flow = ""

    # Assemble the core filter (optical flow prepended by caller)
    filter_core = f"{scale_part}{crop_part}{shake_part}"
    return filter_core


def build_whip_pan_filter(
    direction: str = "left",
    intensity: float = 40.0,
    duration_hint: float = 0.35,
    *,
    easing: str = "smoothstep",
    enable_optical_flow: bool = True,
) -> str:
    """Directional whip-pan with cubic-bezier easing and optional optical flow.

    Uses a bezier-modulated sine for the pan offset, so the acceleration
    feels 'cinematic' rather than pure sinusoidal.
    When enable_optical_flow=True the caller can prepend minterpolate
    for buttery slow-motion.
    """
    import math

    # Bezier-modulated frequency factor – the curve shapes the perceived speed
    if easing == "bezier":
        freq_factor = "cubic_bezier_ease(t % 1.0, 0.16, 1.0, 0.3, 1.0)"
    elif easing == "damped":
        freq_factor = "(3.0 * exp(-0.5*t)"
    else:
        freq_factor = "1.0"

    if direction == "right":
        x_expr = f"iw/2-(iw/zoom/2)-sin(on/{max(4, int(duration_hint * 30))} * {freq_factor})*{intensity}"
    else:
        x_expr = f"iw/2-(iw/zoom/2)+sin(on/{max(4, int(duration_hint * 30))} * {freq_factor})*{intensity}"

    # y-axis stays centred during a pure whip pan
    y_expr = "ih/2-(ih/zoom/2)"

    zoom_expr = f"z='min(zoom+0.0028,1.18)'"

    # Build the full filter – optical flow is expected to be prepended by the caller
    filter_core = f"{zoom_expr}:x='{x_expr}':y='{y_expr}':d=1:s=iw x ih"

    return filter_core
