"""
CRACK EDIT — Hardware Profile (100% CPU-only)
Detects RAM + CPU cores and returns safe FFmpeg settings.
Never uses NVENC / AMF / QSV / CUDA / OpenCL.
"""
from __future__ import annotations

import os
import platform
from typing import Any


def _get_ram_gb() -> float:
    """Best-effort RAM detection without heavy dependencies."""
    try:
        if platform.system() == "Windows":
            import ctypes
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]
            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
            return stat.ullTotalPhys / (1024 ** 3)
        else:
            # Linux / macOS
            pages = os.sysconf("SC_PAGE_SIZE")
            total = os.sysconf("SC_PHYS_PAGES")
            return (pages * total) / (1024 ** 3)
    except Exception:
        return 8.0  # safe default


def detect_profile(force: str | None = None) -> dict[str, Any]:
    """
    Returns a dict with encoding settings.
    force: "auto" | "student" | "high" | None
    """
    cores = os.cpu_count() or 4
    ram_gb = _get_ram_gb()

    if force == "student":
        mode = "student"
    elif force == "high":
        mode = "high"
    else:
        # Auto
        mode = "student" if (ram_gb <= 8.0 or cores <= 4) else "high"

    if mode == "student":
        return {
            "mode": "student",
            "label": "Student Laptop (Low RAM / Fast)",
            "cores": cores,
            "ram_gb": round(ram_gb, 1),
            "width": 1280,
            "height": 720,
            "fps": 30,
            "preset": "ultrafast",
            "crf": 22,
            "threads": min(2, cores),
            "audio_bitrate": "128k",
            "zoom_scale": 1.5,
            "notes": "Safe mode for 4–8 GB RAM laptops. Fast encode, lower CPU heat.",
        }
    else:
        return {
            "mode": "high",
            "label": "High-Power Laptop (Max CPU Quality)",
            "cores": cores,
            "ram_gb": round(ram_gb, 1),
            "width": 1920,
            "height": 1080,
            "fps": 30,          # still 30 for stability; 60 can be added later
            "preset": "fast",
            "crf": 17,
            "threads": 0,       # let x264 use all cores
            "audio_bitrate": "192k",
            "zoom_scale": 2.0,
            "notes": "Uses all CPU cores for sharper output. Still 100% CPU (libx264).",
        }
