"""Ánh xạ loại tác vụ → hàm chạy trong worker."""

from __future__ import annotations

from collections.abc import Callable

import httpx

from ..errors import AppError
from .control import JobContext


def _analyze(ctx: JobContext):
    from ..pipeline.runner import run_pipeline

    return run_pipeline(ctx)


def _preview(ctx: JobContext):
    from ..services.render import run_preview

    return run_preview(ctx)


def _export(ctx: JobContext):
    from ..services.render import run_export

    return run_export(ctx)


def _proxy(ctx: JobContext):
    from ..services.render import run_proxy

    return run_proxy(ctx)


def _model_install(ctx: JobContext):
    from ..services import model_manager

    return model_manager.install(ctx, ctx.payload["model_id"])


def _model_verify(ctx: JobContext):
    from ..services import model_manager

    return model_manager.verify(ctx, ctx.payload["model_id"])


def _url_import(ctx: JobContext):
    from ..pipeline.base import project_dir
    from ..services import projects, url_import

    assert ctx.project_id
    url = ctx.payload["url"]
    try:
        file = url_import.provider_for(url).download(ctx, url, project_dir(ctx.project_id))
    except httpx.HTTPError as e:
        raise AppError("Mất kết nối khi tải video.", code="network", hint=str(e)) from e
    projects.finish_url_import(ctx.project_id, file)
    return {"project_id": ctx.project_id}


def _storage_move(ctx: JobContext):
    from ..services import storage

    return storage.move(ctx, ctx.payload["which"], ctx.payload["target"])


def _integrity(ctx: JobContext):
    from ..services import storage

    return storage.integrity(ctx)


HANDLERS: dict[str, Callable[[JobContext], dict | None]] = {
    "analyze": _analyze,
    "preview": _preview,
    "export": _export,
    "proxy": _proxy,
    "model_install": _model_install,
    "model_verify": _model_verify,
    "url_import": _url_import,
    "storage_move": _storage_move,
    "integrity": _integrity,
}
