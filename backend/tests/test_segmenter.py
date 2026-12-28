import numpy as np

from aivc.pipeline.segmenter import Known, Segmenter
from aivc.pipeline.text import CHATTER, SELLING, TRANSITION


def units(lines, step=4.0, texts=None, scenes=None):
    out = []
    for i, t in enumerate(lines):
        out.append({
            "start": i * step, "end": i * step + step - 0.4, "text": t, "s": i, "texts": (texts or {}).get(i, []), "objects": [],
            "scene": (scenes or {}).get(i, 0), "sell": len(SELLING.findall(t)), "chat": len(CHATTER.findall(t)), "trans": bool(TRANSITION.search(t)),
        })  # fmt: skip
    return out


CREAM = ["Em giới thiệu kem chống nắng nha.", "Kem chống nắng này thấm nhanh.", "Da dầu dùng rất tốt.", "Giá chỉ 389 nghìn.", "Mua kem chống nắng ngay nha."]
FRYER = ["Tiếp theo là nồi chiên không dầu.", "Nồi chiên này dung tích lớn.", "Lau rửa rất sạch.", "Giá một triệu hai.", "Chốt đơn nồi chiên nha."]
CHAT = ["Em chào chị Lan mới vào xem live.", "Cảm ơn mọi người đã thả tim.", "Chào cả nhà, chia sẻ live giúp em."]


def names(res):
    by = {c.key: c.name for c in res.candidates}
    return [by[s["key"]] for s in res.segments]


def test_two_products_and_chatter():
    res = Segmenter(units(CHAT + CREAM + CHAT + FRYER), []).run()
    assert names(res) == ["Kem chống nắng", "Nồi chiên không dầu"]
    a, b = res.segments
    assert abs(a["start"] - 12) <= 4 and abs(a["end"] - 32) <= 4.5
    assert abs(b["start"] - 44) <= 4


def test_product_returns_later():
    res = Segmenter(units(CREAM + FRYER + CREAM), []).run()
    assert names(res) == ["Kem chống nắng", "Nồi chiên không dầu", "Kem chống nắng"]


def test_passing_mention_does_not_split():
    lines = CREAM[:3] + ["Nhớ rửa bằng sữa rửa mặt trước nha."] + CREAM[1:]
    assert names(Segmenter(units(lines), []).run()) == ["Kem chống nắng"]


def test_catalog_name_and_brand():
    res = Segmenter(units(CREAM + FRYER), [], known=[Known("C:1", "Kem chống nắng Anessa Perfect 60ml", [], "1")]).run()
    assert names(res)[0] == "Kem chống nắng Anessa Perfect 60ml"


def test_ocr_names_product_and_static_banner_is_ignored():
    texts = [
        {"text": "KEM CHỐNG NẮNG ANESSA 389.000đ", "key": "", "times": [0, 4, 8, 12, 16], "presence": 0.5},
        {"text": "SHOP BÁN SON MÔI", "key": "", "times": list(range(0, 40, 4)), "presence": 1.0},
    ]
    on = {i: [0, 1] if i < 5 else [1] for i in range(10)}
    res = Segmenter(units(CREAM + FRYER, texts=on), texts).run()
    assert names(res) == ["Kem Chống Nắng Anessa", "Nồi chiên không dầu"]
    assert res.segments[0]["evidence"]["ocr_hits"] >= 4


def test_same_category_split_by_screen_title():
    a = ["Em giới thiệu cây son này.", "Son lên màu rất đẹp.", "Son này lâu trôi.", "Giá 199 nghìn."]
    b = ["Tiếp theo là một cây son khác.", "Son này màu cam đất.", "Son dưỡng ẩm tốt.", "Giá 250 nghìn."]
    texts = [
        {"text": "SON LÌ BLACK ROUGE A12", "key": "", "times": [0, 4, 8, 12], "presence": 0.4},
        {"text": "SON TINT ROMAND JUICY", "key": "", "times": [16, 20, 24, 28], "presence": 0.4},
    ]
    on = {i: [0] if i < 4 else [1] for i in range(8)}
    got = names(Segmenter(units(a + b, texts=on), texts).run())
    assert len(got) == 2 and "Black Rouge" in got[0] and "Romand" in got[1]


def test_unlisted_product_is_flagged_for_review():
    x = ["Em giới thiệu máng ăn tự động nha.", "Máng ăn tự động này rất tiện.", "Hẹn giờ bằng điện thoại thông minh.", "Máng ăn tự động giá 500 nghìn.", "Mua máng ăn tự động ngay nha."]
    res = Segmenter(units(x + CREAM), []).run()
    seg = next(s for s in res.segments if s["key"].startswith("D:"))
    assert seg["needs_review"] and seg["confidence"] <= 0.6


def test_unknown_selling_part_is_not_assigned():
    x = ["Em này giá 200 nghìn.", "Chất liệu rất tốt.", "Có đủ size và màu.", "Mua hai cái được giảm giá.", "Còn hàng ít lắm.",
         "Đặt hàng ngay nha.", "Freeship toàn quốc.", "Chính hãng bảo hành một năm.", "Sale hết hôm nay."]  # fmt: skip
    res = Segmenter(units(x), []).run()
    assert not res.segments and len(res.unknown) == 1


def test_rejected_product_disappears_without_shifting_time_to_others():
    res = Segmenter(units(CREAM + FRYER), [], rejected={"L:nồi chiên không dầu"}).run()
    assert names(res) == ["Kem chống nắng"] and res.segments[0]["end"] < 25


def test_visual_evidence_with_vectors():
    rng = np.random.default_rng(0)
    base = rng.normal(size=(2, 16))
    vecs = np.array([base[0] if i < 5 else base[1] for i in range(10)]) + rng.normal(scale=0.1, size=(10, 16))
    vecs /= np.linalg.norm(vecs, axis=1, keepdims=True)
    res = Segmenter(units(CREAM + FRYER), [], vecs=vecs.astype(np.float32)).run()
    assert names(res) == ["Kem chống nắng", "Nồi chiên không dầu"]


def test_empty():
    assert Segmenter([], []).run().segments == []


def test_generic_head_word_supports_specific_product():
    lines = ["Tiếp theo là nồi chiên không dầu.", "Lòng nồi chống dính cao cấp.", "Nồi này lau rửa rất sạch.", "Giá một triệu hai.", "Mua nồi ngay nha."]
    assert names(Segmenter(units(CREAM + lines), []).run()) == ["Kem chống nắng", "Nồi chiên không dầu"]


def test_misheard_two_syllable_name_counts_when_product_is_known():
    lines = ["Em chuyển qua mẫu áo thun cotton.", "Táo thun này vải mát.", "Có đủ size.", "Táo thun form rộng.", "Áo thun giá 99 nghìn."]
    res = Segmenter(units(lines + CREAM), []).run()
    assert names(res)[0].startswith("Áo thun") and res.segments[0]["evidence"]["mentions"] >= 4


def test_head_noun_wins_in_compound_name():
    texts = [
        {"text": "BALO LAPTOP TOMTOC", "key": "", "times": [0, 4, 8, 12], "presence": 0.3},
        {"text": "Giá sốc 320K", "key": "", "times": [0, 4, 8, 12], "presence": 0.3},
    ]
    lines = ["Bó lô này có ngăn chống sốc.", "Quai đeo có đệm nên đeo cả ngày.", "Bó lô này em để giá 320 nghìn.", "Đi mưa nhỏ không thấm nước."]
    res = Segmenter(units(lines + FRYER, texts={i: [0, 1] for i in range(4)}), texts).run()
    assert names(res) == ["Balo Laptop Tomtoc", "Nồi chiên không dầu"]
    assert res.segments[0]["needs_review"]


def test_unknown_product_on_priced_banner_is_flagged_for_review():
    texts = [
        {"text": "BỘ KIT ZENBO X1", "key": "", "times": [0, 4, 8, 12, 16], "presence": 0.3},
        {"text": "Chỉ còn 199K", "key": "", "times": [0, 4, 8, 12, 16], "presence": 0.3},
    ]
    lines = ["Cái này hay lắm cả nhà ơi.", "Lắp vô là chạy liền.", "Bên em bảo hành một năm.", "Mua liền kẻo hết nha.", "Hàng này về ít lắm."]
    res = Segmenter(units(lines + FRYER, texts={i: [0, 1] for i in range(5)}), texts).run()
    assert names(res) == ["Bộ Kit Zenbo X1", "Nồi chiên không dầu"]
    assert res.segments[0]["needs_review"]


def test_misheard_name_uses_lexicon_name():
    lines = ["Tiếp theo là áo thung cho cả nhà.", "Áo thung này vải mát lắm.", "Áo thung giá 99 nghìn.", "Mua áo thung nha.", "Mặc đi làm rất hợp."]
    assert names(Segmenter(units(FRYER + lines), []).run()) == ["Nồi chiên không dầu", "Áo thun"]
