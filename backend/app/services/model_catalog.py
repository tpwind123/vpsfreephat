"""AI Model Manager: catalog, install status, hardware compatibility, licenses.

The catalog (``backend/catalog/models.json``) is curated by hand with license
information checked against the official sources listed in each entry.
"""

from __future__ import annotations

import json
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from sqlalchemy.orm import Session

from app.config import BACKEND_DIR, PROJECT_ROOT
from app.db.models import ModelConfiguration
from app.services import settings_service

CATALOG_PATH = BACKEND_DIR / "catalog" / "models.json"
ENGINES_DIR = PROJECT_ROOT / "engines"

# Downloads are only ever made from these official hosts.
ALLOWED_DOWNLOAD_HOSTS = {"huggingface.co", "github.com"}

COMMERCIAL_LABELS = {
    "allowed": "Cho phép thương mại",
    "needs_review": "Cần xem xét pháp lý trước khi dùng thương mại",
    "not_allowed": "KHÔNG cho phép thương mại",
}


@lru_cache
def load_catalog() -> dict[str, Any]:
    data = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    for m in data["models"]:
        for f in m.get("files", []):
            host = urlparse(f["url"]).hostname or ""
            if host not in ALLOWED_DOWNLOAD_HOSTS:
                raise ValueError(f"Catalog entry {m['key']} uses a non-allowed host: {host}")
    return data


def get_entry(key: str) -> dict[str, Any] | None:
    return next((m for m in load_catalog()["models"] if m["key"] == key), None)


# ---------------------------------------------------------------------------
# Install status
# ---------------------------------------------------------------------------
def fashn_engine_dir(db: Session) -> Path:
    custom = settings_service.get(db, "fashn_vton_dir")
    return Path(custom).expanduser() if custom else ENGINES_DIR / "fashn_vton"


def venv_python(venv_dir: Path) -> Path:
    if sys.platform.startswith("win"):
        return venv_dir / "Scripts" / "python.exe"
    return venv_dir / "bin" / "python"


def comfyui_models_dir(db: Session) -> Path | None:
    base = settings_service.get(db, "comfyui_path")
    if not base:
        return None
    p = Path(base).expanduser()
    # Accept both ".../ComfyUI" and the portable root ".../ComfyUI_windows_portable"
    for cand in (p / "models", p / "ComfyUI" / "models"):
        if cand.is_dir():
            return cand
    return p / "models"


def install_status(db: Session, entry: dict[str, Any]) -> dict[str, Any]:
    """Return {"state": installed|partial|not_installed|not_applicable|unknown, "details": [...]}"""
    engine = entry.get("engine", "")
    if engine == "native:fashn_vton":
        d = fashn_engine_dir(db)
        checks = {
            "Môi trường Python riêng (venv)": venv_python(d / "venv").exists(),
            "Trọng số model.safetensors": (d / "weights" / "model.safetensors").exists(),
            "DWPose yolox_l.onnx": (d / "weights" / "dwpose" / "yolox_l.onnx").exists(),
            "DWPose dw-ll_ucoco_384.onnx": (d / "weights" / "dwpose" / "dw-ll_ucoco_384.onnx").exists(),
        }
        ok = sum(checks.values())
        state = "installed" if ok == len(checks) else ("partial" if ok else "not_installed")
        return {"state": state, "details": [{"item": k, "ok": v} for k, v in checks.items()], "path": str(d)}

    files = entry.get("files", [])
    if engine == "comfyui" and files:
        models_dir = comfyui_models_dir(db)
        if models_dir is None:
            return {"state": "unknown", "details": [], "reason": "Chưa cấu hình thư mục ComfyUI trong Cài đặt"}
        details = []
        for f in files:
            p = models_dir / f["dest"] / f["name"]
            details.append({"item": f"{f['dest']}/{f['name']}", "ok": p.exists()})
        ok = sum(d["ok"] for d in details)
        state = "installed" if ok == len(details) else ("partial" if ok else "not_installed")
        return {"state": state, "details": details, "path": str(models_dir)}
    if engine == "comfyui":
        return {"state": "unknown", "details": [],
                "reason": "Model này được cài qua ComfyUI (node pack / template). Hãy nhập workflow tương ứng để ứng dụng sử dụng."}
    return {"state": "not_applicable", "details": [], "reason": entry.get("install", {}).get("notes", "")}


# ---------------------------------------------------------------------------
# Compatibility with this machine
# ---------------------------------------------------------------------------
def compatibility(entry: dict[str, Any], hw: dict[str, Any] | None) -> dict[str, Any]:
    """status: compatible | limited | incompatible | unknown"""
    req = entry.get("requirements", {})
    if hw is None:
        return {"status": "unknown", "reasons": ["Chưa kiểm tra cấu hình máy (vào trang Hardware Check)"]}
    reasons: list[str] = []
    status = "compatible"
    min_vram = req.get("min_vram_gb", 0) or 0
    rec_vram = req.get("recommended_vram_gb", 0) or 0
    vram = hw.get("assessment", {}).get("best_gpu_vram_gb", 0) or 0
    if min_vram > 0:
        if vram == 0:
            status = "incompatible"
            reasons.append(f"Cần GPU NVIDIA ≥ {min_vram} GB VRAM, máy không có GPU NVIDIA")
            if req.get("cpu_fallback"):
                reasons.append(req["cpu_fallback"])
        elif vram < min_vram:
            status = "incompatible"
            reasons.append(f"VRAM {vram} GB < tối thiểu {min_vram} GB")
        elif vram < rec_vram:
            status = "limited"
            reasons.append(f"VRAM {vram} GB thấp hơn mức khuyến nghị {rec_vram} GB: chậm hơn, cần độ phân giải thấp")
    ram = hw.get("ram", {}).get("total_gb")
    min_ram = req.get("min_ram_gb", 0) or 0
    if ram is not None and ram < min_ram * 0.92:  # "16 GB" machines report ~15.7 GB
        if status == "compatible":
            status = "limited"
        reasons.append(f"RAM {ram} GB < khuyến nghị {min_ram} GB")
    free = hw.get("disk", {}).get("free_gb")
    need = req.get("disk_gb", 0) or 0
    if free is not None and need and free < need * 1.1:
        status = "incompatible"
        reasons.append(f"Ổ đĩa chỉ còn {free} GB, cần ~{need} GB")
    if not reasons:
        reasons.append("Đáp ứng yêu cầu công bố")
    return {"status": status, "reasons": reasons}


def license_gate(db: Session, entry: dict[str, Any]) -> dict[str, Any]:
    """Can the user use / download this model given the commercial setting?"""
    commercial = settings_service.get(db, "commercial_use")
    cu = entry["license"]["commercial_use"]
    cfg = db.query(ModelConfiguration).filter_by(catalog_key=entry["key"]).first()
    acknowledged = bool(cfg and cfg.license_acknowledged)
    if commercial and cu == "not_allowed":
        return {"allowed": False, "needs_ack": False, "acknowledged": acknowledged,
                "reason": "Giấy phép không cho phép thương mại, đang bật chế độ 'Mục đích thương mại'."}
    if cu == "needs_review" or (cu == "not_allowed" and not commercial):
        return {"allowed": acknowledged, "needs_ack": True, "acknowledged": acknowledged,
                "reason": "" if acknowledged else "Bạn cần đọc và xác nhận điều khoản giấy phép trước khi dùng."}
    return {"allowed": True, "needs_ack": False, "acknowledged": acknowledged, "reason": ""}


def get_config_row(db: Session, key: str) -> ModelConfiguration:
    row = db.query(ModelConfiguration).filter_by(catalog_key=key).first()
    if row is None:
        row = ModelConfiguration(catalog_key=key)
        db.add(row)
        db.flush()
    return row


def describe_all(db: Session, hw: dict[str, Any] | None) -> list[dict[str, Any]]:
    out = []
    for entry in load_catalog()["models"]:
        cfg = db.query(ModelConfiguration).filter_by(catalog_key=entry["key"]).first()
        out.append({
            **entry,
            "commercial_label": COMMERCIAL_LABELS.get(entry["license"]["commercial_use"], ""),
            "install_status": install_status(db, entry),
            "compatibility": compatibility(entry, hw),
            "license_gate": license_gate(db, entry),
            "selected": bool(cfg and cfg.selected),
            "last_test": {
                "status": cfg.last_test_status if cfg else "",
                "message": cfg.last_test_message if cfg else "",
                "at": cfg.last_test_at.isoformat() if cfg and cfg.last_test_at else None,
            },
            "download_size_gb": round(sum(f.get("size_gb", 0) for f in entry.get("files", [])), 2),
        })
    return out
