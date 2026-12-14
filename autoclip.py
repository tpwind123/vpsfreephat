"""AutoClip – chế độ dòng lệnh (CLI).

Ví dụ:
  python autoclip.py "https://www.youtube.com/watch?v=..." --parts 5
  python autoclip.py "https://..." --minutes 3 --lang vi --burn --vertical
  python autoclip.py "D:\\Video\\bai giang.mp4" --parts 4 --title "Bài giảng số 1"
  python autoclip.py            (không có tham số → mở giao diện web)
"""

from __future__ import annotations

import argparse
import sys

from utils import AutoClipError, configure_console_utf8


def build_parser() -> argparse.ArgumentParser:
    from subtitles import LANGUAGES, MODELS
    p = argparse.ArgumentParser(
        prog="autoclip",
        description="AutoClip: tải video, chia thành nhiều phần, tạo phụ đề & thumbnail tự động.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__.split("Ví dụ:", 1)[1] if __doc__ else None,
    )
    p.add_argument("source", nargs="?", help="Link video (YouTube, TikTok, Facebook, ...) hoặc đường dẫn file video")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--parts", type=int, help="Chia thành N phần bằng nhau")
    g.add_argument("--minutes", type=float, help="Mỗi phần dài M phút (phần cuối lấy phần dư)")
    p.add_argument("--lang", default="vi", help=f"Ngôn ngữ giọng nói ({', '.join(LANGUAGES)}). Mặc định: vi")
    p.add_argument("--model", default="small", choices=MODELS, help="Model Whisper. Mặc định: small")
    p.add_argument("--no-subs", action="store_true", help="Không tạo phụ đề")
    p.add_argument("--burn", action="store_true", help="Đốt phụ đề cứng vào video")
    p.add_argument("--font-size", type=int, default=16, help="Cỡ chữ phụ đề khi đốt (mặc định 16)")
    p.add_argument("--sub-pos", default="bottom", choices=["bottom", "middle", "top"], help="Vị trí phụ đề")
    p.add_argument("--vertical", action="store_true", help="Xuất khung dọc 9:16 (TikTok/Reels/Shorts)")
    p.add_argument("--vertical-style", default="blur", choices=["blur", "crop"],
                   help="Khung dọc: blur = thêm nền mờ, crop = cắt giữa. Mặc định: blur")
    p.add_argument("--title", default="", help="Tiêu đề in trên thumbnail (mặc định lấy tiêu đề video)")
    p.add_argument("--cookies", help="Đường dẫn file cookies.txt (cho video cần đăng nhập)")
    p.add_argument("--out", default=None, help="Thư mục chứa kết quả (mặc định: ./output)")
    p.add_argument("--no-silence", action="store_true", help="Không dời điểm cắt về chỗ im lặng")
    p.add_argument("--no-thumbs", action="store_true", help="Không tạo thumbnail")
    p.add_argument("--zip", action="store_true", help="Nén toàn bộ kết quả thành file ZIP")
    p.add_argument("--gui", action="store_true", help="Mở giao diện web")
    return p


def main(argv: list[str] | None = None) -> int:
    configure_console_utf8()
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.gui or not args.source:
        import app
        app.main()
        return 0

    if args.parts is None and args.minutes is None:
        parser.error("Cần chọn cách chia: --parts N hoặc --minutes M")

    import pipeline
    opts = pipeline.Options(
        source=args.source,
        mode="parts" if args.parts is not None else "minutes",
        value=args.parts if args.parts is not None else args.minutes,
        lang=args.lang, model=args.model, subtitles=not args.no_subs, burn=args.burn,
        font_size=args.font_size, sub_position=args.sub_pos, vertical=args.vertical,
        vertical_style=args.vertical_style, title=args.title, cookies=args.cookies,
        output_dir=args.out or str(pipeline.DEFAULT_OUTPUT), snap_silence=not args.no_silence,
        thumbnails=not args.no_thumbs, make_zip=args.zip,
    )

    last = [-1]

    def progress(frac: float, msg: str):
        pct = int(frac * 100)
        if pct != last[0] and pct % 5 == 0:
            last[0] = pct
            bar = "█" * (pct // 4) + "░" * (25 - pct // 4)
            print(f"   [{bar}] {pct:3d}%  {msg}", flush=True)

    try:
        res = pipeline.run(opts, log=lambda m: print(m, flush=True), progress=progress)
    except AutoClipError as e:
        print("\n❌ LỖI: " + str(e), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nĐã huỷ.", file=sys.stderr)
        return 130
    if res.zip_path:
        print(f"   File ZIP: {res.zip_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
