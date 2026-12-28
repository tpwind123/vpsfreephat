"""Tích hợp Ollama tùy chọn. Chỉ gọi máy cục bộ; lỗi hay thiếu Ollama không ảnh hưởng pipeline."""

from __future__ import annotations

import ipaddress
import json
from urllib.parse import urlparse

import httpx

from ..config import Settings
from ..errors import AppError


def check_url(url: str) -> str:
    u = urlparse(url)
    host = u.hostname or ""
    try:
        local = host == "localhost" or ipaddress.ip_address(host).is_loopback
    except ValueError:
        local = False
    if u.scheme != "http" or not local:
        raise AppError("Ollama phải chạy trên chính máy này (localhost).", code="bad_ollama_url")
    return url.rstrip("/")


def status(settings: Settings) -> dict:
    try:
        r = httpx.get(check_url(settings.ollama_url) + "/api/tags", timeout=2, trust_env=False)
        return {"running": True, "models": [m["name"] for m in r.json().get("models", [])]}
    except (httpx.HTTPError, ValueError, KeyError, AppError):
        return {"running": False, "models": []}


PROMPT = """Dưới đây là lời nói trong một buổi livestream bán hàng. Liệt kê tên các sản phẩm đang được BÁN
(không liệt kê đồ vật chỉ nhắc thoáng qua). Chỉ dùng tên xuất hiện nguyên văn trong đoạn.
Trả về JSON dạng {"products": ["..."]}.

ĐOẠN:
"""


def extract_products(settings: Settings, windows: list[str], checkpoint) -> list[str]:
    base = check_url(settings.ollama_url)
    names: list[str] = []
    with httpx.Client(timeout=180, trust_env=False) as c:
        for w in windows:
            checkpoint()
            r = c.post(
                base + "/api/generate",
                json={"model": settings.ollama_model, "prompt": PROMPT + w, "format": "json", "stream": False,
                      "options": {"temperature": 0}},
            )  # fmt: skip
            r.raise_for_status()
            try:
                items = json.loads(r.json()["response"]).get("products", [])
            except (ValueError, KeyError, AttributeError):
                continue
            names += [x.strip() for x in items if isinstance(x, str) and 2 <= len(x.strip()) <= 80]
    return list(dict.fromkeys(names))
