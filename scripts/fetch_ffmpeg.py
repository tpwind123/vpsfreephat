"""Tải FFmpeg cho Windows vào thư mục tài nguyên của ứng dụng, có đối chiếu SHA-256."""

import hashlib
import io
import sys
import urllib.request
import zipfile
from pathlib import Path

URL = "https://github.com/GyanD/codexffmpeg/releases/download/7.1.1/ffmpeg-7.1.1-essentials_build.zip"
SHA = "04861d3339c5ebe38b56c19a15cf2c0cc97f5de4fa8910e4d47e5e6404e4a2d4"
OUT = Path(__file__).resolve().parents[1] / "desktop/src-tauri/resources/ffmpeg"


def main() -> int:
    if (OUT / "ffmpeg.exe").exists() and (OUT / "ffprobe.exe").exists():
        print("Đã có FFmpeg.")
        return 0
    data = urllib.request.urlopen(URL, timeout=120).read()
    if hashlib.sha256(data).hexdigest() != SHA:
        print("SHA-256 không khớp, dừng lại.")
        return 1
    OUT.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for n in z.namelist():
            name = Path(n).name
            if name in ("ffmpeg.exe", "ffprobe.exe") or name == "LICENSE":
                (OUT / ("LICENSE-ffmpeg.txt" if name == "LICENSE" else name)).write_bytes(z.read(n))
    print("Xong:", sorted(f.name for f in OUT.iterdir()))
    return 0


if __name__ == "__main__":
    if sys.stdout:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
