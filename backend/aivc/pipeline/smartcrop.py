"""SMART CROP – chọn khung dọc bám theo người bán và sản phẩm, di chuyển êm, không rung."""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from pathlib import Path

import numpy as np

from .. import ffmpeg
from ..config import ASSETS_DIR

ASPECTS = {"9:16": 9 / 16, "1:1": 1.0, "4:5": 4 / 5, "16:9": 16 / 9}
SAMPLE_FPS = 3
BACKGROUND = {"chair", "couch", "bed", "dining_table", "tv", "potted_plant", "refrigerator"}


def geometry(width: int, height: int, aspect: str) -> tuple[str, float]:
    """(trục cần trượt, tỉ lệ khung giữ lại trên trục đó)."""
    if aspect == "source":
        return "x", 1.0
    want, have = ASPECTS[aspect], width / height
    return ("x", want / have) if have > want else ("y", have / want)


def subject_centers(faces: list[dict], objs: list[dict], axis: str, frac: float) -> float | None:
    a, b = (0, 2) if axis == "x" else (1, 3)

    def center(o):
        return (o["b"][a] + o["b"][b]) / 2

    def area(o):
        return (o["b"][2] - o["b"][0]) * (o["b"][3] - o["b"][1])

    main = max(faces, key=area, default=None) or max((o for o in objs if o["l"] == "person"), key=area, default=None)
    items = [o for o in objs if o["l"] != "person" and o["l"] not in BACKGROUND and area(o) > 0.004]
    if main is None:
        return center(max(items, key=lambda o: area(o) * o["s"])) if items else None
    c = center(main)
    near = [o for o in items if abs(center(o) - c) < frac]
    if near:  # sản phẩm trên tay: dịch khung về phía sản phẩm nhưng vẫn giữ mặt
        o = max(near, key=area)
        c = c + 0.35 * (center(o) - c)
    return c


def smooth_path(samples: list[tuple[float, float]], frac: float, dur: float, cuts: list[float]) -> list[list[float]]:
    """Giữ khung đứng yên trong vùng chết; khi phải di chuyển thì lướt 0,8 giây; đổi cảnh thì nhảy ngay."""
    half = frac / 2
    lo, hi = half, 1 - half
    if not samples:
        return [[0.0, 0.5]]
    ts = np.array([s[0] for s in samples])
    cs = np.clip(np.array([s[1] for s in samples]), lo, hi)
    # Trung vị trượt trong phạm vi một cảnh để loại phát hiện nhầm lẻ tẻ.
    scene = np.searchsorted(np.array(cuts), ts, side="right")
    med = np.array([np.median(cs[(np.abs(ts - t) <= 0.9) & (scene == sc)]) for t, sc in zip(ts, scene, strict=True)])
    dead = 0.13 * frac
    cur = float(np.median(med[: max(1, SAMPLE_FPS)])) if len(med) else 0.5
    keys = [[0.0, round(cur, 4)]]
    for i in range(1, len(ts)):
        t = float(ts[i])
        if scene[i] != scene[i - 1]:
            cut = cuts[scene[i] - 1]
            new = float(np.median(med[i : i + SAMPLE_FPS]))
            keys += [[round(cut - 0.001, 3), round(cur, 4)], [round(cut, 3), round(new, 4)]]
            cur = new
        elif abs(med[i] - cur) > dead and t - keys[-1][0] > 0.3:
            ahead = med[i : i + 4]
            if np.all(np.abs(ahead - cur) > dead * 0.8):  # di chuyển thật, không phải lắc lư
                new = float(np.median(ahead))
                keys += [[round(t - 0.2, 3), round(cur, 4)], [round(min(dur, t + 0.6), 3), round(new, 4)]]
                cur = new
    out: list[list[float]] = []
    for k in keys:
        if out and k[0] <= out[-1][0]:
            k[0] = round(out[-1][0] + 0.001, 3)
        out.append(k)
    if len(out) > 60:
        out = [out[int(i)] for i in np.linspace(0, len(out) - 1, 60)]
    return out


def compute(
    source: Path, media: dict, start: float, end: float, aspect: str, objects: list[dict], cuts: list[float], ctl=None
) -> dict:
    from ..ai.vision import FaceDetector

    v = media["video"]
    axis, frac = geometry(v["width"], v["height"], aspect)
    base = {"axis": axis, "frac": round(frac, 5), "range": [round(start, 3), round(end, 3)], "aspect": aspect}
    if frac > 0.985:
        return {**base, "keys": [[0.0, 0.5]], "tracked": 0}
    w, h = ffmpeg.fit_even(v["width"], v["height"], 480)
    det = FaceDetector(ASSETS_DIR / "models" / "face-yunet")
    dur = end - start
    args = ["-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", str(source), "-an", "-sn", "-vf", f"fps={SAMPLE_FPS},scale={w}:{h}"]
    times = [o["t"] for o in objects]
    samples, n = [], 0
    for i, img in enumerate(ffmpeg.iter_raw_frames(args, w, h, ctl=ctl)):
        t = i / SAMPLE_FPS
        k = min(range(max(0, bisect_left(times, start + t) - 1), min(len(times), bisect_right(times, start + t) + 1)),
                key=lambda j: abs(times[j] - start - t), default=None)  # fmt: skip
        objs = objects[k]["obj"] if k is not None and abs(times[k] - start - t) < 3 else []
        c = subject_centers(det.detect(img), objs, axis, frac)
        n += 1
        if c is not None:
            samples.append((t, c))
    local = [c - start for c in cuts if start + 0.2 < c < end - 0.2]
    return {**base, "keys": smooth_path(samples, frac, dur, local), "tracked": round(len(samples) / max(1, n), 3)}


def expression(keys: list[list[float]]) -> str:
    """Biểu thức FFmpeg nội suy tuyến tính giữa các mốc (tâm khung, 0..1)."""
    if len(keys) == 1:
        return f"{keys[0][1]:.4f}"
    out = f"{keys[-1][1]:.4f}"
    for (t0, c0), (t1, c1) in reversed(list(zip(keys, keys[1:], strict=False))):
        seg = f"{c0:.4f}" if abs(c1 - c0) < 1e-4 else f"{c0:.4f}+({c1 - c0:.4f})*(t-{t0:.3f})/{max(1e-3, t1 - t0):.3f}"
        out = f"if(lt(t,{t1:.3f}),{seg},{out})"
    return out
