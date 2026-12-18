# -*- coding: utf-8 -*-
"""Settings manager for Auto Video Editor AI."""

import json
import os

CONFIG_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config.json")

DEFAULT_SETTINGS = {
    # Gemini AI Configuration
    "gemini_api_key": "",
    "gemini_model": "Gemini 3.5 Flash-Lite (Google API Key - Khuyên dùng)",
    "enable_gemini": True,

    # Editing Style ("tech_review_studio" = chuẩn 5 video mẫu, "fullscreen_fast" = toàn màn hình nhanh)
    "edit_style": "tech_review_studio",
    "product_name": "",
    "pill_label": "REVIEW",
    "studio_fps": 60,
    "studio_sfx": True,
    "studio_bgm": False,
    "studio_focus_y": 0.56,
    "studio_silence_db": -35.0,
    "studio_silence_min": 0.35,

    # Script / Context-Guided Video Editing + Optional AI Voiceover
    "edit_script": "",
    "edit_ai_voice_enabled": False,
    "edit_ai_voice": "tiktok:BV075_streaming",
    "edit_ai_voice_rate": "+12%",

    # Video Layout & Framing
    "aspect_ratio": "9:16",  # "9:16" (TikTok/Shorts), "16:9" (YouTube), "1:1" (Square), "original"
    "target_fps": 60,
    "quality_crf": 18,  # 18 = Very High Quality, 23 = Standard

    # Speed / Performance
    "output_fps": 60,  # 60 (mượt chuẩn mẫu) hoặc 30 (nhanh)
    "video_encoder": "auto",  # "auto" (GPU NVENC/QSV/AMF nếu có), "nvenc", "qsv", "amf", "cpu"
    "hw_decode": True,  # Giải mã phần cứng video 4K/HEVC
    "cpu_preset": "veryfast",  # Preset libx264 khi không có GPU
    "whisper_device": "auto",  # "auto" (CUDA nếu đủ thư viện), "cpu"

    # Smart Cutting
    "cut_silence": True,
    "silence_db": -35.0,  # Audio threshold in dB
    "silence_min_dur": 0.35,  # Min silence duration to cut in seconds
    "silence_pad": 0.12,  # Keep padding before/after speech in seconds
    "create_hook": True,
    "hook_duration": 3.8,  # Duration of viral hook moment in seconds
    "dynamic_zoom": True,  # Subtle 1.07x-1.14x camera zoom on cuts

    # Subtitles & Captions
    "generate_subtitles": True,
    "subtitle_style": "tiktok_yellow",  # "tiktok_yellow", "modern_glow", "minimal_vlog", "karaoke"
    "subtitle_pos": "bottom",  # "bottom", "center"
    "whisper_model": "small",  # "small", "large-v3-turbo"

    # Audio Enhancement
    "voice_enhancement": True,  # Noise reduction + Clarity EQ + -14 LUFS
    "loudnorm": True,
    "bgm_enabled": False,
    "bgm_path": os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "bgm", "chill_tech.wav"),
    "bgm_volume": 0.14,  # Background music volume relative to voice

    # AI Affiliate Video Generator
    "ai_product_name": "",
    "ai_price_text": "",
    "ai_theme": "cyber_ai",
    "ai_voice_enabled": True,
    "ai_voice": "tiktok:BV075_streaming",
    "ai_voice_rate": "+12%",
    "ai_fps": 30,
    "ai_bgm": True,
    "ai_sfx": True,

    # Output & Google Drive Sync
    "custom_output_dir": "",
    "gdrive_sync_enabled": False,
    "gdrive_sync_dir": "",
    "gdrive_input_dir": ""
}


def load_settings():
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                settings = dict(DEFAULT_SETTINGS)
                settings.update(data)
                return settings
        except Exception as e:
            print(f"Error loading config: {e}")
    return dict(DEFAULT_SETTINGS)


def save_settings(settings):
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(settings, f, ensure_ascii=False, indent=2)
        return True
    except Exception as e:
        print(f"Error saving config: {e}")
        return False
