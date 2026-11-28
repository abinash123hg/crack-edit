from __future__ import annotations

import os
import shutil
import subprocess
from functools import lru_cache
from typing import Any


@lru_cache(maxsize=1)
def detect_profile() -> dict[str, Any]:
    """Detect Student vs Gaming laptop profile. Cached for the process lifetime."""
    ram_gb = _get_ram_gb()
    has_nvenc = _has_encoder("h264_nvenc")
    has_amf = _has_encoder("h264_amf")
    has_qsv = _has_encoder("h264_qsv")

    # Student mode: low RAM or no useful hardware encoder
    if ram_gb <= 8.5 and not (has_nvenc or has_amf):
        mode = "student"
    else:
        mode = "gaming"

    return {
        "mode": mode,
        "ram_gb": round(ram_gb, 1),
        "has_nvenc": has_nvenc,
        "has_amf": has_amf,
        "has_qsv": has_qsv,
        "ffmpeg_path": shutil.which("ffmpeg") or "",
    }


def get_ffmpeg_settings(mode: str | None = None) -> dict[str, Any]:
    """Return FFmpeg encoding settings based on profile or forced mode."""
    profile = detect_profile()
    chosen = (mode or profile["mode"]).lower()

    if chosen == "student":
        return {
            "mode": "student",
            "width": 1280,
            "height": 720,
            "fps": 30,
            "preset": "ultrafast",
            "crf": 26,
            "threads": 2,
            "video_codec": "libx264",
            "extra": ["-threads", "2"],
            "label": "Student Laptop (Fast & Light)",
        }

    # Gaming / high-spec
    codec = "libx264"
    extra: list[str] = []
    if profile["has_nvenc"]:
        codec = "h264_nvenc"
        extra = ["-preset", "p4", "-rc", "vbr", "-cq", "19"]
    elif profile["has_amf"]:
        codec = "h264_amf"
        extra = ["-quality", "balanced"]
    else:
        extra = ["-preset", "fast", "-crf", "20"]

    return {
        "mode": "gaming",
        "width": 1920,
        "height": 1080,
        "fps": 30,
        "preset": "fast",
        "crf": 20,
        "threads": 0,
        "video_codec": codec,
        "extra": extra,
        "label": "Gaming Laptop (Higher Quality)",
    }


def _get_ram_gb() -> float:
    try:
        import psutil  # optional
        return psutil.virtual_memory().total / (1024 ** 3)
    except Exception:
        pass
    # Fallback: Windows
    try:
        out = subprocess.check_output(
            ["wmic", "ComputerSystem", "get", "TotalPhysicalMemory"],
            text=True, stderr=subprocess.DEVNULL, timeout=5,
        )
        for line in out.splitlines():
            line = line.strip()
            if line.isdigit():
                return int(line) / (1024 ** 3)
    except Exception:
        pass
    # Fallback: Linux / macOS
    try:
        if os.path.exists("/proc/meminfo"):
            with open("/proc/meminfo") as f:
                for line in f:
                    if line.startswith("MemTotal:"):
                        kb = int(line.split()[1])
                        return kb / (1024 ** 2)
    except Exception:
        pass
    return 8.0  # safe default → student mode


def _has_encoder(name: str) -> bool:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return False
    try:
        out = subprocess.check_output(
            [ffmpeg, "-hide_banner", "-encoders"],
            text=True, stderr=subprocess.STDOUT, timeout=8,
        )
        return name in out
    except Exception:
        return False
