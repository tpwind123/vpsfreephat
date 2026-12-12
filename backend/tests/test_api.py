"""API-level tests covering the Phase 1 flow end to end."""

from __future__ import annotations

import os
import shutil

import pytest

from app.services import ffmpeg as ff
from app.services.jobs import execute_job

HAS_FFMPEG = ff.locate("") is not None


def _talent(client, image_bytes, rights=True):
    t = client.post("/api/talents", json={"name": "Lan", "category": "nu", "rights_confirmed": rights,
                                          "hair_style": "tóc dài"}).json()
    img = client.post(f"/api/talents/{t['id']}/images", data={"role": "full_body"},
                      files={"file": ("lan.jpg", image_bytes(), "image/jpeg")})
    assert img.status_code == 200, img.text
    return t, img.json()


def _product(client, image_bytes):
    p = client.post("/api/products", json={"name": "Áo sơ mi linen", "category": "ao_so_mi",
                                           "reference": {"colors": "trắng"}}).json()
    img = client.post(f"/api/products/{p['id']}/images", data={"role": "front"},
                      files={"file": ("shirt.png", image_bytes(500, 500, fmt="PNG"), "image/png")})
    assert img.status_code == 200, img.text
    return p, img.json()


def test_health_and_status(client):
    assert client.get("/api/health").json()["ok"]
    st = client.get("/api/system/status").json()
    assert "ffmpeg" in st["engines"] and "comfyui" in st["engines"]
    assert st["engines"]["face_lock"]["ok"] is False  # Phase 2: honestly reported as not implemented


def test_settings_validation(client):
    r = client.put("/api/settings", json={"max_gpu_jobs": 99})
    assert r.status_code == 400
    r = client.put("/api/settings", json={"performance_mode": "economy", "max_cpu_jobs": 3})
    assert r.status_code == 200 and r.json()["values"]["performance_mode"] == "economy"
    client.put("/api/settings", json={"performance_mode": "balanced"})
    assert client.put("/api/settings", json={"unknown_key": 1}).status_code == 400


def test_hardware_scan(client):
    r = client.post("/api/hardware/scan").json()
    assert r["report"]["assessment"]["tier"]
    assert r["models"], "model fit list must not be empty"


def test_upload_validation(client, image_bytes):
    t = client.post("/api/talents", json={"name": "X"}).json()
    bad = client.post(f"/api/talents/{t['id']}/images", data={"role": "full_body"},
                      files={"file": ("x.jpg", b"not an image", "image/jpeg")})
    assert bad.status_code == 400
    tiny = client.post(f"/api/talents/{t['id']}/images", data={"role": "full_body"},
                       files={"file": ("x.jpg", image_bytes(50, 50), "image/jpeg")})
    assert tiny.status_code == 400
    wrong_role = client.post(f"/api/talents/{t['id']}/images", data={"role": "selfie"},
                             files={"file": ("x.jpg", image_bytes(), "image/jpeg")})
    assert wrong_role.status_code == 400
    # logos are often small: 64x64 is accepted for logos (but not for reference photos)
    logo = client.post("/api/uploads/logo", files={"file": ("l.png", image_bytes(64, 64, fmt="PNG"), "image/png")})
    assert logo.status_code == 200, logo.text
    assert logo.json()["path"].startswith("logos/")


def test_file_path_traversal_blocked(client):
    r = client.get("/api/files/../studio.db")
    assert r.status_code in (400, 404)
    r = client.get("/api/files/..%2F..%2Fstudio.db")
    assert r.status_code in (400, 404)


def test_product_crud_and_filter(client, image_bytes):
    p, _ = _product(client, image_bytes)
    assert client.get("/api/products", params={"q": "linen"}).json()[0]["id"] == p["id"]
    assert client.get("/api/products", params={"category": "giay_dep"}).json() == []
    detail = client.get(f"/api/products/{p['id']}").json()
    assert detail["warnings"], "front-only product must warn that the back is unknown"
    r = client.patch(f"/api/products/{p['id']}", json={"reference": {"colors": "xanh"}})
    assert r.json()["reference"]["colors"] == "xanh"
    assert client.post("/api/products", json={"name": "y", "category": "nope"}).status_code == 400


def test_tryon_not_configured_returns_clear_error(client, image_bytes):
    t, timg = _talent(client, image_bytes)
    p, pimg = _product(client, image_bytes)
    eng = client.get("/api/tryon/engines").json()
    fashn = next(e for e in eng["engines"] if e["id"] == "fashn_vton")
    assert fashn["ready"] is False and fashn["install_state"] == "not_installed"
    r = client.post("/api/tryon/jobs", json={"talent_id": t["id"], "product_id": p["id"],
                                             "person_image_id": timg["id"], "garment_image_id": pimg["id"],
                                             "engine": "fashn_vton", "category": "tops"})
    assert r.status_code == 400 and "CHƯA" in r.json()["detail"]
    assert client.get("/api/tryon/results", params={"talent_id": t["id"]}).json() == []  # no fake images


def test_tryon_requires_rights(client, image_bytes):
    t, timg = _talent(client, image_bytes, rights=False)
    p, pimg = _product(client, image_bytes)
    r = client.post("/api/tryon/jobs", json={"talent_id": t["id"], "product_id": p["id"],
                                             "person_image_id": timg["id"], "garment_image_id": pimg["id"],
                                             "engine": "fashn_vton", "category": "tops"})
    assert r.status_code == 400 and "quyền" in r.json()["detail"]


def test_ai_video_not_configured(client, image_bytes):
    opts = client.get("/api/videos/options").json()
    assert opts["ai"]["available"] is False
    assert opts["ai"]["status_label"] == "CHƯA ĐƯỢC CẤU HÌNH"


def test_model_download_requires_confirmation(client):
    r = client.post("/api/models/wan2.2-ti2v-5b/download", json={"confirm": False})
    assert r.status_code == 400
    # non-commercial model blocked while commercial mode is on (default)
    r = client.post("/api/models/catvton/acknowledge-license")
    assert r.status_code == 400


def test_job_controls(client):
    from app.db.database import session_scope
    from app.db.models import Job

    with session_scope() as db:
        job = Job(type="comfyui.connection_test", status="queued", resource="gpu", payload={})
        db.add(job)
        db.flush()
        jid = job.id
    assert client.post(f"/api/jobs/{jid}/pause").json()["status"] == "paused"
    assert client.post(f"/api/jobs/{jid}/resume").json()["status"] == "queued"
    assert client.post(f"/api/jobs/{jid}/cancel").json()["status"] == "cancelled"
    assert client.post(f"/api/jobs/{jid}/retry").json()["status"] == "queued"
    assert client.post(f"/api/jobs/{jid}/cancel").json()["status"] == "cancelled"
    assert client.delete(f"/api/jobs/{jid}").json()["ok"]


@pytest.mark.skipif(not HAS_FFMPEG, reason="FFmpeg not installed")
def test_full_photo_motion_flow(client, image_bytes, tmp_path):
    """Upload -> manual master frame -> Photo Motion video with text, logo, music -> real MP4."""
    import subprocess

    t, timg = _talent(client, image_bytes)
    p, pimg = _product(client, image_bytes)
    mf = client.post("/api/master-frames/upload", data={"talent_id": t["id"], "product_id": p["id"]},
                     files={"file": ("worn.jpg", image_bytes(720, 960), "image/jpeg")})
    assert mf.status_code == 200, mf.text
    assert mf.json()["source"] == "manual_upload"
    assert "không phải AI" in mf.json()["source_label"]

    paths = ff.locate("")
    music = tmp_path / "m.mp3"
    subprocess.run([paths.ffmpeg, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=330:duration=4",
                    str(music)], check=True)
    up = client.post("/api/uploads/audio", files={"file": ("m.mp3", music.read_bytes(), "audio/mpeg")})
    assert up.status_code == 200, up.text
    logo = client.post("/api/uploads/logo", files={"file": ("logo.png", image_bytes(300, 300, fmt="PNG"), "image/png")})

    body = {
        "kind": "photo_motion", "title": "Test video", "talent_id": t["id"], "product_id": p["id"],
        "aspect_ratio": "9:16", "quality": "draft", "duration": 10, "transition": "fade",
        "music_path": up.json()["path"], "logo_path": logo.json()["path"],
        "scenes": [
            {"source_type": "master_frame", "source_id": mf.json()["id"], "motion": "zoom_in", "text": "Áo sơ mi linen mát mẻ"},
            {"source_type": "reference_image", "source_id": pimg["id"], "motion": "pan_right", "text": ""},
            {"source_type": "master_frame", "source_id": mf.json()["id"], "motion": "ken_burns", "text": "Mua ngay – link ở bio"},
        ],
    }
    r = client.post("/api/videos", json=body)
    assert r.status_code == 200, r.text
    video_id, job_id = r.json()["video"]["id"], r.json()["job"]["id"]
    execute_job(job_id)
    job = client.get(f"/api/jobs/{job_id}").json()
    assert job["status"] == "completed", job["error"]
    v = client.get(f"/api/videos/{video_id}").json()
    assert v["status"] == "completed"
    assert v["kind"] == "photo_motion" and "không phải AI" in v["kind_label"]
    assert (v["width"], v["height"]) == (540, 960)
    assert abs(v["duration_s"] - 10) < 0.3
    assert all(s["status"] == "completed" for s in v["scenes"])
    dl = client.get(f"/api/videos/{video_id}/download")
    assert dl.status_code == 200 and dl.headers["content-type"] == "video/mp4" and len(dl.content) > 10_000
    out = tmp_path / "out.mp4"
    out.write_bytes(dl.content)
    info = ff.probe(paths, out)
    assert info["has_audio"] and info["has_video"]

    # retry reuses cached scene clips (no full re-render)
    before = sorted(x["url"] for x in v["scenes"])
    client.post(f"/api/jobs/{job_id}/retry")
    execute_job(job_id)
    v2 = client.get(f"/api/videos/{video_id}").json()
    assert sorted(x["url"] for x in v2["scenes"]) == before and v2["status"] == "completed"

    dash = client.get("/api/dashboard").json()
    assert dash["counts"]["videos_completed"] >= 1
    assert client.delete(f"/api/videos/{video_id}").json()["ok"]


def test_backup(client):
    r = client.post("/api/system/backup")
    assert r.status_code == 200
    assert any(b["name"] == r.json()["name"] for b in client.get("/api/system/backups").json())


COMFY_URL = os.environ.get("AAVS_TEST_COMFYUI_URL")


@pytest.mark.skipif(not COMFY_URL, reason="set AAVS_TEST_COMFYUI_URL to a running ComfyUI to run this test")
def test_comfyui_connection_workflow(client):
    """Runs the built-in workflow on a REAL ComfyUI server (no mocks)."""
    client.put("/api/settings", json={"comfyui_url": COMFY_URL})
    assert client.get("/api/comfyui/status").json()["online"]
    job = client.post("/api/comfyui/connection-test").json()
    execute_job(job["id"])
    res = client.get(f"/api/jobs/{job['id']}").json()
    assert res["status"] == "completed", res["error"]
    assert res["result"]["output_size"] == [256, 256]
    chk = client.post("/api/workflows/wan22_ti2v_5b_i2v/check").json()
    assert chk["missing_nodes"] == []  # every node class of the Wan template exists in ComfyUI


def teardown_module(_):
    shutil.rmtree(os.path.join(os.environ["AAVS_DATA_DIR"], "storage", "videos"), ignore_errors=True)


@pytest.mark.skipif(not COMFY_URL or not HAS_FFMPEG, reason="needs a running ComfyUI (AAVS_TEST_COMFYUI_URL) and FFmpeg")
def test_comfyui_engine_pipelines_with_stub_workflows(client, image_bytes):
    """Exercise the ComfyUI try-on and image-to-video code paths on a REAL ComfyUI.

    The workflows below only use core nodes (blend / repeat images); they are
    test doubles for the plumbing, NOT AI models, and are never shipped.
    """
    client.put("/api/settings", json={"comfyui_url": COMFY_URL})
    tryon_wf = {
        "1": {"class_type": "LoadImage", "inputs": {"image": "x.png"}},
        "2": {"class_type": "LoadImage", "inputs": {"image": "y.png"}},
        "3": {"class_type": "ImageScale", "inputs": {"image": ["2", 0], "upscale_method": "bilinear",
                                                     "width": 512, "height": 512, "crop": "center"}},
        "4": {"class_type": "ImageScale", "inputs": {"image": ["1", 0], "upscale_method": "bilinear",
                                                     "width": 512, "height": 512, "crop": "center"}},
        "5": {"class_type": "ImageBlend", "inputs": {"image1": ["4", 0], "image2": ["3", 0], "blend_factor": 0.5,
                                                     "blend_mode": "normal"}},
        "6": {"class_type": "SaveImage", "inputs": {"images": ["5", 0], "filename_prefix": "aavs/test_tryon"}},
    }
    r = client.post("/api/workflows", json={
        "key": "test-stub-tryon", "name": "stub", "task": "virtual_tryon", "workflow": tryon_wf,
        "bindings": {"person_image": {"node": "1", "field": "image", "type": "image"},
                     "garment_image": {"node": "2", "field": "image", "type": "image"}},
        "outputs": {"images": {"node": "6"}}})
    assert r.status_code == 200, r.text
    t, timg = _talent(client, image_bytes)
    p, pimg = _product(client, image_bytes)
    job = client.post("/api/tryon/jobs", json={"talent_id": t["id"], "product_id": p["id"],
                                               "person_image_id": timg["id"], "garment_image_id": pimg["id"],
                                               "engine": "comfyui:test-stub-tryon", "variants": 2}).json()
    execute_job(job["id"])
    res = client.get(f"/api/jobs/{job['id']}").json()
    assert res["status"] == "completed", res["error"]
    imgs = client.get("/api/tryon/results", params={"job_id": job["id"]}).json()
    assert len(imgs) == 2 and all(i["engine"] == "comfyui" and i["width"] == 512 for i in imgs)
    mf = client.post("/api/master-frames/from-generated", json={"generated_image_id": imgs[0]["id"]}).json()
    assert mf["source"] == "ai_tryon"

    i2v_wf = {
        "1": {"class_type": "LoadImage", "inputs": {"image": "x.png"}},
        "2": {"class_type": "ImageScale", "inputs": {"image": ["1", 0], "upscale_method": "bilinear",
                                                     "width": 256, "height": 448, "crop": "center"}},
        "3": {"class_type": "RepeatImageBatch", "inputs": {"image": ["2", 0], "amount": 17}},
        "4": {"class_type": "SaveImage", "inputs": {"images": ["3", 0], "filename_prefix": "aavs/test_i2v"}},
    }
    r = client.post("/api/workflows", json={
        "key": "test-stub-i2v", "name": "stub i2v", "task": "image_to_video", "workflow": i2v_wf,
        "bindings": {"start_image": {"node": "1", "field": "image", "type": "image"},
                     "length": {"node": "3", "field": "amount", "type": "int"}},
        "outputs": {"frames": {"node": "4"}, "fps": 24}})
    assert r.status_code == 200, r.text
    v = client.post("/api/videos", json={
        "kind": "ai_generated", "workflow_key": "test-stub-i2v", "quality": "draft", "scene_duration": 1.0,
        "transition": "none", "scenes": [{"source_type": "master_frame", "source_id": mf["id"], "motion": "turn"}]})
    assert v.status_code == 200, v.text
    execute_job(v.json()["job"]["id"])
    res = client.get(f"/api/jobs/{v.json()['job']['id']}").json()
    assert res["status"] == "completed", res["error"]
    video = client.get(f"/api/videos/{v.json()['video']['id']}").json()
    assert video["kind"] == "ai_generated" and video["status"] == "completed"
    assert video["scenes"][0]["qc_status"] == "NOT_CHECKED"  # no invented QC score
    for key in ("test-stub-tryon", "test-stub-i2v"):
        client.delete(f"/api/workflows/{key}")
