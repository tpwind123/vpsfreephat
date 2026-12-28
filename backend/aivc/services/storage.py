"""Dung lượng, dọn file tạm, chuyển thư mục, sao lưu và kiểm tra toàn vẹn."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from sqlalchemy import select

from .. import db
from ..config import paths
from ..errors import AppError
from ..models import Export, Project
from ..pipeline.base import project_dir
from ..util import dir_size, fmt_bytes, is_within, quick_fingerprint, sha256_file

LOCATIONS = {"workspace": "workspace_dir", "models": "models_dir", "exports": "export_dir"}


def usage() -> dict:
    p = paths()
    with db.session() as s:
        rows = [(x.id, x.name, x.source_path, x.source_managed) for x in s.scalars(select(Project))]
    projects = []
    for pid, name, src, managed in rows:
        d = project_dir(pid)
        projects.append(
            {
                "id": pid,
                "name": name,
                "total": dir_size(d),
                "temp": sum(dir_size(x) if x.is_dir() else x.stat().st_size for x in temp_items(d) if x.exists()),
                "source_managed": managed,
                "source_exists": bool(src) and Path(src).is_file(),
            }
        )
    known = {r[0] for r in rows}
    orphans = [d for d in p.workspace.iterdir() if d.is_dir() and d.name.startswith("prj_") and d.name not in known]
    return {
        "locations": {
            k: {"path": str(d), "size": dir_size(d), "free": shutil.disk_usage(d).free}
            for k, d in (("workspace", p.workspace), ("models", p.models), ("exports", p.exports))
        },
        "projects": sorted(projects, key=lambda x: -x["total"]),
        "orphans": {"count": len(orphans), "size": sum(map(dir_size, orphans))},
        "database": p.db_file.stat().st_size if p.db_file.exists() else 0,
        "logs": dir_size(p.log_dir),
    }


def temp_items(d: Path) -> list[Path]:
    """File tái tạo được. Không gồm bản ghi lời nói và kết quả phân tích."""
    a = d / "artifacts"
    return [a / "audio" / "audio.wav", d / "previews", d / "proxy.mp4", *a.glob("*/chunks")]


def cleanup(active: set[str], project_id: str | None = None, orphans: bool = False) -> dict:
    freed = 0
    with db.session() as s:
        ids = set(s.scalars(select(Project.id)))
    for pid in [project_id] if project_id else ids:
        if pid in active or pid not in ids:
            continue
        for x in temp_items(project_dir(pid)):
            if x.exists():
                size = dir_size(x) if x.is_dir() else x.stat().st_size
                shutil.rmtree(x, ignore_errors=True) if x.is_dir() else x.unlink(missing_ok=True)
                freed += size
    if orphans:
        for d in paths().workspace.iterdir():
            if d.is_dir() and d.name.startswith("prj_") and d.name not in ids:
                freed += dir_size(d)
                shutil.rmtree(d, ignore_errors=True)
    return {"freed": freed}


def move(ctx, which: str, target: str) -> dict:
    """Chép → đối chiếu → đổi cài đặt → mới xóa bản cũ. Lỗi giữa chừng thì vị trí cũ vẫn dùng được."""
    if which not in LOCATIONS:
        raise AppError("Loại thư mục không hợp lệ.")
    src = {"workspace": paths().workspace, "models": paths().models, "exports": paths().exports}[which]
    dst = Path(target)
    if not dst.is_absolute():
        raise AppError("Cần đường dẫn đầy đủ.", code="bad_path")
    if dst.resolve() == src.resolve():
        return {"path": str(dst)}
    if is_within(dst, src) or is_within(src, dst):
        raise AppError("Thư mục mới không được nằm trong thư mục cũ (hoặc ngược lại).", code="bad_path")
    try:
        dst.mkdir(parents=True, exist_ok=True)
        probe = dst / ".aivc-write-test"
        probe.write_bytes(b"x")
        probe.unlink()
    except OSError as e:
        raise AppError("Không ghi được vào thư mục mới.", code="permission", hint=str(e)) from e
    files = [Path(r) / f for r, _, fs in os.walk(src) for f in fs]
    total = sum(f.stat().st_size for f in files)
    if shutil.disk_usage(dst).free < total * 1.02 + (100 << 20):
        raise AppError(f"Ổ đích không đủ chỗ: cần {fmt_bytes(total)}.", code="disk_full")
    copied, done = [], 0
    try:
        for f in files:
            ctx.checkpoint()
            out = dst / f.relative_to(src)
            out.parent.mkdir(parents=True, exist_ok=True)
            if out.exists():
                raise AppError("Thư mục mới đã có dữ liệu trùng tên.", code="conflict", hint=str(out))
            copied.append(out)
            shutil.copy2(f, out)
            if out.stat().st_size != f.stat().st_size:
                raise AppError("Chép file không khớp kích thước.", code="copy_failed", hint=str(f))
            done += f.stat().st_size
            ctx.report(done / max(1, total), message=f"{fmt_bytes(done)} / {fmt_bytes(total)}")
    except BaseException:
        for c in copied:
            c.unlink(missing_ok=True)
        raise
    st = paths().load_settings()
    setattr(st, LOCATIONS[which], str(dst))
    paths().save_settings(st)
    with db.session() as s:
        if which == "exports":
            for e in s.scalars(select(Export)):
                for attr in ("path", "srt_path"):
                    v = getattr(e, attr)
                    if v and is_within(Path(v), src):
                        setattr(e, attr, str(dst / Path(v).resolve().relative_to(src.resolve())))
        if which == "workspace":
            for p in s.scalars(select(Project).where(Project.source_managed)):
                if p.source_path and is_within(Path(p.source_path), src):
                    p.source_path = str(dst / Path(p.source_path).resolve().relative_to(src.resolve()))
    for f in files:  # chỉ xóa đúng những file đã chép
        f.unlink(missing_ok=True)
    for r, _, _ in os.walk(src, topdown=False):
        try:
            os.rmdir(r)
        except OSError:
            pass
    return {"path": str(dst), "files": len(files), "bytes": total}


def integrity(ctx) -> dict:
    """Đối chiếu video gốc, artifact và file đã xuất với thông tin lưu trong DB."""
    from ..pipeline.stages import STAGES

    issues: list[dict] = []
    outputs = {st.id: st.outputs for st in STAGES}
    db.check_file(paths().db_file)
    with db.session() as s:
        projects = [(p.id, p.name, p.source_path, p.source_fingerprint, [(r.stage, r.status) for r in p.stages]) for p in s.scalars(select(Project))]
        exports = [(e.id, e.title, e.path, e.size, e.sha256) for e in s.scalars(select(Export))]
    total = max(1, len(projects) + len(exports))
    for i, (pid, name, src, fp, stages) in enumerate(projects):
        ctx.checkpoint()
        f = Path(src) if src else None
        if not f or not f.is_file():
            issues.append({"type": "source_missing", "project_id": pid, "text": f"“{name}”: không tìm thấy video gốc."})
        elif quick_fingerprint(f) != fp:
            issues.append({"type": "source_changed", "project_id": pid, "text": f"“{name}”: video gốc đã bị thay đổi."})
        for stage, status in stages:
            miss = [o for o in outputs.get(stage, ()) if not (project_dir(pid) / "artifacts" / stage / o).exists()]
            if status == "done" and miss:
                issues.append({"type": "artifact_missing", "project_id": pid, "text": f"“{name}”: thiếu dữ liệu bước {stage}, sẽ được tính lại khi phân tích."})
        ctx.report((i + 1) / total)
    for i, (eid, title, path, size, sha) in enumerate(exports):
        ctx.checkpoint()
        f = Path(path)
        if not f.is_file():
            issues.append({"type": "export_missing", "export_id": eid, "text": f"File xuất “{title}” không còn trên ổ đĩa."})
        elif f.stat().st_size != size or sha256_file(f) != sha:
            issues.append({"type": "export_changed", "export_id": eid, "text": f"File xuất “{title}” đã bị thay đổi hoặc hỏng."})
        ctx.report((len(projects) + i + 1) / total)
    return {"checked": len(projects) + len(exports), "issues": issues}
