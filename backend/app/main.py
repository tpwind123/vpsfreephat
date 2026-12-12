"""FastAPI application entry point.

Run (from the backend folder):  python -m app.main
or:                             uvicorn app.main:app --host 127.0.0.1 --port 8000
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.config import get_config
from app.db.database import SessionLocal, init_engine, run_migrations
from app.logging_setup import setup_logging

# Importing these modules registers their job handlers.
from app.services import downloader, system_jobs, tryon_service, video_service  # noqa: F401
from app.services.jobs import UserFacingError, manager
from app.services.storage import StorageError
from app.services.workflows import WorkflowError, sync_builtins

log = logging.getLogger("app")


@asynccontextmanager
async def lifespan(_: FastAPI):
    cfg = get_config()
    setup_logging(cfg)
    log.info("AI Affiliate Video Studio Pro %s – data folder: %s", __version__, cfg.data_dir)
    init_engine(cfg)
    run_migrations(cfg)
    db = SessionLocal()
    try:
        sync_builtins(db)
    finally:
        db.close()
    if not cfg.disable_workers:
        manager.start()
    yield
    manager.stop()


def create_app() -> FastAPI:
    cfg = get_config()
    app = FastAPI(title="AI Affiliate Video Studio Pro", version=__version__, lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in cfg.cors_origins.split(",") if o.strip()],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(UserFacingError)
    @app.exception_handler(StorageError)
    @app.exception_handler(WorkflowError)
    async def user_error(_: Request, exc: Exception):
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    from app.api import jobs, media, models, products, system, talents, tryon, videos

    for r in (system.router, talents.router, products.router, media.router, tryon.router, videos.router,
              jobs.router, models.router):
        app.include_router(r)

    # Serve the built frontend (Next.js static export) on the same port.
    dist = cfg.frontend_dist
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")

        @app.exception_handler(404)
        async def spa_404(request: Request, exc):
            if request.url.path.startswith("/api/"):
                detail = getattr(exc, "detail", "Không tìm thấy")
                return JSONResponse(status_code=404, content={"detail": detail})
            page = dist / "404.html"
            return FileResponse(page, status_code=404) if page.exists() else JSONResponse({"detail": "Not found"}, 404)
    else:
        @app.get("/")
        def no_frontend():
            return JSONResponse({"message": "Backend đang chạy. Giao diện chưa được build: chạy setup.bat.",
                                 "api_docs": "/docs"})

    return app


app = create_app()


def main() -> None:
    """Entry point for START.bat: runs the server and writes .app.pid so stop.bat can stop it."""
    import os
    import socket

    import uvicorn

    from app.config import PROJECT_ROOT

    cfg = get_config()
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if s.connect_ex((cfg.host, cfg.port)) == 0:
            print(f"Cổng {cfg.port} đang được dùng – có thể ứng dụng đã chạy rồi. "
                  f"Mở http://{cfg.host}:{cfg.port} hoặc chạy stop.bat trước.")
            raise SystemExit(1)
    pid_file = PROJECT_ROOT / ".app.pid"
    pid_file.write_text(str(os.getpid()), encoding="ascii")

    # uvicorn re-raises SIGTERM after a graceful shutdown; turn it into SystemExit
    # so the "finally" below still removes the pid file.
    import signal

    def _exit(signum, frame):  # noqa: ARG001
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, _exit)
    try:
        uvicorn.run("app.main:app", host=cfg.host, port=cfg.port, log_level=cfg.log_level.lower())
    finally:
        try:
            if pid_file.read_text(encoding="ascii").strip() == str(os.getpid()):
                pid_file.unlink()
        except OSError:
            pass


if __name__ == "__main__":
    main()
