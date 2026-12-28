"""Thuật toán phân đoạn sản phẩm (thuần Python/numpy, không phụ thuộc DB để dễ kiểm thử).

Ý tưởng: mỗi sản phẩm ứng viên là một trạng thái ẩn, cộng thêm trạng thái "không nói về sản phẩm nào".
Mỗi câu nói cho điểm từng trạng thái dựa trên lời nói, chữ trên màn hình, vật thể và hình ảnh.
Viterbi chọn chuỗi trạng thái nhất quán theo thời gian; forward-backward cho độ tin cậy.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field

import numpy as np

from .text import (
    PRICE,
    STOP_AFTER,
    TOKEN,
    Hit,
    Matcher,
    clean_title,
    fold,
    lexicon,
    similar,
    tokens,
)

W_SPEECH, W_OCR, W_SEM, W_VIS, W_OBJ, W_GONE = 3.0, 1.8, 0.8, 1.0, 0.4, 1.2
NONE_BASE, CHAT, SELL = 0.9, 1.0, 0.7
SWITCH, SWITCH_SOFT = 3.5, 1.5
TAU_FWD, TAU_BACK = 25.0, 6.0


@dataclass
class Candidate:
    key: str
    name: str
    source: str  # known|catalog|lexicon|discovered|llm
    category: str = ""
    coco: list[str] = field(default_factory=list)
    catalog_id: str | None = None
    fixed_name: bool = False
    query: str = ""  # mô tả ngắn để so với hình ảnh


@dataclass
class Known:
    """Sản phẩm người dùng đã xác nhận, tự thêm, hoặc lấy từ thư viện."""

    key: str
    name: str
    aliases: list[str] = field(default_factory=list)
    catalog_id: str | None = None


@dataclass
class Result:
    candidates: list[Candidate]
    segments: list[dict]
    unknown: list[dict]


INTRO = re.compile(
    r"(?:sản phẩm (?:này|tiếp theo|đầu tiên|cuối cùng|thứ \w+)?\s*(?:của em |bên em )?(?:là|chính là)|giới thiệu(?: đến| cho| với)?"
    r"(?: cả nhà| mọi người| các bác| các chị| chị em| các bạn| mình)?|tiếp theo là|chuyển sang|chuyển qua|đến với|có tên là|tên là)\s+"
    r"(?:(?:cái|chiếc|con|em|bé|bộ|mẫu|cây|hộp|chai|dòng|một|sản phẩm|món|siêu phẩm)\s+)*(.{3,60})",
    re.I,
)


def discover(units: list[dict], known: Matcher) -> list[str]:
    """Tìm tên lạ sau các câu giới thiệu, lặp lại đủ nhiều và tập trung trong một khoảng thời gian."""
    n_occ: dict[tuple[str, ...], list[float]] = defaultdict(list)
    toks = [tokens(u["text"]) for u in units]
    for u, tk in zip(units, toks, strict=True):
        for i in range(len(tk)):
            for n in range(1, 6):
                if i + n <= len(tk):
                    n_occ[tuple(tk[i : i + n])].append(u["start"])
    found: dict[tuple[str, ...], int] = {}
    total = units[-1]["end"] if units else 0
    for u in units:
        for m in INTRO.finditer(u["text"]):
            tail = tokens(re.split(r"[,.;!?]", m.group(1))[0])
            while tail and tail[0] in STOP_AFTER:
                tail = tail[1:]
            stop = next((i for i, t in enumerate(tail) if t in STOP_AFTER), len(tail))
            tail = tail[: min(stop, 5)]
            if not tail or known.find(tail):
                continue
            for n in range(len(tail), 0, -1):
                g = tuple(tail[:n])
                occ = n_occ[g]
                if len(occ) < (3 if n == 1 else 2) or (n == 1 and len(g[0]) < 4):
                    continue
                span = np.percentile(occ, 90) - np.percentile(occ, 10)
                if span <= max(600, total * 0.25) or total < 900:
                    found[g] = len(occ)
                    break
    names = sorted(found, key=lambda g: (-found[g], -len(g)))
    keep: list[tuple[str, ...]] = []
    for g in names:
        if not any(set(g) <= set(k) or set(k) <= set(g) for k in keep):
            keep.append(g)
    return [" ".join(g) for g in keep[:15]]


def head_only(text: str, hits: list[Hit]) -> list[Hit]:
    """Danh từ chính đứng trước trong tiếng Việt: "balo laptop" là balo, "ốp điện thoại" là cái ốp.

    Chỉ gộp khi hai tên dính liền nhau, không có dấu phẩy hay dấu cộng ở giữa ("son + kem" vẫn là hai món).
    """
    pos = [m.span() for m in TOKEN.finditer(unicodedata.normalize("NFC", text))]
    out: list[Hit] = []
    end = -1
    for h in sorted(hits, key=lambda h: h.start):
        glued = h.start == end and not text[pos[h.start - 1][1] : pos[h.start][0]].strip()
        if glued and h.key.startswith("L:") and out[-1].start != h.start:
            end = h.end
            continue
        out.append(h)
        end = max(end, h.end)
    return out


def priced_banners(texts: list[dict]) -> set[int]:
    """Các dòng chữ hiện cùng lúc với một mức giá, và chỉ hiện trong một phần buổi live."""
    priced: set[float] = set()
    for g in texts:
        if g["presence"] < 0.35 and PRICE.search(g["text"]):
            priced |= set(g["times"])
    return {i for i, g in enumerate(texts) if g["presence"] < 0.35 and len(g["times"]) >= 2 and sum(t in priced for t in g["times"]) >= 0.7 * len(g["times"])}


def banner_names(texts: list[dict], known: Matcher) -> list[str]:
    """Tên lạ trên banner đi kèm giá: chưa có trong từ điển nhưng gần như chắc chắn là sản phẩm đang bán."""
    # Banner đã có tên hàng nhận ra được thì dòng phụ ("Hộp 60 viên") không phải sản phẩm khác.
    named = {t for g in texts if g["presence"] < 0.35 and known.find(tokens(g["text"]), allow_bare=True) for t in g["times"]}
    out: list[str] = []
    for i in sorted(priced_banners(texts)):
        g = texts[i]
        name = clean_title(g["text"])
        tk = tokens(name)
        if len(g["times"]) < 3 or not 2 <= len(tk) <= 8 or sum(c.isalpha() for c in name) < 6:
            continue
        if sum(t in named for t in g["times"]) >= 0.5 * len(g["times"]):
            continue
        if all(similar(fold(name), fold(x)) < 0.7 for x in out):
            out.append(name)
    return out[:15]


class Segmenter:
    def __init__(
        self,
        units: list[dict],
        texts: list[dict],
        object_presence: dict[str, float] | None = None,
        vecs: np.ndarray | None = None,
        vec_strength: float = 1.0,
        text_encoder=None,
        known: list[Known] | None = None,
        rejected: set[str] | None = None,
        extra_names: list[str] | None = None,
        review_threshold: float = 0.7,
        min_len: float = 8.0,
    ):
        self.u, self.texts = units, texts
        self.presence = object_presence or {}
        self.vecs, self.vec_strength, self.encoder = vecs, vec_strength, text_encoder
        self.known, self.rejected = known or [], rejected or set()
        self.extra = extra_names or []
        self.review, self.min_len = review_threshold, min_len
        self.toks = [tokens(x["text"]) for x in units]
        self.cands: list[Candidate] = []
        self.speech: dict[str, dict[int, float]] = defaultdict(dict)
        self.ocr: dict[str, dict[int, float]] = defaultdict(dict)
        self.ocr_titles: dict[str, Counter] = defaultdict(Counter)

    # ---- 1. ứng viên ----------------------------------------------------
    def _match(self) -> None:
        lex = lexicon()
        base = Matcher()
        for t in lex:
            for p in (t.name, *t.aliases):
                base.add(p, f"L:{t.name}", 1.0 if len(tokens(p)) > 1 else 0.6)
        by_name = {f"L:{t.name}": t for t in lex}

        m = Matcher()
        links: dict[str, list[str]] = defaultdict(list)
        cands: dict[str, Candidate] = {}
        for k in self.known:
            c = Candidate(k.key, k.name, "known", catalog_id=k.catalog_id, fixed_name=True, query=k.name)
            cands[k.key] = c
            for p in (k.name, *k.aliases):
                m.add(p, k.key, 1.3)
            tk = tokens(k.name)
            used: set[int] = set()
            for h in base.find(tk, allow_bare=True):
                term = by_name[h.key]
                c.category, c.coco, c.query = term.category, term.coco, term.name
                if h.key != k.key and "#" not in k.key:
                    links[h.key].append(k.key)
                used |= set(range(h.start, h.end))
            for i, t in enumerate(tk):  # thương hiệu, mã hiệu
                if i not in used and len(t) >= 3 and not t.isdigit() and t not in STOP_AFTER:
                    m.add(t, k.key, 0.5)
        for i, name in enumerate(self.extra):
            if base.find(tokens(name), allow_bare=True):
                continue
            key = f"D:{fold(name)}"
            cands.setdefault(key, Candidate(key, name[:1].upper() + name[1:], "llm", query=name))
            m.add(name, key, 1.0)
            del i
        for t in lex:
            for p in (t.name, *t.aliases):
                w = 1.0 if len(tokens(p)) > 1 else 0.6
                linked = links.get(f"L:{t.name}")
                if linked:
                    for k in linked:
                        m.add(p, k, w if len(linked) == 1 else w * 0.45)
                else:
                    m.add(p, f"L:{t.name}", w)
            if not links.get(f"L:{t.name}"):
                key = f"L:{t.name}"
                if key not in cands:
                    cands[key] = Candidate(key, t.name, "lexicon", t.category, t.coco, query=t.name)
        for name in discover(self.u, m):
            # "áo thung" là "áo thun" nghe nhầm: gộp vào từ điển thay vì tạo sản phẩm mới.
            near = m.find_supported(tokens(name), {k for k in cands if k.startswith("L:")}, set())
            if near and near[0].start == 0:
                m.add(name, near[0].key, 0.9)
                continue
            key = f"D:{fold(name)}"
            if key not in cands:
                cands[key] = Candidate(key, name[:1].upper() + name[1:], "discovered", query=name)
                m.add(name, key, 0.9)
        for name in banner_names(self.texts, m):
            key = f"D:{fold(name)}"
            if key not in cands:
                cands[key] = Candidate(key, name[:1].upper() + name[1:], "discovered", query=name)
                m.add(name, key, 0.9)

        heads: dict[int, set[str]] = defaultdict(set)  # câu → sản phẩm chỉ được gọi bằng một từ ("nồi", "áo")
        busy: list[set[int]] = []
        for i, tk in enumerate(self.toks):
            found = head_only(self.u[i]["text"], m.find(tk))
            busy.append({p for h in found for p in range(h.start, h.end)})
            for h in found:
                if h.end - h.start == 1 and h.key.startswith("L:"):
                    heads[i].add(h.key)
                self.speech[h.key][i] = min(1.6, self.speech[h.key].get(i, 0) + h.weight)
        line_hits: list[dict[str, float]] = []
        priced = priced_banners(self.texts)
        for ti, g in enumerate(self.texts):
            hits: dict[str, float] = {}
            for h in head_only(g["text"], m.find(tokens(g["text"]), allow_bare=True)):
                # Tên hàng kèm giá trên banner là bằng chứng mạnh, kể cả tên một âm tiết ("balo", "son").
                hits[h.key] = max(hits.get(h.key, 0), h.weight, 1.3 if ti in priced else 0)
            # Banner hiện gần như suốt buổi live thì không nói lên điều gì về thời điểm này.
            fade = float(np.clip((0.7 - g["presence"]) / 0.35, 0, 1))
            line_hits.append({k: w * fade for k, w in hits.items()})
            for k in hits:
                if g["presence"] < 0.7 and len(hits) == 1:
                    self.ocr_titles[k][clean_title(g["text"])] += len(g["times"])
        for i, u in enumerate(self.u):
            for ti in u["texts"]:
                for k, w in line_hits[ti].items():
                    if w > 0:
                        self.ocr[k][i] = max(self.ocr[k].get(i, 0), w)
        self._second_pass(m, busy)
        self._resolve_heads(heads, cands)
        self.cands = [c for c in cands.values() if self.speech.get(c.key) or self.ocr.get(c.key)]

    def _second_pass(self, m: Matcher, busy: list[set[int]]) -> None:
        sure = {k for k, v in self.speech.items() if sum(w >= 0.85 for w in v.values()) >= 1} | set(self.ocr)
        for i, tk in enumerate(self.toks):
            for h in m.find_supported(tk, sure, busy[i]):
                near = [j for src in (self.speech, self.ocr) for j in src.get(h.key, {})]
                if any(abs(self.u[j]["start"] - self.u[i]["start"]) < 90 for j in near):
                    self.speech[h.key].setdefault(i, h.weight)

    def _resolve_heads(self, heads: dict[int, set[str]], cands: dict[str, Candidate]) -> None:
        """"Lòng nồi", "cái áo này" thường nói về sản phẩm cụ thể vừa nhắc, không phải một sản phẩm mới."""
        specific: dict[str, list[tuple[float, str]]] = defaultdict(list)
        for key in set(self.speech) | set(self.ocr):
            if key not in cands:
                continue
            times = [self.u[i]["start"] for i in self.ocr.get(key, {})]
            times += [self.u[i]["start"] for i in self.speech.get(key, {}) if key not in heads.get(i, ())]
            for head in {tokens(cands[key].name)[:1][0] if tokens(cands[key].name) else "", *(tokens(cands[key].query)[:1])}:
                specific[head] += [(t, key) for t in times]
        for i, keys in heads.items():
            for g in keys:
                now = self.u[i]["start"]
                word = next((t for t in self.toks[i] if t in specific), None)
                pool = [(t, k) for t, k in specific.get(word or "", []) if k != g and abs(t - now) < 90]
                n = Counter(k for _, k in pool)
                # Tên cụ thể phải được giới thiệu trước, hoặc lặp lại; "son dưỡng ẩm tốt" không biến cây son thành son dưỡng.
                near = [(abs(t - now), k) for t, k in pool if t <= now or n[k] >= 2]
                if near and not self.ocr.get(g):
                    self.speech[g].pop(i, None)
                    self.speech[min(near)[1]].setdefault(i, 0.5)

    def _split_variants(self) -> None:
        """Hai thỏi son khác nhau cùng thuộc "son môi": tách theo tên hiển thị trên màn hình."""
        out: list[Candidate] = []
        for c in self.cands:
            if c.source != "lexicon" or c.key not in self.ocr:
                out.append(c)
                continue
            groups: list[dict] = []
            for g in self.texts:
                title = clean_title(g["text"])
                f = fold(title)
                if g["presence"] >= 0.5 or len(g["times"]) < 2 or len(f) < 4:
                    continue
                if not any(h == c.key for h in self._keys_in(g["text"])):
                    continue
                for x in groups:
                    if similar(x["f"], f) > 0.7 or set(f.split()) <= set(x["f"].split()) or set(x["f"].split()) <= set(f.split()):
                        x["times"] += g["times"]
                        if len(f) > len(x["f"]):
                            x["f"], x["title"] = f, title
                        break
                else:
                    groups.append({"f": f, "title": title, "times": list(g["times"])})
            spans = sorted((min(x["times"]), max(x["times"]), k) for k, x in enumerate(groups))
            separate = len(groups) >= 2 and all(b[0] >= a[1] - 5 for a, b in zip(spans, spans[1:], strict=False))
            if not separate:
                out.append(c)
                continue
            mids = np.array([(x["times"][0] + x["times"][-1]) / 2 for x in groups])
            keys = [f"{c.key}#{x['f']}" for x in groups]
            for src in (self.speech, self.ocr):
                for i, w in src.pop(c.key, {}).items():
                    t = (self.u[i]["start"] + self.u[i]["end"]) / 2
                    dist = [max(0.0, min(x["times"]) - t, t - max(x["times"])) for x in groups]
                    k = int(np.lexsort((np.abs(mids - t), dist))[0])
                    src[keys[k]][i] = max(src[keys[k]].get(i, 0), w)
            taken = {x.key for x in self.cands}
            for key, x in zip(keys, groups, strict=True):
                self.ocr_titles[key][x["title"]] += len(x["times"])
                if key in taken:  # biến thể người dùng đã xác nhận ở lần trước
                    continue
                out.append(Candidate(key, c.name, "lexicon", c.category, c.coco, query=c.query))
        self.cands = out

    def _keys_in(self, text: str) -> set[str]:
        if not hasattr(self, "_lexm"):
            self._lexm = Matcher()
            for t in lexicon():
                for p in (t.name, *t.aliases):
                    self._lexm.add(p, f"L:{t.name}")
        return {h.key for h in self._lexm.find(tokens(text), allow_bare=True)}

    def _filter(self) -> None:
        keep = []
        for c in self.cands:
            sp, oc = self.speech.get(c.key, {}), self.ocr.get(c.key, {})
            s_sum = sum(sp.values())
            if c.source == "known":
                ok = s_sum >= 0.8 or len(oc) >= 1
            elif c.source in ("discovered", "llm"):
                ok = s_sum >= 1.8 or len(oc) >= 3
            else:
                ok = s_sum >= 1.7 or (s_sum >= 0.6 and len(oc) >= 1) or len(oc) >= 3
            if ok:
                keep.append(c)
        keep.sort(key=lambda c: -(sum(self.speech.get(c.key, {}).values()) + 0.5 * len(self.ocr.get(c.key, {}))))
        self.cands = keep[:60]

    # ---- 2. điểm theo thời gian ------------------------------------------
    def _emissions(self) -> np.ndarray:
        n, k = len(self.u), len(self.cands)
        start = np.array([x["start"] for x in self.u])
        e = np.zeros((n, k + 1))
        sell = np.array([min(x["sell"], 2) / 2 for x in self.u])
        chat = np.array([float(x["chat"] > 0) for x in self.u])
        e[:, 0] = NONE_BASE + CHAT * chat - SELL * sell
        hits = sum((self._hit_row(self.speech.get(c.key, {}), n) for c in self.cands), np.zeros(n))
        for j, c in enumerate(self.cands, 1):
            own = self.speech.get(c.key, {})
            others = hits - self._hit_row(own, n)
            acc = np.maximum(_attention(own, others, chat, start, TAU_FWD), _attention(own, others, chat, start, -TAU_BACK))
            e[:, j] = W_SPEECH * (1 - np.exp(-acc))
            for i, w in self.ocr.get(c.key, {}).items():
                e[i, j] += W_OCR * w
            spoken = [i for i, w in own.items() if w >= 0.85]
            shown = self.ocr.get(c.key, {})
            if len(spoken) >= 3 and sum(i in shown for i in spoken) >= 0.7 * len(spoken):
                # Sản phẩm này luôn có banner khi được giới thiệu, nên banner biến mất nghĩa là đã nói xong.
                e[[i for i in range(n) if i not in shown], j] -= W_GONE
            labels = [x for x in c.coco if self.presence.get(x, 0) < 0.5]
            if labels:
                e[:, j] += W_OBJ * np.array([any(x in u["objects"] for x in labels) for u in self.u])
        return e

    @staticmethod
    def _hit_row(hits: dict[int, float], n: int) -> np.ndarray:
        r = np.zeros(n)
        for i, w in hits.items():
            r[i] = w
        return r

    def _semantic(self) -> np.ndarray | None:
        if self.vecs is None or self.encoder is None or not self.cands:
            return None
        t = self.encoder([c.query or c.name for c in self.cands])
        return zclip(self.vecs @ t.T)

    def _decode(self, e: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        n, k = e.shape
        dur = np.array([x["end"] - x["start"] for x in self.u])
        e = e * np.clip(dur / 4, 0.4, 2)[:, None]
        pen = np.full(n, SWITCH)
        for i in range(1, n):
            a, b = self.u[i - 1], self.u[i]
            if a["trans"] or b["trans"] or a["scene"] != b["scene"] or bool(a["chat"]) != bool(b["chat"]):
                pen[i] = SWITCH_SOFT
        back = np.zeros((n, k), int)
        v = e[0].copy()
        for i in range(1, n):
            b = int(v.argmax())
            sw = v[b] - pen[i]
            stay = v >= sw
            back[i] = np.where(stay, np.arange(k), b)
            v = np.where(stay, v, sw) + e[i]
        path = np.zeros(n, int)
        path[-1] = int(v.argmax())
        for i in range(n - 1, 0, -1):
            path[i - 1] = back[i, path[i]]
        # Forward-backward ở "nhiệt độ" 2 để xác suất không quá tự tin.
        le = e / 2
        f, g = np.zeros((n, k)), np.zeros((n, k))
        f[0] = le[0]
        for i in range(1, n):
            f[i] = np.logaddexp(f[i - 1], _lse(f[i - 1]) - pen[i] / 2) + le[i]
        for i in range(n - 2, -1, -1):
            x = g[i + 1] + le[i + 1]
            g[i] = np.logaddexp(x, _lse(x) - pen[i + 1] / 2)
        post = f + g
        post = np.exp(post - post.max(1, keepdims=True))
        return path, post / post.sum(1, keepdims=True)

    # ---- 3. chạy --------------------------------------------------------
    def run(self) -> Result:
        if not self.u:
            return Result([], [], [])
        self._match()
        self._split_variants()
        self._filter()
        e = self._emissions()
        sem = self._semantic()
        if sem is not None:
            e[:, 1:] += W_SEM * sem
        path, post = self._decode(e)
        vis = None
        if self.vecs is not None and len(self.cands) >= 2:
            # Vòng 2: lấy các đoạn chắc chắn làm mẫu hình ảnh của từng sản phẩm.
            protos, cols = [], []
            for j in range(1, len(self.cands) + 1):
                sure = (path == j) & (post[:, j] > 0.8)
                if sure.sum() >= 3:
                    p = self.vecs[sure].mean(0)
                    protos.append(p / (np.linalg.norm(p) + 1e-9))
                    cols.append(j)
            if len(cols) >= 2:
                vis = np.zeros((len(self.u), len(self.cands) + 1))
                vis[:, cols] = zclip(self.vecs @ np.stack(protos).T) * self.vec_strength
                path, post = self._decode(e + W_VIS * vis)
        self._sem, self._vis = sem, vis
        self._name_candidates()
        return self._collect(path, post)

    def _collect(self, path: np.ndarray, post: np.ndarray) -> Result:
        runs: list[list[int]] = []  # [state, first, last]
        for i, s in enumerate(path):
            if runs and runs[-1][0] == s:
                runs[-1][2] = i
            else:
                runs.append([int(s), i, i])
        # Nối hai đoạn cùng sản phẩm bị ngắt bởi vài giây nói chuyện ngoài lề.
        merged: list[list[int]] = []
        for r in runs:
            if (
                len(merged) >= 2
                and merged[-1][0] == 0
                and r[0] != 0
                and merged[-2][0] == r[0]
                and self.u[merged[-1][2]]["end"] - self.u[merged[-1][1]]["start"] < 15
            ):
                merged.pop()
                merged[-1][2] = r[2]
            else:
                merged.append(r)
        segments, unknown = [], []
        for s, a, b in merged:
            # Bỏ phần im lặng ở hai đầu.
            while a < b and not self.u[a]["text"] and not self.u[a]["texts"]:
                a += 1
            while b > a and not self.u[b]["text"] and not self.u[b]["texts"]:
                b -= 1
            start, end = self.u[a]["start"], self.u[b]["end"]
            if s == 0:
                sells = sum(1 for i in range(a, b + 1) if self.u[i]["sell"])
                if sells >= 4 and end - start >= 30:
                    unknown.append({"start": start, "end": end, "confidence": 0.2, "needs_review": True,
                                    "evidence": {"selling_sentences": sells}})  # fmt: skip
                continue
            if end - start < self.min_len:
                continue
            c = self.cands[s - 1]
            if c.key in self.rejected:
                continue
            segments.append(self._describe(c, s, a, b, post))
        return Result([c for c in self.cands if any(x["key"] == c.key for x in segments)], segments, unknown)

    def _describe(self, c: Candidate, s: int, a: int, b: int, post: np.ndarray) -> dict:
        sp = [i for i in self.speech.get(c.key, {}) if a <= i <= b]
        oc = [i for i in self.ocr.get(c.key, {}) if a <= i <= b]
        rng = slice(a, b + 1)
        obj = np.mean([any(x in self.u[i]["objects"] for x in c.coco) for i in range(a, b + 1)]) if c.coco else 0.0
        sem = float(self._sem[rng, s - 1].mean()) if self._sem is not None else 0.0
        vis = float(self._vis[rng, s].mean()) if self._vis is not None else 0.0
        modes = [
            *(["speech"] if len(sp) >= 2 else []),
            *(["ocr"] if oc else []),
            *(["visual"] if max(sem, vis) > 0.3 else []),
            *(["object"] if obj > 0.3 else []),
        ]
        p = float(post[rng, s].mean())
        others = post[rng].copy()
        others[:, s] = 0
        rival_col = int(others.mean(0).argmax())
        conf = 0.5 * p + 0.2 * min(1, len(sp) / 3) + 0.25 * min(1, len(modes) / 2) + 0.05 * (c.source in ("known", "lexicon"))
        if c.source in ("discovered", "llm"):
            conf = min(conf, 0.6)
        if not sp:
            conf = min(conf, 0.55)  # chỉ thấy chữ, không nghe nhắc tới
        quotes = sorted(sp, key=lambda i: -self.speech[c.key][i])[:3]
        return {
            "key": c.key,
            "start": round(self.u[a]["start"], 3),
            "end": round(self.u[b]["end"], 3),
            "confidence": round(conf, 3),
            "needs_review": conf < self.review,
            "evidence": {
                "mentions": len(sp),
                "ocr_hits": len(oc),
                "modes": modes,
                "posterior": round(p, 3),
                "visual": round(max(sem, vis), 3),
                "objects": round(float(obj), 3),
                "rival": self.cands[rival_col - 1].name if rival_col and others.mean(0)[rival_col] > 0.15 else None,
                "quotes": [{"t": round(self.u[i]["start"], 1), "text": self.u[i]["text"]} for i in sorted(quotes)],
            },
        }

    # ---- 4. đặt tên -----------------------------------------------------
    def _name_candidates(self) -> None:
        for c in self.cands:
            if c.fixed_name:
                continue
            term = c.name
            titles = Counter({t: n for t, n in self.ocr_titles.get(c.key, {}).items() if 4 <= len(t) <= 60})
            if titles:
                best = max(titles.values())
                # Trong các dòng xuất hiện nhiều, chọn dòng đủ thông tin nhất.
                name = max((t for t, n in titles.items() if n >= best * 0.5), key=lambda t: (len(tokens(t)), titles[t]))
                c.name = name[:1].upper() + name[1:]
            else:
                c.name = self._extend(c, term)

    def _extend(self, c: Candidate, term: str) -> str:
        """"kem chống nắng" + từ hay đi liền sau ("anessa") nếu lặp lại đủ nhiều."""
        head = tokens(term)
        ext: Counter = Counter()
        seen = 0
        for i in self.speech.get(c.key, {}):
            tk = self.toks[i]
            for p in range(len(tk) - len(head) + 1):
                if tk[p : p + len(head)] == head:
                    seen += 1
                    tail = []
                    for t in tk[p + len(head) : p + len(head) + 3]:
                        if t in STOP_AFTER or PRICE.search(t) or t.isdigit():
                            break
                        tail.append(t)
                        ext[tuple(tail)] += 1
        best = max((g for g, n in ext.items() if n >= 2 and n >= seen * 0.4), key=lambda g: (len(g), ext[g]), default=())
        return " ".join([term[:1].upper() + term[1:], *best])


def _attention(own: dict[int, float], others: np.ndarray, chat: np.ndarray, start: np.ndarray, tau: float) -> np.ndarray:
    """Mức độ "đang nói về" sản phẩm: tăng khi nhắc tên, mờ dần theo thời gian, và giảm mạnh khi
    người bán nhắc sản phẩm khác hoặc chuyển sang nói chuyện phiếm. tau âm = nhìn ngược từ tương lai."""
    n = len(start)
    acc = np.zeros(n)
    cur, prev = 0.0, None
    for i in range(n) if tau > 0 else range(n - 1, -1, -1):
        if prev is not None:
            cur *= np.exp(-abs(start[i] - start[prev]) / abs(tau))
        w = own.get(i, 0.0)
        if not w:
            cur *= 0.45 ** min(2.0, others[i]) * (1 - 0.5 * chat[i])
        cur = min(1.8, cur + w)
        acc[i], prev = cur, i
    return acc


def _lse(x: np.ndarray) -> float:
    m = x.max()
    return float(m + np.log(np.exp(x - m).sum()))


def zclip(sim: np.ndarray) -> np.ndarray:
    """Chuẩn hóa theo thời gian để nền và người bán (luôn có mặt) không lấn át."""
    z = (sim - sim.mean(0)) / (sim.std(0) + 1e-6)
    return np.clip(z / 1.5, -1, 1)


def unit_vectors(units: list[dict], times: np.ndarray, vecs: np.ndarray) -> np.ndarray | None:
    """Trung bình vector của các ảnh trong mỗi câu, đã trừ phần chung của cả video."""
    if len(times) < 5 or not units:
        return None
    v = vecs.astype(np.float32)
    v = v - v.mean(0)
    v /= np.linalg.norm(v, axis=1, keepdims=True) + 1e-9
    cs = np.vstack([np.zeros((1, v.shape[1]), np.float32), np.cumsum(v, 0)])
    out = np.zeros((len(units), v.shape[1]), np.float32)
    for i, u in enumerate(units):
        a, b = np.searchsorted(times, u["start"] - 1), np.searchsorted(times, u["end"] + 1)
        if b <= a:
            a = min(a, len(times) - 1)
            b = a + 1
        out[i] = cs[b] - cs[a]
    return out / (np.linalg.norm(out, axis=1, keepdims=True) + 1e-9)
