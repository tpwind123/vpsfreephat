"""Điều phối toàn bộ quy trình AutoClip (dùng chung cho CLI và giao diện web).

tải video → nhận dạng giọng nói (1 lần) → tìm điểm im lặng → cắt từng phần
→ phụ đề .srt (+ đốt cứng) → thumbnail → (ZIP)
"""

from __future__ import annotations

import os
import re
import time
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import download
import splitter
import subtitles
import thumbnail
from utils import APP_DIR, AutoClipError, check_ffmpeg, ensure_free_space, fmt_time, probe, safe_filename

Log = Callable[[str], None]
Progress = Callable[[float, str], None]

DEFAULT_OUTPUT = APP_DIR / "output"


@dataclass
class Options:
    source: str                       # link hoặc đường dẫn file
    mode: str = "parts"               # "parts" | "minutes"
    value: float = 5                  # số phần hoặc số phút/phần
    lang: str = "vi"                  # mã ngôn ngữ hoặc "auto"
    model: str = "small"
    subtitles: bool = True            # tạo phụ đề (.srt)
    burn: bool = False                # đốt phụ đề cứng vào video
    font_size: int = 16
    sub_position: str = "bottom"      # bottom | middle | top
    vertical: bool = False
    vertical_style: str = "blur"      # blur | crop
    title: str = ""                   # tiêu đề cho thumbnail (trống = lấy từ video)
    cookies: str | None = None
    output_dir: str = str(DEFAULT_OUTPUT)
    snap_silence: bool = True
    thumbnails: bool = True
    make_zip: bool = False


@dataclass
class Result:
    folder: Path
    title: str
    videos: list[Path] = field(default_factory=list)
    srts: list[Path] = field(default_factory=list)
    thumbs: list[Path] = field(default_factory=list)
    zip_path: Path | None = None


def _unique_dir(base: Path) -> Path:
    if not base.exists():
        return base
    i = 2
    while (base.parent / f"{base.name} ({i})").exists():
        i += 1
    return base.parent / f"{base.name} ({i})"


def make_zip(folder: Path) -> Path:
    zip_path = folder.parent / f"{folder.name}.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_STORED) as z:
        for f in sorted(folder.iterdir()):
            if f.is_file():
                z.write(f, arcname=f"{folder.name}/{f.name}")
    return zip_path


def run(opts: Options, log: Log = print, progress: Progress | None = None) -> Result:
    t0 = time.time()

    def prog(frac: float, msg: str = ""):
        if progress:
            progress(max(0.0, min(1.0, frac)), msg)

    # ------------------------------------------------------------ 0. Kiểm tra
    check_ffmpeg()
    if not opts.source or not str(opts.source).strip():
        raise AutoClipError("Chưa nhập link video hoặc chọn file video.")
    if opts.mode == "parts" and (int(opts.value) != opts.value or opts.value < 1):
        raise AutoClipError("Số phần phải là số nguyên >= 1.")
    if opts.mode == "minutes" and opts.value <= 0:
        raise AutoClipError("Số phút mỗi phần phải lớn hơn 0.")
    out_root = Path(opts.output_dir).expanduser()
    out_root.mkdir(parents=True, exist_ok=True)
    ensure_free_space(out_root, 300_000_000)

    # ------------------------------------------------------------ 1. Tải / lấy video
    src = str(opts.source).strip().strip('"')
    if not download.is_url(src) and not os.path.exists(src):
        if re.match(r"^[a-z][a-z0-9+.-]*://", src, re.I):
            raise AutoClipError(f"Link không hợp lệ (chỉ hỗ trợ http:// hoặc https://):\n{src}")
        if re.match(r"^(www\.)?[\w-]+(\.[\w-]+)+/\S*$", src):  # dán thiếu https://
            src = "https://" + src
    if download.is_url(src):
        log("[1/5] TẢI VIDEO: " + src)
        prog(0.01, "Đang tải video")
        video, orig_title = download.download_video(
            src, out_root / "_downloads", opts.cookies, log=log,
            progress=lambda f: prog(0.02 + 0.18 * f, "Đang tải video"))
    else:
        log("[1/5] DÙNG FILE CÓ SẴN: " + src)
        video, orig_title = download.prepare_local(src)
    info = probe(video)
    title = (opts.title or "").strip() or orig_title
    log(f"   Tiêu đề: {title}")
    log(f"   Thời lượng: {fmt_time(info['duration'])} | {info['width']}x{info['height']} | "
        f"âm thanh: {'có' if info['has_audio'] else 'KHÔNG'}")
    ensure_free_space(out_root, int(video.stat().st_size * 2.5) + 200_000_000)
    prog(0.2, "Đã có video")

    name = safe_filename(title)
    folder = _unique_dir(out_root / name)
    folder.mkdir(parents=True)
    result = Result(folder=folder, title=title)
    duration = info["duration"]

    # ------------------------------------------------------------ 2. Nhận dạng giọng nói
    cues: list[subtitles.Cue] = []
    want_subs = opts.subtitles or opts.burn
    if want_subs and not info["has_audio"]:
        log("[2/5] ⚠ Video KHÔNG CÓ TIẾNG (không có luồng âm thanh) → bỏ qua phụ đề.")
    elif want_subs:
        log(f"[2/5] NHẬN DẠNG GIỌNG NÓI (faster-whisper, ngôn ngữ: {opts.lang}) – chạy 1 lần cho cả video")
        prog(0.21, "Đang nhận dạng giọng nói")
        words = subtitles.transcribe(video, opts.lang, opts.model, log=log,
                                     progress=lambda f: prog(0.21 + 0.39 * f, "Đang nhận dạng giọng nói"))
        max_chars = 28 if opts.vertical else 42
        cues = subtitles.build_cues(words, max_chars=max_chars)
        if not cues:
            log("   ⚠ Không phát hiện được lời nói nào trong video (video im lặng hoặc chỉ có nhạc) → không có phụ đề.")
        else:
            log(f"   Nhận dạng xong: {len(cues)} câu phụ đề.")
    else:
        log("[2/5] Bỏ qua phụ đề (đã tắt).")
    prog(0.6, "Đang tính điểm cắt")

    # ------------------------------------------------------------ 3. Tính điểm cắt
    log("[3/5] TÍNH ĐIỂM CẮT")
    points = splitter.nominal_cut_points(duration, opts.mode, opts.value)
    if points and opts.snap_silence and info["has_audio"]:
        silences = splitter.detect_silences(video)
        snapped = splitter.snap_points(points, silences, duration)
        for (new, shift), old in zip(snapped, points):
            note = f"dời {shift:+.1f}s về chỗ im lặng" if abs(shift) > 0.05 else "giữ nguyên"
            log(f"   Điểm cắt {old:.1f}s → {new:.1f}s ({note})")
        points = [p for p, _ in snapped]
    segments = splitter.make_segments(points, duration)
    total = len(segments)
    for i, (s, e) in enumerate(segments, 1):
        log(f"   Phần {i:02d}: {fmt_time(s)} → {fmt_time(e)} (dài {e - s:.1f}s)")

    # ------------------------------------------------------------ 4-5. Cắt, phụ đề, thumbnail
    width = max(2, len(str(total)))
    for i, (s, e) in enumerate(segments, 1):
        base = f"{name} - Phan {i:0{width}d}"
        frac0 = 0.6 + 0.37 * (i - 1) / total
        step = 0.37 / total
        srt_path = None
        if cues:
            part_cues = subtitles.slice_cues(cues, s, e)
            srt_path = subtitles.write_srt(part_cues, folder / f"{base}.srt")
            result.srts.append(srt_path)
        log(f"[4/5] CẮT PHẦN {i}/{total}{' + ĐỐT PHỤ ĐỀ' if (opts.burn and srt_path) else ''}"
            f"{' + KHUNG DỌC 9:16' if opts.vertical else ''} → {base}.mp4")
        prog(frac0, f"Đang cắt phần {i}/{total}")
        out_mp4 = splitter.cut_segment(
            video, s, e, folder / f"{base}.mp4", has_audio=info["has_audio"],
            burn_srt=srt_path if opts.burn else None, font_size=opts.font_size,
            sub_position=opts.sub_position, vertical=opts.vertical, vertical_style=opts.vertical_style)
        result.videos.append(out_mp4)
        if opts.thumbnails:
            log(f"[5/5] THUMBNAIL PHẦN {i}/{total} → {base}.jpg")
            prog(frac0 + step * 0.8, f"Đang tạo thumbnail {i}/{total}")
            result.thumbs.append(thumbnail.make_thumbnail(
                video, s, e, i, total, title, folder / f"{base}.jpg", opts.vertical, opts.vertical_style))

    if opts.make_zip:
        log("Đang nén ZIP...")
        prog(0.98, "Đang nén ZIP")
        result.zip_path = make_zip(folder)
    prog(1.0, "Hoàn tất")
    log(f"✅ HOÀN TẤT {total} phần trong {fmt_time(time.time() - t0)}. Thư mục kết quả:\n   {folder}")
    return result
