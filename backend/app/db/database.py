"""Engine / session factory + migration runner (Alembic) + backups."""

from __future__ import annotations

import logging
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator

from sqlalchemy import create_engine, event, inspect
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import BACKEND_DIR, AppConfig, get_config

log = logging.getLogger(__name__)

_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None


def _set_sqlite_pragmas(dbapi_conn, _record) -> None:  # pragma: no cover - trivial
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA foreign_keys=ON")
    cur.execute("PRAGMA journal_mode=WAL")
    cur.execute("PRAGMA busy_timeout=10000")
    cur.close()


def init_engine(cfg: AppConfig | None = None) -> Engine:
    global _engine, _SessionLocal
    cfg = cfg or get_config()
    url = f"sqlite:///{cfg.db_path.as_posix()}"
    _engine = create_engine(url, connect_args={"check_same_thread": False, "timeout": 30})
    event.listen(_engine, "connect", _set_sqlite_pragmas)
    _SessionLocal = sessionmaker(bind=_engine, expire_on_commit=False)
    return _engine


def get_engine() -> Engine:
    if _engine is None:
        init_engine()
    assert _engine is not None
    return _engine


def SessionLocal() -> Session:
    if _SessionLocal is None:
        init_engine()
    assert _SessionLocal is not None
    return _SessionLocal()


@contextmanager
def session_scope() -> Iterator[Session]:
    """Session for background code: commits on success, rolls back on error."""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def get_db() -> Iterator[Session]:
    """FastAPI dependency."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Backups
# ---------------------------------------------------------------------------
def backup_database(reason: str = "manual", cfg: AppConfig | None = None) -> Path | None:
    """Online-safe copy of the SQLite DB using sqlite3's backup API."""
    cfg = cfg or get_config()
    if not cfg.db_path.exists():
        return None
    cfg.backups_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    safe_reason = "".join(c for c in reason if c.isalnum() or c in "-_")[:30] or "backup"
    target = cfg.backups_dir / f"studio-{stamp}-{safe_reason}.db"
    src = sqlite3.connect(str(cfg.db_path))
    dst = sqlite3.connect(str(target))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    log.info("Database backup written to %s", target)
    return target


def list_backups(cfg: AppConfig | None = None) -> list[dict]:
    cfg = cfg or get_config()
    if not cfg.backups_dir.exists():
        return []
    items = []
    for p in sorted(cfg.backups_dir.glob("studio-*.db"), reverse=True):
        st = p.stat()
        items.append({"name": p.name, "size_bytes": st.st_size, "created_at": datetime.fromtimestamp(st.st_mtime).isoformat()})
    return items


# ---------------------------------------------------------------------------
# Migrations
# ---------------------------------------------------------------------------
def _alembic_config(cfg: AppConfig):
    from alembic.config import Config

    ac = Config(str(BACKEND_DIR / "alembic.ini"))
    ac.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    ac.set_main_option("sqlalchemy.url", f"sqlite:///{cfg.db_path.as_posix()}")
    ac.attributes["configure_logger"] = False
    return ac


def run_migrations(cfg: AppConfig | None = None) -> None:
    """Upgrade the DB to the latest schema. Backs up first if the DB already
    has data and a migration is pending."""
    from alembic import command
    from alembic.runtime.migration import MigrationContext
    from alembic.script import ScriptDirectory

    cfg = cfg or get_config()
    ac = _alembic_config(cfg)
    engine = get_engine()
    script = ScriptDirectory.from_config(ac)
    head = script.get_current_head()
    with engine.connect() as conn:
        current = MigrationContext.configure(conn).get_current_revision()
        has_tables = bool(inspect(conn).get_table_names())
    if current != head:
        if has_tables:
            backup_database(reason=f"pre-migrate-{head}", cfg=cfg)
        log.info("Migrating database %s -> %s", current, head)
        command.upgrade(ac, "head")
