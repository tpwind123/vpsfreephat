"""Hardware check from the command line (used by check_hardware.bat).

Runs with the Python standard library only, so it works right after Python is
installed, before setup.bat. It reads the hardware, then compares it with the
model catalog (backend/catalog/models.json). It never downloads or installs
anything.

    python -m app.cli.check_hardware            # readable report
    python -m app.cli.check_hardware --json     # raw JSON
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent
CATALOG = BACKEND_DIR / "catalog" / "models.json"


def _fmt(v, unit: str = "") -> str:
    return "không xác định" if v is None else f"{v}{unit}"


def _fit(entry: dict, hw: dict) -> tuple[str, list[str]]:
    """Same rules as the app's Model Manager (simplified, no database)."""
    req = entry.get("requirements", {})
    vram = hw["assessment"].get("best_gpu_vram_gb") or 0
    min_vram = req.get("min_vram_gb") or 0
    rec_vram = req.get("recommended_vram_gb") or 0
    status, reasons = "PHÙ HỢP", []
    if min_vram:
        if vram == 0:
            status = "KHÔNG CHẠY ĐƯỢC"
            reasons.append(f"cần GPU NVIDIA ≥ {min_vram} GB VRAM")
        elif vram < min_vram:
            status = "KHÔNG CHẠY ĐƯỢC"
            reasons.append(f"VRAM {vram} GB < tối thiểu {min_vram} GB")
        elif vram < rec_vram:
            status = "HẠN CHẾ"
            reasons.append(f"VRAM dưới mức khuyến nghị {rec_vram} GB (chậm, độ phân giải thấp)")
    ram = hw["ram"].get("total_gb")
    min_ram = req.get("min_ram_gb") or 0
    if ram is not None and ram < min_ram * 0.92:
        if status == "PHÙ HỢP":
            status = "HẠN CHẾ"
        reasons.append(f"RAM {ram} GB < khuyến nghị {min_ram} GB")
    free = hw["disk"].get("free_gb")
    need = req.get("disk_gb") or 0
    if free is not None and need and free < need * 1.1:
        if status == "PHÙ HỢP":
            status = "HẠN CHẾ"
        reasons.append(f"ổ đĩa trống {free} GB, cần ~{need} GB")
    lic = entry.get("license", {}).get("commercial_use")
    if lic == "not_allowed":
        status = "KHÔNG DÙNG – GIẤY PHÉP"
        reasons.append("giấy phép KHÔNG cho phép thương mại")
    elif lic == "needs_review":
        reasons.append("giấy phép cần bạn tự xem xét trước khi dùng thương mại")
    return status, reasons


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Kiểm tra cấu hình máy cho AI Affiliate Video Studio Pro")
    parser.add_argument("--json", action="store_true", help="in kết quả dạng JSON")
    args = parser.parse_args(argv)

    try:  # Windows console: print Vietnamese correctly
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except Exception:
        pass

    sys.path.insert(0, str(BACKEND_DIR))
    from app.services import hardware

    data_dir = Path(os.environ.get("AAVS_DATA_DIR") or PROJECT_ROOT / "data")
    data_dir.mkdir(parents=True, exist_ok=True)
    hw = hardware.detect(data_dir)
    if args.json:
        print(json.dumps(hw, ensure_ascii=False, indent=2))
        return 0

    line = "=" * 64
    print(line)
    print(" KIỂM TRA CẤU HÌNH MÁY – AI Affiliate Video Studio Pro")
    print(line)
    o = hw["os"]
    print(f"Hệ điều hành : {o['system']} {o['release']} ({o['machine']})")
    print(f"Python       : {o['python']}")
    c = hw["cpu"]
    print(f"CPU          : {_fmt(c.get('name'))} – {_fmt(c.get('physical'))} nhân / {_fmt(c.get('logical'))} luồng")
    r = hw["ram"]
    print(f"RAM          : {_fmt(r.get('total_gb'), ' GB')} (còn trống {_fmt(r.get('available_gb'), ' GB')})")
    nv = hw["nvidia"]
    if nv.get("available"):
        for g in nv["gpus"]:
            print(f"GPU NVIDIA   : {g.get('name')} – VRAM {_fmt(g.get('vram_total_gb'), ' GB')}, driver {_fmt(g.get('driver_version'))}")
        print(f"CUDA (driver): {_fmt(nv.get('cuda_driver_version'))}")
    else:
        print(f"GPU NVIDIA   : không có – {nv.get('reason', '')}")
    for g in hw.get("other_gpus", []):
        print(f"GPU khác     : {g.get('name')} (ứng dụng chỉ hỗ trợ AI trên GPU NVIDIA)")
    d = hw["disk"]
    print(f"Ổ đĩa dữ liệu: {d.get('path')} – trống {_fmt(d.get('free_gb'), ' GB')} / {_fmt(d.get('total_gb'), ' GB')}")
    print(line)
    a = hw["assessment"]
    print(f"ĐÁNH GIÁ: {a['label']}")
    print(f"  Photo Motion Video (FFmpeg) : {'CÓ' if a['can_photo_motion'] else 'KHÔNG'}")
    print(f"  AI Virtual Try-On           : {'CÓ THỂ' if a['can_ai_tryon'] else 'KHÔNG (cần GPU NVIDIA ≥ 8 GB)'}")
    print(f"  AI Image-to-Video           : {'CÓ THỂ' if a['can_ai_video'] else 'KHÔNG (cần GPU NVIDIA ≥ 12 GB khuyến nghị)'}")
    for n in a.get("notes", []):
        print(f"  ! {n}")
    print(line)

    try:
        catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    except Exception as e:  # pragma: no cover
        print(f"Không đọc được danh mục model: {e}")
        return 0
    print("MODEL TRONG DANH MỤC (chưa tải gì – chỉ đánh giá):")
    for m in catalog.get("models", []):
        status, reasons = _fit(m, hw)
        extra = f" – {'; '.join(reasons)}" if reasons else ""
        print(f"  [{status}] {m.get('name')}{extra}")
    print(line)
    print("Không có model nào được tải tự động. Mở ứng dụng → Model Manager để xem chi tiết,")
    print("đọc giấy phép và xác nhận trước khi tải.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
