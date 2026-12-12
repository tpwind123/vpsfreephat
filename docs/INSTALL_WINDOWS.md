# Hướng dẫn cài đặt trên Windows (cho người không chuyên)

Bạn không cần biết lập trình. Chỉ cần làm theo từng bước. Bước 1–4 là bắt buộc. Bước 5–6 là tùy chọn, chỉ cần khi máy có GPU NVIDIA và bạn muốn dùng AI.

## Bước 0 – Kiểm tra máy

Tối thiểu: Windows 10/11 64-bit, RAM 8 GB, ổ trống 10 GB (chỉ dùng Photo Motion Video).
Để dùng AI: GPU **NVIDIA** từ 8 GB VRAM trở lên (khuyến nghị 12 GB+), RAM 16 GB+, ổ trống 40 GB+.

Bạn có thể nhấp đúp `check_hardware.bat` (sau khi cài Python) để xem máy chạy được những gì.

## Bước 1 – Cài Python

1. Vào <https://www.python.org/downloads/> và tải **Python 3.12**.
2. Chạy file cài. **Bắt buộc tick ô “Add python.exe to PATH”**, rồi bấm *Install Now*.

## Bước 2 – Cài Node.js

1. Vào <https://nodejs.org/> và tải bản **LTS**.
2. Chạy file cài với các tùy chọn mặc định.

> Nếu máy có **winget** (Windows 11 có sẵn), `setup.bat` sẽ hỏi bạn có muốn tự cài Python, Node.js và FFmpeg không. Cài xong, hãy **đóng cửa sổ và chạy lại `setup.bat`**.

## Bước 3 – Chạy setup.bat

1. Giải nén hoặc tải thư mục ứng dụng về, ví dụ `D:\AffiliateStudio`. Nên tránh đường dẫn có dấu tiếng Việt hoặc quá dài.
2. Nhấp đúp **`setup.bat`** và chờ 3–10 phút (tùy tốc độ mạng).
3. Nếu thiếu FFmpeg, script sẽ hỏi có cài bằng winget không. Bạn cũng có thể tự cài: tải bản *release essentials* ở <https://www.gyan.dev/ffmpeg/builds/>, giải nén sao cho có file `tools\ffmpeg\bin\ffmpeg.exe` trong thư mục ứng dụng.
4. Cuối cùng script in ra bảng kiểm tra cấu hình máy.

## Bước 4 – Mở ứng dụng

- Nhấp đúp **`START.bat`**. Trình duyệt sẽ tự mở <http://127.0.0.1:8000>.
- **Giữ cửa sổ đen mở** trong lúc dùng. Đóng cửa sổ này là ứng dụng tắt.
- Lần đầu sử dụng, hãy vào **Hardware Check** và bấm **Kiểm tra cấu hình ngay**.

Đến đây bạn đã tạo được **Photo Motion Video**. Các bước: Model Studio (thêm người mẫu) → Product Library (thêm sản phẩm) → Virtual Try-On (tải ảnh Master Frame lên) → Video Generator.

## Bước 5 (tùy chọn) – Virtual Try-On bằng FASHN VTON

Chỉ áp dụng khi có GPU NVIDIA ≥ 8 GB.

1. Cập nhật **driver NVIDIA** mới nhất tại <https://www.nvidia.com/Download/index.aspx>.
2. Đọc phần giấy phép của FASHN VTON trong **Model Manager**. Model này có thành phần chỉ cho phép dùng phi thương mại, xem [MODELS_AND_LICENSES.md](MODELS_AND_LICENSES.md).
3. Nhấp đúp `engines\install_fashn_vton.bat`. Script sẽ kiểm tra GPU, hiển thị giấy phép và những gì sẽ tải (khoảng 6–8 GB), rồi **chờ bạn gõ `DONG Y`** mới bắt đầu tải.
4. Mở ứng dụng → Model Manager → FASHN VTON. Tick xác nhận giấy phép rồi bấm **Kiểm tra model**.

## Bước 6 (tùy chọn) – ComfyUI cho AI Video (Wan 2.2)

1. Tải **ComfyUI Portable cho Windows (NVIDIA)** từ trang chính thức <https://github.com/comfyanonymous/ComfyUI/releases> và giải nén.
2. Chạy `run_nvidia_gpu.bat` trong thư mục ComfyUI. Giữ cửa sổ đó mở.
3. Trong ứng dụng, vào **Settings**:
   - *Địa chỉ ComfyUI*: `http://127.0.0.1:8188`
   - *Thư mục ComfyUI*: ví dụ `D:\ComfyUI_windows_portable`
   - Bấm **Lưu cài đặt**, rồi bấm **Chạy thử workflow kiểm tra kết nối**. Workflow test chỉ dùng node có sẵn và không cần model.
4. Vào **Model Manager** → *Wan 2.2 TI2V 5B* → **Xem dung lượng & tải**. Ứng dụng hiển thị 3 file (khoảng 17 GB) cùng dung lượng ổ trống. Bạn bấm xác nhận thì mới tải về đúng thư mục `models` của ComfyUI.
5. Bấm **Kiểm tra model** để ứng dụng so workflow với ComfyUI (đủ node, đủ file).

> Nếu ComfyUI thiếu node, hãy cập nhật ComfyUI bằng `update\update_comfyui.bat` trong bản Portable.

## Cập nhật ứng dụng

Thay thư mục code bằng bản mới, nhưng **giữ lại `data\`, `engines\`, `tools\` và `.env`**, rồi chạy lại `setup.bat`. Database được sao lưu tự động trước khi nâng cấp.

## Gỡ cài đặt

Tắt ứng dụng rồi xóa cả thư mục. Dữ liệu của bạn nằm trong `data\`, hãy sao chép ra nơi khác nếu muốn giữ.
