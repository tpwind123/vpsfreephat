"""Cài đặt, phần cứng, tác vụ, model, lưu trữ."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import select

from .. import __version__, db, ffmpeg, hardware
from ..config import Settings, paths
from ..errors import AppError, Conflict, NotFound
from ..models import Job, Project
from ..services import model_manager, ollama, storage
from .deps import Jobs, row

router = APIRouter(prefix="/api")


@router.get("/health")
def health():
    return {"ok": True, "version": __version__}


@router.get("/hardware")
def get_hardware():
    hw = hardware.detect()
    st = paths().load_settings()
    profile = hardware.choose_profile(st, hw, model_manager.installed_whisper())
    ideal = hardware.choose_profile(st, hw)
    return {**hw, "nvenc": ffmpeg.nvenc_available(), "profile": profile.dict(), "recommended_model": f"whisper-{ideal.whisper_model}"}


# ---- cài đặt ---------------------------------------------------------------
@router.get("/settings")
def get_settings():
    return paths().load_settings().model_dump()


@router.put("/settings")
def put_settings(new: Settings):
    cur = paths().load_settings()
    # Vị trí lưu chỉ đổi qua "Chuyển thư mục" để dữ liệu cũ không bị bỏ lại.
    new.workspace_dir, new.models_dir, new.export_dir = cur.workspace_dir, cur.models_dir, cur.export_dir
    if new.analysis.clip_min > new.analysis.clip_max:
        raise AppError("Độ dài clip tối thiểu phải nhỏ hơn tối đa.", code="invalid")
    new.analysis.clip_target = min(max(new.analysis.clip_target, new.analysis.clip_min), new.analysis.clip_max)
    ollama.check_url(new.ollama_url)
    paths().save_settings(new)
    return new.model_dump()


@router.get("/ollama")
def ollama_status():
    return ollama.status(paths().load_settings())


# ---- tác vụ ----------------------------------------------------------------
@router.get("/jobs")
def list_jobs(limit: int = 100, project_id: str | None = None):
    with db.session() as s:
        q = select(Job).order_by(Job.created_at.desc()).limit(min(limit, 500))
        if project_id:
            q = q.where(Job.project_id == project_id)
        names = dict(s.execute(select(Project.id, Project.name)).all())
        return [{**row(j), "project_name": names.get(j.project_id)} for j in s.scalars(q)]


@router.get("/jobs/{job_id}")
def get_job(job_id: str):
    with db.session() as s:
        j = s.get(Job, job_id)
        if j is None:
            raise NotFound("Không tìm thấy tác vụ.")
        return row(j)


@router.get("/jobs/{job_id}/log")
def job_log(job_id: str, jobs: Jobs):
    get_job(job_id)
    f = jobs.log_path(job_id)
    if not f.exists():
        return {"text": ""}
    with open(f, "rb") as h:
        h.seek(max(0, f.stat().st_size - 60_000))
        return {"text": h.read().decode("utf-8", "replace"), "path": str(f)}


@router.post("/jobs/{job_id}/{action}")
def job_action(job_id: str, action: str, jobs: Jobs):
    fn = {"cancel": jobs.cancel, "pause": jobs.pause, "resume": jobs.resume, "retry": jobs.retry}.get(action)
    if fn is None:
        raise NotFound("Không có thao tác này.")
    fn(job_id)
    return get_job(job_id)


@router.delete("/jobs")
def clear_history(jobs: Jobs):
    with db.session() as s:
        old = list(s.scalars(select(Job).where(Job.status.in_(("done", "cancelled", "error")))))
        for j in old:
            jobs.log_path(j.id).unlink(missing_ok=True)
            s.delete(j)
    return {"deleted": len(old)}


# ---- model -----------------------------------------------------------------
@router.get("/models")
def list_models():
    return {"dir": str(paths().models), "models": model_manager.listing(hardware.detect())}


@router.post("/models/{model_id}/{action}")
def model_action(model_id: str, action: str, jobs: Jobs):
    spec = model_manager.get_spec(model_id)
    if action == "install":
        return {"job_id": jobs.submit("model_install", f"Tải {spec['name']}", {"model_id": model_id})}
    if action == "verify":
        return {"job_id": jobs.submit("model_verify", f"Kiểm tra {spec['name']}", {"model_id": model_id})}
    raise NotFound("Không có thao tác này.")


@router.delete("/models/{model_id}")
def remove_model(model_id: str):
    with db.session() as s:
        if s.scalars(select(Job.id).where(Job.kind == "analyze", Job.status.in_(("running", "paused")))).first():
            raise Conflict("Đang phân tích video, chưa thể gỡ model.")
    model_manager.remove(model_id)
    return {"ok": True}


# ---- lưu trữ ---------------------------------------------------------------
class MoveIn(BaseModel):
    which: str
    target: str


class CleanIn(BaseModel):
    project_id: str | None = None
    orphans: bool = False


class RestoreIn(BaseModel):
    path: str


@router.get("/storage")
def storage_usage():
    return storage.usage()


@router.post("/storage/cleanup")
def storage_cleanup(b: CleanIn):
    with db.session() as s:
        active = {j.project_id for j in s.scalars(select(Job).where(Job.status.in_(("queued", "running", "paused")))) if j.project_id}
    return storage.cleanup(active, b.project_id, b.orphans)


@router.post("/storage/move")
def storage_move(b: MoveIn, jobs: Jobs):
    if b.which not in storage.LOCATIONS:
        raise AppError("Loại thư mục không hợp lệ.")
    if jobs.any_active():
        raise Conflict("Hãy đợi các tác vụ đang chạy xong trước khi chuyển thư mục.")
    return {"job_id": jobs.submit("storage_move", "Chuyển thư mục lưu trữ", b.model_dump())}


@router.post("/storage/integrity")
def storage_integrity(jobs: Jobs):
    return {"job_id": jobs.submit("integrity", "Kiểm tra toàn vẹn dữ liệu")}


@router.get("/backups")
def backups() -> list[dict[str, Any]]:
    files = sorted(paths().backup_dir.glob("*.db"), key=lambda f: -f.stat().st_mtime)
    return [{"name": f.name, "path": str(f), "size": f.stat().st_size, "mtime": f.stat().st_mtime} for f in files]


@router.post("/backups")
def create_backup():
    return {"path": str(db.backup())}


@router.post("/backups/restore")
def restore_backup(b: RestoreIn, jobs: Jobs):
    f = Path(b.path)
    if not f.is_absolute() or not f.is_file():
        raise NotFound("Không tìm thấy tệp sao lưu.")
    if jobs.any_active():
        raise Conflict("Hãy đợi các tác vụ đang chạy xong trước khi khôi phục.")
    with jobs._lock:
        safety = db.restore(f)
    return {"ok": True, "previous": str(safety)}
