"""Ứng dụng FastAPI: chỉ phục vụ localhost, bắt buộc token phiên, kiểm tra Host và Origin."""

from __future__ import annotations

import hmac
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .. import __version__, db
from ..errors import AppError
from ..jobs.manager import JobManager
from . import library, media, projects, system

log = logging.getLogger("aivc.api")
ORIGINS = [
    "http://tauri.localhost",
    "https://tauri.localhost",
    "tauri://localhost",
    "http://localhost:1420",
    "http://127.0.0.1:1420",
]


def create_app(token: str, manager: JobManager | None = None) -> FastAPI:
    mgr = manager or JobManager()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        db.migrate()
        mgr.start()
        yield
        mgr.stop()
        db.dispose()

    app = FastAPI(title="AI Affiliate Video Cutter", version=__version__, lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.jobs = mgr

    @app.middleware("http")
    async def guard(request: Request, call_next):
        if request.method == "OPTIONS":
            return await call_next(request)
        # Host lạ = tấn công DNS rebinding từ trình duyệt.
        host = request.headers.get("host", "").rsplit(":", 1)[0]
        if host not in ("127.0.0.1", "localhost"):
            return JSONResponse({"code": "forbidden", "message": "Host không hợp lệ."}, 403)
        origin = request.headers.get("origin")
        if origin and origin not in ORIGINS:
            return JSONResponse({"code": "forbidden", "message": "Nguồn gọi không hợp lệ."}, 403)
        given = request.headers.get("authorization", "").removeprefix("Bearer ")
        if not given and request.method == "GET" and request.url.path.startswith("/media/"):
            given = request.query_params.get("token", "")  # thẻ <video>/<img> không gửi được header
        if not hmac.compare_digest(given.encode(), token.encode()):
            return JSONResponse({"code": "unauthorized", "message": "Thiếu hoặc sai mã phiên."}, 401)
        return await call_next(request)

    app.add_middleware(CORSMiddleware, allow_origins=ORIGINS, allow_methods=["*"], allow_headers=["*"], max_age=600)

    @app.exception_handler(AppError)
    async def app_error(_: Request, e: AppError):
        return JSONResponse({"code": e.code, "message": e.message, "hint": e.hint}, e.status)

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, e: RequestValidationError):
        where = "; ".join(f"{'.'.join(str(x) for x in d['loc'][1:])}: {d['msg']}" for d in e.errors()[:4])
        return JSONResponse({"code": "invalid", "message": "Dữ liệu không hợp lệ.", "hint": where}, 422)

    @app.exception_handler(Exception)
    async def crash(_: Request, e: Exception):
        log.exception("Lỗi API", exc_info=e)
        return JSONResponse({"code": "internal", "message": "Lỗi nội bộ. Xem nhật ký để biết chi tiết."}, 500)

    for r in (system.router, projects.router, library.router, media.router):
        app.include_router(r)
    return app
