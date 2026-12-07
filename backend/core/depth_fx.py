"""Depth and camera-space effects: 2.5D parallax, dolly zoom, rack focus,
depth of field and two-pass VidStab stabilisation.
"""
from __future__ import annotations

from typing import Any, Mapping

from .filter_utils import FilterError, clamp, coerce_params, graph, segment

__all__ = [
    "depth_of_field",
    "parallax_2d",
    "rack_focus",
    "warp_stabilize",
]


def parallax_2d(params: Mapping[str, Any] | None = None) -> str:
    """Simple 2.5D parallax by layering a scaled background.

    Params: ``amount`` (0–0.3 relative shift), ``layers`` (1–4).
    """
    p = coerce_params(params)
    in_label = str(p.get("in_label") or "0:v").strip("[]")
    out_label = str(p.get("out_label") or "vout").strip("[]")
    amount = clamp(p.get("amount", 0.08), 0.0, 0.3, "amount")
    return graph(
        f"[{in_label}]split=2[px_fg][px_bg]",
        segment("px_bg", [f"scale=iw*1.08:ih*1.08", f"crop=iw:ih:(iw-ow)/2+(t*{amount}*W):(ih-oh)/2"], "px_bg2"),
        f"[px_bg2][px_fg]overlay=0:0:format=auto,setsar=1[{out_label}]",
    )


def rack_focus(params: Mapping[str, Any] | None = None) -> str:
    """Animated focus pull: sharp head, soft tail (or reverse).

    Params: ``direction`` ("in"|"out"), ``duration`` (seconds), ``aperture``.
    """
    p = coerce_params(params)
    in_label = str(p.get("in_label") or "0:v").strip("[]")
    out_label = str(p.get("out_label") or "vout").strip("[]")
    duration = clamp(p.get("duration", 1.2), 0.2, 8.0, "duration")
    aperture = clamp(p.get("aperture", 8), 2.0, 30.0, "aperture")
    direction = str(p.get("direction") or "in").lower()
    # Simple two-part concat of sharp then blurred (or reverse)
    if direction == "out":
        head = f"gblur=sigma={aperture:.2f}:steps=2"
        tail = "null"
    else:
        head = "null"
        tail = f"gblur=sigma={aperture:.2f}:steps=2"
    return graph(
        f"[{in_label}]split=2[rf_a][rf_b]",
        segment("rf_a", [head, f"trim=0:{duration/2:.3f}", "setpts=PTS-STARTPTS"], "rf_head"),
        segment("rf_b", [tail, f"trim={duration/2:.3f}", "setpts=PTS-STARTPTS"], "rf_tail"),
        f"[rf_head][rf_tail]concat=n=2:v=1:a=0,setsar=1[{out_label}]",
    )


def depth_of_field(params: Mapping[str, Any] | None = None) -> str:
    """Sharp centre with blurred edges (fake shallow depth of field).

    Params: ``focus_point`` (0–1 of frame width, default 0.5), ``radius``
    (0.1–1.0 relative), ``aperture`` (2–30 px blur), ``feather`` (2–200).
    """
    p = coerce_params(params)
    in_label = str(p.get("in_label") or "0:v").strip("[]")
    out_label = str(p.get("out_label") or "vout").strip("[]")
    radius = clamp(p.get("radius", 0.45), 0.1, 1.0, "radius")
    aperture = clamp(p.get("aperture", 10), 2.0, 30.0, "aperture")
    feather = clamp(p.get("feather", 80), 2.0, 200.0, "feather")
    focus = clamp(p.get("focus_point", 0.5), 0.0, 1.0, "focus_point")
    # Mask is high (white) on the soft edges, low (black) on the sharp centre.
    # maskedmerge: where mask is white → second input; black → first input.
    # Therefore first=sharp, second=blur so centre stays sharp.
    mask = (
        "255*clip((hypot(X-W*"
        f"{focus:.3f},Y-H/2)-W*{radius * 0.6:.3f})/{feather:.1f},0,1)"
    )
    return graph(
        f"[{in_label}]split=3[dof_src][dof_mask_src][dof_fill]",
        segment(
            "dof_src",
            [f"gblur=sigma={aperture:.2f}:steps=2", "format=yuv420p"],
            "dof_blur",
        ),
        segment(
            "dof_mask_src",
            [f"format=gray,geq=lum='{mask}'"],
            "dof_mask",
        ),
        segment("dof_fill", ["format=yuv420p"], "dof_sharp"),
        f"[dof_sharp][dof_blur][dof_mask]maskedmerge,format=yuv420p[{out_label}]",
    )


def warp_stabilize(params: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Two-pass VidStab stabilisation.

    Returns ``{"detect": graph, "transform": graph, "transforms_path": str}``.
    Params: ``transforms_path`` (required), ``smoothing`` (2–60),
    ``shakiness`` (1–10), ``zoom`` (0–20 percent).
    """
    p = coerce_params(params)
    in_label = str(p.get("in_label") or "0:v").strip("[]")
    out_label = str(p.get("out_label") or "vout").strip("[]")
    raw_path = p.get("transforms_path")
    if not raw_path:
        raise FilterError("warp_stabilize requires transforms_path")
    transforms_path = str(raw_path)
    smoothing = int(clamp(p.get("smoothing", 15), 2, 60, "smoothing"))
    shakiness = int(clamp(p.get("shakiness", 5), 1, 10, "shakiness"))
    zoom = clamp(p.get("zoom", 0), 0, 20, "zoom")
    detect = (
        f"[{in_label}]vidstabdetect=shakiness={shakiness}:accuracy=9:"
        f"result={transforms_path}"
    )
    transform = (
        f"[{in_label}]vidstabtransform=input={transforms_path}:"
        f"smoothing={smoothing}:zoom={zoom}:optzoom=1,setsar=1[{out_label}]"
    )
    return {"detect": detect, "transform": transform, "transforms_path": transforms_path}
