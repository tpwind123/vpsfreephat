"""Tải video từ mạng xã hội bằng yt-dlp (tối đa 1080p, mp4)."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Callable

from utils import AutoClipError

Log = Callable[[str], None]

FORMAT = (
    "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/"
    "bv*[height<=1080]+ba/"
    "b[height<=1080][ext=mp4]/"
    "b[height<=1080]/"
    "bv*+ba/b"
)

VIDEO_EXTS = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".flv", ".m4v", ".wmv", ".ts", ".mpg", ".mpeg", ".3gp"}


def is_url(text: str) -> bool:
    return bool(re.match(r"^https?://", (text or "").strip(), re.I))


def _friendly_error(msg: str, url: str) -> AutoClipError:
    msg = re.sub(r"\x1b\[[0-9;]*m", "", msg)                  # bỏ mã màu
    msg = re.split(r";\s*please report this issue", msg, flags=re.I)[0].strip()
    low = msg.lower()

    def has(*keys):
        return any(re.search(k, low) for k in keys)

    if has(r"no space left", r"errno 28"):
        return AutoClipError("Ổ đĩa đã hết dung lượng khi tải video!")
    if has(r"\bprivate\b", r"riêng tư"):
        return AutoClipError("Video này ở chế độ RIÊNG TƯ. Nếu bạn có quyền xem, hãy xuất file cookies.txt "
                             "từ trình duyệt đang đăng nhập và chọn ở ô 'File cookies'.")
    if has(r"sign in", r"log in", r"\blogin\b", r"use --cookies", r"cookies? (are|is) (needed|required)",
           r"confirm your age", r"age[- ]restricted", r"inappropriate", r"members[- ]only",
           r"requires authentication", r"registered users", r"not a bot"):
        return AutoClipError("Video này yêu cầu ĐĂNG NHẬP (hoặc giới hạn độ tuổi). Hãy dùng file cookies.txt "
                             "xuất từ trình duyệt đã đăng nhập (xem README, mục Cookies).")
    if has(r"unable to connect to proxy", r"timed out", r"getaddrinfo", r"name or service not known",
           r"nodename nor servname", r"failed to resolve", r"connection (refused|reset|aborted)",
           r"network is unreachable", r"temporary failure in name resolution", r"ssl"):
        return AutoClipError("Không kết nối được tới trang video. Kiểm tra mạng Internet rồi thử lại.\n"
                             "Chi tiết: " + msg[-300:])
    if has(r"unsupported url", r"is not a valid url", r"no video formats", r"no video could be found"):
        return AutoClipError(f"Link không hợp lệ hoặc trang web không được hỗ trợ:\n{url}")
    if has(r"\b404\b", r"not found", r"unavailable", r"has been removed", r"does not exist", r"deleted"):
        return AutoClipError("Video không tồn tại, đã bị xoá hoặc không khả dụng ở khu vực của bạn.\n"
                             "Chi tiết: " + msg[-300:])
    return AutoClipError("Tải video thất bại:\n" + msg[-500:])


class _SilentLogger:
    """yt-dlp tự in 'ERROR: ...' ra màn hình; ta tự hiển thị lỗi thân thiện nên chặn lại."""
    def debug(self, msg): pass
    def info(self, msg): pass
    def warning(self, msg): pass
    def error(self, msg): pass


def _base_opts(cookies: str | None) -> dict:
    opts = {"quiet": True, "no_warnings": True, "noplaylist": True, "noprogress": True,
            "logger": _SilentLogger()}
    if cookies:
        if not os.path.isfile(cookies):
            raise AutoClipError(f"Không tìm thấy file cookies: {cookies}")
        opts["cookiefile"] = cookies
    return opts


def fetch_title(url: str, cookies: str | None = None) -> str:
    """Chỉ lấy tiêu đề video (không tải)."""
    import yt_dlp
    try:
        with yt_dlp.YoutubeDL(_base_opts(cookies)) as ydl:
            info = ydl.extract_info(url.strip(), download=False)
    except yt_dlp.utils.DownloadError as e:  # type: ignore[attr-defined]
        raise _friendly_error(str(e), url)
    if info.get("_type") == "playlist" and info.get("entries"):
        info = next(iter(info["entries"]))
    return (info.get("title") or "video").strip()


def download_video(url: str, out_dir: str | os.PathLike, cookies: str | None = None,
                   log: Log = print, progress: Callable[[float], None] | None = None) -> tuple[Path, str]:
    """Tải video về out_dir. Trả về (đường dẫn file, tiêu đề gốc)."""
    import yt_dlp

    url = url.strip()
    if not is_url(url):
        raise AutoClipError(f"Link không hợp lệ (phải bắt đầu bằng http:// hoặc https://):\n{url}")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    last_pct = [-10.0]

    def hook(d):
        if d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            done = d.get("downloaded_bytes") or 0
            if total:
                pct = 100.0 * done / total
                if progress:
                    progress(pct / 100.0)
                if pct - last_pct[0] >= 10:
                    last_pct[0] = pct
                    log(f"   ... đã tải {pct:.0f}% ({done / 1e6:.1f}/{total / 1e6:.1f} MB)")
        elif d.get("status") == "finished":
            log("   ... tải xong một luồng, đang ghép/xử lý")

    opts = _base_opts(cookies)
    opts.update({
        "format": FORMAT,
        "format_sort": ["res:1080", "ext:mp4:m4a"],
        "merge_output_format": "mp4",
        "outtmpl": str(out_dir / "%(extractor)s_%(id)s.%(ext)s"),
        "restrictfilenames": True,
        "progress_hooks": [hook],
        "postprocessors": [{"key": "FFmpegVideoRemuxer", "preferedformat": "mp4"}],
        "retries": 5,
        "fragment_retries": 5,
    })
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
            if info.get("_type") == "playlist" and info.get("entries"):
                info = next(iter(info["entries"]))
            title = (info.get("title") or "video").strip()
            path = Path(ydl.prepare_filename(info)).with_suffix(".mp4")
    except yt_dlp.utils.DownloadError as e:  # type: ignore[attr-defined]
        raise _friendly_error(str(e), url)
    except OSError as e:
        if getattr(e, "errno", None) == 28:
            raise AutoClipError("Ổ đĩa đã hết dung lượng khi tải video!")
        raise
    if not path.exists():
        cands = sorted(out_dir.glob(f"{info.get('extractor', '*')}_{info.get('id', '*')}.*"))
        cands = [c for c in cands if c.suffix.lower() in VIDEO_EXTS]
        if not cands:
            raise AutoClipError("Tải xong nhưng không tìm thấy file video. Hãy thử lại.")
        path = cands[0]
    return path, title


def prepare_local(path: str) -> tuple[Path, str]:
    """Kiểm tra file video trên máy, trả về (đường dẫn, tiêu đề lấy từ tên file)."""
    p = Path(str(path).strip().strip('"'))
    if not p.is_file():
        raise AutoClipError(f"Không tìm thấy file video: {p}")
    if p.suffix.lower() not in VIDEO_EXTS:
        raise AutoClipError(f"Định dạng file không được hỗ trợ: {p.suffix}")
    return p, p.stem
