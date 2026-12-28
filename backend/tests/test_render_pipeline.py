"""Dựng video thật bằng FFmpeg và chạy lại pipeline."""

import json
import subprocess

import pytest

from aivc import db, ffmpeg
from aivc.config import paths
from aivc.jobs.control import JobContext
from aivc.models import Clip, Export, StageRun
from aivc.pipeline import runner
from aivc.services import projects, render


def ctx(payload=None, pid=None):
    return JobContext({"id": "j", "payload": payload or {}, "project_id": pid})


@pytest.fixture()
def pid(home, video):
    pid = projects.import_file(str(video))
    st = paths().load_settings()
    st.export.height, st.export.preset = 640, "ultrafast"
    paths().save_settings(st)
    with db.session() as s:
        s.add(Clip(id="c", project_id=pid, title="Clip: thử / nghiệm?", start=3.0, end=6.0, cues=[{"start": 0.2, "end": 2, "text": "Ưu đãi hôm nay"}], crop={"mode": "center"}, style={}, tags=[], score_parts={}))
    return pid


def run(**settings):
    r = render.run_export(ctx({"clip_ids": ["c"], "settings": settings}))
    with db.session() as s:
        e = s.get(Export, r["exports"][0]["export_id"])
    return r["exports"][0], e


@pytest.mark.parametrize(("settings", "size"), [({}, (360, 640)), ({"aspect": "1:1"}, (640, 640)), ({"aspect": "16:9"}, (640, 360)), ({"aspect": "source"}, (640, 360))])
def test_export_formats(pid, settings, size):
    out, _ = run(**settings)
    i = ffmpeg.media_info(__import__("pathlib").Path(out["path"]))
    assert (i["video"]["width"], i["video"]["height"], i["video"]["codec"], i["audio"]["codec"]) == (*size, "h264", "aac")
    assert abs(i["duration"] - 3) < 0.2


@pytest.mark.parametrize("crop", [{"mode": "fit"}, {"mode": "manual", "x": 0.0}, {"mode": "manual", "x": 1.0}, {"mode": "auto"}])
def test_crop_modes_render(pid, crop):
    with db.session() as s:
        s.get(Clip, "c").crop = crop
    run()


def test_render_only_when_pixels_change(pid, monkeypatch):
    calls = []
    real = render.render
    monkeypatch.setattr(render, "render", lambda *a, **k: (calls.append(1), real(*a, **k)))
    a, _ = run()
    b, _ = run()
    assert a["path"] == b["path"] and b["reused"] and len(calls) == 1
    with db.session() as s:
        s.get(Clip, "c").title = "Tên mới"
    c, _ = run()
    assert c["reused"] and c["path"] != a["path"] and len(calls) == 1
    with db.session() as s:
        s.get(Clip, "c").end = 5.0
    d, _ = run()
    assert not d["reused"] and len(calls) == 2


def test_one_bad_clip_does_not_stop_the_batch(pid):
    with db.session() as s:
        s.add(Clip(id="xau", project_id=pid, title="x", start=1.0, end=1.1, cues=[], crop={"mode": "center"}, style={}, tags=[], score_parts={}))
    r = render.run_export(ctx({"clip_ids": ["xau", "c"], "settings": {}}))
    assert len(r["exports"]) == 1 and r["errors"][0]["clip_id"] == "xau"


def test_silent_portrait_source(home, tmp_path):
    f = tmp_path / "câm.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=360x640:d=4", "-pix_fmt", "yuv420p", str(f)], check=True)
    p = projects.import_file(str(f))
    with db.session() as s:
        s.add(Clip(id="c", project_id=p, title="c", start=0.5, end=3, cues=[], crop={"mode": "auto"}, style={}, tags=[], score_parts={}))
    out, _ = run(height=640)
    assert out["path"]


def test_pipeline_resumes_from_first_stale_stage(pid, monkeypatch):
    """Bước giả: đếm số lần chạy, một bước hỏng ở lần đầu."""
    from aivc.pipeline.base import Stage

    ran, broken = [], [True]

    def make(sid, deps, version=1):
        def go(c, report):
            ran.append(sid)
            if sid == "b" and broken[0]:
                raise RuntimeError("hỏng giữa chừng")
            c.dir(sid).mkdir(parents=True, exist_ok=True)
            (c.dir(sid) / "data.json").write_text(json.dumps({}), "utf-8")
            return {}

        return Stage(id=sid, label=sid, run=go, deps=deps, version=version)

    stages = [make("a", ()), make("b", ("a",)), make("d", ("b",)), make("e", ("a",))]
    monkeypatch.setattr(runner, "STAGES", stages)
    with pytest.raises(RuntimeError):
        runner.run_pipeline(ctx(pid=pid))
    broken[0] = False
    runner.run_pipeline(ctx(pid=pid))
    assert ran == ["a", "b", "b", "d", "e"]
    ran.clear()
    runner.run_pipeline(ctx(pid=pid))
    assert ran == []
    runner.invalidate(pid, "b")
    runner.run_pipeline(ctx(pid=pid))
    assert ran == ["b", "d"]
    ran.clear()
    (paths().workspace / pid / "artifacts" / "e" / "data.json").unlink()
    runner.run_pipeline(ctx(pid=pid))
    assert ran == ["e"]
    with db.session() as s:
        assert {r.status for r in s.query(StageRun)} == {"done"}
