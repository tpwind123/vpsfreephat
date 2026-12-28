"""OCR tiếng Việt: PP-OCRv5 phát hiện vùng chữ + bộ nhận dạng đã mở rộng đủ dấu tiếng Việt."""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from .onnx import session


@dataclass
class TextLine:
    text: str
    score: float
    box: tuple[float, float, float, float]  # x1,y1,x2,y2 chuẩn hóa 0..1


def merge_words(boxes: list[tuple[int, int, int, int]]) -> list[tuple[int, int, int, int]]:
    """Nối các từ rời nhau trên cùng một dòng để tên sản phẩm không bị xé lẻ."""
    out: list[tuple[int, int, int, int]] = []
    for b in sorted(boxes, key=lambda b: b[0]):
        for i, a in enumerate(out):
            ha, hb = a[3] - a[1], b[3] - b[1]
            same_row = min(a[3], b[3]) - max(a[1], b[1]) > 0.6 * min(ha, hb) and max(ha, hb) < 1.6 * min(ha, hb)
            if same_row and -hb < b[0] - a[2] < 0.7 * min(ha, hb):
                out[i] = (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))
                break
        else:
            out.append(b)
    return sorted(out, key=lambda b: (b[1] // 12, b[0]))


class VietOCR:
    def __init__(self, model_dir: Path, threads: int = 0, max_side: int = 736):
        self.det = session(model_dir / "det.onnx", threads, cache=False)
        self.rec = session(model_dir / "rec.onnx", threads, cache=False)
        chars = (model_dir / "dict.txt").read_text("utf-8").split("\n")
        self.chars = ["", *(c for c in chars if c), " "]
        self.max_side = max_side
        # Banner tĩnh lặp lại ở mọi khung: nhớ ảnh vùng chữ để khỏi nhận dạng lại.
        self._cache: list[tuple[tuple[int, int, int, int], np.ndarray, str, float]] = []

    # --- phát hiện ---
    def detect(self, img: np.ndarray) -> list[tuple[int, int, int, int]]:
        h, w = img.shape[:2]
        k = min(1.0, self.max_side / max(h, w))
        nh, nw = (max(32, round(x * k / 32) * 32) for x in (h, w))
        x = cv2.resize(img, (nw, nh)).astype(np.float32) / 255
        x = (x - np.array([0.485, 0.456, 0.406], np.float32)) / np.array([0.229, 0.224, 0.225], np.float32)
        prob = self.det.run(None, {self.det.get_inputs()[0].name: x.transpose(2, 0, 1)[None]})[0][0, 0]
        mask = (prob > 0.3).astype(np.uint8)
        contours, _ = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        sx, sy = w / nw, h / nh
        boxes = []
        for c in contours[:300]:
            bx, by, bw, bh = cv2.boundingRect(c)
            if bw < 4 or bh < 4:
                continue
            region = mask[by : by + bh, bx : bx + bw]
            if prob[by : by + bh, bx : bx + bw][region > 0].mean() < 0.55:
                continue
            # Nới vùng: mạng DB dự đoán lõi chữ đã co lại (tỉ lệ unclip 1.6).
            pad = bw * bh * 1.6 / (2 * (bw + bh))
            x1, y1 = max(0, int((bx - pad) * sx)), max(0, int((by - pad) * sy))
            x2, y2 = min(w, int((bx + bw + pad) * sx)), min(h, int((by + bh + pad) * sy))
            if x2 - x1 > (y2 - y1) * 0.8 and y2 - y1 >= 9:  # bỏ chữ dọc và chữ quá nhỏ
                boxes.append((x1, y1, x2, y2))
        return merge_words(boxes)

    # --- nhận dạng ---
    def recognize(self, crops: list[np.ndarray]) -> list[tuple[str, float]]:
        out: list[tuple[str, float]] = [("", 0.0)] * len(crops)
        order = sorted(range(len(crops)), key=lambda i: crops[i].shape[1] / crops[i].shape[0])
        for s in range(0, len(order), 6):
            idx = order[s : s + 6]
            width = max(max(16, int(48 * crops[i].shape[1] / crops[i].shape[0])) for i in idx)
            width = min(1600, (width + 7) // 8 * 8)
            batch = np.zeros((len(idx), 3, 48, width), np.float32)
            for b, i in enumerate(idx):
                c = crops[i]
                cw = min(width, max(16, int(48 * c.shape[1] / c.shape[0])))
                im = cv2.resize(c, (cw, 48)).astype(np.float32) / 127.5 - 1
                batch[b, :, :, :cw] = im.transpose(2, 0, 1)
            pred = self.rec.run(None, {self.rec.get_inputs()[0].name: batch})[0]
            for b, i in enumerate(idx):
                out[i] = self._decode(pred[b])
        return out

    def _decode(self, p: np.ndarray) -> tuple[str, float]:
        ids, conf = p.argmax(1), p.max(1)
        text, scores, prev = [], [], 0
        for k, s in zip(ids.tolist(), conf.tolist(), strict=True):
            if k and k != prev and k < len(self.chars):
                text.append(self.chars[k])
                scores.append(s)
            prev = k
        return unicodedata.normalize("NFC", "".join(text)).strip(), float(np.mean(scores)) if scores else 0.0

    def read(self, img: np.ndarray, min_score: float = 0.75) -> list[TextLine]:
        h, w = img.shape[:2]
        boxes = self.detect(img)
        results: list[tuple[str, float] | None] = []
        todo, thumbs = [], []
        for b in boxes:
            crop = img[b[1] : b[3], b[0] : b[2]]
            thumb = cv2.resize(cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY), (64, 12)).astype(np.int16)
            thumbs.append(thumb)
            hit = None
            for cb, ct, text, score in self._cache:
                if max(abs(p - q) for p, q in zip(b, cb, strict=True)) <= 4 and np.abs(thumb - ct).mean() < 6:
                    hit = (text, score)
                    break
            results.append(hit)
            if hit is None:
                todo.append(crop)
        fresh = iter(self.recognize(todo) if todo else [])
        final = [r if r is not None else next(fresh) for r in results]
        self._cache = [(b, t, *r) for b, t, r in zip(boxes, thumbs, final, strict=True)]
        return [
            TextLine(t, round(s, 3), (round(b[0] / w, 4), round(b[1] / h, 4), round(b[2] / w, 4), round(b[3] / h, 4)))
            for b, (t, s) in zip(boxes, final, strict=True)
            if s >= min_score and len(t) >= 2
        ]
