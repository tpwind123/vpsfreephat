"""Lược đồ SQLite."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from .util import now


class Base(DeclarativeBase):
    type_annotation_map = {dict[str, Any]: JSON, list[Any]: JSON}


class Project(Base):
    __tablename__ = "projects"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str]
    status: Mapped[str] = mapped_column(default="new")  # new|analyzing|ready|error
    source_path: Mapped[str]
    source_managed: Mapped[bool] = mapped_column(default=False)  # app tự tải/sao chép vào workspace
    source_fingerprint: Mapped[str] = mapped_column(default="")
    source_size: Mapped[int] = mapped_column(default=0)
    duration: Mapped[float] = mapped_column(default=0)
    media_info: Mapped[dict[str, Any]] = mapped_column(default=dict)
    settings: Mapped[dict[str, Any]] = mapped_column(default=dict)
    catalog_ids: Mapped[list[Any]] = mapped_column(default=list)
    created_at: Mapped[datetime] = mapped_column(default=now)
    updated_at: Mapped[datetime] = mapped_column(default=now, onupdate=now)

    stages: Mapped[list[StageRun]] = relationship(cascade="all, delete-orphan")
    products: Mapped[list[Product]] = relationship(cascade="all, delete-orphan")
    segments: Mapped[list[Segment]] = relationship(cascade="all, delete-orphan")
    clips: Mapped[list[Clip]] = relationship(cascade="all, delete-orphan")


class StageRun(Base):
    __tablename__ = "stage_runs"
    __table_args__ = (UniqueConstraint("project_id", "stage"),)
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    stage: Mapped[str]
    status: Mapped[str] = mapped_column(default="pending")  # pending|running|done|error|skipped
    input_hash: Mapped[str] = mapped_column(default="")
    metrics: Mapped[dict[str, Any]] = mapped_column(default=dict)
    error: Mapped[str] = mapped_column(default="")
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]


class CatalogProduct(Base):
    """Thư viện sản phẩm dùng chung giữa các dự án."""

    __tablename__ = "catalog_products"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str]
    aliases: Mapped[list[Any]] = mapped_column(default=list)
    category: Mapped[str] = mapped_column(default="")
    price: Mapped[str] = mapped_column(default="")
    url: Mapped[str] = mapped_column(default="")
    notes: Mapped[str] = mapped_column(default="")
    created_at: Mapped[datetime] = mapped_column(default=now)
    updated_at: Mapped[datetime] = mapped_column(default=now, onupdate=now)


class Product(Base):
    __tablename__ = "products"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    catalog_id: Mapped[str | None] = mapped_column(ForeignKey("catalog_products.id", ondelete="SET NULL"))
    name: Mapped[str]
    key: Mapped[str] = mapped_column(default="")  # khóa chuẩn hóa để ghép lại khi phân tích lần sau
    aliases: Mapped[list[Any]] = mapped_column(default=list)
    status: Mapped[str] = mapped_column(default="suggested")  # suggested|needs_review|confirmed|rejected
    source: Mapped[str] = mapped_column(default="auto")  # auto|catalog|manual
    confidence: Mapped[float] = mapped_column(default=0)
    evidence: Mapped[dict[str, Any]] = mapped_column(default=dict)
    thumb_time: Mapped[float] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(default=now)


class Segment(Base):
    __tablename__ = "segments"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    product_id: Mapped[str | None] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"))
    start: Mapped[float]
    end: Mapped[float]
    confidence: Mapped[float] = mapped_column(default=0)
    needs_review: Mapped[bool] = mapped_column(default=False)
    locked: Mapped[bool] = mapped_column(default=False)  # người dùng đã xác nhận/chỉnh
    evidence: Mapped[dict[str, Any]] = mapped_column(default=dict)


class Clip(Base):
    __tablename__ = "clips"
    __table_args__ = (Index("ix_clips_project_product", "project_id", "product_id"),)
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    product_id: Mapped[str | None] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(default="")
    tags: Mapped[list[Any]] = mapped_column(default=list)
    start: Mapped[float]
    end: Mapped[float]
    score: Mapped[float] = mapped_column(default=0)
    score_parts: Mapped[dict[str, Any]] = mapped_column(default=dict)
    status: Mapped[str] = mapped_column(default="draft")  # draft|approved|rejected
    needs_review: Mapped[bool] = mapped_column(default=False)
    user_edited: Mapped[bool] = mapped_column(default=False)
    text: Mapped[str] = mapped_column(default="")
    cues: Mapped[list[Any]] = mapped_column(default=list)  # [{start,end,text}] tính từ đầu clip
    cues_edited: Mapped[bool] = mapped_column(default=False)
    crop: Mapped[dict[str, Any]] = mapped_column(default=dict)
    style: Mapped[dict[str, Any]] = mapped_column(default=dict)
    preview_fp: Mapped[str] = mapped_column(default="")
    created_at: Mapped[datetime] = mapped_column(default=now)
    updated_at: Mapped[datetime] = mapped_column(default=now, onupdate=now)


class Export(Base):
    __tablename__ = "exports"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    project_id: Mapped[str | None] = mapped_column(ForeignKey("projects.id", ondelete="SET NULL"), index=True)
    clip_id: Mapped[str | None] = mapped_column(ForeignKey("clips.id", ondelete="SET NULL"))
    job_id: Mapped[str | None]
    title: Mapped[str] = mapped_column(default="")
    path: Mapped[str] = mapped_column(default="")
    srt_path: Mapped[str] = mapped_column(default="")
    fingerprint: Mapped[str] = mapped_column(default="", index=True)
    sha256: Mapped[str] = mapped_column(default="")
    size: Mapped[int] = mapped_column(default=0)
    reused: Mapped[bool] = mapped_column(default=False)
    settings: Mapped[dict[str, Any]] = mapped_column(default=dict)
    created_at: Mapped[datetime] = mapped_column(default=now)


class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    kind: Mapped[str]
    title: Mapped[str] = mapped_column(default="")
    project_id: Mapped[str | None] = mapped_column(ForeignKey("projects.id", ondelete="SET NULL"), index=True)
    payload: Mapped[dict[str, Any]] = mapped_column(default=dict)
    # queued|running|paused|interrupted|done|error|cancelled
    status: Mapped[str] = mapped_column(default="queued", index=True)
    progress: Mapped[float] = mapped_column(default=0)
    stage: Mapped[str] = mapped_column(default="")
    message: Mapped[str] = mapped_column(default="")
    error: Mapped[str] = mapped_column(default="")
    error_code: Mapped[str] = mapped_column(default="")
    hint: Mapped[str] = mapped_column(default="")
    attempts: Mapped[int] = mapped_column(default=0)
    degrade: Mapped[int] = mapped_column(default=0)  # số bậc đã hạ cấu hình do thiếu bộ nhớ
    result: Mapped[dict[str, Any]] = mapped_column(default=dict)
    created_at: Mapped[datetime] = mapped_column(default=now)
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
