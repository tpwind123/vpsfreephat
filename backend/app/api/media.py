"""File serving, shared image operations, audio / logo uploads."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.common import not_found, read_upload, ref_image_out
from app.config import get_config
from app.db.database import get_db
from app.db.models import ReferenceImage
from app.services import storage

router = APIRouter(prefix="/api", tags=["media"])


@router.get("/files/{rel_path:path}")
def serve_file(rel_path: str):
    """Serve a file from data/storage only (path traversal is rejected)."""
    try:
        p = storage.abs_path(rel_path)
    except storage.StorageError:
        raise HTTPException(400, "Đường dẫn không hợp lệ")
    if not p.is_file():
        raise not_found("File không tồn tại")
    return FileResponse(p)


@router.delete("/images/{image_id}")
def delete_reference_image(image_id: int, db: Session = Depends(get_db)):
    img = db.get(ReferenceImage, image_id)
    if img is None:
        raise not_found("Không tìm thấy ảnh")
    was_primary = img.is_primary
    storage.delete_file(img.path)
    owner = (img.owner_type, img.owner_id)
    db.delete(img)
    db.flush()
    if was_primary:
        nxt = db.query(ReferenceImage).filter_by(owner_type=owner[0], owner_id=owner[1]).order_by(ReferenceImage.id).first()
        if nxt:
            nxt.is_primary = True
    db.commit()
    return {"ok": True}


@router.post("/images/{image_id}/primary")
def set_primary(image_id: int, db: Session = Depends(get_db)):
    img = db.get(ReferenceImage, image_id)
    if img is None:
        raise not_found("Không tìm thấy ảnh")
    for other in db.query(ReferenceImage).filter_by(owner_type=img.owner_type, owner_id=img.owner_id).all():
        other.is_primary = other.id == img.id
    db.commit()
    return ref_image_out(img)


@router.post("/uploads/audio")
async def upload_audio(file: UploadFile = File(...)):
    """Background music or a voice-over recorded by the user (must own the rights)."""
    data = await read_upload(file, get_config().max_audio_mb)
    rel = storage.save_audio_bytes(data, file.filename or "audio.mp3")
    from app.services import ffmpeg as ff

    paths = ff.locate("")
    duration = None
    if paths:
        info = ff.probe(paths, storage.abs_path(rel))
        if not info["has_audio"]:
            storage.delete_file(rel)
            raise HTTPException(400, "File không chứa âm thanh")
        duration = round(info["duration"], 2)
    return {"path": rel, "url": f"/api/files/{rel}", "duration_s": duration, "filename": file.filename}


@router.post("/uploads/logo")
async def upload_logo(file: UploadFile = File(...)):
    data = await read_upload(file, get_config().max_image_mb)
    saved = storage.save_image_bytes(data, "logos", min_side=32)
    return {"path": saved.rel_path, "url": f"/api/files/{saved.rel_path}", "width": saved.width, "height": saved.height}
