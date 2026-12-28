# AI Affiliate Video Cutter

Ứng dụng Windows cắt clip bán hàng từ livestream. Thả một buổi live dài 2–3 tiếng vào, AI chạy ngay trên máy bạn tìm từng sản phẩm, đề xuất clip cho mỗi sản phẩm. Bạn xem lại, duyệt, rồi xuất hàng loạt video dọc 9:16 có phụ đề.

Video không rời khỏi máy. Không cần tài khoản, Docker hay dịch vụ AI trả phí. Mạng chỉ dùng để tải model lần đầu.

## Cài đặt

1. Vào tab **Actions** của kho này, mở lượt chạy **Windows** thành công gần nhất, tải `bo-cai-windows`.
2. Giải nén và chạy file `.exe`. Bộ cài chưa ký số nên Windows SmartScreen có thể cảnh báo: chọn *Thông tin thêm → Vẫn chạy*.
3. Mở ứng dụng, bấm **Tải Whisper…** trên màn hình Tổng quan. Ứng dụng tự chọn bản hợp với cấu hình máy và báo dung lượng trước khi tải.

Cần Windows 10/11 64-bit. Nên có từ 8 GB RAM và khoảng 5 GB trống cho mỗi buổi live. Có GPU NVIDIA thì nhanh hơn, không có vẫn chạy được bằng CPU.

## Dùng

1. **Nhập video**: kéo file vào cửa sổ. Có thể chọn trước sản phẩm trong thư viện để AI nhận đúng tên.
2. **Phân tích AI**: theo dõi từng bước, tạm dừng hoặc tiếp tục lúc nào cũng được. Tắt máy giữa chừng thì lần sau chạy tiếp từ bước dở.
3. **Kiểm tra sản phẩm**: đoạn nào AI chưa chắc sẽ có nhãn *Cần kiểm tra*. Xác nhận, đổi tên, gộp hoặc bỏ.
4. **Thư viện clip**: xem nhanh, bấm `A` để duyệt.
5. **Chỉnh sửa**: cắt theo từng từ, sửa phụ đề, đổi khung hình.
6. **Xuất video**: chọn nhiều clip rồi bấm xuất. Mỗi clip gồm một MP4 (H.264/AAC) và một SRT.

Dữ liệu mặc định ở `%LOCALAPPDATA%\AIAffiliateCutter`. Đổi sang ổ khác trong **Cài đặt**; riêng model có thể đặt ở ổ D trong **Model AI**. Gỡ ứng dụng không xóa dữ liệu này, và ứng dụng không bao giờ tự xóa video gốc.

## Phát triển

Cần Python 3.12 + [uv](https://docs.astral.sh/uv/), Node 22 + pnpm, FFmpeg trong PATH, và Rust nếu muốn chạy vỏ Tauri.

```bash
cd backend && uv sync --all-groups && uv run pytest
AIVC_TOKEN=devtoken uv run python -m aivc serve --port 8765          # backend riêng, mở giao diện bằng http://127.0.0.1:1420/?port=8765&token=devtoken

cd desktop && pnpm install && pnpm typecheck && pnpm test
pnpm tauri dev                                                      # ứng dụng đầy đủ
```

Đóng gói (chạy trên Windows):

```bash
python scripts/fetch_ffmpeg.py
cd backend && uv run pyinstaller aivc.spec --distpath ../desktop/src-tauri/resources --workpath build/pyi --noconfirm
cd ../desktop && pnpm tauri build
```

Mỗi lần đẩy code, GitHub Actions làm lại các bước trên trên Windows thật, chạy nghiệm thu với backend đã đóng gói, cài bộ cài và tự thao tác giao diện từ đầu đến cuối.

- Kế hoạch và quyết định kỹ thuật: [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md)
- Kết quả kiểm thử và giới hạn hiện tại: [docs/TEST_REPORT.md](docs/TEST_REPORT.md)
- Giấy phép thành phần đi kèm: [docs/THIRD_PARTY.md](docs/THIRD_PARTY.md)
