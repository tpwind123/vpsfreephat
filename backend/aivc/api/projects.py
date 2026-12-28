"""Dự án, sản phẩm, đoạn, clip và xuất file."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from .. import db
from ..config import AnalysisSettings, ExportSettings, SubtitleStyle, paths
from ..errors import AppError, Conflict, NotFound
from ..models import Clip, Export, Job, Product, Project, Segment
from ..pipeline.base import project_dir
from ..pipeline.runner import invalidate, project_settings
from ..pipeline.stages.score import features, product_matcher, score_window
from ..pipeline.subtitles import build_cues, max_chars
from ..services import projects as svc
from ..services import url_import
from ..util import new_id, read_json
from .deps import Jobs, row

router = APIRouter(prefix="/api")


class ImportIn(BaseModel):
    path: str
    name: str = ""
    settings: dict[str, Any] = {}
    catalog_ids: list[str] = []
    analyze: bool = False


class UrlIn(BaseModel):
    url: str
    name: str = ""
    rights_confirmed: bool = False
    settings: dict[str, Any] = {}
    catalog_ids: list[str] = []


class ProjectPatch(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=200)
    settings: dict[str, Any] | None = None
    catalog_ids: list[str] | None = None


def _check_settings(d: dict[str, Any]) -> dict[str, Any]:
    known = {"analysis": AnalysisSettings, "export": ExportSettings, "subtitle": SubtitleStyle}
    if set(d) - set(known):
        raise AppError("Cài đặt dự án không hợp lệ.", code="invalid")
    try:
        for k, v in d.items():
            known[k].model_validate({**getattr(paths().load_settings(), k).model_dump(), **v})
    except ValueError as e:
        raise AppError("Cài đặt dự án không hợp lệ.", code="invalid", hint=str(e)[:300]) from e
    return d


def _summary(s, p: Project) -> dict:
    def count(model, *cond) -> int:
        return s.scalar(select(func.count()).select_from(model).where(model.project_id == p.id, *cond)) or 0

    return {
        **row(p),
        "source_exists": bool(p.source_path) and Path(p.source_path).is_file(),
        "products": count(Product, Product.status != "rejected"),
        "clips": count(Clip, Clip.status != "rejected"),
        "approved": count(Clip, Clip.status == "approved"),
        "review": count(Clip, Clip.needs_review, Clip.status == "draft"),
        "exports": count(Export),
    }


@router.get("/projects")
def list_projects():
    with db.session() as s:
        return [_summary(s, p) for p in s.scalars(select(Project).order_by(Project.updated_at.desc()))]


@router.post("/projects")
def import_project(b: ImportIn, jobs: Jobs):
    pid = svc.import_file(b.path, b.name, _check_settings(b.settings), b.catalog_ids)
    out = {"id": pid}
    if b.analyze:
        out["job_id"] = analyze(pid, AnalyzeIn(), jobs)["job_id"]
    return out


@router.post("/url/inspect")
def inspect_url(b: UrlIn):
    return url_import.inspect(b.url)


@router.post("/projects/from-url")
def import_url(b: UrlIn, jobs: Jobs):
    if not b.rights_confirmed:
        raise AppError("Cần xác nhận bạn có quyền tải và sử dụng video này.", code="rights_required")
    info = url_import.inspect(b.url)
    if not info["ok"]:
        raise AppError(info["message"], code="url_not_supported")
    name = b.name.strip() or url_import.title_from(b.url)
    pid = svc.create_from_url(b.url, name, _check_settings(b.settings), b.catalog_ids)
    return {"id": pid, "job_id": jobs.submit("url_import", f"Tải video: {name}", {"url": b.url.strip()}, pid)}


@router.get("/projects/{pid}")
def get_project(pid: str):
    with db.session() as s:
        p = svc.get(s, pid)
        out = _summary(s, p)
        out["effective_settings"] = project_settings(p).model_dump(include={"analysis", "export", "subtitle"})
    v = p.media_info or {}
    out["has_proxy"] = (project_dir(pid) / "proxy.mp4").is_file()
    out["playable"] = bool(v.get("web_playable")) or out["has_proxy"]
    out["stages"] = svc.stages(pid)
    return out


@router.patch("/projects/{pid}")
def patch_project(pid: str, b: ProjectPatch):
    with db.session() as s:
        p = svc.get(s, pid)
        if b.name is not None:
            p.name = b.name.strip() or p.name
        if b.settings is not None:
            p.settings = _check_settings(b.settings)
        if b.catalog_ids is not None:
            p.catalog_ids = b.catalog_ids
    return get_project(pid)


@router.post("/projects/{pid}/relink")
def relink(pid: str, b: ImportIn):
    svc.relink(pid, b.path)
    return get_project(pid)


@router.delete("/projects/{pid}")
def delete_project(pid: str, jobs: Jobs, delete_source: bool = False):
    if jobs.active_for(pid):
        raise Conflict("Dự án đang có tác vụ chạy. Hãy hủy tác vụ trước khi xóa.")
    return svc.delete(pid, delete_source)


class AnalyzeIn(BaseModel):
    from_stage: str | None = None


@router.post("/projects/{pid}/analyze")
def analyze(pid: str, b: AnalyzeIn, jobs: Jobs):
    with db.session() as s:
        p = svc.get(s, pid)
        if not p.source_path:
            raise Conflict("Video chưa tải xong.")
        name = p.name
    if any(j for j in jobs.active_for(pid) if _kind(j) == "analyze"):
        raise Conflict("Dự án này đang được phân tích.")
    if b.from_stage:
        invalidate(pid, b.from_stage)
    return {"job_id": jobs.submit("analyze", f"Phân tích: {name}", {}, pid)}


def _kind(job_id: str) -> str:
    with db.session() as s:
        j = s.get(Job, job_id)
        return j.kind if j else ""


@router.post("/projects/{pid}/proxy")
def make_proxy(pid: str, jobs: Jobs):
    with db.session() as s:
        name = svc.get(s, pid).name
    return {"job_id": jobs.submit("proxy", f"Tạo bản xem nhẹ: {name}", {}, pid)}


def _transcript(pid: str) -> dict:
    try:
        return read_json(project_dir(pid) / "artifacts" / "transcribe" / "data.json")
    except OSError:
        return {"words": [], "sentences": []}


@router.get("/projects/{pid}/transcript")
def transcript(pid: str, q: str = ""):
    t = _transcript(pid)
    ss = [{k: x[k] for k in ("i", "start", "end", "text", "conf")} for x in t["sentences"]]
    if q:
        ss = [x for x in ss if q.lower() in x["text"].lower()]
    return {"model": t.get("model"), "device": t.get("device"), "sentences": ss}


# ---- sản phẩm --------------------------------------------------------------
class ProductIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    aliases: list[str] = []


class ProductPatch(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=200)
    aliases: list[str] | None = None
    status: Literal["suggested", "needs_review", "confirmed", "rejected"] | None = None


class MergeIn(BaseModel):
    into: str


def _product(s, product_id: str) -> Product:
    p = s.get(Product, product_id)
    if p is None:
        raise NotFound("Không tìm thấy sản phẩm.")
    return p


@router.get("/projects/{pid}/products")
def list_products(pid: str):
    with db.session() as s:
        svc.get(s, pid)
        n = dict(s.execute(select(Clip.product_id, func.count()).where(Clip.project_id == pid).group_by(Clip.product_id)).all())
        rows = s.scalars(select(Product).where(Product.project_id == pid).order_by(Product.thumb_time))
        return [{**row(p), "clips": n.get(p.id, 0)} for p in rows]


@router.post("/projects/{pid}/products")
def add_product(pid: str, b: ProductIn):
    with db.session() as s:
        svc.get(s, pid)
        p = Product(id=new_id("prd"), project_id=pid, name=b.name.strip(), aliases=b.aliases, status="confirmed", source="manual", confidence=1)
        p.key = f"M:{p.id}"
        s.add(p)
    return row(p)


@router.patch("/products/{product_id}")
def patch_product(product_id: str, b: ProductPatch):
    with db.session() as s:
        p = _product(s, product_id)
        if b.name is not None:
            p.name = b.name.strip() or p.name
            if p.status != "rejected":
                p.status = "confirmed"
        if b.aliases is not None:
            p.aliases = [a.strip() for a in b.aliases if a.strip()]
        if b.status is not None:
            p.status = b.status
        if p.status == "confirmed":
            for x in s.scalars(select(Clip).where(Clip.product_id == p.id)):
                x.needs_review = False
            for x in s.scalars(select(Segment).where(Segment.product_id == p.id)):
                x.needs_review = False
        return row(p)


@router.post("/products/{product_id}/merge")
def merge_product(product_id: str, b: MergeIn):
    """Gộp hai mục là cùng một sản phẩm; nhớ tên cũ làm biệt danh cho lần phân tích sau."""
    with db.session() as s:
        a, t = _product(s, product_id), _product(s, b.into)
        if a.id == t.id or a.project_id != t.project_id:
            raise AppError("Không gộp được hai sản phẩm này.")
        for model in (Clip, Segment):
            for x in s.scalars(select(model).where(model.product_id == a.id)):
                x.product_id = t.id
        base = a.key.split("#")[0].removeprefix("L:").removeprefix("D:") if a.key[:2] in ("L:", "D:") else ""
        t.aliases = list(dict.fromkeys([*t.aliases, a.name, *a.aliases, *([base] if base else [])]))
        t.status = "confirmed"
        s.flush()
        s.expire_all()
        s.delete(a)
        return row(t)


@router.delete("/products/{product_id}")
def delete_product(product_id: str):
    with db.session() as s:
        s.delete(_product(s, product_id))
    return {"ok": True}


# ---- đoạn ------------------------------------------------------------------
class SegmentIn(BaseModel):
    product_id: str | None = None
    start: float | None = Field(None, ge=0)
    end: float | None = Field(None, gt=0)


@router.get("/projects/{pid}/segments")
def list_segments(pid: str):
    with db.session() as s:
        return [row(x) for x in s.scalars(select(Segment).where(Segment.project_id == pid).order_by(Segment.start))]


@router.patch("/segments/{seg_id}")
def patch_segment(seg_id: str, b: SegmentIn):
    with db.session() as s:
        x = s.get(Segment, seg_id)
        if x is None:
            raise NotFound("Không tìm thấy đoạn.")
        if b.product_id:
            if _product(s, b.product_id).project_id != x.project_id:
                raise AppError("Sản phẩm thuộc dự án khác.")
            for c in s.scalars(select(Clip).where(Clip.product_id == x.product_id, Clip.start >= x.start - 1, Clip.end <= x.end + 1)):
                c.product_id = b.product_id
            x.product_id = b.product_id
        x.start = b.start if b.start is not None else x.start
        x.end = b.end if b.end is not None else x.end
        if x.end - x.start < 1:
            raise AppError("Đoạn phải dài ít nhất 1 giây.", code="bad_range")
        x.locked, x.needs_review = True, False
        return row(x)


# ---- clip ------------------------------------------------------------------
class Cue(BaseModel):
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    text: str = Field(max_length=500)


class CropIn(BaseModel):
    mode: Literal["auto", "center", "manual", "fit"]
    x: float = Field(0.5, ge=0, le=1)


class ClipIn(BaseModel):
    product_id: str | None = None
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    title: str = ""


class ClipPatch(BaseModel):
    title: str | None = Field(None, max_length=300)
    tags: list[str] | None = None
    status: Literal["draft", "approved", "rejected"] | None = None
    product_id: str | None = None
    start: float | None = Field(None, ge=0)
    end: float | None = Field(None, gt=0)
    snap: bool = True
    cues: list[Cue] | None = None
    reset_cues: bool = False
    crop: CropIn | None = None
    style: dict[str, Any] | None = None


class BulkIn(BaseModel):
    ids: list[str]
    status: Literal["draft", "approved", "rejected"]


def _clip(s, clip_id: str) -> Clip:
    c = s.get(Clip, clip_id)
    if c is None:
        raise NotFound("Không tìm thấy clip.")
    return c


def _snap(words: list[list], t: float, side: str) -> float:
    """Nếu mốc rơi giữa một từ thì dời ra mép từ, để không cắt mất tiếng."""
    from bisect import bisect_right

    i = bisect_right([w[0] for w in words], t) - 1
    if i >= 0 and words[i][0] + 0.02 < t < words[i][1] - 0.02:
        return words[i][0] if side == "start" else words[i][1]
    return t


def _refresh(p: Project, c: Clip, tr: dict) -> None:
    """Cập nhật lời thoại, phụ đề và điểm theo điểm cắt mới."""
    st = project_settings(p)
    c.cues = build_cues(tr["words"], c.start, c.end, max_chars(st.subtitle, st.export.aspect == "16:9"))
    inside = [x for x in tr["sentences"] if x["end"] > c.start and x["start"] < c.end]
    c.text = " ".join(w[2] for w in tr["words"] if c.start - 0.02 <= (w[0] + w[1]) / 2 <= c.end + 0.02)
    return inside


@router.get("/projects/{pid}/clips")
def list_clips(pid: str):
    with db.session() as s:
        svc.get(s, pid)
        exported = set(s.scalars(select(Export.clip_id).where(Export.project_id == pid)))
        q = select(Clip).where(Clip.project_id == pid).order_by(Clip.product_id, Clip.score.desc(), Clip.start)
        return [{**row(c, "cues"), "exported": c.id in exported} for c in s.scalars(q)]


@router.get("/clips/{clip_id}")
def get_clip(clip_id: str):
    with db.session() as s:
        return row(_clip(s, clip_id))


@router.get("/clips/{clip_id}/words")
def clip_words(clip_id: str, pad: float = 20):
    """Các từ quanh clip để trình chỉnh sửa cắt theo lời nói."""
    with db.session() as s:
        c = _clip(s, clip_id)
    words = _transcript(c.project_id)["words"]
    return [w[:3] for w in words if w[1] > c.start - pad and w[0] < c.end + pad]


@router.post("/projects/{pid}/clips")
def add_clip(pid: str, b: ClipIn):
    tr = _transcript(pid)
    with db.session() as s:
        p = svc.get(s, pid)
        end = min(b.end, p.duration)
        if end - b.start < 1:
            raise AppError("Clip phải dài ít nhất 1 giây.", code="bad_range")
        prod = _product(s, b.product_id) if b.product_id else None
        c = Clip(id=new_id("clip"), project_id=pid, product_id=b.product_id, start=_snap(tr["words"], b.start, "start"),
                 end=_snap(tr["words"], end, "end"), title=b.title, user_edited=True, crop={"mode": "auto"}, style={},
                 tags=[], cues=[], score_parts={})  # fmt: skip
        inside = _refresh(p, c, tr)
        if inside:
            f = features(inside, product_matcher(prod.name, prod.aliases, prod.key) if prod else product_matcher("", [], ""))
            c.score, c.score_parts = score_window(inside, f, 0, len(inside) - 1, project_settings(p).analysis.clip_target)
        c.title = b.title or (prod.name if prod else "Clip mới")
        s.add(c)
        s.flush()
        return row(c)


@router.patch("/clips/{clip_id}")
def patch_clip(clip_id: str, b: ClipPatch):
    with db.session() as s:
        c = _clip(s, clip_id)
        p = svc.get(s, c.project_id)
        for k in ("title", "tags"):
            if getattr(b, k) is not None:
                setattr(c, k, getattr(b, k))
                c.user_edited = True
        if b.status is not None:
            c.status = b.status
            if b.status == "approved":
                c.needs_review = False
        if b.product_id is not None:
            if _product(s, b.product_id).project_id != c.project_id:
                raise AppError("Sản phẩm thuộc dự án khác.")
            c.product_id, c.user_edited, c.needs_review = b.product_id, True, False
        if b.start is not None or b.end is not None:
            tr = _transcript(c.project_id)
            a = b.start if b.start is not None else c.start
            e = min(b.end if b.end is not None else c.end, p.duration)
            if b.snap:
                a, e = _snap(tr["words"], a, "start"), _snap(tr["words"], e, "end")
            if e - a < 1:
                raise AppError("Clip phải dài ít nhất 1 giây.", code="bad_range")
            if (a, e) != (c.start, c.end):
                shift, dur = c.start - a, e - a
                old = c.cues
                c.start, c.end, c.user_edited = round(a, 3), round(e, 3), True
                _refresh(p, c, tr)
                if c.cues_edited:  # giữ câu chữ người dùng đã sửa, chỉ dời thời gian
                    c.cues = [
                        {"start": round(max(0, q["start"] + shift), 3), "end": round(min(dur, q["end"] + shift), 3), "text": q["text"]}
                        for q in old
                        if q["end"] + shift > 0.1 and q["start"] + shift < dur - 0.1
                    ]
        if b.reset_cues:
            c.cues_edited = False
            _refresh(p, c, _transcript(c.project_id))
        elif b.cues is not None:
            dur = c.end - c.start
            cues = sorted((q.model_dump() for q in b.cues if q.text.strip()), key=lambda q: q["start"])
            for i, q in enumerate(cues):
                q["end"] = min(q["end"], dur, cues[i + 1]["start"] if i + 1 < len(cues) else dur)
                if q["end"] <= q["start"]:
                    raise AppError(f"Phụ đề thứ {i + 1} có thời gian không hợp lệ.", code="bad_cues")
            c.cues, c.cues_edited, c.user_edited = cues, True, True
        if b.crop is not None:
            c.crop = {**(c.crop or {}), "mode": b.crop.mode, "x": b.crop.x}
            c.user_edited = True
        if b.style is not None:
            try:
                SubtitleStyle.model_validate({**project_settings(p).subtitle.model_dump(), **b.style})
            except ValueError as e:
                raise AppError("Kiểu phụ đề không hợp lệ.", code="invalid", hint=str(e)[:200]) from e
            c.style, c.user_edited = b.style, True
        return row(c)


@router.post("/clips/bulk")
def bulk_status(b: BulkIn):
    with db.session() as s:
        for c in s.scalars(select(Clip).where(Clip.id.in_(b.ids))):
            c.status = b.status
            if b.status == "approved":
                c.needs_review = False
    return {"ok": True}


@router.delete("/clips/{clip_id}")
def delete_clip(clip_id: str):
    with db.session() as s:
        s.delete(_clip(s, clip_id))
    return {"ok": True}


@router.post("/clips/{clip_id}/preview")
def preview(clip_id: str, jobs: Jobs):
    with db.session() as s:
        c = _clip(s, clip_id)
        pid, title = c.project_id, c.title
        for j in s.scalars(select(Job).where(Job.kind == "preview", Job.status == "queued")):
            if j.payload.get("clip_id") == clip_id:
                return {"job_id": j.id}
    return {"job_id": jobs.submit("preview", f"Xem trước: {title}", {"clip_id": clip_id}, pid)}


# ---- xuất ------------------------------------------------------------------
class ExportIn(BaseModel):
    clip_ids: list[str] = Field(min_length=1)
    settings: dict[str, Any] = {}
    dir: str | None = None


@router.post("/exports")
def export(b: ExportIn, jobs: Jobs):
    _check_settings({"export": b.settings})
    if b.dir and not Path(b.dir).is_absolute():
        raise AppError("Thư mục xuất cần đường dẫn đầy đủ.", code="bad_path")
    with db.session() as s:
        clips = list(s.scalars(select(Clip).where(Clip.id.in_(b.clip_ids))))
        if len(clips) != len(set(b.clip_ids)):
            raise NotFound("Một số clip không còn tồn tại.")
        projects = {c.project_id for c in clips}
    ids = list(dict.fromkeys(b.clip_ids))
    pid = projects.pop() if len(projects) == 1 else None
    return {"job_id": jobs.submit("export", f"Xuất {len(ids)} clip", {"clip_ids": ids, "settings": b.settings, "dir": b.dir}, pid)}


@router.get("/exports")
def list_exports(project_id: str | None = None):
    with db.session() as s:
        q = select(Export).order_by(Export.created_at.desc()).limit(1000)
        if project_id:
            q = q.where(Export.project_id == project_id)
        names = dict(s.execute(select(Project.id, Project.name)).all())
        return [{**row(e), "exists": Path(e.path).is_file(), "project_name": names.get(e.project_id)} for e in s.scalars(q)]


@router.delete("/exports/{export_id}")
def delete_export(export_id: str, delete_file: bool = False):
    with db.session() as s:
        e = s.get(Export, export_id)
        if e is None:
            raise NotFound("Không tìm thấy bản xuất.")
        if delete_file:
            for f in (e.path, e.srt_path):
                if f:
                    Path(f).unlink(missing_ok=True)
        s.delete(e)
    return {"ok": True}


