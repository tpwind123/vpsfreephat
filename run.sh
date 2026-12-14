#!/usr/bin/env bash
# AutoClip - chạy giao diện trên macOS / Linux:  bash run.sh   (hoặc nhấp đúp run.command trên macOS)
cd "$(dirname "$0")" || exit 1

pause_exit() { echo; read -r -p "Nhấn Enter để đóng..." _; exit 1; }

# 1. Tìm Python 3.10+
PY=""
for c in python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info>=(3,10) else 1)' 2>/dev/null; then
    PY="$c"; break
  fi
done
if [ -z "$PY" ]; then
  echo "[LỖI] Chưa có Python 3.10 trở lên."
  echo "  Cách 1: tải tại https://www.python.org/downloads/ (bản macOS) rồi cài."
  echo "  Cách 2 (nếu có Homebrew):  brew install python@3.12"
  pause_exit
fi

# 2. Kiểm tra ffmpeg
if ! command -v ffmpeg >/dev/null 2>&1 || ! command -v ffprobe >/dev/null 2>&1; then
  echo "[LỖI] Chưa cài ffmpeg."
  echo "  1. Cài Homebrew (nếu chưa có): xem https://brew.sh"
  echo "  2. Chạy:  brew install ffmpeg"
  echo "  3. Chạy lại file này."
  pause_exit
fi

# 3. Môi trường ảo + thư viện (chỉ lần đầu hoặc khi requirements.txt thay đổi)
if [ ! -x ".venv/bin/python" ]; then
  echo "Đang tạo môi trường Python riêng cho AutoClip..."
  "$PY" -m venv .venv || { echo "[LỖI] Không tạo được môi trường ảo."; pause_exit; }
fi
if ! cmp -s requirements.txt .venv/installed.txt; then
  echo "Đang cài thư viện (lần đầu có thể mất 5-10 phút)..."
  .venv/bin/python -m pip install --upgrade pip
  .venv/bin/python -m pip install -r requirements.txt || { echo "[LỖI] Cài thư viện thất bại. Kiểm tra mạng rồi thử lại."; pause_exit; }
  cp requirements.txt .venv/installed.txt
fi

# 4. Chạy giao diện
echo
echo "Đang mở AutoClip trên trình duyệt (http://127.0.0.1:7860) ..."
echo "Giữ cửa sổ này mở trong khi dùng. Nhấn Ctrl+C để thoát."
exec .venv/bin/python app.py
