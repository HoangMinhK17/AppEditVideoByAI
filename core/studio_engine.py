# -*- coding: utf-8 -*-
"""Tech Review Studio Engine.

Tái hiện tự động 100% phong cách dựng của các video mẫu (F30, Soditech P6W, SID 215, Eroc, So sánh Eroc vs SID 215):
- Nền mờ tối + khung video bo góc 1000x820 viền trắng, thanh tiến trình đỏ dưới khung.
- Viral Hook 3-6s đầu với tiêu đề 2 tầng (trắng + vàng), badge đỏ, chớp trắng chuyển cảnh.
- Header cố định: nhãn pill đỏ (REVIEW / SO SÁNH...), tên sản phẩm 2 màu, dòng tóm tắt tính năng.
- Thẻ kính (glass card) + icon, chip màu, lower-third giới thiệu sản phẩm, sóng âm khi test âm thanh,
  bảng TỔNG KẾT tick xanh, hiệu ứng nổ giá, nút FOLLOW + tim đập.
- Phụ đề pop-up Segoe UI Black chữ trắng, từ khóa vàng.
- Jump-cut khoảng lặng + cắt câu vấp/lặp (Gemini), giữ nguyên đoạn demo âm thanh.
- HDR (HLG/PQ iPhone) -> SDR BT.709 Hable tonemap, 60fps, giọng studio -14 LUFS + SFX tổng hợp.
- Ghép nhiều clip theo bối cảnh (VD: chèn clip test chống nước vào đúng đoạn đang nói về chống nước).
"""

import os
import re
import json
import math
import time
import wave
import base64
import random
import shutil
import threading
import subprocess
import collections

import numpy as np
import cv2
from PIL import ImageFont
import imageio_ffmpeg

from .audio_processor import AudioProcessor
from .transcriber import Transcriber
from .ai_gemini import GeminiClient

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONTS_DIR = os.path.join(APP_DIR, "assets", "fonts")

SR = 48000
W, H = 1080, 1920
ASPECT = W / H
CX0, CY0 = 48, 430                         # góc trên-trái vùng thẻ đồ họa (dưới header)
BY = 1260                                  # hàng chip / lower-third
CAP_Y = 1440                               # phụ đề (vùng 1/3 dưới, tránh UI TikTok)
MAX_IN = W - 96                            # bề rộng tối đa đồ họa trong khung


# ---------------------------------------------------------------------------- #
# Helpers
# ---------------------------------------------------------------------------- #
def _col(hexrgb):
    r, g, b = hexrgb[0:2], hexrgb[2:4], hexrgb[4:6]
    return f"&H{b}{g}{r}&".upper()


WHITE, YEL, RED, DARK, GRAY, GREEN, CYAN = (_col("FFFFFF"), _col("FFD60A"), _col("FF3B5C"), _col("0E1116"),
                                            _col("C9CED6"), _col("22C55E"), _col("22D3EE"))
ACCENTS = {"red": RED, "cyan": CYAN, "green": GREEN, "yellow": YEL, "blue": CYAN, "white": WHITE}

# Hồ sơ nhịp dựng chuyên nghiệp theo từng phong cách được chọn
STYLE_PROFILES = {
    "tech_review_studio": {
        "name": "Tech Review Studio",
        "silence_pad": 0.11,
        "broll_min": 3.0,
        "broll_max": 5.5,
        "max_cards": 8,
        "zoom_alt": 1.07,
        "zoom_cadence": 2.2,
        "flash_on_cut": True,
        "default_cta": "FOLLOW ĐỂ XEM REVIEW TIẾP",
        "default_hook_main": "CÓ ĐÁNG MUA?",
        "default_badge": "REVIEW THỰC TẾ",
    },
    "vlog_lifestyle": {
        "name": "Vlog Đời Thường",
        "silence_pad": 0.20,
        "broll_min": 3.2,
        "broll_max": 5.8,
        "max_cards": 3,
        "zoom_alt": 1.04,
        "zoom_cadence": 3.5,
        "flash_on_cut": False,
        "default_cta": "FOLLOW ĐỂ XEM VLOG TIẾP",
        "default_hook_main": "MỘT NGÀY CÙNG MÌNH",
        "default_badge": "DAILY VLOG",
    },
    "affiliate_sales": {
        "name": "Affiliate Chốt Đơn TikTok",
        "silence_pad": 0.08,
        "broll_min": 2.0,
        "broll_max": 3.6,
        "max_cards": 7,
        "zoom_alt": 1.10,
        "zoom_cadence": 1.7,
        "flash_on_cut": True,
        "default_cta": "BẤM GIỎ HÀNG GÓC TRÁI ↙",
        "default_hook_main": "DEAL HỜI KHÔNG THỂ BỎ LỠ!",
        "default_badge": "DEAL HOT TIKTOK",
    },
    "news_edu": {
        "name": "Tin Tức / Kiến Thức AI",
        "silence_pad": 0.10,
        "broll_min": 2.6,
        "broll_max": 4.4,
        "max_cards": 8,
        "zoom_alt": 1.06,
        "zoom_cadence": 2.0,
        "flash_on_cut": True,
        "default_cta": "FOLLOW ĐỂ CẬP NHẬT TIN MỚI",
        "default_hook_main": "BẠN ĐÃ BIẾT CHƯA?",
        "default_badge": "TIN NÓNG AI",
    },
    "storytelling": {
        "name": "Kể Chuyện / Storytelling",
        "silence_pad": 0.24,
        "broll_min": 4.0,
        "broll_max": 7.0,
        "max_cards": 3,
        "zoom_alt": 1.05,
        "zoom_cadence": 4.0,
        "flash_on_cut": False,
        "default_cta": "FOLLOW ĐỂ NGHE TIẾP NHÉ",
        "default_hook_main": "CÂU CHUYỆN THẬT 100%",
        "default_badge": "STORYTELLING",
    },
}

ICONS = {
    "check": "m 0 24 l 8 16 l 17 25 l 36 6 l 44 14 l 17 41",
    "warn": "m 22 0 l 44 40 l 0 40 m 20 12 l 24 12 l 23 28 l 21 28 m 20 31 l 24 31 l 24 35 l 20 35",
    "gift": "m 2 14 l 42 14 l 42 22 l 2 22 m 5 24 l 39 24 l 39 44 l 5 44 m 19 14 l 25 14 l 25 44 l 19 44",
    "plug": "m 12 0 l 16 0 l 16 10 l 28 10 l 28 0 l 32 0 l 32 10 l 38 10 l 38 22 b 38 30 30 34 25 34 l 25 44 l 19 44 l 19 34 b 14 34 6 30 6 22 l 6 10 l 12 10",
    "wave": "m 0 16 l 6 16 l 6 28 l 0 28 m 10 8 l 16 8 l 16 36 l 10 36 m 20 0 l 26 0 l 26 44 l 20 44 m 30 10 l 36 10 l 36 34 l 30 34 m 40 18 l 44 18 l 44 26 l 40 26",
    "hand": "m 6 20 b 6 8 38 8 38 20 l 38 30 b 38 40 30 44 22 44 b 14 44 6 40 6 30",
    "box": "m 0 10 l 22 0 l 44 10 l 44 36 l 22 44 l 0 36 m 4 13 l 4 34 l 20 40 l 20 19",
    "star": "m 22 0 l 27 16 l 44 16 l 30 26 l 35 43 l 22 33 l 9 43 l 14 26 l 0 16 l 17 16",
    "battery": "m 0 10 l 36 10 l 36 34 l 0 34 m 36 17 l 42 17 l 42 27 l 36 27",
    "speed": "m 22 4 l 42 24 l 34 32 l 22 20 l 10 32 l 2 24",
    "drop": "m 22 0 b 22 0 6 18 6 30 b 6 38 13 44 22 44 b 31 44 38 38 38 30 b 38 18 22 0 22 0",
    "lock": "m 12 18 l 12 12 b 12 4 32 4 32 12 l 32 18 l 38 18 l 38 42 l 6 42 l 6 18 m 18 18 l 26 18 l 26 12 b 26 8 18 8 18 12",
    "blade": "m 10 10 b 2 18 2 26 10 34 b 18 42 26 42 34 34 b 42 26 42 18 34 10 b 26 2 18 2 10 10",
}
HEART = "m 50 25 b 50 5 20 -5 8 15 b -4 35 25 60 50 80 b 75 60 104 35 92 15 b 80 -5 50 5 50 25"


def _ts(t):
    t = max(t, 0)
    cs = int(round(t * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def _rr(w, h, r):
    w, h, r = int(w), int(h), int(r)
    k = int(r * 0.45)
    return (f"m {r} 0 l {w - r} 0 b {w - k} 0 {w} {k} {w} {r} l {w} {h - r} b {w} {h - k} {w - k} {h} {w - r} {h} "
            f"l {r} {h} b {k} {h} 0 {h - k} 0 {h - r} l 0 {r} b 0 {k} {k} 0 {r} 0")


def _smooth(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def _clean(s, keep_marks=False, maxlen=None):
    s = str(s or "").replace("{", "(").replace("}", ")").replace("\\", "/")
    s = re.sub(r"\s+", " ", s.replace("\n", " ")).strip()
    if not keep_marks:
        s = s.replace("*", "").replace("|", " ")
    if maxlen and len(s) > maxlen:
        s = s[:maxlen].rstrip()
    return s


def _f(x, default=None):
    try:
        v = float(x)
        if math.isfinite(v):
            return v
    except (TypeError, ValueError):
        pass
    return default


def _i(x, default=None):
    try:
        return int(x)
    except (TypeError, ValueError):
        return default


def _merge(intervals):
    out = []
    for a, b in sorted(intervals):
        if out and a <= out[-1][1]:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def _subtract(intervals, holes):
    """intervals - holes (both lists of [a,b])."""
    res = []
    for a, b in intervals:
        cur = [[a, b]]
        for ha, hb in holes:
            nxt = []
            for ca, cb in cur:
                if hb <= ca or ha >= cb:
                    nxt.append([ca, cb])
                    continue
                if ha > ca:
                    nxt.append([ca, ha])
                if hb < cb:
                    nxt.append([hb, cb])
            cur = nxt
        res += cur
    return res


def _load_font(name):
    for d in (FONTS_DIR, r"C:\Windows\Fonts"):
        p = os.path.join(d, name)
        if os.path.exists(p):
            return ImageFont.truetype(p, 100)
    return ImageFont.load_default()


_FONT_BLACK = None
_FONT_BOLD = None


def _tw(txt, size, black=True):
    """Bề rộng chữ (px) theo cách libass tính \\fs (ascent+descent ≈ 1.34em với Segoe UI)."""
    global _FONT_BLACK, _FONT_BOLD
    if _FONT_BLACK is None:
        _FONT_BLACK = _load_font("seguibl.ttf")
        _FONT_BOLD = _load_font("segoeuib.ttf")
    f = _FONT_BLACK if black else _FONT_BOLD
    try:
        return f.getlength(txt) * size / 100 * 0.746
    except Exception:
        return len(txt) * size * 0.5


def _fit(txt, size, maxw, black=True, min_size=24):
    w = _tw(txt, size, black)
    if w <= maxw or w <= 0:
        return size
    return max(min_size, int(size * maxw / w))


# ---------------------------------------------------------------------------- #
# ASS builder (đồ họa động)
# ---------------------------------------------------------------------------- #
class AssBuilder:
    def __init__(self):
        self.events = []
        self.sfx = []

    def ev(self, t0, t1, text, layer=1, style="D"):
        if t1 - t0 > 0.02:
            self.events.append(f"Dialogue: {layer},{_ts(t0)},{_ts(t1)},{style},,0,0,0,,{text}")

    @staticmethod
    def anim(x, y, dx=-50, dy=0, fin=150, fout=180):
        return f"\\move({x + dx},{y + dy},{x},{y},0,260)\\fad({fin},{fout})"

    def box(self, t0, t1, x, y, w, h, r, c, alpha="00", layer=2, mv=(-50, 0)):
        self.ev(t0, t1, f"{{\\an7{self.anim(x, y, *mv)}\\bord0\\shad0\\1c{c}\\1a&H{alpha}&\\p1}}{_rr(w, h, r)}", layer)

    def text(self, t0, t1, x, y, s, size, c=WHITE, black=True, an=7, layer=3, mv=(-50, 0)):
        font = "Segoe UI Black" if black else "Segoe UI"
        b = "" if black else "\\b1"
        self.ev(t0, t1, f"{{\\an{an}{self.anim(x, y, *mv)}\\fn{font}{b}\\fs{size}\\1c{c}\\bord0\\shad0}}{s}", layer)

    def icon(self, t0, t1, name, x, y, c, scale=100):
        self.ev(t0, t1, f"{{\\an7{self.anim(x, y)}\\bord0\\shad0\\1c{c}\\fscx{scale}\\fscy{scale}\\p1}}"
                        f"{ICONS.get(name, ICONS['star'])}", 4)

    def card(self, t0, t1, title, sub=None, accent=RED, icon=None, x=CX0, y=CY0, sfx="pop"):
        ico_w = 62 if icon else 0
        ts_ = _fit(title, 64, MAX_IN - 64 - ico_w)
        ss_ = _fit(sub, 42, MAX_IN - 64 - ico_w, black=False) if sub else 42
        w = max(_tw(title, ts_), _tw(sub, ss_, False) if sub else 0) + 64 + ico_w
        h = 140 if sub else 92
        self.box(t0, t1, x, y, w, h, 22, DARK, "38")
        self.box(t0, t1, x, y, 12, h, 6, accent, "00", layer=3)
        tx = x + 34
        if icon:
            self.icon(t0, t1, icon, x + 32, y + 24, accent)
            tx += 62
        self.text(t0, t1, tx, y + 46, title, ts_, WHITE, an=4)
        if sub:
            self.text(t0, t1, tx, y + 104, sub, ss_, GRAY, black=False, an=4)
        if sfx:
            self.sfx.append((t0, sfx, 0.22))

    def chip(self, t0, t1, label, x, y=BY, c=RED, sfx="pop"):
        w = _tw(label, 54) + 54
        if x + w > W - 48:
            return None
        self.box(t0, t1, x, y, w, 82, 41, c, "00", mv=(0, 40))
        self.text(t0, t1, x + 27, y + 41, label, 54, WHITE, an=4, mv=(0, 40))
        if sfx:
            self.sfx.append((t0, sfx, 0.25))
        return w

    def write(self, path):
        head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: D,Segoe UI Black,60,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,0
Style: Cap,Segoe UI Black,86,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,6,3,5,60,60,0,0

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
        with open(path, "w", encoding="utf-8") as f:   # UTF-8 không BOM -> tiếng Việt chuẩn
            f.write(head + "\n".join(self.events) + "\n")


# ---------------------------------------------------------------------------- #
# SFX tổng hợp
# ---------------------------------------------------------------------------- #
def _sfx_bank():
    rng = np.random.default_rng(7)

    def env(n, a, d):
        e = np.ones(n, np.float32)
        ai = max(1, int(a * SR))
        e[:ai] = np.linspace(0, 1, ai)
        e[ai:] = np.exp(-np.linspace(0, d, n - ai))
        return e

    bank = {}
    n = int(0.45 * SR)
    noise = rng.standard_normal(n).astype(np.float32)
    p = np.arange(n) / n
    c = 0.02 + 0.35 * np.sin(np.pi * p) ** 2
    out = np.zeros(n, np.float32)
    y = 0.0
    for i in range(n):  # lọc thông thấp biến thiên -> tiếng "whoosh"
        y += c[i] * (noise[i] - y)
        out[i] = y
    e = np.sin(np.pi * np.linspace(0, 1, n)) ** 1.5
    bank["whoosh"] = (out * e / (np.abs(out).max() + 1e-9)).astype(np.float32)

    n = int(0.09 * SR); t = np.arange(n) / SR
    f = 700 + 900 * t / t[-1]
    bank["pop"] = (np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, 0.003, 9)).astype(np.float32)

    n = int(0.9 * SR); t = np.arange(n) / SR
    d = np.sin(2 * np.pi * 1318.5 * t) + 0.5 * np.sin(2 * np.pi * 1975.5 * t) + 0.25 * np.sin(2 * np.pi * 2637 * t)
    bank["ding"] = (d / 1.75 * env(n, 0.004, 6)).astype(np.float32)

    n = int(0.6 * SR); t = np.arange(n) / SR
    f = 90 * np.exp(-t * 4) + 40
    bank["boom"] = (np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, 0.005, 7)).astype(np.float32)

    n = int(0.05 * SR); t = np.arange(n) / SR
    bank["tick"] = (np.sin(2 * np.pi * 2200 * t) * env(n, 0.001, 12)).astype(np.float32)
    return bank


# ---------------------------------------------------------------------------- #
# Offline keyword library (khi không có Gemini)
# ---------------------------------------------------------------------------- #
KEYWORD_CARDS = [
    (r"chống nước|kháng nước", "KHẢ NĂNG CHỐNG NƯỚC", "Rửa trực tiếp dưới vòi nước thoải mái", "drop", "cyan"),
    (r"type.?c|tai chi|tai si|cổng sạc", "SẠC TYPE-C TIỆN LỢI", "Dùng chung củ sạc với điện thoại", "plug", "cyan"),
    (r"\bpin\b|mah", "THỜI LƯỢNG PIN", "Dùng lâu, sạc nhanh gọn", "battery", "yellow"),
    (r"bluetooth|2\.4g|kết nối", "KẾT NỐI ĐA DẠNG", "Kết nối nhanh, ổn định", "plug", "cyan"),
    (r"động cơ|tiếng máy|đậm cơ", "ĐỘNG CƠ MẠNH MẼ", "Vận hành khỏe, chắc và đanh", "wave", "cyan"),
    (r"nhỏ gọn|mini|gọn nhẹ", "THIẾT KẾ NHỎ GỌN", "Dễ mang theo đi làm, du lịch", "box", "green"),
    (r"bảo hành", "BẢO HÀNH CHÍNH HÃNG", "An tâm sử dụng lâu dài", "check", "green"),
    (r"âm thanh|\bloa\b|bass", "CHẤT LƯỢNG ÂM THANH", "Âm thanh rõ ràng, sống động", "wave", "cyan"),
    (r"màn hình", "MÀN HÌNH SẮC NÉT", "Hiển thị rõ ràng, sống động", "star", "cyan"),
    (r"camera", "CAMERA CHẤT LƯỢNG", "Chụp ảnh, quay phim sắc nét", "star", "cyan"),
    (r"vệ sinh|tháo rời", "DỄ VỆ SINH", "Tháo rời nhanh, rửa sạch dễ dàng", "check", "green"),
    (r"silent|click|êm", "VẬN HÀNH ÊM ÁI", "Không gây tiếng ồn khó chịu", "wave", "cyan"),
    (r"3d|lưỡi kép", "LƯỠI KÉP 3D", "Ôm sát đường cong khuôn mặt", "blade", "red"),
    (r"khóa an toàn", "KHÓA AN TOÀN", "Tránh bật nhầm khi mang theo", "lock", "yellow"),
    (r"nhược điểm|điểm trừ", "LƯU Ý NHƯỢC ĐIỂM", "Điểm cần cân nhắc trước khi mua", "warn", "yellow"),
    (r"phù hợp", "PHÙ HỢP VỚI AI?", "Đối tượng nên mua sản phẩm này", "check", "green"),
]
PRICE_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(k\b|nghìn|ngàn|triệu|tr\b|củ)", re.IGNORECASE)

ASR_FIXES = [
    (r"\b(?:sít|xít|seed|sit)\s*21\s*(?:năm|nam|5)\b", "SID 215"),
    (r"\b(?:sít|xít|seed|sit)\s*215\b", "SID 215"),
    (r"\b(?:erop|e-rop|ê\s*rốc|ê\s*rốt|i\s*rốc|erock)\b", "Eroc"),
    (r"\b(?:soditec|so\s*di\s*tếch|so\s*đi\s*tếch)\b", "Soditech"),
    (r"\b(?:tai\s*chi|tai\s*si|type\s*si|type\s*xi)\b", "Type-C"),
    (r"\b(?:vau\s*chờ|vâu\s*chờ|vo\s*chờ)\b", "voucher"),
]


def _fix_asr_text(txt):
    if not txt:
        return txt
    out = txt
    for pat, rep in ASR_FIXES:
        out = re.sub(pat, rep, out, flags=re.IGNORECASE)
    return out


# ---------------------------------------------------------------------------- #
# Engine
# ---------------------------------------------------------------------------- #
class StudioEngine:
    def __init__(self, settings, progress_callback=None, log_callback=None):
        self.settings = settings
        self.progress_cb = progress_callback or (lambda p: None)
        self.log_cb = log_callback or (lambda m: None)
        self.ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        self.audio_proc = AudioProcessor(log_callback=self.log_cb)
        fps = _i(settings.get("studio_fps", 60), 60)
        self.F = fps if fps in (24, 25, 30, 48, 50, 60) and SR % fps == 0 else 60
        self.SPF = SR // self.F
        self.hw_decode = bool(settings.get("hw_decode", True))

    # ------------------------------------------------------------------ utils
    def _log(self, msg):
        self.log_cb(msg)

    def _prog(self, p):
        self.progress_cb(min(1.0, max(0.0, p)))

    def _probe(self, path):
        res = subprocess.run([self.ffmpeg, "-hide_banner", "-i", path], stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                             creationflags=_NO_WINDOW)
        err = res.stderr
        info = {"w": 1080, "h": 1920, "dur": 0.0, "fps": 30.0, "hdr": False, "has_audio": "Audio:" in err}
        m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", err)
        if m:
            info["dur"] = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
        m = re.search(r"Stream.*Video:.*?,\s*(\d{2,5})x(\d{2,5})", err)
        if m:
            info["w"], info["h"] = int(m.group(1)), int(m.group(2))
        m = re.search(r"(\d+(?:\.\d+)?)\s*fps", err)
        if m:
            info["fps"] = float(m.group(1))
        rot = re.search(r"rotation of (-?\d+(?:\.\d+)?) degrees", err) or re.search(r"rotate\s*:\s*(-?\d+)", err)
        if rot and int(round(abs(float(rot.group(1))))) % 180 == 90:
            info["w"], info["h"] = info["h"], info["w"]
        info["hdr"] = ("arib-std-b67" in err) or ("smpte2084" in err)
        if info["dur"] <= 0.05:
            last_line = (err.strip().splitlines() or ["Không đọc được thông tin video"])[-1]
            raise RuntimeError(f"Không thể đọc file video '{os.path.basename(path)}': {last_line}")
        return info

    # ------------------------------------------------------------------ main
    def process_project(self, input_videos, output_dir):
        t_start = time.time()
        os.makedirs(output_dir, exist_ok=True)
        work = os.path.join(output_dir, "_temp_work")
        os.makedirs(work, exist_ok=True)
        os.makedirs(os.path.join(work, "fonts"), exist_ok=True)
        for fn in ("seguibl.ttf", "segoeuib.ttf", "segoeui.ttf"):
            src = os.path.join(FONTS_DIR, fn)
            if os.path.exists(src):
                shutil.copy2(src, os.path.join(work, "fonts", fn))

        self._log(f"🎬 TECH REVIEW STUDIO — dựng {len(input_videos)} video toàn màn hình 9:16 (đồ họa + hook + phụ đề)")
        self._prog(0.02)

        # 1. Phân tích từng clip ------------------------------------------------
        clips = []
        transcriber = Transcriber(model_size=self.settings.get("whisper_model", "small"),
                                  status_callback=self._log, device=self.settings.get("whisper_device", "auto"))
        n = len(input_videos)
        for idx, path in enumerate(input_videos):
            info = self._probe(path)
            c = {"id": idx, "path": path, "name": os.path.basename(path), "info": info}
            self._log(f"  [🔍 Clip {idx}] {c['name']} — {info['w']}x{info['h']}, {info['dur']:.1f}s"
                      f"{', HDR → SDR' if info['hdr'] else ''}")
            if info["h"] >= info["w"]:
                sw = 1152
                sh = int(round(sw * info["h"] / info["w"] / 2)) * 2
            else:
                sh = 1080
                sw = int(round(sh * info["w"] / info["h"] / 2)) * 2
            c["SW"], c["SH"] = sw, sh
            c["raw_wav"] = os.path.join(work, f"clip{idx:02d}_raw.wav")
            c["voice_wav"] = os.path.join(work, f"clip{idx:02d}_voice.wav")
            c["segments"], c["silences"] = [], []
            if info["has_audio"]:
                self.audio_proc.extract_audio(path, c["raw_wav"], sample_rate=SR)
                base = 0.05 + 0.30 * idx / n
                c["segments"] = transcriber.transcribe_wav(
                    c["raw_wav"], language="vi", total_duration=info["dur"],
                    progress_cb=lambda f, b=base: self._prog(b + 0.30 / n * f))
                for seg in c["segments"]:
                    seg["text"] = _fix_asr_text(seg.get("text", ""))
                    for w_item in (seg.get("words") or []):
                        w_item["w"] = _fix_asr_text(w_item.get("w", ""))
                c["silences"] = self.audio_proc.detect_silences(
                    c["raw_wav"], silence_db=float(self.settings.get("studio_silence_db", -35.0)),
                    min_duration=float(self.settings.get("studio_silence_min", 0.35)))
            c["has_speech"] = sum(s["e"] - s["s"] for s in c["segments"]) >= 1.2
            self._analyze_clip_visuals(c)
            clips.append(c)

        if len(clips) > 1:
            prof = self._style_profile()
            n_talk = sum(1 for c in clips if c["has_speech"])
            n_broll = len(clips) - n_talk
            self._log(f"📂 Phân tích folder {len(clips)} video ({n_talk} clip lời thoại, {n_broll} clip B-roll/hình ảnh) "
                      f"theo phong cách [{prof['name']}]...")

        with open(os.path.join(output_dir, "transcript.json"), "w", encoding="utf-8") as f:
            json.dump([{"clip": c["name"], "segments": c["segments"]} for c in clips], f, ensure_ascii=False, indent=2)

        self._ai_voice_wav = None
        self._ai_voice_subs = None
        ai_sents = []
        ai_dur = 0.0

        edit_script = str(self.settings.get("edit_script", "")).strip()
        use_ai_voice = bool(self.settings.get("edit_ai_voice_enabled", False))

        # 1b. Nếu bật Giọng AI đọc lời thoại -> tạo voiceover TRƯỚC để biết chính xác mốc giây từng câu thoại
        if edit_script and use_ai_voice:
            from .ai_video_generator import AIVideoGenerator
            self._log("🎙️ Đang tạo giọng AI đọc theo lời thoại & bối cảnh đã nhập...")
            ai_gen = AIVideoGenerator(self.settings, log_callback=self._log)
            ai_wav_raw = os.path.join(work, "edit_ai_voice.wav")
            ai_wav, ai_dur, ai_subs = ai_gen._generate_voiceover(
                edit_script,
                ai_wav_raw,
                voice_id=str(self.settings.get("edit_ai_voice", "tiktok:BV075_streaming")),
                rate_str=str(self.settings.get("edit_ai_voice_rate", "+12%")),
                voice_enabled=True,
            )
            self._ai_voice_wav = ai_wav
            self._ai_voice_subs = ai_subs
            ai_sents = getattr(ai_gen, "last_sentence_events", None) or ai_subs

        # 1c. Trích xuất khung hình đại diện (keyframes) để Gemini Vision NHÌN THẤY nội dung từng video
        media_parts = []
        if len(clips) > 1 or (edit_script and use_ai_voice):
            per_c = 2 if len(clips) <= 6 else 1
            media_parts = self._extract_clip_keyframes(clips, work, per_clip=per_c)

        # 2. Kịch bản dựng bằng Gemini Vision ---------------------------------
        self._prog(0.36)
        raw_plan = self._ask_gemini(
            clips,
            media_parts=media_parts,
            voice_sents=ai_sents if (edit_script and use_ai_voice) else None,
            voice_dur=ai_dur if (edit_script and use_ai_voice) else 0.0,
        )
        plan = self._sanitize_plan(raw_plan, clips)
        if isinstance(raw_plan, dict) and isinstance(raw_plan.get("clip_descriptions"), dict):
            desc_str = " | ".join(f"Clip {k}: {v}" for k, v in raw_plan["clip_descriptions"].items())
            if desc_str:
                self._log(f"👁️ AI nhận diện hình ảnh: {desc_str}")
        self._log(f"🧠 Kịch bản: {'Gemini Vision AI' if raw_plan else 'AI offline (từ khóa)'} — "
                  f"{len(plan['cards'])} thẻ đồ họa, {len(plan['remove'])} đoạn vấp/lặp cần cắt, "
                  f"{len(plan['captions'])} câu phụ đề")
        with open(os.path.join(work, "studio_plan.json"), "w", encoding="utf-8") as f:
            json.dump({"raw": raw_plan, "final": plan}, f, ensure_ascii=False, indent=2)

        # 3. EDL ---------------------------------------------------------------
        self._prog(0.46)
        if edit_script and use_ai_voice and self._ai_voice_wav:
            self._build_edl_from_script_shots(clips, raw_plan, ai_sents, ai_dur + 0.35)
            self._log(f"✂ Đã cắt ghép đúng thứ tự & bối cảnh lời thoại AI: {self.TOTAL:.1f}s ({len(self._ai_voice_subs)} cụm phụ đề)")
        else:
            self._build_edl(clips, plan)
            if edit_script:
                self._log("📝 Đã áp dụng bối cảnh & lời thoại người dùng vào kịch bản dựng (giữ giọng gốc video).")

        self._log(f"✂ Timeline: {len(self.segs)} đoạn, thời lượng {self.TOTAL:.1f}s "
                  f"(gốc {sum(c['info']['dur'] for c in clips):.1f}s), hook {self.HOOK_LEN:.2f}s")

        # 4. Đồ họa ASS + SFX ---------------------------------------------------
        A = self._build_graphics(clips, plan)
        ass_path = os.path.join(work, "graphics.ass")
        A.write(ass_path)

        # 5. Âm thanh ------------------------------------------------------------
        self._prog(0.50)
        mix_wav = os.path.join(work, "mix.wav")
        self._build_audio(clips, A.sfx, mix_wav)

        # 6. Render --------------------------------------------------------------
        self._prog(0.55)
        base = re.sub(r'[\\/:*?"<>|]+', "", plan["base_name"]).strip().replace(" ", "_") or "video"
        out_path = os.path.join(output_dir, f"{base}_review_tiktok.mp4")
        self._render(clips, mix_wav, work, out_path)

        # 7. SEO guide ------------------------------------------------------------
        self._export_seo(plan, output_dir, base, os.path.basename(out_path))
        self._prog(1.0)
        mins, secs = divmod(int(time.time() - t_start), 60)
        self._log(f"⏱ Tổng thời gian: {mins} phút {secs} giây")
        self._log(f"🎉 XUẤT VIDEO HOÀN TẤT: {out_path}")
        return out_path

    def _extract_clip_keyframes(self, clips, work, per_clip=2):
        """Extract compact JPEG keyframes via FFmpeg so Gemini Vision can actually SEE each video clip."""
        parts = []
        max_clips = min(len(clips), 12)
        extracted = 0
        for c in clips[:max_clips]:
            dur = max(0.5, float(c["info"]["dur"] or 1.0))
            fracs = [0.25, 0.65] if (per_clip >= 2 and dur >= 2.0) else [0.40]
            clip_imgs = []
            for fi, fr in enumerate(fracs):
                ts = max(0.1, min(dur - 0.1, dur * fr))
                jpg_path = os.path.join(work, f"kf_c{c['id']:02d}_{fi}.jpg")
                cmd = [
                    self.ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                    "-ss", f"{ts:.2f}", "-i", c["path"],
                    "-frames:v", "1", "-vf", "scale=360:-2", "-q:v", "6", jpg_path
                ]
                subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=_NO_WINDOW)
                if os.path.exists(jpg_path) and os.path.getsize(jpg_path) > 500:
                    with open(jpg_path, "rb") as f:
                        b64 = base64.b64encode(f.read()).decode("ascii")
                    clip_imgs.append(b64)
                    extracted += 1
            if clip_imgs:
                parts.append({"text": f"[HÌNH ẢNH THỰC TẾ CỦA CLIP {c['id']} - {c['name']} (dài {dur:.1f}s)]:"})
                for b64 in clip_imgs:
                    parts.append({"inlineData": {"mimeType": "image/jpeg", "data": b64}})
        if extracted:
            self._log(f"👁️ Đã trích xuất {extracted} khung hình đại diện để Gemini Vision xem và ghép đúng bối cảnh...")
        return parts

    # ------------------------------------------------------------------ Gemini
    def _ask_gemini(self, clips, media_parts=None, voice_sents=None, voice_dur=0.0):
        key = str(self.settings.get("gemini_api_key", "")).strip()
        model = str(self.settings.get("gemini_model", ""))
        if not self.settings.get("enable_gemini", True) or (not key and "Antigravity" not in model):
            self._log("ℹ Chưa cấu hình Gemini → dùng AI offline (vẫn đủ khung, phụ đề, hook, thẻ theo từ khóa).")
            return None
        lines, total = [], 0
        for c in clips:
            role_lbl = c.get("role_hint", "broll_action")
            bh = c.get("best_window", (0.0, c["info"]["dur"]))
            lines.append(f"=== CLIP {c['id']}: {c['name']} (dài {c['info']['dur']:.1f}s, vai trò: {role_lbl}, "
                         f"đoạn hình đẹp nhất: {bh[0]:.1f}s-{bh[1]:.1f}s"
                         f"{'' if c['has_speech'] else ', KHÔNG lời thoại / B-roll'}) ===")
            for s in c["segments"]:
                if total > 450:
                    break
                lines.append(f"[{s['s']:.2f} - {s['e']:.2f}] {s['text']}")
                total += 1
        hint = str(self.settings.get("product_name", "")).strip()
        pill = str(self.settings.get("pill_label", "REVIEW")).strip() or "REVIEW"
        edit_script = str(self.settings.get("edit_script", "")).strip()
        edit_style = str(self.settings.get("edit_style", "tech_review_studio")).lower()
        style_guides = {
            "vlog_lifestyle": (
                "PHONG CÁCH VLOG ĐỜI THƯỜNG (LIFESTYLE): Giọng điệu gần gũi, nhẹ nhàng, tự nhiên như kể chuyện hàng ngày. "
                "Chỉ dùng 2-4 thẻ đồ họa ngắn gọn tinh tế, không quá ồn ào; CTA dạng 'FOLLOW ĐỂ XEM VLOG TIẾP'."
            ),
            "affiliate_sales": (
                "PHONG CÁCH AFFILIATE CHỐT ĐƠN TIKTOK: Nhịp nhanh, Hook đánh thẳng vào deal hời/nỗi đau, "
                "làm nổi bật giá & ưu đãi, CTA dạng 'BẤM GIỎ HÀNG GÓC TRÁI ↙'."
            ),
            "news_edu": (
                "PHONG CÁCH TIN TỨC / KIẾN THỨC AI: Nhịp gọn gàng, chuyên nghiệp, nhấn mạnh số liệu và các ý chính dạng bullet, "
                "CTA dạng 'FOLLOW ĐỂ CẬP NHẬT TIN MỚI'."
            ),
            "storytelling": (
                "PHONG CÁCH KỂ CHUYỆN (STORYTELLING): Giữ mạch cảm xúc tự nhiên, không cắt quá gắt làm mất cảm xúc, "
                "dùng ít thẻ đồ họa để tập trung vào câu chuyện và phụ đề cảm xúc."
            ),
        }
        prompt = STUDIO_PROMPT.replace("{TRANSCRIPT}", "\n".join(lines)) \
            .replace("{N}", str(len(clips))) \
            .replace("{HINT}", hint or "(không có – tự suy ra từ lời thoại)") \
            .replace("{PILL}", pill)
        if edit_style in style_guides:
            prompt += f"\n\n--- ĐỊNH HƯỚNG PHONG CÁCH DỰNG ---\n{style_guides[edit_style]}\n"
        if edit_script:
            prompt += (
                "\n\n--- BỐI CẢNH & LỜI THOẠI YÊU CẦU TỪ NGƯỜI DÙNG (ƯU TIÊN CAO NHẤT) ---\n"
                f"{edit_script}\n"
                "--- HẾT YÊU CẦU NGƯỜI DÙNG ---\n"
                "QUAN TRỌNG: Hãy QUAN SÁT KỸ HÌNH ẢNH THỰC TẾ CỦA TỪNG CLIP ĐÍNH KÈM ở trên! "
                "TUYỆT ĐỐI KHÔNG đoán bừa theo thứ tự tên file — hãy xem ảnh để biết chính xác Clip nào đang quay cảnh gì "
                "(VD: cảnh thức dậy trên giường, cảnh luộc trứng trên bếp, cảnh mở hộp, cảnh test nước...) và sắp xếp đúng thứ tự theo lời thoại!\n"
            )
        if voice_sents and voice_dur > 0:
            v_lines = [f"  Câu {i} [{s['s']:.2f}s - {s['e']:.2f}s]: {s['text']}" for i, s in enumerate(voice_sents)]
            prompt += (
                f"\n--- TIMELINE GIỌNG ĐỌC AI CHÍNH XÁC (Tổng thời lượng: {voice_dur:.2f}s) ---\n"
                + "\n".join(v_lines) +
                "\n--- YÊU CẦU BẮT BUỘC KHI CÓ GIỌNG ĐỌC AI ---\n"
                "Hãy thêm 2 trường sau vào JSON trả về:\n"
                "1. \"clip_descriptions\": {\"0\": \"mô tả ngắn cảnh thật trong Clip 0\", \"1\": \"mô tả ngắn cảnh thật trong Clip 1\"}\n"
                "2. \"timeline_shots\": mảng ánh xạ CHÍNH XÁC từng mốc giây lời thoại (từ 0.0 đến "
                f"{voice_dur:.2f}s, liền mạch không bỏ trống) sang ĐÚNG clip_id có hình ảnh khớp nhất với câu nói đó!\n"
                "Ví dụ: nếu câu 0 [0.00s - 4.90s] nói về 'thức dậy' và hình ảnh Clip 1 là cảnh thức dậy, "
                "còn câu 1 [4.90s - 7.10s] nói về 'luộc trứng' và hình ảnh Clip 0 là cảnh luộc trứng thì PHẢI trả về:\n"
                "\"timeline_shots\": [{\"clip_id\": 1, \"out_start\": 0.0, \"out_end\": 4.9, \"reason\": \"cảnh thức dậy\"}, "
                "{\"clip_id\": 0, \"out_start\": 4.9, \"out_end\": 7.1, \"reason\": \"cảnh luộc trứng\"}]\n"
            )
        elif media_parts:
            prompt += (
                "\nHãy thêm trường \"clip_descriptions\": {\"0\": \"mô tả ngắn cảnh trong Clip 0\", ...} vào JSON "
                "và sắp xếp \"sequence\" / \"clip_order\" dựa trên HÌNH ẢNH THỰC TẾ của từng clip.\n"
            )
        self._log(f"🧠 Gemini Vision ({model or 'API'}) đang xem hình ảnh các clip & lên kịch bản dựng đúng bối cảnh...")
        client = GeminiClient(key, model)
        try:
            data = client._send_prompt(prompt, timeout=150, json_mode=True, media_parts=media_parts)
        except TypeError:
            data = client._send_prompt(prompt)
        if not isinstance(data, dict):
            self._log("⚠ Gemini không phản hồi hợp lệ → chuyển sang AI offline.")
            return None
        return data

    # ------------------------------------------------------------------ Style & Visual Clip Analysis
    def _style_profile(self):
        key = str(self.settings.get("edit_style", "tech_review_studio")).lower()
        return STYLE_PROFILES.get(key, STYLE_PROFILES["tech_review_studio"])

    def _analyze_clip_visuals(self, c):
        """Fast OpenCV visual analysis to find the sharpest/most dynamic highlight window & classify clip role."""
        prof = self._style_profile()
        dur = float(c["info"]["dur"] or 0.0)
        if c["has_speech"]:
            c["role_hint"] = "talking_main" if dur >= 22.0 else "talking_short"
        else:
            c["role_hint"] = "broll_action"

        target_len = min(dur, (prof["broll_min"] + prof["broll_max"]) * 0.5)
        if dur <= target_len + 0.8:
            c["best_window"] = (0.0, dur)
            c["visual_score"] = 1.0
            return

        # Sample up to 7 frames quickly with OpenCV to locate the sharpest, highest-action highlight window
        best_t = min(max(0.5, dur * 0.2), max(0.0, dur - target_len))
        best_score = 0.0
        try:
            cap = cv2.VideoCapture(c["path"])
            if cap.isOpened():
                margin = min(0.6, dur * 0.08)
                usable_end = max(margin + 0.5, dur - target_len - margin * 0.5)
                n_samples = 7
                prev_gray = None
                scores = []
                for k in range(n_samples):
                    t_s = margin + (usable_end - margin) * (k / max(1, n_samples - 1))
                    cap.set(cv2.CAP_PROP_POS_MSEC, t_s * 1000.0)
                    ok, frame = cap.read()
                    if not ok or frame is None:
                        continue
                    small = cv2.resize(frame, (160, 284), interpolation=cv2.INTER_AREA)
                    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
                    sharp = float(cv2.Laplacian(gray, cv2.CV_64F).var())
                    motion = float(np.mean(cv2.absdiff(gray, prev_gray))) if prev_gray is not None else 12.0
                    bright = float(np.mean(gray))
                    prev_gray = gray
                    bright_ok = 1.0 if 28.0 <= bright <= 235.0 else 0.35
                    sc = (min(sharp, 800.0) * 0.5 + min(motion, 40.0) * 10.0) * bright_ok
                    scores.append((sc, t_s))
                cap.release()
                if scores:
                    best_score, best_t = max(scores, key=lambda x: x[0])
        except Exception:
            pass

        w_start = max(0.0, min(best_t, max(0.0, dur - target_len)))
        w_end = min(dur, w_start + target_len)
        c["best_window"] = (round(w_start, 2), round(w_end, 2))
        c["visual_score"] = round(best_score, 1)

    def _smart_folder_sequence(self, clips):
        """Intelligently order and weave ALL clips in a folder according to clip roles & selected style."""
        prof = self._style_profile()
        talking = [c for c in clips if c["has_speech"]]
        brolls = [c for c in clips if not c["has_speech"]]

        # Case 1: Pure visual / Vlog / Product footage folder (no speech clips)
        if not talking:
            seq = []
            for c in clips:
                a, b = c.get("best_window", (0.0, c["info"]["dur"]))
                if len(clips) <= 3 and c["info"]["dur"] > prof["broll_max"] * 2.2:
                    mid = c["info"]["dur"] * 0.55
                    seg_len = min(prof["broll_max"], c["info"]["dur"] * 0.35)
                    seq.append((c["id"], a, min(b, mid - 0.5)))
                    seq.append((c["id"], mid, min(c["info"]["dur"], mid + seg_len)))
                else:
                    seq.append((c["id"], a, b))
            return seq

        # Case 2: Talking clips (order Intro -> Body -> Price/Conclusion) + B-roll weaving
        intro_cs, body_cs, outro_cs = [], [], []
        for c in talking:
            txt = " ".join(s["text"] for s in c["segments"]).lower()
            nm = c["name"].lower()
            if any(k in txt or k in nm for k in ["chào", "mở hộp", "unbox", "đầu tiên", "intro", "hôm nay mình"]):
                intro_cs.append(c)
            elif any(k in txt or k in nm for k in ["tổng kết", "kết luận", "giá", "voucher", "chốt đơn", "giỏ hàng", "follow", "outro"]):
                outro_cs.append(c)
            else:
                body_cs.append(c)
        ordered_talk = intro_cs + body_cs + outro_cs
        if not brolls:
            return [(c["id"], 0.0, c["info"]["dur"]) for c in ordered_talk]

        seq = []
        used_broll = set()
        topic_map = [
            (r"nước|rửa|water|chống nước", r"chống nước|kháng nước|rửa"),
            (r"hộp|unbox|box", r"mở hộp|đập hộp|phụ kiện|trong hộp"),
            (r"sạc|pin|type|cổng|charge", r"sạc|pin|type-c|cổng|nhanh"),
            (r"test|thử|demo|cạo|nghe", r"test|thử|trải nghiệm|động cơ|mạnh"),
        ]
        splices_by_clip = {c["id"]: [] for c in ordered_talk}
        main_talk = max(ordered_talk, key=lambda c: c["info"]["dur"])

        for bc in brolls:
            b_name = bc["name"].lower()
            ba, bb = bc.get("best_window", (0.0, min(bc["info"]["dur"], prof["broll_max"])))
            placed = False
            for fname_re, speech_re in topic_map:
                if re.search(fname_re, b_name):
                    for tc in ordered_talk:
                        for s in tc["segments"]:
                            if re.search(speech_re, s["text"].lower()):
                                splices_by_clip[tc["id"]].append((s["e"], bc["id"], ba, bb))
                                placed = True
                                used_broll.add(bc["id"])
                                break
                        if placed:
                            break
                if placed:
                    break

        remaining_brolls = [bc for bc in brolls if bc["id"] not in used_broll]
        if remaining_brolls:
            mt_dur = main_talk["info"]["dur"]
            n_rem = len(remaining_brolls)
            for idx, bc in enumerate(remaining_brolls):
                ba, bb = bc.get("best_window", (0.0, min(bc["info"]["dur"], prof["broll_max"])))
                t_pos = mt_dur * (0.22 + 0.56 * (idx + 0.5) / max(1, n_rem))
                if main_talk["segments"]:
                    nearest = min(main_talk["segments"], key=lambda s: abs(s["e"] - t_pos))
                    t_pos = nearest["e"]
                splices_by_clip[main_talk["id"]].append((t_pos, bc["id"], ba, bb))

        for tc in ordered_talk:
            pts = sorted(splices_by_clip.get(tc["id"], []), key=lambda x: x[0])
            cur = 0.0
            for t_pos, bid, ba, bb in pts:
                if t_pos > cur + 0.8:
                    seq.append((tc["id"], cur, min(t_pos, tc["info"]["dur"])))
                    cur = min(t_pos, tc["info"]["dur"])
                seq.append((bid, ba, bb))
            if cur < tc["info"]["dur"] - 0.5:
                seq.append((tc["id"], cur, tc["info"]["dur"]))

        return seq or [(c["id"], 0.0, c["info"]["dur"]) for c in clips]

    # ------------------------------------------------------------------ plan
    def _sanitize_plan(self, raw, clips):
        raw = raw if isinstance(raw, dict) else {}
        nclips = len(clips)

        def clip_of(x):
            cid = _i(x, 0) if nclips > 1 else 0
            return cid if 0 <= cid < nclips else None

        def rng(d, min_len=0.2):
            if not isinstance(d, dict):
                return None
            cid = clip_of(d.get("clip_id", 0))
            if cid is None:
                return None
            dur = clips[cid]["info"]["dur"]
            a, b = _f(d.get("start")), _f(d.get("end"))
            if a is None:
                return None
            a = min(max(0.0, a), dur)
            b = a + 4.0 if b is None else min(max(0.0, b), dur)
            if b - a < min_len:
                return None
            return cid, a, b

        # tên sản phẩm / header
        hint = _clean(self.settings.get("product_name", ""), maxlen=40)
        hdr = raw.get("header") if isinstance(raw.get("header"), dict) else {}
        left = _clean(hdr.get("brand"), maxlen=22).upper()
        right = _clean(hdr.get("model"), maxlen=22).upper()
        if hint:
            toks = hint.upper().split()
            left, right = (" ".join(toks[:-1]), toks[-1]) if len(toks) > 1 else (toks[0], "")
        if not left and not right:
            folder = os.path.basename(os.path.dirname(clips[0]["path"]))
            nm = folder if folder and folder.lower() not in {"desktop", "downloads", "videos"} else \
                os.path.splitext(clips[0]["name"])[0]
            toks = _clean(nm, maxlen=30).upper().split()
            left, right = (" ".join(toks[:-1]), toks[-1]) if len(toks) > 1 else ((toks or ["REVIEW"])[0], "")
        subtitle = _clean(hdr.get("subtitle"), maxlen=56)
        pill = _clean(self.settings.get("pill_label") or hdr.get("pill") or "REVIEW", maxlen=14).upper()

        plan = {
            "header": {"left": left, "right": right, "subtitle": subtitle, "pill": pill},
            "base_name": (hint or f"{left} {right}").strip(),
        }

        # remove / keep
        removes, keeps = [], []
        for d in raw.get("remove") or []:
            r = rng(d, 0.15)
            if r and r[2] - r[1] <= 8.0:
                removes.append(r)
        demos = []
        for d in raw.get("sound_demos") or []:
            r = rng(d, 0.4)
            if r:
                demos.append({"clip": r[0], "start": r[1], "end": r[2],
                              "label": _clean(d.get("label"), maxlen=26).upper()})
                keeps.append(r)
        plan["remove"], plan["keep"], plan["sound_demos"] = removes, keeps, demos

        # sequence (đa clip)
        seq = []
        if nclips > 1:
            for d in raw.get("sequence") or []:
                r = rng(d, 0.5)
                if r:
                    seq.append(r)
            used = {}
            clean = []
            for cid, a, b in seq:   # bỏ phần trùng lặp
                parts = _subtract([[a, b]], used.get(cid, []))
                for pa, pb in parts:
                    if pb - pa >= 0.5:
                        clean.append((cid, pa, pb))
                used.setdefault(cid, []).append([a, b])
            seq = clean
            order = [_i(x) for x in (raw.get("clip_order") or [])]
            order = [x for x in order if x is not None and 0 <= x < nclips]
            for c in clips:
                if c["id"] not in order:
                    order.append(c["id"])
            if not seq:
                seq = self._smart_folder_sequence(clips)
            else:
                referenced = {s[0] for s in seq}
                prof = self._style_profile()
                for cid in order:
                    if cid not in referenced:
                        c_un = clips[cid]
                        if c_un["has_speech"]:
                            seq.append((cid, 0.0, c_un["info"]["dur"]))
                        else:
                            ba, bb = c_un.get("best_window", (0.0, min(c_un["info"]["dur"], prof["broll_max"])))
                            seq.append((cid, ba, bb))
        else:
            seq = [(0, 0.0, clips[0]["info"]["dur"])]
        plan["sequence"] = seq

        # hook
        hook = raw.get("hook") if isinstance(raw.get("hook"), dict) else {}
        shots = []
        for d in (hook.get("shots") or [hook]):
            r = rng(d, 1.0)
            if r:
                shots.append(r)
        tot = 0.0
        clean_shots = []
        for cid, a, b in shots[:2]:
            b = min(b, a + 6.0, a + 6.5 - tot)
            if b - a >= 1.0:
                clean_shots.append((cid, a, b))
                tot += b - a
        if not clean_shots:
            clean_shots = self._fallback_hook(clips)
        prof = self._style_profile()
        plan["hook"] = {
            "shots": clean_shots,
            "title_top": _clean(hook.get("title_top"), maxlen=24).upper() or f"{left} {right}".strip(),
            "title_main": _clean(hook.get("title_main"), maxlen=22).upper() or prof["default_hook_main"],
            "badge": _clean(hook.get("badge"), maxlen=26).upper() or prof["default_badge"],
            "caption": _clean(hook.get("caption"), keep_marks=True, maxlen=90),
        }

        # intro lower third
        it = raw.get("intro") if isinstance(raw.get("intro"), dict) else None
        r = rng(it, 1.0) if it else None
        plan["intro"] = None
        if r:
            plan["intro"] = {"clip": r[0], "start": r[1], "end": min(r[2], r[1] + 9),
                             "label": _clean(it.get("label"), maxlen=24).upper() or "SẢN PHẨM",
                             "name": _clean(it.get("name"), maxlen=28).upper() or f"{left} {right}".strip()}

        # cards
        cards = []
        for d in raw.get("cards") or []:
            r = rng(d, 1.0)
            title = _clean((d or {}).get("title"), maxlen=30).upper() if isinstance(d, dict) else ""
            if not r or not title:
                continue
            chips = []
            for ch in d.get("chips") or []:
                if not isinstance(ch, dict):
                    continue
                lab = _clean(ch.get("label"), maxlen=22).upper()
                at = _f(ch.get("at"), r[1] + 1.0)
                if lab:
                    chips.append({"label": lab, "at": min(max(at, r[1]), r[2] - 0.3),
                                  "accent": str(ch.get("accent", "")).lower()})
            cards.append({"clip": r[0], "start": r[1], "end": min(r[2], r[1] + 16), "title": title,
                          "sub": _clean(d.get("sub"), maxlen=48),
                          "icon": str(d.get("icon", "star")).lower() if str(d.get("icon", "")).lower() in ICONS else "star",
                          "accent": str(d.get("accent", "red")).lower(), "chips": chips[:3]})
        plan["cards"] = cards[:prof["max_cards"]]

        # price
        pr = raw.get("price") if isinstance(raw.get("price"), dict) else None
        r = rng(pr, 1.0) if pr else None
        plan["price"] = None
        if r and _clean(pr.get("value")):
            plan["price"] = {"clip": r[0], "start": r[1], "end": min(r[2], r[1] + 7),
                             "label": _clean(pr.get("label"), maxlen=22).upper() or "GIÁ CHỈ KHOẢNG",
                             "value": _clean(pr.get("value"), maxlen=8).upper(),
                             "stamp": _clean(pr.get("stamp"), maxlen=20).upper()}

        # summary
        sm = raw.get("summary") if isinstance(raw.get("summary"), dict) else None
        r = rng(sm, 2.0) if sm else None
        plan["summary"] = None
        if r:
            items = []
            for it2 in sm.get("items") or []:
                if isinstance(it2, dict):
                    txt = _clean(it2.get("text"), maxlen=34)
                    at = _f(it2.get("at"))
                else:
                    txt, at = _clean(it2, maxlen=34), None
                if txt:
                    items.append({"text": txt, "at": at})
            items = items[:4]
            if len(items) >= 2:
                span = r[2] - r[1]
                for k, itx in enumerate(items):
                    if itx["at"] is None or not (r[1] <= itx["at"] <= r[2]):
                        itx["at"] = r[1] + 0.8 + (span - 1.2) * k / len(items)
                plan["summary"] = {"clip": r[0], "start": r[1], "end": min(r[2], r[1] + 20),
                                   "title": _clean(sm.get("title"), maxlen=22).upper() or "TỔNG KẾT",
                                   "items": items}

        # cta
        ct = raw.get("cta") if isinstance(raw.get("cta"), dict) else {}
        cid = clip_of(ct.get("clip_id", seq[-1][0])) if ct else None
        cst = _f(ct.get("start")) if ct else None
        plan["cta"] = {"clip": cid if cid is not None else seq[-1][0], "start": cst,
                       "label": _clean(ct.get("label"), maxlen=30).upper() or prof["default_cta"],
                       "sub": _clean(ct.get("sub"), maxlen=44) or "Có câu hỏi? Comment bên dưới nhé!"}

        # captions
        caps = []
        for d in raw.get("captions") or []:
            r = rng(d, 0.25)
            txt = _clean((d or {}).get("text"), keep_marks=True, maxlen=160) if isinstance(d, dict) else ""
            if r and txt:
                caps.append({"clip": r[0], "start": r[1], "end": r[2], "text": txt})
        speech_total = sum(len(c["segments"]) for c in clips)
        covered = sum(1 for c in clips for s in c["segments"]
                      if any(cp["clip"] == c["id"] and cp["start"] <= s["e"] and cp["end"] >= s["s"] for cp in caps))
        plan["captions"] = caps if caps and covered >= 0.6 * max(1, speech_total) else []
        plan["highlights"] = [_clean(k).lower() for k in (raw.get("keywords") or []) if _clean(k)][:40]
        plan["seo"] = raw.get("seo") if isinstance(raw.get("seo"), dict) else {}

        if not raw:
            self._offline_fill(plan, clips)
        return plan

    def _fallback_hook(self, clips):
        best = None
        for c in clips:
            for s in c["segments"]:
                d = s["e"] - s["s"]
                txt = s["text"].lower()
                if 2.2 <= d <= 6.5 and (PRICE_RE.search(txt) or any(k in txt for k in
                                        ["đáng", "ngon", "sốc", "năm", "test", "chống nước", "giá"])):
                    return [(c["id"], s["s"], min(s["e"], s["s"] + 6.0))]
                if best is None and d >= 2.0 and s["s"] > 5.0:
                    best = (c["id"], s["s"], min(s["e"], s["s"] + 5.0))
        if best:
            return [best]
        best_vis = max(clips, key=lambda c: float(c.get("visual_score", 0.0)))
        ba, bb = best_vis.get("best_window", (0.0, min(best_vis["info"]["dur"], 3.5)))
        return [(best_vis["id"], ba, min(bb, ba + 3.5))]

    def _offline_fill(self, plan, clips):
        """Kịch bản đồ họa khi không có Gemini: nhận diện từ khóa, demo âm thanh, và chèn B-roll."""
        all_txt = " ".join(s["text"] for c in clips for s in c["segments"]).lower()
        folder = os.path.basename(os.path.dirname(clips[0]["path"]))
        hint = _clean(self.settings.get("product_name", ""), maxlen=40)
        if not hint:
            combined = f"{folder} {all_txt[:500]}".lower()
            if "so sánh" in combined and ("eroc" in combined and "215" in combined):
                plan["header"]["left"], plan["header"]["right"] = "EROC vs", "SID 215"
                plan["header"]["pill"] = "SO SÁNH"
                plan["base_name"] = "So_sanh_Eroc_vs_SID_215"
            elif "so sánh" in combined:
                plan["header"]["pill"] = "SO SÁNH"
            elif "sid 215" in combined:
                plan["header"]["left"], plan["header"]["right"] = "SID", "215"
                plan["base_name"] = "SID_215"
            elif "eroc" in combined:
                plan["header"]["left"], plan["header"]["right"] = "EROC", "MINI"
                plan["base_name"] = "Eroc_Mini"
            elif "soditech" in combined or "p6w" in combined:
                plan["header"]["left"], plan["header"]["right"] = "SODITECH", "P6W"
                plan["base_name"] = "Soditech_P6W"
            elif "f30" in combined:
                plan["header"]["left"], plan["header"]["right"] = "LOA", "F30"
                plan["base_name"] = "F30"

        # Ghép đa clip thông minh theo phong cách (hỗ trợ 2..N clip trong cùng 1 folder)
        if len(clips) > 1:
            plan["sequence"] = self._smart_folder_sequence(clips)

        used = set()
        cards = []
        name = f"{plan['header']['left']} {plan['header']['right']}".strip()
        for c in clips:
            segs = c["segments"]
            for k, s in enumerate(segs):
                txt = s["text"].lower()
                # Nhận diện đoạn test âm thanh / tiếng động cơ
                if re.search(r"nghe này|nghe thử|nghe tiếng|tiếng máy|tiếng động cơ|test tiếng", txt):
                    d_start = max(s["s"], s["e"] - 0.5)
                    d_end = min(c["info"]["dur"], (segs[k + 1]["s"] if k + 1 < len(segs) else s["e"] + 2.5))
                    if d_end - d_start < 1.2:
                        d_end = min(c["info"]["dur"], d_start + 2.2)
                    if not any(abs(dm["start"] - d_start) < 3.0 and dm["clip"] == c["id"] for dm in plan["sound_demos"]):
                        plan["sound_demos"].append({"clip": c["id"], "start": d_start, "end": d_end, "label": "TEST ÂM THANH THỰC TẾ"})
                        plan["keep"].append((c["id"], d_start, d_end))
                for pat, title, sub, icon, acc in KEYWORD_CARDS:
                    if title in used or not re.search(pat, txt):
                        continue
                    end = segs[k + 1]["e"] if k + 1 < len(segs) else s["e"]
                    cards.append({"clip": c["id"], "start": s["s"], "end": min(max(end, s["s"] + 3.5), s["s"] + 9),
                                  "title": title, "sub": sub, "icon": icon, "accent": acc, "chips": []})
                    used.add(title)
                    break
                m = PRICE_RE.search(txt)
                if m and plan.get("price") is None:
                    num, unit = m.group(1), m.group(2).lower()
                    val = f"{num}K" if unit in ("k", "nghìn", "ngàn") else f"{num} TRIỆU"
                    plan["price"] = {"clip": c["id"], "start": s["s"], "end": min(s["e"] + 2.5, s["s"] + 6),
                                     "label": "GIÁ CHỈ KHOẢNG", "value": val, "stamp": "ĐÁNG MUA"}
        cards.sort(key=lambda d: (d["clip"], d["start"]))
        plan["cards"] = cards[:self._style_profile()["max_cards"]]
        if not plan["header"]["subtitle"]:
            feats = [d["title"].title() for d in cards[:3]]
            plan["header"]["subtitle"] = "  •  ".join(feats)[:56] if feats else "Trải nghiệm thực tế"
        if plan["intro"] is None and clips[0]["segments"]:
            s0 = clips[0]["segments"][min(2, len(clips[0]["segments"]) - 1)]
            plan["intro"] = {"clip": 0, "start": s0["s"], "end": s0["s"] + 5.0, "label": "SẢN PHẨM", "name": name}
        if plan["summary"] is None and len(cards) >= 3:
            for c in clips:
                for s in c["segments"]:
                    if re.search(r"tổng kết|chốt lại|tóm lại|kết luận", s["text"].lower()):
                        plan["summary"] = {"clip": c["id"], "start": s["s"], "end": s["s"] + 12,
                                           "title": "TỔNG KẾT",
                                           "items": [{"text": d["title"].capitalize()[:30], "at": s["s"] + 1 + 2.5 * i}
                                                     for i, d in enumerate(cards[:4])]}
                        break
                if plan["summary"]:
                    break
        if not plan["seo"]:
            plan["seo"] = {
                "titles": [f"Review {name} có đáng tiền không?", f"{name}: Trải nghiệm thực tế sau khi dùng",
                           f"Sự thật về {name} trước khi xuống tiền!"],
                "captions": [f"Review chi tiết {name} sau thời gian sử dụng thực tế. Xem hết video để biết có nên mua không nhé! 👇"],
                "hashtags": ["#review", "#reviewcongnghe", "#congnghe", "#xuhuong", "#fyp", "#gocreview"],
                "hidden_keywords": f"review {name.lower()} đánh giá chi tiết có nên mua",
                "cover_text": [name, "CÓ ĐÁNG MUA?"],
            }

    # ------------------------------------------------------------------ EDL
    def _build_edl(self, clips, plan):
        F = self.F
        prof = self._style_profile()
        pad_a = float(prof.get("silence_pad", self.settings.get("silence_pad", 0.12)))
        pad_b = max(0.06, pad_a - 0.02)
        for c in clips:
            dur = c["info"]["dur"]
            cut = []
            if self.settings.get("cut_silence", True):
                if c["has_speech"]:
                    for s0, s1, d in c["silences"]:
                        a, b = max(0.0, s0 + pad_a), s1 - pad_b
                        if s0 <= 0.05:
                            a = 0.0
                        if s1 >= dur - 0.05:
                            b = dur
                        if b - a >= 0.15:
                            cut.append([a, b])
                for cid, a, b in plan["remove"]:
                    if cid == c["id"]:
                        cut.append([a, b])
            holes = [[a, b] for cid, a, b in plan["keep"] if cid == c["id"]]
            cut = _merge(_subtract(_merge(cut), holes))
            keeps = _subtract([[0.0, dur]], cut)
            c["keeps"] = [(a, b) for a, b in keeps if b - a >= 0.15] or [(0.0, dur)]

        segs = []
        if self.settings.get("create_hook", True):
            for cid, a, b in plan["hook"]["shots"]:
                fa, fb = int(round(a * F)), int(round(b * F))
                if fb - fa >= F // 2:
                    segs.append({"clip": cid, "fa": fa, "fb": fb, "role": "hook"})
        for cid, pa, pb in plan["sequence"]:
            for a, b in clips[cid]["keeps"]:
                a2, b2 = max(a, pa), min(b, pb)
                if b2 - a2 >= 0.12:
                    fa, fb = int(round(a2 * F)), int(round(b2 * F))
                    if fb - fa >= 3:
                        segs.append({"clip": cid, "fa": fa, "fb": fb, "role": "main"})
        if not any(s["role"] == "main" for s in segs):
            raise RuntimeError("Không còn đoạn video nào sau khi cắt — hãy tắt 'Cắt khoảng lặng' và thử lại.")
        acc = 0
        for s in segs:
            s["o"] = acc
            acc += s["fb"] - s["fa"]
        self.segs = segs
        self.TOTAL = acc / F
        self.HOOK_LEN = sum(s["fb"] - s["fa"] for s in segs if s["role"] == "hook") / F

        # thời điểm chớp trắng / punch-in (theo phong cách: Vlog/Storytelling cắt mượt, Review/Affiliate chớp năng động)
        self.flash_times = []
        if self.HOOK_LEN > 0 and prof.get("flash_on_cut", True):
            self.flash_times.append(self.HOOK_LEN)
        prev = None
        for s in segs:
            if s["role"] == "main":
                if prev is not None and prev["clip"] != s["clip"] and prof.get("flash_on_cut", True):
                    self.flash_times.append(s["o"] / F)
                prev = s
        hook_shots = [s for s in segs if s["role"] == "hook"]
        if len(hook_shots) > 1 and prof.get("flash_on_cut", True):
            self.hook_cut_times = [s["o"] / F for s in hook_shots[1:]]
        else:
            self.hook_cut_times = []

        # zoom luân phiên theo nhịp của từng phong cách
        zoom_alt = float(prof.get("zoom_alt", 1.07))
        zoom_cad = float(prof.get("zoom_cadence", 2.2))
        toggle, last = 0, 0.0
        for s in segs:
            if s["role"] == "main":
                t = s["o"] / F
                if t - last >= zoom_cad:
                    toggle ^= 1
                    last = t
                s["zoom"] = ([1.00, zoom_alt][toggle], last)
        # vùng zoom nhấn mạnh (demo âm thanh)
        self.zones = []
        for d in plan["sound_demos"]:
            self.zones.append((self.nt(d["clip"], d["start"]), self.nt(d["clip"], d["end"]), 1.14))

    def nt(self, cid, t):
        """Thời gian nguồn (clip, giây) -> thời gian trên video thành phẩm."""
        F = self.F
        best, bd = None, 1e18
        for s in self.segs:
            if s["role"] != "main" or s["clip"] != cid:
                continue
            a, b = s["fa"] / F, s["fb"] / F
            if a <= t <= b:
                return s["o"] / F + (t - a)
            if t < a:
                d, v = a - t, s["o"] / F
            else:
                d, v = t - b, (s["o"] + s["fb"] - s["fa"]) / F
            if d < bd:
                bd, best = d, v
        return self.TOTAL if best is None else best

    # ------------------------------------------------------------------ graphics
    def _build_graphics(self, clips, plan):
        A = AssBuilder()
        T, H0 = self.TOTAL, self.HOOK_LEN
        nt = self.nt
        g0 = H0 + 0.1   # đồ họa nội dung chỉ xuất hiện sau hook

        def span(d, max_len=None):
            a, b = nt(d["clip"], d["start"]), nt(d["clip"], d["end"])
            a = max(a, g0)
            if max_len:
                b = min(b, a + max_len)
            return a, b

        # thanh tiến trình mỏng gọn ở sát mép trên (không cắt ngang khung hình video)
        A.ev(0, T, f"{{\\an7\\pos(0,0)\\bord0\\shad0\\1c&HFFFFFF&\\1a&HC0&\\p1}}{_rr(W, 8, 0)}", 5)
        A.ev(0, T, f"{{\\an7\\pos(0,0)\\bord0\\shad0\\1c{RED}\\fscx0\\t(0,{int(T * 1000)},\\fscx100)\\p1}}"
                   f"{_rr(W, 8, 0)}", 6)

        # ---- HOOK
        hk = plan["hook"]
        if H0 > 0:
            top, main, badge = hk["title_top"], hk["title_main"], hk["badge"]
            fs_t = _fit(top, 100, 980)
            fs_m = _fit(main, 136, 980)
            A.ev(0.05, H0, f"{{\\an5\\pos(540,245)\\fnSegoe UI Black\\fs{fs_t}\\1c{WHITE}\\3c&H000000&\\bord4\\shad3\\4c&H000000&\\4a&H60&"
                           f"\\fscx60\\fscy60\\alpha&HFF&\\t(0,180,\\fscx106\\fscy106\\alpha&H00&)\\t(180,280,\\fscx100\\fscy100)}}{top}", 6)
            A.ev(0.35, H0, f"{{\\an5\\pos(540,340)\\fnSegoe UI Black\\fs{fs_m}\\1c{YEL}\\3c&H000000&\\bord5\\shad4\\4c&H000000&\\4a&H50&"
                           f"\\fscx40\\fscy40\\alpha&HFF&\\t(0,200,\\fscx112\\fscy112\\alpha&H00&)\\t(200,320,\\fscx100\\fscy100)"
                           f"\\t(1200,1350,\\fscx106\\fscy106)\\t(1350,1500,\\fscx100\\fscy100)}}{main}", 6)
            bfs = _fit(badge, 46, MAX_IN - 48)
            A.box(0.5, H0, CX0, CY0, _tw(badge, bfs) + 48, 66, 33, RED)
            A.text(0.5, H0, CX0 + 24, CY0 + 33, badge, bfs, an=4)
            A.sfx += [(0.0, "whoosh", 0.35), (0.35, "boom", 0.45), (max(0.0, H0 - 0.22), "whoosh", 0.45), (H0, "boom", 0.35)]
            for t in self.hook_cut_times:
                A.sfx.append((max(0.0, t - 0.15), "whoosh", 0.35))

        # ---- HEADER cố định (nằm trực tiếp trong khung hình video)
        hd = plan["header"]
        name_plain = f"{hd['left']} {hd['right']}".strip()
        fs_h = _fit(name_plain, 96, 980)
        name_ass = f"{hd['left']} {{\\1c{RED}}}{hd['right']}" if hd["right"] else hd["left"]
        A.ev(H0, T, f"{{\\an5\\move(540,300,540,272,0,300)\\fad(200,300)\\fnSegoe UI Black\\fs{fs_h}\\1c{WHITE}"
                    f"\\3c&H000000&\\bord4\\shad3\\4a&H50&}}{name_ass}", 6)
        if hd["subtitle"]:
            fs_s = _fit(hd["subtitle"], 40, 980, black=False)
            A.ev(H0 + 0.15, T, f"{{\\an5\\move(540,372,540,350,0,300)\\fad(200,300)\\fnSegoe UI\\b1\\fs{fs_s}\\1c{WHITE}"
                               f"\\3c&H000000&\\bord2.5\\shad2\\4a&H60&}}{hd['subtitle']}", 6)
        pill = hd["pill"]
        if pill and pill != "KHÔNG HIỆN":
            pw = _tw(pill, 34) + 44
            A.ev(H0, T, f"{{\\an7\\pos({540 - pw / 2:.0f},180)\\fad(200,300)\\bord0\\shad0\\1c{RED}\\p1}}{_rr(pw, 44, 22)}", 6)
            A.ev(H0, T, f"{{\\an5\\pos(540,202)\\fad(200,300)\\fnSegoe UI Black\\fs34\\1c{WHITE}\\bord0\\shad0\\fsp3}}{pill}", 7)

        # ---- CTA (xác định trước để chặn đồ họa khác)
        cta = plan["cta"]
        if cta["start"] is not None:
            cta_t = nt(cta["clip"], cta["start"])
        else:
            cta_t = T - min(7.0, max(3.0, T * 0.06))
        cta_t = min(max(cta_t, g0 + 1.0), T - 2.0)

        # ---- vùng chiếm chỗ
        top_busy = []      # vùng thẻ trên-trái
        bottom_busy = []   # hàng chip / lower third

        def free(a, b, busy):
            for x, y in busy:
                if a < y and b > x:
                    if a >= x:
                        a = y + 0.05
                    else:
                        b = min(b, x - 0.05)
            return a, b

        # TỔNG KẾT (ưu tiên vùng trên)
        sm = plan["summary"]
        if sm:
            a, b = span(sm)
            b = min(b, cta_t - 0.05)
            if b - a >= 2.0:
                items = sm["items"]
                bw = min(MAX_IN, max(560, max(_tw(it["text"], 54, False) for it in items) + 150,
                                     _tw(sm["title"], 66) + 90))
                ifs = min(54, min(_fit(it["text"], 54, bw - 130, black=False) for it in items))
                bh = 110 + 84 * len(items)
                A.box(a, b, CX0, CY0, bw, bh, 26, DARK, "30")
                A.box(a, b, CX0, CY0, 12, bh, 6, GREEN, layer=3)
                A.text(a, b, CX0 + 36, CY0 + 56, sm["title"], _fit(sm["title"], 66, bw - 60), WHITE, an=4)
                A.sfx.append((a, "whoosh", 0.25))
                for k, it in enumerate(items):
                    t1 = min(max(nt(sm["clip"], it["at"]), a + 0.3), b - 0.4)
                    y = CY0 + 112 + 84 * k
                    A.ev(t1, b, f"{{\\an7{A.anim(CX0 + 36, y + 10, -30, 0)}\\bord0\\shad0\\1c{GREEN}\\fscx110\\fscy110\\p1}}{ICONS['check']}", 4)
                    A.text(t1, b, CX0 + 104, y + 34, it["text"], ifs, WHITE, black=False, an=4, mv=(-30, 0))
                    A.sfx.append((t1, "tick", 0.35))
                top_busy.append((a, b))
                bottom_busy.append((a, b))   # bảng cao -> không đặt chip

        # LOWER THIRD giới thiệu
        it = plan["intro"]
        if it:
            a, b = span(it, 9.0)
            b = min(b, cta_t - 0.05)
            a, b = free(a, b, bottom_busy)
            if b - a >= 1.2:
                lfs = _fit(it["name"], 84, MAX_IN - 70)
                lw = max(_tw(it["name"], lfs), _tw(it["label"], 38)) + 70
                A.box(a, b, CX0, BY - 90, lw, 170, 26, DARK, "30")
                A.box(a, b, CX0, BY - 90, 12, 170, 6, RED, layer=3)
                A.text(a, b, CX0 + 36, BY - 50, it["label"], 38, RED, an=4)
                A.text(a, b, CX0 + 36, BY + 20, it["name"], lfs, WHITE, an=4)
                A.sfx.append((a, "whoosh", 0.3))
                bottom_busy.append((a, b))

        # SOUND DEMO (sóng âm)
        random.seed(11)
        for d in plan["sound_demos"]:
            a, b = span(d, 12.0)
            b = min(b, cta_t - 0.05)
            if b - a < 0.6:
                continue
            for i in range(9):
                x = W - 60 - (8 - i) * 22
                tags, tt = "", 0
                while tt < (b - a) * 1000:
                    tags += f"\\t({tt},{tt + 110},\\fscy{random.randint(25, 100)})"
                    tt += 110
                A.ev(a, b, f"{{\\an2\\pos({x},540)\\fad(150,150)\\bord0\\shad0\\1c{CYAN}{tags}\\p1}}{_rr(12, 90, 6)}", 4)
            if d["label"]:
                aa, bb = free(a, b, bottom_busy)
                if bb - aa >= 0.8 and A.chip(aa, bb, d["label"], CX0, BY, c=RED):
                    bottom_busy.append((aa, bb))

        # CARDS
        cards = sorted(plan["cards"], key=lambda d: nt(d["clip"], d["start"]))
        spans = [span(d) for d in cards]
        for k, d in enumerate(cards):
            a, b = spans[k]
            if k + 1 < len(cards):
                b = min(b, spans[k + 1][0] - 0.05)
            b = min(b, cta_t - 0.05)
            a, b = free(a, b, top_busy)
            if b - a < 1.0:
                continue
            acc = ACCENTS.get(d["accent"], RED)
            A.card(a, b, d["title"], d["sub"] or None, accent=acc, icon=d["icon"])
            top_busy.append((a, b))
            x = CX0
            for ch in d["chips"]:
                ca = min(max(nt(d["clip"], ch["at"]), a + 0.2), b - 0.5)
                ca2, cb2 = free(ca, b, bottom_busy)
                if cb2 - ca2 < 0.5:
                    continue
                w = A.chip(ca2, cb2, ch["label"], x, BY, c=ACCENTS.get(ch["accent"], GREEN if acc == GREEN else RED))
                if w:
                    x += w + 16
            if d["chips"]:
                bottom_busy.append((a, b))

        # GIÁ (nổ giá giữa khung)
        pr = plan["price"]
        if pr:
            a, b = span(pr, 7.0)
            b = min(b, cta_t - 0.05)
            if b - a >= 1.5:
                pcx, pcy = W // 2, 880
                A.ev(a, b, f"{{\\an5\\pos({pcx},{pcy - 150})\\fad(120,200)\\fnSegoe UI Black\\fs{_fit(pr['label'], 52, 900)}"
                           f"\\1c{WHITE}\\bord0\\shad3\\4a&H40&\\fsp6}}{pr['label']}", 6)
                A.ev(a, b, f"{{\\an5\\pos({pcx},{pcy})\\fad(80,200)\\fnSegoe UI Black\\fs{_fit(pr['value'], 260, 900)}"
                           f"\\1c{YEL}\\3c{DARK}\\bord8\\shad6\\4a&H40&\\fscx30\\fscy30\\t(0,180,\\fscx115\\fscy115)"
                           f"\\t(180,300,\\fscx100\\fscy100)}}{pr['value']}", 6)
                A.sfx.append((a, "ding", 0.35))
                if pr["stamp"] and b - a > 2.2:
                    a3 = a + min(1.5, (b - a) / 2)
                    sfs = _fit(pr["stamp"], 60, 800)
                    sw_ = _tw(pr["stamp"], sfs) + 70
                    A.ev(a3, b, f"{{\\an5\\pos({pcx},{pcy + 175})\\frz-4\\bord0\\shad0\\1c{GREEN}\\fscx160\\fscy160\\alpha&HFF&"
                                f"\\t(0,160,\\fscx100\\fscy100\\alpha&H00&)\\p1}}{_rr(sw_, 92, 46)}", 6)
                    A.ev(a3, b, f"{{\\an5\\pos({pcx},{pcy + 175})\\frz-4\\fnSegoe UI Black\\fs{sfs}\\1c{WHITE}\\bord0\\shad0"
                                f"\\fscx160\\fscy160\\alpha&HFF&\\t(0,160,\\fscx100\\fscy100\\alpha&H00&)}}{pr['stamp']}", 7)
                    A.sfx.append((a3, "boom", 0.3))

        # CTA
        a, b = cta_t, T
        pcx, pcy = W // 2, 860
        lbl = cta["label"]
        lfs = _fit(lbl, 64, 900)
        bw = _tw(lbl, lfs) + 90
        A.ev(a, b, f"{{\\an5\\pos({pcx},{pcy + 40})\\fad(150,0)\\bord0\\shad4\\4a&H60&\\1c{RED}\\fscx40\\fscy40"
                   f"\\t(0,200,\\fscx106\\fscy106)\\t(200,320,\\fscx100\\fscy100)\\p1}}{_rr(bw, 116, 58)}", 6)
        A.ev(a, b, f"{{\\an5\\pos({pcx},{pcy + 40})\\fad(150,0)\\fnSegoe UI Black\\fs{lfs}\\1c{WHITE}\\bord0\\shad0"
                   f"\\fscx40\\fscy40\\t(0,200,\\fscx106\\fscy106)\\t(200,320,\\fscx100\\fscy100)}}{lbl}", 7)
        A.sfx.append((a, "boom", 0.35))
        pulse, tt = "", 400
        while tt < (b - a) * 1000:
            pulse += f"\\t({tt},{tt + 150},\\fscx125\\fscy125)\\t({tt + 150},{tt + 400},\\fscx100\\fscy100)"
            tt += 700
        A.ev(a + 0.2, b, f"{{\\an5\\pos({pcx},{pcy - 120})\\fad(150,0)\\bord0\\shad4\\4a&H60&\\1c{RED}\\fscx130\\fscy130"
                         f"{pulse}\\p1}}{HEART}", 6)
        if cta["sub"] and b - a > 2.0:
            sfs = _fit(cta["sub"], 50, 960, black=False)
            A.ev(a + 1.0, b, f"{{\\an5{A.anim(pcx, pcy + 160, 0, 30)}\\fnSegoe UI\\b1\\fs{sfs}\\1c{WHITE}\\bord0\\shad3"
                             f"\\4a&H50&}}{cta['sub']}", 6)
            A.sfx.append((a + 1.0, "pop", 0.25))

        # chuyển clip
        for t in self.flash_times[1:]:
            A.sfx.append((max(0.0, t - 0.2), "whoosh", 0.4))

        # PHỤ ĐỀ
        if self.settings.get("generate_subtitles", True):
            self._build_captions(A, clips, plan)
        return A

    def _build_edl_from_script_shots(self, clips, raw_plan, voice_sents, total_dur):
        """Build exact frame-accurate EDL aligned 1-to-1 with Gemini Vision's timeline_shots & AI voiceover."""
        F = self.F
        prof = self._style_profile()
        nclips = len(clips)
        target_frames = max(F, int(round(total_dur * F)))

        shots = []
        if isinstance(raw_plan, dict) and isinstance(raw_plan.get("timeline_shots"), list):
            for sh in raw_plan["timeline_shots"]:
                if not isinstance(sh, dict):
                    continue
                cid = _i(sh.get("clip_id"))
                os_t = _f(sh.get("out_start"))
                oe_t = _f(sh.get("out_end"))
                if cid is not None and 0 <= cid < nclips and os_t is not None and oe_t is not None and oe_t > os_t + 0.15:
                    shots.append((cid, max(0.0, os_t), min(total_dur, oe_t), str(sh.get("reason", ""))))

        # Fallback if Gemini didn't return timeline_shots: distribute clips across sentences in clip_order
        if not shots:
            order = []
            if isinstance(raw_plan, dict):
                order = [int(x) for x in (raw_plan.get("clip_order") or []) if isinstance(x, (int, float)) and 0 <= int(x) < nclips]
            for c in clips:
                if c["id"] not in order:
                    order.append(c["id"])
            if voice_sents and len(voice_sents) >= 1:
                for i, s in enumerate(voice_sents):
                    cid = order[i % len(order)]
                    os_t = float(s["s"]) if i > 0 else 0.0
                    oe_t = float(voice_sents[i + 1]["s"]) if i + 1 < len(voice_sents) else total_dur
                    shots.append((cid, os_t, max(os_t + 0.3, oe_t), s.get("text", "")[:30]))
            else:
                slot = total_dur / max(1, len(order))
                for i, cid in enumerate(order):
                    shots.append((cid, i * slot, (i + 1) * slot, ""))

        # Ensure contiguous coverage from 0.0 to total_dur
        shots.sort(key=lambda x: x[1])
        clean_shots = []
        cursor = 0.0
        for i, (cid, os_t, oe_t, reason) in enumerate(shots):
            s_t = cursor
            e_t = total_dur if i == len(shots) - 1 else max(s_t + 0.25, min(total_dur, oe_t))
            if e_t > s_t + 0.1:
                clean_shots.append((cid, s_t, e_t, reason))
                cursor = e_t
        if cursor < total_dur - 0.1 and clean_shots:
            lc, ls, _, lr = clean_shots[-1]
            clean_shots[-1] = (lc, ls, total_dur, lr)

        # Log the exact visual-to-script timeline so user sees exact order!
        log_parts = [f"[{s_t:.1f}s-{e_t:.1f}s] {clips[cid]['name']}" + (f" ({r})" if r else "") for cid, s_t, e_t, r in clean_shots]
        self._log("🎬 Thứ tự cảnh ghép theo lời thoại: " + " ➔ ".join(log_parts))

        # Convert shots into frame segments (smoothly looping clip if shot > clip duration)
        segs = []
        acc_f = 0
        for idx_sh, (cid, s_t, e_t, _) in enumerate(clean_shots):
            c = clips[cid]
            clip_f = max(F // 2, int(round(c["info"]["dur"] * F)))
            want_f = (target_frames - acc_f) if idx_sh == len(clean_shots) - 1 else max(6, int(round((e_t - s_t) * F)))
            rem = want_f
            # Start from 0 or slight trim if clip is much longer than needed
            base_fa = 0
            if clip_f > want_f + F:
                bw_a, _ = c.get("best_window", (0.0, c["info"]["dur"]))
                base_fa = min(max(0, int(round(bw_a * F))), max(0, clip_f - want_f))
            loop_i = 0
            while rem > 0:
                fa = base_fa if loop_i == 0 else 0
                avail = max(1, clip_f - fa)
                take = min(rem, avail)
                segs.append({"clip": cid, "fa": fa, "fb": fa + take, "o": acc_f, "role": "main"})
                acc_f += take
                rem -= take
                loop_i += 1

        self.segs = segs
        self.TOTAL = acc_f / F
        # Hook title overlay shows cleanly at top for first 2.2s without duplicating video clips!
        self.HOOK_LEN = min(2.2, self.TOTAL * 0.30) if self.settings.get("create_hook", True) else 0.0

        self.flash_times = []
        self.hook_cut_times = []
        prev = None
        for s in segs:
            if prev is not None and prev["clip"] != s["clip"] and prof.get("flash_on_cut", True):
                self.flash_times.append(s["o"] / F)
            prev = s

        zoom_alt = float(prof.get("zoom_alt", 1.07))
        zoom_cad = float(prof.get("zoom_cadence", 2.2))
        toggle, last = 0, 0.0
        for s in segs:
            t = s["o"] / F
            if t - last >= zoom_cad:
                toggle ^= 1
                last = t
            s["zoom"] = ([1.00, zoom_alt][toggle], last)
        self.zones = []

    def _fit_edl_to_duration(self, target_dur):
        """Trim or loop main EDL segments so video length matches AI voiceover duration cleanly."""
        if not self.segs or target_dur <= 1.0:
            return
        F = self.F
        target_frames = max(F, int(round(target_dur * F)))
        cur_frames = sum(s["fb"] - s["fa"] for s in self.segs)

        if cur_frames > target_frames:
            new_segs = []
            acc = 0
            for s in self.segs:
                ln = s["fb"] - s["fa"]
                if acc >= target_frames:
                    break
                if acc + ln <= target_frames:
                    ns = dict(s)
                    ns["o"] = acc
                    new_segs.append(ns)
                    acc += ln
                else:
                    take = target_frames - acc
                    if take >= 3:
                        ns = dict(s)
                        ns["fb"] = ns["fa"] + take
                        ns["o"] = acc
                        new_segs.append(ns)
                        acc += take
                    break
            self.segs = new_segs
        elif cur_frames < target_frames:
            pool = [s for s in self.segs if s.get("role") == "main"] or list(self.segs)
            new_segs = [dict(s) for s in self.segs]
            acc = cur_frames
            idx = 0
            while acc < target_frames and pool:
                src = pool[idx % len(pool)]
                ln = src["fb"] - src["fa"]
                need = target_frames - acc
                take = min(ln, need)
                if take < 3:
                    break
                ns = dict(src)
                ns["role"] = "main"
                ns["fb"] = ns["fa"] + take
                ns["o"] = acc
                new_segs.append(ns)
                acc += take
                idx += 1
            self.segs = new_segs

        # Recalculate exact offsets & total duration
        off = 0
        for s in self.segs:
            s["o"] = off
            off += s["fb"] - s["fa"]
        self.TOTAL = off / F

    def _build_captions(self, A, clips, plan):
        nt = self.nt
        H0 = self.HOOK_LEN
        timed = []

        # Nếu đang bật Giọng AI đọc lời thoại người dùng -> dùng phụ đề đồng bộ trực tiếp theo giọng AI
        if getattr(self, "_ai_voice_subs", None):
            hl_set = {str(k).lower() for k in (plan.get("highlights") or [])}
            for sc in self._ai_voice_subs:
                toks = []
                for w in str(sc.get("text", "")).split():
                    low = w.lower().strip(".,!?")
                    if re.search(r"\d", w) or low in hl_set or PRICE_RE.search(low):
                        toks.append(f"*{w}*")
                    else:
                        toks.append(w)
                if toks:
                    timed.append([float(sc["s"]), float(sc["e"]), " ".join(toks)])
        else:
            # hook
            if H0 > 0:
                hc = plan["hook"]["caption"]
                if hc:
                    chunks = [c.strip() for c in hc.split("|") if c.strip()]
                else:
                    chunks = []
                    for cid, a, b in plan["hook"]["shots"]:
                        chunks += [ch for _, _, ch in self._word_chunks(clips[cid], a, b, plan["highlights"])]
                if chunks:
                    L = sum(len(c.replace("*", "")) + 4 for c in chunks)
                    t = 0.05
                    for c in chunks:
                        d = (H0 - 0.12) * (len(c.replace("*", "")) + 4) / L
                        timed.append([t, t + d, c])
                        t += d

            if plan["captions"]:
                for cp in plan["captions"]:
                    a, b = nt(cp["clip"], cp["start"]), nt(cp["clip"], cp["end"])
                    a = max(a, H0)
                    if b - a < 0.2:
                        continue
                    chunks = [c.strip() for c in cp["text"].split("|") if c.strip()]
                    if not chunks:
                        continue
                    L = sum(len(c.replace("*", "")) + 4 for c in chunks)
                    t = a
                    for c in chunks:
                        d = (b - a) * (len(c.replace("*", "")) + 4) / L
                        timed.append([t, t + d, c])
                        t += d
            else:
                for c in clips:
                    for s, e, ch in self._word_chunks(c, 0.0, c["info"]["dur"], plan["highlights"]):
                        a, b = nt(c["id"], s), nt(c["id"], e)
                        a = max(a, H0)
                        if b - a >= 0.2:
                            timed.append([a, b, ch])

        timed.sort()
        clean = []
        for t in timed:   # bỏ chồng lấn
            if clean and t[0] < clean[-1][1]:
                clean[-1][1] = t[0]
                if clean[-1][1] - clean[-1][0] < 0.15:
                    clean.pop()
            clean.append(t)
        for i in range(len(clean) - 1):
            if 0 < clean[i + 1][0] - clean[i][1] < 0.35:
                clean[i][1] = clean[i + 1][0]
        sub_style = str(self.settings.get("subtitle_style", "tiktok_yellow")).lower()
        hl_color = CYAN if sub_style == "modern_glow" else (WHITE if sub_style == "minimal_vlog" else YEL)
        for t0, t1, s in clean:
            if t1 - t0 < 0.12:
                continue
            plain = s.replace("*", "")
            base_fs = 72 if sub_style == "minimal_vlog" else 86
            width = _tw(plain, base_fs, black=(sub_style != "minimal_vlog")) + 16
            fs = base_fs if width <= 940 else max(38, int(base_fs * 940 / width))
            out, on = "", False
            for part in s.split("*"):
                out += part
                on = not on
                out += f"{{\\1c{hl_color}}}" if on else f"{{\\1c{WHITE}}}"
            if sub_style == "minimal_vlog":
                tag = f"{{\\an5\\pos(540,{CAP_Y})\\fnSegoe UI\\b1\\bord3\\shad2\\fs{fs}\\fad(80,80)}}"
            else:
                tag = f"{{\\an5\\pos(540,{CAP_Y})\\fs{fs}\\fscx82\\fscy82\\t(0,90,\\fscx106\\fscy106)\\t(90,170,\\fscx100\\fscy100)}}"
            A.ev(t0, t1, tag + out, 8, "Cap")

    def _word_chunks(self, clip, a, b, highlights):
        """Gom từ Whisper thành cụm 4-7 từ, tô vàng số liệu / giá / từ khóa."""
        words = []
        for s in clip["segments"]:
            for w in s.get("words") or []:
                if w["e"] > a and w["s"] < b and w["w"].strip():
                    words.append(w)
        hl = set(highlights or [])
        out, cur = [], []

        def flush():
            if not cur:
                return
            toks = []
            for w in cur:
                t = _clean(w["w"])
                low = t.lower().strip(".,!?")
                if re.search(r"\d", t) or low in hl or PRICE_RE.search(low):
                    t = f"*{t}*"
                toks.append(t)
            txt = " ".join(toks).replace("* *", " ")
            out.append((cur[0]["s"], cur[-1]["e"], txt))

        for w in words:
            if cur:
                gap = w["s"] - cur[-1]["e"]
                length = len(" ".join(_clean(x["w"]) for x in cur))
                if gap > 0.45 or len(cur) >= 7 or length >= 30 or cur[-1]["w"].strip()[-1:] in ".?!,":
                    flush()
                    cur = []
            cur.append(w)
        flush()
        return out

    # ------------------------------------------------------------------ audio
    def _build_audio(self, clips, sfx, out_wav):
        enhance = bool(self.settings.get("voice_enhancement", True))
        spf = self.SPF
        total_samples = sum((s["fb"] - s["fa"]) * spf for s in self.segs)

        if getattr(self, "_ai_voice_wav", None) and os.path.exists(self._ai_voice_wav):
            self._log("🎙️ Đang ghép giọng đọc AI (-14 LUFS) thay cho giọng gốc video...")
            ai_clean = out_wav.replace(".wav", "_aiclean.wav")
            chain = "highpass=f=85,equalizer=f=3200:t=q:w=1.2:g=2.2,acompressor=threshold=-18dB:ratio=3:attack=5:release=60:makeup=2,loudnorm=I=-14:TP=-1.5:LRA=9"
            res = subprocess.run(
                [self.ffmpeg, "-v", "error", "-y", "-i", self._ai_voice_wav, "-af", chain, "-ar", str(SR), "-ac", "2", ai_clean],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=_NO_WINDOW
            )
            src_ai = ai_clean if res.returncode == 0 and os.path.exists(ai_clean) else self._ai_voice_wav
            with wave.open(src_ai, "rb") as wf:
                av = np.frombuffer(wf.readframes(wf.getnframes()), np.int16).reshape(-1, 2).astype(np.float32) / 32768.0
            mix = np.zeros((total_samples, 2), dtype=np.float32)
            copy_n = min(len(av), total_samples)
            mix[:copy_n] = av[:copy_n]
        else:
            if enhance:
                self._log("🎧 Xử lý giọng nói studio (lọc ồn, EQ, nén, -14 LUFS)...")
                chain = ("highpass=f=80,afftdn=nf=-28,equalizer=f=3500:t=q:w=1.2:g=2.5,"
                         "acompressor=threshold=-22dB:ratio=3:attack=5:release=120:makeup=2,loudnorm=I=-14:TP=-1.5:LRA=9")
            else:
                self._log("🎧 Giữ nguyên giọng nói gốc (đã tắt xử lý giọng studio)...")
                chain = None
            voices = {}
            for c in clips:
                if not c["info"]["has_audio"]:
                    voices[c["id"]] = None
                    continue
                if enhance:
                    subprocess.run([self.ffmpeg, "-v", "error", "-y", "-i", c["raw_wav"], "-af", chain,
                                    "-ar", str(SR), "-ac", "2", c["voice_wav"]], check=True, creationflags=_NO_WINDOW)
                    src_wav = c["voice_wav"]
                else:
                    src_wav = c["raw_wav"]
                with wave.open(src_wav) as wf:
                    voices[c["id"]] = np.frombuffer(wf.readframes(wf.getnframes()), np.int16).reshape(-1, 2)

            fade = int(0.006 * SR)
            ramp = np.linspace(0, 1, fade, dtype=np.float32)[:, None]
            parts = []
            for s in self.segs:
                need = (s["fb"] - s["fa"]) * spf
                v = voices.get(s["clip"])
                if v is None:
                    seg = np.zeros((need, 2), np.float32)
                else:
                    seg = v[s["fa"] * spf:s["fb"] * spf].astype(np.float32) / 32768.0
                    if len(seg) < need:
                        seg = np.vstack([seg, np.zeros((need - len(seg), 2), np.float32)])
                seg[:fade] *= ramp
                seg[-fade:] *= ramp[::-1]
                parts.append(seg)
            mix = np.vstack(parts)

        # nhạc nền (tuỳ chọn) có ducking
        bgm = self.settings.get("bgm_path", "")
        if self.settings.get("studio_bgm", False) and bgm and os.path.exists(bgm):
            try:
                r = subprocess.run([self.ffmpeg, "-v", "error", "-i", bgm, "-f", "s16le", "-ac", "2", "-ar", str(SR), "-"],
                                   stdout=subprocess.PIPE, creationflags=_NO_WINDOW)
                m = np.frombuffer(r.stdout, np.int16).reshape(-1, 2).astype(np.float32) / 32768.0
                if len(m) > SR:
                    reps = int(math.ceil(len(mix) / len(m)))
                    m = np.tile(m, (reps, 1))[:len(mix)]
                    win = int(0.1 * SR)
                    nwin = len(mix) // win + 1
                    env = np.zeros(nwin, np.float32)
                    for i in range(nwin):
                        blk = mix[i * win:(i + 1) * win]
                        env[i] = np.sqrt(np.mean(blk ** 2)) if len(blk) else 0
                    duck = np.where(env > 0.02, 0.45, 1.0).astype(np.float32)
                    duck = np.convolve(duck, np.ones(5) / 5, mode="same")
                    g = np.repeat(duck, win)[:len(mix)][:, None]
                    mix = mix + m * g * float(self.settings.get("bgm_volume", 0.14))
                    self._log(f"🎵 Đã trộn nhạc nền: {os.path.basename(bgm)}")
            except Exception as e:
                self._log(f"⚠ Bỏ qua nhạc nền: {e}")

        bank = _sfx_bank()
        if self.settings.get("studio_sfx", True):
            for t, kind, gain in sfx:
                snd = bank.get(kind)
                if snd is None:
                    continue
                i = int(t * SR)
                if 0 <= i < len(mix):
                    n = min(len(snd), len(mix) - i)
                    mix[i:i + n] += (snd[:n] * gain)[:, None]
        mix = np.clip(mix, -0.98, 0.98)
        with wave.open(out_wav, "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes((mix * 32767).astype(np.int16).tobytes())

    # ------------------------------------------------------------------ video
    def _vf(self, c):
        F = self.F
        sw, sh = c["SW"], c["SH"]
        if c["info"]["hdr"]:
            return (f"fps={F},zscale=w={sw}:h={sh}:filter=bilinear:t=linear:npl=100,format=gbrpf32le,"
                    f"zscale=p=bt709,tonemap=tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv,format=bgr24")
        return f"fps={F},scale={sw}:{sh}:flags=bicubic,format=bgr24"

    def _reader(self, c, start_frame, nframes, hw):
        cmd = [self.ffmpeg, "-v", "error", "-nostdin"]
        if hw:
            cmd += ["-hwaccel", "auto"]
        cmd += ["-ss", f"{start_frame / self.F:.4f}", "-i", c["path"], "-an", "-sn", "-frames:v", str(nframes),
                "-vf", self._vf(c), "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
        return subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                bufsize=c["SW"] * c["SH"] * 3 * 2, creationflags=_NO_WINDOW)

    @staticmethod
    def _read(p, buf):
        mv = memoryview(buf)
        n = 0
        while n < len(buf):
            r = p.stdout.readinto(mv[n:])
            if not r:
                return False
            n += r
        return True

    def _prepare_layers(self):
        # Gradient tối nhẹ ở mép trên (Header) và mép dưới (Phụ đề) để chữ nổi bật trên video toàn màn hình
        self.TOP_H = 460
        t_top = np.linspace(0.0, 1.0, self.TOP_H, dtype=np.float32)[:, None]
        # Mượt từ 0.52 ở đỉnh -> 1.0 ở y=460
        g_top = 0.52 + 0.48 * (t_top * t_top * (3.0 - 2.0 * t_top))
        self.TOP_MUL = np.broadcast_to((g_top * 255).astype(np.uint8)[..., None], (self.TOP_H, W, 3)).copy()

        self.BOT_H = 580
        t_bot = np.linspace(0.0, 1.0, self.BOT_H, dtype=np.float32)[:, None]
        # Mượt từ 1.0 ở y=1340 -> 0.58 ở đáy
        g_bot = 1.0 - 0.42 * (t_bot * t_bot * (3.0 - 2.0 * t_bot))
        self.BOT_MUL = np.broadcast_to((g_bot * 255).astype(np.uint8)[..., None], (self.BOT_H, W, 3)).copy()

    def _make_full_frame(self, frame, z, cx, cy):
        """Crop & scale video phủ kín 100% khung hình 1080x1920 (giữ nguyên bố cục, không đóng khung vuông)."""
        sh, sw = frame.shape[:2]
        if sw / sh > ASPECT:
            ch = sh / z
            cw = ch * ASPECT
        else:
            cw = sw / z
            ch = cw / ASPECT
        x0 = min(max(cx * sw - cw / 2, 0), sw - cw)
        y0 = min(max(cy * sh - ch / 2, 0), sh - ch)
        s = W / cw
        if s < 0.98:
            fw, fh = int(math.ceil(sw * s)) + 2, int(math.ceil(sh * s)) + 2
            src = cv2.resize(frame, (fw, fh), interpolation=cv2.INTER_AREA)
            sx, sy = fw / sw, fh / sh
            M = np.float32([[s / sx, 0, -x0 * s], [0, s / sy, -y0 * s]])
        else:
            src = frame
            M = np.float32([[s, 0, -x0 * s], [0, s, -y0 * s]])
        return cv2.warpAffine(src, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)

    def _camera(self, s, c, out_t):
        F = self.F
        portrait = c["info"]["h"] >= c["info"]["w"]
        cx = 0.5
        cy = float(self.settings.get("studio_focus_y", 0.56)) if portrait else 0.5
        if not self.settings.get("dynamic_zoom", True):
            return 1.0, cx, cy
        st = s["o"] / F
        if s["role"] == "hook":
            ln = (s["fb"] - s["fa"]) / F
            z = 1.18 - 0.07 * _smooth((out_t - st) / max(0.1, ln))
            z *= 1 + 0.2 * (1 - _smooth((out_t - st) / 0.35))
            return z, cx, cy
        base, s0 = s.get("zoom", (1.0, 0.0))
        z = base * (1 + 0.035 * min((out_t - s0) / 4.0, 1.0))
        for t0, t1, zz in self.zones:
            w = _smooth((out_t - t0) / 0.5) * _smooth((t1 - out_t) / 0.5)
            if w > 0:
                z = z + (zz - z) * w
        for e in self.flash_times:
            dt = out_t - e
            if 0 <= dt < 0.3:
                z *= 1 + 0.15 * (1 - _smooth(dt / 0.3))
        return z, cx, cy

    def _pick_encoder(self):
        try:
            from .video_engine import VideoEngine
            ve = VideoEngine(self.settings, log_callback=self._log)
            enc = ve._pick_encoder()
            return enc, ve._encoder_args(enc)
        except Exception:
            return "libx264", ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p"]

    def _render(self, clips, mix_wav, work, out_path):
        enc, enc_args = self._pick_encoder()
        try:
            self._render_pass(clips, mix_wav, work, out_path, enc_args)
        except Exception as e:
            if enc == "libx264":
                raise
            self._log(f"⚠ Encoder {enc} lỗi ({e}) → chuyển sang CPU libx264...")
            self._render_pass(clips, mix_wav, work, out_path,
                              ["-c:v", "libx264", "-preset", str(self.settings.get("cpu_preset", "veryfast")),
                               "-crf", str(int(self.settings.get("quality_crf", 18))), "-pix_fmt", "yuv420p"])

    def _render_pass(self, clips, mix_wav, work, out_path, enc_args):
        F = self.F
        self._prepare_layers()
        total_frames = int(round(self.TOTAL * F))
        self._log(f"🎞 Render {W}x{H} {F}fps — {total_frames} khung hình (toàn màn hình 9:16 + đồ họa + phụ đề)...")
        vf = "eq=contrast=1.06:saturation=1.14:gamma=0.98,unsharp=5:5:0.45:5:5:0,ass=graphics.ass:fontsdir=fonts,format=yuv420p"
        cmd = [self.ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
               "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(F), "-i", "-",
               "-i", mix_wav, "-filter:v", vf, "-map", "0:v", "-map", "1:a"] + enc_args + [
               "-r", str(F), "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
               "-c:a", "aac", "-b:a", "192k", "-af", "alimiter=limit=0.95:level=false", "-shortest",
               "-movflags", "+faststart", out_path]
        encp = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE, cwd=work, creationflags=_NO_WINDOW)
        tail = collections.deque(maxlen=30)

        def _drain():
            for line in encp.stderr:
                tail.append(line.decode("utf-8", "replace").rstrip())

        th = threading.Thread(target=_drain, daemon=True)
        th.start()

        canvas = np.empty((H, W, 3), np.uint8)
        white = np.full((H, W, 3), 255, np.uint8)
        written = [0]
        last_t = [time.time()]

        def emit(s, c, frame, src_f):
            oi = s["o"] + (src_f - s["fa"])
            out_t = oi / F
            z, cx, cy = self._camera(s, c, out_t)
            canvas[:] = self._make_full_frame(frame, z, cx, cy)
            canvas[:self.TOP_H] = cv2.multiply(canvas[:self.TOP_H], self.TOP_MUL, scale=1 / 255.0)
            canvas[H - self.BOT_H:] = cv2.multiply(canvas[H - self.BOT_H:], self.BOT_MUL, scale=1 / 255.0)
            img = canvas
            for ft in self.flash_times:
                dt = out_t - ft
                if 0 <= dt < 0.16:
                    a = 0.8 * (1 - dt / 0.16)
                    img = cv2.addWeighted(canvas, 1 - a, white, a, 0)
                    break
            for ft in self.hook_cut_times:
                dt = out_t - ft
                if 0 <= dt < 0.12:
                    a = 0.6 * (1 - dt / 0.12)
                    img = cv2.addWeighted(canvas, 1 - a, white, a, 0)
                    break
            try:
                encp.stdin.write(img.tobytes())
            except (BrokenPipeError, OSError):
                raise RuntimeError("Encoder dừng đột ngột: " + " | ".join(tail))
            written[0] += 1
            now = time.time()
            if now - last_t[0] > 0.5:
                last_t[0] = now
                self._prog(0.55 + 0.44 * written[0] / max(1, total_frames))

        # gom nhóm các đoạn liên tiếp cùng clip để giải mã 1 lần
        groups = []
        for s in self.segs:
            if groups and s["role"] == "main" and groups[-1][-1]["role"] == "main" \
                    and groups[-1][-1]["clip"] == s["clip"] and s["fa"] >= groups[-1][-1]["fb"] \
                    and s["fa"] - groups[-1][-1]["fb"] <= 8 * F:
                groups[-1].append(s)
            else:
                groups.append([s])

        try:
            for g in groups:
                c = next(cc for cc in clips if cc["id"] == g[0]["clip"])
                buf = bytearray(c["SW"] * c["SH"] * 3)
                frame = np.frombuffer(buf, np.uint8).reshape(c["SH"], c["SW"], 3)
                start, end = g[0]["fa"], g[-1]["fb"]
                p = self._reader(c, start, end - start, self.hw_decode)
                ok = self._read(p, buf)
                if not ok and self.hw_decode:
                    p.kill()
                    self.hw_decode = False
                    self._log("ℹ Giải mã phần cứng không tương thích → dùng giải mã CPU.")
                    p = self._reader(c, start, end - start, False)
                    ok = self._read(p, buf)
                have = ok
                si, f = 0, start
                while f < end and si < len(g):
                    if f > start:
                        if have:
                            have = self._read(p, buf)   # hết dữ liệu sớm -> giữ khung cuối để khớp tiếng
                    s = g[si]
                    if s["fa"] <= f < s["fb"]:
                        emit(s, c, frame, f)
                    f += 1
                    while si < len(g) and f >= g[si]["fb"]:
                        si += 1
                p.kill()
        finally:
            try:
                encp.stdin.close()
            except Exception:
                pass
            encp.wait()
            th.join(timeout=5)
        if encp.returncode != 0 or not os.path.exists(out_path) or os.path.getsize(out_path) == 0:
            raise RuntimeError("Lỗi encode video: " + " | ".join(tail))

    # ------------------------------------------------------------------ SEO
    def _export_seo(self, plan, output_dir, base, video_name):
        seo = plan.get("seo") or {}
        name = f"{plan['header']['left']} {plan['header']['right']}".strip()
        titles = [str(t) for t in (seo.get("titles") or [])][:5]
        caps = seo.get("captions") or ([seo["caption"]] if seo.get("caption") else [])
        tags = seo.get("hashtags") or []
        tags = " ".join(tags) if isinstance(tags, list) else str(tags)
        hidden = seo.get("hidden_keywords") or f"review {name.lower()} đánh giá chi tiết"
        cover = seo.get("cover_text") or [plan["hook"]["title_top"], plan["hook"]["title_main"]]
        if isinstance(cover, str):
            cover = [cover]
        cap_md = "\n\n".join(f"### Phương án {i + 1}\n> {str(c).strip()}\n>\n> {tags}" for i, c in enumerate(caps[:3])) \
            or f"> Review chi tiết {name}! 👇\n>\n> {tags}"
        md = f"""# BỘ CÔNG CỤ ĐĂNG TIKTOK CHUẨN SEO — {name}

## 1. File video
- **`{video_name}`** — 1080×1920, {self.F}fps, H.264/AAC, giọng -14 LUFS
- Phong cách: Tech Review Studio Toàn Màn Hình 9:16 (hook {self.HOOK_LEN:.1f}s, thẻ đồ họa, phụ đề vàng)
- Thời lượng: {self.TOTAL:.1f}s

## 2. Ảnh bìa (Cover)
Chọn khung hình giây **00:01** (cảnh hook có tiêu đề lớn) và gõ chữ bìa:
> **{'**  \n> **'.join(str(x) for x in cover[:2])}**

## 3. Tiêu đề gợi ý
{chr(10).join(f'- **{t}**' for t in titles) if titles else f'- **Review {name} có đáng mua?**'}

## 4. Caption chuẩn SEO (copy & paste)
{cap_md}

## 5. Từ khóa SEO ẩn
1. Trong app TikTok bấm **Văn bản**, gõ: `{hidden}`
2. Thu nhỏ dòng chữ và kéo vào góc màn hình để thuật toán đọc từ khóa.
3. Nhạc nền: chọn nhạc Lofi/Phonk thịnh hành, âm lượng **6–8%**, âm thanh gốc **100%**.

## 6. Khung giờ đăng
- 07:00 – 08:30 · 11:30 – 13:00 · 19:30 – 21:30
"""
        path = os.path.join(output_dir, f"TIKTOK_SEO_GUIDE_{base}.md")
        with open(path, "w", encoding="utf-8") as f:
            f.write(md)
        self._log(f"📝 Đã tạo hướng dẫn SEO: {os.path.basename(path)}")


# ---------------------------------------------------------------------------- #
# Prompt Gemini (kịch bản dựng theo phong cách mẫu)
# ---------------------------------------------------------------------------- #
STUDIO_PROMPT = r"""
Bạn là editor TikTok chuyên review đồ công nghệ (phong cách kênh review triệu view). Người dùng đưa {N} clip quay thô.
Tên sản phẩm gợi ý: {HINT}. Nhãn pill: {PILL}.

--- TRANSCRIPT (Whisper, có thể nhận sai tên riêng: hãy tự sửa, ví dụ "Seed 215"/"sít 21 năm" -> "SID 215", "Erop" -> "Eroc", "tai chi" -> "Type-C") ---
{TRANSCRIPT}
--- HẾT ---

Hãy lên KỊCH BẢN DỰNG chi tiết. Mọi thời gian là GIÂY THEO CLIP GỐC (clip_id + start/end) lấy chính xác từ transcript.
Quy tắc phong cách:
1. header: brand (chữ trắng, VD "SID", "EROC", "SODITECH") + model (chữ đỏ, VD "215", "MINI", "P6W"); nếu là video so sánh: brand "EROC vs", model "SID 215".
   subtitle = 3 điểm nổi bật ngắn nối bằng "  •  " (tối đa 50 ký tự), VD "Máy cạo râu mini  •  Lưỡi kép 3D  •  Chống nước".
2. hook: chọn 1 câu (3-5 giây) gây tò mò nhất: báo giá, "dùng hơn 1 năm", câu so sánh, màn test... Có thể dùng 2 shots (VD câu báo giá + cảnh test nước) tổng <= 6s.
   title_top (<= 18 ký tự, VD "MÁY CẠO RÂU 250K"), title_main (<= 16 ký tự, câu hỏi/khẳng định, VD "CÓ ĐÁNG MUA?"),
   badge (<= 22 ký tự, VD "DÙNG THẬT HƠN 1 NĂM"), caption = lời nói trong hook, chia cụm bằng "|", từ khóa bọc *...*.
3. remove: các đoạn nói vấp, lặp lại câu, bắt đầu hỏng (false start), câu bỏ dở, ậm ừ dài, lạc đề. Mỗi đoạn <= 6s, start/end khớp ranh giới từ.
   KHÔNG cắt nội dung có ý nghĩa.
4. sound_demos: đoạn người nói đang cho nghe tiếng máy / test click / test âm thanh (thường sau câu "mọi người nghe này") -> giữ nguyên, label ngắn (VD "ĐỘNG CƠ CỰC MẠNH").
5. intro: lower-third khi lần đầu nhắc tên sản phẩm: label "SẢN PHẨM" (hoặc "CHỦ ĐỀ HÔM NAY"), name (VD "MÁY CẠO RÂU SID 215").
6. cards: 5-9 thẻ, mỗi thẻ cho 1 ý chính đúng lúc người nói nhắc tới, kéo dài đến hết ý (3-12s), không chồng nhau.
   title IN HOA <= 24 ký tự (VD "LƯỠI KÉP 3D BO SÁT CẰM"), sub câu thường <= 38 ký tự, icon thuộc
   [check, warn, gift, plug, wave, hand, box, star, battery, speed, drop, lock, blade], accent thuộc [red, cyan, green, yellow]
   (nhược điểm dùng yellow + warn, giá dùng green + gift). chips (0-3): nhãn IN HOA <= 16 ký tự xuất hiện tại thời điểm "at" khi được nói.
7. price: thời điểm chốt giá cuối bài (hoặc lúc báo giá): label (VD "GIÁ CHỈ KHOẢNG"), value (VD "250K"), stamp (VD "RẤT ĐÁNG MUA"). Bỏ qua nếu không có giá.
8. summary: bảng TỔNG KẾT 3-4 ý (<= 26 ký tự) tại đoạn người nói tóm tắt/chốt lại; "at" là lúc từng ý được nói.
9. cta: start = lúc bắt đầu câu kết ("vừa rồi là bài review..."), label (VD "FOLLOW ĐỂ XEM REVIEW TIẾP"), sub (VD "Có câu hỏi? Comment bên dưới nhé!").
10. captions: phủ TOÀN BỘ lời nói theo thứ tự (trừ đoạn remove), mỗi mục ứng với 1-2 dòng transcript, text đã sửa chính tả,
    chia cụm bằng "|" (mỗi cụm <= 30 ký tự, 4-7 từ), mỗi cụm tô 1-2 từ khóa quan trọng bằng *...* (giá, số liệu, tính năng).
    Đoạn sound demo dùng text dạng "*[Tiếng động cơ máy]*".
11. sequence (chỉ khi nhiều clip): thứ tự các đoạn để ghép thành 1 video mạch lạc. Clip B-roll/test (VD test chống nước) hãy CHÈN vào đúng
    chỗ clip chính đang nói về tính năng đó (cắt clip chính thành 2 phần: trước và sau đoạn chèn, có thể bỏ đoạn nói trùng ý).
12. keywords: danh sách từ khóa cần tô vàng. seo: titles (3), captions (3 phương án có emoji + câu hỏi tương tác), hashtags (8-12),
    hidden_keywords (1 dòng từ khóa tìm kiếm), cover_text (2 dòng).

CHỈ TRẢ VỀ JSON HỢP LỆ theo đúng cấu trúc:
{
  "header": {"brand": "SID", "model": "215", "subtitle": "Máy cạo râu mini  •  Lưỡi kép 3D  •  Chống nước"},
  "hook": {"shots": [{"clip_id": 0, "start": 23.2, "end": 26.7}], "title_top": "MÁY CẠO RÂU 250K", "title_main": "CÓ ĐÁNG MUA?",
           "badge": "DÙNG THẬT HƠN 1 NĂM", "caption": "khi áp mã *voucher*|thì về giá tầm *250K*"},
  "remove": [{"clip_id": 0, "start": 60.35, "end": 62.32, "reason": "nói vấp"}],
  "sound_demos": [{"clip_id": 0, "start": 55.9, "end": 57.8, "label": "ĐỘNG CƠ CỰC MẠNH"}],
  "intro": {"clip_id": 0, "start": 10.9, "end": 15.5, "label": "SẢN PHẨM", "name": "MÁY CẠO RÂU SID 215"},
  "cards": [{"clip_id": 0, "start": 38.8, "end": 46.6, "title": "LƯỠI KÉP 3D BO SÁT", "sub": "Ôm sát đường cằm khi di chuyển",
             "icon": "blade", "accent": "red", "chips": [{"label": "ÔM SÁT CẰM", "at": 45.0}]}],
  "price": {"clip_id": 0, "start": 107.0, "end": 113.0, "label": "GIÁ VOUCHER CHỈ", "value": "250K", "stamp": "RẤT ĐÁNG MUA"},
  "summary": {"clip_id": 0, "start": 86.4, "end": 101.0, "title": "TỔNG KẾT",
              "items": [{"text": "Chống nước bền bỉ", "at": 88.5}, {"text": "Lưỡi kép 3D ôm cằm", "at": 91.5}]},
  "cta": {"clip_id": 0, "start": 115.7, "label": "FOLLOW ĐỂ XEM REVIEW TIẾP", "sub": "Có câu hỏi? Comment bên dưới nhé!"},
  "captions": [{"clip_id": 0, "start": 0.1, "end": 3.35, "text": "Hi, xin chào tất cả mọi người|đã quay lại với *kênh review*"}],
  "sequence": [{"clip_id": 0, "start": 0.0, "end": 60.6}, {"clip_id": 1, "start": 0.0, "end": 9.75}, {"clip_id": 0, "start": 72.2, "end": 148.9}],
  "clip_order": [0, 1],
  "keywords": ["250K", "chống nước", "lưỡi kép 3D"],
  "seo": {"titles": ["..."], "captions": ["..."], "hashtags": ["#maycaorau", "#review"], "hidden_keywords": "...", "cover_text": ["...", "..."]}
}
"""
