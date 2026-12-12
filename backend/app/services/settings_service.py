"""Runtime settings stored in the ``settings`` table.

Every setting has a default + validator here so the UI can only store sane
values. Settings are read fresh from the DB each time (cheap with SQLite) so
changes apply without restarting.
"""

from __future__ import annotations

from typing import Any, Callable

from sqlalchemy.orm import Session

from app.db.models import Setting

PERFORMANCE_MODES = ("economy", "balanced", "ultra_consistency")


def _bool(v: Any) -> bool:
    if isinstance(v, bool):
        return v
    raise ValueError("phải là true/false")


def _int_range(lo: int, hi: int) -> Callable[[Any], int]:
    def check(v: Any) -> int:
        if isinstance(v, bool) or not isinstance(v, int):
            raise ValueError("phải là số nguyên")
        if not lo <= v <= hi:
            raise ValueError(f"phải trong khoảng {lo}-{hi}")
        return v

    return check


def _choice(*options: str) -> Callable[[Any], str]:
    def check(v: Any) -> str:
        if v not in options:
            raise ValueError(f"phải là một trong: {', '.join(options)}")
        return v

    return check


def _str(max_len: int = 500) -> Callable[[Any], str]:
    def check(v: Any) -> str:
        if not isinstance(v, str):
            raise ValueError("phải là chuỗi")
        if len(v) > max_len:
            raise ValueError("quá dài")
        return v.strip()

    return check


def _url(v: Any) -> str:
    v = _str(300)(v)
    if v and not (v.startswith("http://") or v.startswith("https://")):
        raise ValueError("phải bắt đầu bằng http:// hoặc https://")
    return v.rstrip("/")


# key -> (default, validator, description)
SETTINGS_SPEC: dict[str, tuple[Any, Callable[[Any], Any], str]] = {
    "language": ("vi", _choice("vi", "en"), "Ngôn ngữ giao diện"),
    "comfyui_url": ("http://127.0.0.1:8188", _url, "Địa chỉ ComfyUI"),
    "comfyui_path": ("", _str(), "Thư mục cài ComfyUI (chứa thư mục models)"),
    "ffmpeg_path": ("", _str(), "Đường dẫn ffmpeg.exe (để trống = tự tìm)"),
    "fashn_vton_dir": ("", _str(), "Thư mục engine FASHN VTON (để trống = engines/fashn_vton)"),
    "performance_mode": ("balanced", _choice(*PERFORMANCE_MODES), "Chế độ hiệu năng"),
    "max_gpu_jobs": (1, _int_range(1, 4), "Số tác vụ GPU chạy đồng thời"),
    "max_cpu_jobs": (2, _int_range(1, 8), "Số tác vụ CPU (FFmpeg) chạy đồng thời"),
    "memory_saver": (True, _bool, "Chế độ tiết kiệm bộ nhớ"),
    "auto_mode": (False, _bool, "Chế độ tự động"),
    "commercial_use": (True, _bool, "Mục đích thương mại (chặn model có giấy phép phi thương mại)"),
    "default_aspect_ratio": ("9:16", _choice("9:16", "1:1", "16:9"), "Tỉ lệ khung hình mặc định"),
    "default_quality": ("standard", _choice("draft", "standard", "high"), "Chất lượng mặc định"),
    "default_fps": (30, _int_range(15, 60), "FPS video Photo Motion"),
    "tryon_variants": (2, _int_range(1, 4), "Số phiên bản Try-On mỗi lần tạo"),
    "tryon_steps": (30, _int_range(10, 60), "Số bước khử nhiễu Try-On"),
}


def get_all(db: Session) -> dict[str, Any]:
    stored = {s.key: s.value for s in db.query(Setting).all()}
    return {k: stored.get(k, spec[0]) for k, spec in SETTINGS_SPEC.items()}


def get(db: Session, key: str) -> Any:
    if key not in SETTINGS_SPEC:
        raise KeyError(key)
    row = db.get(Setting, key)
    return row.value if row is not None else SETTINGS_SPEC[key][0]


def update(db: Session, values: dict[str, Any]) -> dict[str, Any]:
    """Validate everything first, then write. Raises ValueError with a
    Vietnamese message naming the bad field."""
    clean: dict[str, Any] = {}
    for key, value in values.items():
        if key not in SETTINGS_SPEC:
            raise ValueError(f"Cài đặt không tồn tại: {key}")
        try:
            clean[key] = SETTINGS_SPEC[key][1](value)
        except ValueError as e:
            raise ValueError(f"{SETTINGS_SPEC[key][2]} ({key}): {e}") from e
    for key, value in clean.items():
        row = db.get(Setting, key)
        if row is None:
            db.add(Setting(key=key, value=value))
        else:
            row.value = value
    db.commit()
    return get_all(db)


def describe() -> list[dict[str, Any]]:
    return [{"key": k, "default": v[0], "label": v[2]} for k, v in SETTINGS_SPEC.items()]
