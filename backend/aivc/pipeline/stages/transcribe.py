"""SPEECH TRANSCRIPTION – faster-whisper theo khối, có timestamp từng từ, tự lùi về CPU khi GPU lỗi."""

from __future__ import annotations

import re
import wave

import numpy as np

from ... import hardware
from ...errors import MissingModel
from ...services import model_manager
from ..base import ProjectCtx, Stage, clear_chunks, run_chunks
from ..text import Matcher, clean_title, lexicon, tokens
from . import audio

SR = 16000
CHUNK = 300.0
SEARCH = 25.0
END_PUNCT = re.compile(r"[.!?…]+[\"'”)]*$")


def plan_chunks(wav: wave.Wave_read) -> list[tuple[int, int]]:
    """Chia khối tại chỗ yên lặng nhất gần mốc 5 phút để không cắt ngang câu. Trả về chỉ số mẫu."""
    n = wav.getnframes()
    cuts, pos = [0], 0
    step = int(CHUNK * SR)
    while n - pos > step * 1.2:
        lo = pos + step - int(SEARCH * SR)
        wav.setpos(lo)
        x = np.frombuffer(wav.readframes(int(2 * SEARCH * SR)), np.int16).astype(np.float32)
        hop = SR // 10
        e = np.sqrt((x[: len(x) // hop * hop].reshape(-1, hop) ** 2).mean(1))
        smooth = np.convolve(e, np.ones(4) / 4, "same")
        smooth[:3] = smooth[-3:] = np.inf
        pos = lo + int((int(smooth.argmin()) + 0.5) * hop)
        cuts.append(pos)
    cuts.append(n)
    return list(zip(cuts[:-1], cuts[1:], strict=True))


def screen_titles(frames: list[dict]) -> dict[str, list[float]]:
    """Dòng chữ chứa tên loại sản phẩm → các thời điểm xuất hiện."""
    m = Matcher()
    for t in lexicon():
        for p in (t.name, *t.aliases):
            if len(tokens(p)) > 1:
                m.add(p, t.name)
    out: dict[str, list[float]] = {}
    cache: dict[str, str] = {}
    for fr in frames:
        for ln in fr["lines"]:
            if ln["x"] not in cache:
                cache[ln["x"]] = clean_title(ln["x"]) if m.find(tokens(ln["x"]), allow_bare=True) else ""
            if title := cache[ln["x"]]:
                out.setdefault(title, []).append(fr["t"])
    return {t: ts for t, ts in out.items() if len(ts) >= 2}


class Asr:
    """Nạp model khi cần và tự hạ thiết bị khi gặp lỗi GPU."""

    def __init__(self, ctx: ProjectCtx):
        self.ctx = ctx
        self.device = ctx.profile.device
        self.compute = ctx.profile.compute_type
        self.model = None
        self.names = [n for c in ctx.catalog for n in (c["name"], *c["aliases"])]
        self.titles = screen_titles(ctx.load("ocr")["frames"])
        self.hotwords: str | None = None

    def focus(self, start: float, end: float) -> None:
        """Gợi ý cho Whisper tên sản phẩm đang hiện trên màn hình quanh khối này (chỉ quanh khối, tránh bịa tên)."""
        near = [t for t, times in self.titles.items() if any(start - 30 <= x <= end + 30 for x in times)]
        self.hotwords = ", ".join(dict.fromkeys([*near[:10], *self.names]))[:350] or None

    def _load(self) -> None:
        from faster_whisper import WhisperModel

        p = self.ctx.profile
        d = model_manager.require(f"whisper-{p.whisper_model}")
        if self.device == "cuda":
            hardware.cuda_status()  # nạp đường dẫn DLL
        self.ctx.job.log(f"Nạp Whisper {p.whisper_model} trên {self.device} ({self.compute})")
        self.model = WhisperModel(str(d), device=self.device, compute_type=self.compute, cpu_threads=p.cpu_threads)

    def _run(self, pcm: np.ndarray) -> list[list]:
        if self.model is None:
            self._load()
        p, a = self.ctx.profile, self.ctx.analysis
        kw = dict(
            language=None if a.language == "auto" else a.language,
            beam_size=p.beam_size,
            word_timestamps=True,
            vad_filter=True,
            hotwords=self.hotwords,
        )
        if self.device == "cuda" and p.batch_size:
            from faster_whisper import BatchedInferencePipeline

            segs, _ = BatchedInferencePipeline(self.model).transcribe(pcm, batch_size=p.batch_size, **kw)
        else:
            segs, _ = self.model.transcribe(pcm, condition_on_previous_text=False, **kw)
        words = []
        for s in segs:
            self.ctx.job.checkpoint()
            if s.compression_ratio > 2.6 and s.avg_logprob < -0.8:
                continue  # lặp vô nghĩa khi có nhạc nền
            for w in s.words or []:
                t = w.word.strip()
                if not t:
                    continue
                if words and not w.word.startswith(" ") and w.start - words[-1][1] < 0.3:
                    words[-1][1], words[-1][2] = round(w.end, 3), words[-1][2] + t  # "389" + ".000"
                else:
                    words.append([round(w.start, 3), round(w.end, 3), t, round(w.probability, 3)])
        return words

    def transcribe(self, pcm: np.ndarray) -> list[list]:
        try:
            return self._run(pcm)
        except (RuntimeError, OSError, ValueError) as e:
            if self.device != "cuda":
                raise
            self.ctx.warn("GPU gặp lỗi khi nhận dạng giọng nói, đã chuyển sang CPU.")
            self.ctx.job.log(repr(e))
            self.device, self.compute, self.model = "cpu", "int8", None
            return self._run(pcm)


def build_sentences(words: list[list], max_len: float = 16.0) -> list[dict]:
    """Ghép từ thành câu theo dấu câu và khoảng nghỉ; câu quá dài bị tách ở chỗ nghỉ lớn nhất."""
    out: list[tuple[int, int]] = []

    def push(a: int, b: int) -> None:
        if b <= a:
            return
        if words[b - 1][1] - words[a][0] > max_len and b - a > 6:
            # Ưu tiên dấu phẩy, sau đó tới khoảng nghỉ; tránh cắt sát hai đầu.
            best, cut = -1.0, 0
            for i in range(a + 3, b - 2):
                gap = max(0.0, words[i][0] - words[i - 1][1])
                mid = 1 - abs((i - a) / (b - a) - 0.5)
                v = gap * 2 + (0.6 if words[i - 1][2].endswith((",", ";", ":")) else 0) + 0.3 * mid
                if v > best:
                    best, cut = v, i
            push(a, cut)
            push(cut, b)
        else:
            out.append((a, b))

    start = 0
    for i in range(1, len(words) + 1):
        if i == len(words) or words[i][0] - words[i - 1][1] > 0.8 or END_PUNCT.search(words[i - 1][2]):
            push(start, i)
            start = i
    return [
        {
            "i": k,
            "start": words[a][0],
            "end": words[b - 1][1],
            "text": " ".join(w[2] for w in words[a:b]),
            "w": [a, b],
            "conf": round(float(np.mean([w[3] for w in words[a:b]])), 3),
        }
        for k, (a, b) in enumerate(out)
    ]


def run(ctx: ProjectCtx, report):
    if not ctx.load("audio")["has_audio"]:
        ctx.save("transcribe", {"model": None, "words": [], "sentences": []})
        return {"skipped": "Không có âm thanh"}
    if not model_manager.installed_whisper():
        raise MissingModel(
            "Chưa cài model nhận dạng giọng nói.",
            hint=f"Vào Quản lý model, cài Whisper {ctx.profile.whisper_model} (phù hợp với máy này).",
        )
    path = ctx.dir("audio") / "audio.wav"
    if not path.exists():  # đã bị dọn cùng file tạm
        audio.run(ctx, lambda *a, **k: None)
    asr = Asr(ctx)
    with wave.open(str(path), "rb") as wav:
        chunks = plan_chunks(wav)

        def work(i: int) -> list[list]:
            a, b = chunks[i]
            wav.setpos(a)
            x = np.frombuffer(wav.readframes(b - a), np.int16).astype(np.float32) / 32768
            off = a / SR
            asr.focus(off, b / SR)
            return [[round(w[0] + off, 3), round(w[1] + off, 3), w[2], w[3]] for w in asr.transcribe(x)]

        parts = run_chunks(ctx, "transcribe", len(chunks), work, report, "Nhận dạng giọng nói, khối")
    words = [w for p in parts for w in p]
    prev = 0.0
    for w in words:  # bảo đảm thời gian không lùi
        w[0] = max(prev, w[0])
        w[1] = max(w[0] + 0.02, min(w[1], w[0] + 2.0))
        prev = w[1]
    sents = build_sentences(words)
    ctx.save(
        "transcribe",
        {"model": ctx.profile.whisper_model, "device": asr.device, "language": ctx.analysis.language, "words": words, "sentences": sents},
    )  # fmt: skip
    clear_chunks(ctx, "transcribe")
    if not sents:
        ctx.warn("Không nghe thấy lời nói nào trong video.")
    return {"words": len(words), "sentences": len(sents), "model": ctx.profile.whisper_model, "device": asr.device}


STAGE = Stage(
    "transcribe",
    "Nhận dạng giọng nói",
    run,
    deps=("audio", "ocr"),
    weight=45,
    params=lambda c: [c.analysis.language, c.analysis.whisper_model, sorted(x["name"] for x in c.catalog)],
)
