"""Phát hiện phần cứng và chọn cấu hình chạy phù hợp."""

from __future__ import annotations

import functools
import os
import platform
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

import psutil

from .config import Settings, paths
from .util import NO_WINDOW

GB = 1 << 30


def _nvidia_smi() -> list[dict]:
    exe = shutil.which("nvidia-smi")
    if not exe and sys.platform == "win32":
        p = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "nvidia-smi.exe"
        exe = str(p) if p.exists() else None
    if not exe:
        return []
    try:
        r = subprocess.run(
            [exe, "--query-gpu=name,memory.total,memory.free,driver_version", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL,
        )  # fmt: skip
    except (OSError, subprocess.TimeoutExpired):
        return []
    out = []
    for line in r.stdout.splitlines() if r.returncode == 0 else []:
        f = [x.strip() for x in line.split(",")]
        try:
            out.append({"name": f[0], "vram": int(f[1]) << 20, "vram_free": int(f[2]) << 20, "driver": f[3]})
        except (IndexError, ValueError):
            continue
    return out


def cuda_runtime_dir() -> Path:
    return paths().models / "cuda-runtime"


@functools.cache
def _prepare_cuda_dlls() -> None:
    """Cho CTranslate2 thấy cuBLAS/cuDNN đã cài qua Model Manager."""
    d = cuda_runtime_dir()
    if sys.platform == "win32" and d.is_dir():
        os.add_dll_directory(str(d))
        os.environ["PATH"] = f"{d}{os.pathsep}{os.environ.get('PATH', '')}"


def cuda_status() -> tuple[bool, str]:
    """(dùng được không, lý do). Không bao giờ ném lỗi."""
    if os.environ.get("AIVC_FORCE_CPU") == "1":
        return False, "Đã tắt GPU bằng AIVC_FORCE_CPU."
    try:
        _prepare_cuda_dlls()
        import ctranslate2

        if ctranslate2.get_cuda_device_count() < 1:
            return False, "Không có GPU NVIDIA hỗ trợ CUDA."
        if sys.platform == "win32":
            import ctypes

            for dll in ("cublas64_12.dll", "cudnn64_9.dll"):
                try:
                    ctypes.WinDLL(dll)
                except OSError:
                    return False, f"Có GPU nhưng thiếu {dll}. Cài gói “CUDA Runtime” trong Quản lý model."
        return True, "CUDA sẵn sàng."
    except Exception as e:  # driver lỗi không được làm sập ứng dụng
        return False, f"Không khởi tạo được CUDA: {e}"


def _cpu_name() -> str:
    if sys.platform == "win32":
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
                return str(winreg.QueryValueEx(k, "ProcessorNameString")[0]).strip()
        except OSError:
            pass
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or platform.machine()


def detect() -> dict:
    vm = psutil.virtual_memory()
    ok, reason = cuda_status()
    p = paths()
    disks = {}
    for label, d in (("workspace", p.workspace), ("models", p.models), ("exports", p.exports)):
        u = shutil.disk_usage(d)
        disks[label] = {"path": str(d), "total": u.total, "free": u.free}
    return {
        "os": f"{platform.system()} {platform.release()}",
        "cpu": {
            "name": _cpu_name(),
            "cores": psutil.cpu_count(logical=False) or psutil.cpu_count() or 1,
            "threads": psutil.cpu_count() or 1,
        },
        "ram": {"total": vm.total, "available": vm.available},
        "gpus": _nvidia_smi(),
        "cuda": {"available": ok, "reason": reason},
        "disks": disks,
    }


@dataclass
class Profile:
    """Cấu hình chạy đã chốt cho một tác vụ."""

    mode: str  # eco|balanced|quality
    device: str  # cpu|cuda
    compute_type: str
    whisper_model: str
    beam_size: int
    batch_size: int  # 0 = không gộp lô
    cpu_threads: int
    ai_jobs: int
    render_jobs: int
    reason: str

    def dict(self) -> dict:
        return asdict(self)


# RAM trống tối thiểu (GB) để chạy int8 trên CPU, và VRAM trống tối thiểu trên GPU.
CPU_NEED = {"tiny": 0.8, "base": 1.0, "small": 1.8, "medium": 3.5, "large-v3-turbo": 4.0, "large-v3": 6.0}
GPU_NEED = {"tiny": 1, "base": 1, "small": 2, "medium": 3.5, "large-v3-turbo": 4, "large-v3": 6}
ORDER = ["tiny", "base", "small", "medium", "large-v3-turbo", "large-v3"]


def choose_profile(
    settings: Settings, hw: dict | None = None, installed: list[str] | None = None, degrade: int = 0
) -> Profile:
    """Chọn thiết bị và model. `degrade` tăng một bậc sau mỗi lần thiếu bộ nhớ."""
    hw = hw or detect()
    ram, avail = hw["ram"]["total"] / GB, hw["ram"]["available"] / GB
    vram = max((g["vram_free"] for g in hw["gpus"]), default=0) / GB
    mode = settings.performance
    if mode == "auto":
        mode = "eco" if ram < 9 else "balanced"
    notes = []
    device = "cpu"
    if settings.device != "cpu":
        if hw["cuda"]["available"] and vram >= 2:
            device = "cuda"
        elif settings.device == "cuda":
            notes.append(f"Chuyển sang CPU: {hw['cuda']['reason']}")
    if degrade >= 1:
        mode = "eco"
        notes.append("Đã hạ cấu hình do thiếu bộ nhớ.")
    if degrade >= 2:
        device = "cpu"

    if device == "cuda":
        ideal = {"eco": "small", "balanced": "large-v3-turbo", "quality": "large-v3"}[mode]
        budget, need = vram, GPU_NEED
        compute = "int8_float16" if mode == "eco" or vram < 6 else "float16"
    else:
        ideal = {"eco": "base", "balanced": "small", "quality": "medium"}[mode]
        budget, need = avail, CPU_NEED
        compute = "int8"
    pinned = settings.analysis.whisper_model
    model = pinned if pinned in ORDER else ideal
    idx = max(0, ORDER.index(model) - max(0, degrade - 1))
    while idx > 0 and need[ORDER[idx]] > budget:
        idx -= 1
    if ORDER[idx] != model:
        notes.append(f"Dùng model {ORDER[idx]} thay cho {model} vì bộ nhớ còn trống không đủ.")
    model = ORDER[idx]
    if installed is not None and model not in installed:
        usable = [m for m in ORDER if m in installed and need[m] <= budget]
        if usable:
            pick = min(usable, key=lambda m: (abs(ORDER.index(m) - idx), -ORDER.index(m)))
            notes.append(f"Model {model} chưa cài, dùng {pick}.")
            model = pick
    threads = hw["cpu"]["cores"]
    return Profile(
        mode=mode,
        device=device,
        compute_type=compute,
        whisper_model=model,
        beam_size={"eco": 1, "balanced": 3, "quality": 5}[mode],
        batch_size=(8 if vram >= 6 else 4) if device == "cuda" else 0,
        cpu_threads=max(1, threads // 2 if mode == "eco" else threads),
        ai_jobs=2 if (device == "cuda" and vram >= 12 and ram >= 24) else 1,
        render_jobs=1 if mode == "eco" else max(1, min(3, threads // 4)),
        reason=" ".join(notes) or "Tự chọn theo phần cứng.",
    )
