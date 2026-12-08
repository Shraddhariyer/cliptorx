"""Cross-platform hardware, GPU/VRAM, FFmpeg encoder, and processing-profile detection."""

from __future__ import annotations

import ctypes
import os
import platform
import shutil
import subprocess
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any

from .common import DATA_DIR

HW_ENCODERS = ("h264_videotoolbox", "h264_nvenc", "h264_qsv", "h264_amf", "h264_mf")


def _ram_gb() -> tuple[float, float]:
    """Return (total_ram_gb, available_ram_gb)."""
    try:
        if os.name == "nt":
            class _MEM(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            mem = _MEM(dwLength=ctypes.sizeof(_MEM))
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)):
                return round(mem.ullTotalPhys / 1e9, 2), round(mem.ullAvailPhys / 1e9, 2)
        elif Path("/proc/meminfo").exists():
            info: dict[str, int] = {}
            for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
                k, _, rest = line.partition(":")
                nums = rest.strip().split()
                if nums and nums[0].isdigit():
                    info[k] = int(nums[0])
            tot = info.get("MemTotal", 0) / 1e6
            avail = info.get("MemAvailable", info.get("MemFree", 0)) / 1e6
            if tot > 0:
                return round(tot, 2), round(avail, 2)
        elif sys.platform == "darwin":
            out = subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True, timeout=3).strip()
            tot = int(out) / 1e9
            return round(tot, 2), round(tot * 0.5, 2)
    except Exception:
        pass
    return 0.0, 0.0


def _nvidia_gpus() -> list[dict[str, Any]]:
    """Query nvidia-smi for GPU name and VRAM if installed."""
    exe = shutil.which("nvidia-smi")
    if not exe:
        return []
    try:
        out = subprocess.check_output(
            [exe, "--query-gpu=name,memory.total,memory.free", "--format=csv,noheader,nounits"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=5,
        )
        gpus = []
        for line in out.strip().splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) >= 3:
                gpus.append({
                    "name": parts[0],
                    "vram_total_mb": int(float(parts[1])),
                    "vram_free_mb": int(float(parts[2])),
                })
        return gpus
    except Exception:
        return []


@lru_cache(maxsize=1)
def probe_encoders() -> list[str]:
    """Probe working H.264 encoders on this machine."""
    if not shutil.which("ffmpeg"):
        return []
    working: list[str] = []
    for enc in (*HW_ENCODERS, "libx264"):
        cmd = [
            "ffmpeg", "-v", "error", "-nostdin", "-f", "lavfi", "-i",
            "color=c=black:s=256x256:d=0.2", "-c:v", enc, "-f", "null", "-",
        ]
        try:
            if subprocess.run(cmd, capture_output=True, timeout=12).returncode == 0:
                working.append(enc)
        except Exception:
            continue
    return working


def detect_hardware(data_dir: Path | None = None, check_encoders: bool = True) -> dict[str, Any]:
    """Collect CPU, RAM, GPU/VRAM, disk, Python, and FFmpeg encoder capabilities + recommendations."""
    target_dir = (data_dir or DATA_DIR)
    probe_dir = target_dir if target_dir.exists() else Path.cwd()
    free_gb = round(shutil.disk_usage(probe_dir).free / 1e9, 1)
    total_ram, avail_ram = _ram_gb()
    gpus = _nvidia_gpus()

    cuda_devices = 0
    try:
        import ctranslate2
        cuda_devices = int(ctranslate2.get_cuda_device_count())
    except Exception:
        cuda_devices = len(gpus)

    encoders = probe_encoders() if check_encoders else []
    hw_encoder = next((e for e in encoders if e != "libx264"), None)
    cpu_count = os.cpu_count() or 2

    if cuda_devices > 0 and max((g.get("vram_total_mb", 0) for g in gpus), default=0) >= 6000:
        rec_profile = "quality"
        rec_scan, rec_cap = "small", "medium"
        rec_device, rec_compute = "cuda", "float16"
    elif cuda_devices > 0:
        rec_profile = "balanced"
        rec_scan, rec_cap = "base", "small"
        rec_device, rec_compute = "cuda", "int8_float16"
    elif total_ram >= 12.0 and cpu_count >= 6:
        rec_profile = "balanced"
        rec_scan, rec_cap = "base", "small"
        rec_device, rec_compute = "cpu", "int8"
    else:
        rec_profile = "lite"
        rec_scan, rec_cap = "tiny", "base"
        rec_device, rec_compute = "cpu", "int8"

    return {
        "os": platform.system(),
        "os_release": platform.release(),
        "arch": platform.machine(),
        "python": platform.python_version(),
        "cpu_cores": cpu_count,
        "cpu_name": platform.processor() or platform.machine(),
        "ram_total_gb": total_ram,
        "ram_available_gb": avail_ram,
        "disk_free_gb": free_gb,
        "cuda_devices": cuda_devices,
        "gpus": gpus,
        "encoders": encoders,
        "recommended_encoder": hw_encoder or ("libx264" if "libx264" in encoders else None),
        "recommended": {
            "profile": rec_profile,
            "device": rec_device,
            "compute_type": rec_compute,
            "scan_model": rec_scan,
            "caption_model": rec_cap,
            "fast_encode": hw_encoder is not None,
            "concurrency": min(4, max(1, cpu_count // 4)),
        },
    }
