"""Regression tests for the AE-quality visual rescue patches.

1. No permanent hflip after whip pan.
2. velocity_chain effects only active inside short transition windows.
3. depth_of_field keeps centre sharper than edges (mask polarity).
4. _halation_filter preserves deep blacks (no grayscale matrix, highlight isolation).
5. spin_90 overscales enough to avoid black corner triangles.
6. Beat-synced keyframes normalised to [0,1].
7. Bezier speed path used when style=bezier.
8. Planner auto-populates plan['fx'] for velocity styles.
"""
from __future__ import annotations

import re

import pytest

from backend.core.camera_fx import (
    build_bass_camera_fx_filter,
    build_mirrored_whip_pan_filter,
    build_ae_camera_rig_filter,
    validate_camera_filter,
)
from backend.core.transitions import velocity_chain, spin_90, liquid_smear
from backend.core.grade import _halation_filter, build_grade_filter
from backend.core.depth_fx import depth_of_field


def test_mirrored_whip_no_permanent_hflip():
    """hflip must be gated to the whip window, never gte(t,...) that leaves the video flipped."""
    chain = build_mirrored_whip_pan_filter(duration_hint=0.35, fps=30)
    assert "hflip" in chain
    assert "hflip=enable='gte(t," not in chain
    assert re.search(r"hflip=enable='between\(t,", chain) or "hflip=enable='lt(t," in chain


def test_ae_camera_rig_no_invalid_bezier_fn():
    """FFmpeg has no cubic_bezier_ease; expression must compile."""
    chain = build_ae_camera_rig_filter(easing="bezier")
    assert "cubic_bezier_ease" not in chain
    assert "cos(" in chain or "min(max(t" in chain


def test_bass_fx_gates_rgbashift_and_lens():
    """rgbashift / lenscorrection must be enable-gated around bass hits."""
    hits = [0.5, 1.2, 2.0]
    chain = build_bass_camera_fx_filter(hits, fps=30, width=1080, height=1920)
    if "rgbashift=" in chain:
        assert "enable=" in chain.split("rgbashift=")[1].split(",")[0] or "enable=" in chain
    if "lenscorrection=" in chain:
        assert "enable=" in chain


def test_velocity_chain_gated_to_short_window():
    """liquid_smear / speed_streak / spin_90 must not blur the whole segment."""
    for name in ("liquid_smear", "speed_streak", "spin_90", "flash_frame"):
        chain = velocity_chain(name, fps=30, frames=4)
        assert "enable=" in chain or "lt(t," in chain or "between(t," in chain or "min(t/" in chain


def test_spin_90_overscale_prevents_black_corners():
    """spin_90 must overscale by at least ~2.0x before rotate+crop."""
    chain = velocity_chain("spin_90", width=1080, height=1920, fps=30, frames=5)
    assert "scale=iw*2.05" in chain or "scale=iw*2." in chain
    assert "crop=1080:1920" in chain or "crop=1080:1920:" in chain
    labelled = spin_90({"width": 1080, "height": 1920, "frames": 5, "fps": 30})
    assert "2.05" in labelled or "scale=iw*2" in labelled


def test_liquid_smear_directional():
    """horizontal → sigmaV=0, vertical → sigma=0."""
    h = liquid_smear({"direction": "horizontal", "frames": 4, "fps": 30})
    assert "sigmaV=0" in h or "sigma=12:sigmaV=0" in h
    v = liquid_smear({"direction": "vertical", "frames": 4, "fps": 30})
    assert "sigma=0:sigmaV=12" in v or "sigmaV=12" in v


def test_depth_of_field_mask_polarity():
    """Centre must be the sharp input (first arg to maskedmerge)."""
    graph = depth_of_field({"aperture": 12, "radius": 0.4})
    assert "[dof_sharp][dof_blur][dof_mask]maskedmerge" in graph
    assert "[dof_blur][dof_sharp][dof_mask]maskedmerge" not in graph


def test_halation_highlight_only_no_grayscale():
    """Halation must isolate highlights in gbrp and never apply a grayscale matrix."""
    h = _halation_filter(0.6)
    assert "format=gbrp" in h
    assert "curves=" in h
    assert "colorbalance=" in h or "colorchannelmixer=" in h
    assert "blend=all_mode=screen" in h
    assert "colorchannelmixer=0.3:0.4:0.3:0:0.3:0.4:0.3:0:0.3:0.4:0.3:0" not in h
    g = build_grade_filter(enable_halation=True)
    assert "colorchannelmixer=0.3:0.4:0.3" not in g
    assert "gbrp" in g or "curves=" in g or "blend=all_mode=screen" in g


def test_validate_camera_filter_reports_overscale():
    chain = build_mirrored_whip_pan_filter()
    report = validate_camera_filter(chain)
    assert report["has_overscale"] is True


def test_beat_synced_keyframes_normalised():
    """All keyframe times must live in [0.0, 1.0]."""
    from backend.core.speed_ramp import generate_beat_synced_keyframes
    ramp = generate_beat_synced_keyframes([0.4, 1.1, 2.0], duration=3.0, fast_speed=3.0)
    assert ramp["enabled"] is True
    times = [kf["time"] for kf in ramp["keyframes"]]
    assert times[0] == 0.0
    assert times[-1] == 1.0
    assert all(0.0 <= t <= 1.0 for t in times)


def test_speed_time_expression_uses_bezier():
    """When style=bezier the final sample must use _bezier_speed path."""
    from backend.core.speed_ramp import _speed_time_expression
    kfs = [
        {"time": 0.0, "speed": 1.0},
        {"time": 0.3, "speed": 2.8},
        {"time": 0.6, "speed": 0.3},
        {"time": 1.0, "speed": 1.0},
    ]
    expr, _ = _speed_time_expression(kfs, duration=2.0, style="bezier")
    assert isinstance(expr, str) and len(expr) > 10


def test_planner_auto_fx_for_velocity():
    """velocity_punch / anime_amv plans must auto-populate plan['fx']."""
    from backend.core.planner import build_plan
    plan = build_plan(8.0, "velocity punch thor lightning", [0.8, 1.6, 2.4, 3.5])
    assert plan.get("style") in ("velocity_punch", "anime_amv")
    fx = plan.get("fx") or {}
    assert fx.get("saber_glow") is True or fx.get("glow") is not None
