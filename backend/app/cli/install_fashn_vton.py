"""Installer for the FASHN VTON v1.5 engine (used by engines\\install_fashn_vton.bat).

What it does, only after the user types the confirmation:
  1. checks for an NVIDIA GPU (>= 8 GB VRAM), free disk space and Python version
  2. creates a separate Python environment: engines/fashn_vton/venv
  3. installs PyTorch with CUDA from the official PyTorch index (download.pytorch.org)
  4. installs fashn-vton from the official GitHub repository, pinned to a known commit
  5. downloads the weights from the official Hugging Face repositories (fashn-ai):
       fashn-ai/fashn-vton-1.5  -> weights/model.safetensors
       fashn-ai/DWPose          -> weights/dwpose/yolox_l.onnx, dw-ll_ucoco_384.onnx
       fashn-ai/fashn-human-parser (cached in engines/fashn_vton/hf_cache)
  6. runs the runner self-test

Standard library only. Nothing here is uploaded anywhere; it only downloads.

    python -m app.cli.install_fashn_vton            # interactive
    python -m app.cli.install_fashn_vton --dry-run  # print the plan only
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent
ENGINE_DIR = PROJECT_ROOT / "engines" / "fashn_vton"
RUNNER = BACKEND_DIR / "runners" / "fashn_vton_runner.py"

FASHN_COMMIT = "194a30deb69ebf9acc445a13a8695a0d85aa16ea"
FASHN_SOURCE = f"https://github.com/fashn-AI/fashn-vton-1.5/archive/{FASHN_COMMIT}.zip"
MIN_VRAM_GB = 8
NEED_DISK_GB = 15  # PyTorch CUDA (~5 GB) + weights (~2.5 GB) + parser + cache, with margin

LICENSE_TEXT = """\
GIẤY PHÉP – vui lòng đọc kỹ:
  * Code fashn-vton-1.5 và trọng số model try-on: Apache-2.0 (cho phép thương mại).
  * Pipeline BẮT BUỘC dùng 'fashn-human-parser' (phân vùng cơ thể). Model này dựa
    trên SegFormer của NVIDIA và chịu giấy phép NVIDIA Source Code License – chỉ cho
    phép sử dụng PHI THƯƠNG MẠI (theo hiểu biết tại thời điểm viết ứng dụng).
  * Vì vậy, dùng cho video Affiliate (thương mại) CẦN BẠN TỰ ĐÁNH GIÁ PHÁP LÝ.
  Nguồn:
    https://github.com/fashn-AI/fashn-vton-1.5
    https://huggingface.co/fashn-ai/fashn-vton-1.5
    https://github.com/fashn-AI/fashn-human-parser
    https://github.com/NVlabs/SegFormer/blob/master/LICENSE
"""


def say(msg: str = "") -> None:
    print(msg, flush=True)


def venv_python() -> Path:
    v = ENGINE_DIR / "venv"
    return v / ("Scripts/python.exe" if sys.platform.startswith("win") else "bin/python")


def run(cmd: list[str], env: dict[str, str] | None = None) -> None:
    say("  > " + " ".join(cmd))
    r = subprocess.run(cmd, env=env)
    if r.returncode != 0:
        raise SystemExit(f"\nLỖI: lệnh trên thất bại (mã {r.returncode}). Xem thông báo phía trên.\n"
                         "Bạn có thể chạy lại script này – các bước đã xong sẽ được bỏ qua nhanh.")


def torch_index(cuda_version: str | None) -> str:
    """Pick the PyTorch wheel index from the CUDA version the driver supports."""
    try:
        major, minor = (int(x) for x in (cuda_version or "0.0").split(".")[:2])
    except ValueError:
        major, minor = 0, 0
    if (major, minor) >= (12, 8):
        return "https://download.pytorch.org/whl/cu128"  # also needed for RTX 50xx
    return "https://download.pytorch.org/whl/cu126"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Cài engine FASHN VTON v1.5")
    ap.add_argument("--dry-run", action="store_true", help="chỉ in kế hoạch, không cài gì")
    ap.add_argument("--yes", action="store_true", help="bỏ qua câu hỏi xác nhận (đã đọc giấy phép)")
    ap.add_argument("--force", action="store_true", help="cài dù không đủ VRAM (không khuyến nghị)")
    args = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except Exception:
        pass

    sys.path.insert(0, str(BACKEND_DIR))
    from app.services import hardware

    say("=" * 64)
    say(" CÀI ĐẶT ENGINE FASHN VTON v1.5 (Virtual Try-On chạy trên máy)")
    say("=" * 64)

    # 1. checks -------------------------------------------------------------
    nv = hardware.nvidia_gpus()
    vram = max((g.get("vram_total_gb") or 0 for g in nv.get("gpus", [])), default=0)
    if not nv.get("available"):
        say(f"GPU NVIDIA: KHÔNG CÓ – {nv.get('reason', '')}")
    else:
        for g in nv["gpus"]:
            say(f"GPU NVIDIA: {g.get('name')} – {g.get('vram_total_gb')} GB VRAM")
        say(f"CUDA (driver hỗ trợ): {nv.get('cuda_driver_version') or 'không xác định'}")
    if vram < MIN_VRAM_GB and not args.force:
        say(f"\nKHÔNG CÀI: FASHN VTON cần GPU NVIDIA có ít nhất ~{MIN_VRAM_GB} GB VRAM.")
        say("Máy bạn vẫn dùng được Photo Motion Video và phương án tải ảnh Master Frame lên.")
        return 2
    disk = hardware.disk_info(PROJECT_ROOT)
    free = disk.get("free_gb")
    say(f"Ổ đĩa trống: {free if free is not None else 'không xác định'} GB (cần khoảng {NEED_DISK_GB} GB)")
    if free is not None and free < NEED_DISK_GB:
        say("\nKHÔNG CÀI: ổ đĩa không đủ chỗ trống.")
        return 2
    if not (3, 10) <= sys.version_info[:2] <= (3, 13):
        say(f"\nKHÔNG CÀI: cần Python 3.10 – 3.13 (đang dùng {sys.version.split()[0]}).")
        return 2

    index = torch_index(nv.get("cuda_driver_version"))
    say("")
    say(LICENSE_TEXT)
    say("SẼ TẢI TỪ INTERNET (chỉ nguồn chính thức):")
    say(f"  - PyTorch CUDA: {index}  (~3–5 GB)")
    say(f"  - fashn-vton:   {FASHN_SOURCE}")
    say("  - Thư viện phụ thuộc từ PyPI (pypi.org)")
    say("  - Trọng số: huggingface.co/fashn-ai/fashn-vton-1.5, fashn-ai/DWPose, fashn-ai/fashn-human-parser (~2.5 GB)")
    say(f"CÀI VÀO: {ENGINE_DIR}")
    say("Không có ảnh hay dữ liệu nào của bạn được gửi đi.")
    say("")
    if args.dry_run:
        say("(--dry-run) Không cài gì.")
        return 0
    if not args.yes:
        ans = input("Gõ  DONG Y  rồi Enter để bắt đầu cài (bất kỳ phím khác để hủy): ").strip().upper()
        if ans not in ("DONG Y", "ĐỒNG Ý", "DONGY"):
            say("Đã hủy. Không có gì được cài.")
            return 1

    ENGINE_DIR.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["HF_HOME"] = str(ENGINE_DIR / "hf_cache")
    env["PYTHONIOENCODING"] = "utf-8"
    py = venv_python()

    # 2. venv ----------------------------------------------------------------
    say("\n[1/5] Tạo môi trường Python riêng...")
    if not py.exists():
        run([sys.executable, "-m", "venv", str(ENGINE_DIR / "venv")])
    run([str(py), "-m", "pip", "install", "--upgrade", "pip"], env)

    # 3. torch ---------------------------------------------------------------
    say("\n[2/5] Cài PyTorch có CUDA (file lớn, có thể mất 10–30 phút)...")
    run([str(py), "-m", "pip", "install", "torch", "torchvision", "--index-url", index], env)

    # 4. fashn-vton ------------------------------------------------------------
    say("\n[3/5] Cài fashn-vton từ GitHub chính thức...")
    run([str(py), "-m", "pip", "install", FASHN_SOURCE], env)

    # 5. weights ---------------------------------------------------------------
    say("\n[4/5] Tải trọng số từ Hugging Face...")
    weights = ENGINE_DIR / "weights"
    script = (
        "from huggingface_hub import hf_hub_download\n"
        "import sys\n"
        "w = sys.argv[1]\n"
        "print('model.safetensors ...', flush=True)\n"
        "hf_hub_download(repo_id='fashn-ai/fashn-vton-1.5', filename='model.safetensors', local_dir=w)\n"
        "for f in ('yolox_l.onnx', 'dw-ll_ucoco_384.onnx'):\n"
        "    print('DWPose/' + f + ' ...', flush=True)\n"
        "    hf_hub_download(repo_id='fashn-ai/DWPose', filename=f, local_dir=w + '/dwpose')\n"
        "print('fashn-human-parser ...', flush=True)\n"
        "from fashn_human_parser import FashnHumanParser\n"
        "FashnHumanParser(device='cpu')\n"
        "print('OK', flush=True)\n"
    )
    run([str(py), "-c", script, str(weights)], env)

    # 6. self test -------------------------------------------------------------
    say("\n[5/5] Tự kiểm tra (PyTorch thấy GPU, đủ trọng số)...")
    out = subprocess.run([str(py), str(RUNNER), "--self-test", "--weights-dir", str(weights)],
                         capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    info = None
    for line in out.stdout.splitlines():
        if line.startswith("{"):
            msg = json.loads(line)
            if msg.get("event") == "result":
                info = msg.get("self_test")
            elif msg.get("event") == "error":
                say("  Lỗi: " + msg.get("message", ""))
    if out.returncode != 0 or info is None:
        say(out.stderr.strip()[-1500:])
        say("\nCài xong nhưng tự kiểm tra CHƯA ĐẠT – xem thông báo phía trên.")
        return 3
    say(f"  PyTorch {info.get('torch')} – CUDA: {'CÓ' if info.get('cuda_available') else 'KHÔNG'}"
        f" {info.get('device_name', '')}")
    if not info.get("cuda_available"):
        say("\nPyTorch KHÔNG thấy GPU (thường do driver NVIDIA cũ). Cập nhật driver rồi chạy lại script.")
        return 3
    say("\nHOÀN TẤT. Mở ứng dụng → Model Manager → FASHN VTON → xác nhận giấy phép → 'Kiểm tra model'.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
