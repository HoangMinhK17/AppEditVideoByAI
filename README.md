# 🎬 AUTO VIDEO EDITOR AI — TECH REVIEW STUDIO (Gemini Pro & Whisper)

Phần mềm tự động hóa biên tập và dựng video ngắn chuyên nghiệp (TikTok, Facebook Reels, YouTube Shorts) theo đúng **form Tech Review Studio** của 5 video mẫu (`F30`, `Soditech P6W`, `SID 215`, `Eroc Mini`, và `So sánh Eroc vs SID 215`) chỉ với 1 click chuột.

---

## 🌟 TÍNH NĂNG NỔI BẬT (CHUẨN FORM TECH REVIEW STUDIO)

1. **Bố cục Tech Review Studio (`1080×1920`, `60fps`):**
   - **Nền mờ tối Vignette động** + **Khung video bo góc `1000×820` (`RAD=38`)** tại vị trí `(40, 400)` có viền trắng mịn `2.5px` và bóng đổ chiều sâu.
   - **Thanh tiến trình đỏ (Progress Bar)** chạy mượt ngay dưới khung video (`y=1238`).
   - **Tự động chuyển đổi HDR 10-bit (iPhone `.MOV` HLG/PQ) sang SDR `BT.709`** bằng thuật toán Hable tonemapping, giữ màu da và sản phẩm chuẩn xác, không bị cháy sáng.
   - **Lấy nét khung dọc thông minh (`cy=0.56`):** Tự động dời trọng tâm xuống vùng sản phẩm & bàn tay, loại bỏ mép bàn phím/vật thừa phía trên.

2. **Viral Hook 3–5s đầu + Chớp trắng chuyển cảnh (`White Flash`):**
   - Tự động chọn câu nói đắt giá nhất (báo giá, thời gian trải nghiệm, màn test chống nước...) đưa lên đầu video.
   - Hiển thị **Tiêu đề Hook 2 tầng** (dòng trên Trắng + dòng chính Vàng `FFD60A` phóng to pop-in), **Badge đỏ** góc trên-trái và hiệu ứng **Flash trắng + Whoosh/Boom SFX** khi vào nội dung chính.

3. **Header Cố Định & Hệ Thống Đồ Họa Động (ASS Vector Overlays):**
   - **Header cố định sau Hook:** Nhãn Pill đỏ (`REVIEW` / `SO SÁNH`), Tên sản phẩm 2 màu (Trắng + Đỏ) và dòng tóm tắt tính năng nối bằng dấu `•`.
   - **Lower-third giới thiệu sản phẩm** khi mở đầu bài review.
   - **5–9 Thẻ kính (`Glass Cards`) + Vector Icon + Chip màu (`RED`/`GREEN`/`CYAN`)** tự động xuất hiện đúng nhịp lời nói (Thiết kế, Lưỡi kép 3D, Chống nước, Động cơ, Cổng sạc Type-C, Nhược điểm, Giá bán...).
   - **Sóng âm 9 cột (`Cyan Equalizer Spectrum`)** tự động nhảy động khi người nói test tiếng động cơ / tiếng click (đồng thời giữ nguyên đoạn âm thanh test máy, không bị cắt nhầm).
   - **Bảng `TỔNG KẾT` (Checklist Card)** với hiệu ứng dấu tích xanh (`check`) + âm thanh `tick` từng dòng.
   - **Hiệu ứng nổ giá (`Price Pop`):** Phóng to mức giá màu vàng ở tâm khung hình kèm tem xanh nghiêng (`RẤT ĐÁNG MUA` / `ĐÁNG MUA`).
   - **Màn kết CTA:** Nút đỏ `FOLLOW ĐỂ XEM REVIEW TIẾP` + biểu tượng trái tim đỏ đập nhịp + lời nhắc comment.

4. **Phụ đề Pop-up Chuẩn TikTok (`Segoe UI Black`):**
   - Đặt tại vị trí `y=1355` (vùng an toàn dưới khung video), chữ trắng viền đen sắc nét, tự động tô vàng (`#FFD60A`) từ khóa quan trọng, số liệu và giá tiền.
   - Tự động sửa lỗi nhận diện tên riêng tiếng Việt (`SID 215`, `Eroc`, `Soditech P6W`, `Type-C`, `voucher`...).

5. **Ghép Đa Clip Theo Bối Cảnh (Contextual Multi-Clip Splicing):**
   - Khi bạn kéo thả 1 folder có nhiều video (ví dụ 1 video review chính + 1 video ngắn test chống nước/B-roll), app sẽ tự động chèn video test vào đúng đoạn trong video chính đang nói về tính năng đó.

6. **Âm Thanh Phòng Thu (`-14 LUFS`) + Hiệu Ứng SFX Tự Động:**
   - Lọc tạp âm (`highpass=f=80`, `afftdn=nf=-28`), EQ tăng độ sáng giọng (`3500Hz`), Compressor và chuẩn hóa âm lượng `-14 LUFS`.
   - Tự động tổng hợp và chèn 5 hiệu ứng âm thanh (`whoosh`, `pop`, `ding`, `tick`, `boom`) khớp từng khung hình với đồ họa.

---

## 🚀 HƯỚNG DẪN SỬ DỤNG NHANH

1. *(Tạo icon ngoài màn hình - làm 1 lần sau khi tải từ Git)*: Nhấp đúp vào **`create_shortcut.bat`** để tự động tạo icon **Auto Video Editor AI** ngoài Desktop.
2. Mở ứng dụng trực tiếp từ icon ngoài Desktop (hoặc nhấp đúp **`run_app.bat`** / **`run_app_silent.vbs`** trong thư mục dự án).
3. **Kéo thả** folder chứa video hoặc chọn file video cần edit vào khung **KÉO THẢ FOLDER HOẶC VIDEO VÀO ĐÂY**.
4. Chọn nơi lưu (mặc định tự tạo thư mục `output` ngay trong folder video của bạn).
5. *(Tuỳ chọn)* Ở tab **🎨 Phong Cách & Studio**, bạn có thể để trống ô **Tên sản phẩm** để AI tự nhận diện, hoặc gõ tên mong muốn (VD: `SID 215`, `EROC MINI`...).
6. Nhấn nút **🚀 BẮT ĐẦU TIẾN HÀNH EDIT** — app sẽ tự động xử lý từ A–Z và xuất ra:
   - File video `*_review_tiktok.mp4` chuẩn form Tech Review Studio.
   - File hướng dẫn đăng bài `TIKTOK_SEO_GUIDE_*.md` (tiêu đề, caption, hashtag, từ khóa ẩn).
