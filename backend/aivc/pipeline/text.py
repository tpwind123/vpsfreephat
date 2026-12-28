"""Xử lý văn bản tiếng Việt: chuẩn hóa, so khớp chịu lỗi nhận dạng, từ điển sản phẩm, dấu hiệu bán hàng."""

from __future__ import annotations

import functools
import re
import unicodedata
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from ..config import DATA_DIR
from ..util import strip_accents

TOKEN = re.compile(r"[0-9a-zà-ỹđ]+(?:[&'+.][0-9a-zà-ỹđ]+)*", re.I)


def tokens(s: str) -> list[str]:
    return TOKEN.findall(unicodedata.normalize("NFC", s).lower())


def fold(s: str) -> str:
    return " ".join(strip_accents(t) for t in tokens(s))


def similar(a: str, b: str) -> float:
    m = SequenceMatcher(None, a, b, autojunk=False)
    return m.ratio() if m.real_quick_ratio() > 0.6 and m.quick_ratio() > 0.6 else 0.0


def phonetic(tok: str) -> str:
    """Gộp phụ âm đầu hay bị nhầm khi nghe (tr/ch, s/x, d/gi/r), giữ nguyên thanh điệu."""
    if tok.startswith("tr"):
        return "ch" + tok[2:]
    if tok.startswith("s") and not tok.startswith("sh"):
        return "x" + tok[1:]
    if tok.startswith("gi") and len(strip_accents(tok)) > 2 and strip_accents(tok)[2] in "aeiouy":  # "giữ" = "dữ"
        return "d" + tok[2:]
    if tok.startswith("r"):
        return "d" + tok[1:]
    return tok


# --- Dấu hiệu trong lời nói -------------------------------------------------
def _cue(words: str) -> re.Pattern:
    alts = sorted((w.strip() for w in words.split("|")), key=len, reverse=True)
    return re.compile(r"(?<!\w)(?:" + "|".join(alts) + r")(?!\w)", re.I)


TRANSITION = _cue(
    "tiếp theo|tiếp đến|kế tiếp|chuyển sang|chuyển qua|qua sản phẩm|sang sản phẩm|sản phẩm thứ|sản phẩm đầu tiên|"
    "sản phẩm cuối|món tiếp|mẫu tiếp|em giới thiệu|mình giới thiệu|xin giới thiệu|giới thiệu cho|giới thiệu đến|"
    "đến với|bây giờ là|giờ qua|giờ tới|giờ đến|món thứ|mẫu thứ|tiếp nữa|cuối cùng là|lên cho em|lên sản phẩm"
)
SELLING = _cue(
    "giá|giảm giá|giảm còn|chỉ còn|chỉ có|mua|chốt|chốt đơn|đặt hàng|giỏ hàng|giỏ vàng|link|mã|voucher|freeship|"
    "miễn phí vận chuyển|chất liệu|thành phần|công dụng|size|màu|dùng|sử dụng|bảo hành|chính hãng|combo|tặng|sale|"
    "flash sale|deal|săn|còn hàng|hết hàng|số lượng|nghìn|ngàn|trăm|đồng|ca|sản phẩm|em này|bé này|mẫu này|chất"
)
CTA = _cue(
    "mua ngay|đặt ngay|chốt ngay|chốt đơn|bấm vào|nhấn vào|giỏ hàng|giỏ vàng|link|săn ngay|nhanh tay|đặt hàng|thêm vào giỏ|"
    "đừng bỏ lỡ|số lượng có hạn|còn ít|sắp hết"
)
BENEFIT = _cue(
    "không bết|không bết dính|thoáng|mát|mềm|mịn|nhẹ|bền|tiện|tiện lợi|an toàn|hiệu quả|sạch|thơm|dễ|nhanh|tiết kiệm|"
    "chống nước|cao cấp|xịn|đẹp|xinh|tôn dáng|lâu trôi|dịu nhẹ|kiềm dầu|dưỡng ẩm|tốt|êm|giòn|ngon|đáng tiền|chất lượng|"
    "nâng tông|thấm nhanh|không kích ứng|co giãn|siêu"
)
HOOK = _cue(
    "bí quyết|sự thật|đừng|chưa bao giờ|tại sao|vì sao|có biết|ai đang|ai mà|ai bị|bạn nào|chị nào|cực kỳ|siêu|chỉ hôm nay|"
    "duy nhất|lần đầu|hot|xả kho|sốc|độc quyền|nhất định phải|không thể thiếu"
)
CHATTER = _cue(
    "xin chào|chào cả nhà|chào mọi người|chào các|em chào|mình chào|chào chị|chào anh|chào bạn|cảm ơn|đã theo dõi|mới vào|"
    "thả tim|chia sẻ live|chia sẻ livestream|bấm theo dõi|nhấn theo dõi|"
    "follow|vào xem live|xem live|tương tác|chờ em|đợi em|mic|âm thanh ổn|có nghe|nghe rõ|tạm biệt|hẹn gặp|chúc cả nhà|chúc mọi người|ngủ ngon|tắt live|xin phép|theo dõi kênh|"
    "ăn cơm chưa|đang xem ở đâu"
)
NEGATIVE = _cue("chờ em xíu|chờ xíu|đợi xíu|lỗi mạng|mất mạng|lag|rớt mạng|em quên|nhầm|xin lỗi")
_UNIT = r"(?:k|đ|₫|vnđ|vnd|đồng|nghìn|ngàn|cành)(?!\w)"
PRICE = re.compile(
    r"(?<![\w.])(?:"
    rf"\d{{1,3}}(?:[.,]\d)?\s*(?:triệu|tr|củ)(?![^\W\d])(?:\s*\d{{1,3}}(?:[.,]\d{{3}})?(?![\w%])(?:\s*{_UNIT})?)?"
    rf"|(?:\d{{1,3}}(?:[.,]\d{{3}})+|\d{{2,3}})\s*{_UNIT}"
    r"|\d{1,3}(?:[.,]\d{3})+(?!\w))",
    re.I,
)
CONNECTOR = {"và", "thì", "nhưng", "mà", "nên", "rồi", "cho", "vì", "là", "của", "với", "hoặc", "hay", "đó", "nó"}
STOP_AFTER = set(
    "này đó kia ấy đây của là thì mà và với cho ở bên em anh chị mình nhà ạ nha nhé nhá à ơi luôn rất cực siêu có không đang "
    "sẽ đã được bị cũng vẫn chỉ còn giá khi nếu vì nên để trong ngoài trên dưới một hai ba các những mỗi mọi người bạn ai gì "
    "nào sao rồi nữa thôi đi lại ra vào lên xuống tới đến từ hôm nay bây giờ tiếp theo về như thế vậy ngay nhiều ít hơn nhất "
    "dùng mua bán đặt chốt thật đúng phải nói cả giúp làm mỗi ngày nhìn xem thấy hay hoặc nhưng bởi do tại nó họ".split()
)
PROMO = _cue(
    "giá|chỉ|chỉ còn|sale|giảm|giảm giá|giảm sốc|freeship|miễn phí|vận chuyển|deal|hot|mua ngay|đặt hàng|voucher|mã|"
    "hôm nay|flash|siêu|toàn quốc|chính hãng|còn|live|livestream|combo|off|new|mới"
)


def clean_title(s: str) -> str:
    """Bỏ giá và lời mời gọi khỏi dòng chữ trên màn hình để lấy tên sản phẩm."""
    s = PRICE.sub(" ", s)
    s = re.sub(r"[-–]?\s*\d+\s*%", " ", s)
    s = PROMO.sub(" ", s)
    s = re.sub(r"\s*[:|•*~_=]+\s*", " ", s)
    s = re.sub(r"\s+", " ", s).strip(" -–,.!+/")
    if s.isupper():
        s = " ".join(w if any(c.isdigit() for c in w) or "&" in w else w.capitalize() for w in s.split())
        s = s[:1] + s[1:]
    return s


# --- Từ điển ----------------------------------------------------------------
@dataclass
class Term:
    name: str
    aliases: list[str]
    category: str
    coco: list[str] = field(default_factory=list)


@functools.cache
def lexicon() -> list[Term]:
    out = []
    for line in (DATA_DIR / "product_lexicon.txt").read_text("utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        name, al, cat, coco = ([x.strip() for x in line.split("|")] + ["", "", ""])[:4]
        out.append(Term(name, _split(al), cat, _split(coco)))
    return out


def _split(s: str) -> list[str]:
    return [x.strip() for x in s.split(",") if x.strip()]


@dataclass
class Hit:
    key: str
    start: int
    end: int
    weight: float


class Matcher:
    """Tìm cụm từ dài nhất theo ba mức: đúng dấu, gần âm, không dấu."""

    def __init__(self) -> None:
        self.exact: dict[tuple[str, ...], list[tuple[str, float]]] = {}
        self.phon: dict[tuple[str, ...], list[tuple[str, float]]] = {}
        self.bare: dict[tuple[str, ...], list[tuple[str, float]]] = {}
        self.by_len: dict[int, set[tuple[str, ...]]] = {}
        self.max_len = 1

    def add(self, phrase: str, key: str, weight: float = 1.0) -> None:
        t = tuple(tokens(phrase))
        if not t:
            return
        self.max_len = max(self.max_len, len(t))
        self._put(self.exact, t, key, weight)
        if len(t) >= 2:
            self._put(self.phon, tuple(map(phonetic, t)), key, weight * 0.9)
            b = tuple(strip_accents(x) for x in t)
            self._put(self.bare, b, key, weight * (0.85 if len(t) >= 3 else 0.55))
            self.by_len.setdefault(len(t), set()).add(b)

    @staticmethod
    def _put(d: dict, t: tuple, key: str, w: float) -> None:
        cur = d.setdefault(t, [])
        if all(k != key for k, _ in cur):
            cur.append((key, w))

    def _fuzzy(self, ba: list[str]) -> list[tuple[str, float]] | None:
        """Cụm từ 3 âm tiết trở lên được phép nghe nhầm đúng một âm: "kem trúng nắng", "nồi trên không dầu"."""
        for phrase in self.by_len.get(len(ba), ()):
            diff = [i for i, (x, y) in enumerate(zip(phrase, ba, strict=True)) if x != y]
            if len(diff) == 1:
                x, y = phrase[diff[0]], ba[diff[0]]
                if len(x) > 1 and len(y) > 1 and SequenceMatcher(None, phonetic(x), phonetic(y)).ratio() >= 0.5:
                    return [(k, w * 0.85) for k, w in self.bare[phrase]]
        return None

    def find_supported(self, toks: list[str], allowed: set[str], busy: set[int]) -> list[Hit]:
        """Lượt hai: cụm 2 âm tiết nghe gần giống ("táo thun", "tài nghe"), chỉ cho sản phẩm đã có bằng chứng chắc chắn."""
        ba, hits = [strip_accents(t) for t in toks], []
        for i in range(len(toks) - 1):
            if i in busy or i + 1 in busy:
                continue
            for phrase in self.by_len.get(2, ()):
                same = [phrase[0] == ba[i], phrase[1] == ba[i + 1]]
                if not any(same):
                    continue
                k = 1 if same[0] else 0
                if all(same) or SequenceMatcher(None, phonetic(phrase[k]), phonetic(ba[i + k])).ratio() >= 0.75:
                    hits += [Hit(key, i, i + 2, w * 0.7) for key, w in self.bare[phrase] if key in allowed]
        return hits

    def find(self, toks: list[str], allow_bare: bool = False) -> list[Hit]:
        ph = [phonetic(t) for t in toks]
        ba = [strip_accents(t) for t in toks]
        hits, i = [], 0
        while i < len(toks):
            for n in range(min(self.max_len, len(toks) - i), 0, -1):
                m = self.exact.get(tuple(toks[i : i + n])) or self.phon.get(tuple(ph[i : i + n]))
                if not m and n >= 2 and (n >= 3 or allow_bare):
                    # Cụm 2 âm tiết không dấu dễ nhầm nghĩa, chỉ chấp nhận với chữ OCR viết không dấu.
                    plain = toks[i : i + n] == ba[i : i + n]
                    m = self.bare.get(tuple(ba[i : i + n])) if (n >= 3 or plain) else None
                    if not m and n >= 3:
                        m = self._fuzzy(ba[i : i + n])
                if m:
                    hits += [Hit(k, i, i + n, w) for k, w in m]
                    i += n
                    break
            else:
                i += 1
        return hits


def price_value(raw: str) -> int | None:
    raw = raw.lower().strip()
    million = re.match(r"(\d{1,3})(?:[.,](\d))?\s*(?:triệu|tr|củ)\s*(.*)", raw)
    if million:
        whole, tenth, rest = million.groups()
        num = int(whole) * 1_000_000 + int(tenth or 0) * 100_000
        digits = re.match(r"\d{1,3}(?:[.,]\d{3})?", rest)
        if digits:
            d = digits.group(0)
            if re.search(r"[.,]", d):
                num += int(re.sub(r"\D", "", d))  # 1 triệu 290.000
            else:
                num += int(d) * (100_000 if len(d) == 1 else 1000)  # 1 triệu 2; 1 triệu 290
    else:
        num = int(re.sub(r"\D", "", raw))
        if not re.search(r"\d[.,]\d{3}", raw):
            num *= 1000
    return num if 1000 <= num <= 500_000_000 else None


def prices(s: str) -> list[int]:
    return [v for m in PRICE.finditer(s) if (v := price_value(m.group(0))) is not None]


def parse_price(s: str) -> int | None:
    return next(iter(prices(s)), None)


def format_price(v: int) -> str:
    return f"{v:,}đ".replace(",", ".")
