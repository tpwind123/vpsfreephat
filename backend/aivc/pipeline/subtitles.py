"""Tạo phụ đề từ timestamp từng từ; xuất SRT và ASS."""

from __future__ import annotations

from ..config import SubtitleStyle


def max_chars(style: SubtitleStyle, landscape: bool = False) -> int:
    width = 1500 if landscape else 920
    return max(12, int(width / (style.size * (0.44 if style.uppercase else 0.36))))


def build_cues(words: list[list], start: float, end: float, line_chars: int = 28, lines: int = 2) -> list[dict]:
    """words: [start, end, text, prob]. Trả về cue tính từ đầu clip, không chồng nhau."""
    ws = [w for w in words if start - 0.02 <= (w[0] + w[1]) / 2 <= end + 0.02]
    limit = line_chars * lines
    groups: list[list[list]] = []
    cur: list[list] = []
    for w in ws:
        if cur:
            text = " ".join(x[2] for x in cur)
            long = len(text) + 1 + len(w[2]) > limit
            pause = w[0] - cur[-1][1] > 0.6
            stop = cur[-1][2][-1] in ".!?…"
            comma = cur[-1][2][-1] in ",;:" and len(text) > limit * 0.55
            if long or pause or stop or comma or w[1] - cur[0][0] > 5:
                groups.append(cur)
                cur = []
        cur.append(w)
    if cur:
        groups.append(cur)
    # Tránh cue chỉ có một từ lẻ khi có thể nhập vào cue trước.
    i = 1
    while i < len(groups):
        a, b = groups[i - 1], groups[i]
        joined = len(" ".join(x[2] for x in a + b))
        if len(b) == 1 and b[0][0] - a[-1][1] < 0.4 and joined <= limit + 6 and a[-1][2][-1] not in ".!?…":
            a += b
            groups.pop(i)
        else:
            i += 1
    cues = []
    for k, g in enumerate(groups):
        s = max(0.0, g[0][0] - start)
        e = min(end, g[-1][1] + 0.25) - start
        nxt = groups[k + 1][0][0] - start if k + 1 < len(groups) else end - start
        e = min(max(e, s + 0.7), max(nxt, s + 0.05), end - start)
        if e - s > 0.04:
            cues.append({"start": round(s, 3), "end": round(e, 3), "text": wrap(" ".join(x[2] for x in g), line_chars)})
    return cues


def wrap(text: str, width: int) -> str:
    """Tối đa 2 dòng, cân đối độ dài."""
    if len(text) <= width:
        return text
    ws = text.split()
    best = min(range(1, len(ws)), key=lambda i: abs(len(" ".join(ws[:i])) - len(" ".join(ws[i:]))), default=0)
    return " ".join(ws[:best]) + "\n" + " ".join(ws[best:]) if best else text


def _ts(t: float, sep: str) -> str:
    ms = max(0, round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d}{sep}{ms % 1000:03d}"


def to_srt(cues: list[dict]) -> str:
    return "\n".join(
        f"{i}\n{_ts(c['start'], ',')} --> {_ts(c['end'], ',')}\n{c['text'].strip()}\n" for i, c in enumerate(cues, 1)
    )


def _ass_color(h: str) -> str:
    return f"&H00{h[5:7]}{h[3:5]}{h[1:3]}".upper()


def to_ass(cues: list[dict], style: SubtitleStyle, width: int, height: int) -> str:
    k = height / 1920 if height >= width else height / 1920 * 1.45
    margin = int(style.margin_v * height / 1920 * (0.5 if width > height else 1))

    def t(x: float) -> str:
        cs = max(0, round(x * 100))
        return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"

    def esc(s: str) -> str:
        s = s.upper() if style.uppercase else s
        # Chặn mã điều khiển ASS do người dùng gõ vào.
        return s.replace("\\", "⧵").replace("{", "(").replace("}", ")").strip().replace("\n", "\\N")

    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{style.font.replace(",", " ")},{style.size * k:.1f},{_ass_color(style.color)},&H000000FF,{_ass_color(style.outline_color)},&H64000000,-1,0,0,0,100,100,0,0,1,{style.outline * k:.1f},{1.5 * k:.1f},2,{int(width * 0.06)},{int(width * 0.06)},{margin},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    return head + "".join(
        f"Dialogue: 0,{t(c['start'])},{t(c['end'])},Default,,0,0,0,,{esc(c['text'])}\n" for c in cues if c["text"].strip()
    )
