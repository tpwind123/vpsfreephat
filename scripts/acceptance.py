"""Nghiệm thu 13 tiêu chí trên backend thật (mã nguồn hoặc bản đóng gói), qua đúng HTTP API mà giao diện dùng.

  python scripts/acceptance.py VIDEO.mp4 [--truth VIDEO.truth.json] [--home DIR] [--exe backend.exe]
         [--models whisper-small,yolox-s] [--products "Tên A,Tên B"] [--report out.json] [--kill-test]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

import httpx
import psutil

BACKEND = Path(__file__).resolve().parents[1] / "backend"


class Server:
    def __init__(self, exe: str | None, home: str, env: dict | None = None):
        cmd = [exe] if exe else [sys.executable, "-m", "aivc"]
        self.p = subprocess.Popen(
            [*cmd, "serve"], stdout=subprocess.PIPE, cwd=None if exe else BACKEND, env={**os.environ, "AIVC_HOME": home, **(env or {})},
        )  # fmt: skip
        info = json.loads(self.p.stdout.readline())
        self.base, self.token = f"http://127.0.0.1:{info['port']}", info["token"]
        self.c = httpx.Client(base_url=self.base, headers={"Authorization": f"Bearer {self.token}"}, timeout=60, trust_env=False)

    def call(self, method: str, url: str, **kw):
        r = self.c.request(method, url, **kw)
        if r.status_code >= 400:
            raise RuntimeError(f"{method} {url} → {r.status_code} {r.text}")
        return r.json()

    def get(self, u, **kw):
        return self.call("GET", u, **kw)

    def post(self, u, body=None):
        return self.call("POST", u, json=body or {})

    def patch(self, u, body):
        return self.call("PATCH", u, json=body)

    def wait(self, job_id: str, on_tick=None, timeout: float = 36000) -> dict:
        t0, last = time.time(), ""
        while True:
            j = self.get(f"/api/jobs/{job_id}")
            line = f"{j['stage']} {j['message']}"
            if line != last and "-v" in sys.argv:
                print(f"   {j['progress'] * 100:5.1f}% {line}")
            last = line
            if on_tick:
                on_tick(j)
            if j["status"] in ("done", "error", "cancelled", "interrupted"):
                return j
            if time.time() - t0 > timeout:
                raise TimeoutError(job_id)
            time.sleep(0.4)

    def close(self, hard: bool = False):
        if hard:
            for c in psutil.Process(self.p.pid).children(recursive=True):
                c.kill()
            self.p.kill()
        else:
            self.p.terminate()
        self.p.wait(20)


def norm(s: str) -> list[str]:
    return re.findall(r"\w+", unicodedata.normalize("NFC", s).lower())


def wer(ref: list[str], hyp: list[str]) -> float:
    prev = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        cur = [i]
        for j, h in enumerate(hyp, 1):
            cur.append(min(prev[j] + 1, cur[-1] + 1, prev[j - 1] + (r != h)))
        prev = cur
    return prev[-1] / max(1, len(ref))


def ffprobe(path: str) -> dict:
    exe = os.environ.get("AIVC_FFMPEG_DIR")
    cmd = str(Path(exe) / "ffprobe") if exe else "ffprobe"
    r = subprocess.run([cmd, "-v", "error", "-show_streams", "-show_format", "-of", "json", path], capture_output=True, check=True)
    return json.loads(r.stdout)


MATCH = {
    "sunscreen": "chống nắng", "airfryer": "nồi chiên", "tshirt": "áo thun", "headphone": "tai nghe",
    "lipstick": "son", "bottle": "bình giữ nhiệt", "hairdryer": "máy sấy", "fishsauce": "nước mắm",
    "backpack": "balo", "keyboard": "bàn phím", "vitamin": "vitamin", "blanket": "chăn",
    "serum": "serum", "fan": "quạt", "lego": "xếp hình", "shoes": "giày",
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--truth")
    ap.add_argument("--home", required=True)
    ap.add_argument("--exe")
    ap.add_argument("--models", default="whisper-small,yolox-s")
    ap.add_argument("--products", default="", help="tên sản phẩm đưa vào thư viện trước khi phân tích")
    ap.add_argument("--report")
    ap.add_argument("--kill-test", action="store_true", help="giết tiến trình AI giữa chừng để thử tự phục hồi")
    ap.add_argument("--max-exports", type=int, default=4)
    ap.add_argument("-v", action="store_true")
    a = ap.parse_args()
    results: list[dict] = []
    truth = json.loads(Path(a.truth).read_text("utf-8")) if a.truth else None

    def check(n: str, name: str, ok: bool, detail: str = "") -> None:
        results.append({"id": n, "name": name, "ok": bool(ok), "detail": detail})
        print(f"[{'ĐẠT' if ok else 'LỖI'}] {n}. {name} — {detail}", flush=True)

    # Tiêu chí 13a: yêu cầu GPU trên máy không dùng được GPU phải tự lùi về CPU.
    srv = Server(a.exe, a.home, {"AIVC_FORCE_CPU": "1"})
    st = srv.get("/api/settings")
    srv.call("PUT", "/api/settings", json={**st, "device": "cuda"})
    hw = srv.get("/api/hardware")
    for m in [x for x in a.models.split(",") if x]:
        info = next(x for x in srv.get("/api/models")["models"] if x["id"] == m)
        if not info["installed"]:
            j = srv.wait(srv.post(f"/api/models/{m}/install")["job_id"])
            print(f"   cài {m}: {j['status']} {j['error']} {j['hint']}")
    ids = [srv.post("/api/catalog", {"name": n.strip()})["id"] for n in a.products.split(",") if n.strip()]

    pid = srv.post("/api/projects", {"path": str(Path(a.video).resolve()), "catalog_ids": ids})["id"]
    p = srv.get(f"/api/projects/{pid}")
    check("1", "Nhập video", p["duration"] > 0, f"{p['duration']:.0f}s {p['media_info']['video']['width']}x{p['media_info']['video']['height']}")

    killed = {"n": 0}

    def tick(j):
        if a.kill_test and not killed["n"] and j["status"] == "running" and j["stage"] == "transcribe":
            for c in psutil.Process(srv.p.pid).children(recursive=True):
                if "worker" in " ".join(c.cmdline()):
                    c.kill()
                    killed["n"] += 1

    t0 = time.time()
    job = srv.wait(srv.post(f"/api/projects/{pid}/analyze")["job_id"], tick)
    took = time.time() - t0
    print(f"   phân tích: {job['status']} trong {took:.0f}s ({p['duration'] / took:.1f}x thời gian thực) {job['error']} {job['hint']}")
    print("   ", json.dumps(job["result"], ensure_ascii=False))
    if job["status"] != "done":
        print(srv.get(f"/api/jobs/{job['id']}/log")["text"][-3000:])
        return 1

    tr = srv.get(f"/api/projects/{pid}/transcript")["sentences"]
    mono = all(x["end"] > x["start"] for x in tr) and all(y["start"] >= x["start"] for x, y in zip(tr, tr[1:], strict=False))
    d = f"{len(tr)} câu, model {srv.get(f'/api/projects/{pid}/transcript')['model']}"
    if truth:
        w = wer(norm(" ".join(s["text"] for s in truth["sentences"])), norm(" ".join(s["text"] for s in tr)))
        d += f", WER {w:.1%}"
    check("2", "Transcript có timestamp", bool(tr) and mono, d)

    prods = [x for x in srv.get(f"/api/projects/{pid}/products") if x["status"] != "rejected"]
    names = {x["id"]: x["name"] for x in prods}
    desc = "; ".join(f"{x['name']} ({x['confidence']:.2f}, {x['status']})" for x in prods)
    want = {b["product"] for b in truth["blocks"] if b["product"]} if truth else set()
    found = {k for k in want if any(MATCH[k] in n.lower() for n in names.values())}
    extra = [n for n in names.values() if want and not any(MATCH[k] in n.lower() for k in want)]
    check("3", "Phát hiện sản phẩm", (found == want and not extra) if truth else len(prods) >= 3, desc + (f" | THỪA {extra}" if extra else ""))

    segs = srv.get(f"/api/projects/{pid}/segments")
    if truth:
        good = total = 0
        for i in range(int(truth["duration"] * 2)):
            t = i / 2
            real = next((b["product"] for b in truth["blocks"] if b["start"] <= t < b["end"]), None)
            got = next((names.get(s["product_id"], "") for s in segs if s["start"] <= t < s["end"] and s["product_id"]), None)
            total += 1
            good += (got is None) if real is None else bool(got and MATCH[real] in got.lower())
        check("4", "Phân nhóm các đoạn", good / total > 0.9, f"{len(segs)} đoạn, đúng {good / total:.1%} thời lượng")
    else:
        check("4", "Phân nhóm các đoạn", bool(segs), f"{len(segs)} đoạn, {sum(s['needs_review'] for s in segs)} cần kiểm tra")

    clips = srv.get(f"/api/projects/{pid}/clips")
    per = {n: sum(c["product_id"] == i for c in clips) for i, n in names.items()}
    check("5", "Mỗi sản phẩm có clip riêng", all(per.values()) and bool(per), json.dumps(per, ensure_ascii=False))

    cut_words = 0
    for c in clips:
        for w in srv.get(f"/api/clips/{c['id']}/words", params={"pad": 2}):
            cut_words += any(w[0] + 0.03 < e < w[1] - 0.03 for e in (c["start"], c["end"]))
    d, ok = f"{cut_words} từ bị cắt ngang ở {len(clips) * 2} điểm cắt", cut_words == 0
    if truth:
        broken = []
        for c in clips:
            for s in truth["sentences"]:
                inside = min(c["end"], s["end"]) - max(c["start"], s["start"])
                if 0.25 < inside < (s["end"] - s["start"]) - 0.25:
                    broken.append((round(c["start"], 1), round(c["end"], 1), s["text"][:40]))
        d += f"; {len(broken)} câu gốc bị cắt giữa chừng {broken[:3] or ''}"
        ok = ok and not broken
    check("6", "Không cắt mất câu", ok, d)

    late, n_cues = [], 0
    for c in clips:
        full = srv.get(f"/api/clips/{c['id']}")
        ws = srv.get(f"/api/clips/{c['id']}/words", params={"pad": 0})
        for q in full["cues"]:
            n_cues += 1
            first = q["text"].split()[0]
            near = [abs(w[0] - c["start"] - q["start"]) for w in ws if w[2] == first]
            late.append(min(near, default=9))
    d = f"{n_cues} dòng, lệch tối đa {max(late, default=0):.2f}s so với từ nói"
    ok = n_cues > 0 and max(late) < 0.15
    if truth and tr:
        off = []
        for s in truth["sentences"]:
            m = min(tr, key=lambda x: abs(x["start"] - s["start"]))
            off.append(abs(m["start"] - s["start"]))
        off.sort()
        d += f"; mốc câu so với đáp án: trung vị {off[len(off) // 2]:.2f}s, p90 {off[int(len(off) * 0.9)]:.2f}s"
        ok = ok and off[len(off) // 2] < 0.3
    check("7", "Phụ đề đồng bộ", ok, d)

    best = sorted(clips, key=lambda c: -c["score"])
    first_of = list({c["product_id"]: c for c in reversed(best)}.values())[: a.max_exports]
    c0 = first_of[0]
    pj = srv.wait(srv.post(f"/api/clips/{c0['id']}/preview")["job_id"])
    r = srv.c.get(f"/media/preview/{c0['id']}", params={"token": srv.token}, headers={"Range": "bytes=0-99", "Authorization": ""})
    check("9", "Xem trước", pj["status"] == "done" and r.status_code == 206, f"{pj['status']} {pj['error']} HTTP {r.status_code}")

    ed = srv.patch(f"/api/clips/{c0['id']}", {"end": c0["end"] - 3, "title": "Clip đã sửa: thử/nghiệm?"})
    cues = ed["cues"]
    cues[0]["text"] = "Phụ đề đã sửa tay"
    ed = srv.patch(f"/api/clips/{c0['id']}", {"cues": cues})
    check("10", "Chỉnh sửa", ed["end"] < c0["end"] and ed["cues"][0]["text"] == "Phụ đề đã sửa tay" and ed["cues_edited"], f"{c0['end']:.2f}→{ed['end']:.2f}")

    ex = srv.wait(srv.post("/api/exports", {"clip_ids": [c["id"] for c in first_of]})["job_id"])
    files = [e["path"] for e in ex["result"].get("exports", [])]
    probs, sizes = [], set()
    for f in files:
        pr = ffprobe(f)
        v = next(s for s in pr["streams"] if s["codec_type"] == "video")
        au = next(s for s in pr["streams"] if s["codec_type"] == "audio")
        sizes.add((v["width"], v["height"]))
        if (v["codec_name"], au["codec_name"]) != ("h264", "aac") or not Path(f).with_suffix(".srt").exists():
            probs.append(f)
        if abs(float(v["duration"]) - float(au["duration"])) > 0.2:
            probs.append(f"lệch tiếng/hình {f}")
    crop = srv.get(f"/api/clips/{first_of[-1]['id']}")["crop"]
    check("8", "Crop 9:16", sizes == {(1080, 1920)}, f"{sizes}, {len(crop.get('keys', []))} mốc khung, bám chủ thể {crop.get('tracked', 0):.0%}")
    check("11", "Xuất MP4", len(files) == len(first_of) and not probs, f"{len(files)} file H.264/AAC + SRT {probs or ''} {ex['error']}")

    srv.patch(f"/api/clips/{first_of[-1]['id']}", {"title": "Chỉ đổi tên", "tags": ["moi"]})
    t0 = time.time()
    ex2 = srv.wait(srv.post("/api/exports", {"clip_ids": [first_of[-1]["id"]]})["job_id"])
    e2 = ex2["result"]["exports"][0]
    check("11b", "Đổi metadata không render lại", e2["reused"] and "Chỉ đổi tên" in e2["path"], f"dùng lại bản cũ, {time.time() - t0:.1f}s")

    before = (len(srv.get("/api/projects")), len(srv.get(f"/api/projects/{pid}/clips")), len(srv.get("/api/exports")))
    srv.close(hard=True)
    srv = Server(a.exe, a.home)
    after = (len(srv.get("/api/projects")), len(srv.get(f"/api/projects/{pid}/clips")), len(srv.get("/api/exports")))
    title = srv.get(f"/api/clips/{c0['id']}")["title"]
    t0 = time.time()
    again = srv.wait(srv.post(f"/api/projects/{pid}/analyze")["job_id"])
    kept = srv.get(f"/api/clips/{c0['id']}")["cues_edited"]
    check("12", "Tắt đột ngột rồi mở lại vẫn còn dự án", before == after and title.startswith("Clip đã sửa") and kept, f"{after} dự án/clip/bản xuất")
    check("12b", "Phân tích lại dùng kết quả đã lưu", again["status"] == "done" and "transcribe" not in again["result"]["timings"], f"{time.time() - t0:.1f}s, bước chạy lại: {list(again['result']['timings'])}")

    d = f"yêu cầu cuda → chạy {hw['profile']['device']} ({hw['profile']['reason']})"
    ok = hw["profile"]["device"] == "cpu"
    if a.kill_test:
        ok = ok and killed["n"] == 1 and job["status"] == "done" and job["attempts"] == 2
        d += f"; giết tiến trình AI giữa chừng → tự chạy lại lần {job['attempts']}, hạ {job['degrade']} bậc, {job['status']}"
    check("13", "Mất GPU / thiếu bộ nhớ", ok, d)
    left = srv.get("/api/jobs")
    check("—", "Không còn tác vụ treo", all(j["status"] == "done" for j in left), f"{len(left)} tác vụ")
    srv.close()

    bad = [r["id"] for r in results if not r["ok"]]
    print(f"\n{len(results) - len(bad)}/{len(results)} đạt" + (f", lỗi: {bad}" if bad else ""))
    if a.report:
        Path(a.report).write_text(json.dumps({"video": a.video, "duration": p["duration"], "analyze_seconds": round(took, 1), "job": job["result"],
                                              "hardware": {k: hw[k] for k in ("os", "cpu", "ram", "gpus")}, "results": results}, ensure_ascii=False, indent=1), "utf-8")  # fmt: skip
    return 1 if bad else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
