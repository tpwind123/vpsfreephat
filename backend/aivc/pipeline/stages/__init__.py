from ..base import Stage
from . import (  # fmt: skip
    align,
    audio,
    autocut,
    crop,
    embed,
    frames,
    objects,
    ocr,
    scenes,
    score,
    segment,
    subtitle,
    tracking,
    transcribe,
    validate,
)

STAGES: list[Stage] = [
    validate.STAGE,
    audio.STAGE,
    scenes.STAGE,
    frames.STAGE,
    objects.STAGE,
    ocr.STAGE,
    transcribe.STAGE,  # sau OCR: chữ trên màn hình giúp nghe đúng tên sản phẩm
    embed.STAGE,
    tracking.STAGE,
    align.STAGE,
    segment.STAGE,
    score.STAGE,
    autocut.STAGE,
    subtitle.STAGE,
    crop.STAGE,
]
