"""Đường dẫn và cài đặt. Lưu ngoài DB để khôi phục DB không làm sai vị trí lưu trữ."""

from __future__ import annotations

import json
import os
import sys
import threading
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

APP_DIR_NAME = "AIAffiliateCutter"
ASSETS_DIR = Path(__file__).resolve().parent / "assets"
DATA_DIR = Path(__file__).resolve().parent / "data"
FROZEN = bool(getattr(sys, "frozen", False))


def default_home() -> Path:
    if env := os.environ.get("AIVC_HOME"):
        return Path(env)
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / APP_DIR_NAME
    return Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local/share"))) / APP_DIR_NAME


class SubtitleStyle(BaseModel):
    enabled: bool = True
    font: str = "Be Vietnam Pro"
    size: int = Field(88, ge=20, le=160, description="Cỡ chữ tính theo khung cao 1920")
    color: str = Field("#FFFFFF", pattern=r"^#[0-9A-Fa-f]{6}$")
    outline_color: str = Field("#000000", pattern=r"^#[0-9A-Fa-f]{6}$")
    outline: float = Field(5, ge=0, le=12)
    margin_v: int = Field(420, ge=0, le=1600, description="Cách đáy, theo khung cao 1920")
    uppercase: bool = False


class AnalysisSettings(BaseModel):
    language: str = "vi"
    whisper_model: str = "auto"
    frame_interval: float = Field(2.0, ge=0.5, le=10)
    ocr_interval: float = Field(4.0, ge=1, le=30)
    clip_min: float = Field(15, ge=5, le=300)
    clip_target: float = Field(35, ge=5, le=600)
    clip_max: float = Field(60, ge=8, le=900)
    clips_per_product: int = Field(5, ge=1, le=30)
    review_threshold: float = Field(0.7, ge=0, le=1)
    use_ollama: bool = False


class ExportSettings(BaseModel):
    aspect: Literal["9:16", "1:1", "4:5", "16:9", "source"] = "9:16"
    height: int = Field(1920, ge=480, le=3840)
    fps: int = Field(30, ge=15, le=60)
    crf: int = Field(20, ge=14, le=32)
    preset: Literal["ultrafast", "veryfast", "fast", "medium", "slow"] = "veryfast"
    normalize_audio: bool = True
    burn_subtitles: bool = True
    write_srt: bool = True
    encoder: Literal["auto", "x264", "nvenc"] = "auto"


class Settings(BaseModel):
    workspace_dir: str = ""
    models_dir: str = ""
    export_dir: str = ""
    performance: Literal["auto", "eco", "balanced", "quality"] = "auto"
    device: Literal["auto", "cpu", "cuda"] = "auto"
    theme: Literal["dark", "light", "system"] = "dark"
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_model: str = ""
    subtitle: SubtitleStyle = Field(default_factory=SubtitleStyle)
    analysis: AnalysisSettings = Field(default_factory=AnalysisSettings)
    export: ExportSettings = Field(default_factory=ExportSettings)


class AppPaths:
    def __init__(self, home: Path | None = None):
        self.home = (home or default_home()).resolve()
        self.settings_file = self.home / "settings.json"
        self.db_file = self.home / "db" / "app.db"
        self.backup_dir = self.home / "backups"
        self.log_dir = self.home / "logs"
        self._lock = threading.Lock()
        for d in (self.db_file.parent, self.backup_dir, self.log_dir):
            d.mkdir(parents=True, exist_ok=True)

    def load_settings(self) -> Settings:
        s = Settings()
        if self.settings_file.exists():
            try:
                s = Settings.model_validate_json(self.settings_file.read_text("utf-8"))
            except ValueError:
                # Giữ lại tệp hỏng để người dùng còn xem được, rồi dùng mặc định.
                self.settings_file.replace(self.settings_file.with_suffix(".corrupt.json"))
        s.workspace_dir = s.workspace_dir or str(self.home / "projects")
        s.models_dir = s.models_dir or str(self.home / "models")
        s.export_dir = s.export_dir or str(self.home / "exports")
        return s

    def save_settings(self, s: Settings) -> None:
        with self._lock:
            tmp = self.settings_file.with_suffix(".tmp")
            tmp.write_text(json.dumps(s.model_dump(), ensure_ascii=False, indent=2), "utf-8")
            os.replace(tmp, self.settings_file)

    @property
    def workspace(self) -> Path:
        return _mk(self.load_settings().workspace_dir)

    @property
    def models(self) -> Path:
        return _mk(self.load_settings().models_dir)

    @property
    def exports(self) -> Path:
        return _mk(self.load_settings().export_dir)


def _mk(p: str) -> Path:
    path = Path(p)
    path.mkdir(parents=True, exist_ok=True)
    return path


_paths: AppPaths | None = None


def paths() -> AppPaths:
    global _paths
    if _paths is None:
        _paths = AppPaths()
    return _paths


def reset_paths(home: Path | None = None) -> AppPaths:
    """Dùng trong test để trỏ sang thư mục khác."""
    global _paths
    _paths = AppPaths(home)
    return _paths
