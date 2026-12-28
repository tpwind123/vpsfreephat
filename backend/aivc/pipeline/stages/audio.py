"""AUDIO EXTRACTION – WAV 16 kHz mono, giữ đúng trục thời gian của video."""

from ... import ffmpeg
from ..base import ProjectCtx, Stage


def run(ctx: ProjectCtx, report):
    out = ctx.dir("audio") / "audio.wav"
    if not ctx.media.get("audio"):
        ctx.save("audio", {"has_audio": False})
        return {"skipped": "Video không có âm thanh"}
    tmp = out.with_suffix(".part.wav")
    ffmpeg.run(
        # aresample async: lấp khoảng trống khi luồng live rớt gói, nếu không phụ đề sẽ lệch dần.
        ["-i", str(ctx.source), "-map", "0:a:0", "-vn", "-ac", "1", "-ar", "16000",
         "-af", "aresample=async=1:first_pts=0", "-c:a", "pcm_s16le", str(tmp)],
        ctl=ctx.job.ctl, duration=ctx.duration, on_progress=lambda p: report(p),
    )  # fmt: skip
    tmp.replace(out)
    ctx.save("audio", {"has_audio": True})
    return {"size": out.stat().st_size}


STAGE = Stage("audio", "Tách âm thanh", run, deps=("validate",), weight=2)
