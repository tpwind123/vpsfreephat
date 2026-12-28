"""SPEECH-VISUAL ALIGNMENT – với mỗi câu nói, gom những gì đang thấy trên màn hình lúc đó."""

from __future__ import annotations

from bisect import bisect_left, bisect_right

from ..base import ProjectCtx, Stage
from ..text import CHATTER, SELLING, TRANSITION


def filler_units(sents: list[dict], duration: float, step: float = 8.0) -> list[dict]:
    """Chèn các đoạn im lặng dài để hình ảnh/chữ ở đó vẫn được xét."""
    units, prev = [], 0.0
    for s in [*sents, None]:
        end = s["start"] if s else duration
        while end - prev > step * 1.5:
            units.append({"start": prev, "end": prev + step, "text": "", "s": None})
            prev += step
        if s:
            units.append({"start": s["start"], "end": s["end"], "text": s["text"], "s": s["i"]})
            prev = s["end"]
    return units


def run(ctx: ProjectCtx, report):
    sents = ctx.load("transcribe")["sentences"]
    cuts = ctx.load("scenes")["cuts"]
    tr = ctx.load("tracking")
    obj = ctx.load("objects")["frames"]
    ocr_pad = ctx.load("ocr")["interval"] * 0.75
    texts = tr["texts"]
    postings = sorted((t, i) for i, g in enumerate(texts) for t in g["times"])
    p_times = [p[0] for p in postings]
    o_times = [f["t"] for f in obj]
    units = filler_units(sents, ctx.duration)
    for u in units:
        a, b = u["start"], u["end"]
        u["texts"] = sorted({postings[k][1] for k in range(bisect_left(p_times, a - ocr_pad), bisect_right(p_times, b + ocr_pad))})
        labels = {o["l"] for k in range(bisect_left(o_times, a - 2), bisect_right(o_times, b + 2)) for o in obj[k]["obj"]}
        u["objects"] = sorted(labels - {"person"})
        u["scene"] = bisect_right(cuts, a + 0.5) - 1
        u["sell"] = len(SELLING.findall(u["text"]))
        u["chat"] = len(CHATTER.findall(u["text"]))
        u["trans"] = bool(TRANSITION.search(u["text"]))
    ctx.save("align", {"units": units})
    return {"units": len(units)}


STAGE = Stage("align", "Khớp lời nói với hình ảnh", run, deps=("transcribe", "scenes", "tracking"), weight=0.5)
