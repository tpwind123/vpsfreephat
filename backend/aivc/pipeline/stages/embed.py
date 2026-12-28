"""VISUAL EMBEDDINGS – vector đặc trưng cho từng ảnh mẫu."""

import numpy as np

from ...ai.onnx import imread
from ...ai.vision import HistogramEmbedder, SiglipVision
from ...services import model_manager
from ..base import ProjectCtx, Stage

BATCH = 8


def run(ctx: ProjectCtx, report):
    frames = ctx.load("frames")["frames"]
    use = model_manager.is_installed("siglip2-vision")
    stride = 1
    if use:
        model = SiglipVision(model_manager.model_dir("siglip2-vision"), ctx.profile.cpu_threads)
        if ctx.profile.mode != "quality":
            stride = max(1, round(4 / ctx.analysis.frame_interval))
    else:
        model = HistogramEmbedder()
    picked = frames[::stride]
    root = ctx.dir("frames")
    vecs = []
    for s in range(0, len(picked), BATCH):
        ctx.job.checkpoint()
        vecs.append(model.encode([imread(root / f["f"]) for f in picked[s : s + BATCH]]).astype(np.float16))
        report(min(1, (s + BATCH) / max(1, len(picked))), message=f"Đặc trưng hình ảnh {min(s + BATCH, len(picked))}/{len(picked)}")
    arr = np.concatenate(vecs) if vecs else np.zeros((0, 1), np.float16)
    np.savez_compressed(ctx.dir("embed") / "vecs.npz", v=arr, t=np.array([f["t"] for f in picked], np.float32))
    ctx.save("embed", {"model": model.name, "count": len(picked)})
    return {"model": model.name, "vectors": len(picked)}


STAGE = Stage(
    "embed", "Đặc trưng hình ảnh", run, deps=("frames",), weight=8,
    params=lambda c: model_manager.is_installed("siglip2-vision"), outputs=("data.json", "vecs.npz"),
)  # fmt: skip
