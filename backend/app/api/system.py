"""Health, engine status, dashboard, hardware, settings, backups, analytics."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app import __version__
from app.api.common import job_out, video_out
from app.config import get_config
from app.db.database import backup_database, get_db, list_backups
from app.db.models import GeneratedImage, GeneratedVideo, Job, MasterFrame, Product, Talent, UsageLog
from app.services import ffmpeg as ff
from app.services import hardware, model_catalog, settings_service, storage, tryon_service
from app.services.comfyui_client import ComfyUIClient
from app.services.hardware_cache import last_report, scan_and_store

router = APIRouter(prefix="/api", tags=["system"])

PHASES = [
    {"phase": 1, "name": "Local MVP", "items": [
        ("Giao diện + Dashboard", "done"), ("Upload người mẫu / sản phẩm", "done"), ("Hardware Detection", "done"),
        ("Kết nối ComfyUI", "done"), ("Model Manager cơ bản", "done"),
        ("Virtual Try-On (FASHN VTON / workflow ComfyUI)", "needs_gpu"), ("Master Reference Frame", "done"),
        ("FFmpeg Photo Motion Video", "done"), ("Xuất MP4", "done")]},
    {"phase": 2, "name": "AI Video Pro", "items": [
        ("Image-to-Video (Wan 2.2 qua ComfyUI)", "experimental"), ("Motion Generator (preset prompt)", "experimental"),
        ("Face Identity Lock", "planned"), ("Product Consistency Lock", "planned"),
        ("Temporal Consistency", "planned"), ("Quality Control tự động", "planned"), ("Tự động sửa lỗi", "planned")]},
    {"phase": 3, "name": "Content Automation", "items": [
        ("Affiliate Script Writer", "planned"), ("Voice Studio (TTS)", "planned"), ("Phụ đề", "planned"),
        ("Product Intelligence", "planned"), ("Bulk Video Factory", "planned"), ("Campaign Manager", "planned"),
        ("Video Editor", "planned")]},
    {"phase": 4, "name": "Advanced", "items": [
        ("Analytics nâng cao", "planned"), ("Model Manager nâng cao", "planned"), ("Tối ưu GPU", "planned"),
        ("Batch Processing", "planned"), ("Thư viện template", "planned")]},
]


@router.get("/health")
def health():
    return {"ok": True, "version": __version__}


def engine_status(db: Session) -> dict[str, Any]:
    app = settings_service.get_all(db)
    ffp = ff.locate(app["ffmpeg_path"])
    comfy = ComfyUIClient(app["comfyui_url"]).ping()
    engines = tryon_service.list_engines(db)
    return {
        "ffmpeg": {"ok": ffp is not None, "version": ffp.version if ffp else None,
                   "label": "SẴN SÀNG" if ffp else "CHƯA CÀI ĐẶT"},
        "comfyui": {**comfy, "label": "ĐANG CHẠY" if comfy["online"] else "KHÔNG KẾT NỐI"},
        "tryon": {"ok": any(e["ready"] for e in engines),
                  "label": "SẴN SÀNG" if any(e["ready"] for e in engines) else "CHƯA ĐƯỢC CẤU HÌNH",
                  "engines": [{"id": e["id"], "name": e["name"], "status": e["status_label"]} for e in engines]},
        "photo_motion": {"ok": ffp is not None, "label": "SẴN SÀNG" if ffp else "CẦN FFMPEG"},
        "face_lock": {"ok": False, "label": "CHƯA TRIỂN KHAI (Phase 2)"},
        "quality_control": {"ok": False, "label": "CHƯA TRIỂN KHAI (Phase 2)"},
    }


@router.get("/system/status")
def system_status(db: Session = Depends(get_db)):
    return {"version": __version__, "engines": engine_status(db), "phases": PHASES,
            "data_dir": str(get_config().data_dir)}


@router.get("/system/live")
def live():
    return hardware.live_usage()


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db)):
    cfg = get_config()
    vids = db.query(GeneratedVideo)
    return {
        "counts": {
            "videos_total": vids.count(),
            "videos_completed": vids.filter(GeneratedVideo.status == "completed").count(),
            "videos_processing": db.query(GeneratedVideo).filter(GeneratedVideo.status.in_(["queued", "processing"])).count(),
            "videos_failed": db.query(GeneratedVideo).filter(GeneratedVideo.status == "failed").count(),
            "products": db.query(Product).count(),
            "talents": db.query(Talent).count(),
            "tryon_images": db.query(GeneratedImage).count(),
            "master_frames": db.query(MasterFrame).count(),
        },
        "storage": {"data_dir": str(cfg.data_dir), "used_bytes": storage.dir_size_bytes(cfg.data_dir),
                    "disk": hardware.disk_info(cfg.data_dir)},
        "recent_videos": [video_out(v) for v in db.query(GeneratedVideo).order_by(GeneratedVideo.id.desc()).limit(8).all()],
        "active_jobs": [job_out(j) for j in db.query(Job).filter(Job.status.in_(["queued", "running", "paused"]))
                        .order_by(Job.id).limit(20).all()],
        "engines": engine_status(db),
        "hardware": (last_report(db) or {}).get("assessment"),
    }


# ---------------------------------------------------------------------------
# Hardware
# ---------------------------------------------------------------------------
@router.get("/hardware")
def get_hardware(db: Session = Depends(get_db)):
    report = last_report(db)
    return {"report": report, "models": _model_fit(db, report) if report else []}


@router.post("/hardware/scan")
def scan_hardware(db: Session = Depends(get_db)):
    report = scan_and_store(db)
    return {"report": report, "models": _model_fit(db, report)}


def _model_fit(db: Session, report: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for e in model_catalog.load_catalog()["models"]:
        if e["engine"] == "none":
            continue
        out.append({"key": e["key"], "name": e["name"], "task": e["task"], "phase": e["phase"],
                    "requirements": e["requirements"],
                    "download_size_gb": round(sum(f.get("size_gb", 0) for f in e.get("files", [])), 2)
                    or e["requirements"].get("disk_gb"),
                    "commercial_use": e["license"]["commercial_use"],
                    "compatibility": model_catalog.compatibility(e, report)})
    return out


# ---------------------------------------------------------------------------
# Settings + backups
# ---------------------------------------------------------------------------
@router.get("/settings")
def get_settings(db: Session = Depends(get_db)):
    return {"values": settings_service.get_all(db), "spec": settings_service.describe(),
            "readonly": {"data_dir": str(get_config().data_dir), "host": get_config().host, "port": get_config().port}}


@router.put("/settings")
def put_settings(values: dict[str, Any], db: Session = Depends(get_db)):
    try:
        return {"values": settings_service.update(db, values)}
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/system/backups")
def backups():
    return list_backups()


@router.post("/system/backup")
def make_backup():
    p = backup_database("manual")
    if p is None:
        raise HTTPException(400, "Chưa có dữ liệu để sao lưu")
    return {"ok": True, "name": p.name}


# ---------------------------------------------------------------------------
# Analytics (real numbers from the local DB only; no fake views/sales)
# ---------------------------------------------------------------------------
@router.get("/analytics")
def analytics(db: Session = Depends(get_db)):
    by_status = dict(db.query(GeneratedVideo.status, func.count()).group_by(GeneratedVideo.status).all())
    by_kind = dict(db.query(GeneratedVideo.kind, func.count()).group_by(GeneratedVideo.kind).all())
    done = db.query(GeneratedVideo).filter(GeneratedVideo.status == "completed")
    avg_render = db.query(func.avg(GeneratedVideo.render_seconds)).filter(GeneratedVideo.status == "completed").scalar()
    total_size = db.query(func.sum(GeneratedVideo.size_bytes)).scalar() or 0
    jobs_by = db.query(Job.type, Job.status, func.count()).group_by(Job.type, Job.status).all()
    retries = db.query(func.sum(Job.attempts - 1)).filter(Job.attempts > 1).scalar() or 0
    engines = dict(db.query(GeneratedImage.engine, func.count()).group_by(GeneratedImage.engine).all())
    recent = db.query(UsageLog).order_by(UsageLog.id.desc()).limit(30).all()
    return {
        "videos": {"by_status": by_status, "by_kind": by_kind, "completed": done.count(),
                   "avg_render_seconds": round(avg_render, 1) if avg_render else None,
                   "total_size_bytes": int(total_size),
                   "total_duration_s": round(db.query(func.sum(GeneratedVideo.duration_s)).scalar() or 0, 1)},
        "jobs": [{"type": t, "status": s, "count": c} for t, s, c in jobs_by],
        "retries": int(retries),
        "tryon_by_engine": engines,
        "recent_events": [{"event": u.event, "details": u.details, "at": u.created_at.isoformat()} for u in recent],
        "note": "Chỉ thống kê dữ liệu thật trên máy. Lượt xem / click / doanh số cần kết nối nền tảng (chưa có).",
    }
