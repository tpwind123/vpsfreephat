"""Small jobs used by Settings / Model Manager pages."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from PIL import Image, ImageDraw

from app.db.database import session_scope
from app.db.models import WorkflowConfiguration
from app.services import model_catalog, settings_service, storage, workflows
from app.services.jobs import JobContext, UserFacingError, job_handler


@job_handler("comfyui.connection_test", resource="gpu")
def comfyui_connection_test(ctx: JobContext) -> dict[str, Any]:
    """Run the built-in 'connection_test' workflow end to end on ComfyUI."""
    from app.services.comfyui_client import ComfyUIClient

    with session_scope() as db:
        url = settings_service.get(db, "comfyui_url")
        row = db.query(WorkflowConfiguration).filter_by(key="connection_test").first()
        if row is None:
            raise UserFacingError("Thiếu workflow kiểm tra kết nối")
        wf, bindings = row.workflow, row.bindings
    client = ComfyUIClient(url)
    tmpdir = storage.storage_root().parent / "tmp"
    tmpdir.mkdir(parents=True, exist_ok=True)
    src = tmpdir / "comfy_connection_test.png"
    img = Image.new("RGB", (512, 512), (240, 240, 245))
    ImageDraw.Draw(img).rectangle([128, 128, 384, 384], fill=(79, 70, 229))
    img.save(src)
    ctx.progress(10, "Đang gửi ảnh thử tới ComfyUI", force=True)
    name = client.upload_image(src)
    outs = client.run_workflow(workflows.apply_bindings(wf, bindings, {"input_image": name}),
                               should_cancel=ctx.is_cancelled, timeout_s=120,
                               on_progress=lambda p, m: ctx.progress(10 + 0.8 * p, m))
    images = [o for o in outs if o.kind == "images"]
    if not images:
        raise UserFacingError("ComfyUI không trả về ảnh kết quả")
    dest = client.download_output(images[0], tmpdir / "comfy_connection_test_out.png")
    with Image.open(dest) as out_img:
        size = out_img.size
    if size != (256, 256):
        raise UserFacingError(f"Kết quả không đúng kích thước mong đợi (nhận {size}, mong đợi 256x256)")
    message = f"Thành công: ComfyUI xử lý ảnh 512x512 -> {size[0]}x{size[1]}"
    with session_scope() as db:
        row = db.query(WorkflowConfiguration).filter_by(key="connection_test").first()
        workflows.mark_tested(db, row, True, message)
    return {"ok": True, "message": message, "output_size": list(size)}


@job_handler("model.test", resource="gpu")
def model_test(ctx: JobContext) -> dict[str, Any]:
    """Check that an installed model can actually be loaded by its engine."""
    from app.services.comfyui_client import ComfyUIClient

    key = ctx.payload["model_key"]
    entry = model_catalog.get_entry(key)
    if entry is None:
        raise UserFacingError("Model không có trong danh mục")
    ok, message, details = False, "", {}
    try:
        if entry["engine"] == "native:fashn_vton":
            from app.services.tryon_service import fashn_self_test

            with session_scope() as db:
                details = fashn_self_test(db)
            if not details.get("cuda_available"):
                message = ("Engine cài đúng nhưng PyTorch KHÔNG thấy GPU CUDA: sẽ chạy bằng CPU, rất chậm. "
                           "Kiểm tra driver NVIDIA và bản PyTorch CUDA.")
                ok = True
            else:
                message = (f"OK: PyTorch {details.get('torch')} thấy GPU {details.get('device_name')} "
                           f"({details.get('vram_total_gb')} GB). Trọng số đầy đủ.")
                ok = True
        elif entry["engine"] == "comfyui" and entry.get("workflow_key"):
            with session_scope() as db:
                url = settings_service.get(db, "comfyui_url")
                row = db.query(WorkflowConfiguration).filter_by(key=entry["workflow_key"]).first()
                wf, bindings = row.workflow, row.bindings
            client = ComfyUIClient(url)
            res = workflows.static_check(client.object_info(), wf, bindings)
            details = res
            ok = res["ok"]
            if ok:
                message = "ComfyUI có đủ node và file model cho workflow này (chưa chạy thử tạo video)."
            else:
                parts = []
                if res["missing_nodes"]:
                    parts.append("Thiếu node: " + ", ".join(res["missing_nodes"]))
                if res["missing_values"]:
                    parts.append("ComfyUI chưa thấy file: " + ", ".join(str(v["value"]) for v in res["missing_values"]))
                message = "; ".join(parts)
        else:
            raise UserFacingError("Model này chưa có bài kiểm tra tự động trong phiên bản hiện tại")
    except UserFacingError as e:
        ok, message = False, str(e)
    with session_scope() as db:
        cfg = model_catalog.get_config_row(db, key)
        cfg.last_test_status = "ok" if ok else "failed"
        cfg.last_test_message = message
        cfg.last_test_at = datetime.now(timezone.utc)
    if not ok:
        raise UserFacingError(message)
    return {"ok": ok, "message": message, "details": details}

