from __future__ import annotations

import shutil
from pathlib import Path

from sqlalchemy import select

from .. import db, ffmpeg
from ..config import paths
from ..errors import AppError, NotFound
from ..models import Project, StageRun
from ..pipeline.base import project_dir
from ..util import is_within, new_id, quick_fingerprint


def get(s, project_id: str) -> Project:
    p = s.get(Project, project_id)
    if p is None:
        raise NotFound("Không tìm thấy dự án.")
    return p


def import_file(path: str, name: str = "", settings: dict | None = None, catalog_ids: list[str] | None = None) -> str:
    src = Path(path.strip().strip('"'))
    if not src.is_absolute():
        raise AppError("Cần đường dẫn đầy đủ tới file video.", code="bad_path")
    if not src.is_file():
        raise AppError("Không tìm thấy file video.", code="not_found", hint=str(src))
    info = ffmpeg.media_info(src)
    if not info["video"]:
        raise AppError("File này không có hình ảnh.", code="invalid_video")
    with db.session() as s:
        p = Project(
            id=new_id("prj"), name=name.strip() or src.stem, source_path=str(src.resolve()), source_size=src.stat().st_size,
            source_fingerprint=quick_fingerprint(src), duration=info["duration"], media_info=info, settings=settings or {},
            catalog_ids=catalog_ids or [],
        )  # fmt: skip
        s.add(p)
    project_dir(p.id).mkdir(parents=True, exist_ok=True)
    return p.id


def create_from_url(url: str, name: str, settings: dict | None, catalog_ids: list[str] | None) -> str:
    with db.session() as s:
        p = Project(id=new_id("prj"), name=name, source_path="", source_managed=True, status="importing",
                    settings=settings or {}, catalog_ids=catalog_ids or [])  # fmt: skip
        s.add(p)
    project_dir(p.id).mkdir(parents=True, exist_ok=True)
    return p.id


def finish_url_import(project_id: str, file: Path) -> None:
    info = ffmpeg.media_info(file)
    with db.session() as s:
        p = get(s, project_id)
        p.source_path, p.source_size = str(file), file.stat().st_size
        p.source_fingerprint, p.duration, p.media_info, p.status = quick_fingerprint(file), info["duration"], info, "new"


def relink(project_id: str, path: str) -> None:
    """Trỏ lại tới video gốc sau khi người dùng di chuyển file."""
    src = Path(path.strip().strip('"'))
    if not src.is_file():
        raise AppError("Không tìm thấy file video.", code="not_found", hint=str(src))
    with db.session() as s:
        p = get(s, project_id)
        if p.source_fingerprint and quick_fingerprint(src) != p.source_fingerprint:
            raise AppError("Đây không phải video gốc của dự án.", code="source_changed", hint="Tạo dự án mới cho video này.")
        p.source_path = str(src.resolve())


def delete(project_id: str, delete_source: bool = False) -> dict:
    """Xóa dự án. Video gốc của người dùng chỉ bị xóa khi yêu cầu rõ ràng."""
    with db.session() as s:
        p = get(s, project_id)
        src = Path(p.source_path) if p.source_path else None
        s.delete(p)
    wd = project_dir(project_id)
    if is_within(wd, paths().workspace) and wd != paths().workspace:
        shutil.rmtree(wd, ignore_errors=True)
    removed = False
    if delete_source and src and src.is_file():
        src.unlink()
        removed = True
    return {"source_deleted": removed}


def stages(project_id: str) -> list[dict]:
    from ..pipeline.stages import STAGES

    with db.session() as s:
        get(s, project_id)
        rows = {r.stage: r for r in s.scalars(select(StageRun).where(StageRun.project_id == project_id))}
    out = []
    for st in STAGES:
        r = rows.get(st.id)
        out.append({"id": st.id, "label": st.label, "status": r.status if r else "pending",
                    "metrics": r.metrics if r else {}, "error": r.error if r else ""})  # fmt: skip
    return out
