"""Dựng clip bằng FFmpeg cho xem trước và xuất file, có bộ nhớ đệm theo nội dung."""

from __future__ import annotations

import re
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select

from .. import db, ffmpeg
from ..config import ASSETS_DIR, ExportSettings, Settings, SubtitleStyle, paths
from ..errors import AppError, NotFound
from ..jobs.control import JobContext
from ..models import Clip, Export, Product, Project
from ..pipeline import smartcrop
from ..pipeline.base import project_dir
from ..pipeline.runner import project_settings
from ..pipeline.subtitles import to_ass, to_srt
from ..util import is_within, new_id, read_json, safe_filename, sha256_file, stable_hash

RENDER_VERSION = 1


@dataclass
class Job:
    clip: dict
    project: dict
    settings: Settings


def load(clip_id: str) -> Job:
    with db.session() as s:
        c = s.get(Clip, clip_id)
        if c is None:
            raise NotFound("Clip không còn tồn tại.")
        p = s.get(Project, c.project_id)
        assert p is not None
        prod = s.get(Product, c.product_id) if c.product_id else None
        clip = {k: getattr(c, k) for k in ("id", "title", "start", "end", "cues", "crop", "style")}
        clip["product"] = prod.name if prod else "Chưa phân loại"
        proj = {"id": p.id, "name": p.name, "source": p.source_path, "media": p.media_info, "fp": p.source_fingerprint}
        return Job(clip, proj, project_settings(p))


def ensure_crop(j: Job, aspect: str, ctl=None) -> dict:
    """Tính lại khung khi người dùng đổi điểm cắt hoặc tỉ lệ; ngoài ra dùng lại kết quả cũ."""
    crop = dict(j.clip["crop"] or {"mode": "auto"})
    mode = crop.get("mode", "auto")
    v = j.project["media"]["video"]
    a, b = j.clip["start"], j.clip["end"]
    if mode == "fit" or aspect == "source":
        return {"mode": mode if aspect != "source" else "auto", "axis": "x", "frac": 1.0, "keys": [[0.0, 0.5]]}
    axis, frac = smartcrop.geometry(v["width"], v["height"], aspect)
    if mode in ("center", "manual"):
        pos = 0.5 if mode == "center" else float(crop.get("x", 0.5))
        return {"mode": mode, "axis": axis, "frac": round(frac, 5), "keys": [[0.0, round(pos, 4)]]}
    if crop.get("range") == [round(a, 3), round(b, 3)] and crop.get("aspect") == aspect and crop.get("keys"):
        return crop
    art = project_dir(j.project["id"]) / "artifacts"
    try:
        objects = read_json(art / "objects" / "data.json")["frames"]
        cuts = read_json(art / "scenes" / "data.json")["cuts"]
    except (OSError, KeyError):
        objects, cuts = [], []
    crop = {"mode": "auto", **smartcrop.compute(Path(j.project["source"]), j.project["media"], a, b, aspect, objects, cuts, ctl)}
    with db.session() as s:
        if c := s.get(Clip, j.clip["id"]):
            c.crop = crop
    return crop


def output_size(media: dict, aspect: str, height: int) -> tuple[int, int]:
    v = media["video"]
    ratio = v["width"] / v["height"] if aspect == "source" else smartcrop.ASPECTS[aspect]
    if ratio > 1:  # "height" là cạnh dài
        w, h = height, round(height / ratio)
    else:
        w, h = round(height * ratio), height
    return w - w % 2, h - h % 2


def build_spec(j: Job, exp: ExportSettings, *, preview: bool, ctl=None) -> dict:
    """Mọi thứ ảnh hưởng tới điểm ảnh/âm thanh. Tên, thẻ, ghi chú cố ý không nằm ở đây."""
    aspect = exp.aspect
    style = SubtitleStyle.model_validate({**j.settings.subtitle.model_dump(), **(j.clip["style"] or {})})
    crop = ensure_crop(j, aspect, ctl)
    w, h = output_size(j.project["media"], aspect, 960 if preview else exp.height)
    burn = exp.burn_subtitles and style.enabled and bool(j.clip["cues"])
    return {
        "v": RENDER_VERSION,
        "source": j.project["fp"],
        "start": j.clip["start"],
        "end": j.clip["end"],
        "size": [w, h],
        "fps": exp.fps,
        "crop": {k: crop[k] for k in ("mode", "axis", "frac", "keys")},
        "cues": j.clip["cues"] if burn else [],
        "style": style.model_dump() if burn else None,
        "audio": bool(j.project["media"].get("audio")),
        "normalize": exp.normalize_audio,
        "quality": ["ultrafast", 28] if preview else [exp.preset, exp.crf],
        "encoder": "x264" if preview else exp.encoder,
    }


def video_filter(spec: dict) -> str:
    w, h = spec["size"]
    c = spec["crop"]
    if c["mode"] == "fit":
        chain = (
            f"[0:v]split[a][b];[a]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},boxblur=24:2,eq=brightness=-0.08[bg];"
            f"[b]scale={w}:{h}:force_original_aspect_ratio=decrease[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2"
        )
    else:
        pos = smartcrop.expression(c["keys"])
        f = min(1.0, c["frac"])
        if c["axis"] == "x":
            crop = f"crop=w='trunc(iw*{f}/2)*2':h=ih:x='clip(({pos})*iw-ow/2,0,iw-ow)':y=0"
        else:
            crop = f"crop=w=iw:h='trunc(ih*{f}/2)*2':x=0:y='clip(({pos})*ih-oh/2,0,ih-oh)'"
        chain = f"[0:v]{crop},scale={w}:{h}:flags=bicubic"
    chain += f",setsar=1,fps={spec['fps']}"
    if spec["cues"]:
        # Đường dẫn tương đối (cwd = thư mục tạm) nên không vướng ký tự ":" và "\" của Windows.
        chain += ",ass=sub.ass:fontsdir=fonts"
    return chain + ",format=yuv420p[v]"


def render(spec: dict, source: Path, out: Path, *, ctl=None, on_progress=None, log=lambda _: None) -> None:
    dur = spec["end"] - spec["start"]
    if dur < 0.3:
        raise AppError("Clip quá ngắn để dựng.", code="bad_range")
    if not source.is_file():
        raise AppError("Không tìm thấy video gốc.", code="source_missing", hint=str(source))
    out.parent.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(out.parent).free < max(200 << 20, int(dur * 3_000_000)):
        raise AppError("Ổ đĩa sắp đầy, không thể dựng clip.", code="disk_full", hint=str(out.parent))
    part = out.with_name(out.stem + ".part.mp4")
    with tempfile.TemporaryDirectory(prefix="aivc-") as td:
        tmp = Path(td)
        if spec["cues"]:
            style = SubtitleStyle.model_validate(spec["style"])
            (tmp / "sub.ass").write_text(to_ass(spec["cues"], style, *spec["size"]), "utf-8")
            shutil.copytree(ASSETS_DIR / "fonts", tmp / "fonts")
        args = ["-ss", f"{spec['start']:.3f}", "-t", f"{dur:.3f}", "-i", str(source)]
        graph = video_filter(spec)
        if spec["audio"]:
            af = ["aresample=async=1:first_pts=0"]
            if spec["normalize"]:
                af.append("loudnorm=I=-14:TP=-1.5:LRA=11")
            af += ["aresample=48000", "afade=t=in:d=0.03", f"afade=t=out:st={max(0, dur - 0.06):.3f}:d=0.06"]
            graph += f";[0:a:0]{','.join(af)}[a]"
        else:
            args += ["-f", "lavfi", "-t", f"{dur:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
            graph += ";[1:a]anull[a]"
        args += ["-filter_complex", graph, "-map", "[v]", "-map", "[a]", "-t", f"{dur:.3f}"]
        preset, crf = spec["quality"]
        x264 = ["-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-profile:v", "high"]
        nvenc = ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", str(crf + 1), "-b:v", "0", "-profile:v", "high"]
        tail = ["-c:a", "aac", "-b:a", "160k", "-ac", "2", "-movflags", "+faststart", str(part.resolve())]
        use_nv = spec["encoder"] == "nvenc" or (spec["encoder"] == "auto" and ffmpeg.nvenc_available())
        try:
            try:
                ffmpeg.run([*args, *(nvenc if use_nv else x264), *tail], ctl=ctl, duration=dur, on_progress=on_progress, cwd=tmp)
            except AppError as e:
                if not use_nv or e.code == "disk_full":
                    raise
                log(f"NVENC lỗi, chuyển sang x264: {e.hint}")
                ffmpeg.run([*args, *x264, *tail], ctl=ctl, duration=dur, on_progress=on_progress, cwd=tmp)
            info = ffmpeg.media_info(part)
            if not info["video"] or not info["audio"] or abs(info["duration"] - dur) > 0.5:
                raise AppError("File dựng ra không hợp lệ.", code="bad_output", hint=f"Độ dài {info['duration']:.2f}s, cần {dur:.2f}s")
            part.replace(out)
        finally:
            part.unlink(missing_ok=True)


# ---- xem trước ------------------------------------------------------------
def preview_path(project_id: str, clip_id: str, fp: str) -> Path:
    return project_dir(project_id) / "previews" / f"{clip_id}-{fp}.mp4"


def run_preview(ctx: JobContext) -> dict:
    j = load(ctx.payload["clip_id"])
    exp = j.settings.export
    spec = build_spec(j, exp, preview=True, ctl=ctx.ctl)
    fp = stable_hash(spec)
    out = preview_path(j.project["id"], j.clip["id"], fp)
    reused = out.is_file()
    if not reused:
        render(spec, Path(j.project["source"]), out, ctl=ctx.ctl, on_progress=lambda p: ctx.report(p, message="Dựng bản xem trước"))
        for old in out.parent.glob(f"{j.clip['id']}-*.mp4"):
            if old != out:
                try:
                    old.unlink()
                except OSError:  # đang được phát trên Windows
                    pass
    with db.session() as s:
        if c := s.get(Clip, j.clip["id"]):
            c.preview_fp = fp
    return {"clip_id": j.clip["id"], "fingerprint": fp, "reused": reused}


# ---- xuất file --------------------------------------------------------------
def unique_path(p: Path) -> Path:
    i, q = 2, p
    while q.exists():
        q = p.with_name(f"{p.stem} ({i}){p.suffix}")
        i += 1
    return q


def run_export(ctx: JobContext) -> dict:
    """Xuất hàng loạt trong một tác vụ. Clip lỗi không chặn các clip còn lại; chạy lại chỉ làm phần chưa xong."""
    ids: list[str] = ctx.payload["clip_ids"]
    overrides = ctx.payload.get("settings") or {}
    root = Path(ctx.payload.get("dir") or paths().exports)
    results, errors = [], []
    for n, cid in enumerate(ids):
        ctx.checkpoint()

        def prog(p: float, n=n) -> None:
            ctx.report((n + p) / len(ids), stage="export", message=f"Xuất clip {n + 1}/{len(ids)}")

        try:
            results.append(_export_one(ctx, cid, overrides, root, prog))
        except AppError as e:
            if e.code in ("disk_full", "source_missing", "permission", "ffmpeg_missing"):
                raise
            ctx.log(f"Clip {cid} lỗi: {e.message} {e.hint}")
            errors.append({"clip_id": cid, "error": e.message})
        prog(1.0)
    if errors and not results:
        raise AppError("Không xuất được clip nào.", code="export_failed", hint=errors[0]["error"])
    return {"exports": results, "errors": errors, "dir": str(root)}


def _export_one(ctx: JobContext, clip_id: str, overrides: dict, root: Path, prog) -> dict:
    j = load(clip_id)
    exp = ExportSettings.model_validate({**j.settings.export.model_dump(), **overrides})
    spec = build_spec(j, exp, preview=False, ctl=ctx.ctl)
    fp = stable_hash(spec)
    folder = root / safe_filename(j.project["name"], 60) / safe_filename(j.clip["product"], 60)
    folder.mkdir(parents=True, exist_ok=True)
    want = folder / f"{safe_filename(j.clip['title'] or j.clip['product'], 90)}.mp4"
    if not is_within(want, root):
        raise AppError("Tên file xuất không hợp lệ.")
    with db.session() as s:
        rows = list(s.scalars(select(Export).where(Export.fingerprint == fp).order_by(Export.created_at.desc())))
    alive = [r for r in rows if Path(r.path).is_file() and Path(r.path).stat().st_size == r.size]
    same = re.compile(re.escape(want.stem) + r"( \(\d+\))?$")
    mine = next((r for r in alive if r.clip_id == clip_id and Path(r.path).parent == folder and same.match(Path(r.path).stem)), None)
    prior = mine or next(iter(alive), None)
    reused = prior is not None
    if mine:
        out, digest = Path(mine.path), mine.sha256
    else:
        out = unique_path(want)
        if prior:
            shutil.copy2(prior.path, out)
            digest = prior.sha256
        else:
            render(spec, Path(j.project["source"]), out, ctl=ctx.ctl, on_progress=prog, log=ctx.log)
            digest = sha256_file(out)
    srt = out.with_suffix(".srt")
    if exp.write_srt and j.clip["cues"]:
        srt.write_text(to_srt(j.clip["cues"]), "utf-8-sig")  # BOM để phần mềm Windows nhận đúng tiếng Việt
    else:
        srt = None
    if mine:
        with db.session() as s:
            s.get(Export, mine.id).srt_path = str(srt or "")
        return {"export_id": mine.id, "clip_id": clip_id, "path": str(out), "reused": True}
    with db.session() as s:
        row = Export(
            id=new_id("exp"), project_id=j.project["id"], clip_id=clip_id, job_id=ctx.job["id"], title=j.clip["title"],
            path=str(out), srt_path=str(srt or ""), fingerprint=fp, sha256=digest, size=out.stat().st_size, reused=reused,
            settings=exp.model_dump(),
        )  # fmt: skip
        s.add(row)
    return {"export_id": row.id, "clip_id": clip_id, "path": str(out), "reused": reused}


def run_proxy(ctx: JobContext) -> dict:
    """Bản 480p của video gốc cho trình xem khi codec gốc không phát được trong giao diện."""
    assert ctx.project_id
    with db.session() as s:
        p = s.get(Project, ctx.project_id)
        if p is None:
            raise NotFound("Không tìm thấy dự án.")
        src, dur = Path(p.source_path), p.duration
    out = project_dir(ctx.project_id) / "proxy.mp4"
    part = out.with_name("proxy.part.mp4")
    try:
        ffmpeg.run(
            ["-i", str(src), "-map", "0:v:0", "-map", "0:a:0?", "-vf", "scale=-2:'min(480,ih)',format=yuv420p", "-c:v", "libx264",
             "-preset", "ultrafast", "-crf", "30", "-g", "60", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", str(part)],
            ctl=ctx.ctl, duration=dur, on_progress=lambda p: ctx.report(p, message="Tạo bản xem nhẹ"),
        )  # fmt: skip
        part.replace(out)
    finally:
        part.unlink(missing_ok=True)
    return {"path": str(out)}
