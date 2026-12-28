"""FRAME SAMPLING – lấy ảnh mẫu, ưu tiên chỉ giải mã keyframe để nhanh gấp nhiều lần."""

from __future__ import annotations

import math
import shutil
import subprocess

from ... import ffmpeg
from ...util import NO_WINDOW
from ..base import ProjectCtx, Stage, clear_chunks, run_chunks

SECTION = 600
WIDTH = 720


def keyframe_gap(ctx: ProjectCtx) -> float:
    """Khoảng cách keyframe lớn nhất, đo ở hai đoạn mẫu."""
    worst = 0.0
    for start in {0, int(ctx.duration * 0.6)}:
        cmd = [ffmpeg.binary("ffprobe"), "-v", "error", "-select_streams", "v:0", "-skip_frame", "nokey",
               "-show_entries", "frame=pts_time", "-of", "csv=p=0", "-read_intervals", f"{start}%+60", str(ctx.source)]  # fmt: skip
        r = subprocess.run(cmd, capture_output=True, text=True, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
        ts = [float(x.strip(",")) for x in r.stdout.split() if x.strip(",").replace(".", "").isdigit()]
        if len(ts) < 3:
            return math.inf
        worst = max(worst, max(b - a for a, b in zip(ts, ts[1:], strict=False)))
    return worst


def run(ctx: ProjectCtx, report):
    step = ctx.analysis.frame_interval
    d = ctx.dir("frames") / "img"
    keys = keyframe_gap(ctx) <= step * 1.5
    n = max(1, math.ceil(ctx.duration / SECTION))
    portrait = ctx.media["video"]["height"] > ctx.media["video"]["width"]
    scale = f"scale='min({540 if portrait else WIDTH},iw)':-2"

    def work(i: int) -> list[float]:
        sec = d / f"{i:03d}"
        shutil.rmtree(sec, ignore_errors=True)
        sec.mkdir(parents=True)
        s = i * SECTION
        dur = min(SECTION, ctx.duration - s)
        vf = f"select='isnan(prev_selected_t)+gte(t-prev_selected_t,{step * 0.95:.3f})',{scale},settb=1/1000"
        ffmpeg.run(
            [*(["-skip_frame", "nokey"] if keys else []), "-ss", f"{s}", "-t", f"{dur:.3f}", "-i", str(ctx.source),
             "-an", "-sn", "-vf", vf, "-fps_mode", "passthrough", "-enc_time_base", "1/1000", "-frame_pts", "1",
             "-pix_fmt", "yuvj420p", "-q:v", "4", str(sec / "%d.jpg")],
            ctl=ctx.job.ctl, duration=dur, on_progress=lambda p: report((i + p) / n),
        )  # fmt: skip
        return sorted(int(f.stem) / 1000 for f in sec.glob("*.jpg"))

    parts = run_chunks(ctx, "frames", n, work, report, "Lấy ảnh mẫu, đoạn")
    frames = []
    for i, ts in enumerate(parts):
        for t in ts:
            abs_t = i * SECTION + t
            if not frames or abs_t - frames[-1]["t"] > step * 0.5:
                frames.append({"t": round(abs_t, 3), "f": f"img/{i:03d}/{round(t * 1000)}.jpg"})
    ctx.save("frames", {"interval": step, "keyframes_only": keys, "frames": frames})
    clear_chunks(ctx, "frames")
    return {"frames": len(frames), "keyframes_only": keys}


STAGE = Stage("frames", "Lấy ảnh mẫu", run, deps=("validate",), weight=5, params=lambda c: c.analysis.frame_interval)
