"""Model file downloader (only after explicit user confirmation).

Rules enforced here:
- Only catalog entries, only URLs on ALLOWED_DOWNLOAD_HOSTS (official sources).
- Free disk space is checked before starting.
- Files are written to ``<name>.part`` and renamed when complete; downloads resume.
- When Hugging Face publishes a SHA-256 for the file (X-Linked-Etag header of
  LFS files) the download is verified against it.
"""

from __future__ import annotations

import hashlib
import logging
import re
import shutil
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

from app.db.database import session_scope
from app.services import model_catalog
from app.services.jobs import JobCancelled, JobContext, UserFacingError, job_handler

log = logging.getLogger(__name__)
SHA_RE = re.compile(r'^"?([0-9a-f]{64})"?$')


def _expected_sha256(client: httpx.Client, url: str) -> str | None:
    try:
        r = client.head(url, follow_redirects=False)
    except httpx.HTTPError:
        return None
    m = SHA_RE.match(r.headers.get("x-linked-etag", "").strip())
    return m.group(1) if m else None


def download_file(url: str, dest: Path, ctx: JobContext, base_pct: float, span_pct: float, label: str) -> None:
    host = urlparse(url).hostname or ""
    if host not in model_catalog.ALLOWED_DOWNLOAD_HOSTS:
        raise UserFacingError(f"Nguồn tải không được phép: {host}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    with httpx.Client(timeout=httpx.Timeout(60.0, read=300.0), follow_redirects=True) as client:
        expected = _expected_sha256(client, url)
        start = part.stat().st_size if part.exists() else 0
        headers = {"Range": f"bytes={start}-"} if start else {}
        with client.stream("GET", url, headers=headers) as r:
            if r.status_code == 416:  # already complete
                pass
            elif r.status_code not in (200, 206):
                raise UserFacingError(f"Tải {label} thất bại: HTTP {r.status_code}")
            else:
                if r.status_code == 200:
                    start = 0
                total = int(r.headers.get("content-length", 0)) + start
                done = start
                with part.open("ab" if start else "wb") as fh:
                    for chunk in r.iter_bytes(1024 * 1024):
                        fh.write(chunk)
                        done += len(chunk)
                        if total:
                            ctx.progress(base_pct + span_pct * done / total,
                                         f"Đang tải {label}: {done / 1024**3:.2f}/{total / 1024**3:.2f} GB")
                        if ctx.is_cancelled():
                            raise JobCancelled()
    if expected:
        ctx.progress(base_pct + span_pct, f"Đang kiểm tra SHA-256 của {label}", force=True)
        h = hashlib.sha256()
        with part.open("rb") as fh:
            for chunk in iter(lambda: fh.read(4 * 1024 * 1024), b""):
                h.update(chunk)
        if h.hexdigest() != expected:
            part.unlink(missing_ok=True)
            raise UserFacingError(f"File {label} bị lỗi (sai SHA-256). Hãy tải lại.")
    part.replace(dest)


def plan_download(entry: dict[str, Any], models_dir: Path) -> dict[str, Any]:
    files = []
    for f in entry.get("files", []):
        target = models_dir / f["dest"] / f["name"]
        files.append({**f, "target": str(target), "exists": target.exists()})
    need_gb = sum(f["size_gb"] for f in files if not f["exists"])
    free_gb = shutil.disk_usage(models_dir if models_dir.exists() else models_dir.parent).free / 1024**3
    return {"files": files, "need_gb": round(need_gb, 2), "free_gb": round(free_gb, 1),
            "enough_space": free_gb > need_gb * 1.05 + 1}


@job_handler("model.download", resource="cpu")
def download_job(ctx: JobContext) -> dict[str, Any]:
    key = ctx.payload["model_key"]
    entry = model_catalog.get_entry(key)
    if entry is None or not entry.get("files"):
        raise UserFacingError("Model này không tải trực tiếp được từ ứng dụng")
    with session_scope() as db:
        gate = model_catalog.license_gate(db, entry)
        if not gate["allowed"]:
            raise UserFacingError(gate["reason"])
        models_dir = model_catalog.comfyui_models_dir(db)
    if models_dir is None:
        raise UserFacingError("Chưa cấu hình thư mục ComfyUI trong Cài đặt")
    plan = plan_download(entry, models_dir)
    if not plan["enough_space"]:
        raise UserFacingError(f"Không đủ dung lượng: cần {plan['need_gb']} GB, còn {plan['free_gb']} GB")
    todo = [f for f in plan["files"] if not f["exists"]]
    total_gb = sum(f["size_gb"] for f in todo) or 1
    acc = 0.0
    for f in todo:
        span = 100 * f["size_gb"] / total_gb
        download_file(f["url"], Path(f["target"]), ctx, acc, span, f["name"])
        acc += span
    return {"downloaded": [f["name"] for f in todo], "skipped": [f["name"] for f in plan["files"] if f["exists"]]}
