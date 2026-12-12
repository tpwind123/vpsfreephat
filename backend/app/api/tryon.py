"""Virtual Try-On + Master Reference Frames."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.common import generated_image_out, job_out, master_frame_out, not_found, read_upload
from app.config import get_config
from app.db.database import get_db
from app.db.models import GeneratedImage, MasterFrame, Product, ReferenceImage, Talent
from app.services import jobs, storage, tryon_service

router = APIRouter(prefix="/api", tags=["tryon"])


class TryOnRequest(BaseModel):
    talent_id: int
    product_id: int
    person_image_id: int
    garment_image_id: int
    engine: str = Field(min_length=1, max_length=120)
    category: Optional[str] = None
    garment_photo_type: str = Field(default="model", pattern="^(model|flat-lay)$")
    variants: Optional[int] = Field(default=None, ge=1, le=4)
    seed: Optional[int] = Field(default=None, ge=0, le=2**31 - 1)
    steps: Optional[int] = Field(default=None, ge=10, le=60)


@router.get("/tryon/engines")
def engines(db: Session = Depends(get_db)):
    items = tryon_service.list_engines(db)
    return {"engines": items, "any_ready": any(e["ready"] for e in items),
            "categories": tryon_service.FASHN_CATEGORIES, "product_mapping": tryon_service.PRODUCT_TO_FASHN}


@router.post("/tryon/jobs")
def create_tryon_job(body: TryOnRequest, db: Session = Depends(get_db)):
    talent, product = db.get(Talent, body.talent_id), db.get(Product, body.product_id)
    if talent is None or product is None:
        raise HTTPException(404, "Người mẫu hoặc sản phẩm không tồn tại")
    person, garment = db.get(ReferenceImage, body.person_image_id), db.get(ReferenceImage, body.garment_image_id)
    if person is None or person.owner_type != "talent" or person.owner_id != talent.id:
        raise HTTPException(400, "Ảnh người mẫu không thuộc người mẫu đã chọn")
    if garment is None or garment.owner_type != "product" or garment.owner_id != product.id:
        raise HTTPException(400, "Ảnh sản phẩm không thuộc sản phẩm đã chọn")
    if not talent.rights_confirmed:
        raise HTTPException(400, "Hãy xác nhận bạn có quyền sử dụng hình ảnh người mẫu này (trong Model Studio)")
    eng = {e["id"]: e for e in tryon_service.list_engines(db)}.get(body.engine)
    if eng is None:
        raise HTTPException(400, "Engine không tồn tại")
    if not eng["ready"]:
        raise HTTPException(400, f"{eng['name']}: {eng['status_label']}. {eng['license_gate'].get('reason', '')}".strip())
    job = jobs.enqueue(db, "tryon.generate", body.model_dump(), title=f"Try-On: {talent.name} × {product.name}")
    return job_out(job)


@router.get("/tryon/results")
def results(talent_id: Optional[int] = None, product_id: Optional[int] = None, job_id: Optional[int] = None,
            db: Session = Depends(get_db)):
    q = db.query(GeneratedImage).filter(GeneratedImage.kind == "tryon")
    if talent_id:
        q = q.filter(GeneratedImage.talent_id == talent_id)
    if product_id:
        q = q.filter(GeneratedImage.product_id == product_id)
    if job_id:
        q = q.filter(GeneratedImage.job_id == job_id)
    return [generated_image_out(g) for g in q.order_by(GeneratedImage.id.desc()).limit(200).all()]


@router.post("/tryon/results/{image_id}/favorite")
def toggle_favorite(image_id: int, db: Session = Depends(get_db)):
    g = db.get(GeneratedImage, image_id)
    if g is None:
        raise not_found()
    g.favorite = not g.favorite
    db.commit()
    return generated_image_out(g)


@router.delete("/tryon/results/{image_id}")
def delete_result(image_id: int, db: Session = Depends(get_db)):
    g = db.get(GeneratedImage, image_id)
    if g is None:
        raise not_found()
    if db.query(MasterFrame).filter_by(generated_image_id=g.id).count():
        raise HTTPException(400, "Ảnh đang được dùng làm Master Frame. Xóa Master Frame trước.")
    storage.delete_file(g.path)
    db.delete(g)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------
# Master Reference Frames
# ---------------------------------------------------------------------------
class MasterFromGenerated(BaseModel):
    generated_image_id: int
    view_label: str = Field(default="front", max_length=50)
    notes: str = Field(default="", max_length=2000)
    confirmed: bool = True


class MasterPatch(BaseModel):
    view_label: Optional[str] = Field(default=None, max_length=50)
    notes: Optional[str] = Field(default=None, max_length=2000)
    confirmed: Optional[bool] = None


@router.get("/master-frames")
def list_master_frames(talent_id: Optional[int] = None, product_id: Optional[int] = None,
                       confirmed_only: bool = False, db: Session = Depends(get_db)):
    q = db.query(MasterFrame)
    if talent_id:
        q = q.filter(MasterFrame.talent_id == talent_id)
    if product_id:
        q = q.filter(MasterFrame.product_id == product_id)
    if confirmed_only:
        q = q.filter(MasterFrame.confirmed.is_(True))
    return [master_frame_out(m) for m in q.order_by(MasterFrame.id.desc()).all()]


@router.post("/master-frames/from-generated")
def master_from_generated(body: MasterFromGenerated, db: Session = Depends(get_db)):
    g = db.get(GeneratedImage, body.generated_image_id)
    if g is None:
        raise not_found("Không tìm thấy ảnh Try-On")
    m = MasterFrame(talent_id=g.talent_id, product_id=g.product_id, generated_image_id=g.id, source="ai_tryon",
                    view_label=body.view_label, path=g.path, width=g.width, height=g.height,
                    confirmed=body.confirmed, notes=body.notes)
    db.add(m)
    db.commit()
    db.refresh(m)
    return master_frame_out(m)


@router.post("/master-frames/upload")
async def master_upload(talent_id: int = Form(...), product_id: int = Form(...), view_label: str = Form("front"),
                        notes: str = Form(""), file: UploadFile = File(...), db: Session = Depends(get_db)):
    """Fallback when Try-On cannot run: an image where the talent already wears the product.
    Stored with source=manual_upload and never presented as an AI try-on result."""
    if db.get(Talent, talent_id) is None or db.get(Product, product_id) is None:
        raise HTTPException(404, "Người mẫu hoặc sản phẩm không tồn tại")
    data = await read_upload(file, get_config().max_image_mb)
    saved = storage.save_image_bytes(data, "master_frames")
    m = MasterFrame(talent_id=talent_id, product_id=product_id, source="manual_upload", view_label=view_label[:50],
                    path=saved.rel_path, width=saved.width, height=saved.height, confirmed=True, notes=notes[:2000])
    db.add(m)
    db.commit()
    db.refresh(m)
    return master_frame_out(m)


@router.patch("/master-frames/{frame_id}")
def update_master(frame_id: int, body: MasterPatch, db: Session = Depends(get_db)):
    m = db.get(MasterFrame, frame_id)
    if m is None:
        raise not_found()
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(m, k, v)
    db.commit()
    return master_frame_out(m)


@router.delete("/master-frames/{frame_id}")
def delete_master(frame_id: int, db: Session = Depends(get_db)):
    m = db.get(MasterFrame, frame_id)
    if m is None:
        raise not_found()
    if m.source == "manual_upload":
        storage.delete_file(m.path)
    db.delete(m)
    db.commit()
    return {"ok": True}
