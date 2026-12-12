"""FFmpeg integration: detection, probing, Photo Motion rendering, concat, audio.

Photo Motion Video = real camera moves (zoom / pan) rendered by FFmpeg on
still images. It is NOT AI-generated motion and is always labelled as such.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from app.config import PROJECT_ROOT
from app.services.jobs import JobCancelled, UserFacingError

log = logging.getLogger(__name__)
IS_WINDOWS = sys.platform.startswith("win")
_NO_WINDOW = 0x08000000 if IS_WINDOWS else 0

RESOLUTIONS = {
    "9:16": {"draft": (540, 960), "standard": (720, 1280), "high": (1080, 1920)},
    "1:1": {"draft": (540, 540), "standard": (720, 720), "high": (1080, 1080)},
    "16:9": {"draft": (960, 540), "standard": (1280, 720), "high": (1920, 1080)},
}
ENCODE = {  # preset, crf
    "draft": ("veryfast", 26),
    "standard": ("medium", 21),
    "high": ("slow", 18),
}
MOTIONS = {
    "zoom_in": "Zoom in (tiến gần)",
    "zoom_out": "Zoom out (lùi xa)",
    "pan_left": "Lia trái",
    "pan_right": "Lia phải",
    "pan_up": "Lia lên",
    "pan_down": "Lia xuống",
    "ken_burns": "Ken Burns (zoom vào phần trên)",
    "static": "Đứng yên",
}
TRANSITIONS = {
    "none": "Cắt thẳng",
    "fade": "Mờ dần",
    "dissolve": "Hòa tan",
    "slideleft": "Trượt trái",
    "slideright": "Trượt phải",
    "wipeleft": "Quét trái",
    "circleopen": "Mở tròn",
}
INTENSITY = {"low": 0.08, "medium": 0.15, "high": 0.25}


@dataclass
class FFmpegPaths:
    ffmpeg: str
    ffprobe: str
    version: str


def _candidates(custom: str) -> list[str]:
    cands = []
    exe = "ffmpeg.exe" if IS_WINDOWS else "ffmpeg"
    if custom:
        c = Path(custom).expanduser()
        if c.is_dir():  # user picked the folder instead of ffmpeg.exe
            cands += [str(c / exe), str(c / "bin" / exe)]
        else:
            cands.append(str(c))
    cands.append(str(PROJECT_ROOT / "tools" / "ffmpeg" / "bin" / exe))
    found = shutil.which("ffmpeg")
    if found:
        cands.append(found)
    if IS_WINDOWS and os.environ.get("LOCALAPPDATA"):
        # winget (Gyan.FFmpeg) puts links here; PATH only updates for new terminals
        cands.append(str(Path(os.environ["LOCALAPPDATA"]) / "Microsoft" / "WinGet" / "Links" / exe))
    return cands


def locate(custom_path: str = "") -> FFmpegPaths | None:
    for cand in _candidates(custom_path):
        p = Path(cand)
        if not p.is_file():
            continue
        probe = p.with_name("ffprobe.exe" if IS_WINDOWS else "ffprobe")
        if not probe.is_file():
            probe_found = shutil.which("ffprobe")
            if not probe_found:
                continue
            probe = Path(probe_found)
        try:
            out = subprocess.run([str(p), "-hide_banner", "-version"], capture_output=True, text=True,
                                 timeout=10, creationflags=_NO_WINDOW)
        except (OSError, subprocess.SubprocessError):
            continue
        if out.returncode == 0:
            first = out.stdout.splitlines()[0] if out.stdout else "ffmpeg"
            return FFmpegPaths(str(p), str(probe), first)
    return None


def require(custom_path: str = "") -> FFmpegPaths:
    paths = locate(custom_path)
    if paths is None:
        raise UserFacingError(
            "Chưa tìm thấy FFmpeg. Chạy lại setup.bat (tự cài FFmpeg) hoặc đặt ffmpeg.exe vào thư mục tools\\ffmpeg\\bin, "
            "hoặc khai báo đường dẫn trong Cài đặt."
        )
    return paths


def probe(paths: FFmpegPaths, file: Path) -> dict:
    out = subprocess.run(
        [paths.ffprobe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(file)],
        capture_output=True, text=True, timeout=60, creationflags=_NO_WINDOW, encoding="utf-8", errors="replace",
    )
    if out.returncode != 0:
        raise UserFacingError(f"Không đọc được file media {file.name}: {out.stderr.strip()[:300]}")
    data = json.loads(out.stdout)
    v = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    a = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    return {
        "duration": float(data.get("format", {}).get("duration") or 0),
        "width": int(v["width"]) if v else 0,
        "height": int(v["height"]) if v else 0,
        "has_audio": a is not None,
        "has_video": v is not None,
    }


_TIME_RE = re.compile(r"out_time_(?:us|ms)=(\d+)")


def run(paths: FFmpegPaths, args: list[str], *, expected_duration: float = 0,
        on_progress: Callable[[float], None] | None = None,
        should_cancel: Callable[[], bool] | None = None,
        register_cancel: Callable[[Callable[[], None]], None] | None = None) -> None:
    """Run ffmpeg with machine-readable progress; kill it on cancel."""
    cmd = [paths.ffmpeg, "-hide_banner", "-nostdin", "-y", "-loglevel", "error", "-progress", "pipe:1", *args]
    log.debug("ffmpeg %s", " ".join(cmd))
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            encoding="utf-8", errors="replace", creationflags=_NO_WINDOW)
    stderr_chunks: list[str] = []

    def drain_stderr() -> None:
        assert proc.stderr is not None
        for line in proc.stderr:
            stderr_chunks.append(line)

    t = threading.Thread(target=drain_stderr, daemon=True)
    t.start()
    if register_cancel:
        register_cancel(lambda: proc.kill())
    cancelled = False
    assert proc.stdout is not None
    for line in proc.stdout:
        m = _TIME_RE.search(line)
        if m and expected_duration > 0 and on_progress:
            # ffmpeg reports out_time_ms in microseconds as well (historical quirk)
            on_progress(min(1.0, int(m.group(1)) / 1_000_000 / expected_duration))
        if should_cancel and should_cancel():
            cancelled = True
            proc.kill()
            break
    proc.wait()
    t.join(timeout=5)
    if cancelled:
        raise JobCancelled()
    if proc.returncode != 0:
        err = "".join(stderr_chunks).strip()[-800:]
        raise UserFacingError(f"FFmpeg lỗi (mã {proc.returncode}): {err or 'không có thông tin'}")


# ---------------------------------------------------------------------------
# Filter builders (pure functions -> easy to unit test)
# ---------------------------------------------------------------------------
def _ease(n_frames: int) -> str:
    """Smooth 0..1 progress over the scene (cosine ease-in-out) for zoompan."""
    n = max(1, n_frames - 1)
    return f"(0.5-0.5*cos(PI*min(on/{n},1)))"


def zoompan_expr(motion: str, intensity: float, n_frames: int) -> tuple[str, str, str]:
    if motion not in MOTIONS:
        raise UserFacingError(f"Chuyển động không hợp lệ: {motion}")
    k = max(0.0, min(0.5, intensity))
    p = _ease(n_frames)
    cx, cy = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    if motion == "zoom_in":
        return f"1+{k}*{p}", cx, cy
    if motion == "zoom_out":
        return f"1+{k}*(1-{p})", cx, cy
    if motion == "pan_left":
        return f"{1 + k}", f"(iw-iw/zoom)*(1-{p})", cy
    if motion == "pan_right":
        return f"{1 + k}", f"(iw-iw/zoom)*{p}", cy
    if motion == "pan_up":
        return f"{1 + k}", cx, f"(ih-ih/zoom)*(1-{p})"
    if motion == "pan_down":
        return f"{1 + k}", cx, f"(ih-ih/zoom)*{p}"
    if motion == "ken_burns":  # slow zoom toward the upper third (face / neckline)
        return f"1+{k}*{p}", cx, f"(ih-ih/zoom)*0.3*{p}"
    return "1", "0", "0"  # static


def scene_filter(w: int, h: int, fps: int, duration: float, motion: str, intensity: float,
                 has_overlay: bool) -> tuple[str, int]:
    """Filter graph for one scene. Input 0 = still image, input 1 = overlay PNG (optional).

    The image is fitted inside a 2x canvas with a blurred copy as background
    (so a 3:4 photo fills a 9:16 frame without black bars), then zoompan moves
    the camera. Working at 2x reduces zoompan's integer-rounding jitter.
    """
    n_frames = max(2, int(round(duration * fps)))
    W2, H2 = w * 2, h * 2
    z, x, y = zoompan_expr(motion, intensity, n_frames)
    g = (
        f"[0:v]format=rgb24,split=2[a][b];"
        f"[a]scale={W2}:{H2}:force_original_aspect_ratio=increase,crop={W2}:{H2},boxblur=40:2,eq=brightness=-0.08[bg];"
        f"[b]scale={W2}:{H2}:force_original_aspect_ratio=decrease[fg];"
        f"[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1[canvas];"
        f"[canvas]zoompan=z='{z}':x='{x}':y='{y}':d={n_frames}:s={w}x{h}:fps={fps}[mv]"
    )
    if has_overlay:
        g += (f";[1:v]format=rgba,fade=t=in:st=0.3:d=0.5:alpha=1[ov];"
              f"[mv][ov]overlay=0:0:shortest=1,format=yuv420p[out]")
    else:
        g += ";[mv]format=yuv420p[out]"
    return g, n_frames


def xfade_filter(durations: list[float], transition: str, t: float) -> tuple[str, float]:
    """Chain xfade between N inputs. Returns (filter, total_duration)."""
    if transition not in TRANSITIONS or transition == "none":
        raise ValueError("xfade needs a real transition")
    parts, prev, acc = [], "[0:v]", durations[0]
    for i in range(1, len(durations)):
        offset = acc - t
        out = f"[x{i}]" if i < len(durations) - 1 else "[out]"
        parts.append(f"{prev}[{i}:v]xfade=transition={transition}:duration={t}:offset={offset:.3f}{out}")
        prev = out
        acc = offset + durations[i]
    return ";".join(parts), acc


def audio_filter(total: float, music_idx: int | None, music_volume: float,
                 voice_idx: int | None, voice_volume: float) -> str:
    chains, labels = [], []
    if music_idx is not None:
        fade_st = max(0.0, total - 1.5)
        chains.append(f"[{music_idx}:a]atrim=0:{total:.3f},asetpts=PTS-STARTPTS,volume={music_volume:.2f},"
                      f"afade=t=in:st=0:d=0.5,afade=t=out:st={fade_st:.3f}:d=1.5[mus]")
        labels.append("[mus]")
    if voice_idx is not None:
        chains.append(f"[{voice_idx}:a]atrim=0:{total:.3f},asetpts=PTS-STARTPTS,volume={voice_volume:.2f}[voc]")
        labels.append("[voc]")
    if not labels:
        raise ValueError("no audio")
    if len(labels) == 1:
        chains.append(f"{labels[0]}apad=whole_dur={total:.3f}[aout]")
    else:
        chains.append(f"{''.join(labels)}amix=inputs={len(labels)}:duration=longest:normalize=0,"
                      f"apad=whole_dur={total:.3f}[aout]")
    return ";".join(chains)


# ---------------------------------------------------------------------------
# Text / logo overlay rendered with Pillow (full Unicode, Vietnamese OK)
# ---------------------------------------------------------------------------
FONT_CANDIDATES = [
    str(PROJECT_ROOT / "backend" / "assets" / "fonts" / "custom.ttf"),
    os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "segoeuib.ttf"),
    os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "arialbd.ttf"),
    os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "arial.ttf"),
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
]


def find_font() -> str | None:
    return next((f for f in FONT_CANDIDATES if Path(f).is_file()), None)


def render_overlay(w: int, h: int, text: str, out: Path, logo: Path | None = None,
                   position: str = "bottom") -> Path:
    from PIL import Image, ImageDraw, ImageFont

    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    text = (text or "").strip()
    if text:
        font_path = find_font()
        size = max(18, int(min(w, h) * 0.055))
        font = ImageFont.truetype(font_path, size) if font_path else ImageFont.load_default(size=size)
        max_w = int(w * 0.84)
        lines: list[str] = []
        for para in text.splitlines():
            words, cur = para.split(), ""
            for word in words:
                trial = f"{cur} {word}".strip()
                if draw.textlength(trial, font=font) <= max_w or not cur:
                    cur = trial
                else:
                    lines.append(cur)
                    cur = word
            if cur:
                lines.append(cur)
        lines = lines[:4]
        line_h = int(size * 1.3)
        block_h = line_h * len(lines)
        # bottom position keeps clear of TikTok/Reels buttons (~ last 18% of the frame)
        top = int(h * 0.64) - block_h // 2 if position == "bottom" else int(h * 0.12)
        pad = int(size * 0.5)
        widest = max(draw.textlength(line, font=font) for line in lines) if lines else 0
        box = [(w - widest) / 2 - pad, top - pad, (w + widest) / 2 + pad, top + block_h + pad * 0.6]
        draw.rounded_rectangle(box, radius=pad, fill=(0, 0, 0, 150))
        for i, line in enumerate(lines):
            lw = draw.textlength(line, font=font)
            draw.text(((w - lw) / 2, top + i * line_h), line, font=font, fill=(255, 255, 255, 255))
    if logo is not None and logo.is_file():
        with Image.open(logo) as lg:
            lg = lg.convert("RGBA")
            target_w = int(w * 0.18)
            ratio = target_w / lg.width
            lg = lg.resize((target_w, max(1, int(lg.height * ratio))))
            margin = int(w * 0.04)
            canvas.alpha_composite(lg, (w - lg.width - margin, margin))
    canvas.save(out, "PNG")
    return out


def resolution(aspect: str, quality: str) -> tuple[int, int]:
    try:
        return RESOLUTIONS[aspect][quality]
    except KeyError as e:
        raise UserFacingError(f"Tỉ lệ/chất lượng không hợp lệ: {aspect} / {quality}") from e
