import hashlib
import json
import shutil
from pathlib import Path

import httpx
import pytest

from aivc import db, hardware
from aivc.config import Settings, paths
from aivc.errors import AppError, Cancelled
from aivc.jobs.control import JobContext
from aivc.models import Export, Project
from aivc.pipeline.base import project_dir
from aivc.services import model_manager as mm
from aivc.services import projects, storage

DATA = bytes(range(256)) * 9000  # 2,3 MB


def ctx():
    return JobContext({"id": "j", "payload": {}})


@pytest.fixture()
def spec(home, monkeypatch):
    s = {"id": "thu", "name": "Thử", "kind": "asr", "version": "2", "files": [
        {"name": "a.bin", "url": "https://x.test/a.bin", "size": len(DATA), "sha256": hashlib.sha256(DATA).hexdigest()}]}  # fmt: skip
    monkeypatch.setattr(mm, "registry", lambda: {"thu": s})
    return s


def server(log, ranges=True, body=DATA):
    def h(req):
        rng = req.headers.get("range")
        log.append(rng)
        if rng and ranges:
            return httpx.Response(206, content=body[int(rng[6:-1]) :])
        return httpx.Response(200, content=body)

    return httpx.MockTransport(h)


def test_install_verify_remove(spec):
    log = []
    mm.install(ctx(), "thu", server(log))
    assert mm.is_installed("thu") and mm.verify(ctx(), "thu")["ok"]
    f = mm.model_dir("thu") / "a.bin"
    f.write_bytes(DATA[:-1] + b"\x00")
    with pytest.raises(AppError, match="hỏng"):
        mm.verify(ctx(), "thu")
    mm.remove("thu")
    assert not f.exists() and not mm.is_installed("thu")


@pytest.mark.parametrize("ranges", [True, False])
def test_interrupted_download_continues(spec, ranges):
    c = ctx()
    c.report = lambda *a, **k: c.ctl.cancel() if a and a[0] < 0.9 else None
    with pytest.raises(Cancelled):
        mm.install(c, "thu", server([]))
    assert not mm.is_installed("thu")
    log = []
    mm.install(ctx(), "thu", server(log, ranges))
    assert log == ["bytes=1048576-"]
    assert (mm.model_dir("thu") / "a.bin").read_bytes() == DATA


def test_wrong_content_is_rejected(spec):
    with pytest.raises(AppError) as e:
        mm.install(ctx(), "thu", server([], body=bytes(len(DATA))))
    assert e.value.code == "checksum_mismatch" and not mm.is_installed("thu")
    mm.install(ctx(), "thu", server([]))  # thử lại không bị kẹt bởi tệp hỏng
    assert mm.is_installed("thu")


def test_not_enough_disk(spec, monkeypatch):
    monkeypatch.setattr(shutil, "disk_usage", lambda _: shutil._ntuple_diskusage(1, 1, 1000))
    log = []
    with pytest.raises(AppError) as e:
        mm.install(ctx(), "thu", server(log))
    assert e.value.code == "disk_full" and not log


def test_registry_is_complete():
    for mid, s in mm.registry().items():
        assert s["license"] and s["version"], mid
        for f in s["files"]:
            assert len(f["sha256"]) == 64 and f["size"] > 0
            if not s.get("bundled"):
                assert f["url"].startswith("https://")


# ---- chọn cấu hình theo phần cứng
def hw(ram, avail, vram=0.0, cores=4):
    g = [{"name": "RTX", "vram": int(vram * 2**30), "vram_free": int(vram * 2**30)}] if vram else []
    return {"cpu": {"cores": cores, "threads": cores * 2}, "ram": {"total": ram * 2**30, "available": avail * 2**30},
            "gpus": g, "cuda": {"available": bool(vram), "reason": "không có GPU"}}  # fmt: skip


def test_profiles():
    st = Settings()
    pick = lambda **k: hardware.choose_profile(st, **k)  # noqa: E731
    assert (pick(hw=hw(8, 4)).mode, pick(hw=hw(8, 4)).whisper_model) == ("eco", "base")
    assert pick(hw=hw(16, 10)).whisper_model == "small"
    big = pick(hw=hw(32, 20, 12, 16))
    assert (big.device, big.whisper_model, big.ai_jobs) == ("cuda", "large-v3-turbo", 2)
    assert pick(hw=hw(32, 20, 12), degrade=2).device == "cpu"
    st.device = "cuda"
    p = pick(hw=hw(16, 10))
    assert p.device == "cpu" and "CPU" in p.reason
    assert pick(hw=hw(16, 10), installed=["tiny", "base"]).whisper_model == "base"


# ---- lưu trữ
@pytest.fixture()
def project(home, video, tmp_path):
    src = tmp_path / "gốc.mp4"
    shutil.copy(video, src)
    pid = projects.import_file(str(src))
    d = project_dir(pid)
    for rel in ("artifacts/audio/audio.wav", "artifacts/transcribe/data.json", "previews/a.mp4"):
        (d / rel).parent.mkdir(parents=True, exist_ok=True)
        (d / rel).write_bytes(b"x" * 1000)
    return pid, src


def test_cleanup_only_removes_rebuildable_files(project):
    pid, src = project
    orphan = paths().workspace / "prj_cu"
    orphan.mkdir()
    (orphan / "f").write_bytes(b"y" * 500)
    (paths().workspace / "cua-nguoi-dung").mkdir()
    assert storage.cleanup({pid}, orphans=False)["freed"] == 0  # dự án đang chạy
    assert storage.cleanup(set(), orphans=True)["freed"] == 2500
    assert (project_dir(pid) / "artifacts/transcribe/data.json").exists() and src.exists()
    assert not orphan.exists() and (paths().workspace / "cua-nguoi-dung").exists()


def test_deleting_project_keeps_source_unless_asked(project):
    pid, src = project
    projects.delete(pid)
    assert src.exists() and not project_dir(pid).joinpath("artifacts").exists()
    pid = projects.import_file(str(src))
    projects.delete(pid, True)
    assert not src.exists()


def test_move_exports_updates_paths(project, tmp_path):
    pid, _ = project
    f = paths().exports / "Dự án" / "a.mp4"
    f.parent.mkdir(parents=True)
    f.write_bytes(b"v" * 10)
    with db.session() as s:
        s.add(Export(id="e", project_id=pid, title="a", path=str(f), fingerprint="f", sha256=hashlib.sha256(b"v" * 10).hexdigest(), size=10))
    dst = tmp_path / "ổ D"
    storage.move(ctx(), "exports", str(dst))
    with db.session() as s:
        moved = Path(s.get(Export, "e").path)
    assert moved == dst / "Dự án" / "a.mp4" and moved.exists() and not f.exists() and paths().exports == dst
    with pytest.raises(AppError):
        storage.move(ctx(), "exports", str(dst / "con"))


def test_failed_move_keeps_old_location(project, tmp_path):
    pid, _ = project
    old = paths().workspace
    dst = tmp_path / "đích"
    (dst / pid / "previews").mkdir(parents=True)
    (dst / pid / "previews" / "a.mp4").write_bytes("có sẵn".encode())
    with pytest.raises(AppError) as e:
        storage.move(ctx(), "workspace", str(dst))
    assert e.value.code == "conflict" and paths().workspace == old
    assert (old / pid / "artifacts/transcribe/data.json").exists()
    assert (dst / pid / "previews" / "a.mp4").read_bytes() == "có sẵn".encode()  # không đụng file người dùng


def test_backup_restore_roundtrip(project):
    pid, _ = project
    b = db.backup("thu")
    with db.session() as s:
        s.get(Project, pid).name = "Đổi tên"
    safety = db.restore(b)
    with db.session() as s:
        assert s.get(Project, pid).name == "gốc"
    db.restore(safety)
    with db.session() as s:
        assert s.get(Project, pid).name == "Đổi tên"
    bad = paths().backup_dir / "hong.db"
    bad.write_bytes(b"khong phai sqlite" * 100)
    with pytest.raises(AppError):
        db.restore(bad)
    with db.session() as s:
        assert s.get(Project, pid).name == "Đổi tên"


def test_integrity_reports_missing_and_changed(project):
    pid, src = project
    f = paths().exports / "a.mp4"
    f.write_bytes(b"1234")
    with db.session() as s:
        s.add(Export(id="e", project_id=pid, title="a", path=str(f), fingerprint="f", sha256=hashlib.sha256(b"1234").hexdigest(), size=4))
    assert storage.integrity(ctx())["issues"] == []
    f.write_bytes(b"1235")
    src.unlink()
    kinds = {i["type"] for i in storage.integrity(ctx())["issues"]}
    assert kinds == {"export_changed", "source_missing"}
    json.dumps(storage.usage())
