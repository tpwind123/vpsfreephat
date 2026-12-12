"""Video creation: Photo Motion (FFmpeg) and AI image-to-video (ComfyUI).

Pipeline (both kinds):
    scenes  ->  one MP4 per scene  ->  join (cut or xfade)  ->  add audio  ->  final MP4 + thumbnail

Scene clips are cached by a signature of their inputs, so a retry only
re-renders scenes that changed or failed ("không tạo lại toàn bộ video").
"""

from __future__ import annotations

import hashlib
import json
import logging
import random
import shutil
import time
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.db.database import session_scope
from app.db.models import GeneratedImage, GeneratedVideo, MasterFrame, ReferenceImage, VideoScene, WorkflowConfiguration
from app.services import ffmpeg as ff
from app.services import settings_service, storage
from app.services.jobs import JobContext, UserFacingError, job_handler

log = logging.getLogger(__name__)

DURATIONS = (5, 10, 15, 30, 60)

# AI motion presets (used as prompts for image-to-video models)
AI_MOTIONS = {
    "catwalk": "walks confidently toward the camera like on a runway catwalk",
    "walk": "walks naturally with a relaxed pace",
    "turn": "slowly turns around to show the outfit from different sides",
    "side_turn": "turns slightly to the side, showing the profile of the outfit",
    "pose": "strikes a few elegant fashion poses, subtle movements",
    "showcase": "presents the outfit, gently smoothing the clothes with her hands",
    "touch_fabric": "lightly touches the fabric of the garment to show its texture",
    "hand_present": "gestures with an open hand to present the outfit",
    "approach": "takes a few steps toward the camera",
    "step_back": "takes a step back from the camera",
}
AI_STYLES = {
    "natural": "natural, candid lighting",
    "luxury": "luxurious, elegant studio lighting",
    "fashion": "high fashion editorial look",
    "dynamic": "energetic and dynamic",
    "gentle": "soft, gentle and calm mood",
    "professional": "clean professional commercial look",
}
# Official negative prompt of the Wan 2.2 template (kept verbatim)
WAN_NEGATIVE = ("色调艳丽，过曝，静态，细节模糊不清，字幕，风格，作品，画作，画面，静止，整体发灰，最差质量，低质量，JPEG压缩残留，"
                "丑陋的，残缺的，多余的手指，画得不好的手部，画得不好的脸部，畸形的，毁容的，形态畸形的肢体，手指融合，"
                "静止不动的画面，杂乱的背景，三条腿，背景人很多，倒着走")
WAN_SIZES = {
    "9:16": {"draft": (480, 832), "standard": (704, 1280), "high": (704, 1280)},
    "1:1": {"draft": (512, 512), "standard": (704, 704), "high": (704, 704)},
    "16:9": {"draft": (832, 480), "standard": (1280, 704), "high": (1280, 704)},
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def resolve_source(db: Session, source_type: str, source_id: int) -> tuple[str, dict[str, Any]]:
    """Return (relative storage path, info) for an image used in a scene."""
    if source_type == "master_frame":
        row = db.get(MasterFrame, source_id)
        if row is None:
            raise UserFacingError(f"Master frame #{source_id} không tồn tại")
        return row.path, {"talent_id": row.talent_id, "product_id": row.product_id}
    if source_type == "reference_image":
        row = db.get(ReferenceImage, source_id)
        if row is None:
            raise UserFacingError(f"Ảnh #{source_id} không tồn tại")
        return row.path, {}
    if source_type == "generated_image":
        row = db.get(GeneratedImage, source_id)
        if row is None:
            raise UserFacingError(f"Ảnh AI #{source_id} không tồn tại")
        return row.path, {}
    raise UserFacingError(f"Loại nguồn ảnh không hợp lệ: {source_type}")


def scene_durations(n: int, total: float, transition: str, t: float) -> list[float]:
    if n < 1:
        raise UserFacingError("Cần ít nhất 1 cảnh")
    overlap = t if transition != "none" and n > 1 else 0.0
    d = (total + (n - 1) * overlap) / n
    if d < max(1.5, overlap + 0.5):
        raise UserFacingError(
            f"Quá nhiều cảnh cho {total:g} giây (mỗi cảnh chỉ còn {d:.1f}s). Hãy giảm số cảnh hoặc tăng thời lượng."
        )
    return [round(d, 3)] * n


def _signature(*parts: Any) -> str:
    return hashlib.sha1(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()[:12]


def create_video(db: Session, *, kind: str, title: str, scenes: list[dict[str, Any]], settings: dict[str, Any],
                 talent_id: int | None, product_id: int | None, project_id: int | None) -> GeneratedVideo:
    if kind not in ("photo_motion", "ai_generated"):
        raise UserFacingError("Loại video không hợp lệ")
    if not scenes:
        raise UserFacingError("Hãy chọn ít nhất một ảnh cho video")
    if len(scenes) > 20:
        raise UserFacingError("Tối đa 20 cảnh mỗi video")
    for s in scenes:  # validate sources exist now, not later in the worker
        resolve_source(db, s["source_type"], int(s["source_id"]))
    video = GeneratedVideo(kind=kind, title=title[:300], settings=settings, status="queued",
                           talent_id=talent_id, product_id=product_id, project_id=project_id)
    db.add(video)
    db.flush()
    for i, s in enumerate(scenes):
        db.add(VideoScene(video_id=video.id, order_index=i, kind=kind, source_type=s["source_type"],
                          source_id=int(s["source_id"]), motion=s["motion"], duration_s=0,
                          text=(s.get("text") or "")[:300]))
    db.commit()
    db.refresh(video)
    return video


# ---------------------------------------------------------------------------
# Shared tail: join scenes + audio + thumbnail
# ---------------------------------------------------------------------------
def _finish(ctx: JobContext, paths: ff.FFmpegPaths, video_id: int, clips: list[Path], durations: list[float],
            settings: dict[str, Any], work: Path, t0: float) -> dict[str, Any]:
    transition = settings.get("transition", "fade")
    t = float(settings.get("transition_duration", 0.5))
    quality = settings.get("quality", "standard")
    preset, crf = ff.ENCODE[quality]
    body = work / "body.mp4"
    ctx.progress(82, "Đang ghép các cảnh", force=True)
    if len(clips) == 1 or transition == "none":
        listfile = work / "concat.txt"
        listfile.write_text("".join(f"file '{c.as_posix()}'\n" for c in clips), encoding="utf-8")
        ff.run(paths, ["-f", "concat", "-safe", "0", "-i", str(listfile), "-c", "copy", str(body)],
               should_cancel=ctx.is_cancelled, register_cancel=ctx.on_cancel)
        total = sum(durations)
    else:
        graph, total = ff.xfade_filter(durations, transition, t)
        args: list[str] = []
        for c in clips:
            args += ["-i", str(c)]
        args += ["-filter_complex", graph, "-map", "[out]", "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
                 "-pix_fmt", "yuv420p", str(body)]
        ff.run(paths, args, expected_duration=total, should_cancel=ctx.is_cancelled, register_cancel=ctx.on_cancel,
               on_progress=lambda f: ctx.progress(82 + 8 * f, "Đang ghép các cảnh"))

    final = work / "final.mp4"
    music, voice = settings.get("music_path"), settings.get("voice_path")
    if music or voice:
        ctx.progress(90, "Đang thêm âm thanh", force=True)
        args = ["-i", str(body)]
        idx = 1
        music_idx = voice_idx = None
        if music:
            args += ["-stream_loop", "-1", "-i", str(storage.abs_path(music))]
            music_idx, idx = idx, idx + 1
        if voice:
            args += ["-i", str(storage.abs_path(voice))]
            voice_idx = idx
        graph = ff.audio_filter(total, music_idx, float(settings.get("music_volume", 0.35)),
                                voice_idx, float(settings.get("voice_volume", 1.0)))
        args += ["-filter_complex", graph, "-map", "0:v", "-map", "[aout]", "-c:v", "copy", "-c:a", "aac",
                 "-b:a", "192k", "-t", f"{total:.3f}", "-movflags", "+faststart", str(final)]
        ff.run(paths, args, expected_duration=total, should_cancel=ctx.is_cancelled, register_cancel=ctx.on_cancel)
    else:
        ff.run(paths, ["-i", str(body), "-c", "copy", "-movflags", "+faststart", str(final)],
               should_cancel=ctx.is_cancelled, register_cancel=ctx.on_cancel)

    thumb = work / "thumb.jpg"
    ff.run(paths, ["-ss", f"{min(1.0, total / 2):.2f}", "-i", str(final), "-frames:v", "1", "-q:v", "3", str(thumb)])
    info = ff.probe(paths, final)
    with session_scope() as db:
        video = db.get(GeneratedVideo, video_id)
        video.path = storage.rel_path(final)
        video.thumbnail_path = storage.rel_path(thumb)
        video.duration_s = round(info["duration"], 2)
        video.width, video.height = info["width"], info["height"]
        video.size_bytes = final.stat().st_size
        video.render_seconds = round(time.monotonic() - t0, 1)
        video.status = "completed"
    return {"video_id": video_id, "duration_s": round(info["duration"], 2), "path": storage.rel_path(final),
            "has_audio": info["has_audio"]}


def _load(video_id: int) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    with session_scope() as db:
        video = db.get(GeneratedVideo, video_id)
        if video is None:
            raise UserFacingError("Video không tồn tại (có thể đã bị xóa)")
        video.status = "processing"
        scenes = []
        for s in video.scenes:
            path, _ = resolve_source(db, s.source_type, s.source_id)
            scenes.append({"id": s.id, "path": path, "motion": s.motion, "text": s.text, "index": s.order_index})
        app_settings = settings_service.get_all(db)
        return dict(video.settings), scenes, app_settings


def _mark_failed(video_id: int) -> None:
    with session_scope() as db:
        v = db.get(GeneratedVideo, video_id)
        if v is not None and v.status != "completed":
            v.status = "failed"


def _set_scene(scene_id: int, **fields: Any) -> None:
    with session_scope() as db:
        s = db.get(VideoScene, scene_id)
        if s is not None:
            for k, v in fields.items():
                setattr(s, k, v)


# ---------------------------------------------------------------------------
# Photo Motion job
# ---------------------------------------------------------------------------
@job_handler("video.photo_motion", resource="cpu")
def photo_motion_job(ctx: JobContext) -> dict[str, Any]:
    video_id = int(ctx.payload["video_id"])
    t0 = time.monotonic()
    try:
        vs, scenes, app = _load(video_id)
        paths = ff.require(app["ffmpeg_path"])
        aspect, quality = vs.get("aspect_ratio", "9:16"), vs.get("quality", "standard")
        w, h = ff.resolution(aspect, quality)
        fps = int(vs.get("fps") or app["default_fps"])
        preset, crf = ff.ENCODE[quality]
        intensity = ff.INTENSITY.get(vs.get("intensity", "medium"), 0.15)
        durations = scene_durations(len(scenes), float(vs.get("duration", 15)), vs.get("transition", "fade"),
                                    float(vs.get("transition_duration", 0.5)))
        logo = storage.abs_path(vs["logo_path"]) if vs.get("logo_path") else None
        work = storage.storage_root() / "videos" / str(video_id)
        work.mkdir(parents=True, exist_ok=True)
        clips = []
        for i, sc in enumerate(scenes):
            d = durations[i]
            sig = _signature(sc["path"], sc["motion"], intensity, d, w, h, fps, sc["text"], vs.get("logo_path"), quality)
            clip = work / f"scene_{i:02d}_{sig}.mp4"
            _set_scene(sc["id"], duration_s=d, status="rendering")
            if not clip.exists():  # cached from a previous attempt otherwise
                overlay = None
                if sc["text"] or logo:
                    overlay = ff.render_overlay(w, h, sc["text"], work / f"overlay_{i:02d}.png", logo)
                graph, _ = ff.scene_filter(w, h, fps, d, sc["motion"], intensity, overlay is not None)
                args = ["-i", str(storage.abs_path(sc["path"]))]
                if overlay is not None:
                    args += ["-loop", "1", "-framerate", str(fps), "-t", f"{d:.3f}", "-i", str(overlay)]
                tmp = clip.with_suffix(".part.mp4")
                args += ["-filter_complex", graph, "-map", "[out]", "-t", f"{d:.3f}", "-r", str(fps),
                         "-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-pix_fmt", "yuv420p", "-an", str(tmp)]
                base = 80 * i / len(scenes)
                ff.run(paths, args, expected_duration=d, should_cancel=ctx.is_cancelled, register_cancel=ctx.on_cancel,
                       on_progress=lambda f, b=base, n=i: ctx.progress(b + 80 * f / len(scenes),
                                                                       f"Đang dựng cảnh {n + 1}/{len(scenes)}"))
                tmp.replace(clip)
            _set_scene(sc["id"], status="completed", path=storage.rel_path(clip))
            clips.append(clip)
        return _finish(ctx, paths, video_id, clips, durations, vs, work, t0)
    except Exception:
        _mark_failed(video_id)
        raise


# ---------------------------------------------------------------------------
# AI image-to-video job (ComfyUI)
# ---------------------------------------------------------------------------
def build_ai_prompt(motion: str, style: str, camera: str, extra: str = "") -> str:
    action = AI_MOTIONS.get(motion)
    if action is None:
        raise UserFacingError(f"Chuyển động AI không hợp lệ: {motion}")
    parts = [
        f"A fashion model {action}.",
        AI_STYLES.get(style, AI_STYLES["natural"]) + ".",
        "Keep exactly the same face, hairstyle and identity as the first frame.",
        "The outfit stays identical: same colors, same pattern, same logo, same cut and details.",
        f"Camera: {camera}." if camera else "Camera: stable, steady shot.",
        "Smooth, natural, realistic motion, high detail.",
    ]
    if extra.strip():
        parts.append(extra.strip()[:300])
    return " ".join(parts)


@job_handler("video.ai_i2v", resource="gpu")
def ai_video_job(ctx: JobContext) -> dict[str, Any]:
    from app.services.comfyui_client import ComfyUIClient
    from app.services.workflows import apply_bindings

    video_id = int(ctx.payload["video_id"])
    t0 = time.monotonic()
    try:
        vs, scenes, app = _load(video_id)
        paths = ff.require(app["ffmpeg_path"])
        with session_scope() as db:
            wfrow = db.query(WorkflowConfiguration).filter_by(key=vs["workflow_key"]).first()
            if wfrow is None or wfrow.task != "image_to_video":
                raise UserFacingError("Workflow Image-to-Video chưa được cấu hình")
            workflow, bindings, outputs = wfrow.workflow, wfrow.bindings, wfrow.outputs
        src_fps = int(outputs.get("fps", 24))
        aspect, quality = vs.get("aspect_ratio", "9:16"), vs.get("quality", "standard")
        w, h = ff.resolution(aspect, quality)
        fps = int(vs.get("fps") or app["default_fps"])
        preset, crf = ff.ENCODE[quality]
        gen_w, gen_h = WAN_SIZES[aspect][quality]
        per_scene = float(vs.get("scene_duration", 5))
        frames = min(121, max(17, int(per_scene * src_fps) // 4 * 4 + 1))  # model needs 4n+1 frames
        durations = [round(frames / src_fps, 3)] * len(scenes)
        client = ComfyUIClient(app["comfyui_url"])
        work = storage.storage_root() / "videos" / str(video_id)
        work.mkdir(parents=True, exist_ok=True)
        clips = []
        for i, sc in enumerate(scenes):
            seed = int(vs.get("seed") or random.randint(1, 2**31 - 1)) + i
            prompt = build_ai_prompt(sc["motion"], vs.get("style", "natural"), vs.get("camera", ""), vs.get("extra_prompt", ""))
            sig = _signature(sc["path"], prompt, seed, gen_w, gen_h, frames, w, h, fps, sc["text"], quality, vs["workflow_key"])
            clip = work / f"ai_scene_{i:02d}_{sig}.mp4"
            _set_scene(sc["id"], duration_s=durations[i], status="rendering")
            if not clip.exists():
                base = 85 * i / len(scenes)
                ctx.progress(base, f"Cảnh {i + 1}/{len(scenes)}: gửi ảnh tới ComfyUI", force=True)
                name = client.upload_image(storage.abs_path(sc["path"]))
                wf = apply_bindings(workflow, bindings, {
                    "start_image": name, "prompt": prompt, "negative_prompt": WAN_NEGATIVE, "seed": seed,
                    "width": gen_w, "height": gen_h, "length": frames,
                })
                outs = client.run_workflow(
                    wf, should_cancel=ctx.is_cancelled,
                    on_progress=lambda p, m, b=base, n=i: ctx.progress(b + 0.75 * p * 85 / 100 / len(scenes),
                                                                       f"Cảnh {n + 1}/{len(scenes)} (AI): {m}"))
                frame_files = [o for o in outs if o.kind == "images"]
                if not frame_files:
                    raise UserFacingError("ComfyUI chạy xong nhưng không trả về khung hình nào")
                fdir = work / f"frames_{i:02d}"
                shutil.rmtree(fdir, ignore_errors=True)
                fdir.mkdir()
                for k, of in enumerate(sorted(frame_files, key=lambda o: o.filename)):
                    client.download_output(of, fdir / f"f_{k:05d}.png")
                overlay = ff.render_overlay(w, h, sc["text"], work / f"overlay_ai_{i:02d}.png") if sc["text"] else None
                vf = (f"[0:v]fps={fps},scale={w}:{h}:force_original_aspect_ratio=decrease,"
                      f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1[mv]")
                args = ["-framerate", str(src_fps), "-i", str(fdir / "f_%05d.png")]
                if overlay is not None:
                    args += ["-loop", "1", "-framerate", str(fps), "-t", f"{durations[i]:.3f}", "-i", str(overlay)]
                    vf += ";[1:v]format=rgba[ov];[mv][ov]overlay=0:0:shortest=1,format=yuv420p[out]"
                else:
                    vf += ";[mv]format=yuv420p[out]"
                tmp = clip.with_suffix(".part.mp4")
                ff.run(paths, args + ["-filter_complex", vf, "-map", "[out]", "-c:v", "libx264", "-preset", preset,
                                      "-crf", str(crf), "-pix_fmt", "yuv420p", "-an", str(tmp)],
                       should_cancel=ctx.is_cancelled, register_cancel=ctx.on_cancel)
                tmp.replace(clip)
                shutil.rmtree(fdir, ignore_errors=True)
            # Quality control (face/product consistency) is Phase 2: we do NOT invent a score.
            _set_scene(sc["id"], status="completed", path=storage.rel_path(clip), qc_status="NOT_CHECKED")
            clips.append(clip)
        if app.get("memory_saver"):
            client.free_memory()
        return _finish(ctx, paths, video_id, clips, durations, {**vs, "fps": fps}, work, t0)
    except Exception:
        _mark_failed(video_id)
        raise
