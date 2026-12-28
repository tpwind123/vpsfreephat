# Thành phần bên thứ ba

## Đi kèm trong bộ cài

| Thành phần | Giấy phép | Ghi chú |
|---|---|---|
| FFmpeg 7.1.1 (bản "essentials" của gyan.dev) | **GPL-3.0** | Chạy như chương trình riêng, không liên kết vào ứng dụng. Khi phân phối bộ cài phải kèm giấy phép và cách lấy mã nguồn: <https://ffmpeg.org/download.html>, <https://www.gyan.dev/ffmpeg/builds/> |
| OCR: PP-OCRv5 (det) và bản rec tiếng Việt của dekthedev, tinh chỉnh từ `latin_PP-OCRv5_mobile_rec` | Apache-2.0 | ONNX |
| YuNet (nhận diện khuôn mặt) | MIT | ONNX, từ OpenCV Zoo |
| Phông Be Vietnam Pro | OFL-1.1 | `backend/aivc/assets/fonts/OFL.txt` |
| faster-whisper, CTranslate2, ONNX Runtime, FastAPI, Pydantic, SQLAlchemy, Alembic | MIT | |
| OpenCV, tokenizers | Apache-2.0 | |
| PySceneDetect, NumPy, Uvicorn, HTTPX, psutil, PyAV | BSD-3-Clause | Gói PyAV chứa thư viện FFmpeg riêng |
| Tauri | MIT / Apache-2.0 | |
| React, React Router, Zustand, TanStack Query, Tailwind CSS | MIT | |
| Lucide | ISC | |

## Người dùng tự tải trong Model AI

| Model | Giấy phép |
|---|---|
| Whisper (bản CTranslate2 của Systran và mobiuslabs) | MIT |
| YOLOX-S | Apache-2.0 |
| SigLIP2 | Apache-2.0 |
| CUDA Runtime (cuBLAS, cuDNN) | Độc quyền NVIDIA, tải thẳng từ gói NVIDIA công bố trên PyPI |

Dự án không dùng Ultralytics YOLO vì giấy phép AGPL-3.0 buộc phải mở mã nguồn cả ứng dụng khi phân phối.

## Chỉ dùng khi kiểm thử

Giọng đọc Piper `vi_VN-vais1000-medium` và ảnh chân dung phi hành gia Eileen Collins của NASA (phạm vi công cộng).
