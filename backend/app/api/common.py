"""Helpers shared by API routers."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException, UploadFile

from app.db.models import GeneratedImage, GeneratedVideo, Job, MasterFrame, ReferenceImage


def file_url(rel: str | None) -> str | None:
    return f"/api/files/{rel}" if rel else None


def not_found(what: str = "Không tìm thấy") -> HTTPException:
    return HTTPException(status_code=404, detail=what)


async def read_upload(file: UploadFile, max_mb: int) -> bytes:
    data = await file.read(max_mb * 1024 * 1024 + 1)
    if len(data) > max_mb * 1024 * 1024:
        raise HTTPException(status_code=400, detail=f"File quá lớn (tối đa {max_mb} MB)")
    return data


def ref_image_out(img: ReferenceImage) -> dict[str, Any]:
    return {"id": img.id, "owner_type": img.owner_type, "owner_id": img.owner_id, "role": img.role,
            "url": file_url(img.path), "width": img.width, "height": img.height, "size_bytes": img.size_bytes,
            "original_filename": img.original_filename, "is_primary": img.is_primary,
            "created_at": img.created_at.isoformat() if img.created_at else None}


def generated_image_out(g: GeneratedImage) -> dict[str, Any]:
    return {"id": g.id, "job_id": g.job_id, "kind": g.kind, "talent_id": g.talent_id, "product_id": g.product_id,
            "person_image_id": g.person_image_id, "garment_image_id": g.garment_image_id,
            "engine": g.engine, "model_key": g.model_key, "workflow_key": g.workflow_key, "seed": g.seed,
            "params": g.params, "url": file_url(g.path), "width": g.width, "height": g.height,
            "favorite": g.favorite, "created_at": g.created_at.isoformat() if g.created_at else None}


def master_frame_out(m: MasterFrame) -> dict[str, Any]:
    return {"id": m.id, "talent_id": m.talent_id, "product_id": m.product_id,
            "generated_image_id": m.generated_image_id, "source": m.source,
            "source_label": "Ảnh AI Virtual Try-On" if m.source == "ai_tryon" else "Ảnh tải lên (không phải AI Try-On)",
            "view_label": m.view_label, "url": file_url(m.path), "width": m.width, "height": m.height,
            "confirmed": m.confirmed, "notes": m.notes,
            "created_at": m.created_at.isoformat() if m.created_at else None}


def job_out(j: Job) -> dict[str, Any]:
    dur = None
    if j.started_at and j.finished_at:
        dur = round((j.finished_at - j.started_at).total_seconds(), 1)
    return {"id": j.id, "type": j.type, "status": j.status, "resource": j.resource, "title": j.title,
            "progress": round(j.progress or 0, 1), "message": j.message, "payload": j.payload, "result": j.result,
            "error": j.error, "attempts": j.attempts, "cancel_requested": j.cancel_requested,
            "created_at": j.created_at.isoformat() if j.created_at else None,
            "started_at": j.started_at.isoformat() if j.started_at else None,
            "finished_at": j.finished_at.isoformat() if j.finished_at else None, "duration_s": dur}


def video_out(v: GeneratedVideo, with_scenes: bool = False) -> dict[str, Any]:
    out = {"id": v.id, "title": v.title, "kind": v.kind,
           "kind_label": "Photo Motion Video (FFmpeg – không phải AI video)" if v.kind == "photo_motion" else "AI Generated Video",
           "status": v.status, "settings": {k: val for k, val in (v.settings or {}).items() if not k.endswith("_path")},
           "url": file_url(v.path), "thumbnail_url": file_url(v.thumbnail_path), "duration_s": v.duration_s,
           "width": v.width, "height": v.height, "size_bytes": v.size_bytes, "render_seconds": v.render_seconds,
           "job_id": v.job_id, "talent_id": v.talent_id, "product_id": v.product_id, "project_id": v.project_id,
           "created_at": v.created_at.isoformat() if v.created_at else None}
    if with_scenes:
        out["scenes"] = [{"id": s.id, "order_index": s.order_index, "kind": s.kind, "source_type": s.source_type,
                          "source_id": s.source_id, "motion": s.motion, "duration_s": s.duration_s, "text": s.text,
                          "status": s.status, "qc_status": s.qc_status, "url": file_url(s.path)} for s in v.scenes]
    return out
