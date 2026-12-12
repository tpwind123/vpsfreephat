"""Model Studio: talents (người mẫu) + identity profile + reference images."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.common import master_frame_out, not_found, read_upload, ref_image_out
from app.config import get_config
from app.db.database import get_db
from app.db.models import GeneratedImage, IdentityProfile, MasterFrame, ReferenceImage, Talent
from app.services import storage

router = APIRouter(prefix="/api/talents", tags=["talents"])
TALENT_ROLES = {"face_front": "Khuôn mặt chính diện", "face_side": "Khuôn mặt góc nghiêng",
                "full_body": "Toàn thân", "reference": "Ảnh tham chiếu khác"}


class TalentIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    category: str = Field(default="", max_length=50)
    notes: str = Field(default="", max_length=5000)
    rights_confirmed: bool = False
    hair_style: str = Field(default="", max_length=200)
    skin_tone: str = Field(default="", max_length=100)
    distinguishing_features: str = Field(default="", max_length=2000)


class TalentPatch(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    category: Optional[str] = Field(default=None, max_length=50)
    notes: Optional[str] = Field(default=None, max_length=5000)
    rights_confirmed: Optional[bool] = None
    hair_style: Optional[str] = Field(default=None, max_length=200)
    skin_tone: Optional[str] = Field(default=None, max_length=100)
    distinguishing_features: Optional[str] = Field(default=None, max_length=2000)


def talent_out(db: Session, t: Talent, detail: bool = False) -> dict:
    imgs = db.query(ReferenceImage).filter_by(owner_type="talent", owner_id=t.id).order_by(ReferenceImage.id).all()
    primary = next((i for i in imgs if i.is_primary), imgs[0] if imgs else None)
    ident = t.identity
    out = {"id": t.id, "name": t.name, "category": t.category, "notes": t.notes,
           "rights_confirmed": t.rights_confirmed, "image_count": len(imgs),
           "cover_url": ref_image_out(primary)["url"] if primary else None,
           "identity": {"hair_style": ident.hair_style if ident else "", "skin_tone": ident.skin_tone if ident else "",
                        "distinguishing_features": ident.distinguishing_features if ident else "",
                        "has_face_embedding": bool(ident and ident.face_embedding),
                        "embedding_status": "Chưa tính (Face Identity Lock – Phase 2)"
                        if not (ident and ident.face_embedding) else f"Đã tính bằng {ident.embedding_model}"},
           "created_at": t.created_at.isoformat() if t.created_at else None}
    if detail:
        out["images"] = [ref_image_out(i) for i in imgs]
        out["master_frames"] = [master_frame_out(m) for m in
                                db.query(MasterFrame).filter_by(talent_id=t.id).order_by(MasterFrame.id.desc()).all()]
        roles = {i.role for i in imgs}
        out["identity_checklist"] = [{"role": r, "label": lbl, "ok": r in roles} for r, lbl in TALENT_ROLES.items()
                                     if r != "reference"]
    return out


@router.get("")
def list_talents(q: str = "", db: Session = Depends(get_db)):
    query = db.query(Talent)
    if q:
        query = query.filter(Talent.name.ilike(f"%{q}%"))
    return [talent_out(db, t) for t in query.order_by(Talent.id.desc()).all()]


@router.get("/roles")
def roles():
    return TALENT_ROLES


@router.post("")
def create_talent(body: TalentIn, db: Session = Depends(get_db)):
    t = Talent(name=body.name.strip(), category=body.category, notes=body.notes, rights_confirmed=body.rights_confirmed)
    t.identity = IdentityProfile(hair_style=body.hair_style, skin_tone=body.skin_tone,
                                 distinguishing_features=body.distinguishing_features)
    db.add(t)
    db.commit()
    db.refresh(t)
    return talent_out(db, t, detail=True)


@router.get("/{talent_id}")
def get_talent(talent_id: int, db: Session = Depends(get_db)):
    t = db.get(Talent, talent_id)
    if t is None:
        raise not_found("Không tìm thấy người mẫu")
    return talent_out(db, t, detail=True)


@router.patch("/{talent_id}")
def update_talent(talent_id: int, body: TalentPatch, db: Session = Depends(get_db)):
    t = db.get(Talent, talent_id)
    if t is None:
        raise not_found("Không tìm thấy người mẫu")
    data = body.model_dump(exclude_unset=True)
    for k in ("name", "category", "notes", "rights_confirmed"):
        if k in data:
            setattr(t, k, data[k])
    if t.identity is None:
        t.identity = IdentityProfile()
    for k in ("hair_style", "skin_tone", "distinguishing_features"):
        if k in data:
            setattr(t.identity, k, data[k])
    db.commit()
    return talent_out(db, t, detail=True)


@router.delete("/{talent_id}")
def delete_talent(talent_id: int, db: Session = Depends(get_db)):
    """Deletes the talent, its uploaded images and master frames (files included)."""
    t = db.get(Talent, talent_id)
    if t is None:
        raise not_found("Không tìm thấy người mẫu")
    for img in db.query(ReferenceImage).filter_by(owner_type="talent", owner_id=t.id).all():
        storage.delete_file(img.path)
        db.delete(img)
    for m in db.query(MasterFrame).filter_by(talent_id=t.id).all():
        if m.source == "manual_upload":
            storage.delete_file(m.path)
        db.delete(m)
    for g in db.query(GeneratedImage).filter_by(talent_id=t.id).all():
        storage.delete_file(g.path)
        db.delete(g)
    db.delete(t)
    db.commit()
    return {"ok": True}


@router.post("/{talent_id}/images")
async def upload_talent_image(talent_id: int, role: str = Form("full_body"), file: UploadFile = File(...),
                              db: Session = Depends(get_db)):
    t = db.get(Talent, talent_id)
    if t is None:
        raise not_found("Không tìm thấy người mẫu")
    if role not in TALENT_ROLES:
        raise HTTPException(400, f"Loại ảnh không hợp lệ. Chọn: {', '.join(TALENT_ROLES)}")
    data = await read_upload(file, get_config().max_image_mb)
    saved = storage.save_image_bytes(data, f"talents/{talent_id}")
    has_primary = db.query(ReferenceImage).filter_by(owner_type="talent", owner_id=talent_id, is_primary=True).count()
    img = ReferenceImage(owner_type="talent", owner_id=talent_id, role=role, path=saved.rel_path,
                         width=saved.width, height=saved.height, size_bytes=saved.size_bytes,
                         original_filename=(file.filename or "")[:300], is_primary=not has_primary)
    db.add(img)
    db.commit()
    db.refresh(img)
    return ref_image_out(img)
