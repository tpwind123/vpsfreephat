"""VIDEO VALIDATION – kiểm tra tệp đọc được, đủ dài, đủ ổ đĩa, giải mã thử vài điểm."""

import shutil

from ... import ffmpeg
from ...errors import AppError
from ...util import fmt_bytes, quick_fingerprint
from ..base import ProjectCtx, Stage


def run(ctx: ProjectCtx, report):
    info = ffmpeg.media_info(ctx.source)
    if not info["video"]:
        raise AppError("Tệp không có hình ảnh.", code="invalid_video")
    if info["duration"] < 5:
        raise AppError("Video quá ngắn (dưới 5 giây).", code="invalid_video")
    if quick_fingerprint(ctx.source) != ctx.fingerprint:
        raise AppError(
            "Video gốc đã thay đổi so với lúc nhập.", code="source_changed", hint="Tạo dự án mới từ tệp hiện tại."
        )
    # WAV 16 kHz mono ~ 32 KB/s, ảnh mẫu ~ 60 KB mỗi khung.
    need = int(info["duration"] * (32_000 + 60_000 / ctx.analysis.frame_interval)) + (300 << 20)
    free = shutil.disk_usage(ctx.workdir).free
    if free < need:
        raise AppError(
            f"Không đủ dung lượng để phân tích: cần khoảng {fmt_bytes(need)}, còn {fmt_bytes(free)}.",
            code="disk_full", hint="Xóa file tạm hoặc đổi thư mục dự án sang ổ khác trong Cài đặt.",
        )  # fmt: skip
    bad = []
    for i, frac in enumerate((0.02, 0.5, 0.95)):
        t = info["duration"] * frac
        n = 0
        try:
            for _ in ffmpeg.iter_raw_frames(
                ["-ss", f"{t:.2f}", "-i", str(ctx.source), "-frames:v", "1", "-vf", "scale=64:64"], 64, 64, ctl=ctx.job.ctl
            ):
                n += 1
        except AppError as e:
            ctx.job.log(f"Giải mã tại {t:.0f}s lỗi: {e.hint}")
        if not n:
            bad.append(round(t))
        report((i + 1) / 3)
    if len(bad) == 3:
        raise AppError("Không giải mã được video.", code="invalid_video", hint="Tệp hỏng hoặc codec không hỗ trợ.")
    if bad:
        ctx.warn(f"Video có đoạn lỗi quanh giây {', '.join(map(str, bad))}; kết quả ở đó có thể thiếu.")
    if not info["audio"]:
        ctx.warn("Video không có âm thanh: chỉ dựa vào chữ trên màn hình và hình ảnh.")
    ctx.save("validate", info)
    return {"duration": info["duration"], "bad_points": bad}


STAGE = Stage("validate", "Kiểm tra video", run, weight=0.5, params=lambda c: c.analysis.frame_interval)
