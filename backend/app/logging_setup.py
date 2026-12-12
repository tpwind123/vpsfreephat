"""Logging to console + rotating file in data/logs."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler

from app.config import AppConfig

_CONFIGURED = False


def setup_logging(cfg: AppConfig) -> None:
    global _CONFIGURED
    if _CONFIGURED:
        return
    fmt = logging.Formatter("%(asctime)s %(levelname)-7s [%(name)s] %(message)s")
    root = logging.getLogger()
    root.setLevel(cfg.log_level.upper())

    console = logging.StreamHandler()
    console.setFormatter(fmt)
    root.addHandler(console)

    cfg.logs_dir.mkdir(parents=True, exist_ok=True)
    file_handler = RotatingFileHandler(
        cfg.logs_dir / "backend.log", maxBytes=5 * 1024 * 1024, backupCount=5, encoding="utf-8"
    )
    file_handler.setFormatter(fmt)
    root.addHandler(file_handler)

    # Keep noisy libraries quiet
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("multipart").setLevel(logging.WARNING)
    logging.getLogger("alembic").setLevel(logging.WARNING)
    _CONFIGURED = True
