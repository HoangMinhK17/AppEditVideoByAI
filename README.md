# 🎬 AUTO VIDEO EDITOR AI — Hướng Dẫn Sử Dụng

**Auto Video Editor AI** là phần mềm tự động hóa biên tập và dựng video ngắn chuyên nghiệp cho **TikTok, Facebook Reels, YouTube Shorts** bằng sức mạnh của **Gemini AI**, **Faster-Whisper** và **FFmpeg**. Chỉ cần kéo thả video thô (hoặc cả thư mục chứa nhiều clip), phần mềm sẽ tự động cắt khoảng lặng, bỏ câu nói vấp, tạo Viral Hook, thêm đồ họa Studio, chèn phụ đề Highlight, xử lý giọng chuẩn phòng thu và xuất kèm hướng dẫn SEO đăng bài.

---

## 📑 Mục Lục

1. [Tính năng nổi bật](#-tính-năng-nổi-bật)
2. [Yêu cầu hệ thống & Cài đặt](#-yêu-cầu-hệ-thống--cài-đặt)
3. [Cách khởi chạy ứng dụng](#-cách-khởi-chạy-ứng-dụng)
4. [Hướng dẫn sử dụng từng bước](#-hướng-dẫn-sử-dụng-từng-bước)
5. [Chi tiết các Tab cấu hình](#-chi-tiết-các-tab-cấu-hình)
6. [Sản phẩm đầu ra](#-sản-phẩm-đầu-ra)
7. [Cấu trúc thư mục dự án](#-cấu-trúc-thư-mục-dự-án)
8. [Mẹo & Xử lý sự cố thường gặp](#-mẹo--xử-lý-sự-cố-thường-gặp)

---

## 🌟 Tính Năng Nổi Bật

- **2 Phong cách dựng linh hoạt:**
  - **Tech Review Studio (Khuyên dùng):** Bố cục dọc `1080×1920` (60 FPS), khung hình bo góc, thanh tiến trình đỏ, Header cố định (nhãn Pill đỏ + tên sản phẩm 2 màu), thẻ kính **Glass Cards + Icon Vector**, sóng âm **Equalizer** khi test âm thanh, bảng **Tổng kết Checklist**, hiệu ứng **Nổ giá (Price Pop)** và màn kết **CTA Follow**.
  - **Full-screen Nhanh:** Cắt khoảng lặng thông minh và ghép phụ đề toàn màn hình tốc độ cao.
- **Tự động xử lý HDR → SDR:** Tự động chuyển đổi video HDR 10-bit (iPhone `.MOV` HLG/PQ) sang SDR `BT.709` bằng Hable tonemapping, giữ màu da và sản phẩm tự nhiên, không cháy sáng.
- **Viral Hook 3–5 giây đầu:** AI tự chọn câu nói đắt giá nhất đưa lên mở đầu kèm tiêu đề 2 tầng (Trắng + Vàng), Badge đỏ và hiệu ứng chớp trắng chuyển cảnh (`White Flash`).
- **Cắt gọt thông minh (Silence & Retake Cut):** Tự động loại bỏ khoảng lặng và câu nói vấp/lặp, đồng thời giữ nguyên các đoạn âm thanh test máy/demo thực tế.
- **Ghép đa clip theo bối cảnh (Multi-Clip Splicing):** Khi chọn cả thư mục chứa nhiều video (ví dụ 1 clip review chính + các clip B-roll/test tính năng), hệ thống tự sắp xếp và chèn clip minh họa vào đúng đoạn lời nói liên quan.
- **Phụ đề Pop-up chuẩn TikTok:** Font `Segoe UI Black` chữ trắng viền đen sắc nét, tự động tô vàng (`#FFD60A`) từ khóa quan trọng, số liệu và giá tiền.
- **Âm thanh phòng thu (`-14 LUFS`) + SFX tự động:** Lọc tạp âm (`afftdn`), tăng độ sáng giọng nói (EQ `3.5kHz`), nén dải động và tự chèn 5 hiệu ứng SFX (`Whoosh`, `Pop`, `Ding`, `Tick`, `Boom`) đồng bộ từng khung hình.
- **Tối ưu tăng tốc phần cứng:** Tự động phát hiện và sử dụng GPU encoder (`NVIDIA NVENC` / `Intel QSV` / `AMD AMF`) và GPU `CUDA` cho Whisper (tự động chuyển sang CPU nếu máy không có GPU rời).
- **✨ Tạo Video AI Quảng Cáo Affiliate TikTok (Mới):** Chỉ cần ném ảnh sản phẩm + nhập lời thoại/kịch bản (hoặc để Gemini AI tự viết kịch bản chốt đơn), phần mềm tự động lồng giọng đọc AI tiếng Việt (`Hoài My` / `Nam Minh`), dựng hoạt ảnh sản phẩm theo 4 chủ đề AI (`Cyber AI Tech`, `Viral TikTok Affiliate`, `Luxury AI Studio`, `Clean Apple Tech`), chèn thẻ tính năng, hiệu ứng **Nổ giá (Price Pop)** và nút **🛒 BẤM GIỎ HÀNG GÓC TRÁI ↙**.

---

## 💻 Yêu Cầu Hệ Thống & Cài Đặt

### 1. Yêu cầu hệ thống
- **Hệ điều hành:** Windows 10 / Windows 11 (64-bit).
- **Python:** Phiên bản **3.10 – 3.12** (khuyên dùng Python 3.12).
- **RAM:** Tối thiểu 8 GB (khuyên dùng 16 GB khi xử lý video 4K).
- **GPU (Tuỳ chọn):** Card NVIDIA hỗ trợ CUDA/NVENC giúp nhận diện giọng nói và render nhanh hơn gấp nhiều lần.
- **Kết nối Internet:** Cần thiết để gọi Gemini AI (và tải mô hình Whisper ở lần chạy đầu tiên).

### 2. Cài đặt thư viện Python
Mở **Command Prompt** hoặc **PowerShell** tại thư mục dự án (`e:\app`) và chạy lệnh sau:

```bash
pip install customtkinter windnd requests numpy opencv-python pillow imageio-ffmpeg faster-whisper edge-tts
```

> **Lưu ý:**
> - FFmpeg đã được tích hợp sẵn thông qua gói `imageio-ffmpeg`, bạn **không cần** cài đặt FFmpeg thủ công.
> - Nếu máy có card **NVIDIA GPU** và muốn tăng tốc Whisper trên CUDA, cài thêm:
>   ```bash
>   pip install nvidia-cublas-cu12 nvidia-cudnn-cu12
>   ```

---

## 🚀 Cách Khởi Chạy Ứng Dụng

Bạn có thể mở phần mềm theo 1 trong 3 cách:

1. **Tạo biểu tượng ngoài Desktop (Khuyên dùng — chỉ làm 1 lần):**
   - Nhấp đúp vào file `create_shortcut.bat`.
   - Biểu tượng **Auto Video Editor AI** sẽ xuất hiện ngay ngoài màn hình Desktop để bạn mở nhanh mọi lúc.
2. **Chạy trực tiếp có cửa sổ dòng lệnh (dễ xem lỗi nếu có):**
   - Nhấp đúp vào `run_app.bat` (hoặc chạy `python main.py` trong terminal).
3. **Chạy ẩn cửa sổ đen (Silent Mode):**
   - Nhấp đúp vào `run_app_silent.vbs`.

---

## 📖 Hướng Dẫn Sử Dụng Từng Bước

### Bước 1: Thiết lập Gemini AI (lần đầu sử dụng)
1. Chuyển sang tab **🤖 Gemini Pro**.
2. Nhấn nút **🔑 Lấy Key Google AI Studio** để mở trang lấy API Key miễn phí từ Google AI Studio.
3. Dán API Key vào ô **Gemini API Key** (hỗ trợ click chuột phải → **Dán / Paste**).
4. Chọn **Mô hình AI** (khuyên dùng `Gemini 3.5 Flash-Lite (Google API Key - Khuyên dùng)`).
5. Nhấn **⚡ Kiểm tra kết nối AI** — khi hiện thông báo thành công, cài đặt sẽ tự động được lưu vào `config.json`.

### Bước 2: Nạp video đầu vào
- **Cách 1 (Nhanh nhất):** **Kéo thả** trực tiếp 1 thư mục chứa video hoặc nhiều file video vào khung **📥 KÉO THẢ FOLDER HOẶC VIDEO VÀO ĐÂY**.
- **Cách 2:** Nhấn nút **📂 Chọn Folder Chứa Video** hoặc **🎥 Chọn File Lẻ...**.
- **Định dạng hỗ trợ:** `.mp4`, `.mov`, `.mkv`, `.avi`, `.webm`.
- Khi chọn thư mục, ứng dụng tự động bỏ qua thư mục `output`, `_temp_work` và các file video đã render trước đó để tránh xử lý trùng lặp.

### Bước 3: Chọn thư mục lưu kết quả
- Mặc định, ứng dụng tự tạo thư mục `output` ngay bên trong thư mục chứa video nguồn.
- Bạn có thể nhấn **Duyệt...** ở mục **Nơi lưu video** để chọn thư mục khác.

### Bước 4: Tuỳ chỉnh phong cách & bắt đầu dựng
1. Kiểm tra lại các tuỳ chọn trong 4 tab cấu hình (xem chi tiết bên dưới).
2. Nhấn nút **🚀 BẮT ĐẦU TIẾN HÀNH EDIT**.
3. Theo dõi thanh tiến độ và hộp **📋 Tiến trình thời gian thực (Live Logs)** ở cột bên phải.
4. Khi hoàn tất, nhấn **📂 Mở Thư Mục Kết Quả** hoặc **▶ Xem Video Ngay** để kiểm tra thành phẩm.

---

## ⚙️ Chi Tiết Các Tab Cấu Hình

### 1. Tab `🎨 Phong Cách & Studio`
| Tuỳ chọn | Mô tả |
| :--- | :--- |
| **Phong cách dựng** | Chọn **Tech Review Studio** (đầy đủ đồ họa, thẻ kính, hook, SFX) hoặc **Full-screen Nhanh** (cắt lặng + phụ đề nhanh). |
| **Tên sản phẩm (Header)** | Tên hiển thị nổi bật trên Header. **Bỏ trống** để AI tự nhận diện từ lời nói, hoặc tự nhập (VD: `SID 215`, `EROC MINI`). |
| **Nhãn Pill đỏ (Header)** | Chọn nhãn phân loại nội dung: `REVIEW`, `VLOG`, `SO SÁNH`, `TRẢI NGHIỆM`, `UNBOX`, `TEST THỰC TẾ`. |
| **Trọng tâm khung dọc** | Điều chỉnh vị trí lấy nét dọc: `cy=0.56` (mặc định, tập trung sản phẩm & bàn tay, loại bỏ mép bàn phím trên), `cy=0.60` (thấp hơn) hoặc `cy=0.50` (chính giữa). |
| **Tỉ lệ & FPS** | Tỉ lệ `9:16` (TikTok/Shorts), `16:9` (YouTube), `1:1` (Vuông), `Gốc`. Tốc độ khung hình `60 FPS` (mượt chuẩn mẫu) hoặc `30 FPS` (render nhanh hơn). |
| **Chất lượng xuất** | `CRF 18` (Cực nét — khuyên dùng), `CRF 21` (Tiêu chuẩn), `CRF 24` (File nhẹ). |
| **Bối cảnh / Lời thoại video** | Nhập bối cảnh hoặc lời thoại kịch bản để AI ưu tiên cắt ghép, chọn Hook, tạo thẻ đồ họa, phụ đề và SEO bám sát 100% nội dung bạn muốn. |
| **🎙️ Giọng AI đọc lời thoại** | Bật để AI tự lồng giọng đọc tiếng Việt (`Hoài My`, `Nam Minh`, `Google AI`) theo lời thoại đã nhập và tự căn chỉnh thời lượng video + phụ đề khớp từng câu (có nút **🔊 Nghe Thử Giọng**). Tắt nếu muốn giữ giọng gốc của video. |

### 2. Tab `✂ Cắt Gọt AI`
- **Tự động khử khoảng lặng & cắt câu nói vấp/lặp:** Bật để video có tiết tấu nhanh, cuốn hút chuẩn video ngắn.
- **Tự động tạo Viral Hook 3–5s đầu:** Trích đoạn hấp dẫn nhất lên đầu video kèm tiêu đề 2 tầng, badge đỏ và chớp trắng.
- **Dynamic Camera Zoom:** Tự động zoom nhẹ luân phiên (`1.07x` – `1.14x`) ở các nhịp cắt để video sinh động, giữ chân người xem.

### 3. Tab `💬 Phụ Đề & Âm Thanh`
- **Tự động tạo phụ đề Pop-up:** Bật/tắt phụ đề tự động bằng Whisper + sửa lỗi chính tả tiếng Việt.
- **Phong cách phụ đề:**
  - `TikTok Highlight Vàng`: Chữ trắng viền đen, từ khóa/giá tiền tô vàng nổi bật.
  - `Modern Glow Cyan`: Phong cách công nghệ phát sáng xanh dương.
  - `Tối giản Vlog`: Chữ thanh lịch, gọn gàng.
- **Xử lý giọng Studio:** Khử tạp âm, tăng độ trong trẻo giọng nói và chuẩn hóa âm lượng `-14 LUFS`.
- **Hiệu ứng âm thanh SFX:** Tự chèn âm thanh chuyển cảnh & đồ họa (`Whoosh`, `Pop`, `Ding`, `Tick`, `Boom`).
- **Thêm nhạc nền tự động (BGM):** Mặc định **Tắt** để bạn dễ thêm nhạc trend trực tiếp trên TikTok/Reels; bật nếu muốn app tự lồng nhạc nền có tự động hạ tiếng (ducking) khi có giọng nói.

### 4. Tab `🤖 Gemini Pro`
- Cho phép chọn mô hình Gemini (`Gemini 3.5 Flash-Lite`, `Gemini 3.8 Flash`, `Gemini 4 Argon`) qua **Google API Key** cá nhân hoặc chế độ **Antigravity Linked**.
- Tự động fallback sang mô hình khả dụng khác nếu mô hình chính bị giới hạn quota.

### 5. Tab `✨ Tạo Video AI` (Quảng Cáo Affiliate TikTok)
Dành riêng cho làm video bán hàng **TikTok Affiliate** từ ảnh sản phẩm (không cần quay video):
1. **Nạp ảnh sản phẩm:** Kéo thả trực tiếp ảnh (`.jpg`, `.png`, `.webp`) vào cửa sổ app hoặc bấm **🖼️ Chọn Ảnh Sản Phẩm** / **📂 Chọn Folder Ảnh**.
2. **Nhập thông tin sản phẩm:** Điền **Tên sản phẩm**, **Giá / Deal Sốc** (VD: `CHỈ 199K`, `GIẢM 50%`) và chọn 1 trong 4 **Chủ đề AI** (`Cyber AI Tech`, `Viral TikTok Affiliate`, `Luxury AI Studio`, `Clean Apple Tech`).
3. **Chọn Giọng đọc AI & Nhịp điệu:** Bật/tắt **🎙️ Giọng AI đọc thoại**, chọn giọng `Nữ Hoài My - Neural AI`, `Nam Minh - Neural AI` hoặc `Nữ Google AI (Siêu ổn định)`, bấm **🔊 Nghe Thử** để nghe trước, chỉnh tốc độ đọc (`+12%`, `+20%`, `+0%`), tuỳ chọn nhạc nền BGM & SFX.
4. **Nhập lời thoại hoặc bấm `✨ AI Viết Kịch Bản Chốt Đơn`:** Bạn có thể dán sẵn lời thoại bán hàng hoặc chỉ nhập tên sản phẩm/ý tưởng rồi để Gemini AI tự viết kịch bản chốt đơn cuốn hút.
5. **Bấm `🎬 TẠO VIDEO AI QUẢNG CÁO TIKTOK AFFILIATE`:** Phần mềm tự xuất video `*_AI_affiliate_*.mp4` (9:16) kèm file `TIKTOK_AFFILIATE_SEO_*.md`.

---

## 📦 Sản Phẩm Đầu Ra

Sau khi xử lý xong, trong thư mục `output` sẽ có:
1. **Video thành phẩm (`*_review_tiktok.mp4` hoặc `*_edited_*.mp4`):** Đã hoàn chỉnh hình ảnh, phụ đề, đồ họa và âm thanh — sẵn sàng đăng lên TikTok, Reels, Shorts.
2. **Tài liệu hướng dẫn đăng bài (`TIKTOK_SEO_GUIDE_*.md`):** Gồm gợi ý tiêu đề thu hút, caption chuẩn SEO, bộ hashtag và từ khóa giúp video dễ lên xu hướng.

---

## 📂 Cấu Trúc Thư Mục Dự Án

```text
app/
├── main.py                     # Điểm khởi chạy chính của ứng dụng
├── run_app.bat                 # Khởi chạy ứng dụng kèm console log
├── run_app_silent.vbs          # Khởi chạy ứng dụng ẩn cửa sổ dòng lệnh
├── create_shortcut.bat         # Tạo icon shortcut ngoài Desktop
├── config.json                 # Lưu tự động các thiết lập người dùng & API Key
├── config/
│   └── settings.py             # Quản lý cấu hình mặc định và đọc/ghi config.json
├── gui/
│   └── app_window.py           # Giao diện CustomTkinter (Dark Mode, Drag & Drop)
├── core/
│   ├── video_engine.py         # Engine cắt ghép, zoom, burn phụ đề và render FFmpeg
│   ├── studio_engine.py        # Engine dựng Tech Review Studio (ASS vector, SFX, HDR→SDR)
│   ├── transcriber.py          # Nhận diện giọng nói & word timestamps (Faster-Whisper)
│   ├── subtitle_generator.py   # Tạo phụ đề Highlight nhiều phong cách
│   ├── audio_processor.py      # Xử lý âm thanh phòng thu (-14 LUFS, lọc ồn, cắt lặng)
│   └── ai_gemini.py            # Kết nối Gemini AI phân tích kịch bản, hook & SEO
└── assets/
    ├── app_icon.ico            # Biểu tượng ứng dụng
    ├── fonts/                  # Bộ font Segoe UI (Regular, Bold, Black)
    └── bgm/                    # Nhạc nền mẫu (chill_tech.wav)
```

---

## 🛠️ Mẹo & Xử Lý Sự Cố Thường Gặp

- **Kéo thả file không hoạt động:** Đảm bảo đã cài thư viện `windnd` (`pip install windnd`). Nếu vẫn không được, bạn có thể dùng 2 nút **📂 Chọn Folder Chứa Video** hoặc **🎥 Chọn File Lẻ...**.
- **Lỗi kết nối Gemini AI / hết quota:**
  - Kiểm tra lại API Key đã copy đầy đủ chưa (không dư khoảng trắng).
  - Chuyển sang mô hình `Gemini 3.5 Flash-Lite (Google API Key - Khuyên dùng)` và nhấn **⚡ Kiểm tra kết nối AI**.
- **Render chậm:**
  - Chuyển FPS từ `60 FPS` xuống `30 FPS` ở tab **🎨 Phong Cách & Studio**.
  - Đảm bảo driver card đồ họa (NVIDIA/Intel/AMD) đã được cập nhật để FFmpeg tự bật mã hóa phần cứng.
- **Lần đầu chạy hơi lâu ở bước Whisper:** Ứng dụng cần nạp mô hình nhận diện giọng nói `faster-whisper-small`. Các lần sau mô hình đã được cache nên sẽ chạy rất nhanh.
- **Đặt tên file khi dựng nhiều clip:** Nếu thư mục có nhiều video nối tiếp nhau, hãy đánh số đầu tên file (`1_mo_dau.mp4`, `2_test_nuoc.mp4`, ...) để ứng dụng sắp xếp đúng thứ tự tự nhiên.

---

## 📞 Thông Tin Tác Giả

- **Tác giả:** Hoàng Ngọc Minh
- **Liên hệ công việc:** `0976955803`
