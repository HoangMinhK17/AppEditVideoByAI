# -*- coding: utf-8 -*-
"""Modern CustomTkinter GUI for Auto Video Editor AI."""

import os
import sys
import re
import shutil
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
from core.ai_video_generator import AIVideoGenerator


ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")


def _setup_entry_context_menu(entry_widget):
    """Thêm menu chuột phải (Cắt, Sao chép, Dán) cho ô nhập liệu để dễ dàng thao tác tiếng Việt."""
    inner = getattr(entry_widget, "_entry", getattr(entry_widget, "_textbox", entry_widget))
    menu = tk.Menu(inner, tearoff=0, bg="#2b2d30", fg="#ffffff", activebackground="#3b82f6", activeforeground="#ffffff")
    menu.add_command(label="Cắt (Cut)", command=lambda: inner.event_generate("<<Cut>>"))
    menu.add_command(label="Sao chép (Copy)", command=lambda: inner.event_generate("<<Copy>>"))
    menu.add_command(label="Dán (Paste)", command=lambda: inner.event_generate("<<Paste>>"))
    menu.add_separator()
    if hasattr(inner, "select_range"):
        menu.add_command(label="Chọn tất cả (Select All)", command=lambda: inner.select_range(0, "end"))
    else:
        menu.add_command(label="Chọn tất cả (Select All)", command=lambda: inner.tag_add("sel", "1.0", "end"))

    def _show_menu(event):
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()
        return "break"

    inner.bind("<Button-3>", _show_menu)



def _detect_google_drive_root():
    """Tự động phát hiện thư mục gốc của Google Drive for Desktop trên Windows (ví dụ G:\\My Drive)."""
    candidates = []
    # Ưu tiên ổ G: trước (mặc định của Google Drive for Desktop), sau đó quét các ổ khác
    drive_letters = ["G"] + [chr(c) for c in range(ord("D"), ord("Z") + 1) if chr(c) != "G"]
    for letter in drive_letters:
        root = f"{letter}:\\"
        if not os.path.exists(root):
            continue
        for sub in ("My Drive", "Drive của tôi"):
            p = os.path.join(root, sub)
            if os.path.isdir(p):
                return p
    user_home = os.path.expanduser("~")
    for sub in ("Google Drive", "My Drive", "Drive của tôi"):
        p = os.path.join(user_home, sub)
        if os.path.isdir(p):
            candidates.append(p)
    return candidates[0] if candidates else ""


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
        self.ai_product_images = []
        self.current_output_dir = ""
        self.is_processing = False
        self.last_rendered_video = None

        self._build_ui()
        self._init_drag_drop()

    def _build_ui(self):
        # Grid layout config
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # ------------------- 1. HEADER + MODE SWITCHER -------------------
        header_frame = ctk.CTkFrame(self, corner_radius=0, fg_color="#181a20")
        header_frame.grid(row=0, column=0, sticky="ew", padx=0, pady=0)
        header_frame.grid_columnconfigure(0, weight=1)

        title_box = ctk.CTkFrame(header_frame, fg_color="transparent")
        title_box.grid(row=0, column=0, sticky="w", padx=24, pady=(12, 12))

        header_title = ctk.CTkLabel(
            title_box,
            text="✨ AUTO VIDEO EDITOR AI",
            font=ctk.CTkFont(size=22, weight="bold"),
            text_color="#00e676"
        )
        header_title.grid(row=0, column=0, sticky="w")

        header_sub = ctk.CTkLabel(
            title_box,
            text="Edit Video AI theo kịch bản • Tạo Video Quảng Cáo Affiliate từ ảnh • Giọng TikTok Trending",
            font=ctk.CTkFont(size=12),
            text_color="#94a3b8"
        )
        header_sub.grid(row=1, column=0, sticky="w", pady=(2, 0))

        self.active_mode = "🎬 Edit Video"
        self.mode_switch = ctk.CTkSegmentedButton(
            header_frame,
            values=["🎬 Edit Video", "✨ Tạo Video AI", "🤖 Cài Đặt Gemini"],
            command=self._on_mode_change,
            font=ctk.CTkFont(size=13, weight="bold"),
            height=38,
            fg_color="#111317",
            selected_color="#10b981",
            selected_hover_color="#059669",
            unselected_color="#282f3d",
            unselected_hover_color="#334155"
        )
        self.mode_switch.set("🎬 Edit Video")
        self.mode_switch.grid(row=0, column=1, sticky="e", padx=24, pady=12)

        # ------------------- 2. MAIN CONTENT (Split: Left Workspace, Right Action & Log) -------------------
        main_frame = ctk.CTkFrame(self, fg_color="transparent")
        main_frame.grid(row=1, column=0, sticky="nsew", padx=16, pady=12)
        main_frame.grid_columnconfigure(0, weight=6)
        main_frame.grid_columnconfigure(1, weight=5)
        main_frame.grid_rowconfigure(0, weight=1)

        # LEFT COLUMN: Mode Workspace Container
        left_col = ctk.CTkScrollableFrame(main_frame, fg_color="#1e222b", corner_radius=12)
        left_col.grid(row=0, column=0, sticky="nsew", padx=(0, 8), pady=0)
        left_col.grid_columnconfigure(0, weight=1)

        # =====================================================================
        # WORKSPACE 1: 🎬 EDIT VIDEO
        # =====================================================================
        self.edit_mode_frame = ctk.CTkFrame(left_col, fg_color="transparent")
        self.edit_mode_frame.grid(row=0, column=0, sticky="ew")
        self.edit_mode_frame.grid_columnconfigure(0, weight=1)

        # Drop Zone Card (Videos)
        self.drop_frame = ctk.CTkFrame(self.edit_mode_frame, fg_color="#282f3d", corner_radius=10, border_width=2, border_color="#3b82f6")
        self.drop_frame.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 8))
        self.drop_frame.grid_columnconfigure(0, weight=1)

        self.drop_label = ctk.CTkLabel(
            self.drop_frame,
            text="📥 KÉO THẢ FOLDER HOẶC VIDEO VÀO ĐÂY\n(Hỗ trợ: .mp4, .mov, .mkv, .avi, .webm)",
            font=ctk.CTkFont(size=15, weight="bold"),
            text_color="#e2e8f0"
        )
        self.drop_label.grid(row=0, column=0, padx=16, pady=(18, 10))

        btn_row = ctk.CTkFrame(self.drop_frame, fg_color="transparent")
        btn_row.grid(row=1, column=0, pady=(0, 16))

        btn_folder = ctk.CTkButton(
            btn_row,
            text="📂 Chọn Folder Chứa Video",
            command=self._select_folder,
            fg_color="#2563eb",
            hover_color="#1d4ed8",
            width=175,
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

        btn_gdrive_in = ctk.CTkButton(
            btn_row,
            text="☁️ Lấy từ Drive",
            command=self._select_from_gdrive,
            fg_color="#0f766e",
            hover_color="#0d9488",
            width=135,
            height=34
        )
        btn_gdrive_in.pack(side="left", padx=6)

        # Detected Videos Info
        self.info_video_label = ctk.CTkLabel(
            self.edit_mode_frame,
            text="Chưa chọn video nào.",
            font=ctk.CTkFont(size=13),
            text_color="#94a3b8",
            anchor="w",
            justify="left"
        )
        self.info_video_label.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 8))

        # TABVIEW FOR EDIT VIDEO OPTIONS (CHỈ 3 TAB GỌN ĐẸP)
        self.tabview = ctk.CTkTabview(self.edit_mode_frame, fg_color="#282f3d", segmented_button_fg_color="#1e222b")
        self.tabview.grid(row=2, column=0, sticky="ew", padx=12, pady=(4, 8))

        tab_format = self.tabview.add("🎨 Phong Cách & Kịch Bản")
        tab_cuts = self.tabview.add("✂ Cắt Gọt AI")
        tab_sub = self.tabview.add("💬 Phụ Đề & Âm Thanh")

        # --- Tab 1: Style, Studio Header & Quality ---
        tab_format.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(tab_format, text="Phong cách dựng:", font=ctk.CTkFont(weight="bold")).grid(row=0, column=0, sticky="w", padx=10, pady=6)
        edit_style_values = [
            "Tech Review Studio (Toàn màn hình 9:16 + Thẻ đồ họa + Hook + SFX)",
            "Vlog Đời Thường (Nhẹ nhàng + Gần gũi + Phụ đề thanh lịch)",
            "Affiliate Chốt Đơn TikTok (Hook sốc + Nổ giá + Nút Giỏ Hàng)",
            "Tin Tức / Kiến Thức AI (Nhịp nhanh + Thẻ điểm nhấn nổi bật)",
            "Kể Chuyện / Storytelling (Mạch cảm xúc + Cinematic)",
            "Full-screen Nhanh (Cắt khoảng lặng + Phụ đề toàn màn hình)"
        ]
        self.combo_edit_style = ctk.CTkComboBox(tab_format, values=edit_style_values)
        saved_es = str(self.settings.get("edit_style", "tech_review_studio")).lower()
        if saved_es == "fullscreen_fast":
            self.combo_edit_style.set(edit_style_values[5])
        elif saved_es == "vlog_lifestyle":
            self.combo_edit_style.set(edit_style_values[1])
        elif saved_es == "affiliate_sales":
            self.combo_edit_style.set(edit_style_values[2])
        elif saved_es == "news_edu":
            self.combo_edit_style.set(edit_style_values[3])
        elif saved_es == "storytelling":
            self.combo_edit_style.set(edit_style_values[4])
        else:
            self.combo_edit_style.set(edit_style_values[0])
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
            values=[
                "REVIEW", "VLOG", "DAILY VLOG", "SO SÁNH", "TRẢI NGHIỆM",
                "UNBOX", "TEST THỰC TẾ", "DEAL HOT", "MẸO HAY", "TIN NÓNG",
                "CHIA SẺ", "KỂ CHUYỆN", "TOP LIST", "KHÔNG HIỆN"
            ]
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

        # --- Bối cảnh / Lời thoại để Edit video theo kịch bản + Tùy chọn Giọng AI đọc ---
        edit_script_hdr = ctk.CTkFrame(tab_format, fg_color="transparent")
        edit_script_hdr.grid(row=6, column=0, columnspan=2, sticky="ew", padx=10, pady=(10, 2))
        edit_script_hdr.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            edit_script_hdr,
            text="📝 Bối cảnh / Lời thoại video (Edit theo kịch bản này):",
            font=ctk.CTkFont(weight="bold"),
            text_color="#38bdf8"
        ).grid(row=0, column=0, sticky="w")

        self.btn_edit_preview_voice = ctk.CTkButton(
            edit_script_hdr,
            text="🔊 Nghe Thử Giọng",
            command=self._preview_edit_ai_voice,
            fg_color="#0ea5e9",
            hover_color="#0284c7",
            width=128,
            height=26
        )
        self.btn_edit_preview_voice.grid(row=0, column=1, sticky="e")

        self.txt_edit_script = ctk.CTkTextbox(
            tab_format,
            height=88,
            fg_color="#111317",
            text_color="#f8fafc",
            font=("Segoe UI", 12)
        )
        if self.settings.get("edit_script"):
            self.txt_edit_script.insert("1.0", str(self.settings.get("edit_script")))
        self.txt_edit_script.grid(row=7, column=0, columnspan=2, sticky="ew", padx=10, pady=(2, 6))
        _setup_entry_context_menu(self.txt_edit_script)

        edit_voice_row = ctk.CTkFrame(tab_format, fg_color="transparent")
        edit_voice_row.grid(row=8, column=0, columnspan=2, sticky="ew", padx=10, pady=(2, 8))
        edit_voice_row.grid_columnconfigure(1, weight=3)
        edit_voice_row.grid_columnconfigure(2, weight=2)

        self.sw_edit_ai_voice = ctk.CTkSwitch(edit_voice_row, text="🎙️ Giọng AI đọc lời thoại")
        if self.settings.get("edit_ai_voice_enabled", False):
            self.sw_edit_ai_voice.select()
        self.sw_edit_ai_voice.grid(row=0, column=0, sticky="w", padx=(0, 8))

        self.combo_edit_ai_voice = ctk.CTkComboBox(
            edit_voice_row,
            values=[
                "🔥 Nam TikTok Truyền Cảm (Trending)",
                "🔥 Nam TikTok Hoạt Bát (Nhấn Nhá)",
                "🔥 Nữ TikTok (Trending)",
                "Nữ Hoài My - Neural AI",
                "Nam Minh - Neural AI",
                "Nữ Google AI (Siêu ổn định)"
            ]
        )
        saved_ev = str(self.settings.get("edit_ai_voice", "tiktok:BV075_streaming"))
        if saved_ev == "tiktok:BV421_streaming":
            self.combo_edit_ai_voice.set("🔥 Nam TikTok Hoạt Bát (Nhấn Nhá)")
        elif saved_ev == "tiktok:BV074_streaming":
            self.combo_edit_ai_voice.set("🔥 Nữ TikTok (Trending)")
        elif saved_ev == "google_vi":
            self.combo_edit_ai_voice.set("Nữ Google AI (Siêu ổn định)")
        elif "NamMinh" in saved_ev:
            self.combo_edit_ai_voice.set("Nam Minh - Neural AI")
        elif "HoaiMy" in saved_ev:
            self.combo_edit_ai_voice.set("Nữ Hoài My - Neural AI")
        else:
            self.combo_edit_ai_voice.set("🔥 Nam TikTok Truyền Cảm (Trending)")
        self.combo_edit_ai_voice.grid(row=0, column=1, sticky="ew", padx=(0, 4))

        self.combo_edit_ai_rate = ctk.CTkComboBox(
            edit_voice_row,
            values=["Nhanh TikTok (+12%)", "Rất nhanh (+20%)", "Bình thường (+0%)"]
        )
        saved_er = str(self.settings.get("edit_ai_voice_rate", "+12%"))
        if "+20" in saved_er:
            self.combo_edit_ai_rate.set("Rất nhanh (+20%)")
        elif "+0" in saved_er:
            self.combo_edit_ai_rate.set("Bình thường (+0%)")
        else:
            self.combo_edit_ai_rate.set("Nhanh TikTok (+12%)")
        self.combo_edit_ai_rate.grid(row=0, column=2, sticky="ew", padx=(4, 0))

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

        # =====================================================================
        # WORKSPACE 2: ✨ TẠO VIDEO AI (AFFILIATE TIKTOK)
        # =====================================================================
        self.ai_mode_frame = ctk.CTkFrame(left_col, fg_color="transparent")
        self.ai_mode_frame.grid_columnconfigure(0, weight=1)

        # Dedicated Image Drop Zone Card
        ai_drop_card = ctk.CTkFrame(self.ai_mode_frame, fg_color="#282f3d", corner_radius=10, border_width=2, border_color="#ec4899")
        ai_drop_card.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 8))
        ai_drop_card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            ai_drop_card,
            text="🖼️ KÉO THẢ ẢNH SẢN PHẨM VÀO ĐÂY\n(Hỗ trợ: .jpg, .png, .webp — AI tự dựng video quảng cáo Affiliate 9:16)",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#f9a8d4"
        ).grid(row=0, column=0, padx=16, pady=(16, 10))

        img_btn_row = ctk.CTkFrame(ai_drop_card, fg_color="transparent")
        img_btn_row.grid(row=1, column=0, pady=(0, 14))

        ctk.CTkButton(
            img_btn_row,
            text="🖼️ Chọn Ảnh Sản Phẩm",
            command=self._select_ai_images,
            fg_color="#ec4899",
            hover_color="#db2777",
            width=165,
            height=34
        ).pack(side="left", padx=5)

        ctk.CTkButton(
            img_btn_row,
            text="📂 Chọn Folder Ảnh",
            command=self._select_ai_image_folder,
            fg_color="#7c3aed",
            hover_color="#6d28d9",
            width=145,
            height=34
        ).pack(side="left", padx=5)

        ctk.CTkButton(
            img_btn_row,
            text="🗑️ Xóa Ảnh",
            command=self._clear_ai_images,
            fg_color="#475569",
            hover_color="#334155",
            width=95,
            height=34
        ).pack(side="left", padx=5)

        self.lbl_ai_images = ctk.CTkLabel(
            self.ai_mode_frame,
            text="Chưa chọn ảnh sản phẩm nào (bạn có thể kéo thả trực tiếp ảnh vào cửa sổ app).",
            font=ctk.CTkFont(size=12),
            text_color="#94a3b8",
            anchor="w",
            justify="left",
            wraplength=520
        )
        self.lbl_ai_images.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 8))

        # AI Config Card
        tab_ai_video = ctk.CTkFrame(self.ai_mode_frame, fg_color="#282f3d", corner_radius=10)
        tab_ai_video.grid(row=2, column=0, sticky="ew", padx=12, pady=(2, 8))
        tab_ai_video.grid_columnconfigure(1, weight=1)

        # Product Name & Price
        ctk.CTkLabel(tab_ai_video, text="Tên sản phẩm:", font=ctk.CTkFont(weight="bold")).grid(row=0, column=0, sticky="w", padx=10, pady=(12, 5))
        self.entry_ai_product = ctk.CTkEntry(
            tab_ai_video,
            font=("Segoe UI", 13),
            placeholder_text="VD: Củ Sạc Nhanh 30W Belkin, Tai Nghe AI M10..."
        )
        if self.settings.get("ai_product_name"):
            self.entry_ai_product.insert(0, str(self.settings.get("ai_product_name")))
        self.entry_ai_product.grid(row=0, column=1, sticky="ew", padx=10, pady=(12, 5))
        _setup_entry_context_menu(self.entry_ai_product)

        ctk.CTkLabel(tab_ai_video, text="Giá / Deal Sốc:").grid(row=1, column=0, sticky="w", padx=10, pady=5)
        self.entry_ai_price = ctk.CTkEntry(
            tab_ai_video,
            font=("Segoe UI", 13),
            placeholder_text="VD: CHỈ 199K, GIẢM 50%, DEAL 99K (có thể bỏ trống)"
        )
        if self.settings.get("ai_price_text"):
            self.entry_ai_price.insert(0, str(self.settings.get("ai_price_text")))
        self.entry_ai_price.grid(row=1, column=1, sticky="ew", padx=10, pady=5)
        _setup_entry_context_menu(self.entry_ai_price)

        # AI Theme
        ctk.CTkLabel(tab_ai_video, text="Chủ đề AI:").grid(row=2, column=0, sticky="w", padx=10, pady=5)
        ai_theme_values = [
            "Cyber AI Tech (Neon Xanh Tím - Công nghệ tương lai)",
            "Viral TikTok Affiliate (Đỏ Vàng Chốt Đơn Sốc)",
            "Vlog Đời Thường Chill (Ấm Áp Nhẹ Nhàng)",
            "Review Hài Hước GenZ (Tím Hồng Năng Động)",
            "Luxury AI Studio (Vàng Kim Sang Trọng)",
            "Clean Apple Tech (Tối Giản Hiện Đại)"
        ]
        self.combo_ai_theme = ctk.CTkComboBox(tab_ai_video, values=ai_theme_values)
        saved_theme = str(self.settings.get("ai_theme", "cyber_ai"))
        if saved_theme == "viral_affiliate":
            self.combo_ai_theme.set(ai_theme_values[1])
        elif saved_theme == "vlog_chill":
            self.combo_ai_theme.set(ai_theme_values[2])
        elif saved_theme == "genz_fun":
            self.combo_ai_theme.set(ai_theme_values[3])
        elif saved_theme == "luxury_ai":
            self.combo_ai_theme.set(ai_theme_values[4])
        elif saved_theme == "clean_tech":
            self.combo_ai_theme.set(ai_theme_values[5])
        else:
            self.combo_ai_theme.set(ai_theme_values[0])
        self.combo_ai_theme.grid(row=2, column=1, sticky="ew", padx=10, pady=5)

        # AI Voice & Rate/Preview
        ctk.CTkLabel(tab_ai_video, text="Giọng đọc AI:").grid(row=3, column=0, sticky="w", padx=10, pady=5)
        voice_row = ctk.CTkFrame(tab_ai_video, fg_color="transparent")
        voice_row.grid(row=3, column=1, sticky="ew", padx=10, pady=5)
        voice_row.grid_columnconfigure(0, weight=4)
        voice_row.grid_columnconfigure(1, weight=2)
        voice_row.grid_columnconfigure(2, weight=0)

        self.combo_ai_voice = ctk.CTkComboBox(
            voice_row,
            values=[
                "🔥 Nam TikTok Truyền Cảm (Trending)",
                "🔥 Nam TikTok Hoạt Bát (Nhấn Nhá)",
                "🔥 Nữ TikTok (Trending)",
                "Nữ Hoài My - Neural AI",
                "Nam Minh - Neural AI",
                "Nữ Google AI (Siêu ổn định)"
            ]
        )
        saved_voice = str(self.settings.get("ai_voice", "tiktok:BV075_streaming"))
        if saved_voice == "tiktok:BV421_streaming":
            self.combo_ai_voice.set("🔥 Nam TikTok Hoạt Bát (Nhấn Nhá)")
        elif saved_voice == "tiktok:BV074_streaming":
            self.combo_ai_voice.set("🔥 Nữ TikTok (Trending)")
        elif saved_voice == "google_vi":
            self.combo_ai_voice.set("Nữ Google AI (Siêu ổn định)")
        elif "NamMinh" in saved_voice:
            self.combo_ai_voice.set("Nam Minh - Neural AI")
        elif "HoaiMy" in saved_voice:
            self.combo_ai_voice.set("Nữ Hoài My - Neural AI")
        else:
            self.combo_ai_voice.set("🔥 Nam TikTok Truyền Cảm (Trending)")
        self.combo_ai_voice.grid(row=0, column=0, sticky="ew", padx=(0, 4))

        self.combo_ai_rate = ctk.CTkComboBox(
            voice_row,
            values=["Nhanh TikTok (+12%)", "Rất nhanh (+20%)", "Bình thường (+0%)"]
        )
        saved_rate = str(self.settings.get("ai_voice_rate", "+12%"))
        if "+20" in saved_rate:
            self.combo_ai_rate.set("Rất nhanh (+20%)")
        elif "+0" in saved_rate:
            self.combo_ai_rate.set("Bình thường (+0%)")
        else:
            self.combo_ai_rate.set("Nhanh TikTok (+12%)")
        self.combo_ai_rate.grid(row=0, column=1, sticky="ew", padx=(4, 4))

        self.btn_preview_voice = ctk.CTkButton(
            voice_row,
            text="🔊 Nghe Thử",
            command=self._preview_ai_voice,
            fg_color="#0ea5e9",
            hover_color="#0284c7",
            width=92,
            height=28
        )
        self.btn_preview_voice.grid(row=0, column=2, sticky="e")

        # Switches row (Voice Enable + BGM + SFX + FPS)
        ai_opt_row = ctk.CTkFrame(tab_ai_video, fg_color="transparent")
        ai_opt_row.grid(row=4, column=0, columnspan=2, sticky="ew", padx=10, pady=6)

        self.sw_ai_voice = ctk.CTkSwitch(ai_opt_row, text="🎙️ Giọng AI đọc thoại")
        if self.settings.get("ai_voice_enabled", True):
            self.sw_ai_voice.select()
        self.sw_ai_voice.pack(side="left", padx=(0, 12))

        self.sw_ai_bgm = ctk.CTkSwitch(ai_opt_row, text="Nhạc nền BGM")
        if self.settings.get("ai_bgm", True):
            self.sw_ai_bgm.select()
        self.sw_ai_bgm.pack(side="left", padx=(0, 12))

        self.sw_ai_sfx = ctk.CTkSwitch(ai_opt_row, text="SFX")
        if self.settings.get("ai_sfx", True):
            self.sw_ai_sfx.select()
        self.sw_ai_sfx.pack(side="left", padx=(0, 10))

        self.combo_ai_fps = ctk.CTkComboBox(ai_opt_row, values=["30 FPS (Nhanh)", "60 FPS (Mượt)"], width=122)
        if int(self.settings.get("ai_fps", 30)) == 60:
            self.combo_ai_fps.set("60 FPS (Mượt)")
        else:
            self.combo_ai_fps.set("30 FPS (Nhanh)")
        self.combo_ai_fps.pack(side="right")

        # Script header + Gemini Auto-Write button
        script_hdr = ctk.CTkFrame(tab_ai_video, fg_color="transparent")
        script_hdr.grid(row=5, column=0, columnspan=2, sticky="ew", padx=10, pady=(6, 2))
        script_hdr.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            script_hdr,
            text="📝 Lời thoại / Kịch bản bán hàng Affiliate:",
            font=ctk.CTkFont(weight="bold")
        ).grid(row=0, column=0, sticky="w")

        self.btn_ai_write_script = ctk.CTkButton(
            script_hdr,
            text="✨ AI Viết Kịch Bản Chốt Đơn",
            command=self._ai_generate_script,
            fg_color="#0284c7",
            hover_color="#0369a1",
            width=195,
            height=28
        )
        self.btn_ai_write_script.grid(row=0, column=1, sticky="e")

        self.txt_ai_script = ctk.CTkTextbox(
            tab_ai_video,
            height=150,
            fg_color="#111317",
            text_color="#f8fafc",
            font=("Segoe UI", 13)
        )
        self.txt_ai_script.grid(row=6, column=0, columnspan=2, sticky="ew", padx=10, pady=(2, 12))
        _setup_entry_context_menu(self.txt_ai_script)

        # =====================================================================
        # WORKSPACE 3: 🤖 CÀI ĐẶT GEMINI AI (DÙNG CHUNG CHO CẢ 2 CHẾ ĐỘ)
        # =====================================================================
        self.gemini_mode_frame = ctk.CTkFrame(left_col, fg_color="#282f3d", corner_radius=10)
        self.gemini_mode_frame.grid_columnconfigure(1, weight=1)

        gemini_intro = ctk.CTkLabel(
            self.gemini_mode_frame,
            text="🤖 Cấu hình Gemini AI (Dùng chung cho cả Edit Video & Tạo Video AI):\n"
                 "• Dán API Key cá nhân từ Google AI Studio (miễn phí, hỗ trợ Gemini Vision xem ảnh video).\n"
                 "• Hoặc chọn chế độ Antigravity Linked nếu đang bật Antigravity IDE.",
            wraplength=500,
            justify="left",
            text_color="#38bdf8"
        )
        gemini_intro.grid(row=0, column=0, columnspan=2, sticky="w", padx=14, pady=(14, 10))

        ctk.CTkLabel(self.gemini_mode_frame, text="Mô hình AI:").grid(row=1, column=0, sticky="w", padx=14, pady=8)
        valid_models = [
            "Gemini 3.5 Flash-Lite (Google API Key - Khuyên dùng)",
            "Gemini 3.8 Flash (Google API Key)",
            "Gemini 4 Argon (Google API Key)",
            "Gemini 3.8 Flash (Antigravity Linked)",
            "Gemini 4 Argon (Antigravity Linked)"
        ]
        self.combo_gemini_model = ctk.CTkComboBox(self.gemini_mode_frame, values=valid_models)
        saved_model = self.settings.get("gemini_model", "Gemini 3.5 Flash-Lite (Google API Key - Khuyên dùng)")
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
        self.combo_gemini_model.grid(row=1, column=1, sticky="ew", padx=14, pady=8)

        ctk.CTkLabel(self.gemini_mode_frame, text="Gemini API Key:").grid(row=2, column=0, sticky="w", padx=14, pady=8)
        self.entry_gemini_key = ctk.CTkEntry(self.gemini_mode_frame, font=("Segoe UI", 13), show="•", placeholder_text="Dán API Key từ Google AI Studio vào đây")
        if self.settings.get("gemini_api_key"):
            self.entry_gemini_key.insert(0, self.settings.get("gemini_api_key"))
        self.entry_gemini_key.grid(row=2, column=1, sticky="ew", padx=14, pady=8)
        _setup_entry_context_menu(self.entry_gemini_key)

        gemini_btn_row = ctk.CTkFrame(self.gemini_mode_frame, fg_color="transparent")
        gemini_btn_row.grid(row=3, column=0, columnspan=2, pady=(12, 16))

        ctk.CTkButton(
            gemini_btn_row,
            text="⚡ Kiểm tra & Lưu API Key",
            command=self._test_gemini_connection,
            fg_color="#0284c7",
            hover_color="#0369a1",
            width=180,
            height=34
        ).pack(side="left", padx=6)

        ctk.CTkButton(
            gemini_btn_row,
            text="🔑 Lấy Key Google AI Studio",
            command=lambda: webbrowser.open("https://aistudio.google.com/app/apikey"),
            fg_color="#334155",
            hover_color="#1e293b",
            width=190,
            height=34
        ).pack(side="left", padx=6)

        # Shared Output Folder Picker + Google Drive Auto-Sync (hiển thị gọn bên dưới workspace Edit / Tạo Video AI)
        self.out_frame = ctk.CTkFrame(left_col, fg_color="#282f3d", corner_radius=8)
        self.out_frame.grid(row=1, column=0, sticky="ew", padx=12, pady=(4, 12))
        self.out_frame.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(self.out_frame, text="Nơi lưu video:", font=ctk.CTkFont(weight="bold")).grid(row=0, column=0, padx=10, pady=(8, 4), sticky="w")
        self.out_entry = ctk.CTkEntry(self.out_frame, font=("Segoe UI", 13), placeholder_text="Mặc định: Tự tạo folder 'output' trong thư mục nguồn")
        self.out_entry.grid(row=0, column=1, sticky="ew", padx=6, pady=(8, 4))
        _setup_entry_context_menu(self.out_entry)
        ctk.CTkButton(self.out_frame, text="Duyệt...", width=80, command=self._select_output_dir).grid(row=0, column=2, padx=10, pady=(8, 4))

        # Google Drive Auto-Sync Row
        self.sw_gdrive_sync = ctk.CTkSwitch(
            self.out_frame,
            text="☁️ Tự động gửi video thành phẩm sang Google Drive (đồng bộ qua điện thoại)",
            command=self._on_toggle_gdrive_sync,
            progress_color="#10b981",
            font=ctk.CTkFont(size=12, weight="bold")
        )
        if self.settings.get("gdrive_sync_enabled", False):
            self.sw_gdrive_sync.select()
        self.sw_gdrive_sync.grid(row=1, column=0, columnspan=3, sticky="w", padx=10, pady=(4, 4))

        ctk.CTkLabel(self.out_frame, text="Thư mục Drive:", text_color="#94a3b8").grid(row=2, column=0, padx=10, pady=(2, 8), sticky="w")
        detected_drive = _detect_google_drive_root()
        gdrive_placeholder = (
            f"Ví dụ: {os.path.join(detected_drive, 'TikTok_Da_Edit')}"
            if detected_drive
            else "Chọn thư mục trong ổ Google Drive (ví dụ: G:\\My Drive\\TikTok_Da_Edit)"
        )
        self.gdrive_dir_entry = ctk.CTkEntry(self.out_frame, font=("Segoe UI", 13), placeholder_text=gdrive_placeholder)
        saved_gdrive_dir = str(self.settings.get("gdrive_sync_dir", "") or "").strip()
        if saved_gdrive_dir:
            self.gdrive_dir_entry.insert(0, saved_gdrive_dir)
        elif detected_drive:
            self.gdrive_dir_entry.insert(0, os.path.join(detected_drive, "TikTok_Da_Edit"))
        self.gdrive_dir_entry.grid(row=2, column=1, sticky="ew", padx=6, pady=(2, 8))
        _setup_entry_context_menu(self.gdrive_dir_entry)
        ctk.CTkButton(
            self.out_frame,
            text="Chọn...",
            width=80,
            fg_color="#0f766e",
            hover_color="#0d9488",
            command=self._select_gdrive_sync_dir
        ).grid(row=2, column=2, padx=10, pady=(2, 8))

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

    def _on_mode_change(self, mode):
        self.active_mode = mode
        self.edit_mode_frame.grid_forget()
        self.ai_mode_frame.grid_forget()
        self.gemini_mode_frame.grid_forget()

        if mode == "✨ Tạo Video AI":
            self.ai_mode_frame.grid(row=0, column=0, sticky="ew")
            self.out_frame.grid(row=1, column=0, sticky="ew", padx=12, pady=(4, 12))
            self.mode_switch.configure(selected_color="#ec4899", selected_hover_color="#db2777")
        elif mode == "🤖 Cài Đặt Gemini":
            self.gemini_mode_frame.grid(row=0, column=0, sticky="ew", padx=12, pady=12)
            self.out_frame.grid_forget()
            self.mode_switch.configure(selected_color="#0284c7", selected_hover_color="#0369a1")
        else:
            self.edit_mode_frame.grid(row=0, column=0, sticky="ew")
            self.out_frame.grid(row=1, column=0, sticky="ew", padx=12, pady=(4, 12))
            self.mode_switch.configure(selected_color="#10b981", selected_hover_color="#059669")

        if not self.is_processing:
            self._refresh_action_button()

    def _refresh_action_button(self):
        if self.active_mode == "✨ Tạo Video AI":
            self.btn_start.configure(
                state="normal",
                text="🎬 TẠO VIDEO AI QUẢNG CÁO TIKTOK",
                fg_color="#ec4899",
                hover_color="#db2777"
            )
        elif self.active_mode == "🤖 Cài Đặt Gemini":
            self.btn_start.configure(
                state="normal",
                text="⚡ KIỂM TRA & LƯU GEMINI AI",
                fg_color="#0284c7",
                hover_color="#0369a1"
            )
        else:
            self.btn_start.configure(
                state="normal",
                text="🚀 BẮT ĐẦU TIẾN HÀNH EDIT",
                fg_color="#10b981",
                hover_color="#059669"
            )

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
            valid_images = []
            video_exts = {".mp4", ".mov", ".mkv", ".avi", ".webm"}
            image_exts = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}

            for raw_p in paths:
                p = os.path.normpath(str(raw_p).strip().strip('"').strip("'"))
                if os.path.isdir(p):
                    for root, dirs, files in os.walk(p):
                        dirs[:] = [d for d in dirs if d.lower() not in {"output", "_temp_work", "_temp_ai_affiliate", ".git", "cache"}]
                        for f in files:
                            ext = os.path.splitext(f)[1].lower()
                            f_lower = f.lower()
                            is_old_render = any(marker in f_lower for marker in ["_edited_", "_merged", "_review_tiktok", "spliced_video", "norm_clip_", "_ai_affiliate_"])
                            if ext in video_exts and not f.startswith("._") and not f.startswith("~") and not is_old_render:
                                valid_videos.append(os.path.join(root, f))
                            elif ext in image_exts and not f.startswith("._") and not f.startswith("~"):
                                valid_images.append(os.path.join(root, f))
                elif os.path.isfile(p):
                    ext = os.path.splitext(p)[1].lower()
                    if ext in video_exts:
                        valid_videos.append(p)
                    elif ext in image_exts:
                        valid_images.append(p)

            # Route to AI Affiliate workspace if user dropped images (or is on AI mode with image folder)
            on_ai_mode = (self.active_mode == "✨ Tạo Video AI")
            if valid_images and (not valid_videos or on_ai_mode):
                self._handle_ai_image_paths(valid_images)
                self.mode_switch.set("✨ Tạo Video AI")
                self._on_mode_change("✨ Tạo Video AI")
                return

            if not valid_videos:
                messagebox.showwarning(
                    "Thông báo",
                    "Không tìm thấy file video (.mp4, .mov, .mkv) hoặc ảnh sản phẩm (.jpg, .png, .webp) hợp lệ!",
                    parent=self
                )
                return

            if self.active_mode != "🎬 Edit Video":
                self.mode_switch.set("🎬 Edit Video")
                self._on_mode_change("🎬 Edit Video")

            def _natural_sort_key(s):
                return [int(text) if text.isdigit() else text.lower() for text in re.split(r'(\d+)', os.path.basename(s))]

            self.input_videos = sorted(list(set(valid_videos)), key=_natural_sort_key)
            first_dir = os.path.dirname(self.input_videos[0])
            drive_root = _detect_google_drive_root()
            if drive_root and os.path.abspath(first_dir).lower().startswith(os.path.abspath(drive_root).lower()):
                # Video nguồn nằm trên ổ ảo Google Drive -> render & lưu file tạm trên ổ cứng local để FFmpeg chạy nhanh & không lỗi khóa file
                app_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
                self.current_output_dir = os.path.join(app_root, "output")
                self._log("☁️ Phát hiện video nguồn từ Google Drive -> tự động dùng thư mục render nội bộ để tránh lỗi file tạm trên Drive.")
            else:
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

    def _handle_ai_image_paths(self, img_paths):
        def _natural_sort_key(s):
            return [int(text) if text.isdigit() else text.lower() for text in re.split(r'(\d+)', os.path.basename(s))]

        merged = list(dict.fromkeys(self.ai_product_images + img_paths))
        self.ai_product_images = sorted(merged, key=_natural_sort_key)
        if not self.ai_product_images:
            return

        if not self.out_entry.get().strip():
            first_dir = os.path.dirname(self.ai_product_images[0])
            self.current_output_dir = os.path.join(first_dir, "output")
            self.out_entry.delete(0, "end")
            self.out_entry.insert(0, self.current_output_dir)

        names = [os.path.basename(p) for p in self.ai_product_images]
        preview = f"✅ Đã nạp {len(names)} ảnh sản phẩm: " + ", ".join(names[:4])
        if len(names) > 4:
            preview += f" (+{len(names) - 4} ảnh)"
        self.lbl_ai_images.configure(text=preview, text_color="#4ade80")
        self._log(f"🖼️ Đã nạp {len(names)} ảnh sản phẩm cho tab Tạo Video AI: {', '.join(names[:6])}")

    def _select_ai_images(self):
        files = filedialog.askopenfilenames(
            title="Chọn ảnh sản phẩm để tạo Video AI Affiliate",
            filetypes=[("Image Files", "*.jpg *.jpeg *.png *.webp *.bmp"), ("All Files", "*.*")],
            parent=self
        )
        if files:
            self._handle_ai_image_paths(list(files))

    def _select_ai_image_folder(self):
        folder = filedialog.askdirectory(title="Chọn thư mục chứa ảnh sản phẩm", parent=self)
        if not folder:
            return
        image_exts = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
        found = []
        for root, dirs, files in os.walk(folder):
            dirs[:] = [d for d in dirs if d.lower() not in {"output", "_temp_work", "_temp_ai_affiliate", ".git"}]
            for f in files:
                if os.path.splitext(f)[1].lower() in image_exts and not f.startswith("._"):
                    found.append(os.path.join(root, f))
        if not found:
            messagebox.showwarning("Thông báo", "Không tìm thấy file ảnh (.jpg, .png, .webp) nào trong thư mục đã chọn!", parent=self)
            return
        self._handle_ai_image_paths(found)

    def _clear_ai_images(self):
        self.ai_product_images = []
        self.lbl_ai_images.configure(
            text="Chưa chọn ảnh sản phẩm nào (bạn có thể kéo thả trực tiếp ảnh vào cửa sổ app).",
            text_color="#94a3b8"
        )
        self._log("🗑️ Đã xóa danh sách ảnh sản phẩm.")

    def _get_ai_theme_key(self):
        val = self.combo_ai_theme.get()
        if "Viral" in val:
            return "viral_affiliate"
        if "Vlog" in val:
            return "vlog_chill"
        if "GenZ" in val or "Hài" in val:
            return "genz_fun"
        if "Luxury" in val:
            return "luxury_ai"
        if "Clean" in val:
            return "clean_tech"
        return "cyber_ai"

    def _ai_generate_script(self):
        prod = self.entry_ai_product.get().strip()
        raw_notes = self.txt_ai_script.get("1.0", "end").strip()
        price = self.entry_ai_price.get().strip()
        theme = self.combo_ai_theme.get().strip()

        if not prod and not raw_notes:
            messagebox.showwarning(
                "Thiếu thông tin",
                "Vui lòng nhập Tên sản phẩm hoặc vài dòng ý tưởng vào ô lời thoại để AI viết kịch bản chốt đơn!",
                parent=self
            )
            return

        self.btn_ai_write_script.configure(state="disabled", text="⏳ AI đang viết...")
        self._log(f"✨ Đang nhờ Gemini AI viết kịch bản Affiliate TikTok cho: {prod or 'sản phẩm'}...")

        def _worker():
            try:
                client = GeminiClient(
                    self.entry_gemini_key.get().strip(),
                    self.combo_gemini_model.get().strip()
                )
                script = client.generate_affiliate_script(
                    product_name=prod,
                    raw_notes=raw_notes,
                    price_text=price,
                    theme=theme
                )
                self.after(0, self._on_ai_script_ready, script)
            except Exception as e:
                self.after(0, self._on_ai_script_error, str(e))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_ai_script_ready(self, script_text):
        self.btn_ai_write_script.configure(state="normal", text="✨ AI Viết Kịch Bản Chốt Đơn")
        self.txt_ai_script.delete("1.0", "end")
        self.txt_ai_script.insert("1.0", script_text)
        self._log("✅ AI đã viết xong kịch bản bán hàng TikTok Affiliate! Bạn có thể chỉnh sửa rồi bấm Tạo Video AI.")

    def _on_ai_script_error(self, err):
        self.btn_ai_write_script.configure(state="normal", text="✨ AI Viết Kịch Bản Chốt Đơn")
        self._log(f"❌ Lỗi khi viết kịch bản AI: {err}")
        messagebox.showerror("Lỗi AI", f"Không thể tạo kịch bản:\n{err}", parent=self)

    @staticmethod
    def _map_voice_label(voice_choice):
        if "Hoạt Bát" in voice_choice:
            return "tiktok:BV421_streaming"
        if "Nữ TikTok" in voice_choice:
            return "tiktok:BV074_streaming"
        if "Nam TikTok" in voice_choice:
            return "tiktok:BV075_streaming"
        if "Google" in voice_choice:
            return "google_vi"
        if "Nam Minh" in voice_choice:
            return "vi-VN-NamMinhNeural"
        return "vi-VN-HoaiMyNeural"

    def _resolve_ai_voice_id(self):
        return self._map_voice_label(self.combo_ai_voice.get())

    def _preview_ai_voice(self):
        voice_id = self._resolve_ai_voice_id()
        rate_choice = self.combo_ai_rate.get()
        rate_str = "+20%" if "+20" in rate_choice else ("+0%" if "+0" in rate_choice else "+12%")
        sample = self.txt_ai_script.get("1.0", "end").strip()
        if not sample:
            prod = self.entry_ai_product.get().strip() or "siêu phẩm công nghệ AI"
            sample = f"Khoan đã, đừng lướt qua {prod} đang gây sốt TikTok hôm nay! Bấm ngay giỏ hàng góc trái nhé!"

        self.btn_preview_voice.configure(state="disabled", text="⏳ Đang tạo...")
        self._log(f"🔊 Đang tạo bản nghe thử giọng AI ({self.combo_ai_voice.get()})...")

        def _worker():
            try:
                import tempfile
                tmp_wav = os.path.join(tempfile.gettempdir(), "auto_video_ai_voice_preview.wav")
                gen = AIVideoGenerator(self.settings, log_callback=lambda m: self.after(0, self._log, m))
                res = gen.preview_voice(sample, tmp_wav, voice_id=voice_id, rate_str=rate_str)
                self.after(0, self._on_preview_voice_done, res)
            except Exception as e:
                self.after(0, self._on_preview_voice_done, None, str(e))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_preview_voice_done(self, wav_path, err=None):
        self.btn_preview_voice.configure(state="normal", text="🔊 Nghe Thử")
        if wav_path and os.path.exists(wav_path):
            self._log("✅ Đang phát giọng đọc AI mẫu...")
            try:
                import winsound
                winsound.PlaySound(wav_path, winsound.SND_FILENAME | winsound.SND_ASYNC)
            except Exception:
                os.startfile(wav_path)
        else:
            msg = err or "Không thể tạo giọng đọc AI. Vui lòng kiểm tra kết nối Internet!"
            self._log(f"❌ Lỗi nghe thử giọng: {msg}")
            messagebox.showwarning("Nghe thử giọng", msg, parent=self)

    def _start_ai_video_process(self):
        if self.is_processing:
            return
        if not self.ai_product_images:
            messagebox.showwarning("Chưa có ảnh sản phẩm", "Vui lòng kéo thả hoặc chọn ít nhất 1 ảnh sản phẩm!", parent=self)
            return
        script_text = self.txt_ai_script.get("1.0", "end").strip()
        if not script_text:
            messagebox.showwarning(
                "Chưa có lời thoại",
                "Vui lòng nhập lời thoại/kịch bản bán hàng, hoặc bấm nút '✨ AI Viết Kịch Bản Chốt Đơn' để AI tự tạo!",
                parent=self
            )
            return

        output_dir = self.out_entry.get().strip()
        if not output_dir:
            output_dir = os.path.join(os.path.dirname(self.ai_product_images[0]), "output")
        self.current_output_dir = output_dir

        voice_id = self._resolve_ai_voice_id()

        rate_choice = self.combo_ai_rate.get()
        rate_str = "+20%" if "+20" in rate_choice else ("+0%" if "+0" in rate_choice else "+12%")

        ai_fps = 60 if "60" in self.combo_ai_fps.get() else 30

        ai_settings = dict(self.settings)
        gdrive_enabled = bool(self.sw_gdrive_sync.get())
        gdrive_dir = self.gdrive_dir_entry.get().strip()
        if gdrive_enabled and not gdrive_dir:
            messagebox.showwarning(
                "Thiếu thư mục Google Drive",
                "Bạn đang bật tự động gửi sang Google Drive nhưng chưa chọn thư mục Drive đích.\n"
                "Vui lòng bấm 'Chọn...' ở dòng 'Thư mục Drive' hoặc tắt công tắc này.",
                parent=self
            )
            return

        ai_settings.update({
            "gemini_api_key": self.entry_gemini_key.get().strip(),
            "gemini_model": self.combo_gemini_model.get().strip(),
            "ai_product_name": self.entry_ai_product.get().strip(),
            "ai_price_text": self.entry_ai_price.get().strip(),
            "ai_theme": self._get_ai_theme_key(),
            "ai_voice_enabled": bool(self.sw_ai_voice.get()),
            "ai_voice": voice_id,
            "ai_voice_rate": rate_str,
            "ai_fps": ai_fps,
            "ai_bgm": bool(self.sw_ai_bgm.get()),
            "ai_sfx": bool(self.sw_ai_sfx.get()),
            "gdrive_sync_enabled": gdrive_enabled,
            "gdrive_sync_dir": gdrive_dir,
        })
        self.settings = dict(ai_settings)
        save_settings(ai_settings)

        self.is_processing = True
        self.btn_start.configure(state="disabled", text="⏳ ĐANG TẠO VIDEO AI QUẢNG CÁO...")
        self.btn_open_folder.configure(state="disabled")
        self.btn_play_video.configure(state="disabled")
        self.prog_bar.set(0.0)

        threading.Thread(
            target=self._run_ai_video_worker,
            args=(list(self.ai_product_images), script_text, output_dir, ai_settings),
            daemon=True
        ).start()

    def _run_ai_video_worker(self, image_paths, script_text, output_dir, settings):
        try:
            gen = AIVideoGenerator(
                settings=settings,
                progress_callback=lambda pct: self.after(0, self._update_progress, pct),
                log_callback=lambda msg: self.after(0, self._log, msg)
            )
            result_video = gen.generate_video(image_paths, script_text, output_dir)
            self.last_rendered_video = result_video
            gdrive_copy = self._sync_result_to_gdrive(result_video, settings)
            self.after(0, self._on_finish_success, result_video, gdrive_copy)
        except Exception as e:
            self.after(0, self._on_finish_error, str(e))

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

    def _select_from_gdrive(self):
        initial_dir = str(self.settings.get("gdrive_input_dir", "") or "").strip()
        if not initial_dir or not os.path.isdir(initial_dir):
            initial_dir = _detect_google_drive_root()
        if not initial_dir:
            messagebox.showinfo(
                "Chưa thấy ổ Google Drive",
                "Không tự động tìm thấy ổ Google Drive (ví dụ: G:\\My Drive).\n"
                "Hãy đảm bảo Google Drive for Desktop đang chạy, hoặc bạn vẫn có thể tự duyệt tới thư mục Drive trong cửa sổ tiếp theo.",
                parent=self
            )
        files = filedialog.askopenfilenames(
            title="Chọn video trực tiếp từ Google Drive",
            initialdir=initial_dir if initial_dir and os.path.isdir(initial_dir) else None,
            filetypes=[("Video Files", "*.mp4 *.mov *.mkv *.avi *.webm"), ("All Files", "*.*")],
            parent=self
        )
        if files:
            chosen_dir = os.path.dirname(files[0])
            self.settings["gdrive_input_dir"] = chosen_dir
            save_settings(self.settings)
            self._handle_input_paths(list(files))

    def _on_toggle_gdrive_sync(self):
        enabled = bool(self.sw_gdrive_sync.get())
        gdrive_dir = self.gdrive_dir_entry.get().strip()
        if enabled and not gdrive_dir:
            detected = _detect_google_drive_root()
            if detected:
                gdrive_dir = os.path.join(detected, "TikTok_Da_Edit")
                self.gdrive_dir_entry.delete(0, "end")
                self.gdrive_dir_entry.insert(0, gdrive_dir)
        self.settings["gdrive_sync_enabled"] = enabled
        self.settings["gdrive_sync_dir"] = gdrive_dir
        save_settings(self.settings)
        if enabled:
            self._log(f"☁️ Đã BẬT tự động gửi video thành phẩm sang Google Drive: {gdrive_dir or '(chưa chọn thư mục)'}")
        else:
            self._log("☁️ Đã TẮT tự động gửi video sang Google Drive.")

    def _select_gdrive_sync_dir(self):
        cur = self.gdrive_dir_entry.get().strip()
        initial_dir = cur if cur and os.path.isdir(cur) else _detect_google_drive_root()
        folder = filedialog.askdirectory(
            title="Chọn thư mục trên Google Drive để nhận video sau khi edit",
            initialdir=initial_dir if initial_dir and os.path.isdir(initial_dir) else None,
            parent=self
        )
        if folder:
            self.gdrive_dir_entry.delete(0, "end")
            self.gdrive_dir_entry.insert(0, folder)
            self.sw_gdrive_sync.select()
            self.settings["gdrive_sync_enabled"] = True
            self.settings["gdrive_sync_dir"] = folder
            save_settings(self.settings)
            self._log(f"☁️ Đã đặt thư mục Google Drive đích: {folder}")

    def _sync_result_to_gdrive(self, result_video, settings):
        """Copy duy nhất file video thành phẩm sang thư mục Google Drive for Desktop để đồng bộ ngầm lên điện thoại."""
        if not settings.get("gdrive_sync_enabled", False):
            return None
        gdrive_dir = str(settings.get("gdrive_sync_dir", "") or "").strip()
        if not gdrive_dir or not result_video or not os.path.isfile(result_video):
            return None
        try:
            src_dir = os.path.abspath(os.path.dirname(result_video))
            dst_dir = os.path.abspath(gdrive_dir)
            if src_dir.lower() == dst_dir.lower():
                self.after(0, self._log, f"☁️ Video đã nằm sẵn trong thư mục Google Drive: {result_video}")
                return result_video

            os.makedirs(dst_dir, exist_ok=True)
            dst_path = os.path.join(dst_dir, os.path.basename(result_video))
            self.after(0, self._log, f"☁️ Đang gửi video thành phẩm sang Google Drive: {dst_dir} ...")
            shutil.copy2(result_video, dst_path)
            self.after(0, self._log, f"☁️ Đã gửi thành công lên Google Drive: {dst_path} (Drive đang tự đồng bộ qua điện thoại)")
            return dst_path
        except Exception as e:
            self.after(0, self._log, f"⚠️ Không thể copy sang Google Drive ({e}). Video gốc vẫn an toàn trên máy.")
            return None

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

    def _resolve_edit_ai_voice_id(self):
        return self._map_voice_label(self.combo_edit_ai_voice.get())

    def _preview_edit_ai_voice(self):
        voice_id = self._resolve_edit_ai_voice_id()
        rate_choice = self.combo_edit_ai_rate.get()
        rate_str = "+20%" if "+20" in rate_choice else ("+0%" if "+0" in rate_choice else "+12%")
        sample = self.txt_edit_script.get("1.0", "end").strip()
        if not sample:
            prod = self.entry_product_name.get().strip() or "sản phẩm công nghệ"
            sample = f"Xin chào mọi người, hôm nay mình sẽ review nhanh {prod} theo đúng kịch bản bạn nhập nhé!"

        self.btn_edit_preview_voice.configure(state="disabled", text="⏳ Đang tạo...")
        self._log(f"🔊 Đang tạo bản nghe thử giọng AI ({self.combo_edit_ai_voice.get()})...")

        def _worker():
            try:
                import tempfile
                tmp_wav = os.path.join(tempfile.gettempdir(), "auto_video_edit_voice_preview.wav")
                gen = AIVideoGenerator(self.settings, log_callback=lambda m: self.after(0, self._log, m))
                res = gen.preview_voice(sample, tmp_wav, voice_id=voice_id, rate_str=rate_str)
                self.after(0, self._on_edit_preview_voice_done, res)
            except Exception as e:
                self.after(0, self._on_edit_preview_voice_done, None, str(e))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_edit_preview_voice_done(self, wav_path, err=None):
        self.btn_edit_preview_voice.configure(state="normal", text="🔊 Nghe Thử Giọng")
        if wav_path and os.path.exists(wav_path):
            self._log("✅ Đang phát giọng đọc AI mẫu...")
            try:
                import winsound
                winsound.PlaySound(wav_path, winsound.SND_FILENAME | winsound.SND_ASYNC)
            except Exception:
                os.startfile(wav_path)
        else:
            msg = err or "Không thể tạo giọng đọc AI. Vui lòng kiểm tra kết nối Internet!"
            self._log(f"❌ Lỗi nghe thử giọng: {msg}")
            messagebox.showwarning("Nghe thử giọng", msg, parent=self)

    def _start_process(self):
        if self.is_processing:
            return

        if self.active_mode == "✨ Tạo Video AI":
            self._start_ai_video_process()
            return
        if self.active_mode == "🤖 Cài Đặt Gemini":
            self._test_gemini_connection()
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
        if "Full-screen" in style_choice:
            edit_style = "fullscreen_fast"
        elif "Vlog" in style_choice:
            edit_style = "vlog_lifestyle"
        elif "Affiliate" in style_choice:
            edit_style = "affiliate_sales"
        elif "Tin Tức" in style_choice or "Kiến Thức" in style_choice:
            edit_style = "news_edu"
        elif "Kể Chuyện" in style_choice or "Storytelling" in style_choice:
            edit_style = "storytelling"
        else:
            edit_style = "tech_review_studio"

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

        edit_script_text = self.txt_edit_script.get("1.0", "end").strip()
        edit_ai_voice_enabled = bool(self.sw_edit_ai_voice.get())
        edit_ai_voice_id = self._resolve_edit_ai_voice_id()
        er_choice = self.combo_edit_ai_rate.get()
        edit_ai_rate = "+20%" if "+20" in er_choice else ("+0%" if "+0" in er_choice else "+12%")

        gdrive_enabled = bool(self.sw_gdrive_sync.get())
        gdrive_dir = self.gdrive_dir_entry.get().strip()
        if gdrive_enabled and not gdrive_dir:
            messagebox.showwarning(
                "Thiếu thư mục Google Drive",
                "Bạn đang bật tự động gửi sang Google Drive nhưng chưa chọn thư mục Drive đích.\n"
                "Vui lòng bấm 'Chọn...' ở dòng 'Thư mục Drive' hoặc tắt công tắc này.",
                parent=self
            )
            return

        current_settings = dict(self.settings)
        current_settings.update({
            "gemini_api_key": self.entry_gemini_key.get().strip(),
            "gemini_model": self.combo_gemini_model.get().strip(),
            "enable_gemini": True,
            "edit_style": edit_style,
            "product_name": self.entry_product_name.get().strip(),
            "pill_label": self.combo_pill_label.get().strip() or "REVIEW",
            "edit_script": edit_script_text,
            "edit_ai_voice_enabled": edit_ai_voice_enabled,
            "edit_ai_voice": edit_ai_voice_id,
            "edit_ai_voice_rate": edit_ai_rate,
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
            "whisper_device": self.settings.get("whisper_device", "auto"),
            "gdrive_sync_enabled": gdrive_enabled,
            "gdrive_sync_dir": gdrive_dir
        })
        self.settings = dict(current_settings)
        save_settings(current_settings)

        def _yn(v):
            return "BẬT" if v else "TẮT"

        self._log(
            f"⚙ Tùy chọn: Cắt lặng={_yn(current_settings['cut_silence'])} | "
            f"Hook={_yn(current_settings['create_hook'])} | "
            f"Zoom={_yn(current_settings['dynamic_zoom'])} | "
            f"Phụ đề={_yn(current_settings['generate_subtitles'])} | "
            f"Giọng AI đọc={_yn(edit_ai_voice_enabled)} | "
            f"Kịch bản nhập={'CÓ' if edit_script_text else 'KHÔNG'} | "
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
            gdrive_copy = self._sync_result_to_gdrive(result_video, settings)
            self.after(0, self._on_finish_success, result_video, gdrive_copy)
        except Exception as e:
            self.after(0, self._on_finish_error, str(e))

    def _update_progress(self, pct):
        self.prog_bar.set(pct)
        self.prog_label.configure(text=f"Tiến độ: {int(pct * 100)}%")

    def _on_finish_success(self, result_video, gdrive_copy=None):
        self.is_processing = False
        self._refresh_action_button()
        self.btn_open_folder.configure(state="normal")
        self.btn_play_video.configure(state="normal")
        self._log(f"✅ Hoàn thành xuất sắc: {os.path.basename(result_video)}")
        info_msg = f"Video của bạn đã được xử lý và xuất xong thành công!\n\nBản trên máy: {result_video}"
        if gdrive_copy and os.path.abspath(gdrive_copy).lower() != os.path.abspath(result_video).lower():
            info_msg += f"\n\n☁️ Bản Google Drive: {gdrive_copy}\n(Google Drive đang tự đồng bộ lên điện thoại của bạn)"
        messagebox.showinfo("Hoàn Tất", info_msg)

    def _on_finish_error(self, err_msg):
        self.is_processing = False
        self._refresh_action_button()
        self._log(f"❌ XẢY RA LỖI: {err_msg}")
        messagebox.showerror("Lỗi Xử Lý", f"Đã có lỗi xảy ra:\n{err_msg}")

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
