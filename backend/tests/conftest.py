import subprocess

import pytest

from aivc import config, db


@pytest.fixture()
def home(tmp_path, monkeypatch):
    # Thư mục có dấu và khoảng trắng: tình huống thường gặp nhất trên máy Windows tiếng Việt.
    h = tmp_path / "Dữ liệu 100% của tôi"
    monkeypatch.setenv("AIVC_HOME", str(h))
    db.dispose()
    p = config.reset_paths(h)
    db.migrate()
    yield p
    db.dispose()


@pytest.fixture(scope="session")
def video(tmp_path_factory):
    """Video 24 giây, ngang, có tiếng, đổi cảnh ở giây 12."""
    f = tmp_path_factory.mktemp("vid") / "bán hàng thử.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=640x360:r=25:d=12", "-f", "lavfi", "-i",
         "color=c=teal:s=640x360:r=25:d=12", "-f", "lavfi", "-i", "sine=440:d=24", "-filter_complex", "[0:v][1:v]concat=n=2:v=1[v]",
         "-map", "[v]", "-map", "2:a", "-c:v", "libx264", "-preset", "ultrafast", "-g", "50", "-pix_fmt", "yuv420p", "-c:a", "aac", str(f)],
        check=True,
    )  # fmt: skip
    return f
