"""FASHN VTON v1.5 runner.

Executed with the Python of the separate FASHN environment
(engines/fashn_vton/venv), never imported by the backend. It talks to the
backend through JSON lines on stdout:

    {"event": "progress", "pct": 10, "message": "..."}
    {"event": "result", "files": ["...png", ...], "device": "cuda", "seconds": 12.3}
    {"event": "error", "message": "..."}

Usage:
    python fashn_vton_runner.py --self-test --weights-dir DIR
    python fashn_vton_runner.py --request request.json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import traceback


def emit(event: str, **data) -> None:
    print(json.dumps({"event": event, **data}, ensure_ascii=False), flush=True)


def self_test(weights_dir: str) -> int:
    info: dict = {}
    try:
        import torch  # noqa: F401

        info["torch"] = torch.__version__
        info["cuda_available"] = bool(torch.cuda.is_available())
        if info["cuda_available"]:
            info["device_name"] = torch.cuda.get_device_name(0)
            free, total = torch.cuda.mem_get_info()
            info["vram_total_gb"] = round(total / 1024**3, 1)
            info["vram_free_gb"] = round(free / 1024**3, 1)
            info["bf16"] = bool(torch.cuda.is_bf16_supported())
    except Exception as e:
        emit("error", message=f"Không import được PyTorch: {e}")
        return 2
    try:
        import fashn_vton  # noqa: F401

        info["fashn_vton"] = "ok"
    except Exception as e:
        emit("error", message=f"Không import được fashn_vton: {e}")
        return 2
    missing = [p for p in ("model.safetensors", os.path.join("dwpose", "yolox_l.onnx"),
                           os.path.join("dwpose", "dw-ll_ucoco_384.onnx"))
               if not os.path.exists(os.path.join(weights_dir, p))]
    if missing:
        emit("error", message="Thiếu trọng số: " + ", ".join(missing))
        return 3
    emit("result", files=[], self_test=info)
    return 0


def run(request_path: str) -> int:
    with open(request_path, encoding="utf-8") as fh:
        req = json.load(fh)
    t0 = time.time()
    emit("progress", pct=5, message="Đang tải thư viện AI")
    from PIL import Image

    from fashn_vton import TryOnPipeline

    emit("progress", pct=15, message="Đang nạp model FASHN VTON vào bộ nhớ GPU")
    pipeline = TryOnPipeline(weights_dir=req["weights_dir"], device=req.get("device") or None)
    device = str(pipeline.device)
    person = Image.open(req["person_image"]).convert("RGB")
    garment = Image.open(req["garment_image"]).convert("RGB")
    emit("progress", pct=40, message=f"Đang tạo {req['num_samples']} ảnh try-on ({device})")
    result = pipeline(
        person_image=person,
        garment_image=garment,
        category=req["category"],
        garment_photo_type=req.get("garment_photo_type", "model"),
        num_samples=int(req["num_samples"]),
        num_timesteps=int(req.get("num_timesteps", 30)),
        guidance_scale=float(req.get("guidance_scale", 1.5)),
        seed=int(req["seed"]),
        segmentation_free=bool(req.get("segmentation_free", True)),
    )
    emit("progress", pct=90, message="Đang lưu kết quả")
    os.makedirs(req["out_dir"], exist_ok=True)
    files = []
    for i, img in enumerate(result.images):
        p = os.path.join(req["out_dir"], f"tryon_{i:02d}.png")
        img.save(p)
        files.append(p)
    emit("result", files=files, device=device, seconds=round(time.time() - t0, 1))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--weights-dir")
    ap.add_argument("--request")
    args = ap.parse_args()
    try:
        if args.self_test:
            return self_test(args.weights_dir)
        return run(args.request)
    except Exception as e:  # report everything as JSON so the backend can show it
        msg = str(e)
        if "out of memory" in msg.lower():
            msg = "GPU hết bộ nhớ (CUDA out of memory). Hãy đóng ứng dụng khác dùng GPU, giảm số phiên bản hoặc dùng chế độ Economy."
        emit("error", message=msg, trace=traceback.format_exc()[-2000:])
        return 1


if __name__ == "__main__":
    sys.exit(main())
