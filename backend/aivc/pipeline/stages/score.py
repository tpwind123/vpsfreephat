"""CLIP SCORING – chấm mọi cửa sổ câu liên tiếp trong từng đoạn sản phẩm."""

from __future__ import annotations

from sqlalchemy import select

from ... import db
from ...models import Product, Segment
from ..base import ProjectCtx, Stage
from ..text import BENEFIT, CHATTER, CONNECTOR, CTA, HOOK, NEGATIVE, PRICE, Matcher, lexicon, tokens

WEIGHTS = {
    "hook": 18, "product": 16, "benefit": 16, "price": 10, "cta": 10, "density": 10, "length": 10, "complete": 10,
}  # fmt: skip


def product_matcher(name: str, aliases: list[str], key: str) -> Matcher:
    m = Matcher()
    phrases = [name, *aliases]
    base = key.split("#")[0].removeprefix("L:")
    for t in lexicon():
        if t.name == base or t.name in name.lower():
            phrases += [t.name, *t.aliases]
    for p in phrases:
        m.add(p, "x")
    return m


def features(sents: list[dict], matcher: Matcher) -> list[dict]:
    out = []
    for s in sents:
        t = s["text"]
        tk = tokens(t)
        out.append(
            {
                "hook": min(1.0, 0.6 * bool(HOOK.search(t)) + 0.5 * ("?" in t)),
                "product": bool(matcher.find(tk)),
                "benefit": len(BENEFIT.findall(t)),
                "price": bool(PRICE.search(t)),
                "cta": bool(CTA.search(t)),
                "chat": bool(CHATTER.search(t)) or bool(NEGATIVE.search(t)),
                "connector": bool(tk) and tk[0] in CONNECTOR,
                "ended": t.rstrip()[-1:] in ".!?…",
                "speech": s["end"] - s["start"],
            }
        )
    return out


def score_window(sents: list[dict], f: list[dict], a: int, b: int, target: float) -> tuple[float, dict]:
    n = b - a + 1
    dur = sents[b]["end"] - sents[a]["start"]
    first = range(a, min(b, a + 1) + 1)
    p = {
        "hook": min(1.0, max(f[i]["hook"] for i in first) + 0.4 * f[a]["price"] + 0.3 * f[a]["product"]),
        "product": 1.0 if any(f[i]["product"] for i in first) else 0.6 if any(f[i]["product"] for i in range(a, b + 1)) else 0.0,
        "benefit": min(1.0, sum(f[i]["benefit"] for i in range(a, b + 1)) / 4),
        "price": float(any(f[i]["price"] for i in range(a, b + 1))),
        "cta": 1.0 if any(f[i]["cta"] for i in range(max(a, b - 1), b + 1)) else 0.4 * any(f[i]["cta"] for i in range(a, b + 1)),
        "density": min(1.0, sum(f[i]["speech"] for i in range(a, b + 1)) / dur / 0.85),
        "length": max(0.0, 1 - abs(dur - target) / target),
        "complete": 0.5 * (not f[a]["connector"]) + 0.5 * f[b]["ended"],
    }
    chat = sum(f[i]["chat"] for i in range(a, b + 1)) / n
    total = sum(WEIGHTS[k] * v for k, v in p.items()) * (1 - 0.6 * chat)
    parts = {k: round(float(v), 2) for k, v in p.items()}
    if chat:
        parts["chatter"] = round(chat, 2)
    return round(total, 1), parts


def windows(sents: list[dict], f: list[dict], lo: float, target: float, hi: float) -> list[dict]:
    out = []
    for a in range(len(sents)):
        for b in range(a, len(sents)):
            d = sents[b]["end"] - sents[a]["start"]
            if d > hi:
                break
            if d >= lo:
                sc, parts = score_window(sents, f, a, b, target)
                out.append({"a": a, "b": b, "score": sc, "parts": parts})
    if not out and sents and sents[-1]["end"] - sents[0]["start"] >= min(lo, 6):
        # Đoạn ngắn hơn độ dài tối thiểu: vẫn đề xuất nguyên đoạn thay vì bỏ mất sản phẩm.
        b = len(sents) - 1
        while b > 0 and sents[b]["end"] - sents[0]["start"] > hi:
            b -= 1
        sc, parts = score_window(sents, f, 0, b, target)
        out.append({"a": 0, "b": b, "score": sc, "parts": parts})
    return sorted(out, key=lambda w: -w["score"])


def run(ctx: ProjectCtx, report):
    sents = ctx.load("transcribe")["sentences"]
    a = ctx.analysis
    with db.session() as s:
        rows = list(s.scalars(select(Segment).where(Segment.project_id == ctx.project_id).order_by(Segment.start)))
        products = {p.id: p for p in s.scalars(select(Product).where(Product.project_id == ctx.project_id))}
    out = []
    for i, seg in enumerate(rows):
        ctx.job.checkpoint()
        p = products.get(seg.product_id or "")
        if p is None or p.status == "rejected":
            continue
        inside = [x for x in sents if seg.start - 0.05 <= x["start"] and x["end"] <= seg.end + 0.05]
        f = features(inside, product_matcher(p.name, p.aliases, p.key))
        wins = windows(inside, f, a.clip_min, a.clip_target, max(a.clip_max, a.clip_min + 1))
        for w in wins[:400]:
            out.append(
                {"segment": seg.id, "product": p.id, "first": inside[w["a"]]["i"], "last": inside[w["b"]]["i"],
                 "score": w["score"], "parts": w["parts"], "review": seg.needs_review}
            )  # fmt: skip
        report((i + 1) / len(rows))
    ctx.save("score", {"windows": out})
    return {"windows": len(out)}


STAGE = Stage(
    "score", "Chấm điểm clip", run, deps=("segment", "transcribe"), weight=1,
    params=lambda c: [c.analysis.clip_min, c.analysis.clip_target, c.analysis.clip_max],
)  # fmt: skip
