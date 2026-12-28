"""SUBTITLE – sinh phụ đề cho từng clip, bỏ qua clip người dùng đã sửa tay."""

from sqlalchemy import select

from ... import db
from ...models import Clip
from ..base import ProjectCtx, Stage
from ..subtitles import build_cues, max_chars


def run(ctx: ProjectCtx, report):
    words = ctx.load("transcribe")["words"]
    wide = ctx.settings.export.aspect == "16:9"
    n = 0
    with db.session() as s:
        for c in s.scalars(select(Clip).where(Clip.project_id == ctx.project_id, ~Clip.cues_edited)):
            c.cues = build_cues(words, c.start, c.end, max_chars(ctx.settings.subtitle, wide))
            n += len(c.cues)
    ctx.save("subtitle", {"cues": n})
    return {"cues": n}


STAGE = Stage(
    "subtitle", "Tạo phụ đề", run, deps=("autocut",), weight=0.5,
    params=lambda c: [c.settings.subtitle.size, c.settings.subtitle.uppercase, c.settings.export.aspect == "16:9"],
)  # fmt: skip
