"""Tiện ích dùng chung cho AutoClip: kiểm tra ffmpeg, chạy lệnh, đọc thông tin video,
tạo tên file an toàn và các lỗi thân thiện với người dùng."""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
FONTS_DIR = APP_DIR / "fonts"
FONT_BOLD = FONTS_DIR / "BeVietnamPro-Bold.ttf"
FONT_EXTRABOLD = FONTS_DIR / "BeVietnamPro-ExtraBold.ttf"
FONT_FAMILY = "Be Vietnam Pro"  # tên họ font dùng cho bộ lọc subtitles của ffmpeg

# Ẩn cửa sổ console khi gọi ffmpeg trên Windows
_CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


class AutoClipError(Exception):
    """Lỗi có thông báo rõ ràng, hiển thị trực tiếp cho người dùng."""


FFMPEG_HELP = """Không tìm thấy ffmpeg/ffprobe trên máy. AutoClip cần ffmpeg để cắt video.

Cách cài trên WINDOWS (chọn 1 trong 2):
  Cách 1 (nhanh nhất): mở PowerShell rồi chạy:
      winget install --id Gyan.FFmpeg -e
    Sau đó ĐÓNG và MỞ LẠI cửa sổ dòng lệnh / chạy lại run.bat.
  Cách 2 (thủ công):
    1. Vào https://www.gyan.dev/ffmpeg/builds/ tải "ffmpeg-release-essentials.zip".
    2. Giải nén ra, ví dụ C:\\ffmpeg (bên trong có thư mục C:\\ffmpeg\\bin).
    3. Nhấn phím Windows, gõ "environment variables" -> "Edit the system environment variables"
       -> Environment Variables -> chọn "Path" -> Edit -> New -> nhập C:\\ffmpeg\\bin -> OK.
    4. Mở lại cửa sổ dòng lệnh, gõ: ffmpeg -version để kiểm tra.

Cách cài trên macOS:
  1. Cài Homebrew (nếu chưa có) theo hướng dẫn tại https://brew.sh
  2. Mở Terminal, chạy:  brew install ffmpeg
  3. Kiểm tra:  ffmpeg -version
"""


def check_ffmpeg() -> None:
    """Báo lỗi kèm hướng dẫn cài đặt nếu thiếu ffmpeg hoặc ffprobe."""
    missing = [b for b in ("ffmpeg", "ffprobe") if shutil.which(b) is None]
    if missing:
        raise AutoClipError(FFMPEG_HELP)


def _decode(b: bytes) -> str:
    return b.decode("utf-8", errors="replace") if b else ""


def run_cmd(cmd: list[str], cwd: str | os.PathLike | None = None, what: str = "ffmpeg") -> str:
    """Chạy lệnh, trả về stderr (ffmpeg ghi log vào stderr). Báo lỗi dễ hiểu nếu thất bại."""
    try:
        proc = subprocess.run(
            [str(c) for c in cmd],
            cwd=str(cwd) if cwd else None,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            stdin=subprocess.DEVNULL,
            creationflags=_CREATE_NO_WINDOW,
        )
    except FileNotFoundError:
        raise AutoClipError(FFMPEG_HELP)
    out, err = _decode(proc.stdout), _decode(proc.stderr)
    if proc.returncode != 0:
        if "No space left on device" in err or "There is not enough space" in err:
            raise AutoClipError("Ổ đĩa đã hết dung lượng! Hãy xoá bớt file hoặc chọn thư mục kết quả ở ổ khác.")
        tail = "\n".join(err.strip().splitlines()[-12:])
        raise AutoClipError(f"{what} gặp lỗi (mã {proc.returncode}):\n{tail}")
    return out + err


def probe(path: str | os.PathLike) -> dict:
    """Đọc thời lượng, kích thước, có âm thanh hay không."""
    cmd = ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)]
    try:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              stdin=subprocess.DEVNULL, creationflags=_CREATE_NO_WINDOW)
    except FileNotFoundError:
        raise AutoClipError(FFMPEG_HELP)
    if proc.returncode != 0:
        raise AutoClipError(f"Không đọc được file video (file hỏng hoặc không phải video):\n{path}")
    data = json.loads(_decode(proc.stdout) or "{}")
    streams = data.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"
              and not s.get("disposition", {}).get("attached_pic")), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if v is None:
        raise AutoClipError("File này không có hình ảnh video.")
    duration = float(data.get("format", {}).get("duration") or v.get("duration") or 0)
    if duration <= 0:
        raise AutoClipError("Không xác định được thời lượng video.")
    width, height = int(v.get("width", 0)), int(v.get("height", 0))
    # Video quay dọc trên điện thoại có thể có thông tin xoay
    rotation = 0
    for sd in v.get("side_data_list", []) or []:
        if "rotation" in sd:
            rotation = int(float(sd["rotation"]))
    if abs(rotation) in (90, 270):
        width, height = height, width
    return {"duration": duration, "width": width, "height": height, "has_audio": a is not None}


def strip_accents(text: str) -> str:
    text = text.replace("đ", "d").replace("Đ", "D")
    text = unicodedata.normalize("NFKD", text)
    return "".join(c for c in text if not unicodedata.combining(c))


def safe_filename(name: str, max_len: int = 80) -> str:
    """Tên file chỉ gồm ký tự an toàn: chữ không dấu, số, khoảng trắng, - _ ( ) ."""
    name = strip_accents(name or "")
    name = re.sub(r"[^A-Za-z0-9 _\-().]+", " ", name)
    name = re.sub(r"\s+", " ", name).strip(" .-_")
    name = name[:max_len].rstrip(" .-_")
    return name or "video"


def ensure_free_space(folder: str | os.PathLike, needed_bytes: int) -> None:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(folder).free
    if free < needed_bytes:
        raise AutoClipError(
            f"Ổ đĩa sắp hết dung lượng: còn {free / 1e9:.1f} GB, cần khoảng {needed_bytes / 1e9:.1f} GB.\n"
            "Hãy xoá bớt file hoặc chọn thư mục kết quả ở ổ khác.")


def fmt_time(sec: float) -> str:
    sec = max(0, int(round(sec)))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def open_folder(path: str | os.PathLike) -> None:
    """Mở thư mục bằng trình quản lý file của hệ điều hành."""
    path = str(path)
    if os.name == "nt":
        os.startfile(path)  # type: ignore[attr-defined]
    elif platform.system() == "Darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


def configure_console_utf8() -> None:
    """Để in tiếng Việt ra console Windows không bị lỗi."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except Exception:
            pass
