"""Tính điểm cắt (theo số phần / số phút), dời điểm cắt về chỗ im lặng gần nhất,
rồi cắt bằng ffmpeg (encode lại libx264) kèm đốt phụ đề và khung dọc 9:16 nếu cần."""

from __future__ import annotations

import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Callable

from utils import FONT_FAMILY, FONTS_DIR, AutoClipError, run_cmd

Log = Callable[[str], None]

MIN_LAST_PART = 20.0   # phần cuối ngắn hơn 20s thì gộp vào phần trước
MAX_SHIFT = 10.0       # dời điểm cắt tối đa ±10s
MIN_PART = 3.0         # không tạo phần ngắn hơn 3s


# --------------------------------------------------------------------------- Điểm cắt

def nominal_cut_points(duration: float, mode: str, value: float) -> list[float]:
    """Các điểm cắt danh nghĩa (không gồm 0 và duration)."""
    if mode == "parts":
        n = int(value)
        if n < 1:
            raise AutoClipError("Số phần phải >= 1.")
        if duration / n < MIN_PART:
            raise AutoClipError(f"Video chỉ dài {duration:.0f}s, không thể chia thành {n} phần.")
        return [duration * i / n for i in range(1, n)]
    if mode == "minutes":
        seg = float(value) * 60
        if seg <= 0:
            raise AutoClipError("Số phút mỗi phần phải > 0.")
        points = []
        t = seg
        while t < duration - 1e-6:
            points.append(t)
            t += seg
        if points and duration - points[-1] < MIN_LAST_PART:
            points.pop()  # gộp phần cuối quá ngắn vào phần trước
        return points
    raise AutoClipError(f"Chế độ chia không hợp lệ: {mode}")


def detect_silences(video: str | os.PathLike, noise_db: int = -30, min_dur: float = 0.3) -> list[tuple[float, float]]:
    """Dùng ffmpeg silencedetect để tìm các khoảng im lặng."""
    log = run_cmd(["ffmpeg", "-hide_banner", "-nostats", "-i", str(video), "-vn", "-sn", "-dn",
                   "-af", f"silencedetect=noise={noise_db}dB:d={min_dur}", "-f", "null", "-"],
                  what="ffmpeg silencedetect")
    starts = [float(x) for x in re.findall(r"silence_start:\s*(-?[\d.]+)", log)]
    ends = [float(x) for x in re.findall(r"silence_end:\s*(-?[\d.]+)", log)]
    out = []
    for i, s in enumerate(starts):
        e = ends[i] if i < len(ends) else None
        if e is None:
            continue
        out.append((max(0.0, s), e))
    return out


def snap_points(points: list[float], silences: list[tuple[float, float]], duration: float,
                max_shift: float = MAX_SHIFT) -> list[tuple[float, float]]:
    """Dời mỗi điểm cắt về khoảng im lặng gần nhất (trong ±max_shift giây).
    Trả về [(điểm mới, độ lệch)]."""
    result = []
    prev = 0.0
    for p in points:
        best, best_d = p, None
        for s, e in silences:
            cand = (s + e) / 2  # cắt ở giữa khoảng im lặng (cách xa lời nói ở cả 2 phía)
            d = abs(cand - p)
            if d <= max_shift and (best_d is None or d < best_d):
                best, best_d = cand, d
        # giữ thứ tự và độ dài tối thiểu
        if best - prev < MIN_PART or duration - best < min(MIN_LAST_PART, duration - p):
            best = p
        result.append((best, best - p))
        prev = best
    return result


def make_segments(points: list[float], duration: float) -> list[tuple[float, float]]:
    bounds = [0.0] + list(points) + [duration]
    return [(bounds[i], bounds[i + 1]) for i in range(len(bounds) - 1)]


# --------------------------------------------------------------------------- ffmpeg

def escape_filter_value(value: str) -> str:
    """Escape một giá trị để đặt trong filtergraph của ffmpeg (dùng cho đường dẫn)."""
    value = value.replace("\\", "/")              # đường dẫn Windows -> dùng '/'
    value = value.replace(":", r"\:").replace("'", r"\'")
    for ch in ",;[]":
        value = value.replace(ch, "\\" + ch)
    return value


def _ass_color(hex_rgb: str, alpha: int = 0) -> str:
    r, g, b = hex_rgb[0:2], hex_rgb[2:4], hex_rgb[4:6]
    return f"&H{alpha:02X}{b}{g}{r}".upper()


def subtitle_style(font_size: int = 16, position: str = "bottom", vertical: bool = False) -> str:
    # Lưu ý: với file .srt, bộ lọc subtitles dùng mã căn lề kiểu SSA cũ: 2 = dưới, 10 = giữa, 6 = trên
    align = {"bottom": 2, "middle": 10, "top": 6}.get(position, 2)
    margin_v = {"bottom": 40 if vertical else 18, "middle": 0, "top": 30 if vertical else 18}.get(position, 18)
    # Phụ đề SRT được libass vẽ theo hệ toạ độ cao 288 rồi phóng theo CHIỀU CAO video. Với khung dọc
    # 1080x1920, chữ sẽ to gấp ~1.8 lần so với bề ngang → thu nhỏ lại để mỗi dòng vẫn vừa khung.
    size = max(6, round(font_size * (0.55 if vertical else 1.0)))
    return ",".join([
        f"FontName={FONT_FAMILY}", f"FontSize={size}", "Bold=1",
        f"PrimaryColour={_ass_color('FFFFFF')}", f"OutlineColour={_ass_color('000000')}",
        f"BackColour={_ass_color('000000', 0x80)}", "BorderStyle=1", "Outline=2", "Shadow=1",
        f"Alignment={align}", f"MarginV={margin_v}", "MarginL=20", "MarginR=20",
    ])


def build_video_filter(vertical: bool, vertical_style: str, srt_name: str | None,
                       style: str, fontsdir_name: str | None) -> tuple[str, str]:
    """Trả về (filter_complex, nhãn đầu ra)."""
    chains = []
    if vertical:
        W, H = 1080, 1920
        if vertical_style == "blur":
            chains.append(
                f"[0:v]split=2[bgsrc][fgsrc];"
                f"[bgsrc]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
                f"scale={W // 4}:{H // 4},boxblur=10:2,scale={W}:{H},eq=brightness=-0.08[bg];"
                f"[fgsrc]scale={W}:{H}:force_original_aspect_ratio=decrease:force_divisible_by=2[fg];"
                f"[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1[v0]")
        else:
            chains.append(f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1[v0]")
    else:
        # giữ nguyên tỷ lệ, tối đa 1080p, kích thước chẵn cho libx264
        chains.append("[0:v]scale='trunc(min(iw,iw*1080/ih)/2)*2':'trunc(min(ih,1080)/2)*2',setsar=1[v0]")
    last = "v0"
    if srt_name:
        sub = f"subtitles={escape_filter_value(srt_name)}"
        if fontsdir_name:
            sub += f":fontsdir={escape_filter_value(fontsdir_name)}"
        sub += f":charenc=UTF-8:force_style='{style}'"
        chains.append(f"[{last}]{sub}[v1]")
        last = "v1"
    return ";".join(chains), last


def cut_segment(src: str | os.PathLike, start: float, end: float, out: str | os.PathLike, *,
                has_audio: bool = True, burn_srt: str | os.PathLike | None = None,
                font_size: int = 16, sub_position: str = "bottom",
                vertical: bool = False, vertical_style: str = "blur") -> Path:
    """Cắt [start, end] (encode lại để chính xác từng giây), tuỳ chọn đốt phụ đề & khung dọc."""
    out = Path(out)
    # Bộ lọc subtitles của ffmpeg rất khó xử lý đường dẫn có dấu cách / tiếng Việt / ký tự ':' của ổ đĩa
    # Windows. Cách chắc chắn nhất: chép file .srt + font vào một thư mục tạm có tên ASCII rồi chạy ffmpeg
    # với cwd = thư mục đó và chỉ truyền TÊN FILE tương đối vào bộ lọc.
    work = Path(tempfile.mkdtemp(prefix="autoclip_"))
    try:
        srt_name = fontsdir_name = None
        if burn_srt:
            shutil.copyfile(burn_srt, work / "sub.srt")
            srt_name = "sub.srt"
            (work / "fonts").mkdir()
            for f in FONTS_DIR.glob("*.ttf"):
                shutil.copyfile(f, work / "fonts" / f.name)
            fontsdir_name = "fonts"
        style = subtitle_style(font_size, sub_position, vertical)
        fc, label = build_video_filter(vertical, vertical_style, srt_name, style, fontsdir_name)
        cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-y", "-loglevel", "error",
               "-ss", f"{start:.3f}", "-i", str(Path(src).resolve()), "-t", f"{end - start:.3f}",
               "-filter_complex", fc, "-map", f"[{label}]"]
        if has_audio:
            cmd += ["-map", "0:a:0", "-c:a", "aac", "-b:a", "160k", "-ac", "2"]
        else:
            cmd += ["-an"]
        cmd += ["-c:v", "libx264", "-crf", "20", "-preset", "veryfast", "-pix_fmt", "yuv420p",
                "-movflags", "+faststart", "-sn", "-dn", "-map_metadata", "-1", str(out.resolve())]
        run_cmd(cmd, cwd=work, what="ffmpeg (cắt video)")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if not out.exists() or out.stat().st_size == 0:
        raise AutoClipError(f"Cắt video thất bại: {out.name}")
    return out
