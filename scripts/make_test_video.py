"""Dựng video livestream bán hàng tiếng Việt để kiểm thử, kèm đáp án (ground truth).

Giọng nói tổng hợp bằng Piper (vi_VN-vais1000), hình ảnh tự vẽ + ảnh chân dung phạm vi công cộng.
KHÔNG thay thế được việc kiểm thử với livestream thật; xem docs/TEST_REPORT.md.

  python scripts/make_test_video.py --voice vi_VN-vais1000-medium.onnx --out live.mp4 [--face face.png] [--repeat 1]
"""

import argparse
import json
import math
import random
import subprocess
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONT = Path(__file__).resolve().parents[1] / "backend/aivc/assets/fonts/BeVietnamPro-Bold.ttf"
W, H, FPS = 1280, 720, 25

# (mã sản phẩm hoặc None, chữ trên màn hình hoặc None, các câu nói)
SCRIPT = [
    (None, None, [
        "Xin chào cả nhà, chào mừng cả nhà đã đến với buổi livestream của em ngày hôm nay.",
        "Cả nhà vào xem live thì thả tim và chia sẻ live giúp em nha.",
        "Mọi người có nghe rõ em nói không ạ?",
    ]),
    ("sunscreen", ["KEM CHỐNG NẮNG ANESSA", "Giá chỉ 389.000đ"], [
        "Bây giờ em giới thiệu cho cả nhà sản phẩm đầu tiên, đó là kem chống nắng Anessa.",
        "Chị nào đi nắng nhiều mà da hay bị sạm thì nhất định phải có em này.",
        "Kem chống nắng này thấm rất nhanh, thoáng nhẹ và không hề bết dính trên da.",
        "Chỉ số chống nắng năm mươi cộng, dùng đi biển hay đi làm hàng ngày đều được.",
        "Giá ngoài cửa hàng là hơn năm trăm nghìn, hôm nay trên live em chỉ bán 389 nghìn đồng.",
        "Cả nhà bấm vào giỏ hàng, đặt ngay kem chống nắng để nhận thêm quà tặng nha.",
        "Số lượng có hạn, em chỉ còn đúng ba mươi tuýp thôi ạ.",
    ]),
    ("airfryer", ["NỒI CHIÊN KHÔNG DẦU LOCK&LOCK", "1.290.000đ"], [
        "Tiếp theo em chuyển sang sản phẩm thứ hai, là nồi chiên không dầu Lock and Lock.",
        "Có ai đang muốn ăn đồ chiên mà sợ dầu mỡ không ạ?",
        "Nồi chiên không dầu này dung tích hơn năm lít, đủ cho gia đình bốn người ăn.",
        "Lòng nồi chống dính cao cấp, lau rửa rất sạch và nhanh.",
        "Em chiên cánh gà trong nồi hai mươi phút là vàng giòn, thịt bên trong vẫn mềm.",
        "Bảo hành chính hãng hai năm, giá hôm nay chỉ còn một triệu hai trăm chín mươi nghìn đồng.",
        "Cả nhà chốt đơn nồi chiên ngay trên giỏ hàng giúp em nha.",
    ]),
    ("tshirt", None, [
        "Rồi, bây giờ em chuyển qua mẫu áo thun cotton cho các chị em.",
        "Áo thun này chất liệu vải mát, co giãn tốt, mặc cả ngày không bị nóng.",
        "Có đủ các size từ nhỏ đến lớn, màu trắng, màu đen và màu hồng.",
        "Áo thun form rộng nên mặc tôn dáng, che được khuyết điểm.",
        "Giá một chiếc áo thun chỉ có 99 nghìn đồng, mua hai chiếc em miễn phí vận chuyển.",
        "Các chị nhanh tay đặt hàng, mẫu này sắp hết rồi ạ.",
    ]),
    (None, None, [
        "Em chào chị Lan, em chào anh Tuấn mới vào xem live ạ.",
        "Cảm ơn mọi người đã theo dõi và chia sẻ live cho em.",
        "Cả nhà chờ em uống miếng nước rồi mình nói chuyện tiếp nha.",
    ]),
    ("headphone", ["TAI NGHE BLUETOOTH SONY", "Bảo hành 12 tháng"], [
        "Sản phẩm tiếp theo là tai nghe bluetooth không dây của Sony.",
        "Bạn nào hay đi xe buýt, đi máy bay thì tai nghe này chống ồn cực kỳ tốt.",
        "Pin dùng được ba mươi tiếng, sạc mười phút nghe được ba tiếng.",
        "Tai nghe đeo rất nhẹ và êm, không bị đau tai khi dùng lâu.",
        "Giá tai nghe trên live hôm nay là 890 nghìn đồng, bảo hành mười hai tháng.",
        "Cả nhà bấm vào link trong giỏ hàng để săn ngay nhé.",
    ]),
    ("sunscreen", ["KEM CHỐNG NẮNG ANESSA", "Giá chỉ 389.000đ"], [
        "Có chị hỏi lại kem chống nắng nên em giới thiệu lại cho cả nhà nha.",
        "Kem chống nắng Anessa này dùng được cho cả da dầu và da nhạy cảm.",
        "Thoa trước khi ra nắng mười lăm phút là hiệu quả nhất, kiềm dầu rất tốt.",
        "Vẫn giữ giá 389 nghìn đồng, chị em đặt ngay kẻo hết ạ.",
    ]),
    (None, None, [
        "Em cảm ơn cả nhà đã xem live tối nay.",
        "Chúc cả nhà ngủ ngon, hẹn gặp lại mọi người vào tối mai.",
    ]),
]
COLORS = {"sunscreen": (244, 166, 40), "airfryer": (45, 48, 56), "tshirt": (235, 120, 150), "headphone": (60, 110, 200), None: (120, 130, 140)}


def draw_product(d: ImageDraw.ImageDraw, kind, x, y):
    if kind is None:
        return
    # Kịch bản ngoài dùng mã lạ: chọn hình và màu cố định theo mã.
    c = COLORS.get(kind) or tuple(60 + b % 170 for b in kind.encode()[:3])
    kind = kind if kind in COLORS else ["sunscreen", "airfryer", "tshirt", "headphone"][sum(kind.encode()) % 4]
    if kind == "sunscreen":
        d.rounded_rectangle((x - 32, y - 85, x + 32, y + 85), 14, fill=c)
        d.rectangle((x - 22, y - 112, x + 22, y - 85), fill=(250, 250, 250))
    elif kind == "airfryer":
        d.rounded_rectangle((x - 105, y - 115, x + 105, y + 105), 44, fill=c)
        d.rounded_rectangle((x - 80, y - 10, x + 80, y + 80), 16, fill=(80, 84, 95))
        d.rectangle((x - 18, y + 20, x + 18, y + 66), fill=(20, 20, 20))
    elif kind == "tshirt":
        d.polygon([(x - 60, y - 90), (x + 60, y - 90), (x + 125, y - 35), (x + 90, y), (x + 62, y - 25), (x + 62, y + 105),
                   (x - 62, y + 105), (x - 62, y - 25), (x - 90, y), (x - 125, y - 35)], fill=c)  # fmt: skip
    elif kind == "headphone":
        d.arc((x - 80, y - 95, x + 80, y + 75), 180, 360, fill=c, width=16)
        d.rounded_rectangle((x - 95, y - 20, x - 50, y + 65), 16, fill=c)
        d.rounded_rectangle((x + 50, y - 20, x + 95, y + 65), 16, fill=c)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--voice", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--face")
    ap.add_argument("--repeat", type=int, default=1, help="lặp kịch bản để tạo video dài")
    ap.add_argument("--products", type=int, default=0, help="chỉ lấy N khối đầu (video ngắn cho CI)")
    ap.add_argument("--script", help="kịch bản JSON khác: [[mã sản phẩm|null, [chữ 1, chữ 2]|null, [câu…]], …]")
    ap.add_argument("--gop", type=float, default=2.0)
    a = ap.parse_args()
    from piper import PiperVoice, SynthesisConfig

    random.seed(7)
    voice = PiperVoice.load(a.voice)
    sr = voice.config.sample_rate
    out = Path(a.out)
    script = json.loads(Path(a.script).read_text('utf-8')) if a.script else SCRIPT
    script = script[: a.products] if a.products else script
    base, t, truth, blocks = [], 0.0, [], []
    for kind, title, lines in script:
        b0 = t
        for text in lines:
            pcm = np.concatenate([c.audio_int16_array for c in voice.synthesize(text, SynthesisConfig(length_scale=1.0))])
            truth.append({"product": kind, "text": text, "start": round(t, 3), "end": round(t + len(pcm) / sr, 3)})
            gap = np.zeros(int(sr * random.uniform(0.3, 0.6)), np.int16)
            base += [pcm, gap]
            t += (len(pcm) + len(gap)) / sr
        blocks.append((kind, title, b0, t))
    audio = np.concatenate(base)
    noise = np.random.default_rng(1).normal(0, 60, len(audio)).astype(np.int16)  # nền phòng nhẹ
    audio = np.clip(audio.astype(np.int32) + noise, -32768, 32767).astype(np.int16)
    period = len(audio) / sr
    wav = out.with_suffix(".wav")
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        for _ in range(a.repeat):
            w.writeframes(audio.tobytes())

    big, small = ImageFont.truetype(str(FONT), 40), ImageFont.truetype(str(FONT), 26)
    face = None
    if a.face:
        im = Image.open(a.face).convert("RGB")
        face = im.resize((300, int(300 * im.height / im.width)))
    x264 = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "24", "-g", str(int(a.gop * FPS)), "-pix_fmt", "yuv420p"]
    silent = out.with_suffix(".v.mp4")
    ff = subprocess.Popen(
        ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", *x264, str(silent)],
        stdin=subprocess.PIPE,
    )  # fmt: skip
    # Nền có hoa văn cố định theo từng góc máy.
    bgs = []
    for i in range(3):
        bg = Image.new("RGB", (W, H), [(200, 190, 178), (176, 190, 204), (196, 178, 196)][i])
        d = ImageDraw.Draw(bg)
        rnd = random.Random(i)
        for _ in range(14):
            x, y = rnd.randint(0, W), rnd.randint(0, 420)
            d.rectangle((x, y, x + rnd.randint(40, 160), y + rnd.randint(30, 120)), fill=tuple(rnd.randint(120, 235) for _ in range(3)))
        d.rectangle((0, 560, W, H), fill=(150, 116, 84))
        bgs.append(bg)
    last_key, still = None, None
    for n in range(int(period * FPS)):
        now = n / FPS
        bi, (kind, title, b0, _) = next(((i, b) for i, b in enumerate(blocks) if now < b[3]), (len(blocks) - 1, blocks[-1]))
        # Người bán đứng lệch trái, sang phải, rồi đổi chỗ để thử khung bám.
        hx = 640 + 300 * math.sin(2 * math.pi * (now - b0) / 40 + bi)
        key = (bi, round(hx / 4), n // 5)
        if key != last_key:
            im = bgs[bi % 3].copy()
            d = ImageDraw.Draw(im)
            if face:
                im.paste(face, (int(hx) - 150, 130))
            else:
                d.ellipse((hx - 70, 150, hx + 70, 330), fill=(238, 200, 170))
            d.rounded_rectangle((hx - 150, 425, hx + 150, 720), 50, fill=(90, 70, 130))
            draw_product(d, kind, hx + 190, 480 + 8 * math.sin(now * 2))
            d.text((24, 18), "SHOP MAI LINH LIVE", font=small, fill="white", stroke_width=2, stroke_fill=(180, 20, 50))
            if title:
                w = max(d.textlength(title[0], font=big), d.textlength(title[1], font=small)) + 40
                d.rounded_rectangle((24, 580, 24 + w, 690), 14, fill=(200, 24, 56))
                d.text((44, 586), title[0], font=big, fill="white")
                d.text((44, 642), title[1], font=small, fill=(255, 235, 120))
            still, last_key = im.tobytes(), key
        ff.stdin.write(still)
    ff.stdin.close()
    if ff.wait():
        raise SystemExit("ffmpeg lỗi")
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-stream_loop", str(a.repeat - 1), "-i", str(silent), "-i", str(wav), "-c:v", "copy", "-c:a", "aac",
         "-b:a", "128k", "-shortest", "-movflags", "+faststart", str(out)], check=True,
    )  # fmt: skip
    silent.unlink()
    wav.unlink()
    sents = [{**s, "start": round(s["start"] + k * period, 3), "end": round(s["end"] + k * period, 3)} for k in range(a.repeat) for s in truth]
    spans = [{"product": b[0], "title": (b[1] or [None])[0], "start": round(b[2] + k * period, 2), "end": round(b[3] + k * period, 2)}
             for k in range(a.repeat) for b in blocks]  # fmt: skip
    out.with_suffix(".truth.json").write_text(json.dumps({"duration": period * a.repeat, "blocks": spans, "sentences": sents}, ensure_ascii=False, indent=1), "utf-8")
    print(f"{out}  {period * a.repeat:.0f}s  {len(spans)} khối")


if __name__ == "__main__":
    main()
