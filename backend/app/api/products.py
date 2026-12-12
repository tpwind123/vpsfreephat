"""Product Library: products + reference profile + images."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.common import master_frame_out, not_found, read_upload, ref_image_out
from app.config import get_config
from app.db.database import get_db
from app.db.models import GeneratedImage, MasterFrame, Product, ProductReferenceProfile, ReferenceImage
from app.services import storage

router = APIRouter(prefix="/api/products", tags=["products"])

PRODUCT_CATEGORIES = {
    "ao_thun": "Áo thun", "ao_so_mi": "Áo sơ mi", "ao_khoac": "Áo khoác", "vay": "Váy / đầm", "quan": "Quần",
    "do_the_thao": "Đồ thể thao", "thoi_trang_nu": "Thời trang nữ (khác)", "thoi_trang_nam": "Thời trang nam (khác)",
    "giay_dep": "Giày dép", "tui_xach": "Túi xách", "phu_kien": "Phụ kiện",
}
PRODUCT_ROLES = {"front": "Mặt trước", "back": "Mặt sau", "detail": "Chi tiết", "flat_lay": "Ảnh trải phẳng",
                 "on_model": "Ảnh mặc trên người"}
REF_FIELDS = ("colors", "pattern", "material", "logo", "silhouette", "collar", "sleeves", "length", "pockets",
              "zipper", "buttons")


class ReferenceIn(BaseModel):
    colors: str = Field(default="", max_length=300)
    pattern: str = Field(default="", max_length=300)
    material: str = Field(default="", max_length=300)
    logo: str = Field(default="", max_length=300)
    silhouette: str = Field(default="", max_length=300)
    collar: str = Field(default="", max_length=200)
    sleeves: str = Field(default="", max_length=200)
    length: str = Field(default="", max_length=200)
    pockets: str = Field(default="", max_length=200)
    zipper: str = Field(default="", max_length=200)
    buttons: str = Field(default="", max_length=200)


class ProductIn(BaseModel):
    name: str = Field(min_length=1, max_length=300)
    category: str
    description: str = Field(default="", max_length=10000)
    affiliate_url: str = Field(default="", max_length=1000)
    price_text: str = Field(default="", max_length=100)
    tags: list[str] = Field(default_factory=list, max_length=30)
    reference: ReferenceIn = Field(default_factory=ReferenceIn)


class ProductPatch(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=300)
    category: Optional[str] = None
    description: Optional[str] = Field(default=None, max_length=10000)
    affiliate_url: Optional[str] = Field(default=None, max_length=1000)
    price_text: Optional[str] = Field(default=None, max_length=100)
    tags: Optional[list[str]] = None
    reference: Optional[ReferenceIn] = None


def _check_category(c: str) -> None:
    if c not in PRODUCT_CATEGORIES:
        raise HTTPException(400, "Danh mục sản phẩm không hợp lệ")


def _check_url(u: str) -> None:
    if u and not (u.startswith("http://") or u.startswith("https://")):
        raise HTTPException(400, "Link affiliate phải bắt đầu bằng http:// hoặc https://")


def product_out(db: Session, p: Product, detail: bool = False) -> dict:
    imgs = db.query(ReferenceImage).filter_by(owner_type="product", owner_id=p.id).order_by(ReferenceImage.id).all()
    primary = next((i for i in imgs if i.is_primary), imgs[0] if imgs else None)
    ref = p.reference
    roles = {i.role for i in imgs}
    out = {"id": p.id, "name": p.name, "category": p.category, "category_label": PRODUCT_CATEGORIES.get(p.category, p.category),
           "description": p.description, "affiliate_url": p.affiliate_url, "price_text": p.price_text, "tags": p.tags or [],
           "image_count": len(imgs), "cover_url": ref_image_out(primary)["url"] if primary else None,
           "reference": {f: getattr(ref, f) if ref else "" for f in REF_FIELDS},
           "back_view_known": "back" in roles,
           "created_at": p.created_at.isoformat() if p.created_at else None}
    if detail:
        out["images"] = [ref_image_out(i) for i in imgs]
        out["master_frames"] = [master_frame_out(m) for m in
                                db.query(MasterFrame).filter_by(product_id=p.id).order_by(MasterFrame.id.desc()).all()]
        out["warnings"] = [] if "back" in roles else [
            "Chỉ có ảnh mặt trước: ứng dụng sẽ không khẳng định thiết kế mặt sau. Hãy tải ảnh mặt sau nếu video có cảnh xoay người."
        ]
    return out


@router.get("/categories")
def categories():
    return {"categories": PRODUCT_CATEGORIES, "roles": PRODUCT_ROLES}


@router.get("")
def list_products(q: str = "", category: str = "", db: Session = Depends(get_db)):
    query = db.query(Product)
    if q:
        like = f"%{q}%"
        query = query.filter(or_(Product.name.ilike(like), Product.description.ilike(like)))
    if category:
        query = query.filter(Product.category == category)
    return [product_out(db, p) for p in query.order_by(Product.id.desc()).all()]


@router.post("")
def create_product(body: ProductIn, db: Session = Depends(get_db)):
    _check_category(body.category)
    _check_url(body.affiliate_url)
    p = Product(name=body.name.strip(), category=body.category, description=body.description,
                affiliate_url=body.affiliate_url, price_text=body.price_text, tags=[t[:50] for t in body.tags])
    p.reference = ProductReferenceProfile(**body.reference.model_dump())
    db.add(p)
    db.commit()
    db.refresh(p)
    return product_out(db, p, detail=True)


@router.get("/{product_id}")
def get_product(product_id: int, db: Session = Depends(get_db)):
    p = db.get(Product, product_id)
    if p is None:
        raise not_found("Không tìm thấy sản phẩm")
    return product_out(db, p, detail=True)


@router.patch("/{product_id}")
def update_product(product_id: int, body: ProductPatch, db: Session = Depends(get_db)):
    p = db.get(Product, product_id)
    if p is None:
        raise not_found("Không tìm thấy sản phẩm")
    data = body.model_dump(exclude_unset=True)
    if "category" in data:
        _check_category(data["category"])
    if "affiliate_url" in data:
        _check_url(data["affiliate_url"])
    for k in ("name", "category", "description", "affiliate_url", "price_text", "tags"):
        if k in data and data[k] is not None:
            setattr(p, k, data[k])
    if body.reference is not None:
        if p.reference is None:
            p.reference = ProductReferenceProfile()
        for k, v in body.reference.model_dump().items():
            setattr(p.reference, k, v)
    db.commit()
    return product_out(db, p, detail=True)


@router.delete("/{product_id}")
def delete_product(product_id: int, db: Session = Depends(get_db)):
    p = db.get(Product, product_id)
    if p is None:
        raise not_found("Không tìm thấy sản phẩm")
    for img in db.query(ReferenceImage).filter_by(owner_type="product", owner_id=p.id).all():
        storage.delete_file(img.path)
        db.delete(img)
    for m in db.query(MasterFrame).filter_by(product_id=p.id).all():
        if m.source == "manual_upload":
            storage.delete_file(m.path)
        db.delete(m)
    for g in db.query(GeneratedImage).filter_by(product_id=p.id).all():
        storage.delete_file(g.path)
        db.delete(g)
    db.delete(p)
    db.commit()
    return {"ok": True}


@router.post("/{product_id}/images")
async def upload_product_image(product_id: int, role: str = Form("front"), file: UploadFile = File(...),
                               db: Session = Depends(get_db)):
    p = db.get(Product, product_id)
    if p is None:
        raise not_found("Không tìm thấy sản phẩm")
    if role not in PRODUCT_ROLES:
        raise HTTPException(400, f"Loại ảnh không hợp lệ. Chọn: {', '.join(PRODUCT_ROLES)}")
    data = await read_upload(file, get_config().max_image_mb)
    saved = storage.save_image_bytes(data, f"products/{product_id}")
    has_primary = db.query(ReferenceImage).filter_by(owner_type="product", owner_id=product_id, is_primary=True).count()
    img = ReferenceImage(owner_type="product", owner_id=product_id, role=role, path=saved.rel_path,
                         width=saved.width, height=saved.height, size_bytes=saved.size_bytes,
                         original_filename=(file.filename or "")[:300], is_primary=not has_primary)
    db.add(img)
    if role == "back" and p.reference is not None:
        p.reference.back_view_known = True
    db.commit()
    db.refresh(img)
    return ref_image_out(img)
