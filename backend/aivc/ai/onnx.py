from __future__ import annotations

import os
from pathlib import Path

import numpy as np


def session(path: Path, threads: int = 0, cache: bool = True):
    """Phiên ONNX Runtime trên CPU. `cache=False` tắt arena để tiết kiệm RAM khi kích thước đầu vào thay đổi."""
    import onnxruntime as ort

    ort.set_default_logger_severity(3)
    o = ort.SessionOptions()
    o.intra_op_num_threads = threads or max(1, (os.cpu_count() or 2) // 2)
    o.inter_op_num_threads = 1
    o.log_severity_level = 3
    if not cache:
        o.enable_cpu_mem_arena = False
        o.enable_mem_pattern = False
    return ort.InferenceSession(str(path), o, providers=["CPUExecutionProvider"])


def l2norm(x: np.ndarray) -> np.ndarray:
    return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-9)


def imread(path: Path) -> np.ndarray:
    """cv2.imread không mở được đường dẫn có dấu trên Windows."""
    import cv2

    img = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError(f"Không đọc được ảnh {path.name}")
    return img
