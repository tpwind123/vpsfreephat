"""Nhận dạng giọng nói bằng faster-whisper (1 lần cho cả video), tạo phụ đề,
tách & dịch chuyển mốc thời gian cho từng phần, ghi file .srt."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from utils import AutoClipError

Log = Callable[[str], None]

MODELS = ["tiny", "base", "small", "medium"]
LANGUAGES = {
    "vi": "Tiếng Việt", "auto": "Tự nhận diện", "en": "English", "zh": "中文", "ja": "日本語",
    "ko": "한국어", "th": "ไทย", "fr": "Français", "de": "Deutsch", "es": "Español",
    "ru": "Русский", "id": "Bahasa Indonesia", "pt": "Português", "it": "Italiano", "hi": "हिन्दी",
}


@dataclass
class Cue:
    start: float
    end: float
    text: str  # có thể chứa "\n" (tối đa 2 dòng)


# --------------------------------------------------------------------------- Whisper

def _detect_device() -> tuple[str, str]:
    try:
        import ctranslate2
        if ctranslate2.get_cuda_device_count() > 0:
            return "cuda", "float16"
    except Exception:
        pass
    return "cpu", "int8"


def load_model(size: str, log: Log = print):
    import warnings
    os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
    warnings.filterwarnings("ignore", message=".*unauthenticated.*")
    try:
        from huggingface_hub.utils import logging as hf_logging
        hf_logging.set_verbosity_error()
    except Exception:
        pass
    from faster_whisper import WhisperModel

    if size not in MODELS:
        raise AutoClipError(f"Model không hợp lệ: {size}. Chọn một trong: {', '.join(MODELS)}")
    device, compute = _detect_device()
    log(f"   Thiết bị: {'GPU (CUDA)' if device == 'cuda' else 'CPU'} | compute_type={compute} | model={size}")
    log("   (Lần đầu dùng model sẽ tự tải về, có thể mất vài phút)")
    try:
        return WhisperModel(size, device=device, compute_type=compute), device
    except Exception as e:
        if device == "cuda":
            log(f"   Không dùng được GPU ({e}). Chuyển sang CPU int8.")
            return WhisperModel(size, device="cpu", compute_type="int8"), "cpu"
        msg = str(e)
        if "huggingface" in msg.lower() or "connection" in msg.lower() or "resolve" in msg.lower():
            raise AutoClipError("Không tải được model nhận dạng giọng nói. Lần đầu chạy cần kết nối Internet "
                                "(tải từ huggingface.co).\n" + msg[-300:])
        raise AutoClipError(f"Không khởi tạo được model Whisper: {msg[-300:]}")


def load_audio(video: str | os.PathLike, sr: int = 16000):
    """Giải mã âm thanh bằng ffmpeg -> mảng float32 mono 16 kHz (ổn định hơn PyAV, đọc được mọi định dạng
    và đường dẫn có dấu/tiếng Việt)."""
    import subprocess
    import numpy as np
    from utils import _CREATE_NO_WINDOW

    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-i", str(video),
           "-vn", "-sn", "-dn", "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                          creationflags=_CREATE_NO_WINDOW)
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", "replace")
        if "No space left" in err:
            raise AutoClipError("Ổ đĩa đã hết dung lượng!")
        if "does not contain any stream" in err or "Output file #0 does not contain" in err:
            raise AutoClipError("Video không có tiếng (không có luồng âm thanh).")
        raise AutoClipError("Không đọc được âm thanh của video:\n" + err[-400:])
    return np.frombuffer(proc.stdout, dtype=np.float32).copy()


def transcribe(video: str | os.PathLike, lang: str = "vi", model_size: str = "small",
               log: Log = print, progress: Callable[[float], None] | None = None) -> list[dict]:
    """Nhận dạng toàn bộ video MỘT lần. Trả về danh sách từ: {start, end, word}."""
    audio = load_audio(video)
    if audio.size < 16000 * 0.5:
        return []
    model, device = load_model(model_size, log)
    language = None if lang in (None, "", "auto") else lang

    def _run(m):
        segments, info = m.transcribe(
            audio, language=language, word_timestamps=True, vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 500}, beam_size=5,
            condition_on_previous_text=False,
        )
        if language is None:
            log(f"   Ngôn ngữ nhận diện được: {info.language} (độ tin cậy {info.language_probability:.0%})")
        total = info.duration or 1.0
        words: list[dict] = []
        last_report = -1
        for seg in segments:
            if seg.words:
                for w in seg.words:
                    if w.word.strip():
                        words.append({"start": float(w.start), "end": float(w.end), "word": w.word})
            elif seg.text.strip():  # dự phòng khi không có mốc từng từ
                words.append({"start": float(seg.start), "end": float(seg.end), "word": " " + seg.text.strip()})
            frac = min(1.0, seg.end / total)
            if progress:
                progress(frac)
            pct = int(frac * 100)
            if pct // 10 != last_report:
                last_report = pct // 10
                log(f"   ... nhận dạng {pct}% ({seg.end:.0f}s/{total:.0f}s)")
        return words

    try:
        return _run(model)
    except RuntimeError as e:
        low = str(e).lower()
        if device == "cuda" and any(k in low for k in ("cuda", "cublas", "cudnn", "library")):
            log(f"   GPU lỗi khi chạy ({e}). Chạy lại bằng CPU int8...")
            from faster_whisper import WhisperModel
            return _run(WhisperModel(model_size, device="cpu", compute_type="int8"))
        raise


# --------------------------------------------------------------------------- Ghép từ thành phụ đề

def wrap_lines(text: str, max_chars: int = 42) -> str:
    """Chia văn bản thành tối đa 2 dòng cân đối, mỗi dòng <= max_chars (nếu có thể)."""
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= max_chars:
        return text
    words = text.split(" ")
    best, best_score = None, None
    for i in range(1, len(words)):
        a, b = " ".join(words[:i]), " ".join(words[i:])
        over = max(0, len(a) - max_chars) + max(0, len(b) - max_chars)
        score = (over, abs(len(a) - len(b)))
        if best_score is None or score < best_score:
            best, best_score = (a, b), score
    return "\n".join(best) if best else text


def build_cues(words: list[dict], max_chars: int = 42, max_lines: int = 2,
               max_dur: float = 6.0, max_gap: float = 1.0) -> list[Cue]:
    """Gom các từ thành câu phụ đề: tối đa max_lines dòng × max_chars ký tự."""
    limit = max_chars * max_lines
    cues: list[Cue] = []
    cur: list[dict] = []

    def flush():
        if cur:
            text = "".join(w["word"] for w in cur).strip()
            if text:
                cues.append(Cue(cur[0]["start"], cur[-1]["end"], wrap_lines(text, max_chars)))
            cur.clear()

    for w in words:
        if cur:
            text_len = len("".join(x["word"] for x in cur).strip()) + len(w["word"])
            gap = w["start"] - cur[-1]["end"]
            dur = w["end"] - cur[0]["start"]
            if text_len > limit or gap > max_gap or dur > max_dur:
                flush()
        cur.append(w)
        # Ngắt câu ở dấu câu khi phụ đề đã đủ dài
        cur_text = "".join(x["word"] for x in cur).strip()
        if re.search(r"[.!?…。！？]$", cur_text) and len(cur_text) > max_chars * 0.5:
            flush()
    flush()

    # Đảm bảo không chồng lấn & mỗi câu hiện ít nhất ~0.7s
    for i, c in enumerate(cues):
        nxt = cues[i + 1].start if i + 1 < len(cues) else None
        if c.end - c.start < 0.7:
            c.end = c.start + 0.7
        if nxt is not None and c.end > nxt:
            c.end = max(c.start + 0.1, nxt - 0.01)
    return cues


def slice_cues(cues: list[Cue], start: float, end: float) -> list[Cue]:
    """Lấy phụ đề nằm trong [start, end] và dịch mốc về 0."""
    out = []
    for c in cues:
        s, e = max(c.start, start), min(c.end, end)
        if e - s < 0.25:
            continue
        out.append(Cue(s - start, e - start, c.text))
    return out


def _srt_time(t: float) -> str:
    ms = max(0, int(round(t * 1000)))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_srt(cues: list[Cue], path: str | os.PathLike) -> Path:
    path = Path(path)
    lines = []
    for i, c in enumerate(cues, 1):
        lines += [str(i), f"{_srt_time(c.start)} --> {_srt_time(c.end)}", c.text, ""]
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
