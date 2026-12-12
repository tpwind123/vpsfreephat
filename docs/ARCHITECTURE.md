# Kiến trúc – AI Affiliate Video Studio Pro

## 1. Nguyên tắc thiết kế

| Nguyên tắc | Cách thực hiện |
|---|---|
| Local AI First | AI chạy bằng ComfyUI hoặc engine Python cục bộ. Không gọi API thương mại, không cần API key. |
| Dữ liệu ở trên máy | Toàn bộ dữ liệu nằm trong `data/` (SQLite và file). Backend chỉ nghe ở `127.0.0.1`. Ứng dụng không có telemetry. |
| Không tải model khi chưa được phép | Phải qua 3 bước: kiểm tra phần cứng → kiểm tra giấy phép (license gate) → người dùng xác nhận (`confirm: true`). Chỉ tải từ `huggingface.co` và `github.com`. |
| Không có kết quả giả | Module chưa có model thì trả lỗi "CHƯA ĐƯỢC CẤU HÌNH" và không tạo ảnh hay video. QC chưa có thì để `NOT_CHECKED`. Ứng dụng không bịa điểm số. |
| Ghi nhãn trung thực | Mọi video đều có `kind = photo_motion | ai_generated` kèm nhãn hiển thị riêng. Master Frame ghi rõ nguồn là `ai_tryon` hay `manual_upload`. |
| Dễ dùng cho người không chuyên | Có file `.bat` nhấp đúp, giao diện tiếng Việt, và trang Hướng dẫn trong ứng dụng. |

## 2. Sơ đồ tổng thể

```
 Trình duyệt (http://127.0.0.1:8000)
        │  giao diện Next.js (file tĩnh) + gọi /api/*
        ▼
 ┌─────────────────────────── Backend FastAPI (1 tiến trình) ───────────────────────────┐
 │ API routers: talents, products, media, tryon, videos, jobs, models, system           │
 │ Services: hardware · model_catalog · downloader · workflows · comfyui_client         │
 │           tryon_service · video_service · ffmpeg · storage · settings                │
 │ JobManager (luồng nền): hàng đợi lưu trong SQLite, 2 nhóm tài nguyên gpu / cpu       │
 └──────────┬──────────────────────┬──────────────────────┬────────────────────────────┘
            │ SQLite (WAL)         │ subprocess           │ HTTP + WebSocket
            ▼                      ▼                      ▼
     data/studio.db        FFmpeg / ffprobe        ComfyUI (127.0.0.1:8188)
     data/storage/*        FASHN VTON runner       (người dùng tự cài, tự mở)
     data/backups/*        (venv riêng trong engines/fashn_vton)
```

Next.js được build bằng `output: "export"` thành file tĩnh. FastAPI phục vụ các file này cùng cổng với API, nên người dùng không cần chạy Node.js khi sử dụng. Node.js chỉ cần lúc build.

## 3. Backend

- **FastAPI + Uvicorn**. Lệnh `python -m app.main` ghi `.app.pid`, kiểm tra cổng đã bị chiếm chưa rồi chạy server.
- **SQLAlchemy 2 + Alembic**. Khi khởi động, `run_migrations()` tự sao lưu `studio.db` vào `data/backups/` *trước khi* nâng cấp schema. Có API sao lưu thủ công.
- **Cấu hình**: `.env` (tiền tố `AAVS_`) dành cho thông số hệ thống. Bảng `settings` (chỉnh trong trang Settings) dành cho đường dẫn ComfyUI/FFmpeg, chế độ hiệu năng, số job GPU/CPU chạy song song, chế độ thương mại...
- **Lưu file** (`services/storage.py`): mọi đường dẫn đều tương đối so với `data/storage` và bị chặn path traversal. Ảnh được kiểm tra định dạng thật, xoay theo EXIF và mã hóa lại để xóa metadata như GPS.

### Bảng dữ liệu chính

`projects`, `talents` + `identity_profiles`, `products` + `product_reference_profiles`, `reference_images`, `generated_images`, `master_frames`, `jobs`, `generated_videos` + `video_scenes`, `quality_reports`, `model_configurations`, `workflow_configurations`, `settings`, `usage_logs`.

### Hàng đợi tác vụ (`services/jobs.py`)

- Job được lưu trong SQLite, nên vẫn còn sau khi tắt máy. Job đang chạy dở khi tắt sẽ được đánh dấu là bị gián đoạn để người dùng chạy lại.
- Có 2 nhóm tài nguyên: `gpu` (mặc định 1 job một lúc, để tránh tràn VRAM) và `cpu` (mặc định 2). Số lượng chỉnh trong Settings.
- Thao tác: hủy (dừng ffmpeg, gửi interrupt cho ComfyUI, kill runner), tạm dừng (chỉ áp dụng cho job đang chờ), tiếp tục, chạy lại.
- Các loại job: `video.photo_motion` (cpu), `video.ai_i2v` (gpu), `tryon.generate` (gpu), `comfyui.connection_test` (gpu), `model.test` (gpu), `model.download` (cpu).
- Dựng video theo từng cảnh, và mỗi cảnh được cache theo chữ ký tham số. Khi chạy lại, chỉ dựng lại những cảnh lỗi hoặc đã thay đổi.

### Engine AI

| Engine | Cách gọi | Ghi chú |
|---|---|---|
| ComfyUI | HTTP `/prompt`, `/history`, `/view`, `/upload/image`, `/interrupt`, `/free` và WebSocket `/ws` để lấy tiến độ | Workflow ở định dạng API kèm *bindings* (tên logic → node/field). Trước khi chạy, ứng dụng so workflow với `/object_info` để phát hiện node hoặc model bị thiếu. |
| FASHN VTON v1.5 | `runners/fashn_vton_runner.py` chạy bằng Python trong `engines/fashn_vton/venv`, trao đổi dữ liệu qua JSON-lines | Môi trường riêng giúp PyTorch CUDA không xung đột với backend. Có `--self-test`. |
| FFmpeg | subprocess với `-progress pipe:1` | zoompan có easing, nền mờ khi ảnh lệch tỉ lệ, chữ và logo dựng bằng Pillow (hiển thị đúng tiếng Việt), xfade, trộn nhạc và giọng đọc, faststart. |

## 4. Frontend

Next.js 16 + React 19 + TypeScript + Tailwind 4, với component theo phong cách shadcn được viết trực tiếp trong `src/components/ui`. Các trang chính:

Dashboard, Tạo video (One Click), Virtual Try-On, Model Studio, Product Library, AI Motion, Video Generator, Video Editor/Bulk/Campaign (Phase 3, có ghi rõ), Video Analytics (chỉ hiển thị số liệu thật), Model Manager, Hardware Check, Settings, Thư viện video, Tác vụ, Hướng dẫn.

## 5. Luồng tạo video

```
Ảnh người mẫu + ảnh sản phẩm
   │ (xác nhận quyền dùng ảnh)
   ▼
Virtual Try-On ──(máy không chạy được?)──► tải lên ảnh người mẫu ĐÃ mặc sản phẩm
   │  (FASHN VTON / workflow ComfyUI)            (ghi nhãn "không phải AI Try-On")
   ▼
Chọn Master Reference Frame (xác nhận)
   ▼
Video Generator
   ├─ Photo Motion Video (FFmpeg): chạy trên mọi máy
   └─ AI Generated Video (Wan 2.2 I2V qua ComfyUI): cần GPU
   ▼
MP4 + ảnh thumbnail → Thư viện video (tải về / xóa)
```

## 6. Đánh giá phần cứng (`services/hardware.py`)

Ứng dụng đo phần cứng thật mà không đoán: `nvidia-smi` (GPU, VRAM, driver, CUDA), `psutil` hoặc API Windows (RAM), registry (tên CPU), PowerShell `Win32_VideoController` (GPU AMD/Intel), `shutil.disk_usage` (ổ đĩa). Giá trị nào không đọc được thì hiển thị "không xác định".

| Nhóm | VRAM NVIDIA | Gợi ý |
|---|---|---|
| `cpu_only` | không có | Photo Motion, Master Frame tự tải lên |
| `gpu_low` | < 6 GB | Như trên |
| `gpu_entry` | 6–8 GB | Try-On (chậm) |
| `gpu_mid` | 8–12 GB | Try-On, Wan 2.2 5B (độ phân giải thấp) |
| `gpu_high` | 12–20 GB | Try-On, Wan 2.2 5B |
| `gpu_ultra` | ≥ 20 GB | Tất cả |

Từng model trong danh mục được đánh giá `compatible / limited / incompatible` dựa trên VRAM, RAM và ổ đĩa.

## 7. Bảo mật

- Backend chỉ nghe ở `127.0.0.1`. CORS chỉ cho phép dev server ở localhost:3000.
- Frontend không lưu API key. Phase 1 không dùng key nào.
- Upload bị giới hạn dung lượng và số pixel. Ứng dụng kiểm tra định dạng thật và chỉ nhận âm thanh có đuôi nằm trong danh sách cho phép (đồng thời kiểm tra bằng ffprobe).
- File chỉ được phục vụ trong phạm vi `data/storage`.
- Trình tải model chỉ chấp nhận host trong danh sách cho phép, rồi kiểm tra SHA-256 với giá trị Hugging Face công bố.

## 8. Lộ trình

| Phase | Nội dung | Trạng thái |
|---|---|---|
| 1 | UI, Dashboard, upload, Hardware Check, ComfyUI, Model Manager, Try-On, Master Frame, Photo Motion, MP4 | Đã triển khai |
| 2 | Face Consistency Validator (OpenCV YuNet + SFace, giấy phép MIT/Apache), Product Consistency, Quality Control, AI Motion nâng cao | Chưa làm (UI có ghi rõ) |
| 3 | Script Writer, TTS tiếng Việt offline (Piper, cần xem giấy phép), Video Editor, Bulk, Campaign | Chưa làm |
| 4 | Analytics nâng cao, tối ưu hiệu năng | Chưa làm |
