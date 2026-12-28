"""SCENE DETECTION – PySceneDetect trên luồng thu nhỏ 4 khung/giây, xử lý từng đoạn 10 phút."""

from __future__ import annotations

import math

from scenedetect import AdaptiveDetector, FrameTimecode

from ... import ffmpeg
from ..base import ProjectCtx, Stage, clear_chunks, run_chunks

FPS = 4.0
SECTION = 600


def detect(ctx: ProjectCtx, start: float, dur: float, w: int, h: int, report=lambda p: None) -> list[float]:
    det = AdaptiveDetector(adaptive_threshold=3.0, min_scene_len=int(FPS * 2), window_width=2, min_content_val=18)
    cuts: list[FrameTimecode] = []
    # Chồng 2 giây đầu để không sót cảnh ở mép đoạn.
    lead = min(2.0, start)
    args = ["-ss", f"{start - lead:.3f}", "-t", f"{dur + lead:.3f}", "-i", str(ctx.source), "-an", "-sn",
            "-vf", f"fps={FPS},scale={w}:{h}:flags=fast_bilinear"]  # fmt: skip
    last = 0
    for n, frame in enumerate(ffmpeg.iter_raw_frames(args, w, h, ctl=ctx.job.ctl)):
        cuts += det.process_frame(FrameTimecode(n, FPS), frame)
        last = n
        if n % 40 == 0:
            report(min(1, n / FPS / dur))
    cuts += det.post_process(FrameTimecode(last, FPS))
    times = [c.frame_num / FPS - lead + start for c in cuts]
    return sorted({round(t, 2) for t in times if start <= t < start + dur and t > 0})


def run(ctx: ProjectCtx, report):
    v = ctx.media["video"]
    w, h = ffmpeg.fit_even(v["width"], v["height"], 256)
    n = max(1, math.ceil(ctx.duration / SECTION))

    def work(i: int) -> list[float]:
        s = i * SECTION
        return detect(ctx, s, min(SECTION, ctx.duration - s), w, h, lambda p: report((i + p) / n))

    parts = run_chunks(ctx, "scenes", n, work, report, "Phân cảnh, đoạn")
    cuts = [0.0]
    for t in (t for p in parts for t in p):
        if t - cuts[-1] >= 1.5:
            cuts.append(t)
    ctx.save("scenes", {"cuts": cuts})
    clear_chunks(ctx, "scenes")
    return {"scenes": len(cuts)}


STAGE = Stage("scenes", "Phân cảnh", run, deps=("validate",), weight=10)
