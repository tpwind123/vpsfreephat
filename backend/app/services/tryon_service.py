"""Virtual Try-On.

Engines:
  * ``fashn_vton``          - FASHN VTON v1.5 via its official Python package, run as a
                              subprocess in its own virtual environment (runners/fashn_vton_runner.py).
  * ``comfyui:<workflow>``  - any ComfyUI workflow registered with task ``virtual_tryon``.

A GeneratedImage row is only created for files the engine actually wrote.
If no engine is installed, the API says so ("CHƯA ĐƯỢC CẤU HÌNH") – it never
returns a fake image. As a fallback the user can upload an image where the
talent already wears the product (a Master Frame with source=manual_upload).
"""

from __future__ import annotations

import json
import logging
import random
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.config import BACKEND_DIR
from app.db.database import session_scope
from app.db.models import GeneratedImage, ReferenceImage, WorkflowConfiguration
from app.services import model_catalog, settings_service, storage
from app.services.jobs import JobCancelled, JobContext, UserFacingError, job_handler

log = logging.getLogger(__name__)
RUNNER = BACKEND_DIR / "runners" / "fashn_vton_runner.py"
_NO_WINDOW = 0x08000000 if sys.platform.startswith("win") else 0

FASHN_CATEGORIES = {"tops": "Áo (tops)", "bottoms": "Quần / chân váy (bottoms)", "one-pieces": "Đầm / jumpsuit (one-pieces)"}
PRODUCT_TO_FASHN = {
    "ao_thun": "tops", "ao_so_mi": "tops", "ao_khoac": "tops", "do_the_thao": "tops",
    "quan": "bottoms", "vay": "one-pieces",
}
STEPS_BY_MODE = {"economy": 20, "balanced": 30, "ultra_consistency": 40}


# ---------------------------------------------------------------------------
# Engine discovery
# ---------------------------------------------------------------------------
def list_engines(db: Session) -> list[dict[str, Any]]:
    engines = []
    entry = model_catalog.get_entry("fashn-vton-1.5")
    if entry:
        st = model_catalog.install_status(db, entry)
        gate = model_catalog.license_gate(db, entry)
        ready = st["state"] == "installed" and gate["allowed"]
        engines.append({
            "id": "fashn_vton", "name": entry["name"], "type": "native", "model_key": entry["key"],
            "ready": ready, "install_state": st["state"], "license_gate": gate,
            "status_label": "SẴN SÀNG" if ready else ("CHƯA CÀI ĐẶT" if st["state"] != "installed" else "CẦN XÁC NHẬN GIẤY PHÉP"),
            "categories": FASHN_CATEGORIES,
        })
    for wf in db.query(WorkflowConfiguration).filter_by(task="virtual_tryon", enabled=True).all():
        gates = [model_catalog.license_gate(db, e) for k in wf.required_models if (e := model_catalog.get_entry(k))]
        allowed = all(g["allowed"] for g in gates)
        engines.append({
            "id": f"comfyui:{wf.key}", "name": f"ComfyUI – {wf.name}", "type": "comfyui", "model_key": ",".join(wf.required_models),
            "ready": allowed, "install_state": "workflow",
            "license_gate": gates[0] if gates else {"allowed": True, "needs_ack": False, "reason": ""},
            "status_label": ("SẴN SÀNG (cần ComfyUI đang chạy)" if allowed else "CẦN XÁC NHẬN GIẤY PHÉP"),
            "last_test": wf.last_test_status, "categories": {},
        })
    return engines


# ---------------------------------------------------------------------------
# FASHN subprocess helpers
# ---------------------------------------------------------------------------
def _fashn_paths(db: Session) -> tuple[Path, Path, Path]:
    d = model_catalog.fashn_engine_dir(db)
    return d, model_catalog.venv_python(d / "venv"), d / "weights"


def _run_runner(python: Path, args: list[str], env_dir: Path, ctx: JobContext | None = None,
                timeout: float = 3600) -> dict[str, Any]:
    if not python.exists():
        raise UserFacingError("Engine FASHN VTON CHƯA ĐƯỢC CÀI ĐẶT. Vào Model Manager để xem hướng dẫn cài.")
    import os

    env = dict(os.environ)
    env["HF_HOME"] = str(env_dir / "hf_cache")  # keep the human-parser download inside the engine folder
    env["PYTHONIOENCODING"] = "utf-8"
    # stderr is merged into stdout: tqdm progress bars write a lot to stderr and an
    # undrained stderr pipe would block the runner once its buffer is full.
    proc = subprocess.Popen([str(python), str(RUNNER), *args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace", env=env, creationflags=_NO_WINDOW)
    tail: list[str] = []  # last non-JSON lines, shown if the runner dies
    if ctx is not None:
        ctx.on_cancel(proc.kill)
    result: dict[str, Any] | None = None
    error: str | None = None
    t0 = time.monotonic()
    assert proc.stdout is not None
    for line in proc.stdout:
        line = line.strip()
        if not line.startswith("{"):
            if line:
                tail.append(line)
                del tail[:-20]
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        if msg.get("event") == "progress" and ctx is not None:
            ctx.progress(float(msg.get("pct", 0)), msg.get("message", ""), force=True)
        elif msg.get("event") == "result":
            result = msg
        elif msg.get("event") == "error":
            error = msg.get("message", "lỗi không rõ")
            log.error("FASHN runner error: %s\n%s", error, msg.get("trace", ""))
        if ctx is not None and ctx.is_cancelled():
            proc.kill()
            raise JobCancelled()
        if time.monotonic() - t0 > timeout:
            proc.kill()
            raise UserFacingError("FASHN VTON chạy quá lâu, đã dừng")
    proc.wait()
    stderr = "\n".join(tail)
    if ctx is not None and ctx.is_cancelled():
        raise JobCancelled()
    if error:
        raise UserFacingError(f"FASHN VTON lỗi: {error}")
    if result is None:
        raise UserFacingError(f"FASHN VTON dừng bất thường (mã {proc.returncode}). {stderr.strip()[-500:]}")
    return result


def fashn_self_test(db: Session) -> dict[str, Any]:
    env_dir, python, weights = _fashn_paths(db)
    res = _run_runner(python, ["--self-test", "--weights-dir", str(weights)], env_dir, timeout=300)
    return res.get("self_test", {})


# ---------------------------------------------------------------------------
# Job
# ---------------------------------------------------------------------------
def _store_results(files: list[Path], *, job_id: int, payload: dict[str, Any], engine: str, model_key: str,
                   workflow_key: str, seeds: list[int], params: dict[str, Any]) -> list[int]:
    ids = []
    with session_scope() as db:
        for i, f in enumerate(files):
            saved = storage.save_image_file(f, "generated/tryon")
            row = GeneratedImage(
                job_id=job_id, kind="tryon", talent_id=payload.get("talent_id"), product_id=payload.get("product_id"),
                person_image_id=payload["person_image_id"], garment_image_id=payload["garment_image_id"],
                engine=engine, model_key=model_key, workflow_key=workflow_key,
                seed=seeds[i] if i < len(seeds) else seeds[0], params=params,
                path=saved.rel_path, width=saved.width, height=saved.height,
            )
            db.add(row)
            db.flush()
            ids.append(row.id)
    return ids


@job_handler("tryon.generate", resource="gpu")
def tryon_job(ctx: JobContext) -> dict[str, Any]:
    p = ctx.payload
    with session_scope() as db:
        person = db.get(ReferenceImage, p["person_image_id"])
        garment = db.get(ReferenceImage, p["garment_image_id"])
        if person is None or garment is None:
            raise UserFacingError("Ảnh người mẫu hoặc ảnh sản phẩm đã bị xóa")
        person_path, garment_path = storage.abs_path(person.path), storage.abs_path(garment.path)
        app = settings_service.get_all(db)
        engine = p["engine"]
        engines = {e["id"]: e for e in list_engines(db)}
        if engine not in engines:
            raise UserFacingError("Engine Try-On không tồn tại hoặc đã bị tắt")
        if not engines[engine]["ready"]:
            raise UserFacingError(f"Engine {engines[engine]['name']}: {engines[engine]['status_label']}")
        env_dir, python, weights = _fashn_paths(db)
        wf_row = None
        if engine.startswith("comfyui:"):
            wf_row = db.query(WorkflowConfiguration).filter_by(key=engine.split(":", 1)[1]).first()
            wf_data = (wf_row.workflow, wf_row.bindings, wf_row.key, ",".join(wf_row.required_models))
    variants = int(p.get("variants") or app["tryon_variants"])
    base_seed = int(p.get("seed") or random.randint(1, 2**31 - 1))
    steps = int(p.get("steps") or STEPS_BY_MODE.get(app["performance_mode"], app["tryon_steps"]))
    tmp = Path(tempfile.mkdtemp(prefix="tryon_", dir=str(storage.storage_root().parent / "tmp")))
    try:
        if engine == "fashn_vton":
            category = p.get("category")
            if category not in FASHN_CATEGORIES:
                raise UserFacingError("Hãy chọn loại trang phục: áo / quần-chân váy / đầm")
            req = {
                "weights_dir": str(weights), "person_image": str(person_path), "garment_image": str(garment_path),
                "category": category, "garment_photo_type": p.get("garment_photo_type", "model"),
                "num_samples": variants, "num_timesteps": steps, "seed": base_seed, "out_dir": str(tmp / "out"),
            }
            (tmp / "request.json").write_text(json.dumps(req), encoding="utf-8")
            res = _run_runner(python, ["--request", str(tmp / "request.json")], env_dir, ctx)
            files = [Path(f) for f in res.get("files", [])]
            if not files:
                raise UserFacingError("FASHN VTON không trả về ảnh nào")
            params = {k: req[k] for k in ("category", "garment_photo_type", "num_timesteps")} | {"device": res.get("device")}
            ids = _store_results(files, job_id=ctx.job_id, payload=p, engine="fashn_vton", model_key="fashn-vton-1.5",
                                 workflow_key="", seeds=[base_seed] * len(files), params=params)
        else:
            from app.services.comfyui_client import ComfyUIClient
            from app.services.workflows import apply_bindings

            workflow, bindings, wf_key, model_key = wf_data
            client = ComfyUIClient(app["comfyui_url"])
            ctx.progress(3, "Đang gửi ảnh tới ComfyUI", force=True)
            person_name = client.upload_image(person_path)
            garment_name = client.upload_image(garment_path)
            files, seeds = [], []
            for i in range(variants):
                seed = base_seed + i
                wf = apply_bindings(workflow, bindings, {
                    "person_image": person_name, "garment_image": garment_name, "seed": seed, "steps": steps,
                    "category": p.get("category"),
                })
                outs = client.run_workflow(
                    wf, should_cancel=ctx.is_cancelled,
                    on_progress=lambda pct, m, n=i: ctx.progress((n + pct / 100) * 95 / variants,
                                                                 f"Phiên bản {n + 1}/{variants}: {m}"))
                images = [o for o in outs if o.kind == "images"]
                if not images:
                    raise UserFacingError("Workflow chạy xong nhưng không có ảnh đầu ra (kiểm tra node SaveImage)")
                dest = client.download_output(images[-1], tmp / f"v{i}{Path(images[-1].filename).suffix or '.png'}")
                files.append(dest)
                seeds.append(seed)
            ids = _store_results(files, job_id=ctx.job_id, payload=p, engine="comfyui", model_key=model_key,
                                 workflow_key=wf_key, seeds=seeds, params={"steps": steps})
            if app.get("memory_saver"):
                client.free_memory()
        return {"generated_image_ids": ids, "count": len(ids), "seed": base_seed,
                "finished_at": datetime.now(timezone.utc).isoformat()}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
