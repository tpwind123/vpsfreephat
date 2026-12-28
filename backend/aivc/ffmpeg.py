"""Bọc FFmpeg/FFprobe: tìm binary, đọc thông tin, chạy có tiến độ và hủy được."""

from __future__ import annotations

import functools
import json
import os
import shutil
import subprocess
import sys
import threading
from collections import deque
from collections.abc import Callable, Iterator
from pathlib import Path

import numpy as np

from .errors import AppError
from .util import NO_WINDOW


@functools.cache
def binary(name: str) -> str:
    exe = f"{name}.exe" if sys.platform == "win32" else name
    candidates = []
    if d := os.environ.get("AIVC_FFMPEG_DIR"):
        candidates.append(Path(d) / exe)
    base = Path(sys.executable).resolve().parent
    candidates += [base / "ffmpeg" / exe, base.parent / "ffmpeg" / exe]
    for c in candidates:
        if c.is_file():
            return str(c)
    if found := shutil.which(name):
        return found
    raise AppError(
        f"Không tìm thấy {name}.", code="ffmpeg_missing", hint="Cài lại ứng dụng hoặc đặt biến AIVC_FFMPEG_DIR."
    )


def probe(path: Path) -> dict:
    cmd = [binary("ffprobe"), "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)]
    r = subprocess.run(cmd, capture_output=True, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL, timeout=120)
    try:
        data = json.loads(r.stdout or b"{}")
    except ValueError:
        data = {}
    if r.returncode != 0 or not data.get("streams"):
        raise AppError(
            "Không đọc được tệp video. Tệp có thể bị hỏng hoặc không phải video.",
            code="invalid_video",
            hint=r.stderr.decode("utf-8", "replace")[-300:],
        )
    return data


def _ratio(v: str | None) -> float:
    try:
        a, b = (v or "0/1").split("/")
        return float(a) / float(b) if float(b) else 0.0
    except ValueError:
        return 0.0


def media_info(path: Path) -> dict:
    d = probe(path)
    streams = d["streams"]
    v = next(
        (s for s in streams if s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic")), None
    )
    a = next((s for s in streams if s["codec_type"] == "audio"), None)
    fmt = d.get("format", {})
    info: dict = {
        "format": fmt.get("format_name", ""),
        "duration": float(fmt.get("duration") or 0),
        "size": int(fmt.get("size") or 0),
        "bitrate": int(fmt.get("bit_rate") or 0),
        "video": None,
        "audio": None,
    }
    if v:
        w, h = int(v.get("width", 0)), int(v.get("height", 0))
        rot = 0
        for sd in v.get("side_data_list", []):
            rot = int(sd.get("rotation", rot) or 0)
        if abs(rot) % 180 == 90:
            w, h = h, w
        info["video"] = {
            "codec": v.get("codec_name"),
            "width": w,
            "height": h,
            "fps": round(_ratio(v.get("avg_frame_rate")) or _ratio(v.get("r_frame_rate")), 3),
            "pix_fmt": v.get("pix_fmt"),
            "rotation": rot,
        }
        info["duration"] = info["duration"] or float(v.get("duration") or 0)
    if a:
        info["audio"] = {
            "codec": a.get("codec_name"),
            "sample_rate": int(a.get("sample_rate") or 0),
            "channels": a.get("channels"),
        }
    info["web_playable"] = bool(
        v
        and v.get("codec_name") == "h264"
        and v.get("pix_fmt") in ("yuv420p", "yuvj420p")
        and (not a or a.get("codec_name") in ("aac", "mp3"))
        and "mp4" in fmt.get("format_name", "")
    )
    return info


class Proc:
    """Một tiến trình FFmpeg đang chạy; `ctl` cho phép hủy và tạm dừng."""

    def __init__(self, args: list[str], ctl=None, cwd: Path | None = None, stdout=subprocess.PIPE):
        cmd = [binary("ffmpeg"), "-hide_banner", "-nostdin", "-loglevel", "error", "-y", *args]
        self.p = subprocess.Popen(
            cmd, stdout=stdout, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, cwd=cwd, creationflags=NO_WINDOW
        )
        self.ctl = ctl
        self.err: deque[bytes] = deque(maxlen=60)
        self._t = threading.Thread(target=self._drain, daemon=True)
        self._t.start()
        if ctl:
            ctl.attach(self.p)

    def _drain(self) -> None:
        assert self.p.stderr
        for line in self.p.stderr:
            self.err.append(line)

    def finish(self, check: bool = True) -> None:
        code = self.p.wait()
        self._t.join(timeout=5)
        if self.ctl:
            self.ctl.detach(self.p)
            self.ctl.checkpoint()
        if check and code != 0:
            raise ffmpeg_error(b"".join(self.err).decode("utf-8", "replace"), code)

    def kill(self) -> None:
        if self.p.poll() is None:
            self.p.kill()
        self.p.wait()
        if self.ctl:
            self.ctl.detach(self.p)


def ffmpeg_error(log: str, code: int) -> AppError:
    low = log.lower()
    if "no space left" in low or "not enough space" in low:
        return AppError("Ổ đĩa đã đầy.", code="disk_full", hint="Giải phóng dung lượng rồi bấm Thử lại.")
    if "cannot allocate memory" in low or "out of memory" in low:
        return AppError("Không đủ bộ nhớ khi xử lý video.", code="out_of_memory", hint=log[-300:])
    if "permission denied" in low:
        return AppError("Không có quyền ghi vào thư mục đích.", code="permission", hint=log[-300:])
    return AppError(f"FFmpeg báo lỗi (mã {code}).", code="ffmpeg_failed", hint=log[-600:])


def run(
    args: list[str], *, ctl=None, duration: float = 0, on_progress: Callable[[float], None] | None = None, cwd=None
) -> None:
    proc = Proc(["-progress", "pipe:1", "-nostats", *args], ctl, cwd)
    try:
        assert proc.p.stdout
        for raw in proc.p.stdout:
            line = raw.decode("utf-8", "replace").strip()
            if line.startswith("out_time_us=") and duration and on_progress:
                try:
                    on_progress(min(1.0, int(line[12:]) / 1e6 / duration))
                except ValueError:
                    pass
            if ctl:
                ctl.checkpoint()
        proc.finish()
    except BaseException:
        proc.kill()
        raise


def iter_raw_frames(args: list[str], width: int, height: int, *, ctl=None) -> Iterator[np.ndarray]:
    """Đọc khung BGR qua pipe: chỉ giữ đúng một khung trong RAM."""
    proc = Proc([*args, "-f", "rawvideo", "-pix_fmt", "bgr24", "pipe:1"], ctl)
    size = width * height * 3
    done = False
    try:
        assert proc.p.stdout
        while True:
            buf = proc.p.stdout.read(size)
            if len(buf) < size:
                break
            yield np.frombuffer(buf, np.uint8).reshape(height, width, 3)
            if ctl:
                ctl.checkpoint()
        done = True
        proc.finish()
    finally:
        if not done:
            proc.kill()


def fit_even(w: int, h: int, max_w: int) -> tuple[int, int]:
    if w > max_w:
        h, w = round(h * max_w / w), max_w
    return max(2, w - w % 2), max(2, h - h % 2)


@functools.cache
def nvenc_available() -> bool:
    """FFmpeg liệt kê h264_nvenc cả khi không có GPU, nên phải mã hóa thử."""
    try:
        r = subprocess.run(
            [binary("ffmpeg"), "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "color=black:s=256x256:d=0.2",
             "-c:v", "h264_nvenc", "-f", "null", "-"],
            capture_output=True, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL, timeout=20,
        )  # fmt: skip
        return r.returncode == 0
    except (OSError, subprocess.TimeoutExpired, AppError):
        return False
