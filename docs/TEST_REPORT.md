# Báo cáo kiểm thử

Ngày 2026-12-28, phiên bản 0.1.0.

## Kết luận

Ứng dụng cài được trên Windows và đi hết luồng nhập → phân tích → duyệt → sửa → xuất. Phần **chưa** được chứng minh là chất lượng nhận diện trên livestream thật: mọi video thử đều do script dựng, vì không tìm được bản ghi livestream bán hàng tiếng Việt nào có quyền sử dụng rõ ràng. Mục 12 của đề bài vì vậy mới đạt về chức năng, chưa đạt về dữ liệu thật.

## Môi trường

| | Máy |
|---|---|
| Windows | GitHub Actions `windows-latest`, 4 nhân, không GPU, WebView2 158 |
| Linux | 4 nhân, 15 GB RAM, không GPU |
| Model | Whisper small (int8), YOLOX-S, SigLIP2, PP-OCRv5 tiếng Việt |

Video thử: giọng đọc tổng hợp tiếng Việt có tạp âm, người dẫn là ảnh chân dung, sản phẩm là hình vẽ, một số sản phẩm có banner giá. Kịch bản có câu chào, trả lời bình luận và lúc quay lại sản phẩm cũ. Đáp án (câu nói, mốc sản phẩm) được sinh cùng lúc với video nên đo được chính xác.

## 13 tiêu chí nghiệm thu

Chạy bằng `scripts/acceptance.py` trên backend **đã đóng gói**, Windows, video A (139 giây, 4 sản phẩm):

| # | Tiêu chí | Kết quả | Số đo |
|---|---|---|---|
| 1 | Nhập video | Đạt | 1280×720, 139 giây |
| 2 | Transcript có timestamp | Đạt | 35 câu, sai 16,2 % số từ (WER) |
| 3 | Phát hiện sản phẩm | Đạt | Đủ 4 sản phẩm, không thừa |
| 4 | Phân nhóm các đoạn | Đạt | Đúng 98,2 % thời lượng |
| 5 | Mỗi sản phẩm có clip riêng | Đạt | 5 clip |
| 6 | Không cắt mất câu | Đạt | 0 từ bị cắt ngang ở 10 điểm cắt |
| 7 | Phụ đề đồng bộ | Đạt | Trung vị lệch 0,05 giây; p90 0,62 giây (tính theo đầu câu) |
| 8 | Crop 9:16 | Đạt | 1080×1920 |
| 9 | Preview | Đạt | |
| 10 | Chỉnh sửa | Đạt | Đổi điểm cắt, tiêu đề, phụ đề |
| 11 | Xuất MP4 | Đạt | H.264 + AAC + SRT; đổi tiêu đề không render lại |
| 12 | Tắt mở lại còn dự án | Đạt | Kể cả khi tiến trình bị giết đột ngột |
| 13 | Mất GPU hoặc thiếu bộ nhớ | Đạt một phần | Yêu cầu CUDA trên máy không có GPU thì tự về CPU. Giết tiến trình AI giữa chừng thì tự chạy lại và hạ cấu hình. Chưa thử trên máy có GPU thật |

## Nhận diện sản phẩm trên video chưa từng dùng để chỉnh

Thuật toán được chỉnh trên video A, nên điểm của A không nói lên nhiều. Ba kịch bản B, C, D được viết sau để đo khách quan. "Lần đầu" là kết quả trước khi sửa bất cứ gì dựa trên video đó.

| Video | Sản phẩm | Lần đầu | Sau khi sửa lỗi tìm được |
|---|---|---|---|
| B (109 giây) | son, bình giữ nhiệt, máy sấy, nước mắm | **3/4**, đúng 52,8 % thời lượng | 4/4, 82,6 % |
| C (80 giây) | balo, bàn phím, vitamin C, chăn | **3/4**, 70,4 % | 4/4, 86,2 % |
| D (80 giây) | serum, quạt, đồ xếp hình, giày | **4/4**, 91,8 % | không sửa thêm |

B và C mỗi video lộ một lỗi thật và đã sửa: Whisper viết "giữ nhiệt" thành "dữ nhiệt"; banner "BALO LAPTOP" bị hiểu là hai món. D chỉ là một mẫu nên không đủ để kết luận tỷ lệ chung. Phần thời lượng sai còn lại chủ yếu là câu chào, câu trả lời bình luận dài 5–7 giây bị gộp vào sản phẩm liền kề; B và C vẫn dưới ngưỡng 90 % của tiêu chí 4.

Sản phẩm AI chưa chắc được gắn nhãn *Cần kiểm tra*: 1/3 món tìm được ở C lần đầu, 3/4 ở D. Người dùng nên xem qua các mục này trước khi xuất.

## Ứng dụng đã cài trên Windows

`scripts/windows_ui_test.ps1` chạy file cài đặt, mở app, điều khiển cửa sổ WebView2 thật như người dùng:

1. Mở app, tự nối với backend đi kèm; FFmpeg của máy bị gỡ khỏi PATH để chắc chắn app dùng bản của mình.
2. Hỏi xác nhận kèm dung lượng rồi mới tải model (463,7 MB), cài xong qua giao diện.
3. Nhập video D, phân tích, tìm đủ 4 sản phẩm.
4. Xem clip, duyệt bằng phím `A`, cắt theo từ, sửa phụ đề, đổi khung hình, dựng bản xem trước 540×960.
5. Xuất hàng loạt 2 clip và phát lại file đã xuất.
6. Sao lưu, kiểm tra toàn vẹn. Không có lỗi JavaScript nào trong cả buổi.
7. Tắt app đột ngột: backend tự tắt. Gỡ cài đặt: sạch file chương trình, giữ nguyên dữ liệu người dùng.

Đạt 14/14 bước giao diện và cả ba mục ở bước 7. Bộ cài nặng 170 MB.

## Video dài

Video 2 giờ 29 phút, ghép từ bốn video A–D lặp lại 22 lần (16 sản phẩm), chạy trên máy Linux 4 nhân không GPU. Trong lúc đo, máy có chạy thêm vài bộ test nên thời gian có thể hơi dài hơn thực tế.

| | |
|---|---|
| Thời gian phân tích | 67 phút (nhanh gấp 2,2 lần thời lượng video); riêng nhận giọng nói 50 phút |
| RAM cao nhất, tính cả backend và tiến trình AI | 1,86 GB (ở bước so sánh hình ảnh; các bước khác dưới 0,4 GB) |
| API trong lúc phân tích | Trung bình 47 ms, chậm nhất 130 ms |
| Dữ liệu trung gian | 385 MB, phần lớn là âm thanh đã tách |
| Xuất 10 clip (tổng 173 giây) | 54 giây |
| Sản phẩm tìm được | 16/16, không thừa |
| Đúng sản phẩm theo thời lượng | 90,0 %; gán nhầm sang sản phẩm khác 1,4 % |
| Đoạn không bán hàng được nhận ra đúng | 69,6 %; phần còn lại bị gộp vào sản phẩm liền kề |
| Đoạn cần kiểm tra | 241/392 |

Ba dòng nhận diện là kết quả chạy lại riêng bước phân đoạn bằng code hiện tại trên dữ liệu của phép đo này. Phép đo khởi động trước lần sửa cuối nên ban đầu dư một sản phẩm sai ("Hộp 60 viên").

Video này chỉ dùng để đo tốc độ, bộ nhớ và độ ổn định. Một sản phẩm quay lại 22 lần, mỗi lần khoảng 20 giây, không giống livestream thật; đó cũng là một lý do có nhiều đoạn cần kiểm tra.

## Test tự động

| Bộ | Số test | Linux | Windows |
|---|---|---|---|
| Backend (pytest) | 92 | Đạt | Đạt |
| Giao diện (vitest) + kiểm tra kiểu | 7 | Đạt | Đạt |

Có test riêng cho: retry, hủy, tạm dừng, tiếp tục, hạ cấu hình khi hết bộ nhớ; checksum và cập nhật model; chuyển thư mục, sao lưu, khôi phục; backend chỉ nghe ở 127.0.0.1, từ chối yêu cầu sai token hoặc từ trang web khác, tự tắt khi app chết.

## Lỗi tìm thấy và đã sửa trong lúc kiểm thử

- Nhập video xong, trang Phân tích vẫn báo chưa có video.
- Phụ đề trong trình chỉnh sửa xuống dòng khác với file xuất.
- Tiêu đề clip ghi sai giá khi người bán đọc nhiều mức giá. Giờ chỉ ghi giá khi chắc chắn.
- Đường dẫn dữ liệu có dấu `%` làm hỏng bước nâng cấp cơ sở dữ liệu.
- Hai lỗi nhận diện nêu ở trên; tên sản phẩm nghe nhầm ("Áo thung") được dùng làm tên chính thức.

## Giới hạn hiện tại

1. **Chưa chạy với livestream thật.** Giọng địa phương, nhạc nền, nhiều người nói chồng nhau và hình rung đều có thể làm kết quả kém hơn các số ở trên.
2. **Chưa thử GPU.** Đường chạy CUDA và mã hóa NVENC có trong code nhưng chưa chạy trên phần cứng thật lần nào.
3. Phụ đề còn sai khoảng 16–22 % số từ với Whisper small trên giọng tổng hợp. Model lớn hơn thường tốt hơn nhưng chậm; chưa đo.
4. Crop thông minh bám người dẫn và những vật YOLO nhận ra (chai, cốc, túi, điện thoại…). Vật khác không được bám. Banner rộng bị cắt hai bên; chọn *Giữ toàn cảnh* cho các clip đó.
5. Sản phẩm không có banner, không có trong từ điển và chỉ được gọi là "em này" sẽ bị bỏ sót, hoặc hiện thành đoạn chưa rõ sản phẩm. Thêm trước vào Thư viện sản phẩm sẽ giúp nhận ra.
6. Không tải trực tiếp từ TikTok, Facebook, YouTube, Shopee. Ứng dụng hướng dẫn cách tải bản ghi chính thức rồi nhập file.
7. Bộ cài chưa ký số nên SmartScreen sẽ cảnh báo.
8. Chưa thử tích hợp Ollama với model thật; tính năng này tắt theo mặc định.

## Chạy lại với video của bạn

Cách đơn giản nhất là dùng ứng dụng. Muốn có bảng số đo:

```bash
cd backend && uv sync --all-groups
uv run python ../scripts/acceptance.py "D:\live.mp4" --home "D:\aivc-thu" --models whisper-small,yolox-s,siglip2-vision --report ket-qua.json
```
