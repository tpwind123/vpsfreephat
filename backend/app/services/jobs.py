"""Persistent background job queue (no Redis needed).

- Jobs live in the ``jobs`` table so they survive restarts and show history.
- Two resource pools with configurable concurrency (Settings):
    * ``gpu``: AI work (try-on, image-to-video). Default 1 to avoid running out of VRAM.
    * ``cpu``: FFmpeg rendering, downloads. Default 2.
- Queued jobs can be paused / resumed / cancelled. A running job can be
  cancelled (handlers check ``ctx.check_cancelled()`` and register callbacks
  that kill FFmpeg or interrupt ComfyUI). Pausing a *running* job is not
  supported: AI engines cannot be suspended mid-inference.
- Failed / cancelled jobs can be retried.
"""

from __future__ import annotations

import logging
import threading
import time
import traceback
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable

from sqlalchemy.orm import Session

from app.db.database import session_scope
from app.db.models import Job, UsageLog
from app.services import settings_service

log = logging.getLogger(__name__)


class JobCancelled(Exception):
    pass


class UserFacingError(Exception):
    """Error whose message is shown as-is to the user (Vietnamese)."""


@dataclass
class HandlerSpec:
    fn: Callable[["JobContext"], dict[str, Any]]
    resource: str  # gpu | cpu


HANDLERS: dict[str, HandlerSpec] = {}


def job_handler(job_type: str, resource: str = "cpu"):
    def deco(fn: Callable[["JobContext"], dict[str, Any]]):
        HANDLERS[job_type] = HandlerSpec(fn, resource)
        return fn

    return deco


@dataclass
class JobContext:
    job_id: int
    payload: dict[str, Any]
    _cancel_callbacks: list[Callable[[], None]] = field(default_factory=list)
    _last_write: float = 0.0
    _cancelled: threading.Event = field(default_factory=threading.Event)

    def progress(self, pct: float, message: str = "", force: bool = False) -> None:
        now = time.monotonic()
        if not force and now - self._last_write < 0.5 and pct < 100:
            return
        self._last_write = now
        with session_scope() as db:
            job = db.get(Job, self.job_id)
            if job is not None:
                job.progress = max(0.0, min(100.0, float(pct)))
                if message:
                    job.message = message
        self.check_cancelled()

    def is_cancelled(self) -> bool:
        if self._cancelled.is_set():
            return True
        with session_scope() as db:
            job = db.get(Job, self.job_id)
            if job is not None and job.cancel_requested:
                self._cancelled.set()
        return self._cancelled.is_set()

    def check_cancelled(self) -> None:
        if self.is_cancelled():
            raise JobCancelled()

    def on_cancel(self, cb: Callable[[], None]) -> None:
        self._cancel_callbacks.append(cb)

    def trigger_cancel(self) -> None:
        self._cancelled.set()
        for cb in list(self._cancel_callbacks):
            try:
                cb()
            except Exception:  # pragma: no cover - best effort
                log.exception("cancel callback failed")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def enqueue(db: Session, job_type: str, payload: dict[str, Any], title: str = "",
            project_id: int | None = None) -> Job:
    if job_type not in HANDLERS:
        raise ValueError(f"Unknown job type {job_type}")
    job = Job(type=job_type, payload=payload, title=title or job_type,
              resource=HANDLERS[job_type].resource, status="queued", project_id=project_id)
    db.add(job)
    db.add(UsageLog(event="job.enqueued", details={"type": job_type}))
    db.commit()
    db.refresh(job)
    manager.wake()
    return job


def execute_job(job_id: int, ctx: JobContext | None = None) -> None:
    """Run one job synchronously in the current thread (used by workers and tests)."""
    with session_scope() as db:
        job = db.get(Job, job_id)
        if job is None:
            return
        spec = HANDLERS.get(job.type)
        job.status = "running"
        job.started_at = _now()
        job.attempts += 1
        job.error = ""
        payload = dict(job.payload or {})
        job_type = job.type
    ctx = ctx or JobContext(job_id=job_id, payload=payload)
    ctx.payload = payload
    t0 = time.monotonic()
    status, result, error = "completed", {}, ""
    try:
        if spec is None:
            raise UserFacingError(f"Loại tác vụ không được hỗ trợ: {job_type}")
        result = spec.fn(ctx) or {}
    except JobCancelled:
        status, error = "cancelled", "Đã hủy theo yêu cầu"
    except UserFacingError as e:
        status, error = "failed", str(e)
    except Exception as e:  # unexpected bug: keep the traceback in logs
        log.error("Job %s failed:\n%s", job_id, traceback.format_exc())
        status, error = "failed", f"Lỗi không mong đợi: {e}"
    with session_scope() as db:
        job = db.get(Job, job_id)
        if job is None:
            return
        job.status = status
        job.result = result
        job.error = error
        job.finished_at = _now()
        if status == "completed":
            job.progress = 100.0
            job.message = job.message or "Hoàn thành"
        db.add(UsageLog(event=f"job.{status}", details={"type": job_type, "job_id": job_id,
                                                         "seconds": round(time.monotonic() - t0, 2)}))
    log.info("Job %s (%s) -> %s %s", job_id, job_type, status, error)


class JobManager:
    def __init__(self) -> None:
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._running: dict[int, tuple[threading.Thread, JobContext, str]] = {}
        self._lock = threading.Lock()

    # -- lifecycle -------------------------------------------------------
    def start(self) -> None:
        self.recover_interrupted()
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="job-dispatcher", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        with self._lock:
            for _, ctx, _ in self._running.values():
                ctx.trigger_cancel()

    def wake(self) -> None:
        self._wake.set()

    @staticmethod
    def recover_interrupted() -> None:
        with session_scope() as db:
            for job in db.query(Job).filter(Job.status == "running").all():
                job.status = "failed"
                job.error = "Bị gián đoạn do ứng dụng đã tắt/khởi động lại. Bấm 'Thử lại' để chạy lại."
                job.finished_at = _now()

    # -- dispatcher ----------------------------------------------------------
    def _limits(self) -> dict[str, int]:
        with session_scope() as db:
            return {"gpu": int(settings_service.get(db, "max_gpu_jobs")),
                    "cpu": int(settings_service.get(db, "max_cpu_jobs"))}

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self._dispatch_once()
            except Exception:  # pragma: no cover
                log.exception("dispatcher error")
            self._wake.wait(timeout=1.0)
            self._wake.clear()

    def _dispatch_once(self) -> None:
        with self._lock:
            for jid in [j for j, (t, _, _) in self._running.items() if not t.is_alive()]:
                self._running.pop(jid, None)
            busy = {"gpu": 0, "cpu": 0}
            for _, _, res in self._running.values():
                busy[res] = busy.get(res, 0) + 1
        limits = self._limits()
        for resource in ("gpu", "cpu"):
            free = limits[resource] - busy.get(resource, 0)
            if free <= 0:
                continue
            with session_scope() as db:
                ids = [j.id for j in db.query(Job).filter(Job.status == "queued", Job.resource == resource)
                       .order_by(Job.id).limit(free).all()]
                for jid in ids:  # claim before starting the thread
                    db.get(Job, jid).status = "running"
            for jid in ids:
                ctx = JobContext(job_id=jid, payload={})
                t = threading.Thread(target=execute_job, args=(jid, ctx), name=f"job-{jid}", daemon=True)
                with self._lock:
                    self._running[jid] = (t, ctx, resource)
                t.start()

    # -- user actions ----------------------------------------------------------
    def cancel(self, db: Session, job: Job) -> Job:
        if job.status in ("queued", "paused"):
            job.status = "cancelled"
            job.error = "Đã hủy trước khi chạy"
            job.finished_at = _now()
        elif job.status == "running":
            job.cancel_requested = True
            with self._lock:
                entry = self._running.get(job.id)
            if entry:
                threading.Thread(target=entry[1].trigger_cancel, daemon=True).start()
        else:
            raise UserFacingError("Tác vụ đã kết thúc, không thể hủy")
        db.commit()
        return job

    def pause(self, db: Session, job: Job) -> Job:
        if job.status != "queued":
            raise UserFacingError("Chỉ tạm dừng được tác vụ đang chờ. Tác vụ AI đang chạy không thể tạm dừng giữa chừng – hãy hủy rồi thử lại sau.")
        job.status = "paused"
        db.commit()
        return job

    def resume(self, db: Session, job: Job) -> Job:
        if job.status != "paused":
            raise UserFacingError("Tác vụ không ở trạng thái tạm dừng")
        job.status = "queued"
        db.commit()
        self.wake()
        return job

    def retry(self, db: Session, job: Job) -> Job:
        if job.status not in ("failed", "cancelled"):
            raise UserFacingError("Chỉ thử lại được tác vụ lỗi hoặc đã hủy")
        job.status = "queued"
        job.progress = 0.0
        job.message = "Đang chờ chạy lại"
        job.error = ""
        job.cancel_requested = False
        job.finished_at = None
        db.commit()
        self.wake()
        return job


manager = JobManager()
