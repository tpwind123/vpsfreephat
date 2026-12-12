# Xử lý sự cố

Log của ứng dụng nằm ở `data\logs\backend.log`. Khi nhờ người khác hỗ trợ, hãy gửi kèm file này (kiểm tra trước để chắc trong đó không có thông tin riêng tư).

## Cài đặt

| Hiện tượng | Cách xử lý |
|---|---|
| `setup.bat` báo thiếu Python dù đã cài | Lúc cài Python chưa tick “Add python.exe to PATH”. Hãy chạy lại file cài Python → *Modify* → bật *Add Python to environment variables*. Hoặc cài bằng winget khi setup hỏi. |
| Gõ `python` mở ra Microsoft Store | Vào Settings → Apps → *App execution aliases* và tắt `python.exe` / `python3.exe`. |
| Báo thiếu Node.js / phiên bản cũ | Cần Node.js **20.9 trở lên**. Cài bản LTS ở nodejs.org. |
| `npm ci` lỗi mạng | Kiểm tra Internet hoặc proxy công ty, rồi chạy lại `setup.bat`. |
| pip lỗi “Microsoft Visual C++ required” | Hãy dùng Python 3.12 (đã có sẵn bản dựng cho mọi thư viện). |
| Vừa cài bằng winget xong mà setup vẫn báo thiếu | Đóng cửa sổ và mở lại `setup.bat`, vì Windows chỉ nhận PATH mới ở cửa sổ mới. |

## Chạy ứng dụng

| Hiện tượng | Cách xử lý |
|---|---|
| “Cổng 8000 đang được dùng” | Có thể ứng dụng đang chạy rồi: mở <http://127.0.0.1:8000>. Nếu không phải, chạy `stop.bat`, hoặc đổi `AAVS_PORT` trong `.env`. |
| Trình duyệt không tự mở | Tự mở <http://127.0.0.1:8000>. |
| Trang trắng / “Giao diện chưa được build” | Chạy lại `setup.bat` (cần Node.js). |
| Windows Defender hỏi quyền mạng | Ứng dụng chỉ nghe ở 127.0.0.1. Bạn có thể chọn *Private networks* hoặc *Cancel*, ứng dụng vẫn chạy bình thường. |

## Video (FFmpeg)

| Hiện tượng | Cách xử lý |
|---|---|
| “FFmpeg CHƯA ĐƯỢC CẤU HÌNH” | Cài FFmpeg (xem INSTALL_WINDOWS.md), rồi khởi động lại ứng dụng. Hoặc trong Settings, nhập đường dẫn tới `ffmpeg.exe` hoặc thư mục chứa nó. |
| Dựng video chậm | Chọn chất lượng *Nháp* hoặc *Tiêu chuẩn*, thời lượng ngắn hơn. Photo Motion chạy bằng CPU. |
| Chữ tiếng Việt hiển thị lỗi | Ứng dụng dùng font Segoe UI / Arial của Windows. Hãy kiểm tra máy còn các font này. |
| Một cảnh bị lỗi | Bấm **Thử lại** ở trang Tác vụ. Các cảnh đã dựng xong sẽ không bị dựng lại. |

## Virtual Try-On / FASHN VTON

| Hiện tượng | Cách xử lý |
|---|---|
| “Virtual Try-On CHƯA ĐƯỢC CẤU HÌNH” | Máy chưa có engine Try-On. Dùng phương án *tải lên ảnh người mẫu đã mặc sản phẩm*, hoặc cài FASHN VTON (cần GPU NVIDIA ≥ 8 GB). |
| “CẦN XÁC NHẬN GIẤY PHÉP” | Vào Model Manager, đọc giấy phép rồi tick xác nhận. |
| Hết bộ nhớ GPU (CUDA out of memory) | Đóng các ứng dụng khác đang dùng GPU (game, ComfyUI), giảm *Số phiên bản* xuống 1, hoặc chọn chế độ *Tiết kiệm* trong Settings. |
| Tự kiểm tra báo PyTorch không thấy GPU | Cập nhật driver NVIDIA rồi chạy lại `engines\install_fashn_vton.bat`. |
| Script cài bị ngắt giữa chừng | Chạy lại. Các bước đã xong sẽ được bỏ qua nhanh. |

## ComfyUI / AI Video

| Hiện tượng | Cách xử lý |
|---|---|
| “Không kết nối được ComfyUI” | Mở ComfyUI (`run_nvidia_gpu.bat`) và kiểm tra địa chỉ trong Settings (mặc định `http://127.0.0.1:8188`). |
| Kiểm tra workflow báo thiếu node | Cập nhật ComfyUI (bản Portable: `update\update_comfyui.bat`). |
| Báo thiếu file model | Tải model trong Model Manager, hoặc kiểm tra *Thư mục ComfyUI* trong Settings đã trỏ đúng thư mục chứa `models`. |
| Nhập workflow báo “định dạng UI” | Trong ComfyUI, mở menu Workflow → **Export (API)**, rồi nhập file đó. |
| Video AI rất chậm | Trên GPU 8–12 GB, một cảnh 5 giây có thể mất nhiều phút. Hãy giảm số cảnh hoặc độ phân giải. |

## Dữ liệu

- Sao lưu database: **Settings → Sao lưu database ngay**. File sao lưu nằm ở `data\backups\`.
- Khôi phục: tắt ứng dụng, chép file sao lưu đè lên `data\studio.db`, rồi mở lại.
- Xóa ảnh hoặc video: dùng nút Xóa trong ứng dụng. File sẽ bị xóa khỏi ổ đĩa.
