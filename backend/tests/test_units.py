"""Unit tests for pure logic (no HTTP)."""

from __future__ import annotations

import pytest

from app.services import ffmpeg as ff
from app.services import hardware, model_catalog, workflows
from app.services.jobs import UserFacingError
from app.services.video_service import build_ai_prompt, scene_durations


# -- hardware -----------------------------------------------------------------
def _nv(vram):
    return {"available": True, "gpus": [{"name": "RTX Test", "vram_total_gb": vram}], "cuda_driver_version": "12.4"}


@pytest.mark.parametrize("nvidia,tier,tryon,video", [
    ({"available": False}, "cpu_only", False, False),
    (_nv(4.0), "gpu_low", False, False),
    (_nv(6.0), "gpu_entry", True, False),
    (_nv(8.0), "gpu_mid", True, True),
    (_nv(12.0), "gpu_high", True, True),
    (_nv(24.0), "gpu_ultra", True, True),
])
def test_assess_tiers(nvidia, tier, tryon, video):
    a = hardware.assess(nvidia, 32.0, [])
    assert a["tier"] == tier
    assert a["can_ai_tryon"] is tryon
    assert a["can_ai_video"] is video
    assert a["can_photo_motion"] is True


def test_assess_low_ram_note():
    a = hardware.assess(_nv(12.0), 8.0, [])
    assert any("RAM" in n for n in a["notes"])


def test_detect_runs_without_gpu(tmp_path):
    r = hardware.detect(tmp_path)
    assert {"os", "cpu", "ram", "nvidia", "disk", "assessment"} <= set(r)
    assert r["disk"]["free_gb"] is not None


# -- catalog / licenses ----------------------------------------------------------
def test_catalog_entries_are_complete():
    cat = model_catalog.load_catalog()
    keys = set()
    for m in cat["models"]:
        assert m["key"] not in keys
        keys.add(m["key"])
        lic = m["license"]
        assert lic["commercial_use"] in ("allowed", "needs_review", "not_allowed")
        assert lic["sources"], f"{m['key']} needs official sources"
        for f in m.get("files", []):
            assert f["url"].startswith("https://huggingface.co/") or f["url"].startswith("https://github.com/")
            assert f["size_gb"] > 0


def test_non_commercial_models_flagged():
    assert model_catalog.get_entry("catvton")["license"]["commercial_use"] == "not_allowed"
    assert model_catalog.get_entry("idm-vton")["license"]["commercial_use"] == "not_allowed"
    # FASHN weights are Apache-2.0 but its human parser is NVIDIA non-commercial
    assert model_catalog.get_entry("fashn-vton-1.5")["license"]["commercial_use"] == "needs_review"


def test_compatibility():
    entry = model_catalog.get_entry("wan2.2-ti2v-5b")
    hw_none = {"assessment": {"best_gpu_vram_gb": 0}, "ram": {"total_gb": 32}, "disk": {"free_gb": 500}}
    assert model_catalog.compatibility(entry, hw_none)["status"] == "incompatible"
    hw_mid = {"assessment": {"best_gpu_vram_gb": 8}, "ram": {"total_gb": 32}, "disk": {"free_gb": 500}}
    assert model_catalog.compatibility(entry, hw_mid)["status"] == "limited"
    hw_hi = {"assessment": {"best_gpu_vram_gb": 16}, "ram": {"total_gb": 32}, "disk": {"free_gb": 500}}
    assert model_catalog.compatibility(entry, hw_hi)["status"] == "compatible"
    hw_disk = {"assessment": {"best_gpu_vram_gb": 16}, "ram": {"total_gb": 32}, "disk": {"free_gb": 5}}
    assert model_catalog.compatibility(entry, hw_disk)["status"] == "incompatible"
    assert model_catalog.compatibility(entry, None)["status"] == "unknown"


# -- ffmpeg filter builders -------------------------------------------------------
@pytest.mark.parametrize("motion", list(ff.MOTIONS))
def test_zoompan_expr_all_motions(motion):
    z, x, y = ff.zoompan_expr(motion, 0.15, 90)
    assert z and x and y


def test_zoompan_rejects_unknown():
    with pytest.raises(UserFacingError):
        ff.zoompan_expr("teleport", 0.1, 10)


def test_xfade_offsets():
    graph, total = ff.xfade_filter([3.0, 3.0, 3.0], "fade", 0.5)
    assert "offset=2.500" in graph and "offset=5.000" in graph
    assert total == pytest.approx(8.0)


def test_scene_durations_math():
    d = scene_durations(3, 15, "fade", 0.5)
    assert len(d) == 3
    # total after overlaps must equal the requested duration
    assert sum(d) - 2 * 0.5 == pytest.approx(15, abs=0.01)
    assert scene_durations(2, 10, "none", 0.5) == [5.0, 5.0]
    with pytest.raises(UserFacingError):
        scene_durations(10, 5, "fade", 0.5)


def test_audio_filter_variants():
    assert "[aout]" in ff.audio_filter(10, 1, 0.3, None, 1.0)
    assert "amix=inputs=2" in ff.audio_filter(10, 1, 0.3, 2, 1.0)


def test_resolution():
    assert ff.resolution("9:16", "high") == (1080, 1920)
    with pytest.raises(UserFacingError):
        ff.resolution("4:3", "high")


def test_ai_prompt_keeps_identity_and_product():
    p = build_ai_prompt("catwalk", "luxury", "slow dolly in")
    assert "same face" in p and "same logo" in p
    with pytest.raises(UserFacingError):
        build_ai_prompt("moonwalk", "luxury", "")


# -- workflows ---------------------------------------------------------------------
WF = {
    "1": {"class_type": "LoadImage", "inputs": {"image": "a.png"}},
    "2": {"class_type": "LoadImage", "inputs": {"image": "b.png"}},
    "3": {"class_type": "KSampler", "inputs": {"seed": 1, "model": ["9", 0]}},
    "4": {"class_type": "SaveImage", "inputs": {"images": ["3", 0], "filename_prefix": "x"}},
}


def test_reject_ui_format():
    with pytest.raises(workflows.WorkflowError):
        workflows.validate_api_workflow({"nodes": [], "links": []})


def test_bindings_validation_and_apply():
    b = workflows.validate_bindings(WF, "virtual_tryon", {
        "person_image": {"node": "1", "field": "image", "type": "image"},
        "garment_image": {"node": "2", "field": "image", "type": "image"},
        "seed": {"node": "3", "field": "seed", "type": "int"},
    })
    out = workflows.apply_bindings(WF, b, {"person_image": "p.png", "garment_image": "g.png", "seed": "42"})
    assert out["1"]["inputs"]["image"] == "p.png" and out["3"]["inputs"]["seed"] == 42
    assert WF["1"]["inputs"]["image"] == "a.png"  # original untouched
    with pytest.raises(workflows.WorkflowError):
        workflows.validate_bindings(WF, "virtual_tryon", {"person_image": {"node": "1", "field": "image"}})
    with pytest.raises(workflows.WorkflowError):  # linked input cannot be bound
        workflows.validate_bindings(WF, "connection_test", {"input_image": {"node": "3", "field": "model"}})


def test_static_check():
    info = {"LoadImage": {"input": {"required": {"image": [["a.png", "b.png"]]}}},
            "KSampler": {"input": {"required": {"seed": ["INT", {}]}}},
            "UNETLoader": {"input": {"required": {"unet_name": [["other.safetensors"]]}}}}
    wf = {**WF, "5": {"class_type": "UNETLoader", "inputs": {"unet_name": "wan.safetensors"}}}
    res = workflows.static_check(info, wf, {"p": {"node": "1", "field": "image"}})
    assert "SaveImage" in res["missing_nodes"]
    assert res["missing_values"][0]["value"] == "wan.safetensors"
    assert not res["ok"]


def test_builtin_workflows_valid():
    import json

    for p in workflows.BUILTIN_DIR.glob("*.json"):
        d = json.loads(p.read_text(encoding="utf-8"))
        wf = workflows.validate_api_workflow(d["workflow"])
        workflows.validate_bindings(wf, d["task"], d["bindings"])
        assert workflows.output_nodes(wf, d["outputs"])


def test_ffmpeg_candidates_accepts_folder(tmp_path):
    exe = "ffmpeg.exe" if ff.IS_WINDOWS else "ffmpeg"
    cands = ff._candidates(str(tmp_path))
    assert str(tmp_path / exe) in cands and str(tmp_path / "bin" / exe) in cands


def test_check_hardware_cli(capsys):
    from app.cli import check_hardware

    assert check_hardware.main([]) == 0
    out = capsys.readouterr().out
    assert "ĐÁNH GIÁ" in out and "FASHN VTON v1.5" in out
    assert "Không có model nào được tải tự động" in out


def test_install_fashn_cli_dry_run(monkeypatch, capsys):
    from app.cli import install_fashn_vton as inst

    assert inst.torch_index("12.8").endswith("cu128")
    assert inst.torch_index("12.4").endswith("cu126")
    assert inst.torch_index(None).endswith("cu126")
    monkeypatch.setattr(hardware, "nvidia_gpus", lambda: {"available": False, "reason": "test"})
    assert inst.main(["--dry-run"]) == 2  # refuses without a GPU
    gpu = {"available": True, "cuda_driver_version": "12.8",
           "gpus": [{"name": "Test GPU", "vram_total_gb": 12.0}]}
    monkeypatch.setattr(hardware, "nvidia_gpus", lambda: gpu)
    assert inst.main(["--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "NVIDIA Source Code License" in out and "Không cài gì" in out
    assert not (inst.ENGINE_DIR / "venv").exists()
