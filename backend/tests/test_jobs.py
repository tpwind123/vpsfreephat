"""Trình quản lý tác vụ với tiến trình con thật (worker giả nói đúng giao thức)."""

import sys
import textwrap
import time

import pytest

from aivc import db
from aivc.errors import Conflict
from aivc.jobs import manager as m
from aivc.models import Job

FAKE = textwrap.dedent(
    """
    import json, os, sys, threading, time
    mode, n = sys.argv[1], int(sys.argv[2])
    def emit(**k): print(json.dumps(k), flush=True)
    state = {"cancel": False, "pause": False}
    def listen():
        for line in sys.stdin:
            c = line.strip()
            if c == "cancel": state["cancel"] = True
            if c == "pause": state["pause"] = True
            if c == "resume": state["pause"] = False
        state["cancel"] = True
    threading.Thread(target=listen, daemon=True).start()
    if mode == "crash" and n == 0: os._exit(137)
    if mode == "crash_always": os._exit(137)
    if mode == "oom" and n < 2: emit(type="error", code="out_of_memory", message="Thiếu bộ nhớ"); sys.exit()
    if mode == "gpu" and n == 0: emit(type="error", code="gpu_failed", message="GPU lỗi"); sys.exit()
    if mode == "bad": emit(type="error", code="unsupported", message="File hỏng", hint="Chọn file khác"); sys.exit()
    i = 0
    while mode in ("slow", "stuck") and i < 200:
        if mode == "stuck": time.sleep(60)
        if state["cancel"]: emit(type="cancelled"); os._exit(0)
        if not state["pause"]:
            i += 1; emit(type="progress", progress=i / 200, stage=f"s{i}")
        time.sleep(0.02)
    print("rác không phải JSON", flush=True)
    emit(type="done", result={"degrade": n})
    os._exit(0)
    """
)


@pytest.fixture()
def jm(home, tmp_path, monkeypatch):
    script = tmp_path / "fake.py"
    script.write_text(FAKE, "utf-8")

    def cmd(job_id):
        with db.session() as s:
            j = s.get(Job, job_id)
            return [sys.executable, str(script), j.payload["mode"], str(j.degrade)]

    monkeypatch.setattr(m, "worker_cmd", cmd)
    mgr = m.JobManager({"ai": 1, "render": 2, "io": 2})
    mgr.start()
    yield mgr
    mgr.stop()


def get(job_id):
    with db.session() as s:
        return s.get(Job, job_id)


def wait(job_id, *status, timeout=15, cond=lambda j: True):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        j = get(job_id)
        if j.status in status and cond(j):
            return j
        time.sleep(0.03)
    raise AssertionError(f"còn ở {get(job_id).status}, chờ {status}")


def test_done_and_ignores_stray_output(jm):
    j = wait(jm.submit("preview", "x", {"mode": "ok"}), "done")
    assert j.progress == 1 and j.attempts == 1 and j.finished_at


@pytest.mark.parametrize(("mode", "degrade"), [("crash", 1), ("oom", 2), ("gpu", 2)])
def test_memory_failures_step_down_and_recover(jm, mode, degrade):
    j = wait(jm.submit("analyze", "x", {"mode": mode}), "done")
    assert j.result["degrade"] == degrade and j.attempts > 1


def test_gives_up_after_max_degrade(jm):
    j = wait(jm.submit("analyze", "x", {"mode": "crash_always"}), "error")
    assert j.error_code == "worker_crashed" and j.degrade == m.MAX_DEGRADE and j.attempts == m.MAX_DEGRADE + 1


def test_plain_error_is_not_retried_but_user_can(jm):
    jid = jm.submit("export", "x", {"mode": "bad"})
    j = wait(jid, "error")
    assert (j.error, j.hint, j.attempts) == ("File hỏng", "Chọn file khác", 1)
    with db.session() as s:
        s.get(Job, jid).payload = {"mode": "ok"}
    jm.retry(jid)
    assert wait(jid, "done").error == ""


def test_pause_stops_progress_and_resume_continues(jm):
    jid = jm.submit("export", "x", {"mode": "slow"})
    wait(jid, "running", cond=lambda j: j.progress > 0.02)
    jm.pause(jid)
    time.sleep(0.4)
    a = get(jid).progress
    time.sleep(0.5)
    assert get(jid).status == "paused" and get(jid).progress == a
    jm.resume(jid)
    assert wait(jid, "done").attempts == 1


def test_cancel_running_and_queued(jm):
    a = jm.submit("analyze", "a", {"mode": "slow"}, None)
    wait(a, "running")
    with db.session() as s:
        s.add(Job(id="b", kind="analyze", title="b", payload={"mode": "slow"}, project_id=None))
    time.sleep(0.3)
    assert get("b").status == "queued"  # chỉ một tác vụ AI chạy cùng lúc
    jm.cancel("b")
    assert get("b").status == "cancelled"
    jm.cancel(a)
    wait(a, "cancelled")
    with pytest.raises(Conflict):
        jm.cancel(a)
    jm.retry(a)
    wait(a, "running")


def test_stuck_worker_is_killed(jm):
    jid = jm.submit("export", "x", {"mode": "stuck"})
    wait(jid, "running")
    time.sleep(0.2)
    jm.cancel(jid)
    wait(jid, "cancelled", timeout=12)


def test_duplicate_submissions_refused(jm):
    jid = jm.submit("model_install", "x", {"mode": "slow", "model_id": "m"})
    with pytest.raises(Conflict):
        jm.submit("model_install", "x", {"mode": "slow", "model_id": "m"})
    jm.cancel(jid)


def test_shutdown_marks_interrupted_then_resumes(jm):
    jid = jm.submit("export", "x", {"mode": "slow"})
    wait(jid, "running", cond=lambda j: j.progress > 0)
    jm.stop()
    assert get(jid).status == "interrupted"
    again = m.JobManager({"ai": 1, "render": 1, "io": 1})
    again.start()
    try:
        time.sleep(0.3)
        assert get(jid).status == "interrupted"  # không tự chạy khi người dùng chưa bấm
        again.resume(jid)
        wait(jid, "done")
    finally:
        again.stop()


def test_running_rows_left_by_a_crash_become_interrupted(home):
    with db.session() as s:
        s.add(Job(id="x", kind="export", title="x", payload={}, status="running"))
    mgr = m.JobManager({"ai": 1, "render": 1, "io": 1})
    mgr.start()
    mgr.stop()
    assert get("x").status == "interrupted"
