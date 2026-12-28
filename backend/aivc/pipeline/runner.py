"""Chạy pipeline, bỏ qua bước còn hiệu lực và lưu trạng thái từng bước."""

from __future__ import annotations

import time
from pathlib import Path

from sqlalchemy import select

from .. import db, hardware
from ..config import Settings, paths
from ..errors import AppError, Cancelled, NotFound
from ..jobs.control import JobContext
from ..models import CatalogProduct, Project, StageRun
from ..services import model_manager
from ..util import now, stable_hash
from .base import ProjectCtx, Stage
from .stages import STAGES


def project_settings(p: Project) -> Settings:
    """Cài đặt chung + phần ghi đè của riêng dự án."""
    base = paths().load_settings().model_dump()
    for section, values in (p.settings or {}).items():
        if isinstance(values, dict) and isinstance(base.get(section), dict):
            base[section].update(values)
    return Settings.model_validate(base)


def build_ctx(project_id: str, job: JobContext) -> ProjectCtx:
    with db.session() as s:
        p = s.get(Project, project_id)
        if p is None:
            raise NotFound("Không tìm thấy dự án.")
        settings = project_settings(p)
        catalog = [
            {"id": c.id, "name": c.name, "aliases": c.aliases, "category": c.category}
            for c in s.scalars(select(CatalogProduct).where(CatalogProduct.id.in_(p.catalog_ids or [])))
        ]
        ctx_args = (Path(p.source_path), p.media_info, p.source_fingerprint)
    profile = hardware.choose_profile(settings, installed=model_manager.installed_whisper(), degrade=job.degrade)
    job.log(f"Cấu hình: {profile}")
    return ProjectCtx(project_id, *ctx_args, settings=settings, profile=profile, job=job, catalog=catalog)


def _record(project_id: str, stage: str, **values) -> None:
    with db.session() as s:
        r = s.scalars(select(StageRun).where(StageRun.project_id == project_id, StageRun.stage == stage)).first()
        if r is None:
            r = StageRun(project_id=project_id, stage=stage)
            s.add(r)
        for k, v in values.items():
            setattr(r, k, v)


def stage_hash(ctx: ProjectCtx, st: Stage) -> str:
    return stable_hash(st.id, st.version, st.params(ctx), ctx.fingerprint, [ctx.hashes[d] for d in st.deps])


def invalidate(project_id: str, from_stage: str) -> None:
    """Buộc chạy lại một bước và mọi bước phụ thuộc vào nó."""
    ids = {from_stage}
    if from_stage not in {st.id for st in STAGES}:
        raise NotFound("Không có bước xử lý này.")
    for st in STAGES:
        if ids & set(st.deps):
            ids.add(st.id)
    with db.session() as s:
        for r in s.scalars(select(StageRun).where(StageRun.project_id == project_id, StageRun.stage.in_(ids))):
            r.status, r.input_hash = "pending", ""


def run_pipeline(job: JobContext) -> dict:
    assert job.project_id
    ctx = build_ctx(job.project_id, job)
    if not ctx.source.is_file():
        raise AppError(
            "Không tìm thấy video gốc.", code="source_missing", hint=f"Tệp đã bị di chuyển hoặc xóa: {ctx.source}"
        )
    total = sum(st.weight for st in STAGES)
    done_w = 0.0
    timings: dict[str, float] = {}
    for st in STAGES:
        ctx.job.checkpoint()
        h = ctx.hashes[st.id] = stage_hash(ctx, st)
        with db.session() as s:
            prev = s.scalars(
                select(StageRun).where(StageRun.project_id == ctx.project_id, StageRun.stage == st.id)
            ).first()
            valid = (
                prev is not None
                and prev.status in ("done", "skipped")
                and prev.input_hash == h
                and all((ctx.dir(st.id) / o).exists() for o in st.outputs)
            )
        base = done_w

        def report(p: float | None = None, *, message: str | None = None, base=base, st=st) -> None:
            job.report((base + st.weight * (p or 0)) / total, stage=st.id, message=message)

        if valid:
            job.log(f"= {st.id}: dùng lại kết quả đã lưu")
        else:
            report(0, message=st.label)
            _record(
                ctx.project_id, st.id, status="running", input_hash=h, started_at=now(), finished_at=None, error="", metrics={},
            )  # fmt: skip
            t = time.monotonic()
            try:
                metrics = st.run(ctx, report) or {}
            except Cancelled:
                _record(ctx.project_id, st.id, status="pending")
                raise
            except BaseException as e:
                _record(ctx.project_id, st.id, status="error", error=getattr(e, "message", str(e)), finished_at=now())
                raise
            timings[st.id] = metrics["seconds"] = round(time.monotonic() - t, 1)
            status = "skipped" if metrics.get("skipped") else "done"
            _record(ctx.project_id, st.id, status=status, metrics=metrics, finished_at=now())
            job.log(f"✓ {st.id}: {metrics}")
        done_w += st.weight
        job.report(done_w / total, stage=st.id)
    return {"timings": timings, "warnings": ctx.warnings, "profile": ctx.profile.dict()}
