"""Khung chung cho các bước. Mỗi bước là một module độc lập trong `stages/`."""

from __future__ import annotations

import shutil
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..config import AnalysisSettings, Settings, paths
from ..hardware import Profile
from ..jobs.control import JobContext
from ..util import read_json, write_json


@dataclass
class ProjectCtx:
    """Mọi thứ một bước cần biết về dự án."""

    project_id: str
    source: Path
    media: dict[str, Any]
    fingerprint: str
    settings: Settings
    profile: Profile
    job: JobContext
    catalog: list[dict[str, Any]] = field(default_factory=list)
    hashes: dict[str, str] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    @property
    def analysis(self) -> AnalysisSettings:
        return self.settings.analysis

    @property
    def duration(self) -> float:
        return float(self.media.get("duration") or 0)

    @property
    def workdir(self) -> Path:
        return project_dir(self.project_id)

    def dir(self, stage: str) -> Path:
        d = self.workdir / "artifacts" / stage
        d.mkdir(parents=True, exist_ok=True)
        return d

    def load(self, stage: str, name: str = "data.json") -> Any:
        return read_json(self.workdir / "artifacts" / stage / name)

    def save(self, stage: str, data: Any, name: str = "data.json") -> None:
        write_json(self.dir(stage) / name, data)

    def warn(self, text: str) -> None:
        if text not in self.warnings:
            self.warnings.append(text)
        self.job.log("CẢNH BÁO: " + text)


Report = Callable[..., None]


@dataclass(frozen=True)
class Stage:
    id: str
    label: str
    run: Callable[[ProjectCtx, Report], dict[str, Any] | None]
    deps: tuple[str, ...] = ()
    version: int = 1
    weight: float = 1.0
    params: Callable[[ProjectCtx], Any] = lambda _: None
    outputs: tuple[str, ...] = ("data.json",)


def project_dir(project_id: str) -> Path:
    return paths().workspace / project_id


def run_chunks(
    ctx: ProjectCtx, stage: str, total: int, work: Callable[[int], Any], report: Report, label: str = ""
) -> Iterable[Any]:
    """Chạy từng khối và lưu kết quả ngay, để tiếp tục giữa chừng sau khi lỗi, hủy hoặc tắt máy."""
    d = ctx.dir(stage) / "chunks"
    tag = d / "hash.json"
    if d.exists() and (not tag.exists() or read_json(tag) != ctx.hashes.get(stage)):
        shutil.rmtree(d)
    write_json(tag, ctx.hashes.get(stage))
    results = []
    for i in range(total):
        ctx.job.checkpoint()
        f = d / f"{i:05d}.json"
        if f.exists():
            results.append(read_json(f))
        else:
            r = work(i)
            write_json(f, r)
            results.append(r)
        report((i + 1) / total, message=f"{label} {i + 1}/{total}".strip())
    return results


def clear_chunks(ctx: ProjectCtx, stage: str) -> None:
    shutil.rmtree(ctx.dir(stage) / "chunks", ignore_errors=True)
