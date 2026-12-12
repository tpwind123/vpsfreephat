# AI Affiliate Video Studio Pro

Ứng dụng chạy **trên máy tính Windows của bạn** để tạo video Affiliate thời trang từ ảnh người mẫu và ảnh sản phẩm.

- **Local AI First**: không dùng API trả phí (Kling, Runway, Luma, ElevenLabs...). AI chạy bằng ComfyUI và các model mã nguồn mở trên máy bạn.
- **Ảnh và video nằm trên máy bạn.** Ứng dụng không tự gửi dữ liệu lên Internet. Bạn xóa ảnh hoặc video ngay trong ứng dụng.
- **Không tự tải model.** Ứng dụng kiểm tra cấu hình máy và giấy phép trước, rồi chỉ tải khi bạn bấm xác nhận.

> Trạng thái: **Phase 1 (MVP)**. Xem bảng “Tính năng hiện có” bên dưới. Phần nào chưa làm thì ghi rõ là chưa làm, không có nút giả.

---

## Cài đặt nhanh (Windows 10/11)

1. Cài **Python 3.12** từ <https://www.python.org/downloads/>. Khi cài, nhớ tick **“Add python.exe to PATH”**.
2. Cài **Node.js LTS** từ <https://nodejs.org/>. Bản này cần để build giao diện.
3. Tải thư mục ứng dụng về máy, ví dụ `D:\AffiliateStudio`. Nên tránh thư mục có dấu tiếng Việt.
4. Nhấp đúp **`setup.bat`**. Script sẽ cài thư viện, build giao diện, kiểm tra FFmpeg (nếu thiếu thì hỏi bạn có muốn cài bằng winget không) và kiểm tra cấu hình máy.
5. Nhấp đúp **`START.bat`**. Trình duyệt sẽ tự mở <http://127.0.0.1:8000>.
6. Muốn tắt ứng dụng thì đóng cửa sổ START, hoặc nhấp đúp **`stop.bat`**.

Hướng dẫn chi tiết, kèm cách cài ComfyUI và model AI: [docs/INSTALL_WINDOWS.md](docs/INSTALL_WINDOWS.md)
Nếu gặp lỗi: [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md)

| File | Dùng để |
|---|---|
| `setup.bat` | Cài đặt lần đầu (chạy lại để cập nhật) |
| `START.bat` | Mở ứng dụng |
| `stop.bat` | Tắt ứng dụng |
| `check_hardware.bat` | Kiểm tra máy chạy được model AI nào. Chạy được ngay khi mới cài Python |
| `engines\install_fashn_vton.bat` | (Tùy chọn) Cài engine Virtual Try-On FASHN VTON. Cần GPU NVIDIA ≥ 8 GB, và script sẽ hỏi bạn trước khi tải |

---

## Máy của bạn làm được gì?

| Cấu hình | Photo Motion Video (FFmpeg) | AI Virtual Try-On | AI Image-to-Video |
|---|---|---|---|
| Không có GPU NVIDIA | ✅ | ❌ (tự tải ảnh Master Frame lên thay thế) | ❌ |
| GPU NVIDIA 8 GB | ✅ | ⚠️ được (chậm) | ⚠️ được (chậm, độ phân giải thấp) |
| GPU NVIDIA 12–16 GB | ✅ | ✅ | ✅ (Wan 2.2 5B) |
| GPU NVIDIA 24 GB+ | ✅ | ✅ | ✅ (kể cả model lớn hơn) |

Trang **Hardware Check** trong ứng dụng (hoặc `check_hardware.bat`) cho biết chính xác máy bạn thuộc nhóm nào.

**Hai loại video được ghi nhãn riêng và không đánh đồng:**
- **Photo Motion Video**: hiệu ứng camera (zoom, lia) trên ảnh tĩnh, thêm chữ, logo và nhạc. Dựng bằng FFmpeg. **Đây không phải video AI.**
- **AI Generated Video**: model Image-to-Video (Wan 2.2 qua ComfyUI) tạo chuyển động thật. Cần GPU.

---

## Tính năng hiện có

| Tính năng | Trạng thái |
|---|---|
| Dashboard, thư viện người mẫu và sản phẩm, upload ảnh (kiểm tra định dạng, xóa metadata GPS) | ✅ Đã có, đã kiểm tra |
| Hardware Check (CPU, RAM, GPU, VRAM, CUDA, driver, ổ đĩa) và đánh giá model phù hợp | ✅ Đã có, đã kiểm tra |
| Model Manager: danh mục model, giấy phép, yêu cầu phần cứng, tải có xác nhận (chỉ huggingface.co và github.com, tải tiếp khi bị ngắt, kiểm tra SHA-256) | ✅ Đã có |
| Kết nối ComfyUI, kiểm tra workflow, nhập workflow của bạn | ✅ Đã kiểm tra với ComfyUI thật (chế độ CPU) |
| Virtual Try-On: FASHN VTON (engine riêng) hoặc workflow ComfyUI của bạn | ⚠️ Đã có code. **Chưa chạy thử trên GPU thật** |
| Master Reference Frame (từ ảnh AI hoặc ảnh tự tải lên, được ghi nhãn rõ ràng) | ✅ Đã có, đã kiểm tra |
| Photo Motion Video: 9:16, 1:1, 16:9; 5–60 giây; 8 kiểu chuyển động; chuyển cảnh; chữ tiếng Việt; logo; nhạc và giọng đọc; xuất MP4 | ✅ Đã có, đã kiểm tra (dựng ra MP4 thật) |
| AI Image-to-Video (Wan 2.2 TI2V 5B qua ComfyUI) | ⚠️ Workflow khớp với ComfyUI thật. **Chưa chạy trên GPU thật** (máy phát triển không có GPU) |
| Hàng đợi tác vụ: hủy, tạm dừng, tiếp tục, chạy lại; tự khôi phục sau khi tắt máy | ✅ Đã có, đã kiểm tra |
| SQLite, migration, tự sao lưu trước khi nâng cấp, sao lưu thủ công | ✅ Đã có, đã kiểm tra |
| Face Identity Lock, Product Lock, Quality Control | ⏳ Phase 2. Hiện ghi `NOT_CHECKED`, **không bịa điểm** |
| Script Writer, TTS tiếng Việt, Bulk, Campaign, Editor | ⏳ Phase 3 |

---

## Cấu trúc thư mục

```
setup.bat  START.bat  stop.bat  check_hardware.bat  .env.example
backend/            FastAPI + SQLite + hàng đợi tác vụ (Python)
  app/api/          Các API endpoint
  app/services/     Phần cứng, model, ComfyUI, FFmpeg, try-on, video, jobs...
  app/cli/          check_hardware, install_fashn_vton
  catalog/          models.json: danh mục model và giấy phép
  workflows/comfyui Workflow ComfyUI dựng sẵn (định dạng API)
  runners/          Chạy FASHN VTON trong môi trường Python riêng
  migrations/       Alembic migrations
  tests/            pytest
frontend/           Giao diện Next.js (tiếng Việt), build thành file tĩnh
engines/            Engine AI cài riêng (FASHN VTON), không đưa lên git
data/               Dữ liệu của bạn (database, ảnh, video, sao lưu, log), không đưa lên git
docs/               Tài liệu
```

Tài liệu kỹ thuật: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · Model và giấy phép: [docs/MODELS_AND_LICENSES.md](docs/MODELS_AND_LICENSES.md) · Workflow ComfyUI: [docs/COMFYUI_WORKFLOWS.md](docs/COMFYUI_WORKFLOWS.md)

## Dành cho lập trình viên

```bash
# Backend
cd backend
python -m venv .venv && .venv/bin/pip install -r requirements.txt -r requirements-dev.txt
.venv/bin/python -m pytest -q                 # test (cần ffmpeg trong PATH cho test dựng video)
.venv/bin/python -m app.main                  # http://127.0.0.1:8000  (API docs: /docs)

# Frontend (dev, gọi API ở cổng 8000)
cd frontend && npm install && npm run dev     # http://localhost:3000
npm run build                                 # xuất ra frontend/out, backend tự phục vụ
```

Test với ComfyUI thật: `AAVS_TEST_COMFYUI_URL=http://127.0.0.1:8188 .venv/bin/python -m pytest -q`

## Quyền sử dụng và trách nhiệm

- Chỉ dùng ảnh người mẫu, ảnh sản phẩm, nhạc và giọng nói mà bạn **có quyền sử dụng**. Ứng dụng yêu cầu bạn xác nhận quyền dùng ảnh người mẫu trước khi chạy Try-On.
- Mỗi model có giấy phép riêng cho code, trọng số và thành phần phụ thuộc. Hãy xem trong Model Manager. Model có giấy phép phi thương mại sẽ bị chặn khi bật “Mục đích thương mại”.
- Thông tin giấy phép trong ứng dụng là bản kiểm tra tại thời điểm phát hành, **không phải tư vấn pháp lý**. Hãy đọc lại nguồn chính thức trước khi dùng cho mục đích thương mại.
