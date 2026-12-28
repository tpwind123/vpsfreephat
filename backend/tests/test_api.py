import json
import os
import socket
import subprocess
import sys

import httpx
import psutil
import pytest
from fastapi.testclient import TestClient

from aivc import db
from aivc.api.app import create_app
from aivc.errors import AppError
from aivc.jobs.manager import JobManager
from aivc.models import Clip, Product
from aivc.pipeline.base import project_dir
from aivc.services import url_import
from aivc.util import write_json

T = {"Authorization": "Bearer bi-mat"}


@pytest.fixture()
def api(home, monkeypatch):
    mgr = JobManager({"ai": 0, "render": 0, "io": 0})  # nhận tác vụ nhưng không chạy
    with TestClient(create_app("bi-mat", mgr), base_url="http://127.0.0.1", headers=T) as c:
        yield c


def test_rejects_everything_but_the_app(api):
    bare = TestClient(api.app, base_url="http://127.0.0.1")
    assert bare.get("/api/health").status_code == 401
    assert bare.get("/api/health", headers={"Authorization": "Bearer sai"}).status_code == 401
    assert api.get("/api/health", headers={"Host": "evil.com"}).status_code == 403
    assert api.get("/api/health", headers={"Host": "127.0.0.1.evil.com:80"}).status_code == 403
    assert api.get("/api/health", headers={"Origin": "https://evil.com"}).status_code == 403
    assert api.get("/api/health", headers={"Origin": "http://tauri.localhost"}).status_code == 200
    # token trên URL chỉ dùng được cho ảnh/video, không dùng để thao tác
    assert bare.get("/api/health?token=bi-mat").status_code == 401
    assert bare.delete("/media/source/x?token=bi-mat").status_code == 401
    assert bare.get("/media/source/x?token=bi-mat").status_code == 404
    assert api.get("/openapi.json").status_code == 404


def test_real_server_listens_on_loopback_and_dies_with_parent(home):
    parent = subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE)
    srv = subprocess.Popen([sys.executable, "-m", "aivc", "serve", "--parent-pid", str(parent.pid)], stdout=subprocess.PIPE, env={**os.environ, "AIVC_TOKEN": "t"})
    try:
        info = json.loads(srv.stdout.readline())
        # Trên Windows, python.exe của venv chỉ là trình khởi động: server thật là tiến trình con của nó.
        real = psutil.Process(info["pid"])
        assert srv.pid in (real.pid, real.ppid()) and info["token"] == "t"
        addrs = {c.laddr.ip for c in real.net_connections() if c.status == "LISTEN"}
        assert addrs == {"127.0.0.1"}
        parent.kill()
        parent.wait()
        srv.wait(15)
        psutil.wait_procs([real], 5)
        assert not real.is_running()
    finally:
        parent.kill()
        srv.kill()


def test_import_validates_file(api, video, tmp_path):
    r = api.post("/api/projects", json={"path": str(tmp_path / "khong-co.mp4")})
    assert r.status_code >= 400 and r.json()["message"]
    junk = tmp_path / "hỏng.mp4"
    junk.write_bytes(b"0" * 5000)
    r = api.post("/api/projects", json={"path": str(junk)})
    if r.status_code == 200:  # cho nhập thì bước kiểm tra phải bắt lỗi; hiện tại chặn ngay
        pytest.fail("Nhận file hỏng")
    assert api.get("/api/projects").json() == []
    r = api.post("/api/projects", json={"path": str(video), "analyze": True}).json()
    assert r["job_id"]
    assert api.post(f"/api/projects/{r['id']}/analyze", json={}).status_code == 409
    assert api.delete(f"/api/projects/{r['id']}").status_code == 409


@pytest.fixture()
def clip(api, video):
    pid = api.post("/api/projects", json={"path": str(video)}).json()["id"]
    words = [[i * 0.5, i * 0.5 + 0.45, f" từ{i}", 0.9] for i in range(48)]
    sents = [{"i": k, "start": k * 4.0, "end": k * 4.0 + 3.95, "text": f"câu {k}.", "conf": 0.9, "first": k * 8, "last": k * 8 + 7} for k in range(6)]
    d = project_dir(pid) / "artifacts" / "transcribe"
    d.mkdir(parents=True)
    write_json(d / "data.json", {"words": words, "sentences": sents})
    with db.session() as s:
        for x in ("a", "b"):
            s.add(Product(id=x, project_id=pid, name=x.upper(), key=f"L:{x}", status="needs_review", aliases=[], evidence={}))
        s.flush()
        s.add(Clip(id="c", project_id=pid, product_id="a", title="Clip", start=4.0, end=11.95, cues=[], crop={"mode": "auto"}, style={}, tags=[], score_parts={}, needs_review=True))
    return pid


def test_trim_never_cuts_a_word(api, clip):
    r = api.patch("/api/clips/c", json={"start": 5.2, "end": 9.2}).json()
    assert (r["start"], r["end"]) == (5.0, 9.45)
    assert r["text"].split()[0] == "từ10" and r["text"].split()[-1] == "từ18" and r["cues"]
    assert api.patch("/api/clips/c", json={"start": 9.0, "end": 9.3}).status_code == 400


def test_edited_subtitles_survive_trimming(api, clip):
    api.patch("/api/clips/c", json={"cues": [{"start": 2, "end": 4, "text": "Tôi sửa"}]})
    r = api.patch("/api/clips/c", json={"start": 5.0}).json()
    assert r["cues"] == [{"start": 1.0, "end": 3.0, "text": "Tôi sửa"}] and r["cues_edited"]
    r = api.patch("/api/clips/c", json={"reset_cues": True}).json()
    assert not r["cues_edited"] and "từ10" in r["cues"][0]["text"]


def test_confirm_and_merge_products(api, clip):
    r = api.patch("/api/products/a", json={"name": "Kem chống nắng"}).json()
    assert r["status"] == "confirmed" and not api.get("/api/clips/c").json()["needs_review"]
    r = api.post("/api/products/a/merge", json={"into": "b"}).json()
    assert "Kem chống nắng" in r["aliases"] and api.get("/api/clips/c").json()["product_id"] == "b"
    assert [p["id"] for p in api.get(f"/api/projects/{clip}/products").json()] == ["b"]


def test_settings_validation(api):
    s = api.get("/api/settings").json()
    s["export_dir"] = "/tmp/khac"
    s["analysis"]["clip_min"], s["analysis"]["clip_max"] = 80, 60
    assert api.put("/api/settings", json=s).status_code == 400
    s["analysis"]["clip_max"] = 100
    r = api.put("/api/settings", json=s).json()
    assert r["analysis"]["clip_target"] == 80 and r["export_dir"] != "/tmp/khac"
    s["ollama_url"] = "http://example.com:11434"
    assert api.put("/api/settings", json=s).status_code == 400  # Ollama chỉ chạy trên máy này


# ---- nhập từ URL
def test_platforms_get_guidance_not_download(api):
    for u in ("https://www.tiktok.com/@a/live", "https://fb.watch/x", "https://youtu.be/x", "https://live.shopee.vn/x"):
        r = api.post("/api/url/inspect", json={"url": u}).json()
        assert not r["ok"] and "nhập file" in r["message"]
        assert api.post("/api/projects/from-url", json={"url": u, "rights_confirmed": True}).status_code == 400
    assert api.post("/api/projects/from-url", json={"url": "https://x.test/a.mp4"}).json()["code"] == "rights_required"


@pytest.mark.parametrize("u", ["http://127.0.0.1/a.mp4", "http://localhost/a.mp4", "http://192.168.1.1/a.mp4", "http://169.254.169.254/a", "http://[::1]/a.mp4", "file:///etc/passwd", "ftp://x/a.mp4"])
def test_private_addresses_refused(u):
    with pytest.raises(AppError):
        url_import.assert_public(u)


def fake_net(monkeypatch, routes):
    monkeypatch.setattr(socket, "getaddrinfo", lambda h, *a, **k: [(2, 1, 6, "", ("10.0.0.1" if h == "noibo.test" else "93.184.216.34", 443))])
    real = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **k: real(transport=httpx.MockTransport(lambda r: routes(str(r.url))), **k))


def test_url_adapters(monkeypatch):
    m3u = "#EXTM3U\n#EXTINF:60,\na.ts\n"

    def routes(u):
        if u.endswith("chuyen.mp4"):
            return httpx.Response(302, headers={"location": "https://noibo.test/a.mp4"})
        if u.endswith("khoa.mp4"):
            return httpx.Response(403)
        if u.endswith("ok.mp4"):
            return httpx.Response(200, headers={"content-type": "video/mp4"}, content=b"x" * 100)
        if u.endswith("drm.m3u8"):
            return httpx.Response(200, text='#EXTM3U\n#EXT-X-KEY:METHOD=SAMPLE-AES,URI="skd://k"\n#EXTINF:6,\na.ts\n#EXT-X-ENDLIST')
        if u.endswith("dang-live.m3u8"):
            return httpx.Response(200, text=m3u)
        if u.endswith("vod.m3u8"):
            return httpx.Response(200, text=m3u + "#EXT-X-ENDLIST")
        return httpx.Response(200, headers={"content-type": "text/html"}, text="<html>")

    fake_net(monkeypatch, routes)
    look = lambda f: url_import.inspect(f"https://x.test/{f}")  # noqa: E731
    assert look("ok.mp4")["ok"] and look("vod.m3u8")["ok"]
    for f, word in (("chuyen.mp4", "nội bộ"), ("khoa.mp4", "đăng nhập"), ("drm.m3u8", "bảo vệ"), ("dang-live.m3u8", "chưa kết thúc"), ("trang", "trang web")):
        r = look(f)
        assert not r["ok"] and word in r["message"], (f, r)
