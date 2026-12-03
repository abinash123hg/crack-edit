#!/usr/bin/env python3
"""Pre-render reusable CPU effect assets for CRACK-EDIT.

Generates the particle PNG sequences, a brand wordmark, a lens-flare gradient and
a shine band into ``assets/generated``.  ``backend.core.particles`` reuses these
sequences when the width/height/fps/count match, so repeat renders skip the
Pillow frame loop.

Usage::

    python generate_assets.py                       # 1080x1920 @ 30fps, 2s
    python generate_assets.py --size 720x1280 --fps 24
    python generate_assets.py --kinds rain,snow --force
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.core import particles, watermark_pro  # noqa: E402
from backend.core.media import MediaError  # noqa: E402

PARTICLE_KINDS = ("rain", "snow", "sparks", "dust_motes", "confetti")
EXTRA_KINDS = ("logo", "flare", "shine")
DEFAULT_BRAND = "EMERALD PULSE"


def parse_size(value: str) -> tuple[int, int]:
    try:
        width, height = (int(part) for part in value.lower().split("x", 1))
    except (ValueError, TypeError) as exc:
        raise argparse.ArgumentTypeError("size must look like 1080x1920") from exc
    if not (16 <= width <= 2160 and 16 <= height <= 3840):
        raise argparse.ArgumentTypeError("size must be between 16 and 2160x3840")
    return width, height


def parse_kinds(value: str) -> list[str]:
    requested = [item.strip().lower() for item in value.split(",") if item.strip()]
    unknown = [item for item in requested if item not in PARTICLE_KINDS + EXTRA_KINDS]
    if unknown:
        raise argparse.ArgumentTypeError(
            f"unknown asset kinds: {', '.join(unknown)}. "
            f"Choose from {', '.join(PARTICLE_KINDS + EXTRA_KINDS)}."
        )
    return requested


def _lens_flare(path: Path, width: int, height: int) -> Path:
    """Radial white-to-transparent gradient used by ``lens_flare``."""
    try:
        from PIL import Image
    except ImportError as exc:  # pragma: no cover - Pillow is optional
        raise MediaError("generate_assets needs Pillow.") from exc
    size = max(64, min(width, height) // 2)
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    pixels = image.load()
    centre = (size - 1) / 2
    radius = size / 2
    for y in range(size):
        for x in range(size):
            distance = ((x - centre) ** 2 + (y - centre) ** 2) ** 0.5 / radius
            alpha = max(0.0, 1.0 - distance) ** 2.4
            warm = min(255, int(255 * (0.85 + 0.15 * (1.0 - distance))))
            pixels[x, y] = (warm, int(warm * 0.96), int(warm * 0.82), int(235 * alpha))
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path)
    return path


def _shine_band(path: Path, width: int, height: int) -> Path:
    """Diagonal soft light band used by ``logo_shine``."""
    try:
        from PIL import Image
    except ImportError as exc:  # pragma: no cover - Pillow is optional
        raise MediaError("generate_assets needs Pillow.") from exc
    band_width = max(80, width // 4)
    image = Image.new("RGBA", (band_width, height), (0, 0, 0, 0))
    pixels = image.load()
    centre = band_width / 2
    for x in range(band_width):
        alpha = max(0.0, 1.0 - abs(x - centre) / centre) ** 1.6
        for y in range(height):
            # Skew the band so the sweep reads as angled light.
            skew = int((y / max(1, height)) * band_width * 0.35)
            if 0 <= x + skew < band_width:
                pixels[x, y] = (255, 255, 255, int(190 * alpha))
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path)
    return path


def build_assets(
    out: Path,
    *,
    width: int = 1080,
    height: int = 1920,
    fps: int = 30,
    duration: float = 2.0,
    count: int = 60,
    brand: str = DEFAULT_BRAND,
    kinds: Iterable[str] = PARTICLE_KINDS + EXTRA_KINDS,
    force: bool = False,
) -> dict[str, Any]:
    """Generate the requested assets and return a manifest dict."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, Any] = {
        "generated_at": int(time.time()),
        "width": width,
        "height": height,
        "fps": fps,
        "duration": duration,
        "kinds": {},
    }
    for kind in kinds:
        started = time.perf_counter()
        if kind in EXTRA_KINDS:
            target = out / f"{kind}.png"
            if kind == "logo":
                if target.exists() and not force:
                    manifest["kinds"][kind] = {"path": str(target), "cached": True}
                    continue
                watermark_pro.brand_logo_png(brand, out)
                target = out / "brand_logo.png"
            elif kind == "flare":
                if target.exists() and not force:
                    manifest["kinds"][kind] = {"path": str(target), "cached": True}
                    continue
                _lens_flare(target, width, height)
            else:
                if target.exists() and not force:
                    manifest["kinds"][kind] = {"path": str(target), "cached": True}
                    continue
                _shine_band(target, width, height)
            manifest["kinds"][kind] = {
                "path": str(target),
                "cached": False,
                "seconds": round(time.perf_counter() - started, 2),
            }
            continue

        folder = out / kind
        if (folder / "meta.json").exists() and (folder / "0000.png").exists() and not force:
            manifest["kinds"][kind] = {
                "frames_dir": str(folder),
                "cached": True,
            }
            continue
        spec = getattr(particles, kind)(
            {
                "workdir": out,
                "width": width,
                "height": height,
                "fps": fps,
                "duration": duration,
                "count": count,
            }
        )
        manifest["kinds"][kind] = {
            "frames_dir": spec["frames_dir"],
            "count": spec["count"],
            "cached": False,
            "seconds": round(time.perf_counter() - started, 2),
        }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pre-render CRACK-EDIT effect assets.")
    parser.add_argument("--out", type=Path, default=particles.asset_root())
    parser.add_argument("--size", type=parse_size, default=(1080, 1920))
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--frames", type=int, default=100,
                        help="frame count for particle sequences (default 100)")
    parser.add_argument("--duration", type=float, default=None,
                        help="seconds; overrides --frames when set")
    parser.add_argument("--count", type=int, default=60)
    parser.add_argument("--brand", default=DEFAULT_BRAND)
    parser.add_argument("--kinds", type=parse_kinds, default=list(PARTICLE_KINDS + EXTRA_KINDS))
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)

    width, height = args.size
    fps = max(6, min(60, args.fps))
    duration = args.duration if args.duration is not None else max(0.2, args.frames / fps)
    manifest = build_assets(
        args.out,
        width=width,
        height=height,
        fps=fps,
        duration=max(0.2, min(30.0, duration)),
        count=max(1, min(400, args.count)),
        brand=args.brand,
        kinds=args.kinds,
        force=args.force,
    )
    print(f"CRACK-EDIT assets -> {args.out} ({width}x{height} @ {manifest['fps']}fps)")
    for kind, entry in manifest["kinds"].items():
        state = "cached" if entry.get("cached") else f"{entry.get('seconds', 0)}s"
        print(f"  {kind:11} {state}")
    print(f"  manifest     {args.out / 'manifest.json'}")
    print(f"Set {particles.ASSET_ENV} to this folder to make renders reuse it.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
