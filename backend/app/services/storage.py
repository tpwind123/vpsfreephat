"""Local file storage for uploads and generated media.

All paths stored in the DB are *relative* to ``data/storage`` and always use
forward slashes, so the data folder can be moved to another drive.
"""

from __future__ import annotations

import io
import logging
import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from app.config import get_config

log = logging.getLogger(__name__)

ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
ALLOWED_AUDIO_EXT = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}


class StorageError(ValueError):
    """Raised for invalid user files. Message is user-facing (Vietnamese)."""


@dataclass
class SavedImage:
    rel_path: str
    width: int
    height: int
    size_bytes: int


def storage_root() -> Path:
    return get_config().storage_dir


def abs_path(rel_path: str) -> Path:
    """Resolve a stored relative path, refusing anything outside storage."""
    root = storage_root().resolve()
    p = (root / rel_path).resolve()
    if root != p and root not in p.parents:
        raise StorageError("Đường dẫn không hợp lệ")
    return p


def rel_path(p: Path) -> str:
    return p.resolve().relative_to(storage_root().resolve()).as_posix()


def new_path(subdir: str, ext: str) -> Path:
    d = storage_root() / subdir
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{uuid.uuid4().hex}{ext}"


def save_image_bytes(data: bytes, subdir: str, min_side: int = 128) -> SavedImage:
    """Validate an uploaded image and store it as PNG/JPEG.

    - verifies it is a real JPEG/PNG/WEBP (not just by extension)
    - applies EXIF rotation so phone photos are upright
    - re-encodes (strips metadata such as GPS location)
    """
    cfg = get_config()
    if len(data) > cfg.max_image_mb * 1024 * 1024:
        raise StorageError(f"Ảnh quá lớn (tối đa {cfg.max_image_mb} MB)")
    if not data:
        raise StorageError("File rỗng")
    Image.MAX_IMAGE_PIXELS = cfg.max_image_pixels
    try:
        probe = Image.open(io.BytesIO(data))
        fmt = probe.format
        probe.verify()
        img = Image.open(io.BytesIO(data))
        img.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as e:
        raise StorageError("File không phải ảnh hợp lệ (chấp nhận JPG, PNG, WEBP)") from e
    if fmt not in ALLOWED_IMAGE_FORMATS:
        raise StorageError(f"Định dạng {fmt} không được hỗ trợ (chấp nhận JPG, PNG, WEBP)")
    img = ImageOps.exif_transpose(img)
    if img.width < min_side or img.height < min_side:
        raise StorageError(f"Ảnh quá nhỏ (tối thiểu {min_side}x{min_side} pixel)")
    has_alpha = img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info)
    if has_alpha:
        img = img.convert("RGBA")
        target = new_path(subdir, ".png")
        img.save(target, "PNG", optimize=True)
    else:
        img = img.convert("RGB")
        target = new_path(subdir, ".jpg")
        img.save(target, "JPEG", quality=95)
    return SavedImage(rel_path(target), img.width, img.height, target.stat().st_size)


def save_image_file(src: Path, subdir: str) -> SavedImage:
    """Copy an engine output file (already trusted to be an image) into storage."""
    with Image.open(src) as img:
        img.load()
        w, h = img.size
    target = new_path(subdir, src.suffix.lower() or ".png")
    shutil.copyfile(src, target)
    return SavedImage(rel_path(target), w, h, target.stat().st_size)


def save_audio_bytes(data: bytes, filename: str, subdir: str = "audio") -> str:
    cfg = get_config()
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_AUDIO_EXT:
        raise StorageError(f"Định dạng âm thanh không hỗ trợ. Chấp nhận: {', '.join(sorted(ALLOWED_AUDIO_EXT))}")
    if len(data) > cfg.max_audio_mb * 1024 * 1024:
        raise StorageError(f"File âm thanh quá lớn (tối đa {cfg.max_audio_mb} MB)")
    if not data:
        raise StorageError("File rỗng")
    target = new_path(subdir, ext)
    target.write_bytes(data)
    return rel_path(target)


def delete_file(rel: str | None) -> None:
    if not rel:
        return
    try:
        p = abs_path(rel)
        if p.is_file():
            p.unlink()
    except (StorageError, OSError) as e:  # never fail a delete because of a missing file
        log.warning("Could not delete %s: %s", rel, e)


def dir_size_bytes(path: Path) -> int:
    total = 0
    if not path.exists():
        return 0
    for p in path.rglob("*"):
        try:
            if p.is_file():
                total += p.stat().st_size
        except OSError:
            pass
    return total
