"""OCR – đọc chữ trên màn hình theo nhịp riêng, thưa hơn nhịp lấy ảnh."""

import math

from ...ai.ocr import VietOCR
from ...ai.onnx import imread
from ...services import model_manager
from ..base import ProjectCtx, Stage, clear_chunks, run_chunks

BATCH = 30


def run(ctx: ProjectCtx, report):
    frames = ctx.load("frames")["frames"]
    step = ctx.analysis.ocr_interval * (1.5 if ctx.profile.mode == "eco" else 1)
    picked, last = [], -1e9
    for f in frames:
        if f["t"] - last >= step * 0.9:
            picked.append(f)
            last = f["t"]
    root = ctx.dir("frames")
    engine = VietOCR(model_manager.model_dir("ocr-vi"), ctx.profile.cpu_threads)

    def work(i: int) -> list[dict]:
        out = []
        for f in picked[i * BATCH : (i + 1) * BATCH]:
            ctx.job.checkpoint()
            lines = engine.read(imread(root / f["f"]))
            out.append({"t": f["t"], "lines": [{"x": x.text, "s": x.score, "b": x.box} for x in lines]})
        return out

    parts = run_chunks(ctx, "ocr", max(1, math.ceil(len(picked) / BATCH)), work, report, "Đọc chữ, lô")
    data = [x for p in parts for x in p]
    ctx.save("ocr", {"interval": step, "frames": data})
    clear_chunks(ctx, "ocr")
    return {"frames": len(data), "lines": sum(len(x["lines"]) for x in data)}


STAGE = Stage("ocr", "Đọc chữ trên màn hình", run, deps=("frames",), weight=14, params=lambda c: c.analysis.ocr_interval)
