"""PRODUCT TRACKING – nối vật thể và dòng chữ qua thời gian, loại những thứ luôn đứng yên trên màn hình."""

from __future__ import annotations

from collections import Counter

from ..base import ProjectCtx, Stage
from ..text import fold, similar

IGNORED = {"person", "chair", "couch", "bed", "dining_table", "tv", "laptop", "potted_plant"}


def iou(a, b) -> float:
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    inter = w * h
    return inter / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter)


def track_objects(frames: list[dict], max_gap: float) -> list[dict]:
    tracks, live = [], []
    for fr in frames:
        live = [t for t in live if fr["t"] - t["end"] <= max_gap]
        free = list(live)
        for o in sorted(fr["obj"], key=lambda o: -o["s"]):
            if o["l"] in IGNORED:
                continue
            best = max((t for t in free if t["label"] == o["l"]), key=lambda t: iou(t["box"], o["b"]), default=None)
            if best and iou(best["box"], o["b"]) > 0.15:
                free.remove(best)
                best["end"], best["box"] = fr["t"], o["b"]
                best["hits"] += 1
                best["score"] = max(best["score"], o["s"])
            else:
                t = {"label": o["l"], "start": fr["t"], "end": fr["t"], "box": o["b"], "hits": 1, "score": o["s"]}
                tracks.append(t)
                live.append(t)
    return [t for t in tracks if t["hits"] >= 2 or t["score"] > 0.7]


def track_texts(frames: list[dict]) -> list[dict]:
    """Gom các lần đọc gần giống nhau (OCR nhiễu) thành một dòng chữ duy nhất."""
    groups: list[dict] = []
    by_key: dict[str, dict] = {}
    for fr in frames:
        for ln in fr["lines"]:
            key = fold(ln["x"])
            if len(key) < 3:
                continue
            g = by_key.get(key)
            if g is None:
                recent = groups[-400:]
                g = next((x for x in recent if abs(len(x["key"]) - len(key)) <= 4 and similar(x["key"], key) > 0.85), None)
                if g is None:
                    g = {"key": key, "votes": Counter(), "times": []}
                    groups.append(g)
                by_key[key] = g
            g["votes"][ln["x"]] += ln["s"]
            if not g["times"] or g["times"][-1] != fr["t"]:
                g["times"].append(fr["t"])
    n = max(1, len(frames))
    return [
        {"text": g["votes"].most_common(1)[0][0], "key": g["key"], "times": g["times"], "presence": round(len(g["times"]) / n, 4)}
        for g in groups
    ]


def run(ctx: ProjectCtx, report):
    obj = ctx.load("objects")["frames"]
    objects = track_objects(obj, ctx.analysis.frame_interval * 3.5)
    report(0.5)
    texts = track_texts(ctx.load("ocr")["frames"])
    span = Counter()
    for fr in obj:
        for label in {o["l"] for o in fr["obj"]}:
            span[label] += 1
    presence = {k: round(v / max(1, len(obj)), 4) for k, v in span.items()}
    ctx.save("tracking", {"objects": objects, "texts": texts, "object_presence": presence})
    return {"object_tracks": len(objects), "texts": len(texts)}


STAGE = Stage("tracking", "Bám theo sản phẩm", run, deps=("objects", "ocr", "embed"), weight=0.5)
