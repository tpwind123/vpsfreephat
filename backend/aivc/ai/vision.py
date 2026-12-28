"""Phát hiện vật thể (YOLOX), khuôn mặt (YuNet) và embedding hình ảnh/văn bản (SigLIP2)."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from .onnx import l2norm, session

COCO = (
    "person bicycle car motorcycle airplane bus train truck boat traffic_light fire_hydrant stop_sign parking_meter "
    "bench bird cat dog horse sheep cow elephant bear zebra giraffe backpack umbrella handbag tie suitcase frisbee "
    "skis snowboard sports_ball kite baseball_bat baseball_glove skateboard surfboard tennis_racket bottle wine_glass "
    "cup fork knife spoon bowl banana apple sandwich orange broccoli carrot hot_dog pizza donut cake chair couch "
    "potted_plant bed dining_table toilet tv laptop mouse remote keyboard cell_phone microwave oven toaster sink "
    "refrigerator book clock vase scissors teddy_bear hair_drier toothbrush"
).split()


class YoloX:
    def __init__(self, model_dir: Path, threads: int = 0, size: int = 640):
        self.sess = session(model_dir / "model.onnx", threads)
        self.size = size
        grids, strides = [], []
        for s in (8, 16, 32):
            n = size // s
            yv, xv = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
            grids.append(np.stack((xv, yv), 2).reshape(-1, 2))
            strides.append(np.full((n * n, 1), s))
        self.grid, self.stride = np.concatenate(grids), np.concatenate(strides)

    def detect(self, img: np.ndarray, conf: float = 0.35) -> list[dict]:
        h, w = img.shape[:2]
        k = min(self.size / h, self.size / w)
        rs = cv2.resize(img, (int(w * k), int(h * k)))
        pad = np.full((self.size, self.size, 3), 114, np.uint8)
        pad[: rs.shape[0], : rs.shape[1]] = rs
        x = pad.astype(np.float32).transpose(2, 0, 1)[None]
        o = self.sess.run(None, {self.sess.get_inputs()[0].name: x})[0][0]
        scores = o[:, 4:5] * o[:, 5:]
        cls = scores.argmax(1)
        best = scores[np.arange(len(cls)), cls]
        keep = best > conf
        if not keep.any():
            return []
        xy = (o[keep, :2] + self.grid[keep]) * self.stride[keep]
        wh = np.exp(o[keep, 2:4]) * self.stride[keep]
        boxes = np.concatenate([(xy - wh / 2) / k, wh / k], 1)
        best, cls = best[keep], cls[keep]
        offset = cls[:, None] * 4096.0  # NMS theo từng lớp
        idx = cv2.dnn.NMSBoxes((boxes + np.pad(offset, ((0, 0), (0, 3)))).tolist(), best.tolist(), conf, 0.45)
        out = []
        for i in np.array(idx).reshape(-1)[:30]:
            bx, by, bw, bh = boxes[i]
            box = [max(0, bx / w), max(0, by / h), min(1, (bx + bw) / w), min(1, (by + bh) / h)]
            out.append({"l": COCO[cls[i]], "s": round(float(best[i]), 3), "b": [round(float(v), 4) for v in box]})
        return out


class FaceDetector:
    def __init__(self, model_dir: Path):
        # Đọc qua bộ nhớ vì OpenCV không mở được đường dẫn có dấu trên Windows.
        buf = np.fromfile(model_dir / "yunet.onnx", np.uint8)
        self.det = cv2.FaceDetectorYN.create("onnx", buf, np.empty(0, np.uint8), (320, 320), 0.7, 0.3, 50)

    def detect(self, img: np.ndarray) -> list[dict]:
        h, w = img.shape[:2]
        k = min(1.0, 480 / max(h, w))
        rs = cv2.resize(img, (int(w * k), int(h * k))) if k < 1 else img
        self.det.setInputSize((rs.shape[1], rs.shape[0]))
        _, faces = self.det.detect(rs)
        out = []
        for f in faces if faces is not None else []:
            x, y, fw, fh = (float(v) for v in f[:4])
            rw, rh = rs.shape[1], rs.shape[0]
            box = [max(0, x / rw), max(0, y / rh), min(1, (x + fw) / rw), min(1, (y + fh) / rh)]
            out.append({"s": round(float(f[-1]), 3), "b": [round(v, 4) for v in box]})
        return out


class SiglipVision:
    name = "siglip2"

    def __init__(self, model_dir: Path, threads: int = 0):
        self.sess = session(model_dir / "vision_model_quantized.onnx", threads)

    def encode(self, imgs: list[np.ndarray]) -> np.ndarray:
        x = np.stack([cv2.cvtColor(cv2.resize(i, (224, 224), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB) for i in imgs])
        x = (x.astype(np.float32) / 127.5 - 1).transpose(0, 3, 1, 2)
        return l2norm(self.sess.run(["pooler_output"], {"pixel_values": x})[0])


class SiglipText:
    def __init__(self, model_dir: Path, threads: int = 0):
        from tokenizers import Tokenizer

        self.tok = Tokenizer.from_file(str(model_dir / "tokenizer.json"))
        self.tok.no_padding()
        self.tok.enable_truncation(64)
        self.sess = session(model_dir / "text_model_quantized.onnx", threads, cache=False)

    def encode(self, texts: list[str]) -> np.ndarray:
        ids = np.zeros((len(texts), 64), np.int64)
        for i, t in enumerate(texts):
            e = self.tok.encode(t.lower()).ids
            ids[i, : len(e)] = e
        return l2norm(self.sess.run(["pooler_output"], {"input_ids": ids})[0])


class HistogramEmbedder:
    """Phương án dự phòng khi chưa cài SigLIP2: màu sắc + hướng cạnh theo lưới."""

    name = "histogram"

    def encode(self, imgs: list[np.ndarray]) -> np.ndarray:
        out = []
        for img in imgs:
            im = cv2.resize(img, (128, 128), interpolation=cv2.INTER_AREA)
            hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV)
            g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY).astype(np.float32)
            gx, gy = cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1)
            mag, ang = cv2.cartToPolar(gx, gy)
            feats = []
            for r in range(0, 128, 64):
                for c in range(0, 128, 64):
                    cell = hsv[r : r + 64, c : c + 64]
                    feats.append(cv2.calcHist([cell], [0, 1], None, [8, 4], [0, 180, 0, 256]).ravel() / 4096)
                    bins = (ang[r : r + 64, c : c + 64] * 8 / (2 * np.pi)).astype(int) % 8
                    e = np.bincount(bins.ravel(), mag[r : r + 64, c : c + 64].ravel(), 8)
                    feats.append(e / (e.sum() + 1e-6) * 0.5)
            out.append(np.sqrt(np.concatenate(feats)))
        return l2norm(np.array(out, np.float32))
