# 🎬 AutoClip

Công cụ chạy trên máy tính cá nhân (Windows / macOS) giúp bạn **tự động**:

1. Tải video từ YouTube, TikTok, Facebook, Instagram, X… (hoặc dùng file có sẵn trên máy)
2. Chia video thành nhiều phần (theo **số phần** hoặc theo **số phút mỗi phần**), cắt đúng chỗ **im lặng** để không cắt ngang câu nói
3. Tạo **phụ đề tự động** (tiếng Việt hoặc ngôn ngữ khác) – xuất file `.srt` và tuỳ chọn **đốt cứng** phụ đề vào video
4. Tạo **thumbnail** đẹp cho từng phần với chữ lớn “PHẦN X/N” + tiêu đề
5. Tuỳ chọn xuất **khung dọc 9:16** cho TikTok / Reels / Shorts

Có **giao diện web** (mở trên trình duyệt) và **chế độ dòng lệnh**.

---

## 📦 Cài đặt (làm 1 lần)

### Bước 1 – Cài Python (3.10 trở lên)

**Windows**
1. Vào <https://www.python.org/downloads/> → bấm nút **Download Python 3.x**.
2. Mở file vừa tải. **QUAN TRỌNG:** tick vào ô **“Add python.exe to PATH”** ở màn hình đầu tiên, rồi bấm **Install Now**.

**macOS**
1. Vào <https://www.python.org/downloads/> → tải bản cho macOS → mở file `.pkg` và cài như bình thường.
   (Hoặc nếu bạn có Homebrew: `brew install python@3.12`)

### Bước 2 – Cài ffmpeg (công cụ xử lý video)

**Windows** – cách nhanh nhất:
1. Bấm phím **Windows**, gõ `PowerShell`, mở **Windows PowerShell**.
2. Dán lệnh sau rồi nhấn Enter:
   ```
   winget install --id Gyan.FFmpeg -e
   ```
3. Đóng PowerShell. Xong!

<details>
<summary>Cách thủ công (nếu máy không có <code>winget</code>)</summary>

1. Vào <https://www.gyan.dev/ffmpeg/builds/>, tải **ffmpeg-release-essentials.zip**.
2. Giải nén ra `C:\ffmpeg` (bên trong sẽ có thư mục `C:\ffmpeg\bin`).
3. Bấm phím Windows, gõ **environment variables** → chọn **Edit the system environment variables**
   → **Environment Variables…** → ở khung trên chọn dòng **Path** → **Edit** → **New** → gõ `C:\ffmpeg\bin` → **OK** hết các cửa sổ.
4. Mở cửa sổ dòng lệnh mới, gõ `ffmpeg -version` – nếu hiện thông tin phiên bản là thành công.
</details>

**macOS**
1. Cài Homebrew (nếu chưa có): mở **Terminal**, dán lệnh ở trang <https://brew.sh> rồi làm theo hướng dẫn.
2. Trong Terminal chạy:
   ```
   brew install ffmpeg
   ```

### Bước 3 – Tải AutoClip về máy
Tải toàn bộ thư mục này (nút **Code → Download ZIP** trên GitHub) và giải nén ra một chỗ dễ tìm, ví dụ `Documents\AutoClip`.

> Thư viện Python (yt-dlp, faster-whisper, gradio, Pillow…) sẽ **tự cài** khi bạn chạy lần đầu ở bước tiếp theo. Lần đầu sẽ mất 5–10 phút, những lần sau mở ngay.

---

## ▶️ Cách chạy

### Cách dễ nhất – nhấp đúp
| Hệ điều hành | Làm gì |
|---|---|
| **Windows** | Nhấp đúp file **`run.bat`** |
| **macOS** | Nhấp đúp file **`run.command`** (lần đầu nếu macOS chặn: chuột phải → **Open** → **Open**). Hoặc mở Terminal trong thư mục và gõ `bash run.sh` |

Trình duyệt sẽ tự mở trang **http://127.0.0.1:7860**. Giữ cửa sổ đen (console) mở trong khi dùng; đóng nó để thoát.

### Dùng giao diện
1. **Dán link** video vào ô “Link video” – hoặc kéo thả / chọn file video trong ô bên dưới (cũng có thể dán thẳng đường dẫn file trên máy vào ô link).
2. Chọn **Cách chia**: *Theo số phần* (ví dụ 5) hoặc *Theo số phút mỗi phần* (ví dụ 3).
3. Chọn **ngôn ngữ** giọng nói (mặc định Tiếng Việt, có “Tự nhận diện”) và **model** (`small` là cân bằng; máy yếu chọn `base`/`tiny`, muốn chính xác hơn chọn `medium`).
4. (Tuỳ chọn) Nhập **tiêu đề thumbnail**, hoặc bấm **“Lấy tiêu đề gốc”** để tự điền rồi sửa lại. Để trống = dùng tiêu đề video gốc.
5. (Tuỳ chọn) Tick **Đốt phụ đề cứng**, chỉnh **cỡ chữ**, **vị trí**; tick **Khung dọc 9:16** và chọn kiểu *nền mờ* hoặc *cắt giữa*.
6. Bấm **▶ Bắt đầu**. Thanh tiến trình và nhật ký sẽ hiện từng bước: tải → nhận dạng → cắt → phụ đề → thumbnail.
7. Xong: xem thumbnail dạng lưới, bấm **📂 Mở thư mục kết quả** hoặc tải **file ZIP** chứa toàn bộ.

### Kết quả
Nằm trong thư mục `output/<tên video>/`, ví dụ:
```
output/Bai giang so 1/
├── Bai giang so 1 - Phan 01.mp4
├── Bai giang so 1 - Phan 01.srt
├── Bai giang so 1 - Phan 01.jpg
├── Bai giang so 1 - Phan 02.mp4
└── ...
```
Tên file được chuyển sang chữ không dấu, chỉ gồm ký tự an toàn để dùng được trên mọi máy. Video tải về được giữ trong `output/_downloads/` (có thể xoá khi không cần).

---

## ⌨️ Chế độ dòng lệnh (CLI)

Mở cửa sổ dòng lệnh **trong thư mục AutoClip** (Windows: gõ `cmd` vào thanh địa chỉ của thư mục rồi Enter), rồi dùng Python trong môi trường ảo đã được `run.bat`/`run.sh` tạo:

- Windows: `.venv\Scripts\python autoclip.py ...`
- macOS: `.venv/bin/python autoclip.py ...`

(Dưới đây viết gọn là `python autoclip.py`.)

```bash
# Chia thành 5 phần bằng nhau (phụ đề tiếng Việt, xuất .srt + thumbnail)
python autoclip.py "https://www.youtube.com/watch?v=XXXX" --parts 5

# Mỗi phần 3 phút, đốt phụ đề cứng, khung dọc 9:16 cho TikTok
python autoclip.py "https://www.tiktok.com/@user/video/123" --minutes 3 --lang vi --burn --vertical

# File có sẵn trên máy, tiêu đề tuỳ chỉnh, nén ZIP
python autoclip.py "D:\Video\Bài giảng số 1.mp4" --parts 4 --title "Bài giảng số 1" --zip

# Video tiếng Anh, model chính xác hơn, phụ đề ở trên, khung dọc kiểu cắt giữa
python autoclip.py "https://youtu.be/XXXX" --minutes 2 --lang en --model medium --burn --sub-pos top --vertical --vertical-style crop

# Video cần đăng nhập
python autoclip.py "https://www.facebook.com/..." --parts 3 --cookies cookies.txt

# Mở giao diện web
python autoclip.py
```

| Tham số | Ý nghĩa |
|---|---|
| `--parts N` | Chia thành N phần bằng nhau |
| `--minutes M` | Mỗi phần dài M phút (có thể là số lẻ, ví dụ 1.5). Phần cuối lấy phần dư; nếu phần cuối **ngắn hơn 20 giây** thì gộp vào phần trước |
| `--lang vi` | Ngôn ngữ giọng nói: `vi`, `en`, `zh`, `ja`, `ko`, `th`, `fr`… hoặc `auto` (tự nhận diện) |
| `--model small` | `tiny` / `base` / `small` / `medium` |
| `--burn` | Đốt phụ đề cứng vào video |
| `--font-size 16` | Cỡ chữ phụ đề khi đốt |
| `--sub-pos bottom` | Vị trí phụ đề: `bottom` / `middle` / `top` |
| `--vertical` | Xuất khung dọc 1080×1920 |
| `--vertical-style blur` | `blur` = giữ nguyên hình + nền mờ, `crop` = cắt phần giữa |
| `--title "..."` | Tiêu đề trên thumbnail (mặc định lấy từ video) |
| `--cookies file.txt` | File cookies cho video cần đăng nhập |
| `--out thư_mục` | Nơi lưu kết quả (mặc định `./output`) |
| `--no-subs` / `--no-thumbs` | Không tạo phụ đề / thumbnail |
| `--no-silence` | Không dời điểm cắt về chỗ im lặng |
| `--zip` | Nén toàn bộ kết quả thành file ZIP |

---

## ⚙️ Cách hoạt động (tóm tắt)

- **Tải video**: yt-dlp, chọn chất lượng tốt nhất **tối đa 1080p**, định dạng mp4.
- **Nhận dạng giọng nói**: faster-whisper chạy **một lần** cho cả video, sau đó phụ đề được tách và dời mốc thời gian cho từng phần. Mỗi dòng tối đa ~42 ký tự (khung dọc ~28), tối đa 2 dòng.
  Tự dùng **GPU NVIDIA (CUDA)** nếu có; nếu không, chạy **CPU** với `int8`.
- **Chia video**: tính điểm cắt rồi dời tới **khoảng im lặng gần nhất** (ffmpeg `silencedetect`, lệch tối đa ±10 giây). Cắt bằng cách **encode lại** (libx264, crf 20, preset veryfast, âm thanh AAC) nên chính xác từng giây. Phụ đề cứng và khung dọc được làm luôn trong cùng lần encode.
- **Thumbnail**: lấy mẫu 10 khung hình trong mỗi phần, chọn khung **sắc nét nhất**, không quá tối/mờ; kích thước 1280×720 (hoặc 1080×1920 khi khung dọc); chữ có viền và nền mờ.
- **Font**: dùng font *Be Vietnam Pro* đi kèm trong thư mục `fonts/` (giấy phép SIL OFL) nên dấu tiếng Việt luôn hiển thị đúng, kể cả khi đường dẫn thư mục có dấu cách / tiếng Việt.

### Thời gian xử lý tham khảo (CPU)
Model `small` trên CPU phổ thông nhận dạng nhanh khoảng 2–5 lần thời lượng thực (video 10 phút ≈ 2–5 phút). Model `medium` chậm hơn ~2–3 lần. Có GPU NVIDIA sẽ nhanh hơn rất nhiều.

---

## 🍪 Video riêng tư / cần đăng nhập (cookies.txt)

1. Cài tiện ích trình duyệt **“Get cookies.txt LOCALLY”** (Chrome/Edge/Firefox).
2. Đăng nhập vào trang (Facebook, Instagram, YouTube…) trên trình duyệt đó, mở trang video.
3. Bấm vào tiện ích → **Export** → lưu file `cookies.txt`.
4. Chọn file đó ở ô **“File cookies.txt”** trên giao diện (hoặc `--cookies cookies.txt` ở dòng lệnh).

> ⚠️ File cookies chứa thông tin đăng nhập của bạn – không chia sẻ cho người khác.

---

## 🛠️ Xử lý sự cố

| Thông báo | Cách khắc phục |
|---|---|
| *Không tìm thấy ffmpeg/ffprobe* | Làm lại **Bước 2**, sau đó **đóng và mở lại** cửa sổ dòng lệnh / `run.bat`. |
| *Video này ở chế độ RIÊNG TƯ / yêu cầu ĐĂNG NHẬP* | Dùng file `cookies.txt` (xem mục trên). |
| *Link không hợp lệ hoặc trang web không được hỗ trợ* | Kiểm tra lại link (copy đầy đủ, bắt đầu bằng `https://`). |
| *Không kết nối được tới trang video* | Kiểm tra mạng. Nếu trang thay đổi, cập nhật yt-dlp: `.venv\Scripts\python -m pip install -U yt-dlp` (macOS: `.venv/bin/python -m pip install -U yt-dlp`). |
| *Ổ đĩa đã hết dung lượng* | Xoá bớt file (ví dụ thư mục `output/_downloads`) hoặc dùng `--out` để lưu sang ổ khác. |
| *Video không có tiếng* | Video vẫn được cắt & tạo thumbnail, chỉ bỏ qua phụ đề. |
| Lần đầu chạy nhận dạng rất lâu | Model đang được tải về (small ≈ 500 MB, medium ≈ 1.5 GB) – chỉ tải một lần. |
| Có GPU NVIDIA nhưng vẫn chạy CPU | faster-whisper cần CUDA 12 + cuDNN 9. Có thể cài: `.venv\Scripts\python -m pip install nvidia-cublas-cu12 nvidia-cudnn-cu12==9.*`. Nếu GPU lỗi, AutoClip tự chuyển sang CPU. |
| Phụ đề nhận dạng sai chính tả | Thử model `medium`, hoặc mở file `.srt` bằng Notepad / Subtitle Edit để sửa rồi dùng lại. |

---

## 📁 Cấu trúc mã nguồn

| File | Chức năng |
|---|---|
| `app.py` | Giao diện web (Gradio) |
| `autoclip.py` | Chế độ dòng lệnh (CLI) |
| `pipeline.py` | Điều phối toàn bộ quy trình (dùng chung cho CLI và giao diện) |
| `download.py` | Tải video bằng yt-dlp, báo lỗi dễ hiểu |
| `splitter.py` | Tính điểm cắt, tìm chỗ im lặng, cắt video / đốt phụ đề / khung dọc bằng ffmpeg |
| `subtitles.py` | Nhận dạng giọng nói (faster-whisper), tạo & tách phụ đề `.srt` |
| `thumbnail.py` | Chọn khung hình đẹp và vẽ thumbnail |
| `utils.py` | Kiểm tra ffmpeg, tên file an toàn, kiểm tra dung lượng… |
| `fonts/` | Font Be Vietnam Pro (hỗ trợ tiếng Việt, giấy phép OFL) |
| `run.bat`, `run.sh`, `run.command` | File chạy nhanh |
