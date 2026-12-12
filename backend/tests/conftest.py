"""Test setup: isolated data folder, no background workers.

Jobs are executed synchronously in tests with ``execute_job`` so results are
deterministic.
"""

from __future__ import annotations

import io
import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_TMP = Path(tempfile.mkdtemp(prefix="aavs_test_"))
os.environ["AAVS_DATA_DIR"] = str(_TMP / "data")
os.environ["AAVS_DISABLE_WORKERS"] = "1"
os.environ["AAVS_FRONTEND_DIST"] = str(_TMP / "no_frontend")


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:
        yield c
    shutil.rmtree(_TMP, ignore_errors=True)


def make_image_bytes(w: int = 600, h: int = 800, color=(180, 120, 90), fmt: str = "JPEG") -> bytes:
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (w, h), color)
    d = ImageDraw.Draw(img)
    d.ellipse([w * 0.35, h * 0.1, w * 0.65, h * 0.35], fill=(230, 200, 170))
    d.rectangle([w * 0.3, h * 0.38, w * 0.7, h * 0.8], fill=(40, 90, 170))
    buf = io.BytesIO()
    img.save(buf, fmt)
    return buf.getvalue()


@pytest.fixture
def image_bytes():
    return make_image_bytes
