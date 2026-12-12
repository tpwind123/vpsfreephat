"""ORM models (SQLAlchemy 2.0).

Naming note: in this codebase a *Talent* is a fashion model / person
("Người mẫu" in the UI) and an *AI model* is a neural network. The two words
are kept apart on purpose to avoid confusion.

Schema changes MUST go through an Alembic migration in ``backend/migrations``.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    type_annotation_map = {dict[str, Any]: JSON, list[Any]: JSON}


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


# ---------------------------------------------------------------------------
# Projects / campaigns
# ---------------------------------------------------------------------------
class Project(TimestampMixin, Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(30), default="active")


# ---------------------------------------------------------------------------
# Talents (người mẫu) + identity profile
# ---------------------------------------------------------------------------
class Talent(TimestampMixin, Base):
    __tablename__ = "talents"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(50), default="")  # nữ / nam / ...
    notes: Mapped[str] = mapped_column(Text, default="")
    # User confirms they own / have rights to use this person's images.
    rights_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)

    identity: Mapped[Optional["IdentityProfile"]] = relationship(
        back_populates="talent", cascade="all, delete-orphan", uselist=False
    )


class IdentityProfile(TimestampMixin, Base):
    """Face Identity Lock data for one talent.

    ``face_embedding`` stays NULL until a face-recognition model is installed
    and actually computed it (Phase 2). Never filled with placeholder values.
    """

    __tablename__ = "identity_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    talent_id: Mapped[int] = mapped_column(ForeignKey("talents.id", ondelete="CASCADE"), unique=True)
    hair_style: Mapped[str] = mapped_column(String(200), default="")
    skin_tone: Mapped[str] = mapped_column(String(100), default="")
    distinguishing_features: Mapped[str] = mapped_column(Text, default="")
    face_embedding: Mapped[Optional[list[Any]]] = mapped_column(JSON, nullable=True)
    embedding_model: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    talent: Mapped[Talent] = relationship(back_populates="identity")


# ---------------------------------------------------------------------------
# Products + reference profile
# ---------------------------------------------------------------------------
class Product(TimestampMixin, Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(300))
    category: Mapped[str] = mapped_column(String(50))  # see PRODUCT_CATEGORIES
    description: Mapped[str] = mapped_column(Text, default="")
    affiliate_url: Mapped[str] = mapped_column(String(1000), default="")
    price_text: Mapped[str] = mapped_column(String(100), default="")
    tags: Mapped[list[Any]] = mapped_column(JSON, default=list)

    reference: Mapped[Optional["ProductReferenceProfile"]] = relationship(
        back_populates="product", cascade="all, delete-orphan", uselist=False
    )


class ProductReferenceProfile(TimestampMixin, Base):
    """Product Consistency Lock data, entered by the user (never invented)."""

    __tablename__ = "product_reference_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), unique=True)
    colors: Mapped[str] = mapped_column(String(300), default="")
    pattern: Mapped[str] = mapped_column(String(300), default="")
    material: Mapped[str] = mapped_column(String(300), default="")  # only if the seller states it
    logo: Mapped[str] = mapped_column(String(300), default="")
    silhouette: Mapped[str] = mapped_column(String(300), default="")  # kiểu dáng
    collar: Mapped[str] = mapped_column(String(200), default="")
    sleeves: Mapped[str] = mapped_column(String(200), default="")
    length: Mapped[str] = mapped_column(String(200), default="")
    pockets: Mapped[str] = mapped_column(String(200), default="")
    zipper: Mapped[str] = mapped_column(String(200), default="")
    buttons: Mapped[str] = mapped_column(String(200), default="")
    extra: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    # True when only a front image exists -> back side must not be asserted.
    back_view_known: Mapped[bool] = mapped_column(Boolean, default=False)

    product: Mapped[Product] = relationship(back_populates="reference")


# ---------------------------------------------------------------------------
# Images
# ---------------------------------------------------------------------------
class ReferenceImage(TimestampMixin, Base):
    """User-uploaded image attached to a talent or a product.

    owner_type: "talent" | "product"
    role (talent):  face_front | face_side | full_body | reference
    role (product): front | back | detail | flat_lay | on_model
    """

    __tablename__ = "reference_images"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_type: Mapped[str] = mapped_column(String(20), index=True)
    owner_id: Mapped[int] = mapped_column(Integer, index=True)
    role: Mapped[str] = mapped_column(String(30))
    path: Mapped[str] = mapped_column(String(500))  # relative to storage dir
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    size_bytes: Mapped[int] = mapped_column(Integer)
    original_filename: Mapped[str] = mapped_column(String(300), default="")
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)


class GeneratedImage(TimestampMixin, Base):
    """Image produced by an AI engine (e.g. virtual try-on).

    Only created after the engine actually returned a file. ``engine`` and
    ``model_key`` record exactly what produced it.
    """

    __tablename__ = "generated_images"

    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[Optional[int]] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True)
    kind: Mapped[str] = mapped_column(String(30), default="tryon")
    talent_id: Mapped[Optional[int]] = mapped_column(ForeignKey("talents.id", ondelete="SET NULL"), nullable=True)
    product_id: Mapped[Optional[int]] = mapped_column(ForeignKey("products.id", ondelete="SET NULL"), nullable=True)
    person_image_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    garment_image_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    engine: Mapped[str] = mapped_column(String(50))
    model_key: Mapped[str] = mapped_column(String(100), default="")
    workflow_key: Mapped[str] = mapped_column(String(100), default="")
    seed: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    params: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    path: Mapped[str] = mapped_column(String(500))
    width: Mapped[int] = mapped_column(Integer, default=0)
    height: Mapped[int] = mapped_column(Integer, default=0)
    favorite: Mapped[bool] = mapped_column(Boolean, default=False)


class MasterFrame(TimestampMixin, Base):
    """Master Reference Frame: the confirmed image every scene is built from.

    source: "ai_tryon"       -> from a GeneratedImage (generated_image_id set)
            "manual_upload"  -> user uploaded an image where the talent already
                                wears the product. NOT a virtual try-on result
                                and is labelled as such everywhere.
    """

    __tablename__ = "master_frames"

    id: Mapped[int] = mapped_column(primary_key=True)
    talent_id: Mapped[Optional[int]] = mapped_column(ForeignKey("talents.id", ondelete="CASCADE"), nullable=True)
    product_id: Mapped[Optional[int]] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), nullable=True)
    generated_image_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("generated_images.id", ondelete="SET NULL"), nullable=True
    )
    source: Mapped[str] = mapped_column(String(30))
    view_label: Mapped[str] = mapped_column(String(50), default="front")
    path: Mapped[str] = mapped_column(String(500))
    width: Mapped[int] = mapped_column(Integer, default=0)
    height: Mapped[int] = mapped_column(Integer, default=0)
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str] = mapped_column(Text, default="")


# ---------------------------------------------------------------------------
# Jobs, videos, scenes
# ---------------------------------------------------------------------------
class Job(TimestampMixin, Base):
    """Background task. status: queued | paused | running | completed | failed | cancelled"""

    __tablename__ = "jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    type: Mapped[str] = mapped_column(String(50), index=True)
    status: Mapped[str] = mapped_column(String(20), default="queued", index=True)
    resource: Mapped[str] = mapped_column(String(10), default="cpu")  # "gpu" | "cpu"
    title: Mapped[str] = mapped_column(String(300), default="")
    progress: Mapped[float] = mapped_column(Float, default=0.0)
    message: Mapped[str] = mapped_column(Text, default="")
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    result: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    error: Mapped[str] = mapped_column(Text, default="")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    project_id: Mapped[Optional[int]] = mapped_column(ForeignKey("projects.id", ondelete="SET NULL"), nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class GeneratedVideo(TimestampMixin, Base):
    """kind: "photo_motion" (FFmpeg camera moves on still images)
          "ai_generated" (an image-to-video AI model produced the motion)
    These two kinds are never mixed up in the UI.
    """

    __tablename__ = "generated_videos"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[Optional[int]] = mapped_column(ForeignKey("projects.id", ondelete="SET NULL"), nullable=True)
    job_id: Mapped[Optional[int]] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True)
    talent_id: Mapped[Optional[int]] = mapped_column(ForeignKey("talents.id", ondelete="SET NULL"), nullable=True)
    product_id: Mapped[Optional[int]] = mapped_column(ForeignKey("products.id", ondelete="SET NULL"), nullable=True)
    title: Mapped[str] = mapped_column(String(300), default="")
    kind: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(20), default="processing")  # processing|completed|failed
    settings: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    path: Mapped[str] = mapped_column(String(500), default="")
    thumbnail_path: Mapped[str] = mapped_column(String(500), default="")
    duration_s: Mapped[float] = mapped_column(Float, default=0.0)
    width: Mapped[int] = mapped_column(Integer, default=0)
    height: Mapped[int] = mapped_column(Integer, default=0)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    render_seconds: Mapped[float] = mapped_column(Float, default=0.0)

    scenes: Mapped[list["VideoScene"]] = relationship(
        back_populates="video", cascade="all, delete-orphan", order_by="VideoScene.order_index"
    )


class VideoScene(TimestampMixin, Base):
    __tablename__ = "video_scenes"

    id: Mapped[int] = mapped_column(primary_key=True)
    video_id: Mapped[int] = mapped_column(ForeignKey("generated_videos.id", ondelete="CASCADE"))
    order_index: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(30))  # photo_motion | ai_generated
    source_type: Mapped[str] = mapped_column(String(30))  # master_frame | reference_image | generated_image
    source_id: Mapped[int] = mapped_column(Integer)
    motion: Mapped[str] = mapped_column(String(50))
    duration_s: Mapped[float] = mapped_column(Float)
    text: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="pending")
    qc_status: Mapped[str] = mapped_column(String(20), default="NOT_CHECKED")
    path: Mapped[str] = mapped_column(String(500), default="")

    video: Mapped[GeneratedVideo] = relationship(back_populates="scenes")


class QualityReport(TimestampMixin, Base):
    """Result of a real quality check. status: PASSED | WARNING | FAILED | NEEDS_REVIEW.

    Scores are only stored when an actual metric was computed.
    """

    __tablename__ = "quality_reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    target_type: Mapped[str] = mapped_column(String(30))  # scene | video | generated_image
    target_id: Mapped[int] = mapped_column(Integer, index=True)
    status: Mapped[str] = mapped_column(String(20))
    checks: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    summary: Mapped[str] = mapped_column(Text, default="")


# ---------------------------------------------------------------------------
# AI model + workflow configuration
# ---------------------------------------------------------------------------
class ModelConfiguration(TimestampMixin, Base):
    """State of an entry of the AI model catalog on this machine."""

    __tablename__ = "model_configurations"

    id: Mapped[int] = mapped_column(primary_key=True)
    catalog_key: Mapped[str] = mapped_column(String(100), unique=True)
    selected: Mapped[bool] = mapped_column(Boolean, default=False)
    license_acknowledged: Mapped[bool] = mapped_column(Boolean, default=False)
    last_test_status: Mapped[str] = mapped_column(String(30), default="")  # ok | failed | ""
    last_test_message: Mapped[str] = mapped_column(Text, default="")
    last_test_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class WorkflowConfiguration(TimestampMixin, Base):
    """A ComfyUI workflow (API format) registered in the app.

    ``bindings`` maps logical inputs (person_image, garment_image, seed, ...)
    to ``{"node": "<id>", "field": "<input name>"}`` of the workflow JSON.
    """

    __tablename__ = "workflow_configurations"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(100), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    task: Mapped[str] = mapped_column(String(50))  # virtual_tryon | image_to_video | connection_test
    source: Mapped[str] = mapped_column(String(20), default="user")  # builtin | user
    workflow: Mapped[dict[str, Any]] = mapped_column(JSON)
    bindings: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    outputs: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    required_models: Mapped[list[Any]] = mapped_column(JSON, default=list)
    description: Mapped[str] = mapped_column(Text, default="")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    last_test_status: Mapped[str] = mapped_column(String(30), default="")
    last_test_message: Mapped[str] = mapped_column(Text, default="")
    last_test_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[Any] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class UsageLog(Base):
    __tablename__ = "usage_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    event: Mapped[str] = mapped_column(String(100), index=True)
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
