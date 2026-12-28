"""URL Provider Adapter. Chỉ tải nguồn công khai có liên kết trực tiếp; không vượt DRM, đăng nhập hay tường phí."""

from __future__ import annotations

import ipaddress
import re
import shutil
import socket
from abc import ABC, abstractmethod
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse

import httpx

from .. import ffmpeg
from ..errors import AppError
from ..util import fmt_bytes, safe_filename

UA = {"User-Agent": "aivc-url-import"}
MAX_REDIRECTS = 5


def assert_public(url: str) -> None:
    """Không cho URL trỏ vào mạng nội bộ hay chính máy này."""
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise AppError("Chỉ hỗ trợ liên kết http/https.", code="bad_url")
    try:
        infos = socket.getaddrinfo(u.hostname, u.port or 443, proto=socket.IPPROTO_TCP)
    except OSError as e:
        raise AppError("Không tìm thấy máy chủ của liên kết này.", code="network") from e
    for i in infos:
        if not ipaddress.ip_address(i[4][0]).is_global:
            raise AppError("Liên kết trỏ vào mạng nội bộ nên bị từ chối.", code="bad_url")


class Provider(ABC):
    id: str
    label: str

    @abstractmethod
    def matches(self, url: str) -> bool: ...

    @abstractmethod
    def inspect(self, url: str) -> dict:
        """Trả về {ok, message, size?, filename?}; không tải nội dung."""

    @abstractmethod
    def download(self, ctx, url: str, folder: Path) -> Path: ...


class PlatformGuide(Provider):
    """Các nền tảng không cho phép tải qua URL: hướng dẫn đường chính thức thay vì cố tải."""

    id = "platform"
    label = "Nền tảng livestream"
    GUIDES = {
        r"(^|\.)tiktok\.com$": "TikTok: vào LIVE Center → Bản ghi/Replays trong tài khoản của bạn để tải video gốc.",
        r"(^|\.)(facebook|fb)\.(com|watch)$": "Facebook: mở Meta Business Suite → Nội dung → Video, tải bản live của trang bạn quản lý.",
        r"(^|\.)(youtube\.com|youtu\.be)$": "YouTube: mở YouTube Studio → Nội dung → Trực tiếp, chọn Tải xuống.",
        r"(^|\.)shopee\.vn$": "Shopee Live: tải bản ghi trong Kênh Người Bán → Shopee Live.",
        r"(^|\.)instagram\.com$": "Instagram: tải live từ mục Kho lưu trữ trực tiếp trong ứng dụng.",
    }

    def _guide(self, url: str) -> str | None:
        host = (urlparse(url).hostname or "").lower()
        return next((g for rx, g in self.GUIDES.items() if re.search(rx, host)), None)

    def matches(self, url: str) -> bool:
        return self._guide(url) is not None

    def inspect(self, url: str) -> dict:
        return {"ok": False, "message": f"Không tải trực tiếp từ nền tảng này. {self._guide(url)} Sau đó nhập file từ máy."}

    def download(self, ctx, url: str, folder: Path) -> Path:
        raise AppError(self.inspect(url)["message"], code="url_not_supported")


def _open(client: httpx.Client, url: str, headers: dict | None = None) -> httpx.Response:
    """GET có kiểm tra từng lần chuyển hướng."""
    for _ in range(MAX_REDIRECTS):
        assert_public(url)
        r = client.send(client.build_request("GET", url, headers={**UA, **(headers or {})}), stream=True)
        if r.is_redirect:
            r.close()
            url = urljoin(url, r.headers["location"])
            continue
        if r.status_code in (401, 402, 403):
            r.close()
            raise AppError("Liên kết yêu cầu đăng nhập hoặc không cho phép tải.", code="url_forbidden", hint="Hãy tải file về máy bằng cách chính thức rồi nhập từ máy.")
        if r.status_code >= 400:
            r.close()
            raise AppError(f"Máy chủ trả lỗi HTTP {r.status_code}.", code="network")
        return r
    raise AppError("Liên kết chuyển hướng quá nhiều lần.", code="network")


class DirectFile(Provider):
    id = "direct"
    label = "Liên kết trực tiếp tới file video"

    def matches(self, url: str) -> bool:
        return urlparse(url).scheme in ("http", "https") and not urlparse(url).path.lower().endswith((".m3u8", ".mpd"))

    @staticmethod
    def _meta(r: httpx.Response, url: str) -> dict:
        ctype = r.headers.get("content-type", "").split(";")[0].strip().lower()
        name = unquote(Path(urlparse(url).path).name)
        if m := re.search(r'filename="?([^";]+)', r.headers.get("content-disposition", "")):
            name = m.group(1)
        is_video = ctype.startswith("video/") or (
            ctype in ("application/octet-stream", "binary/octet-stream")
            and Path(name).suffix.lower() in (".mp4", ".mov", ".mkv", ".webm", ".ts", ".flv", ".avi", ".m4v")
        )
        return {"video": is_video, "size": int(r.headers.get("content-length") or 0), "filename": name or "video.mp4"}

    def inspect(self, url: str) -> dict:
        with httpx.Client(timeout=20) as c:
            r = _open(c, url)
            meta = self._meta(r, url)
            r.close()
        if not meta["video"]:
            return {"ok": False, "message": "Đây là trang web, không phải liên kết trực tiếp tới file video. Hãy tải file về máy rồi nhập."}
        size = f" ({fmt_bytes(meta['size'])})" if meta["size"] else ""
        return {"ok": True, "message": f"Tìm thấy video{size}.", **meta}

    def download(self, ctx, url: str, folder: Path) -> Path:
        with httpx.Client(timeout=httpx.Timeout(30, read=60)) as c:
            r = _open(c, url)
            try:
                meta = self._meta(r, url)
                if not meta["video"]:
                    raise AppError("Liên kết không trỏ tới file video.", code="url_not_supported")
                if meta["size"] and shutil.disk_usage(folder).free < meta["size"] * 1.1:
                    raise AppError("Không đủ dung lượng để tải video.", code="disk_full")
                stem = Path(meta["filename"])
                out = folder / f"source{stem.suffix.lower() or '.mp4'}"
                part = out.with_name(out.name + ".part")
                done = 0
                with open(part, "wb") as f:
                    for chunk in r.iter_bytes(1 << 20):
                        f.write(chunk)
                        done += len(chunk)
                        ctx.report(done / meta["size"] if meta["size"] else None, message=f"Đã tải {fmt_bytes(done)}")
                        ctx.checkpoint()
                if meta["size"] and "content-encoding" not in r.headers and done != meta["size"]:
                    raise AppError("Tải bị ngắt giữa chừng.", code="network", hint="Bấm Thử lại.")
                part.replace(out)
                return out
            finally:
                r.close()


class HlsVod(Provider):
    id = "hls"
    label = "Luồng HLS (.m3u8) đã kết thúc, không mã hóa"

    def matches(self, url: str) -> bool:
        return urlparse(url).path.lower().endswith(".m3u8")

    def _playlist(self, url: str) -> tuple[str, str]:
        with httpx.Client(timeout=20) as c:
            for _ in range(2):
                r = _open(c, url)
                text = r.read().decode("utf-8", "replace")
                url = str(r.url)
                if not text.lstrip().startswith("#EXTM3U"):
                    raise AppError("Tệp .m3u8 không hợp lệ.", code="url_not_supported")
                if re.search(r"#EXT-X-(SESSION-)?KEY:(?!METHOD=NONE)", text):
                    raise AppError("Luồng này được mã hóa/bảo vệ nên không thể tải.", code="url_forbidden")
                variants = re.findall(r"#EXT-X-STREAM-INF:[^\n]*?BANDWIDTH=(\d+)[^\n]*\n([^\n#]+)", text)
                if not variants:
                    break
                url = urljoin(url, max(variants, key=lambda v: int(v[0]))[1].strip())
            if "#EXT-X-ENDLIST" not in text:
                raise AppError("Livestream chưa kết thúc. Hãy đợi có bản phát lại.", code="url_not_supported")
        for ref in re.findall(r"^[^#\s].*$", text, re.M)[:50]:
            assert_public(urljoin(url, ref.strip()))
        return url, text

    def inspect(self, url: str) -> dict:
        _, text = self._playlist(url)
        dur = sum(float(x) for x in re.findall(r"#EXTINF:([\d.]+)", text))
        return {"ok": True, "message": f"Tìm thấy bản phát lại dài {dur / 60:.0f} phút.", "duration": dur}

    def download(self, ctx, url: str, folder: Path) -> Path:
        media, text = self._playlist(url)
        dur = sum(float(x) for x in re.findall(r"#EXTINF:([\d.]+)", text))
        out = folder / "source.mp4"
        part = folder / "source.part.mp4"
        ffmpeg.run(
            ["-protocol_whitelist", "https,http,tls,tcp,crypto", "-i", media, "-c", "copy", "-movflags", "+faststart", str(part)],
            ctl=ctx.ctl, duration=dur, on_progress=lambda p: ctx.report(p, message="Đang tải luồng HLS"),
        )  # fmt: skip
        part.replace(out)
        return out


PROVIDERS: list[Provider] = [PlatformGuide(), HlsVod(), DirectFile()]


def provider_for(url: str) -> Provider:
    for p in PROVIDERS:
        if p.matches(url):
            return p
    raise AppError("Liên kết không được hỗ trợ.", code="bad_url")


def inspect(url: str) -> dict:
    p = provider_for(url.strip())
    try:
        return {"provider": p.id, "label": p.label, **p.inspect(url.strip())}
    except AppError as e:
        return {"provider": p.id, "label": p.label, "ok": False, "message": f"{e.message} {e.hint}".strip()}
    except httpx.HTTPError as e:
        return {"provider": p.id, "label": p.label, "ok": False, "message": f"Không kết nối được: {type(e).__name__}."}


def title_from(url: str) -> str:
    return safe_filename(Path(unquote(urlparse(url).path)).stem or "Video từ URL")
