"""Tạo thumbnail cho từng phần: chọn khung hình đẹp nhất rồi chèn chữ "PHẦN X/N" + tiêu đề."""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageStat

from utils import FONT_BOLD, FONT_EXTRABOLD, run_cmd

YELLOW = (255, 214, 0)
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)


# --------------------------------------------------------------------------- Chọn khung hình

def frame_score(img: Image.Image) -> float:
    """Điểm khung hình: độ sắc nét (phương sai của ảnh biên) × hệ số độ sáng/tương phản."""
    small = img.convert("L").resize((320, int(320 * img.height / max(1, img.width)) or 180))
    stat = ImageStat.Stat(small)
    mean, std = stat.mean[0], stat.stddev[0]
    edges = small.filter(ImageFilter.FIND_EDGES)
    sharp = ImageStat.Stat(edges).var[0]
    factor = 1.0
    if mean < 40:        # quá tối
        factor *= 0.1
    elif mean < 70:
        factor *= 0.5
    if mean > 230:       # gần như trắng xoá
        factor *= 0.2
    if std < 20:         # quá phẳng / mờ (ví dụ khung chuyển cảnh)
        factor *= 0.2
    return sharp * factor


def pick_best_frame(video: str | os.PathLike, start: float, end: float, samples: int = 10) -> Image.Image | None:
    work = Path(tempfile.mkdtemp(prefix="autoclip_thumb_"))
    best, best_score = None, -1.0
    try:
        dur = max(0.1, end - start)
        for i in range(samples):
            t = start + dur * (0.05 + 0.9 * (i + 0.5) / samples)
            f = work / f"f{i:02d}.jpg"
            try:
                run_cmd(["ffmpeg", "-hide_banner", "-nostdin", "-y", "-loglevel", "error",
                         "-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1", "-q:v", "2", str(f)],
                        what="ffmpeg (lấy khung hình)")
            except Exception:
                continue
            if not f.exists():
                continue
            with Image.open(f) as im:
                im = im.convert("RGB")
                score = frame_score(im)
                if score > best_score:
                    best, best_score = im.copy(), score
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return best


# --------------------------------------------------------------------------- Vẽ thumbnail

def _cover(img: Image.Image, w: int, h: int) -> Image.Image:
    scale = max(w / img.width, h / img.height)
    im = img.resize((max(w, round(img.width * scale)), max(h, round(img.height * scale))), Image.LANCZOS)
    left, top = (im.width - w) // 2, (im.height - h) // 2
    return im.crop((left, top, left + w, top + h))


def _contain(img: Image.Image, w: int, h: int) -> Image.Image:
    scale = min(w / img.width, h / img.height)
    return img.resize((max(1, round(img.width * scale)), max(1, round(img.height * scale))), Image.LANCZOS)


def _font(path: Path, size: int) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(str(path), size)
    except OSError:
        return ImageFont.load_default(size)


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, max_w: int) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        test = (cur + " " + w).strip()
        if draw.textlength(test, font=font) <= max_w or not cur:
            cur = test
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _fit_title(draw, text, max_w, max_lines, start_size, min_size):
    size = start_size
    while size >= min_size:
        font = _font(FONT_BOLD, size)
        lines = _wrap(draw, text, font, max_w)
        if len(lines) <= max_lines and all(draw.textlength(l, font=font) <= max_w for l in lines):
            return font, lines
        size -= 4
    font = _font(FONT_BOLD, min_size)
    lines = _wrap(draw, text, font, max_w)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        while lines[-1] and draw.textlength(lines[-1] + "…", font=font) > max_w:
            lines[-1] = lines[-1][:-1]
        lines[-1] = lines[-1].rstrip() + "…"
    return font, lines


def render_thumbnail(frame: Image.Image | None, part: int, total: int, title: str, out: str | os.PathLike,
                     vertical: bool = False, vertical_style: str = "blur") -> Path:
    W, H = (1080, 1920) if vertical else (1280, 720)
    if frame is None:
        canvas = Image.new("RGB", (W, H), (25, 25, 35))
    elif vertical and vertical_style == "blur" and frame.width > frame.height:
        canvas = _cover(frame, W, H).filter(ImageFilter.GaussianBlur(30))
        canvas = Image.blend(canvas, Image.new("RGB", (W, H), BLACK), 0.25)
        fg = _contain(frame, W, H)
        canvas.paste(fg, ((W - fg.width) // 2, (H - fg.height) // 2))
    else:
        canvas = _cover(frame, W, H)

    draw = ImageDraw.Draw(canvas)
    margin = int(W * 0.05)
    max_w = W - 2 * margin

    # --- Chữ "PHẦN X/N"
    part_text = f"PHẦN {part}/{total}"
    part_size = int(H * (0.085 if vertical else 0.16))
    part_font = _font(FONT_EXTRABOLD, part_size)
    while draw.textlength(part_text, font=part_font) > max_w and part_size > 30:
        part_size -= 4
        part_font = _font(FONT_EXTRABOLD, part_size)
    part_stroke = max(3, part_size // 14)

    # --- Tiêu đề
    title = " ".join((title or "").split())
    t_font, t_lines = (None, [])
    if title:
        t_font, t_lines = _fit_title(draw, title, max_w, 4 if vertical else 3,
                                     int(H * (0.045 if vertical else 0.075)), int(H * (0.025 if vertical else 0.04)))
    t_stroke = max(2, (t_font.size // 18) if t_font else 2)

    def text_h(font, s):
        b = draw.textbbox((0, 0), s, font=font, stroke_width=0)
        return b[3] - b[1], b[1]

    ph, p_off = text_h(part_font, part_text)
    line_gap = int((t_font.size if t_font else 0) * 0.25)
    t_heights = [text_h(t_font, l) for l in t_lines] if t_font else []
    block_h = ph + (int(H * 0.03) + sum(h for h, _ in t_heights) + line_gap * (len(t_lines) - 1) if t_lines else 0)

    pad = int(H * 0.03)
    if vertical:  # khung dọc: đặt khối chữ ở khoảng 1/3 dưới, nhưng luôn nằm trọn trong ảnh
        top = min(int(H * 0.62), H - int(H * 0.08) - block_h - pad)
    else:
        top = H - margin - block_h - pad
    box = (margin - pad, top - pad, W - margin + pad, top + block_h + pad)

    # --- Nền mờ (làm mờ + tối vùng chữ) để chữ dễ đọc
    region = canvas.crop(box).filter(ImageFilter.GaussianBlur(18))
    region = Image.blend(region, Image.new("RGB", region.size, BLACK), 0.5)
    mask = Image.new("L", region.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, *region.size), radius=int(pad * 1.2), fill=255)
    canvas.paste(region, box[:2], mask)
    draw = ImageDraw.Draw(canvas)

    # --- Vẽ chữ (căn giữa, có viền đen)
    y = top - p_off
    pw = draw.textlength(part_text, font=part_font)
    draw.text(((W - pw) / 2, y), part_text, font=part_font, fill=YELLOW,
              stroke_width=part_stroke, stroke_fill=BLACK)
    y = top + ph + int(H * 0.03)
    for line, (lh, off) in zip(t_lines, t_heights):
        lw = draw.textlength(line, font=t_font)
        draw.text(((W - lw) / 2, y - off), line, font=t_font, fill=WHITE, stroke_width=t_stroke, stroke_fill=BLACK)
        y += lh + line_gap

    out = Path(out)
    canvas.save(out, "JPEG", quality=92)
    return out


def make_thumbnail(video, start, end, part, total, title, out, vertical=False, vertical_style="blur") -> Path:
    frame = pick_best_frame(video, start, end)
    return render_thumbnail(frame, part, total, title, out, vertical, vertical_style)
