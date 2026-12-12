# Model AI và giấy phép

> Bản kiểm tra ngày **2026-12-12**. Đây **không phải tư vấn pháp lý**: giấy phép có thể thay đổi, nên hãy đọc lại nguồn chính thức trước khi dùng cho mục đích thương mại. Ứng dụng kiểm tra **riêng** giấy phép của code, của trọng số (weights) và của thành phần phụ thuộc.

Danh mục đầy đủ (máy đọc được) nằm ở `backend/catalog/models.json`. Model Manager hiển thị danh mục này kèm trạng thái cài đặt và mức phù hợp với máy bạn.

## Quy tắc trong ứng dụng

- `commercial_use` có 3 mức:
  - `allowed`: cho phép thương mại.
  - `needs_review`: bạn phải tự xem xét. Ứng dụng bắt buộc tick xác nhận mới cho dùng.
  - `not_allowed`: không cho phép thương mại. Model bị **chặn** khi bật “Mục đích thương mại” trong Settings (bật mặc định, vì video Affiliate là hoạt động thương mại).
- Chỉ tải từ `huggingface.co` và `github.com`. Ứng dụng kiểm tra SHA-256 nếu Hugging Face có công bố, và hiển thị dung lượng cần tải so với ổ trống trước khi bạn xác nhận.
- Nếu workflow cần Internet để tải model, ứng dụng sẽ báo rõ trước.

## Virtual Try-On

| Model | Code | Trọng số | Phụ thuộc đáng chú ý | Thương mại | VRAM |
|---|---|---|---|---|---|
| **FASHN VTON v1.5** (engine chính) | Apache-2.0 | Apache-2.0 | `fashn-human-parser` dựa trên SegFormer, theo **NVIDIA Source Code License (phi thương mại)** | ⚠️ cần xem xét | ≥ 8 GB (khuyến nghị 12 GB) |
| CatVTON | CC BY-NC-SA 4.0 | CC BY-NC-SA 4.0 | – | ❌ | ≥ 8 GB |
| IDM-VTON | CC BY-NC-SA 4.0 | CC BY-NC-SA 4.0 | – | ❌ | ≥ 16 GB |
| Leffa | MIT (theo model card) | MIT (theo model card) | Huấn luyện trên VITON-HD (CC BY-NC) / DressCode (phi thương mại) | ⚠️ cần xem xét | ≥ 12 GB |

**Vì sao FASHN VTON là “cần xem xét” chứ không phải “cho phép”?** Bản thân code và trọng số try-on dùng Apache-2.0, nhưng pipeline bắt buộc chạy bộ phân vùng cơ thể `fashn-human-parser`, và model đó kế thừa giấy phép phi thương mại của NVIDIA SegFormer. Ứng dụng không tự kết luận thay bạn.

Hiện **chưa có** model Try-On nào vừa chạy được trên máy cá nhân vừa rõ ràng cho phép thương mại hoàn toàn. Vì vậy ứng dụng luôn có phương án thay thế: **tải lên ảnh người mẫu đã mặc sản phẩm thật** (chụp thật), và ảnh đó được ghi nhãn “không phải AI Try-On”.

## Image-to-Video

| Model | Giấy phép | File (ComfyUI) | Dung lượng | VRAM |
|---|---|---|---|---|
| **Wan 2.2 TI2V 5B** | Apache-2.0 (code và trọng số) | `diffusion_models/wan2.2_ti2v_5B_fp16.safetensors`, `text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors`, `vae/wan2.2_vae.safetensors` | 9.31 + 6.27 + 1.31 GB | ≥ 8 GB nhờ cơ chế offload của ComfyUI, khuyến nghị 12 GB+ |
| Wan 2.2 I2V A14B (fp8) | Apache-2.0 | Theo template chính thức của ComfyUI | ~40 GB | ≥ 24 GB |

Trách nhiệm về nội dung do bạn tạo ra và quyền với ảnh đầu vào vẫn thuộc về bạn.

## Nhận diện khuôn mặt (Phase 2)

| Model | Giấy phép | Ghi chú |
|---|---|---|
| **OpenCV YuNet + SFace** | YuNet: MIT, SFace: Apache-2.0 | Được chọn cho Face Consistency Validator. Chạy trên CPU. |
| InsightFace buffalo_l / antelopev2 | Code MIT, **model chỉ dùng nghiên cứu phi thương mại** | Không dùng. |

Ứng dụng **không bao giờ** khẳng định khuôn mặt giống 100%. Khi chưa đủ dữ liệu, kết quả là `NEEDS_REVIEW`.

## Giọng đọc TTS (Phase 3)

| Model | Giấy phép | Tiếng Việt |
|---|---|---|
| Piper – `vi_VN-vais1000-medium` | Piper gốc: MIT (nhánh mới piper1-gpl: GPL-3.0). Giọng: MIT theo trang rhasspy/piper-voices, nhưng **dữ liệu VAIS-1000 cần kiểm tra thêm** | Có |
| Kokoro 82M | Apache-2.0 | **Không** |

## Nguồn

- FASHN VTON: <https://github.com/fashn-AI/fashn-vton-1.5> · <https://huggingface.co/fashn-ai/fashn-vton-1.5>
- fashn-human-parser: <https://github.com/fashn-AI/fashn-human-parser> · NVIDIA SegFormer license: <https://github.com/NVlabs/SegFormer/blob/master/LICENSE>
- CatVTON: <https://huggingface.co/zhengchong/CatVTON> · IDM-VTON: <https://github.com/yisol/IDM-VTON>
- Leffa: <https://huggingface.co/franciszzj/Leffa>
- Wan 2.2: <https://huggingface.co/Wan-AI/Wan2.2-TI2V-5B> · ComfyUI: <https://docs.comfy.org/tutorials/video/wan/wan2_2>
- OpenCV Zoo: <https://github.com/opencv/opencv_zoo>
- InsightFace: <https://github.com/deepinsight/insightface#license>
- Piper voices: <https://huggingface.co/rhasspy/piper-voices> · Kokoro: <https://huggingface.co/hexgrad/Kokoro-82M>
