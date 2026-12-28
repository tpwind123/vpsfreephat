"""Thư viện sản phẩm dùng chung."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from .. import db
from ..errors import NotFound
from ..models import CatalogProduct, Product
from ..util import new_id
from .deps import row

router = APIRouter(prefix="/api/catalog")


class CatalogIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    aliases: list[str] = []
    category: str = ""
    price: str = ""
    url: str = ""
    notes: str = ""


class ImportIn(BaseModel):
    text: str


def _apply(c: CatalogProduct, b: CatalogIn) -> None:
    for k, v in b.model_dump().items():
        setattr(c, k, [a.strip() for a in v if a.strip()] if k == "aliases" else v.strip())


@router.get("")
def list_catalog(q: str = ""):
    with db.session() as s:
        used = dict(s.execute(select(Product.catalog_id, func.count()).group_by(Product.catalog_id)).all())
        rows = [{**row(c), "used": used.get(c.id, 0)} for c in s.scalars(select(CatalogProduct).order_by(CatalogProduct.name))]
    q = q.lower()
    return [r for r in rows if q in " ".join([r["name"], *r["aliases"]]).lower()] if q else rows


@router.post("")
def create(b: CatalogIn):
    with db.session() as s:
        c = CatalogProduct(id=new_id("cat"), name=b.name)
        _apply(c, b)
        s.add(c)
        s.flush()
        return row(c)


@router.post("/import")
def bulk_import(b: ImportIn):
    """Mỗi dòng: tên | tên gọi khác (phẩy) | giá | liên kết. Dán được từ Excel (phân cách Tab)."""
    n = 0
    with db.session() as s:
        have = {x.lower() for x in s.scalars(select(CatalogProduct.name))}
        for line in b.text.splitlines():
            sep = "\t" if "\t" in line else "|"
            f = [x.strip() for x in line.split(sep)] + ["", "", ""]
            if not f[0] or f[0].lower() in have:
                continue
            have.add(f[0].lower())
            al = [a.strip() for a in f[1].split(",") if a.strip()]
            s.add(CatalogProduct(id=new_id("cat"), name=f[0][:200], aliases=al, price=f[2], url=f[3]))
            n += 1
    return {"added": n}


@router.put("/{cid}")
def update(cid: str, b: CatalogIn):
    with db.session() as s:
        c = s.get(CatalogProduct, cid)
        if c is None:
            raise NotFound("Không tìm thấy sản phẩm.")
        _apply(c, b)
        return row(c)


@router.delete("/{cid}")
def delete(cid: str):
    with db.session() as s:
        c = s.get(CatalogProduct, cid)
        if c is None:
            raise NotFound("Không tìm thấy sản phẩm.")
        s.delete(c)
    return {"ok": True}
