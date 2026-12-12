"""Model Manager (AI models), ComfyUI workflows and ComfyUI status."""

from __future__ import annotations

import json
from typing import Any, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.common import job_out, not_found
from app.db.database import get_db
from app.db.models import WorkflowConfiguration
from app.services import downloader, jobs, model_catalog, settings_service, workflows
from app.services.comfyui_client import ComfyUIClient
from app.services.hardware_cache import last_report

router = APIRouter(prefix="/api", tags=["models"])


def _entry(key: str) -> dict:
    e = model_catalog.get_entry(key)
    if e is None:
        raise not_found("Model không có trong danh mục")
    return e


@router.get("/models")
def list_models(db: Session = Depends(get_db)):
    hw = last_report(db)
    return {"catalog_version": model_catalog.load_catalog()["catalog_version"],
            "hardware_checked": hw is not None,
            "commercial_use": settings_service.get(db, "commercial_use"),
            "models": model_catalog.describe_all(db, hw)}


@router.post("/models/{key}/acknowledge-license")
def acknowledge(key: str, db: Session = Depends(get_db)):
    entry = _entry(key)
    if entry["license"]["commercial_use"] == "not_allowed" and settings_service.get(db, "commercial_use"):
        raise HTTPException(400, "Model phi thương mại không thể dùng khi bật 'Mục đích thương mại'")
    row = model_catalog.get_config_row(db, key)
    row.license_acknowledged = True
    db.commit()
    return {"ok": True}


@router.post("/models/{key}/select")
def select(key: str, db: Session = Depends(get_db)):
    entry = _entry(key)
    for e in model_catalog.load_catalog()["models"]:
        if e["task"] == entry["task"]:
            model_catalog.get_config_row(db, e["key"]).selected = e["key"] == key
    db.commit()
    return {"ok": True}


@router.get("/models/{key}/download-plan")
def download_plan(key: str, db: Session = Depends(get_db)):
    entry = _entry(key)
    if not entry.get("files"):
        raise HTTPException(400, entry.get("install", {}).get("notes") or "Model này không tải trực tiếp từ ứng dụng")
    models_dir = model_catalog.comfyui_models_dir(db)
    if models_dir is None:
        raise HTTPException(400, "Hãy khai báo thư mục ComfyUI trong Cài đặt trước")
    return {**downloader.plan_download(entry, models_dir),
            "compatibility": model_catalog.compatibility(entry, last_report(db)),
            "license_gate": model_catalog.license_gate(db, entry),
            "internet_required": True}


class DownloadConfirm(BaseModel):
    confirm: bool = False


@router.post("/models/{key}/download")
def download(key: str, body: DownloadConfirm, db: Session = Depends(get_db)):
    entry = _entry(key)
    if not body.confirm:
        raise HTTPException(400, "Cần xác nhận trước khi tải model (dung lượng lớn, cần Internet)")
    if not entry.get("files"):
        raise HTTPException(400, "Model này không tải trực tiếp từ ứng dụng")
    gate = model_catalog.license_gate(db, entry)
    if not gate["allowed"]:
        raise HTTPException(400, gate["reason"])
    if model_catalog.comfyui_models_dir(db) is None:
        raise HTTPException(400, "Hãy khai báo thư mục ComfyUI trong Cài đặt trước")
    running = [j for j in db.query(jobs.Job).filter(jobs.Job.type == "model.download",
                                                    jobs.Job.status.in_(["queued", "running"])).all()
               if j.payload.get("model_key") == key]
    if running:
        raise HTTPException(400, "Model này đang được tải")
    job = jobs.enqueue(db, "model.download", {"model_key": key}, title=f"Tải model {entry['name']}")
    return job_out(job)


@router.post("/models/{key}/test")
def test_model(key: str, db: Session = Depends(get_db)):
    entry = _entry(key)
    st = model_catalog.install_status(db, entry)
    if st["state"] in ("not_installed", "partial"):
        raise HTTPException(400, "Model chưa được cài đặt đầy đủ")
    job = jobs.enqueue(db, "model.test", {"model_key": key}, title=f"Kiểm tra model {entry['name']}")
    return job_out(job)


# ---------------------------------------------------------------------------
# ComfyUI
# ---------------------------------------------------------------------------
@router.get("/comfyui/status")
def comfyui_status(db: Session = Depends(get_db)):
    return ComfyUIClient(settings_service.get(db, "comfyui_url")).ping()


@router.post("/comfyui/connection-test")
def comfyui_connection_test(db: Session = Depends(get_db)):
    status = ComfyUIClient(settings_service.get(db, "comfyui_url")).ping()
    if not status["online"]:
        raise HTTPException(400, status["error"])
    job = jobs.enqueue(db, "comfyui.connection_test", {}, title="Kiểm tra kết nối ComfyUI")
    return job_out(job)


# ---------------------------------------------------------------------------
# Workflows
# ---------------------------------------------------------------------------
def workflow_out(w: WorkflowConfiguration, full: bool = False) -> dict[str, Any]:
    out = {"key": w.key, "name": w.name, "task": w.task, "task_label": workflows.TASKS.get(w.task, {}).get("label", w.task),
           "source": w.source, "description": w.description, "bindings": w.bindings, "outputs": w.outputs,
           "required_models": w.required_models, "enabled": w.enabled, "node_count": len(w.workflow or {}),
           "last_test": {"status": w.last_test_status, "message": w.last_test_message,
                         "at": w.last_test_at.isoformat() if w.last_test_at else None}}
    if full:
        out["workflow"] = w.workflow
    return out


@router.get("/workflows")
def list_workflows(db: Session = Depends(get_db)):
    return {"tasks": workflows.TASKS, "workflows": [workflow_out(w) for w in
                                                     db.query(WorkflowConfiguration).order_by(WorkflowConfiguration.id).all()]}


@router.get("/workflows/{key}")
def get_workflow(key: str, db: Session = Depends(get_db)):
    w = db.query(WorkflowConfiguration).filter_by(key=key).first()
    if w is None:
        raise not_found("Không tìm thấy workflow")
    return workflow_out(w, full=True)


@router.post("/workflows/inspect")
async def inspect_workflow(file: UploadFile = File(...)):
    """Parse an uploaded API workflow and list nodes/inputs so the UI can build bindings."""
    raw = await file.read(5 * 1024 * 1024)
    try:
        wf = workflows.validate_api_workflow(json.loads(raw.decode("utf-8")))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise HTTPException(400, "File không phải JSON hợp lệ")
    nodes = []
    for nid, n in wf.items():
        nodes.append({"id": nid, "class_type": n["class_type"], "title": n.get("_meta", {}).get("title", ""),
                      "inputs": {k: v for k, v in n["inputs"].items() if not isinstance(v, list)}})
    return {"workflow": wf, "nodes": nodes}


class WorkflowImport(BaseModel):
    key: str
    name: str = Field(min_length=1, max_length=200)
    task: str
    workflow: dict[str, Any]
    bindings: dict[str, Any]
    outputs: Optional[dict[str, Any]] = None
    description: str = Field(default="", max_length=2000)
    required_models: list[str] = Field(default_factory=list)


@router.post("/workflows")
def import_workflow(body: WorkflowImport, db: Session = Depends(get_db)):
    for k in body.required_models:
        if model_catalog.get_entry(k) is None:
            raise HTTPException(400, f"Model '{k}' không có trong danh mục")
    row = workflows.import_user_workflow(db, key=body.key, name=body.name, task=body.task, workflow=body.workflow,
                                         bindings=body.bindings, outputs=body.outputs, description=body.description,
                                         required_models=body.required_models)
    return workflow_out(row)


@router.post("/workflows/{key}/check")
def check_workflow(key: str, db: Session = Depends(get_db)):
    """Static check against the running ComfyUI (custom nodes + model files)."""
    w = db.query(WorkflowConfiguration).filter_by(key=key).first()
    if w is None:
        raise not_found("Không tìm thấy workflow")
    client = ComfyUIClient(settings_service.get(db, "comfyui_url"))
    res = workflows.static_check(client.object_info(), w.workflow, w.bindings)
    msg = "Đủ node và file model" if res["ok"] else (
        ("Thiếu node: " + ", ".join(res["missing_nodes"]) + ". " if res["missing_nodes"] else "")
        + ("Thiếu file: " + ", ".join(str(v["value"]) for v in res["missing_values"]) if res["missing_values"] else ""))
    if w.key != "connection_test":  # the connection test is only marked ok after a real run
        workflows.mark_tested(db, w, res["ok"], "Kiểm tra tĩnh: " + msg)
    return {**res, "message": msg}


@router.post("/workflows/{key}/toggle")
def toggle_workflow(key: str, db: Session = Depends(get_db)):
    w = db.query(WorkflowConfiguration).filter_by(key=key).first()
    if w is None:
        raise not_found("Không tìm thấy workflow")
    w.enabled = not w.enabled
    db.commit()
    return workflow_out(w)


@router.delete("/workflows/{key}")
def delete_workflow(key: str, db: Session = Depends(get_db)):
    w = db.query(WorkflowConfiguration).filter_by(key=key).first()
    if w is None:
        raise not_found("Không tìm thấy workflow")
    if w.source == "builtin":
        raise HTTPException(400, "Không thể xóa workflow có sẵn (có thể tắt)")
    db.delete(w)
    db.commit()
    return {"ok": True}


@router.post("/workflows/import-file")
async def import_workflow_file(key: str = Form(...), name: str = Form(...), task: str = Form(...),
                               bindings: str = Form(...), outputs: str = Form("{}"), file: UploadFile = File(...),
                               db: Session = Depends(get_db)):
    raw = await file.read(5 * 1024 * 1024)
    try:
        wf = json.loads(raw.decode("utf-8"))
        b, o = json.loads(bindings), json.loads(outputs)
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise HTTPException(400, "JSON không hợp lệ")
    row = workflows.import_user_workflow(db, key=key, name=name, task=task, workflow=wf, bindings=b, outputs=o)
    return workflow_out(row)
