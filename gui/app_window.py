# -*- coding: utf-8 -*-
"""Modern CustomTkinter GUI for Auto Video Editor AI."""

import os
import sys
import re
import threading
import subprocess
import webbrowser
import tkinter as tk
from tkinter import filedialog, messagebox
import customtkinter as ctk

try:
    import windnd
    WINDND_AVAILABLE = True
except ImportError:
    WINDND_AVAILABLE = False

from config.settings import load_settings, save_settings
from core.video_engine import VideoEngine
from core.ai_gemini import GeminiClient


ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")


def _setup_entry_context_menu(entry_widget):
    """Thêm menu chuột phải (Cắt, Sao chép, Dán) cho ô nhập liệu để dễ dàng thao tác tiếng Việt."""
    inner = getattr(entry_widget, "_entry", entry_widget)
    menu = tk.Menu(inner, tearoff=0, bg="#2b2d30", fg="#ffffff", activebackground="#3b82f6", activeforeground="#ffffff")
    menu.add_command(label="Cắt (Cut)", command=lambda: inner.event_generate("<<Cut>>"))
    menu.add_command(label="Sao chép (Copy)", command=lambda: inner.event_generate("<<Copy>>"))
    menu.add_command(label="Dán (Paste)", command=lambda: inner.event_generate("<<Paste>>"))
    menu.add_separator()
    menu.add_command(label="Chọn tất cả (Select All)", command=lambda: inner.select_range(0, "end"))

    def _show_menu(event):
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()
        return "break"

    inner.bind("<Button-3>", _show_menu)



class AppWindow(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Auto Video Editor AI - Made by Hoàng Ngọc Minh - For work : 0976955803")
        self.geometry("1100x820")
        self.minsize(980, 740)
        icon_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "app_icon.ico")
        if os.path.exists(icon_path):
            try:
                self.iconbitmap(icon_path)
            except Exception:
                pass

        self.settings = load_settings()
        self.input_videos = []
        self.current_output_dir = ""
        self.is_processing = False
        self.last_rendered_video = None

        self._build_ui()
        self._init_drag_drop()

    def _build_ui(self):
        # Grid layout config
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # ------------------- 1. HEADER -------------------
        header_frame = ctk.CTkFrame(self, corner_radius=0, fg_color="#181a20")
        header_frame.grid(row=0, column=0, sticky="ew", padx=0, pady=0)
        header_frame.grid_columnconfigure(0, weight=1)

        header_title = ctk.CTkLabel(
            header_frame,
            text="✨ AUTO VIDEO EDITOR AI",
            font=ctk.CTkFont(size=22, weight="bold"),
            text_color="#00e676"
        )
        header_title.grid(row=0, column=0, sticky="w", padx=24, pady=(14, 2))

        header_sub = ctk.CTkLabel(
            header_frame,
            text="Tech Review Studio Toàn Màn Hình 9:16 • Viral Hook 2 tầng • Thẻ kính Glass Card + Icon • Phụ đề Vàng + SFX",
            font=ctk.CTkFont(size=12),
            text_color="#94a3b8"
        )
        header_sub.grid(row=1, column=0, sticky="w", padx=24, pady=(0, 14))

        # ------------------- 2. MAIN CONTENT (Split: Left Config, Right Drop & Log) -------------------
        main_frame = ctk.CTkFrame(self, fg_color="transparent")
        main_frame.grid(row=1, column=0, sticky="nsew", padx=16, pady=12)
        main_frame.grid_columnconfigure(0, weight=6)
        main_frame.grid_columnconfigure(1, weight=5)
        main_frame.grid_rowconfigure(0, weight=1)

        # LEFT COLUMN: Drop Zone & Presets
        left_col = ctk.CTkScrollableFrame(main_frame, fg_color="#1e222b", corner_radius=12)
        left_col.grid(row=0, column=0, sticky="nsew", padx=(0, 8), pady=0)
        left_col.grid_columnconfigure(0, weight=1)

        # Drop Zone Card
        self.drop_frame = ctk.CTkFrame(left_col, fg_color="#282f3d", corner_radius=10, border_width=2, border_color="#3b82f6")
        self.drop_frame.grid(row=0, column=0, sticky="ew", padx=12, pady=12)
        self.drop_frame.grid_columnconfigure(0, weight=1)

        self.drop_label = ctk.CTkLabel(
            self.drop_frame,
            text="📥 KÉO THẢ FOLDER HOẶC VIDEO VÀO ĐÂY\n(Hỗ trợ các định dạng .mp4, .mov, .mkv, .avi)",
            font=ctk.CTkFont(size=15, weight="bold"),
            text_color="#e2e8f0"
        )
        self.drop_label.grid(row=0, column=0, padx=16, pady=(20, 10))

        btn_row = ctk.CTkFrame(self.drop_frame, fg_color="transparent")
        btn_row.grid(row=1, column=0, pady=(0, 18))

        btn_folder = ctk.CTkButton(
            btn_row,
            text="📂 Chọn Folder Chứa Video",
            command=self._select_folder,
            fg_color="#2563eb",
            hover_color="#1d4ed8",
            width=170,
            height=34
        )
        btn_folder.pack(side="left", padx=6)

        btn_files = ctk.CTkButton(
            btn_row,
            text="🎥 Chọn File Lẻ...",
            command=self._select_files,
            fg_color="#475569",
            hover_color="#334155",
            width=140,
            height=34
        )
        btn_files.pack(side="left", padx=6)

        # Detected Videos Info
        self.info_video_label = ctk.CTkLabel(
            left_col,
            text="Chưa chọn video nào.",
            font=ctk.CTkFont(size=13),
            text_color="#94a3b8",
            anchor="w",
            justify="left"
        )
        self.info_video_label.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 10))

        # Output Folder Picker
        out_frame = ctk.CTkFrame(left_col, fg_color="#282f3d", corner_radius=8)
        out_frame.grid(row=2, column=0, sticky="ew", padx=12, pady=6)
        out_frame.grid_columnconfigure(1, weight=1)

        out_label = ctk.CTkLabel(out_frame, text="Nơi lưu video:", font=ctk.CTkFont(weight="bold"))
        out_label.grid(row=0, column=0, padx=10, pady=8)

        self.out_entry = ctk.CTkEntry(out_frame, font=("Segoe UI", 13), placeholder_text="Mặc định: Tự tạo folder 'output' trong thư mục video")
        self.out_entry.grid(row=0, column=1, sticky="ew", padx=6, pady=8)
        _setup_entry_context_menu(self.out_entry)

        btn_browse_out = ctk.CTkButton(out_frame, text="Duyệt...", width=80, command=self._select_output_dir)
        btn_browse_out.grid(row=0, column=2, padx=10, pady=8)

        # TABVIEW FOR PRESET OPTIONS
        tabview = ctk.CTkTabview(left_col, fg_color="#282f3d", segmented_button_fg_color="#1e222b")
        tabview.grid(row=3, column=0, sticky="ew", padx=12, pady=12)

        tab_format = tabview.add("🎨 Phong Cách & Studio")
        tab_cuts = tabview.add("✂ Cắt Gọt AI")
        tab_sub = tabview.add("💬 Phụ Đề & Âm Thanh")
        tab_gemini = tabview.add("🤖 Gemini Pro")

        # --- Tab 1: Style, Studio Header & Quality ---
        tab_format.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(tab_format, text="Phong cách dựng:", font=ctk.CTkFont(weight="bold")).grid(row=0, column=0, sticky="w", padx=10, pady=6)
        self.combo_edit_style = ctk.CTkComboBox(
            tab_format,
            values=[
                "Tech Review Studio (Toàn màn hình 9:16 + Thẻ đồ họa + Hook + SFX)",
                "Full-screen Nhanh (Cắt khoảng lặng + Phụ đề toàn màn hình)"
            ]
        )
        if str(self.settings.get("edit_style", "tech_review_studio")).lower() == "fullscreen_fast":
            self.combo_edit_style.set("Full-screen Nhanh (Cắt khoảng lặng + Phụ đề toàn màn hình)")
        else:
            self.combo_edit_style.set("Tech Review Studio (Toàn màn hình 9:16 + Thẻ đồ họa + Hook + SFX)")
        self.combo_edit_style.grid(row=0, column=1, sticky="ew", padx=10, pady=6)

        ctk.CTkLabel(tab_format, text="Tên sản phẩm (Header):").grid(row=1, column=0, sticky="w", padx=10, pady=6)
        self.entry_product_name = ctk.CTkEntry(
            tab_format,
            font=("Segoe UI", 13),
            placeholder_text="Bỏ trống = Tự động nhận diện (hoặc nhập: SID 215, EROC MINI, SODITECH P6W...)"
        )
        if self.settings.get("product_name"):
            self.entry_product_name.insert(0, str(self.settings.get("product_name")))
        self.entry_product_name.grid(row=1, column=1, sticky="ew", padx=10, pady=6)
        _setup_entry_context_menu(self.entry_product_name)

        ctk.CTkLabel(tab_format, text="Nhãn Pill đỏ (Header):").grid(row=2, column=0, sticky="w", padx=10, pady=6)
        self.combo_pill_label = ctk.CTkComboBox(
            tab_format,
            values=["REVIEW", "SO SÁNH", "TRẢI NGHIỆM", "UNBOX", "TEST THỰC TẾ"]
        )
        self.combo_pill_label.set(str(self.settings.get("pill_label", "REVIEW") or "REVIEW"))
        self.combo_pill_label.grid(row=2, column=1, sticky="ew", padx=10, pady=6)

        ctk.CTkLabel(tab_format, text="Trọng tâm khung dọc:").grid(row=3, column=0, sticky="w", padx=10, pady=6)
        self.combo_focus_y = ctk.CTkComboBox(
            tab_format,
            values=[
                "Tự động lấy nét sản phẩm & tay (Khử mép bàn phím trên - cy=0.56)",
                "Lấy nét thấp hơn (cy=0.60)",
                "Chính giữa khung hình (cy=0.50)"
            ]
        )
        fy = float(self.settings.get("studio_focus_y", 0.56))
        if abs(fy - 0.60) < 0.02:
            self.combo_focus_y.set("Lấy nét thấp hơn (cy=0.60)")
        elif abs(fy - 0.50) < 0.02:
            self.combo_focus_y.set("Chính giữa khung hình (cy=0.50)")
        else:
            self.combo_focus_y.set("Tự động lấy nét sản phẩm & tay (Khử mép bàn phím trên - cy=0.56)")
        self.combo_focus_y.grid(row=3, column=1, sticky="ew", padx=10, pady=6)

        ctk.CTkLabel(tab_format, text="Tỉ lệ & FPS:").grid(row=4, column=0, sticky="w", padx=10, pady=6)
        fps_row = ctk.CTkFrame(tab_format, fg_color="transparent")
        fps_row.grid(row=4, column=1, sticky="ew", padx=10, pady=6)
        fps_row.grid_columnconfigure(0, weight=1)
        fps_row.grid_columnconfigure(1, weight=1)
        self.combo_aspect = ctk.CTkComboBox(
            fps_row,
            values=["9:16 (TikTok/Shorts dọc)", "16:9 (YouTube ngang)", "1:1 (Vuông Feed)", "Gốc (Original)"]
        )
        saved_ar = str(self.settings.get("aspect_ratio", "9:16"))
        if saved_ar == "16:9":
            self.combo_aspect.set("16:9 (YouTube ngang)")
        elif saved_ar == "1:1":
            self.combo_aspect.set("1:1 (Vuông Feed)")
        elif saved_ar == "original":
            self.combo_aspect.set("Gốc (Original)")
        else:
            self.combo_aspect.set("9:16 (TikTok/Shorts dọc)")
        self.combo_aspect.grid(row=0, column=0, sticky="ew", padx=(0, 4))

        self.combo_fps = ctk.CTkComboBox(fps_row, values=["60 FPS (Mượt chuẩn mẫu)", "30 FPS (Render nhanh)"])
        if int(self.settings.get("studio_fps", 60)) == 30:
            self.combo_fps.set("30 FPS (Render nhanh)")
        else:
            self.combo_fps.set("60 FPS (Mượt chuẩn mẫu)")
        self.combo_fps.grid(row=0, column=1, sticky="ew", padx=(4, 0))

        ctk.CTkLabel(tab_format, text="Chất lượng xuất:").grid(row=5, column=0, sticky="w", padx=10, pady=6)
        self.combo_quality = ctk.CTkComboBox(tab_format, values=["CRF 18 (Cực nét / Khuyên dùng)", "CRF 21 (Tiêu chuẩn)", "CRF 24 (File nhẹ)"])
        saved_crf = int(self.settings.get("quality_crf", 18))
        if saved_crf >= 24:
            self.combo_quality.set("CRF 24 (File nhẹ)")
        elif saved_crf >= 21:
            self.combo_quality.set("CRF 21 (Tiêu chuẩn)")
        else:
            self.combo_quality.set("CRF 18 (Cực nét / Khuyên dùng)")
        self.combo_quality.grid(row=5, column=1, sticky="ew", padx=10, pady=6)

        # --- Tab 2: Smart Cuts & Hooks ---
        tab_cuts.grid_columnconfigure(0, weight=1)
        self.sw_silence = ctk.CTkSwitch(tab_cuts, text="Tự động khử khoảng lặng & cắt câu nói vấp/lặp (Silence & Retake Cut)")
        if self.settings.get("cut_silence", True):
            self.sw_silence.select()
        self.sw_silence.grid(row=0, column=0, sticky="w", padx=10, pady=8)

        self.sw_hook = ctk.CTkSwitch(tab_cuts, text="Tự động tạo Viral Hook 3-5s đầu (Tiêu đề 2 tầng + Badge đỏ + Chớp trắng)")
        if self.settings.get("create_hook", True):
            self.sw_hook.select()
        self.sw_hook.grid(row=1, column=0, sticky="w", padx=10, pady=8)

        self.sw_zoom = ctk.CTkSwitch(tab_cuts, text="Dynamic Camera Zoom (Zoom luân phiên 1.07x & Zoom cận 1.14x khi test máy)")
        if self.settings.get("dynamic_zoom", True):
            self.sw_zoom.select()
        self.sw_zoom.grid(row=2, column=0, sticky="w", padx=10, pady=8)

        # --- Tab 3: Subtitles & Audio ---
        tab_sub.grid_columnconfigure(1, weight=1)
        self.sw_subtitles = ctk.CTkSwitch(tab_sub, text="Tự động tạo phụ đề Pop-up Segoe UI Black (Chữ trắng + Từ khóa vàng)")
        if self.settings.get("generate_subtitles", True):
            self.sw_subtitles.select()
        self.sw_subtitles.grid(row=0, column=0, columnspan=2, sticky="w", padx=10, pady=6)

        ctk.CTkLabel(tab_sub, text="Phong cách phụ đề:").grid(row=1, column=0, sticky="w", padx=10, pady=6)
        self.combo_sub_style = ctk.CTkComboBox(
            tab_sub,
            values=["TikTok Highlight Vàng (Chữ trắng, từ khóa vàng)", "Modern Glow Cyan (Phong cách công nghệ)", "Tối giản Vlog (Chữ thanh lịch)"]
        )
        saved_sub = str(self.settings.get("subtitle_style", "tiktok_yellow"))
        if saved_sub == "modern_glow":
            self.combo_sub_style.set("Modern Glow Cyan (Phong cách công nghệ)")
        elif saved_sub == "minimal_vlog":
            self.combo_sub_style.set("Tối giản Vlog (Chữ thanh lịch)")
        else:
            self.combo_sub_style.set("TikTok Highlight Vàng (Chữ trắng, từ khóa vàng)")
        self.combo_sub_style.grid(row=1, column=1, sticky="ew", padx=10, pady=6)

        self.sw_voice_clean = ctk.CTkSwitch(tab_sub, text="Xử lý giọng Studio (Khử ồn afftdn + EQ 3.5kHz + Nén + Chuẩn -14 LUFS)")
        if self.settings.get("voice_enhancement", True):
            self.sw_voice_clean.select()
        self.sw_voice_clean.grid(row=2, column=0, columnspan=2, sticky="w", padx=10, pady=6)

        self.sw_sfx = ctk.CTkSwitch(tab_sub, text="Hiệu ứng âm thanh chuyển cảnh & đồ họa SFX (Whoosh, Pop, Ding, Tick, Boom)")
        if self.settings.get("studio_sfx", True):
            self.sw_sfx.select()
        self.sw_sfx.grid(row=3, column=0, columnspan=2, sticky="w", padx=10, pady=6)

        self.sw_bgm = ctk.CTkSwitch(tab_sub, text="Thêm nhạc nền tự động (BGM ducking - mặc định tắt để thêm nhạc треnd TikTok)")
        if self.settings.get("studio_bgm", False):
            self.sw_bgm.select()
        self.sw_bgm.grid(row=4, column=0, columnspan=2, sticky="w", padx=10, pady=6)

        # --- Tab 4: Gemini Pro AI Account ---
        tab_gemini.grid_columnconfigure(1, weight=1)
        gemini_intro = ctk.CTkLabel(
            tab_gemini,
            text="✨ Đồng bộ trực tiếp với Antigravity IDE (Dùng tài khoản đang đăng nhập, không cần nhập API Key):\n"
                 "• Gemini 3.8 Flash: Siêu nhanh, xử lý tức thì (Còn 97% Quota)\n"
                 "• Gemini 4 Argon: Đỉnh cao phân tích kịch bản & SEO (Còn 51% Quota)\n"
                 "(Nếu muốn dùng API Key cá nhân riêng từ Google AI Studio, bạn có thể dán vào ô bên dưới).",
            wraplength=480,
            justify="left",
            text_color="#38bdf8"
        )
        gemini_intro.grid(row=0, column=0, columnspan=2, sticky="w", padx=10, pady=(6, 10))

        ctk.CTkLabel(tab_gemini, text="Mô hình AI:").grid(row=1, column=0, sticky="w", padx=10, pady=6)
        valid_models = [
            "Gemini 3.5 Flash-Lite (Google API Key - Khuyên dùng)",
            "Gemini 3.8 Flash (Google API Key)",
            "Gemini 4 Argon (Google API Key)",
            "Gemini 3.8 Flash (Antigravity Linked)",
            "Gemini 4 Argon (Antigravity Linked)"
        ]
        self.combo_gemini_model = ctk.CTkComboBox(
            tab_gemini,
            values=valid_models
        )
        saved_model = self.settings.get("gemini_model", "Gemini 3.5 Flash-Lite (Google API Key - Khuyên dùng)")
        # Backwards compatibility check
        matched = [v for v in valid_models if v == saved_model]
        if matched:
            default_model = matched[0]
        elif "Antigravity" in saved_model:
            default_model = "Gemini 3.8 Flash (Antigravity Linked)"
        elif "3.8" in saved_model:
            default_model = "Gemini 3.8 Flash (Google API Key)"
        else:
            default_model = "Gemini 3.5 Flash-Lite (Google API Key - Khuyên dùng)"
        self.combo_gemini_model.set(default_model)
        self.combo_gemini_model.grid(row=1, column=1, sticky="ew", padx=10, pady=6)

        ctk.CTkLabel(tab_gemini, text="Gemini API Key:").grid(row=2, column=0, sticky="w", padx=10, pady=6)
        self.entry_gemini_key = ctk.CTkEntry(tab_gemini, font=("Segoe UI", 13), show="•", placeholder_text="Dán API Key từ Google AI Studio vào đây")
        if self.settings.get("gemini_api_key"):
            self.entry_gemini_key.insert(0, self.settings.get("gemini_api_key"))
        self.entry_gemini_key.grid(row=2, column=1, sticky="ew", padx=10, pady=6)
        _setup_entry_context_menu(self.entry_gemini_key)

        gemini_btn_row = ctk.CTkFrame(tab_gemini, fg_color="transparent")
        gemini_btn_row.grid(row=3, column=0, columnspan=2, pady=12)

        btn_test_gemini = ctk.CTkButton(
            gemini_btn_row,
            text="⚡ Kiểm tra kết nối AI",
            command=self._test_gemini_connection,
            fg_color="#0284c7",
            hover_color="#0369a1",
            width=160
        )
        btn_test_gemini.pack(side="left", padx=6)

        btn_get_key = ctk.CTkButton(
            gemini_btn_row,
            text="🔑 Lấy Key Google AI Studio",
            command=lambda: webbrowser.open("https://aistudio.google.com/app/apikey"),
            fg_color="#334155",
            hover_color="#1e293b",
            width=180
        )
        btn_get_key.pack(side="left", padx=6)

        # RIGHT COLUMN: Progress & Console Log
        right_col = ctk.CTkFrame(main_frame, fg_color="#1e222b", corner_radius=12)
        right_col.grid(row=0, column=1, sticky="nsew", padx=(8, 0), pady=0)
        right_col.grid_columnconfigure(0, weight=1)
        right_col.grid_rowconfigure(2, weight=1)

        # Action Button Card
        self.btn_start = ctk.CTkButton(
            right_col,
            text="🚀 BẮT ĐẦU TIẾN HÀNH EDIT",
            command=self._start_process,
            font=ctk.CTkFont(size=18, weight="bold"),
            fg_color="#10b981",
            hover_color="#059669",
            height=54,
            corner_radius=8
        )
        self.btn_start.grid(row=0, column=0, sticky="ew", padx=16, pady=(16, 10))

        # Progress bar
        self.prog_frame = ctk.CTkFrame(right_col, fg_color="transparent")
        self.prog_frame.grid(row=1, column=0, sticky="ew", padx=16, pady=4)
        self.prog_frame.grid_columnconfigure(0, weight=1)

        self.prog_label = ctk.CTkLabel(self.prog_frame, text="Sẵn sàng thực hiện.", font=ctk.CTkFont(size=12), text_color="#cbd5e1")
        self.prog_label.grid(row=0, column=0, sticky="w")

        self.prog_bar = ctk.CTkProgressBar(self.prog_frame, orientation="horizontal", height=12)
        self.prog_bar.set(0.0)
        self.prog_bar.grid(row=1, column=0, sticky="ew", pady=(4, 8))

        # Real-time Log Console
        ctk.CTkLabel(right_col, text="📋 Tiến trình thời gian thực (Live Logs):", font=ctk.CTkFont(weight="bold")).grid(row=2, column=0, sticky="w", padx=16, pady=(4, 0))

        self.log_box = ctk.CTkTextbox(right_col, fg_color="#111317", text_color="#38bdf8", font=ctk.CTkFont(family="Consolas", size=11))
        self.log_box.grid(row=3, column=0, sticky="nsew", padx=16, pady=(4, 12))
        right_col.grid_rowconfigure(3, weight=1)

        # Completion Action Bar (Enabled after render)
        self.action_bar = ctk.CTkFrame(right_col, fg_color="transparent")
        self.action_bar.grid(row=4, column=0, sticky="ew", padx=16, pady=(0, 16))

        self.btn_open_folder = ctk.CTkButton(
            self.action_bar,
            text="📂 Mở Thư Mục Kết Quả",
            command=self._open_output_dir,
            fg_color="#3b82f6",
            hover_color="#2563eb",
            height=34,
            state="disabled"
        )
        self.btn_open_folder.pack(side="left", expand=True, fill="x", padx=(0, 4))

        self.btn_play_video = ctk.CTkButton(
            self.action_bar,
            text="▶ Xem Video Ngay",
            command=self._play_output_video,
            fg_color="#8b5cf6",
            hover_color="#7c3aed",
            height=34,
            state="disabled"
        )
        self.btn_play_video.pack(side="left", expand=True, fill="x", padx=(4, 0))

        self._log("Hệ thống Auto Video Editor AI đã khởi động thành công.")

    def _init_drag_drop(self):
        if WINDND_AVAILABLE:
            try:
                windnd.hook_dropfiles(self, func=self._on_drop_files)
                self._log("✅ Kéo thả Windows Drag & Drop đã sẵn sàng.")
            except Exception as e:
                self._log(f"Lưu ý Drag & Drop: {e}")
        else:
            self._log("Lưu ý: Bạn có thể chọn file bằng các nút bấm.")

    def _on_drop_files(self, files):
        if not files:
            return
        decoded_files = [f.decode("utf-8") if isinstance(f, bytes) else str(f) for f in files]
        self._handle_input_paths(decoded_files)

    def _handle_input_paths(self, paths):
        try:
            valid_videos = []
            video_exts = {".mp4", ".mov", ".mkv", ".avi", ".webm"}

            for raw_p in paths:
                p = os.path.normpath(str(raw_p).strip().strip('"').strip("'"))
                if os.path.isdir(p):
                    # Search all videos in folder, skipping output and temp subfolders
                    for root, dirs, files in os.walk(p):
                        dirs[:] = [d for d in dirs if d.lower() not in {"output", "_temp_work", ".git", "cache"}]
                        for f in files:
                            ext = os.path.splitext(f)[1].lower()
                            f_lower = f.lower()
                            is_old_render = any(marker in f_lower for marker in ["_edited_", "_merged", "_review_tiktok", "spliced_video", "norm_clip_"])
                            if ext in video_exts and not f.startswith("._") and not f.startswith("~") and not is_old_render:
                                valid_videos.append(os.path.join(root, f))
                elif os.path.isfile(p) and os.path.splitext(p)[1].lower() in video_exts:
                    valid_videos.append(p)

            if not valid_videos:
                messagebox.showwarning("Thông báo", "Không tìm thấy file video hợp lệ (.mp4, .mov, .mkv) trong vị trí đã chọn!", parent=self)
                return

            def _natural_sort_key(s):
                return [int(text) if text.isdigit() else text.lower() for text in re.split(r'(\d+)', os.path.basename(s))]

            self.input_videos = sorted(list(set(valid_videos)), key=_natural_sort_key)
            first_dir = os.path.dirname(self.input_videos[0])
            self.current_output_dir = os.path.join(first_dir, "output")
            self.out_entry.delete(0, "end")
            self.out_entry.insert(0, self.current_output_dir)

            names = [os.path.basename(v) for v in self.input_videos]
            preview_text = f"Đã chọn {len(self.input_videos)} video:\n- " + "\n- ".join(names[:4])
            if len(names) > 4:
                preview_text += f"\n... và {len(names) - 4} video khác."

            self.info_video_label.configure(text=preview_text, text_color="#4ade80")
            self._log(f"Đã nhận {len(self.input_videos)} video đầu vào: {', '.join(names)}")
        except Exception as e:
            self._log(f"❌ Lỗi khi chọn file: {e}")
            messagebox.showerror("Lỗi", f"Không thể nạp file/folder: {e}", parent=self)

    def _select_folder(self):
        folder = filedialog.askdirectory(title="Chọn thư mục chứa video cần edit", parent=self)
        if folder:
            self._handle_input_paths([folder])

    def _select_files(self):
        files = filedialog.askopenfilenames(
            title="Chọn các file video cần edit",
            filetypes=[("Video Files", "*.mp4 *.mov *.mkv *.avi *.webm"), ("All Files", "*.*")],
            parent=self
        )
        if files:
            self._handle_input_paths(list(files))

    def _select_output_dir(self):
        folder = filedialog.askdirectory(title="Chọn thư mục lưu video kết quả", parent=self)
        if folder:
            self.current_output_dir = folder
            self.out_entry.delete(0, "end")
            self.out_entry.insert(0, folder)

    def _log(self, msg):
        self.log_box.insert("end", f"{msg}\n")
        self.log_box.see("end")

    def _test_gemini_connection(self):
        key = self.entry_gemini_key.get().strip()
        model = self.combo_gemini_model.get().strip()
        if not key and "Antigravity" not in model:
            messagebox.showwarning("Thiếu API Key", "Vui lòng nhập Gemini API Key trước khi kiểm tra, hoặc chọn chế độ 'Antigravity Linked' để dùng tài khoản đang đăng nhập!")
            return

        self._log(f"Đang kiểm tra kết nối với mô hình {model}...")
        client = GeminiClient(key, model)
        ok, msg = client.test_connection()
        if ok:
            messagebox.showinfo("Thành công", msg)
            self._log(f"✅ {msg}")
            # Save settings
            self.settings["gemini_api_key"] = key
            self.settings["gemini_model"] = model
            save_settings(self.settings)
        else:
            messagebox.showerror("Thất bại", msg)
            self._log(f"❌ {msg}")

    def _start_process(self):
        if self.is_processing:
            return

        if not self.input_videos:
            messagebox.showwarning("Chưa có video", "Vui lòng kéo thả hoặc chọn folder/video trước khi tiến hành!")
            return

        output_dir = self.out_entry.get().strip()
        if not output_dir:
            output_dir = os.path.join(os.path.dirname(self.input_videos[0]), "output")
        self.current_output_dir = output_dir

        # Gather user options
        style_choice = self.combo_edit_style.get()
        edit_style = "fullscreen_fast" if "Full-screen" in style_choice else "tech_review_studio"

        ar_choice = self.combo_aspect.get()
        aspect_ratio = "9:16"
        if "16:9" in ar_choice:
            aspect_ratio = "16:9"
        elif "1:1" in ar_choice:
            aspect_ratio = "1:1"
        elif "Gốc" in ar_choice:
            aspect_ratio = "original"

        fps_choice = self.combo_fps.get()
        fps_val = 30 if "30" in fps_choice else 60

        qual_choice = self.combo_quality.get()
        crf_val = 21 if "21" in qual_choice else (24 if "24" in qual_choice else 18)

        focus_choice = self.combo_focus_y.get()
        if "0.60" in focus_choice:
            focus_y = 0.60
        elif "0.50" in focus_choice:
            focus_y = 0.50
        else:
            focus_y = 0.56

        sub_choice = self.combo_sub_style.get()
        sub_style = "tiktok_yellow"
        if "Modern" in sub_choice:
            sub_style = "modern_glow"
        elif "Tối giản" in sub_choice:
            sub_style = "minimal_vlog"

        current_settings = {
            "gemini_api_key": self.entry_gemini_key.get().strip(),
            "gemini_model": self.combo_gemini_model.get().strip(),
            "enable_gemini": True,
            "edit_style": edit_style,
            "product_name": self.entry_product_name.get().strip(),
            "pill_label": self.combo_pill_label.get().strip() or "REVIEW",
            "studio_fps": fps_val,
            "studio_sfx": bool(self.sw_sfx.get()),
            "studio_bgm": bool(self.sw_bgm.get()),
            "studio_focus_y": focus_y,
            "studio_silence_db": self.settings.get("studio_silence_db", -35.0),
            "studio_silence_min": self.settings.get("studio_silence_min", 0.35),
            "aspect_ratio": aspect_ratio,
            "cut_silence": bool(self.sw_silence.get()),
            "silence_db": -35.0,
            "silence_min_dur": 0.35,
            "silence_pad": 0.12,
            "create_hook": bool(self.sw_hook.get()),
            "dynamic_zoom": bool(self.sw_zoom.get()),
            "generate_subtitles": bool(self.sw_subtitles.get()),
            "subtitle_style": sub_style,
            "subtitle_pos": "bottom",
            "whisper_model": "small",
            "voice_enhancement": bool(self.sw_voice_clean.get()),
            "loudnorm": True,
            "bgm_enabled": bool(self.sw_bgm.get()),
            "bgm_path": self.settings.get("bgm_path", ""),
            "bgm_volume": 0.14,
            "quality_crf": crf_val,
            "output_fps": fps_val,
            "video_encoder": self.settings.get("video_encoder", "auto"),
            "hw_decode": self.settings.get("hw_decode", True),
            "cpu_preset": self.settings.get("cpu_preset", "veryfast"),
            "whisper_device": self.settings.get("whisper_device", "auto")
        }
        self.settings = dict(current_settings)
        save_settings(current_settings)

        def _yn(v):
            return "BẬT" if v else "TẮT"

        self._log(
            f"⚙ Tùy chọn: Cắt lặng={_yn(current_settings['cut_silence'])} | "
            f"Hook={_yn(current_settings['create_hook'])} | "
            f"Zoom={_yn(current_settings['dynamic_zoom'])} | "
            f"Phụ đề={_yn(current_settings['generate_subtitles'])} | "
            f"Giọng Studio={_yn(current_settings['voice_enhancement'])} | "
            f"SFX={_yn(current_settings['studio_sfx'])} | "
            f"Nhạc nền={_yn(current_settings['studio_bgm'])}"
        )

        # UI State update
        self.is_processing = True
        self.btn_start.configure(state="disabled", text="⏳ ĐANG XỬ LÝ VIDEO TỰ ĐỘNG...")
        self.btn_open_folder.configure(state="disabled")
        self.btn_play_video.configure(state="disabled")
        self.prog_bar.set(0.0)

        # Launch background thread
        thread = threading.Thread(
            target=self._run_render_worker,
            args=(self.input_videos, output_dir, current_settings),
            daemon=True
        )
        thread.start()

    def _run_render_worker(self, input_videos, output_dir, settings):
        try:
            engine = VideoEngine(
                settings=settings,
                progress_callback=lambda pct: self.after(0, self._update_progress, pct),
                log_callback=lambda msg: self.after(0, self._log, msg)
            )
            result_video = engine.process_project(input_videos, output_dir)
            self.last_rendered_video = result_video
            self.after(0, self._on_finish_success, result_video)
        except Exception as e:
            self.after(0, self._on_finish_error, str(e))

    def _update_progress(self, pct):
        self.prog_bar.set(pct)
        self.prog_label.configure(text=f"Tiến độ: {int(pct * 100)}%")

    def _on_finish_success(self, result_video):
        self.is_processing = False
        self.btn_start.configure(state="normal", text="🚀 BẮT ĐẦU TIẾN HÀNH EDIT")
        self.btn_open_folder.configure(state="normal")
        self.btn_play_video.configure(state="normal")
        self._log(f"✅ Hoàn thành xuất sắc: {os.path.basename(result_video)}")
        messagebox.showinfo("Hoàn Tất", f"Video của bạn đã được edit và xuất xong thành công!\n\nĐường dẫn: {result_video}")

    def _on_finish_error(self, err_msg):
        self.is_processing = False
        self.btn_start.configure(state="normal", text="🚀 BẮT ĐẦU TIẾN HÀNH EDIT")
        self._log(f"❌ XẢY RA LỖI: {err_msg}")
        messagebox.showerror("Lỗi Quá Trình Edit", f"Đã có lỗi xảy ra:\n{err_msg}")

    def _open_output_dir(self):
        if self.current_output_dir and os.path.exists(self.current_output_dir):
            os.startfile(self.current_output_dir)
        elif self.last_rendered_video and os.path.exists(os.path.dirname(self.last_rendered_video)):
            os.startfile(os.path.dirname(self.last_rendered_video))

    def _play_output_video(self):
        if self.last_rendered_video and os.path.exists(self.last_rendered_video):
            os.startfile(self.last_rendered_video)


def run_gui():
    app = AppWindow()
    app.mainloop()


if __name__ == "__main__":
    run_gui()
