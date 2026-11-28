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
    cores = os.cpu_count() or 2
    ram_gb = _get_ram_gb()
    if force == "ultra_low":
        mode = "ultra_low"
    elif force == "student":
        mode = "student"
    elif force == "high":
        mode = "high"
    else:
        mode = "ultra_low" if ram_gb <= 4.0 else ("student" if ram_gb <= 8.0 or cores <= 4 else "high")

    if mode == "ultra_low":
        return {
            "mode": mode, "label": "Ultra Low-RAM (3–4 GB)",
            "cores": cores, "ram_gb": round(ram_gb, 1),
            "width": 480, "height": 854, "fps": 24,
            "preset": "ultrafast", "crf": 28, "threads": 1,
            "audio_bitrate": "96k", "zoom_scale": 1.15,
            "notes": "One FFmpeg thread, 480p vertical output, no local AI models.",
        }
    if mode == "student":
        return {
            "mode": mode, "label": "Student Laptop (Low RAM)",
            "cores": cores, "ram_gb": round(ram_gb, 1),
            "width": 720, "height": 1280, "fps": 24,
            "preset": "ultrafast", "crf": 25, "threads": min(2, cores),
            "audio_bitrate": "128k", "zoom_scale": 1.5,
            "notes": "Lightweight vertical export for student laptops.",
        }
    return {
        "mode": "high", "label": "High-Power Laptop",
        "cores": cores, "ram_gb": round(ram_gb, 1),
        "width": 1080, "height": 1920, "fps": 30,
        "preset": "fast", "crf": 19, "threads": 0,
        "audio_bitrate": "192k", "zoom_scale": 2.0,
        "notes": "Higher quality CPU-only vertical export.",
    }
