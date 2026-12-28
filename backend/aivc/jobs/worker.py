"""Điểm vào của tiến trình con: chạy đúng một tác vụ rồi thoát."""

from __future__ import annotations

import os
import sys
import threading
import traceback

from .. import db
from ..errors import AppError, Cancelled
from ..models import Job
from .control import Control, JobContext, encode

OOM_MARKERS = ("out of memory", "bad allocation", "cannot allocate", "bad_alloc", "failed to allocate", "std::bad_alloc")
GPU_MARKERS = ("cuda", "cudnn", "cublas")


def classify(e: BaseException) -> tuple[str, str, str]:
    """(mã lỗi, thông điệp, gợi ý)"""
    if isinstance(e, AppError):
        return e.code, e.message, e.hint
    text = f"{type(e).__name__}: {e}"
    low = text.lower()
    if isinstance(e, MemoryError) or any(m in low for m in OOM_MARKERS):
        return "out_of_memory", "Không đủ bộ nhớ để chạy tác vụ.", text[-300:]
    if any(m in low for m in GPU_MARKERS):
        return "gpu_failed", "GPU gặp lỗi khi xử lý.", text[-300:]
    if isinstance(e, OSError) and e.errno == 28:
        return "disk_full", "Ổ đĩa đã đầy.", "Giải phóng dung lượng rồi bấm Thử lại."
    return "unexpected", "Tác vụ gặp lỗi không mong muốn.", text[-400:]


def main(job_id: str) -> int:
    # Tách kênh giao thức khỏi stdout để thư viện in lung tung không làm hỏng JSON.
    out = os.fdopen(os.dup(1), "wb", buffering=0)
    os.dup2(2, 1)
    sys.stdout = sys.stderr
    # Trên Windows, một luồng đang chờ đọc handle stdin chuẩn sẽ làm treo việc nạp DLL,
    # nên đọc lệnh qua bản sao và trỏ stdin chuẩn vào NUL.
    ctl_in = os.fdopen(os.dup(0), "rb", buffering=0)
    null = os.open(os.devnull, os.O_RDONLY)
    os.dup2(null, 0)
    os.close(null)

    lock = threading.Lock()

    def emit(msg: dict) -> None:
        with lock:
            try:
                out.write(encode(msg))
            except OSError:
                ctl.cancel()

    ctl = Control()

    def listen() -> None:
        for raw in ctl_in:
            cmd = raw.decode().strip()
            {"cancel": ctl.cancel, "pause": ctl.pause, "resume": ctl.resume}.get(cmd, lambda: None)()
        ctl.cancel()  # tiến trình chính đã tắt

    threading.Thread(target=listen, daemon=True).start()

    with db.session() as s:
        j = s.get(Job, job_id)
        if j is None:
            emit({"type": "error", "code": "not_found", "message": "Không tìm thấy tác vụ."})
            return 1
        job = {"id": j.id, "kind": j.kind, "payload": j.payload, "project_id": j.project_id, "degrade": j.degrade}

    from .handlers import HANDLERS

    ctx = JobContext(job, ctl, emit)
    ctx.log(f"Bắt đầu {job['kind']} {job['id']} (degrade={job['degrade']})")
    try:
        result = HANDLERS[job["kind"]](ctx) or {}
        ctl.checkpoint()
        emit({"type": "done", "result": result})
        return 0
    except Cancelled:
        ctx.log("Đã hủy")
        emit({"type": "cancelled"})
        return 0
    except BaseException as e:
        traceback.print_exc()
        code, message, hint = classify(e)
        emit({"type": "error", "code": code, "message": message, "hint": hint})
        return 0
    finally:
        sys.stderr.flush()
