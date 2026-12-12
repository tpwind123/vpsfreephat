"""Video Generator: Photo Motion (FFmpeg) + AI image-to-video (ComfyUI)."""

from __future__ import annotations

import shutil
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.common import job_out, not_found, video_out
from app.db.database import get_db
from app.db.models import GeneratedVideo, WorkflowConfiguration
from app.services import ffmpeg as ff
from app.services import jobs, model_catalog, settings_service, storage, video_service

router = APIRouter(prefix="/api/videos", tags=["videos"])


class SceneIn(BaseModel):
    source_type: Literal["master_frame", "reference_image", "generated_image"]
    source_id: int
    motion: str = Field(max_length=50)
    text: str = Field(default="", max_length=300)


class VideoRequest(BaseModel):
    kind: Literal["photo_motion", "ai_generated"] = "photo_motion"
    title: str = Field(default="", max_length=300)
    talent_id: Optional[int] = None
    product_id: Optional[int] = None
    project_id: Optional[int] = None
    aspect_ratio: Literal["9:16", "1:1", "16:9"] = "9:16"
    quality: Literal["draft", "standard", "high"] = "standard"
    duration: int = 15
    transition: str = "fade"
    transition_duration: float = Field(default=0.5, ge=0.2, le=1.5)
    intensity: Literal["low", "medium", "high"] = "medium"
    fps: Optional[int] = Field(default=None, ge=15, le=60)
    music_path: Optional[str] = None
    music_volume: float = Field(default=0.35, ge=0.0, le=2.0)
    voice_path: Optional[str] = None
    voice_volume: float = Field(default=1.0, ge=0.0, le=2.0)
    logo_path: Optional[str] = None
    # AI video only
    workflow_key: Optional[str] = None
    style: str = "natural"
    camera: str = Field(default="", max_length=200)
    extra_prompt: str = Field(default="", max_length=300)
    scene_duration: float = Field(default=5.0, ge=1.0, le=5.0)
    seed: Optional[int] = Field(default=None, ge=0, le=2**31 - 1)
    scenes: list[SceneIn] = Field(min_length=1, max_length=20)


def ai_status(db: Session) -> dict:
    """Is AI video usable right now? Never claims yes without the files being there."""
    rows = db.query(WorkflowConfiguration).filter_by(task="image_to_video", enabled=True).all()
    workflows = []
    for wf in rows:
        problems = []
        for key in wf.required_models:
            entry = model_catalog.get_entry(key)
            if entry is None:
                continue
            st = model_catalog.install_status(db, entry)
            if st["state"] != "installed":
                problems.append(f"{entry['name']}: {'chưa cài đủ file' if st['state'] != 'unknown' else st.get('reason', '')}")
            gate = model_catalog.license_gate(db, entry)
            if not gate["allowed"]:
                problems.append(f"{entry['name']}: {gate['reason']}")
        workflows.append({"key": wf.key, "name": wf.name, "ready": not problems, "problems": problems,
                          "last_test": wf.last_test_status})
    ready = [w for w in workflows if w["ready"]]
    return {"available": bool(ready), "workflows": workflows,
            "status_label": "SẴN SÀNG (thử nghiệm)" if ready else "CHƯA ĐƯỢC CẤU HÌNH",
            "reason": "" if ready else "Chưa có model Image-to-Video nào được cài đặt đầy đủ. Xem Model Manager."}


@router.get("/options")
def options(db: Session = Depends(get_db)):
    return {
        "durations": video_service.DURATIONS,
        "aspect_ratios": list(ff.RESOLUTIONS.keys()),
        "qualities": {"draft": "Nháp (nhanh)", "standard": "Tiêu chuẩn", "high": "Cao"},
        "resolutions": ff.RESOLUTIONS,
        "motions": ff.MOTIONS,
        "transitions": ff.TRANSITIONS,
        "intensities": {"low": "Nhẹ", "medium": "Vừa", "high": "Mạnh"},
        "ai": {**ai_status(db), "motions": {k: k for k in video_service.AI_MOTIONS},
               "styles": {k: k for k in video_service.AI_STYLES}},
        "ffmpeg": bool(ff.locate(settings_service.get(db, "ffmpeg_path"))),
        "defaults": {k: settings_service.get(db, k) for k in ("default_aspect_ratio", "default_quality", "default_fps")},
    }


def _check_media(rel: Optional[str], prefix: str) -> None:
    if not rel:
        return
    if not rel.startswith(prefix + "/"):
        raise HTTPException(400, "File đính kèm không hợp lệ")
    try:
        if not storage.abs_path(rel).is_file():
            raise HTTPException(400, "File đính kèm không tồn tại")
    except storage.StorageError:
        raise HTTPException(400, "File đính kèm không hợp lệ")


@router.post("")
def create_video(body: VideoRequest, db: Session = Depends(get_db)):
    _check_media(body.music_path, "audio")
    _check_media(body.voice_path, "audio")
    _check_media(body.logo_path, "logos")
    if body.transition not in ff.TRANSITIONS:
        raise HTTPException(400, "Hiệu ứng chuyển cảnh không hợp lệ")
    if body.kind == "photo_motion":
        if body.duration not in video_service.DURATIONS:
            raise HTTPException(400, "Thời lượng phải là 5, 10, 15, 30 hoặc 60 giây")
        for s in body.scenes:
            if s.motion not in ff.MOTIONS:
                raise HTTPException(400, f"Chuyển động camera không hợp lệ: {s.motion}")
        video_service.scene_durations(len(body.scenes), body.duration, body.transition, body.transition_duration)
        if not ff.locate(settings_service.get(db, "ffmpeg_path")):
            raise HTTPException(400, "Chưa cài FFmpeg – xem trang Hướng dẫn")
        job_type = "video.photo_motion"
    else:
        status = ai_status(db)
        wf = next((w for w in status["workflows"] if w["key"] == body.workflow_key), None)
        if wf is None:
            raise HTTPException(400, "Hãy chọn workflow Image-to-Video")
        if not wf["ready"]:
            raise HTTPException(400, "AI Video CHƯA ĐƯỢC CẤU HÌNH: " + "; ".join(wf["problems"]))
        for s in body.scenes:
            if s.motion not in video_service.AI_MOTIONS:
                raise HTTPException(400, f"Chuyển động AI không hợp lệ: {s.motion}")
        if body.style not in video_service.AI_STYLES:
            raise HTTPException(400, "Phong cách không hợp lệ")
        job_type = "video.ai_i2v"
    settings = body.model_dump(exclude={"scenes", "title", "talent_id", "product_id", "project_id", "kind"})
    video = video_service.create_video(
        db, kind=body.kind, title=body.title or ("Video Photo Motion" if body.kind == "photo_motion" else "Video AI"),
        scenes=[s.model_dump() for s in body.scenes], settings=settings, talent_id=body.talent_id,
        product_id=body.product_id, project_id=body.project_id)
    job = jobs.enqueue(db, job_type, {"video_id": video.id}, title=f"Video #{video.id}: {video.title}",
                       project_id=body.project_id)
    video.job_id = job.id
    db.commit()
    return {"video": video_out(video, with_scenes=True), "job": job_out(job)}


@router.get("")
def list_videos(kind: Optional[str] = None, status: Optional[str] = None, db: Session = Depends(get_db)):
    q = db.query(GeneratedVideo)
    if kind:
        q = q.filter(GeneratedVideo.kind == kind)
    if status:
        q = q.filter(GeneratedVideo.status == status)
    return [video_out(v) for v in q.order_by(GeneratedVideo.id.desc()).limit(500).all()]


@router.get("/{video_id}")
def get_video(video_id: int, db: Session = Depends(get_db)):
    v = db.get(GeneratedVideo, video_id)
    if v is None:
        raise not_found("Không tìm thấy video")
    return video_out(v, with_scenes=True)


@router.get("/{video_id}/download")
def download(video_id: int, db: Session = Depends(get_db)):
    v = db.get(GeneratedVideo, video_id)
    if v is None or not v.path:
        raise not_found("Video chưa sẵn sàng")
    p = storage.abs_path(v.path)
    if not p.is_file():
        raise not_found("File video không tồn tại")
    safe = "".join(c for c in (v.title or "video") if c.isalnum() or c in " -_")[:60].strip() or "video"
    return FileResponse(p, media_type="video/mp4", filename=f"{safe}-{v.id}.mp4")


@router.delete("/{video_id}")
def delete_video(video_id: int, db: Session = Depends(get_db)):
    v = db.get(GeneratedVideo, video_id)
    if v is None:
        raise not_found("Không tìm thấy video")
    if v.status in ("queued", "processing"):
        raise HTTPException(400, "Video đang được xử lý. Hãy hủy tác vụ trước khi xóa.")
    shutil.rmtree(storage.storage_root() / "videos" / str(v.id), ignore_errors=True)
    db.delete(v)
    db.commit()
    return {"ok": True}
