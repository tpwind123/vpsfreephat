"""Điểm vào chung: `serve` chạy API, `worker` chạy một tác vụ, `selfcheck` kiểm tra bản đóng gói."""

from __future__ import annotations

import argparse
import json
import logging
import os
import secrets
import socket
import sys
import threading
import time


def _watch_parent(pid: int, server) -> None:
    """Giao diện bị tắt đột ngột thì backend cũng tự tắt, không để tiến trình mồ côi."""
    import psutil

    try:
        parent = psutil.Process(pid)
        created = parent.create_time()
    except psutil.Error:
        server.should_exit = True
        return
    while not server.should_exit:
        time.sleep(1.5)
        try:
            if not parent.is_running() or parent.create_time() != created or parent.status() == psutil.STATUS_ZOMBIE:
                raise psutil.NoSuchProcess(pid)
        except psutil.Error:
            server.should_exit = True


def serve(port: int, parent_pid: int | None) -> int:
    import uvicorn

    from .api.app import create_app
    from .config import paths

    log_file = paths().log_dir / "backend.log"
    if log_file.exists() and log_file.stat().st_size > 5 << 20:
        log_file.replace(log_file.with_suffix(".old.log"))
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s",
        handlers=[logging.FileHandler(log_file, encoding="utf-8")],
    )  # fmt: skip
    token = os.environ.pop("AIVC_TOKEN", "") or secrets.token_urlsafe(32)
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", port))  # không bao giờ lắng nghe 0.0.0.0
    app = create_app(token)
    server = uvicorn.Server(uvicorn.Config(app, log_config=None, access_log=False, timeout_graceful_shutdown=3))
    if parent_pid:
        threading.Thread(target=_watch_parent, args=(parent_pid, server), daemon=True).start()

    def announce() -> None:
        while not server.started and not server.should_exit:
            time.sleep(0.02)
        print(json.dumps({"port": sock.getsockname()[1], "token": token, "pid": os.getpid()}), flush=True)

    threading.Thread(target=announce, daemon=True).start()
    server.run(sockets=[sock])
    return 0


def selfcheck() -> int:
    """Nạp mọi thành phần gốc để phát hiện thiếu DLL trong bản đóng gói."""
    out: dict[str, object] = {}
    ok = True

    def check(name, fn):
        nonlocal ok
        try:
            out[name] = fn()
        except Exception as e:  # noqa: BLE001
            ok = False
            out[name] = f"LỖI {type(e).__name__}: {e}"

    def ocr():
        import cv2
        import numpy as np

        from .ai.ocr import VietOCR
        from .services.model_manager import model_dir

        img = np.full((90, 420, 3), 40, np.uint8)
        cv2.putText(img, "GIAM GIA 99K", (20, 60), cv2.FONT_HERSHEY_SIMPLEX, 1.4, (255, 255, 255), 3)
        return [x.text for x in VietOCR(model_dir("ocr-vi")).read(img, 0.3)]

    def face():
        import numpy as np

        from .ai.vision import FaceDetector
        from .services.model_manager import model_dir

        return len(FaceDetector(model_dir("face-yunet")).detect(np.zeros((240, 320, 3), np.uint8)))

    def scene():
        from .pipeline.stages import STAGES

        return len(STAGES)

    def vad():
        import numpy as np
        from faster_whisper.vad import get_speech_timestamps

        return len(get_speech_timestamps(np.zeros(16000, np.float32)))

    def migrate():
        from . import db

        db.migrate()
        return "ok"

    def ff():
        from . import ffmpeg

        return [ffmpeg.binary("ffmpeg"), ffmpeg.binary("ffprobe")]

    check("ffmpeg", ff)
    check("ctranslate2", lambda: __import__("ctranslate2").__version__)
    check("stages", scene)
    check("vad", vad)
    check("ocr", ocr)
    check("face", face)
    check("database", migrate)
    check("hardware", lambda: __import__("aivc.hardware", fromlist=["x"]).detect())
    out["ok"] = ok
    print(json.dumps(out, ensure_ascii=True, indent=1))
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(prog="aivc")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve")
    s.add_argument("--port", type=int, default=0)
    s.add_argument("--parent-pid", type=int)
    w = sub.add_parser("worker")
    w.add_argument("job_id")
    sub.add_parser("selfcheck")
    a = ap.parse_args()
    if a.cmd == "worker":
        from .jobs.worker import main as worker

        return worker(a.job_id)
    if a.cmd == "selfcheck":
        return selfcheck()
    return serve(a.port, a.parent_pid)


if __name__ == "__main__":
    if sys.platform == "win32":
        for stream in (sys.stdout, sys.stderr):
            if stream is not None:
                stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
