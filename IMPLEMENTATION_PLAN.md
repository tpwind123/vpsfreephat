# IMPLEMENTATION PLAN – AI Affiliate Video Cutter (Windows, local-first)

Mục tiêu trải nghiệm: mở phần mềm → đưa vào livestream 2–3 tiếng → AI lập danh sách clip **theo từng sản phẩm** → xem lại → xuất hàng loạt.

## 1. Kiểm tra môi trường (2026-12-28)

| Hạng mục | Kết quả | Hệ quả |
|---|---|---|
| Repository | Trống (chỉ README) | Dựng mới hoàn toàn |
| Máy phát triển | Linux x64, 4 CPU, 15 GB RAM, không GPU | Code viết đa nền tảng, chạy thử tại chỗ |
| Windows | Không có máy Windows nối vào phiên | Build + kiểm thử trên `windows-latest` của GitHub Actions |
| GPU/CUDA | Không có | Đường CPU được kiểm thử thật; đường CUDA chỉ kiểm thử được cơ chế fallback |
| Video livestream thật | Không có sẵn nguồn hợp pháp | Dùng video dựng có giọng tiếng Việt tổng hợp; cần chủ dự án chạy lại với video thật |

## 2. Quyết định kỹ thuật (có lý do)

| Chủ đề | Chọn | Lý do |
|---|---|---|
| Python | 3.12 | numpy 2.5 / av 19 không còn bản cho 3.11 |
| YOLO | **YOLOX-S ONNX** (Apache-2.0) | Ultralytics YOLO là AGPL-3.0, ràng buộc khi phân phối app; đồng thời tránh kéo theo PyTorch (~2 GB) |
| OCR | PP-OCRv5 det + **bản rec tinh chỉnh tiếng Việt** (ONNX, Apache-2.0) | Đo thực tế: PP-OCR gốc (v5 latin, v6) thiếu ~90 chữ có dấu, đọc "chống nắng" thành "chng nng". Bản Việt: CER 0,2 % trên bộ chữ in dựng sẵn |
| ASR | faster-whisper, chia khối ~5 phút, checkpoint mỗi khối | Không nạp cả audio 3 giờ; tiếp tục được giữa chừng |
| Embedding | SigLIP2 (ONNX int8, tùy chọn, đa ngữ) + fallback histogram | Hiểu tên sản phẩm tiếng Việt; không bắt buộc |
| Phân đoạn sản phẩm | HMM/Viterbi trên lời nói + OCR + vật thể + hình ảnh + chuyển cảnh | Có tính nhất quán thời gian và độ tin cậy giải thích được |
| Tác vụ nền | Mỗi job là **một tiến trình con** | Hết RAM/crash driver không kéo sập app; hủy là hủy thật; trả RAM/VRAM ngay |
| Thứ tự bước | **OCR chạy trước** nhận giọng nói (đề bài xếp ngược lại) | Chữ trên banner ("Anessa", "Lock&Lock") làm gợi ý từ vựng cho Whisper: WER trên video thử giảm từ 18,2 % xuống 15,3 % |
| Sidecar | PyInstaller **onedir** đặt trong resources | onefile phải giải nén lại mỗi lần chạy, và mỗi job là một lần chạy |
| Bảo mật | 127.0.0.1, cổng ngẫu nhiên, token mỗi phiên, kiểm tra Host/Origin | Trang web hay máy khác không gọi được backend |

## 3. Cấu trúc

```
backend/aivc/            API, jobs, pipeline, models, storage
backend/aivc/pipeline/   mỗi bước một module trong stages/
backend/tests/           unit + tích hợp + e2e
desktop/src/             React UI
desktop/src-tauri/       vỏ Tauri 2, quản lý vòng đời backend
scripts/                 build sidecar, dựng video thử, nghiệm thu
.github/workflows/       build + kiểm thử Windows
docs/TEST_REPORT.md      báo cáo kiểm thử
```

## 4. Các giai đoạn và tiêu chí nghiệm thu

| GĐ | Nội dung | Tiêu chí qua |
|---|---|---|
| 0 | Môi trường, chọn thư viện/model | Dependencies cài chung được; OCR đọc được dấu tiếng Việt |
| 1 | Lõi backend: DB+Alembic, settings, hardware, job manager, model manager, storage | Test đạt: retry/cancel/pause/resume, checksum, backup/restore |
| 2 | Pipeline: validate → … → crop | Chạy hết trên video thử ≥3 sản phẩm; resume không tính lại bước đã xong |
| 3 | Preview + export + phụ đề | MP4 H.264/AAC 9:16, SRT đồng bộ, đổi metadata không render lại |
| 4 | UI 10 màn hình | Thao tác đầu cuối bằng trình duyệt tự động |
| 5 | Tauri + PyInstaller + installer | Bộ cài chạy trên Windows, đi hết luồng, mở lại còn dự án |
| 6 | Nghiệm thu, đo hiệu năng video dài, báo cáo | `docs/TEST_REPORT.md`, ghi rõ giới hạn |

## 5. Trạng thái (2026-12-28)

| GĐ | Trạng thái | Bằng chứng |
|---|---|---|
| 0 | Xong | Mục 1 và 2 |
| 1 | Xong | `backend/tests/test_jobs.py`, `test_models_storage.py`, `test_api.py` |
| 2 | Xong | Đủ 4/4 sản phẩm trên bốn video dựng sẵn, sau khi sửa hai lỗi do video đối chứng lộ ra |
| 3 | Xong | `test_render_pipeline.py`, nghiệm thu mục 7–11 |
| 4 | Xong | `desktop/e2e/golden.cjs` |
| 5 | Xong | Job `ui` của workflow Windows: cài, chạy hết luồng, gỡ |
| 6 | **Còn một phần** | Đã có báo cáo; đang đo video dài. Còn thiếu: livestream thật, máy có GPU |

Chi tiết và giới hạn: [docs/TEST_REPORT.md](docs/TEST_REPORT.md).
