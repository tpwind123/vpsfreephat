"""PRODUCT SEGMENTATION – lập danh sách sản phẩm và các đoạn video tương ứng, ghi vào DB."""

from __future__ import annotations

import httpx
import numpy as np
from sqlalchemy import select

from ... import db
from ...models import Clip, Product, Segment
from ...services import model_manager, ollama
from ...util import new_id
from ..base import ProjectCtx, Stage
from ..segmenter import Known, Segmenter, unit_vectors
from ..text import fold


def _user_products(project_id: str) -> list[dict]:
    with db.session() as s:
        rows = s.scalars(select(Product).where(Product.project_id == project_id).order_by(Product.created_at, Product.id))
        return [
            {"id": p.id, "key": p.key, "name": p.name, "aliases": p.aliases, "status": p.status, "catalog_id": p.catalog_id}
            for p in rows
            if p.status in ("confirmed", "rejected") or p.source == "manual"
        ]


def _llm_names(ctx: ProjectCtx, units: list[dict], texts: list[dict]) -> list[str]:
    s = ctx.settings
    if not (s.analysis.use_ollama and s.ollama_model):
        return []
    windows, cur = [], ""
    for u in units:
        cur += u["text"] + " "
        if len(cur) > 3500:
            windows.append(cur)
            cur = ""
    if cur.strip():
        windows.append(cur)
    try:
        names = ollama.extract_products(s, windows, ctx.job.checkpoint)
    except (httpx.HTTPError, ValueError, KeyError) as e:
        ctx.warn("Không dùng được Ollama, tiếp tục bằng thuật toán có sẵn.")
        ctx.job.log(repr(e))
        return []
    corpus = " ".join([fold(u["text"]) for u in units] + [t["key"] for t in texts])
    return [n for n in names if fold(n) and fold(n) in corpus]  # loại tên LLM tự bịa


def run(ctx: ProjectCtx, report):
    units = ctx.load("align")["units"]
    tr = ctx.load("tracking")
    em = ctx.load("embed")
    npz = np.load(ctx.dir("embed") / "vecs.npz")
    vecs = unit_vectors(units, npz["t"], npz["v"])
    encoder = None
    if em["model"] == "siglip2" and model_manager.is_installed("siglip2-text"):
        from ...ai.vision import SiglipText

        encoder = SiglipText(model_manager.model_dir("siglip2-text"), ctx.profile.cpu_threads).encode
    users = _user_products(ctx.project_id)
    known = [Known(p["key"], p["name"], p["aliases"], p["catalog_id"]) for p in users if p["status"] != "rejected"]
    have = {k.catalog_id for k in known}
    known += [Known(f"C:{c['id']}", c["name"], c["aliases"], c["id"]) for c in ctx.catalog if c["id"] not in have]
    report(0.2)
    res = Segmenter(
        units, tr["texts"], tr["object_presence"], vecs, 1.0 if em["model"] == "siglip2" else 0.35, encoder, known,
        {p["key"] for p in users if p["status"] == "rejected"}, _llm_names(ctx, units, tr["texts"]),
        ctx.analysis.review_threshold,
    ).run()  # fmt: skip
    report(0.8)
    stats = store(ctx, res)
    ctx.save("segment", {"segments": res.segments, "unknown": res.unknown, "names": {c.key: c.name for c in res.candidates}})
    if not res.segments:
        ctx.warn("Chưa nhận ra sản phẩm nào. Hãy thêm tên sản phẩm vào Thư viện sản phẩm rồi phân tích lại.")
    return stats


def store(ctx: ProjectCtx, res) -> dict:
    pid = ctx.project_id
    with db.session() as s:
        old = {p.key: p for p in s.scalars(select(Product).where(Product.project_id == pid))}
        locked = list(s.scalars(select(Segment).where(Segment.project_id == pid, Segment.locked)))
        for sg in s.scalars(select(Segment).where(Segment.project_id == pid, ~Segment.locked)):
            s.delete(sg)
        ids: dict[str, str] = {}
        for c in res.candidates:
            segs = [x for x in res.segments if x["key"] == c.key]
            total = sum(x["end"] - x["start"] for x in segs)
            conf = sum(x["confidence"] * (x["end"] - x["start"]) for x in segs) / total
            best = max(segs, key=lambda x: x["confidence"])
            p = old.get(c.key)
            if p is None:
                p = Product(id=new_id("prd"), project_id=pid, key=c.key, name=c.name, catalog_id=c.catalog_id)
                p.source = "catalog" if c.catalog_id else "auto"
                s.add(p)
            if p.status != "confirmed":
                if p.source == "auto":
                    p.name = c.name
                p.status = "needs_review" if conf < ctx.analysis.review_threshold or c.source in ("discovered", "llm") else "suggested"
            p.confidence = round(conf, 3)
            p.thumb_time = round((best["start"] + best["end"]) / 2, 2)
            p.evidence = {
                "category": c.category,
                "origin": c.source,
                "mentions": sum(x["evidence"]["mentions"] for x in segs),
                "ocr_hits": sum(x["evidence"]["ocr_hits"] for x in segs),
                "modes": sorted({m for x in segs for m in x["evidence"]["modes"]}),
                "total_seconds": round(total, 1),
                "quotes": best["evidence"]["quotes"],
            }
            ids[c.key] = p.id
        s.flush()
        keep = set(s.scalars(select(Clip.product_id).where(Clip.project_id == pid, Clip.user_edited | (Clip.status != "draft"))))
        for key, p in old.items():
            if key not in ids and p.status not in ("confirmed", "rejected") and p.source != "manual" and p.id not in keep:
                s.delete(p)
        n = 0
        for x in [*res.segments, *({**u, "key": None} for u in res.unknown)]:
            if any(min(x["end"], q.end) - max(x["start"], q.start) > 0.5 * (x["end"] - x["start"]) for q in locked):
                continue  # người dùng đã tự quyết định khoảng này
            s.add(
                Segment(
                    id=new_id("seg"), project_id=pid, product_id=ids.get(x["key"]) if x["key"] else None,
                    start=x["start"], end=x["end"], confidence=x["confidence"], needs_review=x["needs_review"], evidence=x["evidence"],
                )
            )  # fmt: skip
            n += 1
    return {"products": len(ids), "segments": n, "unknown": len(res.unknown)}


STAGE = Stage(
    "segment", "Phân nhóm theo sản phẩm", run, deps=("align", "embed"), weight=2,
    params=lambda c: [
        c.catalog, _user_products(c.project_id), c.analysis.review_threshold, model_manager.is_installed("siglip2-text"),
        c.analysis.use_ollama and c.settings.ollama_model,
    ],
)  # fmt: skip
