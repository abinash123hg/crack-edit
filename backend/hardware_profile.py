"""
CRACK EDIT — hardware profiles for CPU-only rendering.
"""
from __future__ import annotations

import os
import platform
from typing import Any


def _get_ram_gb() -> float:
    try:
        if platform.system() == "Windows":
            import ctypes
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]
            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
            return stat.ullTotalPhys / (1024 ** 3)
        pages = os.sysconf("SC_PAGE_SIZE")
        total = os.sysconf("SC_PHYS_PAGES")
        return (pages * total) / (1024 ** 3)
    except Exception:
        return 8.0


def detect_profile(force: str | None = None) -> dict[str, Any]:
    """Return the one full-quality render profile.

The old tiers (Ultra Low-RAM / Student / High-Power) are gone: every export
now runs full quality - 1080x1920 at 30 fps, x264 ``fast`` at CRF 19, auto
threads, and every effect enabled (Pillow titles, optical flow, full shutter
blur).

Legacy mode names are still *accepted* so saved requests and old clients do
not break, but they no longer downgrade anything - the requested value is
reported in ``requested_mode`` and ignored for quality.

Low-end machines stay usable by asking for a lighter *export*, not a weaker
renderer: pass ``quality="720p"``/``"480p"`` or ``proxy=true`` to
``/api/render``. Those change resolution and encoder speed only.
"""
    cores = os.cpu_count() or 2
    ram_gb = _get_ram_gb()
    return {
        "mode": "high",
        "requested_mode": force or "auto",
        "label": "Full Quality",
        "cores": cores,
        "ram_gb": round(ram_gb, 1),
        "width": 1080,
        "height": 1920,
        "fps": 30,
        "preset": "fast",
        "crf": 19,
        "threads": 0,
        "audio_bitrate": "192k",
        "zoom_scale": 2.0,
        "notes": (
            "Full quality is the only tier. Use quality=720p/480p or "
            "proxy=true for a lighter export on slow hardware."
        ),
    }
