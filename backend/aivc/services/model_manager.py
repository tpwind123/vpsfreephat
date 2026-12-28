"""Quản lý model: danh mục, tải có tiếp tục, kiểm tra checksum, gỡ."""

from __future__ import annotations

import functools
import shutil
import sys
import zipfile
from pathlib import Path

import httpx

from ..config import ASSETS_DIR, DATA_DIR, paths
from ..errors import AppError, MissingModel, NotFound
from ..hardware import CPU_NEED, GB, GPU_NEED
from ..util import fmt_bytes, read_json, sha256_file, write_json


@functools.cache
def registry() -> dict[str, dict]:
    return {m["id"]: m for m in read_json(DATA_DIR / "model_registry.json")}


def get_spec(model_id: str) -> dict:
    if model_id not in registry():
        raise NotFound("Không có model này trong danh mục.")
    return registry()[model_id]


def model_dir(model_id: str) -> Path:
    if get_spec(model_id).get("bundled"):
        return ASSETS_DIR / "models" / model_id
    return paths().models / model_id


def _manifest(model_id: str) -> dict | None:
    f = model_dir(model_id) / "manifest.json"
    try:
        return read_json(f)
    except (OSError, ValueError):
        return None


def is_installed(model_id: str) -> bool:
    d = model_dir(model_id)
    if get_spec(model_id).get("bundled"):
        return d.is_dir()
    m = _manifest(model_id)
    if not m:
        return False
    return all((d / f["name"]).is_file() and (d / f["name"]).stat().st_size == f["size"] for f in m["files"])


def require(model_id: str) -> Path:
    if not is_installed(model_id):
        spec = get_spec(model_id)
        raise MissingModel(
            f"Chưa cài model “{spec['name']}”.",
            hint=f"Vào Quản lý model để tải ({fmt_bytes(total_size(spec))}).",
        )
    return model_dir(model_id)


def total_size(spec: dict) -> int:
    return sum(f["size"] for f in spec["files"])


def installed_whisper() -> list[str]:
    return [k.removeprefix("whisper-") for k in registry() if k.startswith("whisper-") and is_installed(k)]


def compatibility(spec: dict, hw: dict) -> dict:
    if spec.get("platform") and spec["platform"] != sys.platform:
        return {"level": "no", "text": "Chỉ dùng trên Windows."}
    if spec["kind"] == "runtime":
        if not hw["gpus"]:
            return {"level": "no", "text": "Máy không có GPU NVIDIA nên không cần gói này."}
        return {"level": "ok", "text": "Cần cho chế độ GPU."}
    if spec["kind"] != "asr":
        return {"level": "ok", "text": "Chạy tốt trên CPU."}
    name = spec["id"].removeprefix("whisper-")
    ram = hw["ram"]["total"] / GB
    vram = max((g["vram"] for g in hw["gpus"]), default=0) / GB
    if hw["cuda"]["available"] and vram >= GPU_NEED[name]:
        return {"level": "ok", "text": f"Chạy bằng GPU ({vram:.0f} GB VRAM)."}
    if ram < CPU_NEED[name] + 2:
        return {"level": "no", "text": f"Cần thêm RAM (máy có {ram:.0f} GB)."}
    if name in ("medium", "large-v3-turbo", "large-v3"):
        return {"level": "slow", "text": "Chạy được bằng CPU nhưng chậm."}
    return {"level": "ok", "text": "Chạy tốt trên CPU."}


def listing(hw: dict) -> list[dict]:
    out = []
    for mid, spec in registry().items():
        installed = is_installed(mid)
        man = None if spec.get("bundled") else _manifest(mid)
        out.append(
            {
                "id": mid,
                **{k: spec.get(k) for k in ("name", "kind", "engine", "version", "license", "description")},
                "size": total_size(spec),
                "bundled": bool(spec.get("bundled")),
                "installed": installed,
                "installed_version": spec["version"] if spec.get("bundled") else (man or {}).get("version"),
                "update_available": bool(installed and man and man.get("version") != spec["version"]),
                "requires": spec.get("requires", []),
                "path": str(model_dir(mid)),
                "compat": compatibility(spec, hw),
            }
        )
    return out


def _download(url: str, dst: Path, size: int, ctx, base: int, total: int, transport=None) -> None:
    """Tải nối tiếp: đứt mạng hay hủy giữa chừng sẽ tiếp tục từ phần đã có."""
    part = dst.with_name(dst.name + ".part")
    have = part.stat().st_size if part.exists() else 0
    if have > size:
        part.unlink()
        have = 0
    if have < size:
        headers = {"User-Agent": "aivc-model-manager"}
        if have:
            headers["Range"] = f"bytes={have}-"
        with (
            httpx.Client(follow_redirects=True, timeout=httpx.Timeout(30, read=60), transport=transport) as c,
            c.stream("GET", url, headers=headers) as r,
        ):
            if r.status_code == 200 and have:
                have = 0  # máy chủ không hỗ trợ Range
            elif r.status_code not in (200, 206):
                raise AppError(f"Máy chủ trả lỗi HTTP {r.status_code}.", code="download_failed", hint=url)
            with open(part, "ab" if have else "wb") as f:
                for chunk in r.iter_bytes(1 << 20):
                    f.write(chunk)
                    have += len(chunk)
                    ctx.report((base + have) / total * 0.95, message=f"{fmt_bytes(base + have)} / {fmt_bytes(total)}")
                    ctx.checkpoint()
    if part.stat().st_size != size:
        raise AppError("Tải chưa đủ dữ liệu, hãy thử lại để tiếp tục.", code="download_incomplete")
    part.replace(dst)


def install(ctx, model_id: str, transport=None) -> dict:
    spec = get_spec(model_id)
    if spec.get("bundled"):
        raise AppError("Model này đã có sẵn trong ứng dụng.")
    total = total_size(spec)
    dst = model_dir(model_id)
    staging = dst.with_name(f".{model_id}.download")
    staging.mkdir(parents=True, exist_ok=True)
    # Gói nén cần chỗ cho cả tệp tải về lẫn phần giải nén.
    need = int(total * (2.6 if spec.get("extract") else 1.05)) + (200 << 20)
    free = shutil.disk_usage(staging).free
    if free < need:
        raise AppError(
            f"Không đủ dung lượng: cần {fmt_bytes(need)}, còn {fmt_bytes(free)}.",
            code="disk_full",
            hint="Đổi vị trí lưu model sang ổ khác trong Cài đặt.",
        )
    base = 0
    for f in spec["files"]:
        target = staging / f["name"]
        if not (target.exists() and target.stat().st_size == f["size"]):
            try:
                _download(f["url"], target, f["size"], ctx, base, total, transport)
            except httpx.HTTPError as e:
                raise AppError("Mất kết nối khi tải model.", code="network", hint=f"{e}. Bấm Thử lại để tải tiếp.") from e
        ctx.report((base + f["size"]) / total * 0.95, message=f"Kiểm tra checksum {f['name']}")
        if sha256_file(target, lambda _: ctx.checkpoint()) != f["sha256"]:
            target.unlink()
            raise AppError(
                f"Checksum của {f['name']} không khớp, đã xóa tệp tải lỗi.", code="checksum_mismatch", hint="Bấm Thử lại."
            )
        base += f["size"]
    files = [{k: f[k] for k in ("name", "size", "sha256")} for f in spec["files"]]
    if ext := spec.get("extract"):
        files = []
        for f in spec["files"]:
            with zipfile.ZipFile(staging / f["name"]) as z:
                for info in z.infolist():
                    if info.filename.lower().endswith(ext):
                        ctx.checkpoint()
                        out = staging / Path(info.filename).name  # chỉ lấy tên tệp: chặn zip-slip
                        with z.open(info) as src, open(out, "wb") as w:
                            shutil.copyfileobj(src, w, 4 << 20)
                        files.append({"name": out.name, "size": out.stat().st_size, "sha256": sha256_file(out)})
            (staging / f["name"]).unlink()
    write_json(staging / "manifest.json", {"id": model_id, "version": spec["version"], "files": files})
    if dst.exists():
        shutil.rmtree(dst)
    staging.replace(dst)
    ctx.report(1.0, message="Đã cài xong")
    return {"model_id": model_id, "path": str(dst)}


def verify(ctx, model_id: str) -> dict:
    d = require(model_id)
    spec = get_spec(model_id)
    files = spec["files"] if spec.get("bundled") else _manifest(model_id)["files"]
    total = sum(f["size"] for f in files) or 1
    base, bad = 0, []
    for f in files:
        def progress(done, base=base):
            ctx.report((base + done) / total, message=f["name"])  # noqa: B023
            ctx.checkpoint()

        if sha256_file(d / f["name"], progress) != f["sha256"]:
            bad.append(f["name"])
        base += f["size"]
    if bad:
        raise AppError(f"Model bị hỏng: {', '.join(bad)}.", code="checksum_mismatch", hint="Gỡ rồi cài lại model.")
    return {"model_id": model_id, "ok": True}


def remove(model_id: str) -> None:
    if get_spec(model_id).get("bundled"):
        raise AppError("Không thể gỡ model đi kèm ứng dụng.")
    d = model_dir(model_id)
    for x in (d, d.with_name(f".{model_id}.download")):
        if x.is_dir():
            try:
                shutil.rmtree(x)
            except PermissionError as e:
                raise AppError("Model đang được sử dụng.", hint="Dừng tác vụ đang chạy rồi thử lại.") from e
