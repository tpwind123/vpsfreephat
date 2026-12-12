"""Job queue API: list, detail, cancel, pause, resume, retry, delete."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.common import job_out, not_found
from app.db.database import get_db
from app.db.models import Job
from app.services.jobs import manager

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


@router.get("")
def list_jobs(status: Optional[str] = None, type: Optional[str] = None, limit: int = 100,
              db: Session = Depends(get_db)):
    q = db.query(Job)
    if status:
        q = q.filter(Job.status.in_(status.split(",")))
    if type:
        q = q.filter(Job.type == type)
    return [job_out(j) for j in q.order_by(Job.id.desc()).limit(max(1, min(limit, 500))).all()]


def _get(db: Session, job_id: int) -> Job:
    j = db.get(Job, job_id)
    if j is None:
        raise not_found("Không tìm thấy tác vụ")
    return j


@router.get("/{job_id}")
def get_job(job_id: int, db: Session = Depends(get_db)):
    return job_out(_get(db, job_id))


@router.post("/{job_id}/cancel")
def cancel(job_id: int, db: Session = Depends(get_db)):
    return job_out(manager.cancel(db, _get(db, job_id)))


@router.post("/{job_id}/pause")
def pause(job_id: int, db: Session = Depends(get_db)):
    return job_out(manager.pause(db, _get(db, job_id)))


@router.post("/{job_id}/resume")
def resume(job_id: int, db: Session = Depends(get_db)):
    return job_out(manager.resume(db, _get(db, job_id)))


@router.post("/{job_id}/retry")
def retry(job_id: int, db: Session = Depends(get_db)):
    job = _get(db, job_id)
    if job.type in ("video.photo_motion", "video.ai_i2v"):
        from app.db.models import GeneratedVideo

        v = db.get(GeneratedVideo, job.payload.get("video_id"))
        if v is None:
            raise HTTPException(400, "Video của tác vụ này đã bị xóa")
        v.status = "queued"
    return job_out(manager.retry(db, job))


@router.delete("/{job_id}")
def delete(job_id: int, db: Session = Depends(get_db)):
    job = _get(db, job_id)
    if job.status in ("running", "queued", "paused"):
        raise HTTPException(400, "Chỉ xóa được tác vụ đã kết thúc")
    db.delete(job)
    db.commit()
    return {"ok": True}
