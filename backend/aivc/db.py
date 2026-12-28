from __future__ import annotations

import shutil
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from .config import paths
from .errors import AppError
from .util import now

_engine: Engine | None = None
_Session: sessionmaker[Session] | None = None


def engine() -> Engine:
    global _engine, _Session
    if _engine is None:
        _engine = create_engine(f"sqlite:///{paths().db_file.as_posix()}", connect_args={"timeout": 30})

        @event.listens_for(_engine, "connect")
        def _pragmas(conn, _):
            cur = conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL")
            cur.execute("PRAGMA synchronous=NORMAL")
            cur.execute("PRAGMA foreign_keys=ON")
            cur.execute("PRAGMA busy_timeout=30000")
            cur.close()

        _Session = sessionmaker(_engine, expire_on_commit=False)
    return _engine


def dispose() -> None:
    global _engine, _Session
    if _engine is not None:
        _engine.dispose()
    _engine = _Session = None


@contextmanager
def session() -> Iterator[Session]:
    engine()
    assert _Session is not None
    s = _Session()
    try:
        yield s
        s.commit()
    except BaseException:
        s.rollback()
        raise
    finally:
        s.close()


def _alembic_config():
    from alembic.config import Config

    cfg = Config()
    cfg.set_main_option("script_location", str(Path(__file__).resolve().parent / "migrations").replace("%", "%%"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{paths().db_file.as_posix()}".replace("%", "%%"))
    return cfg


def migrate() -> None:
    """Nâng cấp lược đồ; tự sao lưu trước khi thay đổi DB đã có dữ liệu."""
    from alembic import command
    from alembic.runtime.migration import MigrationContext
    from alembic.script import ScriptDirectory

    cfg = _alembic_config()
    head = ScriptDirectory.from_config(cfg).get_current_head()
    with engine().connect() as conn:
        current = MigrationContext.configure(conn).get_current_revision()
    if current == head:
        return
    if current is not None:
        backup("truoc-nang-cap")
    command.upgrade(cfg, "head")


def backup(label: str = "") -> Path:
    """Sao lưu bằng SQLite online backup, an toàn khi app đang ghi."""
    stamp = now().strftime("%Y%m%d-%H%M%S-%f")[:-3]
    dst = paths().backup_dir / f"aivc-{stamp}{'-' + label if label else ''}.db"
    src = sqlite3.connect(paths().db_file)
    out = sqlite3.connect(dst)
    try:
        with out:
            src.backup(out)
    finally:
        out.close()
        src.close()
    return dst


def check_file(path: Path) -> None:
    """Từ chối tệp không phải DB của ứng dụng hoặc đã hỏng."""
    try:
        conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
        try:
            ok = conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            names = {r[0] for r in conn.execute("select name from sqlite_master where type='table'")}
        finally:
            conn.close()
    except sqlite3.DatabaseError as e:
        raise AppError("Tệp sao lưu bị hỏng hoặc không phải cơ sở dữ liệu.", code="bad_backup") from e
    if not ok or not {"projects", "clips", "alembic_version"} <= names:
        raise AppError("Tệp này không phải bản sao lưu hợp lệ của ứng dụng.", code="bad_backup")


def restore(src: Path) -> Path:
    """Khôi phục DB; bản hiện tại luôn được sao lưu trước. Trả về bản sao lưu đó."""
    check_file(src)
    safety = backup("truoc-khoi-phuc")
    dispose()
    db = paths().db_file
    for suffix in ("-wal", "-shm"):
        db.with_name(db.name + suffix).unlink(missing_ok=True)
    tmp = db.with_suffix(".restore")
    shutil.copy2(src, tmp)
    tmp.replace(db)
    migrate()
    return safety
