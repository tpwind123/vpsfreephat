"""Hardware detection.

Works with the Python standard library only (``psutil`` is used when present)
so ``check_hardware.bat`` can run right after Python is installed, before the
full setup.

What is detected and how:
- OS / CPU name / cores            : platform, winreg (Windows), /proc/cpuinfo (Linux)
- RAM                              : psutil, or GlobalMemoryStatusEx (Windows) / /proc/meminfo
- NVIDIA GPU, VRAM, driver, CUDA   : ``nvidia-smi`` (installed together with the NVIDIA driver)
- Other GPUs (AMD / Intel)         : Win32_VideoController through PowerShell (Windows only)
- Free disk                        : shutil.disk_usage on the data folder

Nothing here is guessed: a value that cannot be read is returned as ``None``
and the UI shows "không xác định".
"""

from __future__ import annotations

import json
import logging
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

try:  # optional
    import psutil  # type: ignore
except Exception:  # pragma: no cover
    psutil = None  # type: ignore

GB = 1024**3
IS_WINDOWS = sys.platform.startswith("win")
_NO_WINDOW = 0x08000000 if IS_WINDOWS else 0  # CREATE_NO_WINDOW: no console flash


def _run(cmd: list[str], timeout: float = 10) -> str | None:
    try:
        out = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout, creationflags=_NO_WINDOW,
            encoding="utf-8", errors="replace",
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    return out.stdout


def find_nvidia_smi() -> str | None:
    exe = shutil.which("nvidia-smi")
    if exe:
        return exe
    if IS_WINDOWS:
        for base in (os.environ.get("SystemRoot", r"C:\Windows") + r"\System32",
                     os.environ.get("ProgramFiles", r"C:\Program Files") + r"\NVIDIA Corporation\NVSMI"):
            cand = Path(base) / "nvidia-smi.exe"
            if cand.exists():
                return str(cand)
    return None


# ---------------------------------------------------------------------------
# CPU / RAM / OS
# ---------------------------------------------------------------------------
def cpu_name() -> str | None:
    if IS_WINDOWS:
        try:
            import winreg  # type: ignore

            key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0")
            return str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).strip()
        except OSError:
            pass
    try:
        text = Path("/proc/cpuinfo").read_text(errors="ignore")
        m = re.search(r"^model name\s*:\s*(.+)$", text, re.M)
        if m:
            return m.group(1).strip()
    except OSError:
        pass
    if sys.platform == "darwin":
        out = _run(["sysctl", "-n", "machdep.cpu.brand_string"])
        if out:
            return out.strip()
    return platform.processor() or None


def ram_info() -> dict[str, float | None]:
    if psutil is not None:
        vm = psutil.virtual_memory()
        return {"total_gb": round(vm.total / GB, 1), "available_gb": round(vm.available / GB, 1),
                "used_percent": vm.percent}
    if IS_WINDOWS:  # pragma: no cover - windows only fallback
        import ctypes

        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("sullAvailExtendedVirtual", ctypes.c_ulonglong)]

        st = MEMORYSTATUSEX()
        st.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
            return {"total_gb": round(st.ullTotalPhys / GB, 1), "available_gb": round(st.ullAvailPhys / GB, 1),
                    "used_percent": float(st.dwMemoryLoad)}
    try:
        info = {}
        for line in Path("/proc/meminfo").read_text().splitlines():
            k, v = line.split(":", 1)
            info[k] = int(v.strip().split()[0]) * 1024
        total, avail = info["MemTotal"], info.get("MemAvailable", 0)
        return {"total_gb": round(total / GB, 1), "available_gb": round(avail / GB, 1),
                "used_percent": round(100 * (1 - avail / total), 1)}
    except (OSError, KeyError, ValueError):
        return {"total_gb": None, "available_gb": None, "used_percent": None}


def cpu_cores() -> dict[str, int | None]:
    physical = psutil.cpu_count(logical=False) if psutil is not None else None
    return {"physical": physical, "logical": os.cpu_count()}


# ---------------------------------------------------------------------------
# GPU
# ---------------------------------------------------------------------------
def nvidia_gpus() -> dict[str, Any]:
    """Query NVIDIA GPUs through nvidia-smi. Returns {"available": bool, ...}."""
    exe = find_nvidia_smi()
    if not exe:
        return {"available": False, "reason": "Không tìm thấy nvidia-smi (không có GPU NVIDIA hoặc chưa cài driver)"}
    fields = "index,name,memory.total,memory.used,memory.free,driver_version,utilization.gpu,temperature.gpu"
    out = _run([exe, f"--query-gpu={fields}", "--format=csv,noheader,nounits"])
    if out is None:
        return {"available": False, "reason": "nvidia-smi không chạy được (driver lỗi?)"}
    gpus = []
    for line in out.strip().splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 8:
            continue

        def num(x: str) -> float | None:
            try:
                return float(x)
            except ValueError:
                return None

        total_mb, used_mb, free_mb = num(parts[2]), num(parts[3]), num(parts[4])
        gpus.append({
            "index": int(parts[0]) if parts[0].isdigit() else len(gpus),
            "name": parts[1],
            "vendor": "NVIDIA",
            "vram_total_gb": round(total_mb / 1024, 1) if total_mb is not None else None,
            "vram_used_gb": round(used_mb / 1024, 1) if used_mb is not None else None,
            "vram_free_gb": round(free_mb / 1024, 1) if free_mb is not None else None,
            "driver_version": parts[5],
            "utilization_percent": num(parts[6]),
            "temperature_c": num(parts[7]),
        })
    cuda_version = None
    header = _run([exe])
    if header:
        m = re.search(r"CUDA Version:\s*([\d.]+)", header)
        if m:
            cuda_version = m.group(1)
    return {"available": bool(gpus), "gpus": gpus, "cuda_driver_version": cuda_version}


def other_gpus_windows() -> list[dict[str, Any]]:  # pragma: no cover - windows only
    """Non-NVIDIA GPUs (AMD / Intel) on Windows. AdapterRAM is a 32-bit field
    and caps at 4 GB, so VRAM above that is reported as unknown."""
    if not IS_WINDOWS:
        return []
    ps = ("Get-CimInstance Win32_VideoController | "
          "Select-Object Name,AdapterRAM,DriverVersion | ConvertTo-Json -Compress")
    out = _run(["powershell", "-NoProfile", "-Command", ps], timeout=20)
    if not out:
        return []
    try:
        data = json.loads(out)
    except json.JSONDecodeError:
        return []
    if isinstance(data, dict):
        data = [data]
    result = []
    for d in data:
        name = (d.get("Name") or "").strip()
        if not name or "nvidia" in name.lower():
            continue
        ram = d.get("AdapterRAM")
        vram = round(ram / GB, 1) if isinstance(ram, (int, float)) and 0 < ram < 4 * GB - 1 else None
        vendor = "AMD" if ("amd" in name.lower() or "radeon" in name.lower()) else (
            "Intel" if "intel" in name.lower() else "Khác")
        result.append({"name": name, "vendor": vendor, "vram_total_gb": vram,
                       "driver_version": d.get("DriverVersion")})
    return result


def disk_info(path: Path) -> dict[str, Any]:
    try:
        path.mkdir(parents=True, exist_ok=True)
        du = shutil.disk_usage(path)
        return {"path": str(path), "total_gb": round(du.total / GB, 1), "free_gb": round(du.free / GB, 1)}
    except OSError as e:
        return {"path": str(path), "total_gb": None, "free_gb": None, "error": str(e)}


# ---------------------------------------------------------------------------
# Capability assessment
# ---------------------------------------------------------------------------
def assess(nvidia: dict[str, Any], ram_gb: float | None, others: list[dict[str, Any]]) -> dict[str, Any]:
    """Translate raw numbers into a capability tier with Vietnamese explanations.

    Thresholds are conservative and based on the published requirements of the
    models in catalog/models.json. They are guidance, not guarantees.
    """
    vram = 0.0
    gpu_name = None
    if nvidia.get("available"):
        best = max(nvidia["gpus"], key=lambda g: g.get("vram_total_gb") or 0)
        vram = best.get("vram_total_gb") or 0.0
        gpu_name = best["name"]

    notes: list[str] = []
    if not nvidia.get("available"):
        tier = "cpu_only"
        label = "Không có GPU NVIDIA – chỉ dùng được Photo Motion Video (FFmpeg)"
        if others:
            notes.append(
                "Phát hiện GPU " + ", ".join(o["name"] for o in others)
                + ". ComfyUI có hỗ trợ một phần GPU AMD/Intel trên Windows nhưng chậm và kém ổn định;"
                " ứng dụng chưa kiểm thử với các GPU này."
            )
    elif vram < 6:
        tier = "gpu_low"
        label = f"GPU {gpu_name} ({vram} GB VRAM) – quá ít VRAM cho Virtual Try-On / video AI"
    elif vram < 8:
        tier = "gpu_entry"
        label = f"GPU {gpu_name} ({vram} GB VRAM) – có thể thử Try-On ở chế độ tiết kiệm, video AI rất hạn chế"
    elif vram < 12:
        tier = "gpu_mid"
        label = f"GPU {gpu_name} ({vram} GB VRAM) – chạy được Virtual Try-On; video AI 5B ở độ phân giải thấp"
    elif vram < 20:
        tier = "gpu_high"
        label = f"GPU {gpu_name} ({vram} GB VRAM) – Try-On tốt; video AI Wan 2.2 5B ở 720p"
    else:
        tier = "gpu_ultra"
        label = f"GPU {gpu_name} ({vram} GB VRAM) – chạy được cả model video lớn (14B, bản fp8)"

    if ram_gb is not None and ram_gb < 15:  # a "16 GB" PC reports ~15.7 GB
        notes.append(f"RAM {ram_gb} GB thấp: model AI có thể bị chậm do phải dùng bộ nhớ ảo. Khuyến nghị ≥ 16 GB, tốt nhất 32 GB.")
    if nvidia.get("available") and nvidia.get("cuda_driver_version"):
        try:
            if float(nvidia["cuda_driver_version"]) < 12.0:
                notes.append("Driver NVIDIA cũ (hỗ trợ CUDA < 12). Nên cập nhật driver mới nhất từ nvidia.com.")
        except ValueError:
            pass
    return {
        "tier": tier,
        "label": label,
        "best_gpu_vram_gb": vram,
        "can_photo_motion": True,
        "can_ai_tryon": tier in ("gpu_entry", "gpu_mid", "gpu_high", "gpu_ultra"),
        "can_ai_video": tier in ("gpu_mid", "gpu_high", "gpu_ultra"),
        "notes": notes,
    }


def detect(data_dir: Path | None = None) -> dict[str, Any]:
    """Full hardware report (takes ~1-3 s because it spawns nvidia-smi)."""
    if data_dir is None:
        from app.config import get_config

        data_dir = get_config().data_dir
    ram = ram_info()
    nvidia = nvidia_gpus()
    others = other_gpus_windows()
    return {
        "os": {"system": platform.system(), "release": platform.release(), "version": platform.version(),
               "machine": platform.machine(), "python": platform.python_version()},
        "cpu": {"name": cpu_name(), **cpu_cores()},
        "ram": ram,
        "nvidia": nvidia,
        "other_gpus": others,
        "disk": disk_info(data_dir),
        "assessment": assess(nvidia, ram.get("total_gb"), others),
    }


def live_usage() -> dict[str, Any]:
    """Cheap snapshot for the dashboard (RAM + GPU memory/utilisation)."""
    ram = ram_info()
    cpu_percent = psutil.cpu_percent(interval=None) if psutil is not None else None
    gpus = nvidia_gpus()
    return {"ram": ram, "cpu_percent": cpu_percent, "gpus": gpus.get("gpus", []) if gpus.get("available") else []}
