"""Persist the last hardware report so pages load instantly."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.db.models import Setting
from app.services import hardware

KEY = "_hardware_report"


def last_report(db: Session) -> dict[str, Any] | None:
    row = db.get(Setting, KEY)
    return row.value if row is not None else None


def scan_and_store(db: Session) -> dict[str, Any]:
    report = hardware.detect()
    report["scanned_at"] = datetime.now(timezone.utc).isoformat()
    row = db.get(Setting, KEY)
    if row is None:
        db.add(Setting(key=KEY, value=report))
    else:
        row.value = report
    db.commit()
    return report
