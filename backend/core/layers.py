"""Layer stack: adjustment layers, blend modes and track mattes.

Why this exists
---------------
The renderer was a single linear chain. ``composite.track_matte`` and
``composite.blend_mode`` existed but every call was reported as *skipped*
(``render._FX_MULTI_INPUT``) because the single-pass graph had no second video
stream, and ``composite.adjustment_layer`` could only apply an effect to the
whole clip with no time range.

This module adds the missing layer model without breaking the one-encode
architecture:

* **Adjustment layer over a time range** - the base is split into
  before/during/after segments, only the middle one is processed, then all three
  are concatenated. That is exact (no ``enable=`` semantics to get wrong) and
  works for any filter chain, including grades with curves.
* **Overlay stack** - extra assets from the job folder are composited as layers
  with a blend mode, opacity, fit and an optional track matte. Assets are
  resolved through ``render._safe_asset`` by the caller, so a plan can never
  read outside its job folder.

Everything stays CPU-only and produces a normal ``filter_complex`` fragment.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Mapping, Sequence

from .filter_utils import FilterError, clamp

__all__ = [
    "BLEND_MODES",
    "adjustment_layer_range",
    "build_layer_stack",
    "build_layer_stack_stage",
    "clean_layers",
]

#: FFmpeg ``blend`` modes that make sense for a photo/video layer.
BLEND_MODES = {
    "normal", "screen", "multiply", "overlay", "softlight", "hardlight",
    "lighten", "darken", "difference", "addition", "subtract", "exclusion",
    "color_dodge", "color_burn", "linear_light", "vivid_light", "pin_light",
    "divide", "average", "glow", "reflect", "phoenix",
}

MAX_LAYERS = 6
_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}


def adjustment_layer_range(
    *,
    effect: str,
    duration: float,
    start: float = 0.0,
    end: float | None = None,
    in_label: str = "0:v",
    out_label: str = "vout",
) -> str:
    """Apply ``effect`` only between ``start`` and ``end`` (AE adjustment layer).

    ``effect`` is a plain comma chain (``eq=contrast=1.12,curves=...``). The base
    stream is split, the middle slice is processed, and the three slices are
    concatenated, so the effect provably has no effect outside its range.

    The range edges are hard cuts. Softening them needs a cross-dissolve between
    the processed and unprocessed slices, which is not implemented - callers
    that want a ramp should animate the effect values instead.
    """
    if not isinstance(effect, str) or not effect.strip():
        raise FilterError("adjustment_layer needs an effect chain.")
    if any(ch in effect for ch in ";[]"):
        raise FilterError("adjustment_layer effect must be a plain comma chain.")
    total = clamp(duration, 0.05, 600.0, "duration")
    begin = clamp(start, 0.0, total, "start")
    finish = clamp(total if end is None else end, 0.0, total, "end")
    if finish <= begin:
        raise FilterError("adjustment_layer end must be after start.")

    pieces: list[str] = []
    labels: list[str] = []
    if begin > 0.001:
        pieces.append(
            f"[{in_label}]trim=start=0:end={begin:.3f},setpts=PTS-STARTPTS[adj_pre]"
        )
        labels.append("adj_pre")
    pieces.append(
        f"[{in_label}]trim=start={begin:.3f}:end={finish:.3f},"
        f"setpts=PTS-STARTPTS,{effect}[adj_mid]"
    )
    labels.append("adj_mid")
    if finish < total - 0.001:
        pieces.append(
            f"[{in_label}]trim=start={finish:.3f}:end={total:.3f},"
            "setpts=PTS-STARTPTS[adj_post]"
        )
        labels.append("adj_post")

    if len(labels) == 1:
        return ";".join(pieces[:-1] + [
            pieces[-1].replace(f"[{in_label}]", f"[{in_label}]", 1)
            .rsplit("[adj_mid]", 1)[0]
            + f"[{out_label}]"
        ])

    joined = "".join(f"[{label}]" for label in labels)
    pieces.append(
        f"{joined}concat=n={len(labels)}:v=1:a=0,setsar=1,format=yuv420p[{out_label}]"
    )
    # The same input is trimmed three times; split it first so the graph reads
    # one stream instead of three copies of the timeline.
    split = f"[{in_label}]split={len(labels)}" + "".join(
        f"[adj_src_{index}]" for index in range(len(labels))
    )
    rebuilt: list[str] = [split]
    for index, piece in enumerate(pieces):
        if index == 0:
            rebuilt.append(piece.replace(f"[{in_label}]", "[adj_src_0]", 1))
            continue
        rebuilt.append(piece)
    # Rewrite remaining [in_label] uses onto the split outputs in order.
    cursor = 1
    for index, piece in enumerate(rebuilt[1:], start=0):
        if index > 0 and f"[{in_label}]" in piece:
            piece = piece.replace(f"[{in_label}]", f"[adj_src_{cursor}]", 1)
            cursor += 1
            rebuilt[index + 1] = piece
    return ";".join(rebuilt)


def clean_layers(value: Any) -> list[dict[str, Any]]:
    """Normalise a client ``layers`` array; returns ``[]`` when unusable."""
    if not isinstance(value, (list, tuple)):
        return []
    cleaned: list[dict[str, Any]] = []
    for item in list(value)[:MAX_LAYERS]:
        if not isinstance(item, Mapping):
            continue
        asset = str(item.get("asset") or "").strip()
        if not asset:
            continue
        mode = str(item.get("mode") or "normal").strip().lower()
        if mode not in BLEND_MODES:
            mode = "screen" if mode in {"lighten", "add"} else "normal"
        try:
            opacity = float(item.get("opacity", 1.0))
        except (TypeError, ValueError):
            opacity = 1.0
        if not math.isfinite(opacity):
            opacity = 1.0
        entry: dict[str, Any] = {
            "asset": asset,
            "mode": mode,
            "opacity": round(max(0.0, min(1.0, opacity)), 3),
        }
        for key in ("start", "end"):
            if item.get(key) is not None:
                try:
                    number = float(item[key])
                except (TypeError, ValueError):
                    continue
                if math.isfinite(number) and number >= 0.0:
                    entry[key] = round(min(600.0, number), 3)
        matte = str(item.get("matte") or "").strip()
        if matte:
            entry["matte"] = matte
            entry["matte_mode"] = (
                "luma" if str(item.get("matte_mode") or "").lower() == "luma" else "alpha"
            )
        fit = str(item.get("fit") or "cover").strip().lower()
        entry["fit"] = fit if fit in {"cover", "contain"} else "cover"
        cleaned.append(entry)
    return cleaned


def _input_flags(path: Path, fps: int) -> list[str]:
    if path.suffix.lower() in _IMAGE_SUFFIXES:
        return ["-loop", "1", "-framerate", str(max(12, int(fps))), "-i", str(path)]
    return ["-i", str(path)]


def build_layer_stack(
    layers: Sequence[Mapping[str, Any]],
    *,
    width: int,
    height: int,
    fps: int,
    duration: float,
    resolve: Any,
    in_label: str = "0:v",
    out_label: str = "vout",
    input_index: int = 1,
) -> tuple[str, list[list[str]], dict[str, Any]]:
    """Composite ``layers`` over ``in_label``; returns ``(graph, inputs, info)``.

    ``resolve`` is ``render._safe_asset``-style callable: it must return a
    :class:`Path` inside the job folder or ``None``. Anything unresolved is
    reported in ``info["skipped"]`` instead of failing the render.
    """
    info: dict[str, Any] = {"applied": [], "skipped": [], "layers": len(layers)}
    if not layers:
        return "", [], info

    parts: list[str] = []
    inputs: list[list[str]] = []
    current = in_label.strip("[]")
    next_index = int(input_index)

    for order, layer in enumerate(layers):
        asset = resolve(layer.get("asset"))
        if asset is None:
            info["skipped"].append({"layer": order, "reason": "asset outside job folder"})
            continue
        stage = f"ls_stage_{order}"
        chain = [
            f"scale={width}:{height}:force_original_aspect_ratio="
            f"{'increase' if layer.get('fit') != 'contain' else 'decrease'}",
        ]
        if layer.get("fit") == "contain":
            chain.append(f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black@0")
        chain.extend([
            f"crop={width}:{height}",
            "setsar=1",
            "format=rgba",
            f"colorchannelmixer=aa={float(layer.get('opacity', 1.0)):.3f}",
            "trim=duration=" + f"{max(0.05, float(duration)):.3f}",
            "setpts=PTS-STARTPTS",
        ])
        parts.append(f"[{next_index}:v]{','.join(chain)}[ls_raw_{order}]")
        inputs.append(_input_flags(Path(asset), fps))
        next_index += 1
        layer_label = f"ls_raw_{order}"

        matte = resolve(layer.get("matte")) if layer.get("matte") else None
        if matte is not None:
            mode = str(layer.get("matte_mode") or "alpha")
            matte_chain = ["format=gray", f"scale={width}:{height}"]
            if mode == "luma":
                matte_chain.append("lutyuv=y='if(gt(val,80),255,0)'")
            parts.append(
                f"[{next_index}:v]{','.join(matte_chain)}[ls_matte_{order}]"
            )
            parts.append(
                f"[{layer_label}][ls_matte_{order}]alphamerge[ls_matted_{order}]"
            )
            inputs.append(_input_flags(Path(matte), fps))
            next_index += 1
            layer_label = f"ls_matted_{order}"
            mode_name = "overlay"
        else:
            mode_name = str(layer.get("mode") or "normal")

        start = float(layer.get("start") or 0.0)
        end = layer.get("end")
        timing = ""
        if start > 0.0 or end is not None:
            timing = f":enable='between(t,{start:.3f},{(float(end) if end is not None else float(duration)):.3f})'"

        if mode_name in {"normal", "overlay"} and not matte:
            parts.append(
                f"[{current}][{layer_label}]overlay=x=0:y=0:format=auto{timing},"
                f"format=yuv420p[{stage}]"
            )
        else:
            blend_mode = mode_name if mode_name in BLEND_MODES else "normal"
            parts.append(
                f"[{current}]format=gbrp[ls_base_{order}];"
                f"[{layer_label}]format=gbrp[ls_fg_{order}];"
                f"[ls_base_{order}][ls_fg_{order}]blend=all_mode={blend_mode}:"
                f"all_opacity={float(layer.get('opacity', 1.0)):.3f}{timing},"
                f"format=yuv420p[{stage}]"
            )
        current = stage
        info["applied"].append(
            {
                "layer": order,
                "mode": mode_name,
                "matte": bool(matte),
                "start": start,
                "end": end,
            }
        )

    if not info["applied"]:
        return "", [], info
    if current != out_label.strip("[]"):
        parts.append(f"[{current}]format=yuv420p[{out_label}]")
    return ";".join(parts), inputs, info


def build_layer_stack_stage(
    plan: Mapping[str, Any],
    *,
    width: int,
    height: int,
    fps: int,
    duration: float,
    resolve: Any,
    in_label: str,
    out_label: str,
    input_index: int,
) -> tuple[str, list[list[str]], dict[str, Any]]:
    """Read ``plan["layers"]`` and build the overlay stage for it."""
    layers = clean_layers(plan.get("layers"))
    if not layers:
        return "", [], {"applied": [], "skipped": [], "layers": 0}
    return build_layer_stack(
        layers,
        width=width,
        height=height,
        fps=fps,
        duration=duration,
        resolve=resolve,
        in_label=in_label,
        out_label=out_label,
        input_index=input_index,
    )
