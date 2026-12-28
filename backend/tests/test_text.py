from aivc.pipeline.text import PRICE, Matcher, clean_title, fold, lexicon, parse_price, phonetic, tokens


def matcher():
    m = Matcher()
    for t in lexicon():
        for p in (t.name, *t.aliases):
            m.add(p, t.name)
    return m


def keys(text, bare=False):
    return [h.key for h in matcher().find(tokens(text), bare)]


def test_longest_match_wins():
    assert keys("em giới thiệu nồi chiên không dầu nha") == ["nồi chiên không dầu"]


def test_common_asr_confusions():
    assert keys("kem trống nắng này rất tốt") == ["kem chống nắng"]  # ch/tr


def test_caps_without_accents_from_ocr():
    assert keys("KEM CHONG NANG ANESSA", bare=True) == ["kem chống nắng"]


def test_accents_distinguish_words():
    assert keys("chị Sơn ơi") == []  # tên người, không phải son môi
    assert "son môi" in keys("cây son này lên màu đẹp")


def test_price():
    assert parse_price("giá chỉ 389.000đ") == 389000
    assert parse_price("còn 99k thôi") == 99000
    assert parse_price("bán 389 nghìn đồng") == 389000
    assert parse_price("sản phẩm số 2") is None
    assert not PRICE.search("SPF50 dùng 24 giờ")


def test_clean_title():
    assert fold(clean_title("KEM CHỐNG NẮNG ANESSA GIÁ CHỈ 389.000đ")) == "kem chong nang anessa"


def test_lexicon_has_no_duplicate_phrases():
    seen = {}
    for t in lexicon():
        for p in {t.name, *t.aliases}:
            assert p not in seen, f"“{p}” thuộc cả {seen[p]} và {t.name}"
            seen[p] = t.name


def test_one_misheard_syllable_in_long_phrase():
    assert keys("nồi trên không dầu này dung tích lớn") == ["nồi chiên không dầu"]
    assert keys("là kem trúng nắng ăn sức") == ["kem chống nắng"]
    assert keys("hôm nay trời nắng quá") == []


def test_million_prices():
    assert parse_price("chỉ còn 1 triệu 290.000 đồng") == 1290000
    assert parse_price("giá 1 triệu 2 thôi") == 1200000
    assert parse_price("1tr290 nha") == 1290000
    assert parse_price("2,5 triệu") == 2500000


def test_mishearing_giu_as_du():
    """Whisper hay viết "giữ nhiệt" thành "dữ nhiệt" (lỗi gặp ở video đối chứng)."""
    m = Matcher()
    m.add("bình giữ nhiệt", "b")
    assert [h.key for h in m.find(tokens("giờ qua cái bình dữ nhiệt nè"))] == ["b"]
    assert phonetic("gì") == "gì"
