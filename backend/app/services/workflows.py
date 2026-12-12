"""ComfyUI workflow registry.

A workflow is ComfyUI's *API format* JSON (exported with "Export (API)")
plus ``bindings`` telling the app which node input receives which value.
Built-in workflows live in ``backend/workflows/comfyui``; users can import
their own (for example a try-on workflow made with a community node pack).
"""

from __future__ import annotations

import copy
import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.config import BACKEND_DIR
from app.db.models import WorkflowConfiguration

log = logging.getLogger(__name__)

BUILTIN_DIR = BACKEND_DIR / "workflows" / "comfyui"
TASKS = {
    "virtual_tryon": {"label": "Virtual Try-On", "required": ["person_image", "garment_image"]},
    "image_to_video": {"label": "Image to Video", "required": ["start_image"]},
    "connection_test": {"label": "Kiểm tra kết nối", "required": ["input_image"]},
}
BINDING_TYPES = {"image", "text", "int", "float"}
KEY_RE = re.compile(r"^[a-z0-9_\-]{3,60}$")


class WorkflowError(ValueError):
    pass


def validate_api_workflow(wf: Any) -> dict[str, Any]:
    if not isinstance(wf, dict) or not wf:
        raise WorkflowError("Workflow phải là một đối tượng JSON")
    if "nodes" in wf and "links" in wf:
        raise WorkflowError(
            "Đây là workflow dạng giao diện (UI). Trong ComfyUI hãy dùng menu Workflow > Export (API) "
            "để xuất đúng định dạng API rồi nhập lại."
        )
    for node_id, node in wf.items():
        if not isinstance(node, dict) or "class_type" not in node or not isinstance(node.get("inputs"), dict):
            raise WorkflowError(f"Node {node_id} không đúng định dạng API (thiếu class_type/inputs)")
    return wf


def validate_bindings(wf: dict[str, Any], task: str, bindings: dict[str, Any]) -> dict[str, Any]:
    if task not in TASKS:
        raise WorkflowError(f"Loại tác vụ không hợp lệ: {task}")
    for name in TASKS[task]["required"]:
        if name not in bindings:
            raise WorkflowError(f"Thiếu liên kết bắt buộc '{name}' cho tác vụ {TASKS[task]['label']}")
    clean = {}
    for name, b in bindings.items():
        if not isinstance(b, dict):
            raise WorkflowError(f"Liên kết {name} không hợp lệ")
        node, field, typ = str(b.get("node", "")), b.get("field"), b.get("type", "text")
        if node not in wf:
            raise WorkflowError(f"Liên kết {name}: node '{node}' không có trong workflow")
        if field not in wf[node]["inputs"]:
            raise WorkflowError(f"Liên kết {name}: node {node} ({wf[node]['class_type']}) không có input '{field}'")
        if isinstance(wf[node]["inputs"][field], list):
            raise WorkflowError(f"Liên kết {name}: input '{field}' đang nối với node khác, không thể gán giá trị")
        if typ not in BINDING_TYPES:
            raise WorkflowError(f"Liên kết {name}: kiểu '{typ}' không hợp lệ")
        if typ == "image" and wf[node]["class_type"] != "LoadImage":
            log.warning("Binding %s targets %s, not LoadImage", name, wf[node]["class_type"])
        clean[name] = {"node": node, "field": field, "type": typ, "label": str(b.get("label", name))[:100]}
    return clean


def apply_bindings(wf: dict[str, Any], bindings: dict[str, Any], values: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of ``wf`` with the given values injected. Unknown names are ignored."""
    out = copy.deepcopy(wf)
    for name, value in values.items():
        b = bindings.get(name)
        if b is None or value is None:
            continue
        if b["type"] == "int":
            value = int(value)
        elif b["type"] == "float":
            value = float(value)
        else:
            value = str(value)
        out[b["node"]]["inputs"][b["field"]] = value
    return out


def output_nodes(wf: dict[str, Any], outputs: dict[str, Any]) -> set[str]:
    nodes = {str(o.get("node")) for o in outputs.values() if isinstance(o, dict) and o.get("node")}
    return {n for n in nodes if n in wf}


def sync_builtins(db: Session) -> None:
    """Insert or update the workflows shipped with the app."""
    for path in sorted(BUILTIN_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        wf = validate_api_workflow(data["workflow"])
        bindings = validate_bindings(wf, data["task"], data["bindings"])
        row = db.query(WorkflowConfiguration).filter_by(key=data["key"]).first()
        if row is None:
            row = WorkflowConfiguration(key=data["key"], source="builtin")
            db.add(row)
        row.name = data["name"]
        row.task = data["task"]
        row.workflow = wf
        row.bindings = bindings
        row.outputs = {**data.get("outputs", {}), **({"fps": data["fps"]} if "fps" in data else {})}
        row.required_models = data.get("required_models", [])
        row.description = data.get("description", "")
        row.source = "builtin"
    db.commit()


def import_user_workflow(db: Session, *, key: str, name: str, task: str, workflow: Any,
                         bindings: dict[str, Any], outputs: dict[str, Any] | None,
                         description: str = "", required_models: list[str] | None = None) -> WorkflowConfiguration:
    if not KEY_RE.match(key):
        raise WorkflowError("Mã workflow chỉ gồm chữ thường, số, '-' hoặc '_' (3-60 ký tự)")
    wf = validate_api_workflow(workflow)
    clean = validate_bindings(wf, task, bindings)
    outputs = outputs or {}
    if outputs and not output_nodes(wf, outputs):
        raise WorkflowError("Node đầu ra khai báo không có trong workflow")
    existing = db.query(WorkflowConfiguration).filter_by(key=key).first()
    if existing is not None and existing.source == "builtin":
        raise WorkflowError("Không thể ghi đè workflow có sẵn của ứng dụng")
    row = existing or WorkflowConfiguration(key=key, source="user")
    row.name, row.task, row.workflow, row.bindings = name[:200], task, wf, clean
    row.outputs, row.description = outputs, description
    row.required_models = required_models or []
    row.last_test_status, row.last_test_message, row.last_test_at = "", "", None
    if existing is None:
        db.add(row)
    db.commit()
    db.refresh(row)
    return row


def static_check(object_info: dict[str, Any], wf: dict[str, Any], bindings: dict[str, Any]) -> dict[str, Any]:
    """Validate a workflow against ComfyUI's /object_info WITHOUT running it.

    Reports custom nodes that are not installed and model files (combo values
    such as ``unet_name``) that ComfyUI cannot see - the same checks ComfyUI
    itself performs when a prompt is queued.
    """
    bound = {(b["node"], b["field"]) for b in bindings.values()}
    missing_nodes: list[str] = []
    missing_values: list[dict[str, Any]] = []
    for node_id, node in wf.items():
        cls = node["class_type"]
        info = object_info.get(cls)
        if info is None:
            if cls not in missing_nodes:
                missing_nodes.append(cls)
            continue
        spec = {**info.get("input", {}).get("required", {}), **info.get("input", {}).get("optional", {})}
        for field, value in node["inputs"].items():
            if (node_id, field) in bound or isinstance(value, list) or field not in spec:
                continue
            d = spec[field]
            options = None
            if isinstance(d, (list, tuple)) and d:
                if isinstance(d[0], list):
                    options = d[0]
                elif d[0] == "COMBO" and len(d) > 1 and isinstance(d[1], dict):
                    options = d[1].get("options")
            if options is not None and value not in options:
                missing_values.append({"node": node_id, "class_type": cls, "field": field, "value": value,
                                       "available": options[:20]})
    ok = not missing_nodes and not missing_values
    return {"ok": ok, "missing_nodes": missing_nodes, "missing_values": missing_values}


def mark_tested(db: Session, row: WorkflowConfiguration, ok: bool, message: str) -> None:
    row.last_test_status = "ok" if ok else "failed"
    row.last_test_message = message[:2000]
    row.last_test_at = datetime.now(timezone.utc)
    db.commit()


def builtin_path(key: str) -> Path:
    return BUILTIN_DIR / f"{key}.json"
