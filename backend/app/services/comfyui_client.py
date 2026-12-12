"""Client for the local ComfyUI HTTP / WebSocket API.

Endpoints used (all part of ComfyUI's built-in server, see ComfyUI/server.py):
    GET  /system_stats          -> version, devices, VRAM
    GET  /object_info           -> installed node classes (to check custom nodes)
    GET  /models/{folder}       -> model files ComfyUI can see
    POST /upload/image          -> send an input image
    POST /prompt                -> queue a workflow (API format)
    GET  /history/{prompt_id}   -> outputs + status when finished
    GET  /view                  -> download an output file
    POST /interrupt             -> stop the running prompt
    POST /free                  -> unload models / free VRAM
    WS   /ws?clientId=...       -> live progress (optional)
"""

from __future__ import annotations

import json
import logging
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import httpx

from app.services.jobs import UserFacingError

log = logging.getLogger(__name__)


class ComfyUIError(UserFacingError):
    pass


@dataclass
class OutputFile:
    node_id: str
    filename: str
    subfolder: str
    type: str
    kind: str  # images | gifs | videos | audio ...


class ComfyUIClient:
    def __init__(self, base_url: str, timeout: float = 30.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.client_id = uuid.uuid4().hex

    # -- basic calls -------------------------------------------------------
    def _client(self, timeout: float | None = None) -> httpx.Client:
        # trust_env=False: never route localhost traffic through a system proxy
        return httpx.Client(base_url=self.base_url, timeout=timeout or self.timeout, trust_env=False)

    def _get(self, path: str, **kw) -> Any:
        try:
            with self._client(kw.pop("timeout", None)) as c:
                r = c.get(path, **kw)
        except httpx.HTTPError as e:
            raise ComfyUIError(
                f"Không kết nối được ComfyUI tại {self.base_url}. Hãy mở ComfyUI trước (xem Hướng dẫn). Chi tiết: {e}"
            ) from e
        if r.status_code != 200:
            raise ComfyUIError(f"ComfyUI trả về lỗi {r.status_code} cho {path}: {r.text[:300]}")
        return r

    def system_stats(self) -> dict[str, Any]:
        return self._get("/system_stats", timeout=5).json()

    def ping(self) -> dict[str, Any]:
        """Never raises: returns {"online": bool, ...} for status widgets."""
        try:
            stats = self.system_stats()
        except ComfyUIError as e:
            return {"online": False, "url": self.base_url, "error": str(e)}
        devices = stats.get("devices", [])
        return {
            "online": True,
            "url": self.base_url,
            "version": stats.get("system", {}).get("comfyui_version"),
            "pytorch": stats.get("system", {}).get("pytorch_version"),
            "devices": [
                {"name": d.get("name"), "type": d.get("type"),
                 "vram_total_gb": round((d.get("vram_total") or 0) / 1024**3, 1),
                 "vram_free_gb": round((d.get("vram_free") or 0) / 1024**3, 1)}
                for d in devices
            ],
        }

    def object_info(self) -> dict[str, Any]:
        return self._get("/object_info", timeout=60).json()

    def list_models(self, folder: str) -> list[str]:
        try:
            return self._get(f"/models/{folder}").json()
        except ComfyUIError:
            return []

    def missing_nodes(self, workflow: dict[str, Any]) -> list[str]:
        info = self.object_info()
        classes = {n.get("class_type") for n in workflow.values() if isinstance(n, dict)}
        return sorted(c for c in classes if c and c not in info)

    def upload_image(self, path: Path) -> str:
        """Upload into ComfyUI's input folder; returns the name to put in LoadImage."""
        name = f"aavs_{uuid.uuid4().hex[:12]}{path.suffix.lower()}"
        try:
            with self._client(120) as c, path.open("rb") as fh:
                r = c.post("/upload/image", files={"image": (name, fh, "application/octet-stream")},
                           data={"overwrite": "true", "type": "input"})
        except httpx.HTTPError as e:
            raise ComfyUIError(f"Không gửi được ảnh tới ComfyUI: {e}") from e
        if r.status_code != 200:
            raise ComfyUIError(f"ComfyUI từ chối ảnh ({r.status_code}): {r.text[:300]}")
        data = r.json()
        return f"{data['subfolder']}/{data['name']}" if data.get("subfolder") else data["name"]

    def queue_prompt(self, workflow: dict[str, Any]) -> str:
        try:
            with self._client() as c:
                r = c.post("/prompt", json={"prompt": workflow, "client_id": self.client_id})
        except httpx.HTTPError as e:
            raise ComfyUIError(f"Không gửi được workflow tới ComfyUI: {e}") from e
        if r.status_code != 200:
            raise ComfyUIError("ComfyUI từ chối workflow: " + _format_prompt_error(r))
        return r.json()["prompt_id"]

    def history(self, prompt_id: str) -> dict[str, Any] | None:
        data = self._get(f"/history/{prompt_id}").json()
        return data.get(prompt_id)

    def interrupt(self, prompt_id: str | None = None) -> None:
        try:
            with self._client(5) as c:
                c.post("/interrupt", json={"prompt_id": prompt_id} if prompt_id else {})
                if prompt_id:  # also drop it from the queue if it had not started
                    c.post("/queue", json={"delete": [prompt_id]})
        except httpx.HTTPError:
            pass

    def free_memory(self) -> None:
        try:
            with self._client(5) as c:
                c.post("/free", json={"unload_models": True, "free_memory": True})
        except httpx.HTTPError:
            pass

    def download_output(self, f: OutputFile, dest: Path) -> Path:
        params = {"filename": f.filename, "subfolder": f.subfolder, "type": f.type}
        try:
            with self._client(300) as c, c.stream("GET", "/view", params=params) as r:
                if r.status_code != 200:
                    raise ComfyUIError(f"Không tải được kết quả {f.filename} ({r.status_code})")
                dest.parent.mkdir(parents=True, exist_ok=True)
                with dest.open("wb") as out:
                    for chunk in r.iter_bytes():
                        out.write(chunk)
        except httpx.HTTPError as e:
            raise ComfyUIError(f"Không tải được kết quả từ ComfyUI: {e}") from e
        return dest

    # -- high level -------------------------------------------------------------
    def run_workflow(
        self,
        workflow: dict[str, Any],
        on_progress: Callable[[float, str], None] | None = None,
        should_cancel: Callable[[], bool] | None = None,
        timeout_s: float = 3600,
    ) -> list[OutputFile]:
        """Queue a workflow, wait for it, and return its output files.

        Progress comes from the WebSocket when available; otherwise we simply
        poll /history (progress then jumps from 0 to 100).
        """
        ws = self._open_ws()
        prompt_id = self.queue_prompt(workflow)
        nodes_total = max(1, len(workflow))
        nodes_done: set[str] = set()
        started = time.monotonic()
        last_poll = 0.0
        try:
            while True:
                if should_cancel and should_cancel():
                    self.interrupt(prompt_id)
                    from app.services.jobs import JobCancelled

                    raise JobCancelled()
                if time.monotonic() - started > timeout_s:
                    self.interrupt(prompt_id)
                    raise ComfyUIError(f"ComfyUI chạy quá thời gian cho phép ({int(timeout_s)} giây)")
                if ws is not None:
                    msg = self._recv(ws, 1.0)
                    if msg and msg.get("data", {}).get("prompt_id") in (None, prompt_id):
                        t, d = msg.get("type"), msg.get("data", {})
                        if t == "executing" and d.get("node"):
                            nodes_done.add(str(d["node"]))
                            if on_progress:
                                on_progress(100 * (len(nodes_done) - 1) / nodes_total, f"Đang chạy node {d['node']}")
                        elif t == "progress" and on_progress and d.get("max"):
                            step = d["value"] / d["max"]
                            base = 100 * max(0, len(nodes_done) - 1) / nodes_total
                            on_progress(min(99.0, base + step * 100 / nodes_total),
                                        f"Bước {d['value']}/{d['max']}")
                        elif t == "execution_error" and d.get("prompt_id") == prompt_id:
                            raise ComfyUIError(
                                f"Lỗi trong ComfyUI ở node {d.get('node_id')} ({d.get('node_type')}): "
                                f"{d.get('exception_message', '').strip()[:500]}"
                            )
                else:
                    time.sleep(1.0)
                if time.monotonic() - last_poll >= 1.0:
                    last_poll = time.monotonic()
                    h = self.history(prompt_id)
                    # A history entry only appears once the prompt has finished.
                    if h:
                        status = h.get("status", {}) or {}
                        if status.get("status_str") == "error":
                            raise ComfyUIError("Workflow lỗi trong ComfyUI: " + _history_error(status))
                        return _collect_outputs(h)
        finally:
            if ws is not None:
                try:
                    ws.close()
                except Exception:
                    pass

    def _open_ws(self):
        try:
            from websockets.sync.client import connect  # provided by uvicorn[standard]

            url = self.base_url.replace("http://", "ws://").replace("https://", "wss://")
            return connect(f"{url}/ws?clientId={self.client_id}", open_timeout=5, max_size=None)
        except Exception as e:  # progress is optional
            log.info("ComfyUI websocket unavailable (%s); falling back to polling", e)
            return None

    @staticmethod
    def _recv(ws, timeout: float) -> dict[str, Any] | None:
        try:
            raw = ws.recv(timeout=timeout)
        except TimeoutError:
            return None
        except Exception:
            time.sleep(timeout)
            return None
        if isinstance(raw, bytes):  # binary preview images
            return None
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return None


def _collect_outputs(h: dict[str, Any]) -> list[OutputFile]:
    files: list[OutputFile] = []
    for node_id, out in (h.get("outputs") or {}).items():
        for kind, items in out.items():
            if not isinstance(items, list):
                continue
            for it in items:
                if isinstance(it, dict) and "filename" in it:
                    files.append(OutputFile(str(node_id), it["filename"], it.get("subfolder", ""),
                                            it.get("type", "output"), kind))
    return files


def _history_error(status: dict[str, Any]) -> str:
    for name, data in status.get("messages", []):
        if name == "execution_error":
            return f"node {data.get('node_id')} ({data.get('node_type')}): {data.get('exception_message', '')[:500]}"
    return "không rõ nguyên nhân (xem cửa sổ ComfyUI)"


def _format_prompt_error(r: httpx.Response) -> str:
    try:
        data = r.json()
    except ValueError:
        return r.text[:500]
    parts = []
    err = data.get("error") or {}
    if err.get("message"):
        parts.append(err["message"] + (f" ({err.get('details')})" if err.get("details") else ""))
    for node_id, ne in (data.get("node_errors") or {}).items():
        for e in ne.get("errors", []):
            parts.append(f"node {node_id} [{ne.get('class_type')}]: {e.get('message')} {e.get('details', '')}".strip())
    return "; ".join(parts)[:1500] or r.text[:500]
