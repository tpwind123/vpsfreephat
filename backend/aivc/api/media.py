"""Phát video và ảnh cho giao diện (hỗ trợ Range)."""

from __future__ import annotations

import functools
import subprocess
from bisect import bisect_left
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse, Response

from .. import db, ffmpeg
from ..errors import NotFound
from ..models import Clip, Export, Project
from ..pipeline.base import project_dir
from ..services.render import preview_path
from ..util import NO_WINDOW, read_json

router = APIRouter(prefix="/media")


def _file(p: Path, media_type: str, cache: bool = False) -> FileResponse:
    if not p.is_file():
        raise NotFound("Tệp không còn tồn tại.")
    return FileResponse(p, media_type=media_type, headers={"Cache-Control": "private, max-age=86400" if cache else "no-cache"})


@router.get("/source/{pid}")
def source(pid: str):
    proxy = project_dir(pid) / "proxy.mp4"
    if proxy.is_file():
        return _file(proxy, "video/mp4")
    with db.session() as s:
        p = s.get(Project, pid)
        if p is None or not p.source_path:
            raise NotFound("Không tìm thấy dự án.")
        return _file(Path(p.source_path), "video/mp4")


@router.get("/preview/{clip_id}")
def preview(clip_id: str):
    with db.session() as s:
        c = s.get(Clip, clip_id)
        if c is None or not c.preview_fp:
            raise NotFound("Chưa có bản xem trước.")
        return _file(preview_path(c.project_id, c.id, c.preview_fp), "video/mp4")


@router.get("/export/{export_id}")
def exported(export_id: str):
    with db.session() as s:
        e = s.get(Export, export_id)
        if e is None:
            raise NotFound("Không tìm thấy bản xuất.")
        return _file(Path(e.path), "video/mp4")


@functools.lru_cache(maxsize=8)
def _index(path: str, mtime: float) -> tuple[list[float], list[str]]:
    fr = read_json(Path(path))["frames"]
    return [f["t"] for f in fr], [f["f"] for f in fr]


@router.get("/frame/{pid}")
def frame(pid: str, t: float = 0):
    root = project_dir(pid) / "artifacts" / "frames"
    idx = root / "data.json"
    if idx.exists():
        ts, fs = _index(str(idx), idx.stat().st_mtime)
        if ts:
            i = min(len(ts) - 1, bisect_left(ts, t))
            if i and t - ts[i - 1] < ts[i] - t:
                i -= 1
            if (root / fs[i]).is_file():
                return _file(root / fs[i], "image/jpeg", cache=True)
    with db.session() as s:
        p = s.get(Project, pid)
        if p is None or not p.source_path or not Path(p.source_path).is_file():
            raise NotFound("Không có ảnh.")
        src = p.source_path
    r = subprocess.run(
        [ffmpeg.binary("ffmpeg"), "-v", "error", "-nostdin", "-ss", f"{max(0, t):.2f}", "-i", src, "-frames:v", "1", "-vf", "scale=480:-2",
         "-f", "mjpeg", "pipe:1"],
        capture_output=True, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL, timeout=30,
    )  # fmt: skip
    if not r.stdout:
        raise NotFound("Không có ảnh.")
    return Response(r.stdout, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})
