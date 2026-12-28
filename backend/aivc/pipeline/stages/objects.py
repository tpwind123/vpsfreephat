"""OBJECT DETECTION – YOLOX (nếu đã cài) và khuôn mặt. Chỉ là bằng chứng phụ, không quyết định tên sản phẩm."""

import math

from ...ai.onnx import imread
from ...ai.vision import FaceDetector, YoloX
from ...services import model_manager
from ..base import ProjectCtx, Stage, clear_chunks, run_chunks

BATCH = 60


def run(ctx: ProjectCtx, report):
    frames = ctx.load("frames")["frames"]
    root = ctx.dir("frames")
    yolo = None
    if model_manager.is_installed("yolox-s"):
        yolo = YoloX(model_manager.model_dir("yolox-s"), ctx.profile.cpu_threads)
    else:
        ctx.warn("Chưa cài YOLOX nên bỏ qua bằng chứng đồ vật; vẫn nhận diện khuôn mặt để cắt khung.")
    faces = FaceDetector(model_manager.model_dir("face-yunet"))
    every = 2 if ctx.profile.mode == "eco" else 1

    def work(i: int) -> list[dict]:
        out = []
        for k in range(i * BATCH, min(len(frames), (i + 1) * BATCH)):
            ctx.job.checkpoint()
            img = imread(root / frames[k]["f"])
            obj = yolo.detect(img) if yolo and k % every == 0 else []
            out.append({"t": frames[k]["t"], "obj": obj, "faces": faces.detect(img)})
        return out

    parts = run_chunks(ctx, "objects", max(1, math.ceil(len(frames) / BATCH)), work, report, "Phát hiện vật thể, lô")
    data = [x for p in parts for x in p]
    ctx.save("objects", {"yolo": yolo is not None, "frames": data})
    clear_chunks(ctx, "objects")
    return {"yolo": yolo is not None, "objects": sum(len(x["obj"]) for x in data), "faces": sum(len(x["faces"]) for x in data)}


STAGE = Stage(
    "objects", "Phát hiện vật thể", run, deps=("frames",), weight=10,
    params=lambda c: model_manager.is_installed("yolox-s"),
)  # fmt: skip
