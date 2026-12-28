"""AUTO CUT – chọn các cửa sổ tốt nhất cho từng sản phẩm, đặt điểm cắt vào khoảng lặng giữa các từ."""

from __future__ import annotations

from collections import defaultdict

from sqlalchemy import select

from ... import db
from ...models import Clip, Product
from ...util import new_id
from ..base import ProjectCtx, Stage
from ..text import BENEFIT, PRICE, fold, format_price, prices


def cut_points(words: list[list], a: int, b: int, duration: float) -> tuple[float, float]:
    """Điểm vào/ra quanh từ [a, b): có đệm nhưng không bao giờ lấn vào từ của câu bên cạnh."""
    prev_end = words[a - 1][1] if a > 0 else 0.0
    next_start = words[b][0] if b < len(words) else duration
    s, e = words[a][0], words[b - 1][1]
    start = max(s - 0.2, (prev_end + s) / 2 if s - prev_end < 0.4 else s - 0.2, 0.0)
    end = min(e + 0.35, (e + next_start) / 2 if next_start - e < 0.7 else e + 0.35, duration)
    return round(start, 3), round(max(end, e), 3)


def overlap(a: tuple[float, float], b: tuple[float, float]) -> float:
    inter = min(a[1], b[1]) - max(a[0], b[0])
    return max(0.0, inter) / max(0.01, min(a[1] - a[0], b[1] - b[0]))


def sale_price(sents: list[dict], shown: list[int]) -> int | None:
    """Chỉ nêu giá khi chắc chắn. Câu "ngoài hàng 500 nghìn, hôm nay 389 nghìn" có hai giá:
    lấy giá trùng với chữ trên màn hình, không có thì bỏ qua thay vì đoán sai."""
    said = list(dict.fromkeys(v for s in sents for v in prices(s["text"])))
    agreed = [v for v in dict.fromkeys(shown) if v in said]
    if len(agreed) == 1:
        return agreed[0]
    return said[0] if len(said) == 1 and not shown else None


def make_title(product: str, sents: list[dict], shown: list[int]) -> str:
    if v := sale_price(sents, shown):
        return f"{product} – giá {format_price(v)}"
    best = max(sents, key=lambda s: len(BENEFIT.findall(s["text"])) - abs(len(s["text"]) - 45) / 60 - 3 * bool(PRICE.search(s["text"])))
    if PRICE.search(best["text"]):
        return product
    t = best["text"].strip(" .,!?")
    if len(t) > 60:
        t = t[:60].rsplit(" ", 1)[0] + "…"
    return f"{product} – {t}"


def run(ctx: ProjectCtx, report):
    tr = ctx.load("transcribe")
    words, sents = tr["words"], tr["sentences"]
    priced = [(t["times"], prices(t["text"])) for t in ctx.load("tracking")["texts"] if PRICE.search(t["text"])]
    by_product: dict[str, list[dict]] = defaultdict(list)
    for w in ctx.load("score")["windows"]:
        by_product[w["product"]].append(w)
    pid, n = ctx.project_id, 0
    with db.session() as s:
        names = {p.id: p for p in s.scalars(select(Product).where(Product.project_id == pid))}
        kept = []
        for c in s.scalars(select(Clip).where(Clip.project_id == pid)):
            if c.user_edited or c.status != "draft":
                kept.append((c.start, c.end))
            else:
                s.delete(c)
        for prod, wins in by_product.items():
            p = names.get(prod)
            if p is None:
                continue
            chosen: list[tuple[float, float]] = []
            for w in sorted(wins, key=lambda w: -w["score"]):
                if len(chosen) >= ctx.analysis.clips_per_product:
                    break
                first, last = sents[w["first"]], sents[w["last"]]
                span = cut_points(words, first["w"][0], last["w"][1], ctx.duration)
                if any(overlap(span, x) > 0.08 for x in chosen + kept):
                    continue
                chosen.append(span)
                part = sents[w["first"] : w["last"] + 1]
                shown = [v for times, vs in priced if any(span[0] <= t <= span[1] for t in times) for v in vs]
                s.add(
                    Clip(
                        id=new_id("clip"), project_id=pid, product_id=prod, title=make_title(p.name, part, shown),
                        tags=[fold(p.name).replace(" ", "")], start=span[0], end=span[1], score=w["score"],
                        score_parts=w["parts"], needs_review=w["review"] or p.status == "needs_review",
                        text=" ".join(x["text"] for x in part),
                    )
                )  # fmt: skip
                n += 1
    ctx.save("autocut", {"clips": n, "kept": len(kept)})
    return {"clips": n, "kept": len(kept)}


STAGE = Stage("autocut", "Tự cắt clip", run, deps=("score", "tracking"), weight=0.5, version=2, params=lambda c: c.analysis.clips_per_product)
