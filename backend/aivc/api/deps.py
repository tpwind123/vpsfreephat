from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any

from fastapi import Depends, Request

from ..jobs.manager import JobManager


def _jobs(request: Request) -> JobManager:
    return request.app.state.jobs


Jobs = Annotated[JobManager, Depends(_jobs)]


def row(obj: Any, *exclude: str) -> dict[str, Any]:
    out = {}
    for c in obj.__table__.columns:
        if c.name not in exclude:
            v = getattr(obj, c.name)
            out[c.name] = v.isoformat() + "Z" if isinstance(v, datetime) else v
    return out
