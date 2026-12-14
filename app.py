"""AutoClip – giao diện web (Gradio). Chạy: python app.py  (hoặc nhấp đúp run.bat / run.sh)"""

from __future__ import annotations

import os
import queue
import threading
import time
import traceback

os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")  # không gửi thống kê ra ngoài

import gradio as gr

import pipeline
from download import VIDEO_EXTS, fetch_title, is_url
from subtitles import LANGUAGES, MODELS
from utils import AutoClipError, configure_console_utf8, open_folder

LANG_CHOICES = [(f"{name} ({code})" if code != "auto" else name, code) for code, name in LANGUAGES.items()]
POS_CHOICES = [("Dưới", "bottom"), ("Giữa", "middle"), ("Trên", "top")]
VSTYLE_CHOICES = [("Thêm nền mờ (blur)", "blur"), ("Cắt giữa (crop)", "crop")]
MODE_CHOICES = [("Theo số phần", "parts"), ("Theo số phút mỗi phần", "minutes")]

CSS = """
#logbox textarea {font-family: Consolas, Menlo, monospace; font-size: 13px;}
#title-row {align-items: end;}
"""


def get_title(url, local_file, cookies):
    try:
        if local_file:
            return os.path.splitext(os.path.basename(local_file))[0]
        if url and is_url(url):
            return fetch_title(url, cookies or None)
        if url and os.path.isfile(url.strip().strip('"')):
            return os.path.splitext(os.path.basename(url.strip().strip('"')))[0]
        raise gr.Error("Hãy dán link video hoặc chọn file trước.")
    except AutoClipError as e:
        raise gr.Error(str(e))


def process(url, local_file, cookies, mode, parts, minutes, lang, model, burn, font_size, sub_pos,
            vertical, vstyle, title, progress=gr.Progress()):
    source = local_file or (url or "").strip()
    opts = pipeline.Options(
        source=source, mode=mode, value=int(parts) if mode == "parts" else float(minutes),
        lang=lang, model=model, subtitles=True, burn=bool(burn), font_size=int(font_size),
        sub_position=sub_pos, vertical=bool(vertical), vertical_style=vstyle, title=title or "",
        cookies=cookies or None, make_zip=True,
    )

    logs: list[str] = []
    q: queue.Queue = queue.Queue()
    state = {"frac": 0.0, "msg": "Bắt đầu", "result": None, "error": None}

    def log(msg):
        q.put(msg)

    def prog(frac, msg):
        state["frac"], state["msg"] = frac, msg

    def worker():
        try:
            state["result"] = pipeline.run(opts, log=log, progress=prog)
        except AutoClipError as e:
            state["error"] = str(e)
        except Exception as e:  # lỗi ngoài dự kiến: in chi tiết để dễ báo lỗi
            state["error"] = f"Lỗi không mong muốn: {e}\n\n{traceback.format_exc()}"

    th = threading.Thread(target=worker, daemon=True)
    th.start()
    progress(0, desc="Bắt đầu")
    while th.is_alive() or not q.empty():
        changed = False
        while not q.empty():
            logs.append(q.get())
            changed = True
        progress(state["frac"], desc=state["msg"])
        if changed:
            yield "\n".join(logs), gr.update(), gr.update(), gr.update(), gr.update()
        time.sleep(0.3)
    th.join()

    if state["error"]:
        logs.append("\n❌ LỖI: " + state["error"])
        yield "\n".join(logs), gr.update(), gr.update(), gr.update(), "❌ " + state["error"].splitlines()[0][:300]
        raise gr.Error(state["error"].splitlines()[0][:300])

    res: pipeline.Result = state["result"]
    gallery = [(str(p), p.stem) for p in res.thumbs]
    yield ("\n".join(logs), gallery, str(res.zip_path) if res.zip_path else None, str(res.folder),
           f"✅ Hoàn tất {len(res.videos)} phần. Kết quả nằm trong: {res.folder}")


def do_open(folder):
    folder = folder or str(pipeline.DEFAULT_OUTPUT)
    os.makedirs(folder, exist_ok=True)
    try:
        open_folder(folder)
    except Exception as e:
        raise gr.Error(f"Không mở được thư mục: {e}")
    return gr.update()


def build_ui() -> gr.Blocks:
    with gr.Blocks(title="AutoClip") as demo:
        gr.Markdown("# 🎬 AutoClip\nTải video → chia phần → phụ đề tự động → thumbnail. "
                    "Chỉ cần dán link hoặc chọn file rồi bấm **Bắt đầu**.")
        with gr.Row():
            with gr.Column(scale=3):
                url = gr.Textbox(label="Link video (YouTube, TikTok, Facebook, Instagram, X...)",
                                 placeholder="https://... (hoặc dán đường dẫn file trên máy)")
                with gr.Row():
                    local_file = gr.File(label="… hoặc chọn file video trên máy (mp4, mkv, mov...)",
                                         type="filepath")
                    cookies = gr.File(label="File cookies.txt (tuỳ chọn, cho video cần đăng nhập)",
                                      type="filepath", file_types=[".txt"])
                with gr.Row(elem_id="title-row"):
                    title = gr.Textbox(label="Tiêu đề trên thumbnail (để trống = tự lấy tiêu đề video gốc)",
                                       scale=4)
                    btn_title = gr.Button("Lấy tiêu đề gốc", scale=1)
            with gr.Column(scale=2):
                mode = gr.Radio(MODE_CHOICES, value="parts", label="Cách chia video")
                with gr.Row():
                    parts = gr.Number(value=5, minimum=1, maximum=100, precision=0, label="Số phần")
                    minutes = gr.Number(value=3, minimum=0.25, maximum=600, step=0.5, label="Số phút mỗi phần",
                                        visible=False)
                with gr.Row():
                    lang = gr.Dropdown(LANG_CHOICES, value="vi", label="Ngôn ngữ giọng nói")
                    model = gr.Dropdown(MODELS, value="small", label="Model nhận dạng",
                                        info="tiny/base: nhanh • small: cân bằng • medium: chính xác, chậm")
        with gr.Accordion("Phụ đề & khung hình", open=True):
            with gr.Row():
                burn = gr.Checkbox(value=False, label="Đốt phụ đề cứng vào video (file .srt luôn được xuất)")
                font_size = gr.Slider(8, 40, value=16, step=1, label="Cỡ chữ phụ đề")
                sub_pos = gr.Radio(POS_CHOICES, value="bottom", label="Vị trí phụ đề")
            with gr.Row():
                vertical = gr.Checkbox(value=False, label="Khung dọc 9:16 (TikTok / Reels / Shorts)")
                vstyle = gr.Radio(VSTYLE_CHOICES, value="blur", label="Kiểu khung dọc")

        btn = gr.Button("▶ Bắt đầu", variant="primary", size="lg")
        status = gr.Textbox(label="Trạng thái", value="Sẵn sàng", interactive=False, lines=2, elem_id="status")
        log = gr.Textbox(label="Tiến trình", lines=14, max_lines=30, autoscroll=True, elem_id="logbox",
                         interactive=False)
        gallery = gr.Gallery(label="Thumbnail các phần", columns=4, height="auto", object_fit="contain")
        with gr.Row():
            zip_file = gr.File(label="Tải toàn bộ kết quả (ZIP)", interactive=False)
            with gr.Column():
                folder = gr.Textbox(label="Thư mục kết quả", interactive=False)
                btn_open = gr.Button("📂 Mở thư mục kết quả")

        mode.change(lambda m: (gr.update(visible=m == "parts"), gr.update(visible=m == "minutes")),
                    mode, [parts, minutes])
        btn_title.click(get_title, [url, local_file, cookies], title)
        btn.click(process, [url, local_file, cookies, mode, parts, minutes, lang, model, burn, font_size,
                            sub_pos, vertical, vstyle, title], [log, gallery, zip_file, folder, status],
                  concurrency_limit=1, show_progress_on=[status])
        btn_open.click(do_open, folder, None)
    return demo


def main():
    configure_console_utf8()
    os.makedirs(pipeline.DEFAULT_OUTPUT, exist_ok=True)
    demo = build_ui()
    demo.queue().launch(
        inbrowser=os.environ.get("AUTOCLIP_NO_BROWSER") != "1",
        server_name="127.0.0.1",
        server_port=int(os.environ.get("AUTOCLIP_PORT", 7860)),
        allowed_paths=[str(pipeline.DEFAULT_OUTPUT)],
        css=CSS,
    )


if __name__ == "__main__":
    main()
