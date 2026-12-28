"""Hàng đợi tác vụ. Mỗi tác vụ chạy trong tiến trình riêng để cô lập lỗi và bộ nhớ."""

from __future__ import annotations

import json
import logging
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import psutil
from sqlalchemy import select, update

from .. import db, hardware
from ..config import FROZEN, paths
from ..errors import Conflict, NotFound
from ..models import Job, Project
from ..util import NO_WINDOW, new_id, now

log = logging.getLogger("aivc.jobs")

SLOT = {
    "analyze": "ai",
    "preview": "render",
    "export": "render",
    "proxy": "render",
    "model_install": "io",
    "model_verify": "io",
    "url_import": "io",
    "storage_move": "io",
    "integrity": "io",
}
PRIORITY = {"preview": 0}
ACTIVE = ("queued", "running", "paused")
MAX_DEGRADE = 3


class Running:
    def __init__(self, job_id: str, kind: str, proc: subprocess.Popen):
        self.job_id, self.kind, self.proc = job_id, kind, proc
        self.cancelled = False
        self.interrupting = False
        self.final: dict | None = None

    def send(self, cmd: str) -> None:
        try:
            assert self.proc.stdin
            self.proc.stdin.write(cmd.encode() + b"\n")
            self.proc.stdin.flush()
        except (OSError, ValueError):
            pass


def kill_tree(pid: int) -> None:
    try:
        p = psutil.Process(pid)
        for c in [*p.children(recursive=True), p]:
            try:
                c.kill()
            except psutil.Error:
                pass
    except psutil.Error:
        pass


def worker_cmd(job_id: str) -> list[str]:
    return [sys.executable, "worker", job_id] if FROZEN else [sys.executable, "-m", "aivc", "worker", job_id]


class JobManager:
    def __init__(self, limits: dict[str, int] | None = None):
        self._running: dict[str, Running] = {}
        self._lock = threading.RLock()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._fixed_limits = limits
        self.on_finish: list[Callable[[str, str, str], None]] = []

    # ---- vòng đời -------------------------------------------------------
    def start(self) -> None:
        with db.session() as s:
            # App bị tắt đột ngột: đánh dấu để người dùng bấm Tiếp tục.
            s.execute(
                update(Job)
                .where(Job.status.in_(("running", "paused")))
                .values(status="interrupted", message="Ứng dụng đã đóng khi đang xử lý.")
            )
            s.execute(update(Project).where(Project.status == "analyzing").values(status="interrupted"))
        self._thread = threading.Thread(target=self._loop, name="dispatcher", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        with self._lock:
            active = list(self._running.values())
        for r in active:
            r.interrupting = True
            r.send("cancel")
        deadline = time.monotonic() + 4
        for r in active:
            try:
                r.proc.wait(max(0.1, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                kill_tree(r.proc.pid)
        if self._thread:
            self._thread.join(timeout=3)
        end = time.monotonic() + 3
        while self._running and time.monotonic() < end:
            time.sleep(0.05)

    def limits(self) -> dict[str, int]:
        if self._fixed_limits:
            return self._fixed_limits
        p = hardware.choose_profile(paths().load_settings())
        return {"ai": p.ai_jobs, "render": p.render_jobs, "io": 2}

    # ---- thao tác -------------------------------------------------------
    def submit(self, kind: str, title: str, payload: dict[str, Any] | None = None, project_id: str | None = None) -> str:
        with self._lock, db.session() as s:
            if kind in ("analyze", "storage_move"):
                q = select(Job).where(Job.kind == kind, Job.status.in_(ACTIVE))
                if kind == "analyze":
                    q = q.where(Job.project_id == project_id)
                if s.scalars(q).first():
                    raise Conflict("Tác vụ này đang chạy rồi.")
            if kind == "model_install":
                for j in s.scalars(select(Job).where(Job.kind == kind, Job.status.in_(ACTIVE))):
                    if j.payload.get("model_id") == (payload or {}).get("model_id"):
                        raise Conflict("Model này đang được tải.")
            job = Job(id=new_id("job"), kind=kind, title=title, payload=payload or {}, project_id=project_id)
            s.add(job)
        self._wake.set()
        return job.id

    def _get(self, s, job_id: str) -> Job:
        j = s.get(Job, job_id)
        if j is None:
            raise NotFound("Không tìm thấy tác vụ.")
        return j

    def cancel(self, job_id: str) -> None:
        with self._lock:
            r = self._running.get(job_id)
            if r:
                r.cancelled = True
                r.send("cancel")
                threading.Thread(target=self._force_kill, args=(r,), daemon=True).start()
                return
            with db.session() as s:
                j = self._get(s, job_id)
                if j.status in ("done", "cancelled"):
                    raise Conflict("Tác vụ đã kết thúc.")
                j.status, j.message, j.finished_at = "cancelled", "Đã hủy.", now()
                kind, pid = j.kind, j.project_id
        self._finished(job_id, kind, "cancelled", pid)

    def _force_kill(self, r: Running) -> None:
        try:
            r.proc.wait(6)
        except subprocess.TimeoutExpired:
            kill_tree(r.proc.pid)

    def pause(self, job_id: str) -> None:
        with self._lock, db.session() as s:
            j = self._get(s, job_id)
            if j.status not in ("running", "queued"):
                raise Conflict("Chỉ tạm dừng được tác vụ đang chạy hoặc đang chờ.")
            if r := self._running.get(job_id):
                r.send("pause")
            j.status, j.message = "paused", "Đang tạm dừng."

    def resume(self, job_id: str) -> None:
        with self._lock, db.session() as s:
            j = self._get(s, job_id)
            if j.status not in ("paused", "interrupted"):
                raise Conflict("Tác vụ không ở trạng thái tạm dừng.")
            if r := self._running.get(job_id):
                r.send("resume")
                j.status, j.message = "running", ""
            else:
                j.status, j.message = "queued", ""
        self._wake.set()

    def retry(self, job_id: str) -> None:
        with self._lock, db.session() as s:
            j = self._get(s, job_id)
            if j.status not in ("error", "cancelled", "interrupted"):
                raise Conflict("Chỉ thử lại được tác vụ đã lỗi hoặc đã hủy.")
            j.status, j.error, j.error_code, j.hint, j.message = "queued", "", "", "", ""
            j.progress, j.finished_at = 0, None
        self._wake.set()

    def active_for(self, project_id: str) -> list[str]:
        with db.session() as s:
            return list(s.scalars(select(Job.id).where(Job.project_id == project_id, Job.status.in_(ACTIVE))))

    def any_active(self) -> bool:
        with db.session() as s:
            return s.scalars(select(Job.id).where(Job.status.in_(ACTIVE))).first() is not None

    # ---- điều phối ------------------------------------------------------
    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self._dispatch()
            except Exception:
                log.exception("Lỗi điều phối tác vụ")
            self._wake.wait(1.0)
            self._wake.clear()

    def _dispatch(self) -> None:
        with db.session() as s:
            queued = list(s.scalars(select(Job).where(Job.status == "queued").order_by(Job.created_at)))
        if not queued:
            return
        limits = self.limits()
        queued.sort(key=lambda j: PRIORITY.get(j.kind, 1))
        for j in queued:
            slot = SLOT[j.kind]
            with self._lock:
                if self._stop.is_set():
                    return
                if sum(SLOT[r.kind] == slot for r in self._running.values()) < limits[slot]:
                    self._launch(j.id)

    def _launch(self, job_id: str) -> None:
        with db.session() as s:
            j = self._get(s, job_id)
            if j.status != "queued":
                return
            j.status, j.started_at, j.attempts = "running", now(), j.attempts + 1
            kind = j.kind
            if j.project_id and kind == "analyze" and (p := s.get(Project, j.project_id)):
                p.status = "analyzing"
        with open(self.log_path(job_id), "ab") as logf:
            proc = subprocess.Popen(
                worker_cmd(job_id), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=logf, creationflags=NO_WINDOW,
            )  # fmt: skip
        r = Running(job_id, kind, proc)
        self._running[job_id] = r
        threading.Thread(target=self._follow, args=(r,), daemon=True).start()

    @staticmethod
    def log_path(job_id: str) -> Path:
        d = paths().log_dir / "jobs"
        d.mkdir(parents=True, exist_ok=True)
        return d / f"{job_id}.log"

    def _follow(self, r: Running) -> None:
        last_write, pending = 0.0, {}
        assert r.proc.stdout
        for raw in r.proc.stdout:
            try:
                msg = json.loads(raw)
            except ValueError:
                continue
            if msg["type"] == "progress":
                stage_changed = "stage" in msg
                pending.update({k: v for k, v in msg.items() if k != "type"})
                if stage_changed or time.monotonic() - last_write > 0.5:
                    self._update(r.job_id, pending)
                    pending, last_write = {}, time.monotonic()
            else:
                r.final = msg
        code = r.proc.wait()
        self._settle(r, code)

    def _update(self, job_id: str, values: dict) -> None:
        try:
            with db.session() as s:
                s.execute(update(Job).where(Job.id == job_id).values(**values))
        except Exception:
            log.exception("Không ghi được tiến độ")

    def _settle(self, r: Running, code: int) -> None:
        f = r.final or {
            "type": "error",
            "code": "worker_crashed",
            "message": "Tiến trình xử lý dừng đột ngột, thường do thiếu bộ nhớ.",
            "hint": f"Mã thoát {code}.",
        }
        kind = f["type"]
        with self._lock:
            with db.session() as s:
                j = s.get(Job, r.job_id)
                if j is not None:
                    if kind == "done":
                        j.status, j.progress, j.message, j.result = "done", 1, "Hoàn thành", f.get("result", {})
                    elif r.cancelled:
                        j.status, j.message = "cancelled", "Đã hủy."
                    elif r.interrupting or kind == "cancelled":
                        j.status, j.message = "interrupted", "Ứng dụng đã đóng khi đang xử lý."
                    elif f["code"] in ("out_of_memory", "gpu_failed", "worker_crashed") and j.degrade < MAX_DEGRADE:
                        # Tự hạ cấu hình rồi chạy tiếp từ bước gần nhất.
                        j.degrade = max(2, j.degrade + 1) if f["code"] == "gpu_failed" else j.degrade + 1
                        j.status = "queued"
                        j.message = f"{f['message']} Đang thử lại với cấu hình nhẹ hơn."
                    else:
                        j.status = "error"
                        j.error, j.error_code, j.hint = f["message"], f["code"], f.get("hint", "")
                    if j.status != "queued":
                        j.finished_at = now()
                    status, pid = j.status, j.project_id
                else:
                    status, pid = "cancelled", None
            self._running.pop(r.job_id, None)
        self._finished(r.job_id, r.kind, status, pid)
        self._wake.set()

    def _finished(self, job_id: str, kind: str, status: str, project_id: str | None) -> None:
        if kind == "analyze" and project_id and status != "queued":
            with db.session() as s:
                if p := s.get(Project, project_id):
                    p.status = {"done": "ready", "error": "error", "interrupted": "interrupted"}.get(
                        status, "ready" if p.clips else "new"
                    )
        for cb in self.on_finish:
            try:
                cb(job_id, kind, status)
            except Exception:
                log.exception("Lỗi callback")
