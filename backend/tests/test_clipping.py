import pytest

from aivc.config import SubtitleStyle
from aivc.pipeline.smartcrop import expression, geometry, smooth_path
from aivc.pipeline.stages.autocut import cut_points, overlap
from aivc.pipeline.stages.score import features, product_matcher, windows
from aivc.pipeline.stages.transcribe import build_sentences
from aivc.pipeline.subtitles import build_cues, to_ass, to_srt
from aivc.util import safe_filename


def words(text, t=0.0, d=0.25, gap=0.05):
    out = []
    for w in text.split():
        out.append([round(t, 3), round(t + d, 3), w, 0.9])
        t += d + gap
        if w[-1] in ".?!":
            t += 0.6
    return out


TEXT = "Kem chống nắng này thấm nhanh. Giá chỉ 389 nghìn đồng. Chị em bấm vào giỏ hàng đặt ngay nha."


def test_sentences_follow_punctuation():
    s = build_sentences(words(TEXT))
    assert [x["text"][-1] for x in s] == [".", ".", "."]


def test_long_speech_without_punctuation_is_split():
    s = build_sentences(words(" ".join(["nói"] * 200)))
    assert max(x["end"] - x["start"] for x in s) <= 16.5
    assert sum(b - a for a, b in (x["w"] for x in s)) == 200  # không rơi mất từ nào


def test_cut_points_never_touch_neighbour_words():
    ws = words("một hai ba bốn năm sáu")
    a, b = cut_points(ws, 2, 4, 100)
    assert ws[1][1] <= a <= ws[2][0] and ws[3][1] <= b <= ws[4][0]


def test_cues_do_not_overlap_and_match_words():
    ws = words(TEXT, t=10)
    cues = build_cues(ws, 9.8, ws[-1][1] + 0.3, 26)
    assert " ".join(c["text"].replace("\n", " ") for c in cues) == TEXT
    assert all(a["end"] <= b["start"] for a, b in zip(cues, cues[1:], strict=False))
    assert cues[0]["start"] == pytest.approx(0.2, abs=0.01)
    assert all(len(line) <= 34 for c in cues for line in c["text"].split("\n"))


def test_srt_and_ass_format():
    cues = [{"start": 0.0, "end": 1.5, "text": "Xin chào {\\b1}"}, {"start": 3661.02, "end": 3662, "text": "tạm\nbiệt"}]
    srt = to_srt(cues)
    assert srt.startswith("1\n00:00:00,000 --> 00:00:01,500\n") and "01:01:01,020 -->" in srt
    ass = to_ass(cues, SubtitleStyle(), 1080, 1920)
    assert "tạm\\Nbiệt" in ass and "{\\b1}" not in ass


def test_windows_prefer_complete_pitch_and_short_segment_fallback():
    s = build_sentences(words(TEXT))
    f = features(s, product_matcher("Kem chống nắng", [], "L:kem chống nắng"))
    best = windows(s, f, 4, 8, 12)[0]
    assert best["parts"]["product"] == 1 and best["parts"]["price"] == 1
    assert windows(s, f, 30, 40, 60), "đoạn ngắn vẫn phải có một đề xuất"


def test_overlap():
    assert overlap((0, 10), (5, 15)) == 0.5
    assert overlap((0, 10), (10, 20)) == 0


def test_geometry():
    axis, frac = geometry(1920, 1080, "9:16")
    assert axis == "x" and frac == pytest.approx(0.3164, abs=1e-3)
    assert geometry(1080, 1920, "9:16")[1] == pytest.approx(1)
    assert geometry(1080, 1920, "1:1")[0] == "y"


def test_crop_ignores_jitter_but_follows_real_moves():
    jitter = [(i / 3, 0.5 + 0.01 * (-1) ** i) for i in range(30)]
    assert len(smooth_path(jitter, 0.316, 10, [])) == 1
    move = [(i / 3, 0.3 if i < 15 else 0.7) for i in range(30)]
    k = smooth_path(move, 0.316, 10, [])
    assert k[0][1] == pytest.approx(0.3) and k[-1][1] == pytest.approx(0.7)
    assert all(a[0] < b[0] for a, b in zip(k, k[1:], strict=False))


def test_crop_jumps_at_scene_cut_and_handles_no_subject():
    s = [(i / 3, 0.3 if i < 15 else 0.7) for i in range(30)]
    k = smooth_path(s, 0.316, 10, [5.0])
    assert [5.0, 0.7] in k
    assert smooth_path([], 0.3, 10, []) == [[0.0, 0.5]]


def test_expression_values():
    e = expression([[0, 0.3], [2, 0.3], [4, 0.7]])
    py = lambda t: eval(e.replace("if(", "IF("), {"IF": lambda c, a, b: a if c else b, "lt": lambda a, b: a < b, "t": t})  # noqa: E731
    assert py(1) == pytest.approx(0.3) and py(3) == pytest.approx(0.5) and py(9) == pytest.approx(0.7)


def test_safe_filename_windows():
    assert safe_filename('Kem: "chống/nắng" <50%>?') == "Kem chống nắng 50%"
    assert safe_filename("CON") == "_CON" and safe_filename("...") == "clip"
    assert not safe_filename("tên dài " * 40).endswith((" ", "."))


def test_title_never_states_an_uncertain_price():
    from aivc.pipeline.stages.autocut import make_title

    two = [{"text": "Ngoài cửa hàng 500.000, hôm nay em bán 389.000 đồng."}, {"text": "Thấm nhanh và rất thoáng nhẹ."}]
    assert make_title("Kem", two, [389000]) == "Kem – giá 389.000đ"
    assert "000" not in make_title("Kem", two, [])
    one = [{"text": "Giá chỉ 99.000 đồng."}]
    assert make_title("Áo", one, []) == "Áo – giá 99.000đ"
    assert make_title("Áo", one, [120000]) == "Áo"  # nghe và thấy khác nhau thì không ghi giá
