"""Static (boot-time) configuration.

Values here come from environment variables or the ``.env`` file in the
project root. They are things that must be known before the database exists
(where the data folder lives, which port to bind...). Everything the user can
change at runtime lives in the ``settings`` table instead
(see ``app.services.settings_service``).

No path of the user's machine is hardcoded: every default is computed relative
to the project folder.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/config.py -> project root is two levels above "backend"
BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent


class AppConfig(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="AAVS_",
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Network: bind to localhost only by default so the app is not exposed on the LAN.
    host: str = "127.0.0.1"
    port: int = 8000

    # Where all user data (database, images, videos, backups, logs) is stored.
    data_dir: Path = Field(default=PROJECT_ROOT / "data")

    # Folder that contains the built frontend (Next.js static export).
    frontend_dist: Path = Field(default=PROJECT_ROOT / "frontend" / "out")

    # Extra origins allowed for CORS (frontend dev server).
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Upload limits
    max_image_mb: int = 25
    max_audio_mb: int = 100
    max_image_pixels: int = 40_000_000

    log_level: str = "INFO"

    # Set to 1 in tests to avoid starting background worker threads.
    disable_workers: bool = False

    @property
    def db_path(self) -> Path:
        return self.data_dir / "studio.db"

    @property
    def storage_dir(self) -> Path:
        return self.data_dir / "storage"

    @property
    def backups_dir(self) -> Path:
        return self.data_dir / "backups"

    @property
    def logs_dir(self) -> Path:
        return self.data_dir / "logs"

    @property
    def tmp_dir(self) -> Path:
        return self.data_dir / "tmp"

    def ensure_dirs(self) -> None:
        for d in (self.data_dir, self.storage_dir, self.backups_dir, self.logs_dir, self.tmp_dir):
            d.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_config() -> AppConfig:
    cfg = AppConfig()
    cfg.data_dir = cfg.data_dir.expanduser().resolve()
    cfg.ensure_dirs()
    return cfg


def reset_config_cache() -> None:
    """Used by tests that change environment variables."""
    get_config.cache_clear()
