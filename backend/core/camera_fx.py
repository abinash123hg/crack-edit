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
        amp = f"(1-cos(PI*min(max(t,0),1)))/2"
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
    scale_part = f"scale=iw*({zoom_expr})*1.06:ih*({zoom_expr})*1.06:flags=lanczos:eval=frame,"
    crop_part = "crop=iw/1.06:ih/1.06:"
    shake_part = f"'(iw-ow)/2+({shake_x})':'(ih-oh)/2+({shake_y})'"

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
        freq_factor = "(1-cos(PI*min(max(t % 1.0,0),1)))/2"
    elif easing == "damped":
        freq_factor = "3.0*exp(-0.5*t)"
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


# ===========================================================================
# Bass-reactive camera FX suite
# ===========================================================================

DEFAULT_AFTER_EFFECTS_MOTION = {
    "punch_scale": 0.22,        # 115-130% max extra scale
    "punch_decay": 9.0,
    "shake_frames": 6,          # 4-8 frames
    "shake_amplitude": 18.0,
    "flash_frames": 2,          # 1-3 frames
    "flash_gain": 0.32,
    "dutch_seconds": 0.24,      # never longer than 0.3 s
    "dutch_degrees": 0.030,     # radians (~1.7 deg)
    "drift_pixels": 7.0,
    "overscale": 1.12,
}


def _hit_frame_terms(hits: Sequence[float], fps: int, expression: str, window: float) -> str:
    terms = []
    for hit in hits:
        start = max(0.0, float(hit)) * fps
        end = start + max(1.0, window * fps)
        terms.append(
            f"if(between(on,{start:.3f},{end:.3f}),{expression.format(rel=f'(on-{start:.3f})', fps=fps)},0)"
        )
    return "+".join(terms) if terms else "0"


def build_bass_camera_fx_filter(
    bass_hits: Sequence[float] | None = None,
    *,
    fps: int = 60,
    width: int = 1080,
    height: int = 1920,
    punch_scale: float = 0.22,
    punch_decay: float = 9.0,
    shake_frames: int = 6,
    shake_amplitude: float = 18.0,
    flash_frames: int = 2,
    flash_gain: float = 0.32,
    enable_rgbashift: bool = True,
    enable_lens_bulge: bool = True,
    enable_micro_drift: bool = True,
    enable_dutch_angle: bool = True,
    enable_flash: bool = True,
    duration: float | None = None,
) -> str:
    """Build a complete bass-reactive camera filter chain.

    Features: 115-130 % scale punch with eased decay, damped shake over
    4-8 frames, 1-3 frame exposure flash, RGB split, lens bulge, Dutch angle
    (each rotation <= 0.3 s), and micro-drift.  The chain overscales before
    cropping so no black frame/border is ever revealed.
    """
    hits = sorted({round(float(b), 3) for b in (bass_hits or []) if float(b) >= 0.0})
    fps = max(1, int(fps))
    shake_frames = max(4, min(8, int(shake_frames)))
    flash_frames = max(1, min(3, int(flash_frames)))
    punch_scale = max(0.15, min(0.30, float(punch_scale)))  # 115-130 %
    overscale = DEFAULT_AFTER_EFFECTS_MOTION["overscale"]

    if hits:
        punch_terms = "+".join(
            f"if(between(on,{b * fps:.3f},{(b + 0.34) * fps:.3f}),"
            f"{punch_scale:.4f}*exp(-{punch_decay:.3f}*(on/{fps}-{b:.3f})),0)"
            for b in hits
        )
        zoom_expr = f"min(1.30,1.0+({punch_terms}))"
    else:
        zoom_expr = "1.06+0.02*sin(on/45.0)"

    shake_window = shake_frames / fps
    shake_x = _hit_frame_terms(
        hits, fps,
        f"{shake_amplitude:.3f}*exp(-1.05*{{rel}})*cos(1.85*{{rel}})",
        shake_window,
    )
    shake_y = _hit_frame_terms(
        hits, fps,
        f"{shake_amplitude * 0.7:.3f}*exp(-1.05*{{rel}})*sin(1.85*{{rel}})",
        shake_window,
    )
    drift_x = f"{DEFAULT_AFTER_EFFECTS_MOTION['drift_pixels'] * (1.0 if enable_micro_drift else 0.0):.3f}*sin(on/19.0)"
    drift_y = f"{DEFAULT_AFTER_EFFECTS_MOTION['drift_pixels'] * 0.6 * (1.0 if enable_micro_drift else 0.0):.3f}*cos(on/23.0)"
    x_expr = f"iw/2-(iw/zoom/2)+({shake_x})+({drift_x})"
    y_expr = f"ih/2-(ih/zoom/2)+({shake_y})+({drift_y})"

    chain: list[str] = [
        f"scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},setsar=1",
        f"zoompan=z='{zoom_expr}':x='{x_expr}':y='{y_expr}':d=1:s={width}x{height}:fps={fps}",
    ]

    if enable_flash and hits:
        flash_terms = "+".join(
            f"if(between(t,{b:.3f},{b + flash_frames / fps:.3f}),"
            f"{flash_gain:.3f}*(1.0-(t-{b:.3f})/{flash_frames / fps:.4f}),0)"
            for b in hits
        )
        chain.append(f"eq=brightness='{flash_terms}':eval=frame")

    fx_enable = ""
    if hits:
        fx_enable = ":enable='" + "+".join(
            f"between(t,{b:.3f},{b + 0.18:.3f})" for b in hits
        ) + "'"

    if enable_rgbashift:
        chain.append(f"rgbashift=rh=2:bh=-2:rv=0:bv=0{fx_enable}")

    if enable_lens_bulge:
        chain.append(f"lenscorrection=k1=0.06:k2=0.012:i=bilinear{fx_enable}")

    if enable_dutch_angle and hits:
        angle_terms = []
        for b in hits:
            start = max(0.0, b)
            end = start + DEFAULT_AFTER_EFFECTS_MOTION["dutch_seconds"]
            angle_terms.append(
                f"if(between(t,{start:.3f},{end:.3f}),"
                f"{DEFAULT_AFTER_EFFECTS_MOTION['dutch_degrees']:.4f}*sin(2*PI*(t-{start:.3f})/"
                f"{DEFAULT_AFTER_EFFECTS_MOTION['dutch_seconds']:.3f}),0)"
            )
        angle = "+".join(angle_terms)
        chain.append(f"rotate=a='{angle}':ow=iw:oh=ih:fillcolor=black")
        # Remove the wedges introduced by rotation.  Overscale is enough for
        # the <= 0.3 s, <= ~2 degree Dutch angles used here.
        chain.append(f"scale=iw*{overscale:.3f}:ih*{overscale:.3f}:flags=lanczos")
        chain.append(f"crop={width}:{height}")

    chain.append("format=yuv420p")
    return ",".join(chain)


def build_mirrored_whip_pan_filter(
    direction: str = "left",
    *,
    intensity: float = 40.0,
    duration_hint: float = 0.35,
    fps: int = 60,
    width: int = 1080,
    height: int = 1920,
) -> str:
    """A mirrored whip-pan: pan hard, mirror on landing, overscaled crop."""
    frames = max(4, int(round(duration_hint * fps)))
    sign = 1.0 if direction != "right" else -1.0
    x_expr = (
        f"iw/2-(iw/zoom/2)+{sign:.1f}*{intensity:.1f}*sin(PI*min(on,{frames})/{frames})"
    )
    return (
        f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},"
        f"zoompan=z='1.16':x='{x_expr}':y='ih/2-(ih/zoom/2)':d=1:"
        f"s={width}x{height}:fps={fps},"
        f"hflip=enable='between(t,{frames / fps:.4f},{frames / fps + 0.20:.4f})',"
        f"scale=iw*1.12:ih*1.12,crop={width}:{height},format=yuv420p"
    )


def build_dolly_zoom_filter(
    *,
    fps: int = 60,
    width: int = 1080,
    height: int = 1920,
    direction: str = "in",
    amount: float = 0.035,
) -> str:
    """Vertigo/dolly-zoom style counter-zoom built from zoompan."""
    if direction == "out":
        z_expr = f"max(1.0,1.20-{amount:.4f}*on)"
    else:
        z_expr = f"min(1.24,1.0+{amount:.4f}*on)"
    return (
        f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},"
        f"zoompan=z='{z_expr}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
        f"d=1:s={width}x{height}:fps={fps},format=yuv420p"
    )


def build_dutch_angle_filter(
    windows: Sequence[tuple[float, float]] | None = None,
    *,
    degrees: float = 2.0,
    fps: int = 60,
    width: int = 1080,
    height: int = 1920,
) -> str:
    """Dutch-angle rotation, explicitly capped at 0.3 s per event."""
    terms = []
    for start, end in (windows or [(0.0, 0.24)]):
        start = max(0.0, float(start))
        end = min(float(end), start + 0.30)
        if end <= start:
            continue
        terms.append(
            f"if(between(t,{start:.3f},{end:.3f}),"
            f"{degrees * 3.14159265 / 180.0:.5f}*sin(PI*(t-{start:.3f})/{end - start:.3f}),0)"
        )
    angle = "+".join(terms) if terms else "0"
    return (
        f"rotate=a='{angle}':ow=iw:oh=ih:fillcolor=black,"
        f"scale=iw*1.12:ih*1.12:flags=lanczos,crop={width}:{height},format=yuv420p"
    )


def validate_camera_filter(filter_chain: str, fps: int = 60) -> dict[str, object]:
    """Statically validate rotation windows and black-border protection."""
    import re

    warnings: list[str] = []
    max_rotation = 0.0
    for start, end in re.findall(r"between\(t,([0-9.]+),([0-9.]+)\)", filter_chain):
        span = float(end) - float(start)
        max_rotation = max(max_rotation, span)
    if "rotate=" in filter_chain and max_rotation > 0.30 + 1e-6:
        warnings.append(f"rotation window {max_rotation:.3f}s exceeds 0.3s")
    if "scale=" not in filter_chain or "crop=" not in filter_chain:
        warnings.append("chain lacks overscale/crop protection (possible black borders)")
    if "fillcolor=black" in filter_chain and "scale=iw*" not in filter_chain:
        warnings.append("black fill without overscale")
    return {
        "valid": not warnings,
        "warnings": warnings,
        "max_rotation_seconds": round(max_rotation, 3),
        "has_overscale": "scale=" in filter_chain and "crop=" in filter_chain,
        "has_flash": "eq=brightness" in filter_chain,
        "has_rgbashift": "rgbashift=" in filter_chain,
        "has_lens_bulge": "lenscorrection=" in filter_chain,
        "has_dutch_angle": "rotate=" in filter_chain,
    }


def apply_camera_fx(
    input_video,
    output_video,
    bass_hits: Sequence[float] | None = None,
    *,
    fps: int = 60,
    width: int = 1080,
    height: int = 1920,
    mirror_whip: bool = False,
    dolly_zoom: bool = False,
    punch_scale: float = 0.22,
) -> dict[str, object]:
    """Render the camera FX suite to a real file (used by tests and the API)."""
    import subprocess
    from pathlib import Path
    from .media import MediaError, require_binary

    require_binary("ffmpeg")
    input_video = Path(input_video)
    output_video = Path(output_video)
    output_video.parent.mkdir(parents=True, exist_ok=True)
    chain = build_bass_camera_fx_filter(
        bass_hits, fps=fps, width=width, height=height, punch_scale=punch_scale
    )
    if mirror_whip:
        chain += "," + build_mirrored_whip_pan_filter(fps=fps, width=width, height=height)
    if dolly_zoom:
        chain += "," + build_dolly_zoom_filter(fps=fps, width=width, height=height)
    cmd = [
        "ffmpeg", "-y", "-v", "error", "-i", str(input_video),
        "-vf", chain, "-c:v", "libx264", "-preset", "ultrafast", "-crf", "26",
        "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart",
        str(output_video),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    except subprocess.TimeoutExpired as exc:
        raise MediaError("Camera FX render timed out") from exc
    if proc.returncode != 0:
        raise MediaError((proc.stderr or "Camera FX render failed")[-800:])
    if not output_video.exists() or output_video.stat().st_size == 0:
        raise MediaError("Camera FX did not produce an output file.")
    return {
        "output": str(output_video),
        "filter": chain,
        "validation": validate_camera_filter(chain, fps),
        "bass_hits": len(list(bass_hits or [])),
        "mirror_whip": mirror_whip,
        "dolly_zoom": dolly_zoom,
        "punch_scale": punch_scale,
    }


__all__ = [
    "build_ae_camera_rig_filter",
    "build_whip_pan_filter",
    "build_bass_camera_fx_filter",
    "build_mirrored_whip_pan_filter",
    "build_dolly_zoom_filter",
    "build_dutch_angle_filter",
    "validate_camera_filter",
    "apply_camera_fx",
    "DEFAULT_AFTER_EFFECTS_MOTION",
]

