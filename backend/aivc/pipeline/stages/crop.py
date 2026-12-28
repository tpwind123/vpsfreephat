"""SMART CROP – tính đường đi của khung hình cho từng clip."""

from sqlalchemy import select

from ... import db
from ...models import Clip
from .. import smartcrop
from ..base import ProjectCtx, Stage


def run(ctx: ProjectCtx, report):
    aspect = ctx.settings.export.aspect
    objects, cuts = ctx.load("objects")["frames"], ctx.load("scenes")["cuts"]
    with db.session() as s:
        todo = [(c.id, c.start, c.end, c.crop) for c in s.scalars(select(Clip).where(Clip.project_id == ctx.project_id))]
    n = 0
    for i, (cid, a, b, old) in enumerate(todo):
        ctx.job.checkpoint()
        if old.get("mode", "auto") == "auto" and not (old.get("range") == [a, b] and old.get("aspect") == aspect):
            crop = smartcrop.compute(ctx.source, ctx.media, a, b, aspect, objects, cuts, ctx.job.ctl)
            with db.session() as s:
                if c := s.get(Clip, cid):
                    c.crop = {"mode": "auto", **crop}
            n += 1
        report((i + 1) / len(todo), message=f"Căn khung clip {i + 1}/{len(todo)}")
    ctx.save("crop", {"clips": n, "aspect": aspect})
    return {"clips": n}


STAGE = Stage(
    "crop", "Căn khung thông minh", run, deps=("autocut", "objects", "scenes"), weight=3,
    params=lambda c: c.settings.export.aspect,
)  # fmt: skip
