"""Depth and camera-space effects: 2.5D parallax, dolly zoom, rack focus,
depth of field and two-pass warp stabilisation.

CPU only.  Functions that need a second input document the label they read.
"""
from __future__ import annotations

import math
from typing import Any, Mapping

from .filter_utils import FilterError, clamp, coerce_params, graph, segment

__all__ = [
    "depth_of_field",
    "dolly_zoom",
    "parallax_25d",
    "rack_focus",
    "warp_stabilize",
]


def _size(p: Mapping[str, Any]) -> tuple[int, int, int]:
    width = int(clamp(p.get("width", 1080), 16, 4320, "width"))
    height = int(clamp(p.get("height", 1920), 16, 7680, "height"))
    fps = int(clamp(p.get("fps", 30), 12, 120, "fps"))
    return width, height, fps


def parallax_25d(params: Mapping[str, Any] | None = None) -> str:
    """2.5D parallax from a still (background) plus a foreground layer.

    Params: ``bg_label`` (default ``0:v``), ``fg_label`` (extra input holding a
    cut-out, default ``1:v``), ``duration`` (s), ``bg_speed`` (1.0–1.3),
    ``fg_speed`` (1.0–1.6), ``width``/``height``/``fps``.
    """
    p = coerce_params(params)
    bg_label = str(p.get("bg_label") or "0:v").strip("[]")
    fg_label = str(p.get("fg_label") or "1:v").strip("[]")
    width, height, fps = _size(p)
    duration = clamp(p.get("duration", 5.0), 0.5, 60.0, "duration")
    bg_speed = clamp(p.get("bg_speed", 1.08), 1.0, 1.3, "bg_speed")
    fg_speed = clamp(p.get("fg_speed", 1.22), 1.0, 1.6, "fg_speed")
    frames = max(2, int(round(duration * fps)))
    out_label = str(p.get("out_label") or "vout").strip("[]")
    bg_zoom = f"1+{bg_speed - 1.0:.4f}*on/{frames}"
    # ``scale`` only exposes n/t/pos, not zoompan's output-frame counter ``on``.
    fg_zoom = f"min({fg_speed:.4f},1+{fg_speed - 1.0:.4f}*t/{duration:.3f})"

    # ``layers`` lets a caller stack any number of depth planes, each with its
    # own speed; without it the classic background/foreground pair is used.
    raw_layers = p.get("layers")
    layers: list[dict[str, Any]] = []
    if raw_layers is not None:
        if not isinstance(raw_layers, (list, tuple)) or not raw_layers:
            raise FilterError("parallax_25d layers must be a non-empty list.")
        for index, item in enumerate(raw_layers[:4]):
            if not isinstance(item, dict):
                raise FilterError("parallax_25d layers must be objects.")
            label = item.get("label") or item.get("input")
            if not label:
                raise FilterError("parallax_25d layer needs a label.")
            layers.append(
                {
                    "label": str(label).strip("[]"),
                    "speed": clamp(item.get("speed", 1.0 + 0.1 * (index + 1)),
                                   1.0, 1.6, f"layers[{index}].speed"),
                }
            )
    else:
        layers = [{"label": fg_label, "speed": fg_speed}]

    segments = [
        segment(
            bg_label,
            [
                f"zoompan=z='{bg_zoom}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
                f"d={frames}:s={width}x{height}:fps={fps}",
                "setsar=1",
            ],
            "p_bg",
        )
    ]
    current = "p_bg"
    for index, layer in enumerate(layers):
        layer_zoom = (
            f"min({layer['speed']:.4f},1+{layer['speed'] - 1.0:.4f}*t/{duration:.3f})"
        )
        segments.append(
            segment(
                layer["label"],
                [
                    "format=rgba",
                    f"scale=w='iw*({layer_zoom})':h=-1:eval=frame",
                    "setsar=1",
                ],
                f"p_layer{index}",
            )
        )
        target = f"p_mix{index}"
        segments.append(
            f"[{current}][p_layer{index}]overlay=x='(W-w)/2':y='(H-h)/2':"
            f"format=auto,format=yuv420p[{target}]"
        )
        current = target
    segments.append(f"[{current}]format=yuv420p[{out_label}]")
    return graph(*segments)


def dolly_zoom(params: Mapping[str, Any] | None = None) -> str:
    """Vertigo dolly zoom: zoom in while the frame is cropped back.

    Params: ``zoom_in`` (bool, default True), ``amount`` (0.02–0.4),
    ``duration`` (s, 0.2–30), ``width``/``height``/``fps``.
    """
    p = coerce_params(params)
    in_label = str(p.get("in_label") or "0:v").strip("[]")
    out_label = str(p.get("out_label") or "vout").strip("[]")
    width, height, fps = _size(p)
    duration = clamp(p.get("duration", 3.0), 0.2, 30.0, "duration")
    amount = clamp(p.get("amount", 0.12), 0.02, 0.4, "amount")
    zoom_in = bool(p.get("zoom_in", True))
    frames = max(2, int(round(duration * fps)))
    slope = amount / frames
    zoom = f"1+{slope:.6f}*on" if zoom_in else f"{1 + amount:.4f}-{slope:.6f}*on"
    return graph(
        segment(
            in_label,
            [f"fps={fps}", "setsar=1"],
            "dz_in",
        ),
        segment(
            "dz_in",
            [
                f"zoompan=z='{zoom}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
                f"d=1:s={width}x{height}:fps={fps}",
                "setsar=1",
            ],
            out_label,
        ),
    )


def rack_focus(params: Mapping[str, Any] | None = None) -> str:
    """Shift focus at ``transition_at`` by concatenating a sharp head and a
    blurred tail (sigma values in pixels).

    Params: ``transition_at`` (s), ``focus_a`` (0–30), ``focus_b`` (0–30),
    ``duration`` (s, required).
    """
    p = coerce_params(params)
    in_label = str(p.get("in_label") or "0:v").strip("[]")
    out_label = str(p.get("out_label") or "vout").strip("[]")
    transition_at = clamp(p.get("transition_at", 2.0), 0.1, 600.0, "transition_at")
    duration = clamp(p.get("duration"), transition_at + 0.05, 600.0, "duration")
    focus_a = clamp(p.get("focus_a", 0.0), 0.0, 30.0, "focus_a")
    focus_b = clamp(p.get("focus_b", 10.0), 0.0, 30.0, "focus_b")

    def _blur(sigma: float) -> list[str]:
        return [f"gblur=sigma={max(0.1, sigma):.2f}:steps=2"] if sigma > 0.4 else []

    return graph(
        f"[{in_label}]split=2[rf_a][rf_b]",
        segment(
            "rf_a",
            [f"trim=start=0:end={transition_at:.3f}", "setpts=PTS-STARTPTS", "format=yuv420p"]
            + _blur(focus_a),
            "rf_head",
        ),
        segment(
            "rf_b",
            [f"trim=start={transition_at:.3f}", "setpts=PTS-STARTPTS", "format=yuv420p"]
            + _blur(focus_b),
            "rf_tail",
        ),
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
    # White mask selects the blurred second input; black centre keeps sharp input first.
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
        raise FilterError("warp_stabilize needs transforms_path for pass one.")
    path = str(raw_path).replace("\\", "/").replace(":", "\\:")
    smoothing = int(clamp(p.get("smoothing", 20), 2, 60, "smoothing"))
    shakiness = int(clamp(p.get("shakiness", 5), 1, 10, "shakiness"))
    zoom = int(clamp(p.get("zoom", 2), 0, 20, "zoom"))
    detect = segment(
        in_label,
        [f"vidstabdetect=shakiness={shakiness}:accuracy=9:result='{path}'"],
        "stab_detect",
    )
    transform = segment(
        in_label,
        [
            f"vidstabtransform=input='{path}':smoothing={smoothing}:zoom={zoom}:"
            "interpol=bicubic",
            "unsharp=5:5:0.6:5:5:0.0",
            "format=yuv420p",
        ],
        out_label,
    )
    return {"detect": detect, "transform": transform, "transforms_path": str(raw_path)}
