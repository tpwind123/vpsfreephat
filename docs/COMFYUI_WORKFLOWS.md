# Workflow ComfyUI

Ứng dụng điều khiển ComfyUI qua API. Mỗi workflow là một file JSON **định dạng API**, kèm phần **bindings** cho biết ứng dụng cần điền dữ liệu (ảnh, prompt, seed...) vào node nào.

## Workflow dựng sẵn (`backend/workflows/comfyui/`)

| Key | Tác vụ | Cần model? | Trạng thái kiểm tra |
|---|---|---|---|
| `connection_test` | Kiểm tra kết nối: LoadImage → thu nhỏ 50% → SaveImage | Không | Đã chạy với ComfyUI thật |
| `wan22_ti2v_5b_i2v` | Image-to-Video Wan 2.2 TI2V 5B (dựng lại theo template chính thức `video_wan2_2_5B_ti2v`) | Có, 3 file ~17 GB | ComfyUI thật xác nhận đủ node và đúng kiểu dữ liệu. **Chưa chạy sinh video trên GPU** |

Thông số Wan mặc định: 704×1280 (9:16), 121 khung, 24 fps (~5 giây), 20 bước, cfg 5, sampler `uni_pc`, shift 8. Ứng dụng tải các khung hình về rồi ghép thành MP4 bằng FFmpeg.

## Nhập workflow của bạn

Dùng cách này cho Try-On qua ComfyUI hoặc một model I2V khác:

1. Trong ComfyUI, dựng workflow và **chạy thử thành công**.
2. Menu **Workflow → Export (API)** để lưu file JSON. (File “Save” thường là định dạng UI, ứng dụng sẽ từ chối và nhắc bạn.)
3. Trong ứng dụng: **Model Manager → Nhập workflow ComfyUI của bạn**, rồi chọn file.
4. Chọn **tác vụ** và ghép **bindings**:

| Tác vụ | Binding bắt buộc | Binding tùy chọn |
|---|---|---|
| `virtual_tryon` | `person_image` (LoadImage ảnh người), `garment_image` (LoadImage ảnh áo) | `seed`, `steps`, `prompt` |
| `image_to_video` | `start_image` | `prompt`, `negative_prompt`, `seed`, `steps`, `width`, `height`, `length` |

Mỗi binding gồm `node_id` và `field`. Ví dụ ảnh nằm ở node `56` thì field là `image`.

5. Bấm **Kiểm tra với ComfyUI**. Ứng dụng so workflow với `/object_info` để tìm node còn thiếu (cần cài custom node) và file model còn thiếu.
6. Workflow đạt kiểm tra sẽ xuất hiện trong danh sách engine của Virtual Try-On hoặc AI Video.

## Lưu ý về giấy phép

Custom node và model trong workflow của bạn đều có giấy phép riêng. Ứng dụng không tự biết được giấy phép của workflow do người dùng nhập, nên trách nhiệm kiểm tra thuộc về bạn. Xem thêm [MODELS_AND_LICENSES.md](MODELS_AND_LICENSES.md).

## Kỹ thuật

- Ảnh đầu vào được gửi lên ComfyUI **trên máy bạn** (`/upload/image`) với tên `aavs_*`.
- Tiến độ lấy qua WebSocket `/ws`. Kết quả lấy qua `/history/{prompt_id}` và `/view`.
- Khi hủy tác vụ, ứng dụng gọi `/interrupt` và xóa prompt khỏi hàng đợi.
- Khi bật “Chế độ tiết kiệm bộ nhớ” (Settings), ứng dụng gọi `/free` sau mỗi tác vụ để ComfyUI giải phóng VRAM.
