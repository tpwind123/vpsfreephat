"""Phía worker: nhận lệnh hủy/tạm dừng và báo tiến độ về tiến trình chính."""

from __future__ import annotations

import json
import subprocess
import threading
import time
from collections.abc import Callable
from typing import Any

import psutil

from ..errors import Cancelled


class Control:
    def __init__(self) -> None:
        self._cancel = threading.Event()
        self._run = threading.Event()
        self._run.set()
        self._procs: set[subprocess.Popen] = set()
        self._lock = threading.Lock()

    def attach(self, p: subprocess.Popen) -> None:
        with self._lock:
            self._procs.add(p)
        if self._cancel.is_set():
            p.kill()

    def detach(self, p: subprocess.Popen) -> None:
        with self._lock:
            self._procs.discard(p)

    def _each(self, fn: Callable[[psutil.Process], None]) -> None:
        with self._lock:
            for p in self._procs:
                try:
                    fn(psutil.Process(p.pid))
                except psutil.Error:
                    pass

    def cancel(self) -> None:
        self._cancel.set()
        self._run.set()
        self._each(lambda p: p.resume())
        self._each(lambda p: p.kill())

    def pause(self) -> None:
        self._run.clear()
        self._each(lambda p: p.suspend())

    def resume(self) -> None:
        self._each(lambda p: p.resume())
        self._run.set()

    def checkpoint(self) -> None:
        """Gọi giữa các đơn vị công việc nhỏ."""
        self._run.wait()
        if self._cancel.is_set():
            raise Cancelled


class JobContext:
    def __init__(self, job: dict[str, Any], ctl: Control | None = None, emit: Callable[[dict], None] | None = None):
        self.job = job
        self.payload: dict[str, Any] = job.get("payload", {})
        self.project_id: str | None = job.get("project_id")
        self.degrade: int = job.get("degrade", 0)
        self.ctl = ctl or Control()
        self._emit = emit or (lambda _: None)
        self._last = (0.0, "", "")

    def checkpoint(self) -> None:
        self.ctl.checkpoint()

    def report(self, progress: float | None = None, *, stage: str | None = None, message: str | None = None) -> None:
        t, last_stage, _ = self._last
        # Giới hạn tần suất, trừ khi đổi bước hoặc hoàn thành.
        if time.monotonic() - t < 0.2 and (stage is None or stage == last_stage) and (progress or 0) < 1:
            return
        self._last = (time.monotonic(), stage if stage is not None else last_stage, message or "")
        msg: dict[str, Any] = {"type": "progress"}
        if progress is not None:
            msg["progress"] = round(max(0.0, min(1.0, progress)), 4)
        if stage is not None:
            msg["stage"] = stage
        if message is not None:
            msg["message"] = message
        self._emit(msg)

    def log(self, text: str) -> None:
        print(time.strftime("[%H:%M:%S] ") + text, flush=True)


def encode(msg: dict) -> bytes:
    return (json.dumps(msg, ensure_ascii=True) + "\n").encode()
