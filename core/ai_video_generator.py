# -*- coding: utf-8 -*-
"""AI Affiliate TikTok Video Generator Engine.

Tạo video quảng cáo bán hàng Affiliate TikTok (9:16 - 1080x1920) từ:
- Ảnh sản phẩm (1 hoặc nhiều ảnh)
- Lời thoại / kịch bản sản phẩm (hoặc để Gemini AI tự viết kịch bản chốt đơn)

Tính năng:
- Giọng đọc AI tiếng Việt tự nhiên (Microsoft Edge Neural TTS: Hoài My / Nam Minh) kèm word timestamps.
- 4 chủ đề hình ảnh AI lôi cuốn (Cyber AI Tech, Viral TikTok Affiliate, Luxury AI Studio, Clean Apple Tech).
- Chuyển động mượt (Ken Burns zoom/pan/breathing), hiệu ứng ánh sáng AI HUD, chớp trắng chuyển cảnh.
- Đồ họa ASS Vector chuyên nghiệp: Viral Hook 2 tầng, Header cố định, Glass Cards tính năng, Price Pop,
  Nút CTA "BẤM GIỎ HÀNG GÓC TRÁI ↙" và phụ đề Pop-up tô vàng từ khóa.
- Âm thanh chuẩn phòng thu (-14 LUFS) + SFX chuyển cảnh (Whoosh, Pop, Ding, Boom) + Nhạc nền BGM tự động ducking.
"""

import os
import re
import math
import time
import wave
import base64
import shutil
import asyncio
import threading
import subprocess
import collections

import cv2
import numpy as np
import requests
from PIL import Image, ImageDraw, ImageFilter, ImageOps
import imageio_ffmpeg

from .ai_gemini import GeminiClient
from .audio_processor import AudioProcessor

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONTS_DIR = os.path.join(APP_DIR, "assets", "fonts")
DEFAULT_BGM = os.path.join(APP_DIR, "assets", "bgm", "chill_tech.wav")

W, H = 1080, 1920
SR = 48000

# 4 AI Themes (BGR colors for OpenCV, RGB hex for ASS)
AI_THEMES = {
    "cyber_ai": {
        "name": "Cyber AI Tech (Neon Xanh Tím)",
        "primary_hex": "22D3EE",     # Cyan neon
        "secondary_hex": "A855F7",   # Purple neon
        "accent_hex": "FFD60A",      # Highlight yellow
        "cta_hex": "FF2E63",         # TikTok pink-red
        "bg_tint_bgr": (38, 16, 18), # Deep cyber dark
        "glow1_bgr": (238, 211, 34), # Cyan BGR
        "glow2_bgr": (247, 85, 168), # Purple BGR
        "grid": True,
        "scanline": True,
    },
    "viral_affiliate": {
        "name": "Viral TikTok Affiliate (Đỏ Vàng Chốt Đơn)",
        "primary_hex": "FF3B5C",     # TikTok red
        "secondary_hex": "FFD60A",   # Gold yellow
        "accent_hex": "FFD60A",
        "cta_hex": "FF2E4C",
        "bg_tint_bgr": (18, 14, 34), # Deep warm dark
        "glow1_bgr": (92, 59, 255),  # Red BGR
        "glow2_bgr": (10, 214, 255), # Gold BGR
        "grid": False,
        "scanline": False,
    },
    "luxury_ai": {
        "name": "Luxury AI Studio (Vàng Kim Sang Trọng)",
        "primary_hex": "F59E0B",     # Amber gold
        "secondary_hex": "FDE68A",   # Champagne
        "accent_hex": "FFD60A",
        "cta_hex": "D97706",
        "bg_tint_bgr": (14, 18, 24),
        "glow1_bgr": (11, 158, 245), # Gold BGR
        "glow2_bgr": (138, 230, 253),
        "grid": False,
        "scanline": False,
    },
    "clean_tech": {
        "name": "Clean Apple Tech (Tối Giản Hiện Đại)",
        "primary_hex": "38BDF8",     # Sky blue
        "secondary_hex": "22C55E",   # Emerald
        "accent_hex": "FFD60A",
        "cta_hex": "FF3B5C",
        "bg_tint_bgr": (28, 22, 16),
        "glow1_bgr": (248, 189, 56), # Sky BGR
        "glow2_bgr": (94, 197, 34),  # Green BGR
        "grid": True,
        "scanline": False,
    },
    "vlog_chill": {
        "name": "Vlog Đời Thường Chill (Ấm Áp Nhẹ Nhàng)",
        "primary_hex": "FBBF24",     # Warm amber
        "secondary_hex": "FB923C",   # Soft orange
        "accent_hex": "FEF08A",      # Soft cream yellow
        "cta_hex": "F97316",         # Warm orange CTA
        "bg_tint_bgr": (20, 24, 34), # Cozy warm dark brown
        "glow1_bgr": (36, 191, 251), # Warm amber BGR
        "glow2_bgr": (60, 146, 251), # Soft orange BGR
        "grid": False,
        "scanline": False,
    },
    "genz_fun": {
        "name": "Review Hài Hước GenZ (Tím Hồng Năng Động)",
        "primary_hex": "F472B6",     # Pink neon
        "secondary_hex": "C084FC",   # Lavender neon
        "accent_hex": "FDE047",      # Bright lemon yellow
        "cta_hex": "EC4899",         # Vibrant pink CTA
        "bg_tint_bgr": (36, 14, 30), # Deep magenta dark
        "glow1_bgr": (182, 114, 244),# Pink BGR
        "glow2_bgr": (252, 132, 192),# Purple BGR
        "grid": False,
        "scanline": True,
    },
}

ICONS = {
    "check": "m 0 24 l 8 16 l 17 25 l 36 6 l 44 14 l 17 41",
    "star": "m 22 0 l 27 16 l 44 16 l 30 26 l 35 43 l 22 33 l 9 43 l 14 26 l 0 16 l 17 16",
    "gift": "m 2 14 l 42 14 l 42 22 l 2 22 m 5 24 l 39 24 l 39 44 l 5 44 m 19 14 l 25 14 l 25 44 l 19 44",
    "speed": "m 22 4 l 42 24 l 34 32 l 22 20 l 10 32 l 2 24",
    "battery": "m 0 10 l 36 10 l 36 34 l 0 34 m 36 17 l 42 17 l 42 27 l 36 27",
    "drop": "m 22 0 b 22 0 6 18 6 30 b 6 38 13 44 22 44 b 31 44 38 38 38 30 b 38 18 22 0 22 0",
    "plug": "m 12 0 l 16 0 l 16 10 l 28 10 l 28 0 l 32 0 l 32 10 l 38 10 l 38 22 b 38 30 30 34 25 34 l 25 44 l 19 44 l 19 34 b 14 34 6 30 6 22 l 6 10 l 12 10",
    "lock": "m 12 18 l 12 12 b 12 4 32 4 32 12 l 32 18 l 38 18 l 38 42 l 6 42 l 6 18 m 18 18 l 26 18 l 26 12 b 26 8 18 8 18 12",
    "box": "m 0 10 l 22 0 l 44 10 l 44 36 l 22 44 l 0 36 m 4 13 l 4 34 l 20 40 l 20 19",
    "hand": "m 6 20 b 6 8 38 8 38 20 l 38 30 b 38 40 30 44 22 44 b 14 44 6 40 6 30",
}


def _col(hexrgb):
    r, g, b = hexrgb[0:2], hexrgb[2:4], hexrgb[4:6]
    return f"&H{b}{g}{r}&".upper()


def _ts(t):
    t = max(0.0, float(t))
    cs = int(round(t * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def _rr(w, h, r):
    w, h, r = int(w), int(h), int(r)
    k = int(r * 0.45)
    return (
        f"m {r} 0 l {w - r} 0 b {w - k} 0 {w} {k} {w} {r} l {w} {h - r} "
        f"b {w} {h - k} {w - k} {h} {w - r} {h} l {r} {h} b {k} {h} 0 {h - k} "
        f"0 {h - r} l 0 {r} b 0 {k} {k} 0 {r} 0"
    )


def _clean(s, maxlen=None):
    s = str(s or "").replace("{", "(").replace("}", ")").replace("\\", "/")
    s = re.sub(r"\s+", " ", s.replace("\n", " ")).strip()
    if maxlen and len(s) > maxlen:
        s = s[:maxlen].rstrip()
    return s


def _ff_escape(path):
    return path.replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


def _slugify(name):
    s = re.sub(r"[^\w\s-]", "", str(name or "ai_affiliate"), flags=re.UNICODE).strip()
    s = re.sub(r"[\s-]+", "_", s)
    return (s[:40] or "ai_affiliate")


# ---------------------------------------------------------------------------- #
# Procedural SFX Synthesizer
# ---------------------------------------------------------------------------- #
def _synth_sfx(kind, sr=SR):
    """Generate crisp stereo float32 SFX array [-1, 1]."""
    rng = np.random.default_rng(42)
    if kind == "whoosh":
        dur = 0.28
        n = int(sr * dur)
        t = np.linspace(0, dur, n, dtype=np.float32)
        noise = rng.normal(0, 1, n).astype(np.float32)
        # Smooth bandpass-like sweep using moving average difference
        env = np.maximum(0.0, np.sin(np.pi * (t / dur))) ** 1.6
        sweep = np.sin(2 * np.pi * (140 + 480 * (t / dur)) * t) * 0.25
        sig = (noise * 0.35 + sweep) * env * 0.55
    elif kind == "pop":
        dur = 0.12
        n = int(sr * dur)
        t = np.linspace(0, dur, n, dtype=np.float32)
        freq = 520 + 380 * np.exp(-t * 35)
        env = np.exp(-t * 28)
        sig = np.sin(2 * np.pi * freq * t) * env * 0.55
    elif kind == "ding":
        dur = 0.35
        n = int(sr * dur)
        t = np.linspace(0, dur, n, dtype=np.float32)
        env = np.exp(-t * 9.0)
        sig = (np.sin(2 * np.pi * 1046.5 * t) * 0.6 + np.sin(2 * np.pi * 1568.0 * t) * 0.35) * env * 0.45
    elif kind == "boom":
        dur = 0.45
        n = int(sr * dur)
        t = np.linspace(0, dur, n, dtype=np.float32)
        freq = 110 * np.exp(-t * 4.5) + 38
        env = np.exp(-t * 5.2)
        sig = np.tanh(np.sin(2 * np.pi * freq * t) * 2.2) * env * 0.65
    else:
        return np.zeros((1, 2), dtype=np.float32)

    stereo = np.stack([sig, sig], axis=1)
    return stereo


# ---------------------------------------------------------------------------- #
# Main AI Affiliate Video Generator
# ---------------------------------------------------------------------------- #
class AIVideoGenerator:
    def __init__(self, settings, progress_callback=None, log_callback=None):
        self.settings = settings or {}
        self.progress_cb = progress_callback or (lambda pct: None)
        self.log_cb = log_callback or (lambda msg: None)
        self.ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        self.audio_proc = AudioProcessor(log_callback=self.log_cb)

    def _log(self, msg):
        self.log_cb(msg)

    def _set_progress(self, pct):
        self.progress_cb(min(1.0, max(0.0, float(pct))))

    def _detect_encoder(self):
        """Auto-detect fast hardware H.264 encoder, fallback to libx264."""
        pref = str(self.settings.get("video_encoder", "auto")).lower()
        if pref == "cpu":
            return "libx264"
        candidates = [("h264_nvenc", "NVENC"), ("h264_qsv", "QSV"), ("h264_amf", "AMF")]
        for enc, label in candidates:
            cmd = [
                self.ffmpeg, "-hide_banner", "-loglevel", "error",
                "-f", "lavfi", "-i", "color=c=black:s=128x128:d=0.1",
                "-c:v", enc, "-f", "null", "-"
            ]
            try:
                res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=6, creationflags=_NO_WINDOW)
                if res.returncode == 0:
                    self._log(f"⚡ Sử dụng GPU Encoder: {label} ({enc})")
                    return enc
            except Exception:
                pass
        return "libx264"

    # ------------------------------------------------------------------ #
    # 1. Multi-Layer AI Voiceover (Edge-TTS w/ Retry -> Google TTS -> SAPI5)
    # ------------------------------------------------------------------ #
    @staticmethod
    def _clean_tts_text(text):
        """Strip emojis, markdown and symbols that break TTS synthesis."""
        s = str(text or "")
        # Remove markdown bold/italic/headers
        s = re.sub(r"[*_`#~|<>]+", " ", s)
        # Keep Vietnamese letters, digits, basic punctuation and spaces
        s = re.sub(r"[^\w\s.,!?;:%/\-+()àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđÀÁẠẢÃÂẦẤẬẨẪĂẰẮẶẲẴÈÉẸẺẼÊỀẾỆỂỄÌÍỊỈĨÒÓỌỎÕÔỒỐỘỔỖƠỜỚỢỞỠÙÚỤỦŨƯỪỨỰỬỮỲÝỴỶỸĐ]", " ", s)
        s = re.sub(r"\s+", " ", s).strip()
        return s

    @staticmethod
    def _split_tts_sentences(text, max_chars=160):
        """Split script into clean short sentences for reliable TTS & tight subtitle sync."""
        raw_parts = [p.strip() for p in re.split(r"(?<=[.!?\n;])\s+", text) if p.strip()]
        chunks = []
        for part in raw_parts:
            if len(part) <= max_chars:
                chunks.append(part)
            else:
                # Split long sentence by commas or word count
                sub_parts = [s.strip() for s in part.split(",") if s.strip()]
                buf = ""
                for sp in sub_parts:
                    cand = (buf + ", " + sp).strip(", ") if buf else sp
                    if len(cand) <= max_chars:
                        buf = cand
                    else:
                        if buf:
                            chunks.append(buf)
                        if len(sp) <= max_chars:
                            buf = sp
                        else:
                            words = sp.split()
                            cur = []
                            for w in words:
                                if len(" ".join(cur + [w])) > max_chars and cur:
                                    chunks.append(" ".join(cur))
                                    cur = [w]
                                else:
                                    cur.append(w)
                            buf = " ".join(cur)
                if buf:
                    chunks.append(buf)
        return [c for c in chunks if re.search(r"[\w]", c)]

    def _edge_tts_sentence(self, text, mp3_path, voice_id, rate_str, retries=3):
        """Synthesize one sentence with Edge-TTS, retrying transient NoAudioReceived errors."""
        import edge_tts

        async def _once():
            communicate = edge_tts.Communicate(text, voice=voice_id, rate=rate_str)
            got_bytes = 0
            with open(mp3_path, "wb") as f:
                async for chunk in communicate.stream():
                    if chunk.get("type") == "audio":
                        data = chunk["data"]
                        f.write(data)
                        got_bytes += len(data)
            return got_bytes

        for attempt in range(retries):
            try:
                n = asyncio.run(_once())
                if n > 400 and os.path.exists(mp3_path) and os.path.getsize(mp3_path) > 400:
                    return True
            except Exception:
                pass
            time.sleep(0.35 * (attempt + 1))
        return False

    def _tiktok_tts_sentence(self, text, mp3_path, tiktok_voice="BV075_streaming", retries=2):
        """Synthesize Vietnamese TikTok trending voice (BV075/BV421/BV074) via TikTok TTS API."""
        url = "https://tiktok-tts.weilnet.workers.dev/api/generation"
        # TikTok TTS API works best with <= 220 UTF-8 bytes per request
        payload = {"text": text[:175], "voice": tiktok_voice}
        for attempt in range(retries):
            try:
                resp = requests.post(url, json=payload, timeout=15)
                if resp.status_code == 200:
                    data = resp.json()
                    b64 = data.get("data")
                    if data.get("success") and b64:
                        audio_bytes = base64.b64decode(b64)
                        if len(audio_bytes) > 400:
                            with open(mp3_path, "wb") as f:
                                f.write(audio_bytes)
                            return True
            except Exception:
                pass
            time.sleep(0.35 * (attempt + 1))
        return False

    def _google_tts_sentence(self, text, mp3_path, retries=2):
        """Reliable Google Translate Vietnamese TTS fallback (returns MP3)."""
        url = "https://translate.google.com/translate_tts"
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
        for attempt in range(retries):
            try:
                resp = requests.get(
                    url,
                    params={"ie": "UTF-8", "client": "tw-ob", "tl": "vi", "q": text[:190]},
                    headers=headers,
                    timeout=12
                )
                if resp.status_code == 200 and len(resp.content) > 400:
                    with open(mp3_path, "wb") as f:
                        f.write(resp.content)
                    return True
            except Exception:
                pass
            time.sleep(0.3)
        return False

    def _mp3_to_wav(self, mp3_path, wav_path, tempo=1.0):
        """Convert MP3 to 48kHz stereo PCM WAV with optional speed adjustment."""
        cmd = [self.ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", mp3_path]
        if abs(tempo - 1.0) > 0.02:
            t_val = min(1.5, max(0.7, float(tempo)))
            cmd += ["-af", f"atempo={t_val:.3f}"]
        cmd += ["-ar", str(SR), "-ac", "2", "-acodec", "pcm_s16le", wav_path]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=_NO_WINDOW)
        return res.returncode == 0 and os.path.exists(wav_path) and os.path.getsize(wav_path) > 1000

    def preview_voice(self, sample_text, out_wav, voice_id="tiktok:BV075_streaming", rate_str="+12%"):
        """Generate a short preview WAV for the UI 'Nghe thử giọng' button."""
        clean = self._clean_tts_text(sample_text)[:160] or "Xin chào mọi người! Siêu phẩm này đang cực kỳ hot trên TikTok luôn nhé!"
        mp3_path = out_wav.replace(".wav", ".mp3")
        tempo = 1.12 if "+12" in rate_str else (1.20 if "+20" in rate_str else 1.0)
        ok = False
        if voice_id.startswith("tiktok:"):
            tv = voice_id.split(":", 1)[1]
            ok = self._tiktok_tts_sentence(clean, mp3_path, tiktok_voice=tv, retries=2)
            if ok:
                ok = self._mp3_to_wav(mp3_path, out_wav, tempo=tempo)
            if not ok:
                ok = self._google_tts_sentence(clean, mp3_path)
                if ok:
                    ok = self._mp3_to_wav(mp3_path, out_wav, tempo=tempo)
        elif voice_id == "google_vi":
            ok = self._google_tts_sentence(clean, mp3_path)
            if ok:
                ok = self._mp3_to_wav(mp3_path, out_wav, tempo=tempo)
        else:
            ok = self._edge_tts_sentence(clean, mp3_path, voice_id, rate_str, retries=3)
            if ok:
                ok = self._mp3_to_wav(mp3_path, out_wav, tempo=1.0)
            else:
                ok = self._google_tts_sentence(clean, mp3_path)
                if ok:
                    ok = self._mp3_to_wav(mp3_path, out_wav, tempo=tempo)
        return out_wav if ok else None

    def _generate_voiceover(self, script_text, out_wav, voice_id, rate_str, voice_enabled=True):
        """Generate Vietnamese AI voiceover WAV and synced subtitle chunks (never silently drops voice)."""
        clean_script = self._clean_tts_text(script_text)
        if not voice_enabled:
            self._log("🔇 Đã tắt giọng AI đọc lời thoại — xuất video với nhạc nền, SFX & phụ đề chạy tự động.")
            words = clean_script.split()
            dur = max(8.0, min(60.0, len(words) / 2.8))
            n_samples = int(dur * SR)
            with wave.open(out_wav, "wb") as wf:
                wf.setnchannels(2)
                wf.setsampwidth(2)
                wf.setframerate(SR)
                wf.writeframes(np.zeros((n_samples, 2), dtype=np.int16).tobytes())
            return out_wav, dur, self._build_subtitle_chunks(clean_script, [], dur)

        use_tiktok = voice_id.startswith("tiktok:")
        tiktok_vid = voice_id.split(":", 1)[1] if use_tiktok else ""
        use_google_direct = (voice_id == "google_vi")
        tempo = 1.12 if "+12" in rate_str else (1.20 if "+20" in rate_str else 1.0)
        v_label = f"TikTok {tiktok_vid}" if use_tiktok else ("Google AI Tiếng Việt" if use_google_direct else voice_id)
        self._log(f"🎙️ Đang tạo giọng đọc AI ({v_label}, tốc độ {rate_str})...")

        max_c = 135 if use_tiktok else 160
        sentences = self._split_tts_sentences(clean_script, max_chars=max_c)
        if not sentences:
            sentences = [clean_script or "Sản phẩm đang có ưu đãi hấp dẫn trong giỏ hàng."]

        work_dir = os.path.dirname(out_wav)
        stitched_pcm = []
        sentence_events = []
        cur_t = 0.0
        gap_samples = int(0.14 * SR)
        gap_arr = np.zeros((gap_samples, 2), dtype=np.int16)
        tiktok_ok_cnt = 0
        edge_ok_cnt = 0
        google_ok_cnt = 0

        for idx, sent in enumerate(sentences):
            s_mp3 = os.path.join(work_dir, f"tts_{idx:03d}.mp3")
            s_wav = os.path.join(work_dir, f"tts_{idx:03d}.wav")
            ok = False

            if use_tiktok:
                if self._tiktok_tts_sentence(sent, s_mp3, tiktok_voice=tiktok_vid, retries=2):
                    ok = self._mp3_to_wav(s_mp3, s_wav, tempo=tempo)
                    if ok:
                        tiktok_ok_cnt += 1
            elif not use_google_direct:
                if self._edge_tts_sentence(sent, s_mp3, voice_id, rate_str, retries=3):
                    ok = self._mp3_to_wav(s_mp3, s_wav, tempo=1.0)
                    if ok:
                        edge_ok_cnt += 1

            if not ok:
                if self._google_tts_sentence(sent, s_mp3, retries=2):
                    ok = self._mp3_to_wav(s_mp3, s_wav, tempo=tempo)
                    if ok:
                        google_ok_cnt += 1

            if ok:
                with wave.open(s_wav, "rb") as wf:
                    raw = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).reshape(-1, 2)
                if len(raw) > 0:
                    s_dur = len(raw) / float(SR)
                    sentence_events.append({"type": "SentenceBoundary", "s": cur_t, "e": cur_t + s_dur, "text": sent})
                    stitched_pcm.append(raw)
                    stitched_pcm.append(gap_arr)
                    cur_t += s_dur + (gap_samples / float(SR))

        if stitched_pcm:
            self.last_sentence_events = list(sentence_events)
            full_pcm = np.concatenate(stitched_pcm, axis=0)
            with wave.open(out_wav, "wb") as wf:
                wf.setnchannels(2)
                wf.setsampwidth(2)
                wf.setframerate(SR)
                wf.writeframes(full_pcm.tobytes())
            dur = len(full_pcm) / float(SR)
            if tiktok_ok_cnt > 0:
                self._log(f"🔥 Giọng TikTok AI hoàn tất ({tiktok_ok_cnt}/{len(sentences)} câu, {dur:.1f}s).")
            elif edge_ok_cnt > 0 and google_ok_cnt == 0:
                self._log(f"🔊 Giọng Neural Edge-TTS hoàn tất ({edge_ok_cnt}/{len(sentences)} câu, {dur:.1f}s).")
            elif google_ok_cnt > 0 and edge_ok_cnt == 0:
                self._log(f"🔊 Giọng Google AI hoàn tất ({google_ok_cnt}/{len(sentences)} câu, {dur:.1f}s).")
            else:
                self._log(f"🔊 Giọng AI hoàn tất (Edge: {edge_ok_cnt}, Google dự phòng: {google_ok_cnt}, tổng {dur:.1f}s).")
            sub_chunks = self._build_subtitle_chunks(clean_script, sentence_events, dur)
            return out_wav, dur, sub_chunks

        # Last-resort offline fallback if completely no Internet
        words = clean_script.split()
        dur = max(8.0, min(60.0, len(words) / 2.8))
        self._log("⚠️ Không có kết nối Internet để tạo giọng AI online — chuyển sang âm thanh dự phòng.")
        n_samples = int(dur * SR)
        with wave.open(out_wav, "wb") as wf:
            wf.setnchannels(2)
            wf.setsampwidth(2)
            wf.setframerate(SR)
            wf.writeframes(np.zeros((n_samples, 2), dtype=np.int16).tobytes())
        return out_wav, dur, self._build_subtitle_chunks(clean_script, [], dur)

    def _build_subtitle_chunks(self, script_text, events, total_dur):
        """Convert TTS WordBoundary / SentenceBoundary events into punchy 3-6 word TikTok subtitle chunks."""
        words = [e for e in events if e["type"] == "WordBoundary"]
        if words:
            chunks = []
            buf = []
            for w in words:
                buf.append(w)
                end_punct = bool(re.search(r"[.,!?;:]$", w["text"]))
                if len(buf) >= 5 or (len(buf) >= 3 and end_punct):
                    chunks.append({
                        "s": buf[0]["s"],
                        "e": buf[-1]["e"],
                        "text": " ".join(x["text"] for x in buf)
                    })
                    buf = []
            if buf:
                chunks.append({
                    "s": buf[0]["s"],
                    "e": buf[-1]["e"],
                    "text": " ".join(x["text"] for x in buf)
                })
            return chunks

        # Fallback: split by SentenceBoundary or evenly by character weight
        sents = [e for e in events if e["type"] == "SentenceBoundary"]
        if sents:
            chunks = []
            for seg in sents:
                wlist = seg["text"].split()
                if not wlist:
                    continue
                n_parts = max(1, math.ceil(len(wlist) / 5))
                per_part = math.ceil(len(wlist) / n_parts)
                seg_dur = max(0.3, seg["e"] - seg["s"])
                for i in range(n_parts):
                    sub_w = wlist[i * per_part:(i + 1) * per_part]
                    if not sub_w:
                        continue
                    t0 = seg["s"] + seg_dur * (i / n_parts)
                    t1 = seg["s"] + seg_dur * ((i + 1) / n_parts)
                    chunks.append({"s": t0, "e": t1, "text": " ".join(sub_w)})
            return chunks

        # Pure proportional fallback from script_text
        raw_words = script_text.split()
        if not raw_words:
            return []
        groups = [" ".join(raw_words[i:i + 5]) for i in range(0, len(raw_words), 5)]
        total_chars = sum(len(g) for g in groups) or 1
        cur = 0.15
        usable = max(1.0, total_dur - 0.3)
        chunks = []
        for g in groups:
            d = usable * (len(g) / total_chars)
            chunks.append({"s": cur, "e": cur + d, "text": g})
            cur += d
        return chunks

    # ------------------------------------------------------------------ #
    # 2. Audio Mixing (Voice + SFX + BGM Ducking + Loudnorm)
    # ------------------------------------------------------------------ #
    def _mix_final_audio(self, voice_wav, sfx_events, out_wav, total_dur, use_bgm=True, use_sfx=True):
        """Enhance voice, overlay procedural SFX, and mix energetic BGM with auto-ducking."""
        self._log("🎚️ Đang xử lý giọng đọc Studio, SFX & nhạc nền...")
        tmp_voice = out_wav.replace(".wav", "_vclean.wav")
        # Pad voice to exact total_dur and enhance
        af_parts = [
            "highpass=f=85",
            "equalizer=f=3200:t=q:w=1.2:g=2.5",
            "acompressor=threshold=-18dB:ratio=3:attack=5:release=60:makeup=2",
            "apad",
        ]
        cmd = [
            self.ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
            "-i", voice_wav,
            "-af", ",".join(af_parts),
            "-t", f"{total_dur:.3f}",
            "-ar", str(SR), "-ac", "2", "-acodec", "pcm_s16le",
            tmp_voice
        ]
        subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=_NO_WINDOW)

        # Read clean voice into numpy
        with wave.open(tmp_voice, "rb") as wf:
            raw = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
        n_frames = int(round(total_dur * SR))
        mix = np.zeros((n_frames, 2), dtype=np.float32)
        v_arr = raw.reshape(-1, 2)
        copy_n = min(len(v_arr), n_frames)
        mix[:copy_n] += v_arr[:copy_n] * 0.95

        # Mix SFX
        if use_sfx and sfx_events:
            sfx_cache = {}
            for t_sec, kind, gain in sfx_events:
                if kind not in sfx_cache:
                    sfx_cache[kind] = _synth_sfx(kind, SR)
                arr = sfx_cache[kind]
                idx = int(round(t_sec * SR))
                if 0 <= idx < n_frames:
                    end = min(n_frames, idx + len(arr))
                    mix[idx:end] += arr[:end - idx] * gain

        # Mix BGM with gentle ducking
        bgm_path = self.settings.get("bgm_path", DEFAULT_BGM) or DEFAULT_BGM
        if use_bgm and os.path.exists(bgm_path):
            tmp_bgm = out_wav.replace(".wav", "_bgm.wav")
            cmd_bgm = [
                self.ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                "-stream_loop", "-1", "-i", bgm_path,
                "-t", f"{total_dur:.3f}",
                "-af", f"afade=t=in:st=0:d=0.6,afade=t=out:st={max(0, total_dur - 1.0):.2f}:d=1.0",
                "-ar", str(SR), "-ac", "2", "-acodec", "pcm_s16le",
                tmp_bgm
            ]
            res = subprocess.run(cmd_bgm, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=_NO_WINDOW)
            if res.returncode == 0 and os.path.exists(tmp_bgm):
                with wave.open(tmp_bgm, "rb") as wf:
                    braw = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
                b_arr = braw.reshape(-1, 2)
                bn = min(len(b_arr), n_frames)
                bgm_vol = float(self.settings.get("ai_bgm_volume", 0.16))
                mix[:bn] += b_arr[:bn] * bgm_vol

        # Soft limiter & write raw mixed WAV
        mix = np.nan_to_num(mix, nan=0.0, posinf=0.9, neginf=-0.9)
        mix = np.tanh(mix * 1.05) * 0.92
        tmp_mix = out_wav.replace(".wav", "_premix.wav")
        with wave.open(tmp_mix, "wb") as wf:
            wf.setnchannels(2)
            wf.setsampwidth(2)
            wf.setframerate(SR)
            wf.writeframes((np.clip(mix, -1.0, 1.0) * 32767.0).astype(np.int16).tobytes())

        # Final loudnorm -14 LUFS
        cmd_norm = [
            self.ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
            "-i", tmp_mix,
            "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
            "-ar", str(SR), "-ac", "2", "-acodec", "pcm_s16le",
            out_wav
        ]
        res = subprocess.run(cmd_norm, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=_NO_WINDOW)
        if res.returncode != 0:
            shutil.copyfile(tmp_mix, out_wav)
        return out_wav

    # ------------------------------------------------------------------ #
    # 3. Pre-compose High-Aesthetic Product Visual Layers (PIL + OpenCV)
    # ------------------------------------------------------------------ #
    def _prepare_scene_assets(self, image_paths, theme):
        """Prepare blurred ambient backdrop & crisp glowing product card for each input image."""
        assets = []
        # Pre-create theme cyber grid overlay if enabled
        grid_overlay = None
        if theme.get("grid"):
            grid_overlay = np.zeros((H, W, 3), dtype=np.uint8)
            step = 72
            gcol = tuple(int(c * 0.22) for c in theme["glow1_bgr"])
            for x in range(0, W, step):
                cv2.line(grid_overlay, (x, 0), (x, H), gcol, 1)
            for y in range(0, H, step):
                cv2.line(grid_overlay, (0, y), (W, y), gcol, 1)

        # Pre-build radial vignette mask (H, W, 1)
        yy, xx = np.ogrid[:H, :W]
        cy, cx = H * 0.48, W * 0.50
        dist = np.sqrt(((xx - cx) / (W * 0.72)) ** 2 + ((yy - cy) / (H * 0.65)) ** 2)
        vig = np.clip(1.0 - 0.58 * (dist ** 1.6), 0.25, 1.0).astype(np.float32)[:, :, None]

        # Pre-build ambient dual-glow layer
        glow_layer = np.zeros((H, W, 3), dtype=np.float32)
        g1_dist = np.exp(-(((xx - W * 0.22) ** 2 + (yy - H * 0.24) ** 2) / (2.0 * (380.0 ** 2))))
        g2_dist = np.exp(-(((xx - W * 0.80) ** 2 + (yy - H * 0.72) ** 2) / (2.0 * (420.0 ** 2))))
        for ch in range(3):
            glow_layer[:, :, ch] = (
                g1_dist * theme["glow1_bgr"][ch] * 0.32
                + g2_dist * theme["glow2_bgr"][ch] * 0.28
            )

        for idx, img_path in enumerate(image_paths):
            pil_img = Image.open(img_path)
            pil_img = ImageOps.exif_transpose(pil_img).convert("RGB")

            # 1) Blurred full-bleed ambient background (1080x1920)
            bg_pil = ImageOps.fit(pil_img, (W // 4, H // 4), method=Image.Resampling.BILINEAR)
            bg_pil = bg_pil.filter(ImageFilter.GaussianBlur(radius=14))
            bg_pil = bg_pil.resize((W, H), Image.Resampling.BILINEAR)
            bg_bgr = cv2.cvtColor(np.array(bg_pil), cv2.COLOR_RGB2BGR).astype(np.float32)

            # Darken & tint background with theme
            tint = np.array(theme["bg_tint_bgr"], dtype=np.float32)[None, None, :]
            bg_bgr = bg_bgr * 0.34 + tint * 0.66
            bg_bgr = np.clip(bg_bgr + glow_layer, 0, 255)
            bg_bgr = bg_bgr * vig
            if grid_overlay is not None:
                bg_bgr = np.clip(bg_bgr + grid_overlay.astype(np.float32) * 0.55, 0, 255)
            bg_u8 = bg_bgr.astype(np.uint8)

            # 2) High-res product showcase frame (oversized 1160x1020 for smooth Ken Burns pan/zoom)
            # Fit product nicely without cropping key parts
            box_w, box_h = 980, 900
            pw, ph = pil_img.size
            scale = max(box_w / pw, box_h / ph)
            # If image is very wide or tall, use contain-with-blur-fill inside the card so product is never cut off
            ratio = pw / max(1, ph)
            if ratio > 1.55 or ratio < 0.62:
                card_bg = ImageOps.fit(pil_img, (box_w, box_h), method=Image.Resampling.LANCZOS)
                card_bg = card_bg.filter(ImageFilter.GaussianBlur(radius=18))
                # Slightly darken inner blur
                card_bg = Image.fromarray((np.array(card_bg, dtype=np.float32) * 0.55).astype(np.uint8))
                fg = ImageOps.contain(pil_img, (box_w - 36, box_h - 36), method=Image.Resampling.LANCZOS)
                card_bg.paste(fg, ((box_w - fg.width) // 2, (box_h - fg.height) // 2))
                prod_pil = card_bg
            else:
                prod_pil = ImageOps.fit(pil_img, (box_w, box_h), method=Image.Resampling.LANCZOS)

            prod_bgr = cv2.cvtColor(np.array(prod_pil), cv2.COLOR_RGB2BGR)
            assets.append({"bg": bg_u8, "prod": prod_bgr, "path": img_path})

        return assets

    def _build_rounded_mask(self, w, h, radius=42):
        mask = Image.new("L", (w, h), 0)
        draw = ImageDraw.Draw(mask)
        draw.rounded_rectangle([(0, 0), (w - 1, h - 1)], radius=radius, fill=255)
        return (np.array(mask, dtype=np.float32) / 255.0)[:, :, None]

    # ------------------------------------------------------------------ #
    # 4. ASS Vector Overlay Builder (Hook, Header, Cards, Price, CTA, Subs)
    # ------------------------------------------------------------------ #
    def _build_affiliate_ass(self, ass_path, storyboard, sub_chunks, total_dur, theme):
        """Generate full ASS vector overlay script synced to audio & scenes."""
        white = _col("FFFFFF")
        yel = _col(theme["accent_hex"])
        pri = _col(theme["primary_hex"])
        sec = _col(theme["secondary_hex"])
        cta_col = _col(theme["cta_hex"])
        dark = _col("0B0F19")
        gray = _col("CBD5E1")
        green = _col("22C55E")
        red = _col("FF3B5C")

        accent_map = {"cyan": pri, "red": red, "green": green, "yellow": yel, "purple": sec}

        header = f"""[Script Info]
Title: AI Affiliate TikTok Video
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Segoe UI Black,54,{white},{yel},&H00000000&,&H80000000&,1,0,0,0,100,100,0,0,1,4,2,2,40,40,60,1
Style: Draw,Segoe UI,20,{white},{white},&H00000000&,&H00000000&,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1
Style: HookTop,Segoe UI Bold,44,{white},{white},&H00000000&,&H60000000&,1,0,0,0,100,100,1,0,1,3,2,5,40,40,40,1
Style: HookMain,Segoe UI Black,72,{yel},{yel},&H00000000&,&H80000000&,1,0,0,0,100,100,1,0,1,5,3,5,40,40,40,1
Style: HeaderTitle,Segoe UI Black,54,{white},{white},&H00000000&,&H70000000&,1,0,0,0,100,100,1,0,1,3,2,5,40,40,40,1
Style: HeaderSub,Segoe UI Bold,28,{gray},{gray},&H00000000&,&H60000000&,1,0,0,0,100,100,0,0,1,2,1,5,40,40,40,1
Style: CardTitle,Segoe UI Black,36,{white},{white},&H00000000&,&H50000000&,1,0,0,0,100,100,0,0,1,2,1,4,20,20,20,1
Style: CardSub,Segoe UI Bold,27,{gray},{gray},&H00000000&,&H50000000&,0,0,0,0,100,100,0,0,1,1,1,4,20,20,20,1
Style: SubPop,Segoe UI Black,58,{white},{yel},&H00000000&,&H90000000&,1,0,0,0,100,100,0,0,1,5,3,5,50,50,50,1
Style: PriceBig,Segoe UI Black,92,{yel},{yel},&H00000000&,&H90000000&,1,0,0,0,100,100,1,0,1,6,4,5,30,30,30,1
Style: CTAStyle,Segoe UI Black,40,{white},{white},&H00000000&,&H60000000&,1,0,0,0,100,100,1,0,1,2,1,5,30,30,30,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
        events = []
        sfx_events = []

        def add(layer, s, e, style, text):
            if e <= s + 0.04:
                return
            events.append(f"Dialogue: {layer},{_ts(s)},{_ts(e)},{style},,0,0,0,,{text}")

        hook_end = min(3.4, total_dur * 0.24)
        prod_name = _clean(storyboard.get("product_name", "SIÊU PHẨM AI"), 34).upper()
        header_pill = _clean(storyboard.get("header_pill", "AI DEAL HOT"), 18).upper()
        header_sub = _clean(storyboard.get("header_sub", "Chính Hãng • Deal Hời • Bấm Giỏ Hàng"), 56)
        hook_top = _clean(storyboard.get("hook_top", "CÔNG NGHỆ AI GÂY SỐT"), 34).upper()
        hook_main = _clean(storyboard.get("hook_main", f"{prod_name} CỰC HOT!"), 32).upper()
        hook_badge = _clean(storyboard.get("hook_badge", "AFFILIATE HOT"), 20).upper()

        # --- 1) VIRAL HOOK (0.0 -> hook_end) ---
        sfx_events.append((0.05, "whoosh", 0.55))
        # Badge pill at top-left
        bw, bh = 310, 56
        add(3, 0.05, hook_end, "Draw",
            f"{{\\an7\\pos(56,120)\\1c{cta_col}\\1a&H10&\\bord0\\shad0\\fad(120,180)\\p1}}{_rr(bw, bh, 28)}{{\\p0}}")
        add(4, 0.05, hook_end, "HeaderSub",
            f"{{\\an5\\pos({56 + bw // 2},{120 + bh // 2})\\1c{white}\\fs26\\bord0\\fad(120,180)}}⚡ {hook_badge}")

        # Hook 2-tier title at top zone (y=235 & y=315)
        add(5, 0.08, hook_end, "HookTop",
            f"{{\\an5\\pos(540,230)\\fad(120,180)\\fscx85\\fscy85\\t(0,180,\\fscx100\\fscy100)}}{hook_top}")
        add(6, 0.14, hook_end, "HookMain",
            f"{{\\an5\\pos(540,318)\\fad(120,200)\\fscx75\\fscy75\\t(0,220,\\fscx104\\fscy104)\\t(220,340,\\fscx100\\fscy100)}}{hook_main}")

        # --- 2) FIXED HEADER AFTER HOOK (hook_end -> total_dur) ---
        sfx_events.append((hook_end, "whoosh", 0.45))
        # Pill badge
        pw, ph = 240, 48
        add(3, hook_end, total_dur, "Draw",
            f"{{\\an7\\pos(420,104)\\1c{cta_col}\\1a&H08&\\bord0\\shad0\\fad(180,150)\\p1}}{_rr(pw, ph, 24)}{{\\p0}}")
        add(4, hook_end, total_dur, "HeaderSub",
            f"{{\\an5\\pos(540,128)\\1c{white}\\fs25\\bord0\\fad(180,150)}}{header_pill}")

        # Product Name (2 colors)
        parts = prod_name.split()
        if len(parts) >= 2:
            mid = max(1, len(parts) // 2)
            p1 = " ".join(parts[:mid])
            p2 = " ".join(parts[mid:])
            title_styled = f"{{\\1c{white}}}{p1} {{\\1c{pri}}}{p2}"
        else:
            title_styled = f"{{\\1c{pri}}}{prod_name}"
        add(5, hook_end, total_dur, "HeaderTitle",
            f"{{\\an5\\pos(540,198)\\fad(180,150)}}{title_styled}")
        add(5, hook_end, total_dur, "HeaderSub",
            f"{{\\an5\\pos(540,256)\\fad(180,150)}}{header_sub}")

        # --- 3) GLASS FEATURE CARDS (distributed during body) ---
        cards = storyboard.get("cards") or []
        body_start = hook_end + 0.5
        body_end = max(body_start + 3.0, total_dur - 5.2)
        if cards and body_end > body_start + 1.5:
            n_cards = min(len(cards), 4)
            slot = (body_end - body_start) / n_cards
            for i in range(n_cards):
                c = cards[i]
                cs = body_start + i * slot + 0.15
                ce = min(body_end, cs + min(3.4, slot - 0.25))
                if ce - cs < 1.1:
                    continue
                sfx_events.append((cs, "pop" if i % 2 == 0 else "ding", 0.42))
                c_title = _clean(c.get("title", f"ĐIỂM NỔI BẬT {i+1}"), 28).upper()
                c_sub = _clean(c.get("sub", ""), 42)
                c_icon = ICONS.get(str(c.get("icon", "star")).lower(), ICONS["star"])
                c_acc = accent_map.get(str(c.get("accent", "cyan")).lower(), pri)

                # Glass Card positioned neatly at lower-middle over showcase bottom (x=70, y=1185)
                cx, cy, cw, ch = 70, 1185, 940, 126
                # Dark translucent card + accent left bar
                add(4, cs, ce, "Draw",
                    f"{{\\an7\\pos({cx},{cy})\\1c{dark}\\1a&H28&\\3c{c_acc}\\bord2.5\\shad0\\fad(150,200)\\p1}}{_rr(cw, ch, 26)}{{\\p0}}")
                add(5, cs, ce, "Draw",
                    f"{{\\an7\\pos({cx + 16},{cy + 20})\\1c{c_acc}\\1a&H05&\\bord0\\shad0\\fad(150,200)\\p1}}{_rr(10, ch - 40, 5)}{{\\p0}}")
                # Vector icon badge
                add(5, cs, ce, "Draw",
                    f"{{\\an7\\pos({cx + 46},{cy + 40})\\1c{c_acc}\\bord0\\shad0\\fad(150,200)\\p1}}{c_icon}{{\\p0}}")
                # Texts
                add(6, cs, ce, "CardTitle",
                    f"{{\\an4\\pos({cx + 116},{cy + 44})\\1c{white}\\fad(150,200)}}{c_title}")
                if c_sub:
                    add(6, cs, ce, "CardSub",
                        f"{{\\an4\\pos({cx + 116},{cy + 88})\\1c{gray}\\fad(150,200)}}{c_sub}")

        # --- 4) PRICE POP + DEAL STAMP (last 5.2s -> last 2.2s) ---
        price_text = _clean(storyboard.get("price_text", ""), 24).upper()
        price_tag = _clean(storyboard.get("price_tag", "SĂN NGAY KẺO LỠ"), 24).upper()
        if price_text and total_dur > 7.0:
            ps = max(hook_end + 1.0, total_dur - 5.2)
            pe = total_dur - 0.3
            sfx_events.append((ps, "boom", 0.50))
            # Glowing price pill above subtitle
            add(7, ps, pe, "PriceBig",
                f"{{\\an5\\pos(540,1135)\\fad(120,220)\\fscx60\\fscy60\\t(0,220,\\fscx108\\fscy108)\\t(220,340,\\fscx100\\fscy100)}}{price_text}")
            tw, th = 330, 50
            add(7, ps + 0.15, pe, "Draw",
                f"{{\\an7\\pos(375,1208)\\1c{green}\\1a&H08&\\bord0\\shad0\\fad(120,220)\\p1}}{_rr(tw, th, 25)}{{\\p0}}")
            add(8, ps + 0.15, pe, "HeaderSub",
                f"{{\\an5\\pos(540,1233)\\1c{white}\\fs26\\bord0\\fad(120,220)}}🔥 {price_tag}")

        # --- 5) AFFILIATE CTA BUTTON (last 4.5s -> end) ---
        cta_btn = _clean(storyboard.get("cta_button", "BẤM GIỎ HÀNG GÓC TRÁI ↙"), 30).upper()
        cta_sub = _clean(storyboard.get("cta_sub", "Ưu đãi trợ giá có hạn • Freeship"), 44)
        cta_s = max(hook_end + 1.0, total_dur - 4.5)
        cta_e = total_dur
        sfx_events.append((cta_s, "ding", 0.45))
        bx, by, bw, bh = 140, 1615, 800, 92
        add(7, cta_s, cta_e, "Draw",
            f"{{\\an7\\pos({bx},{by})\\1c{cta_col}\\1a&H05&\\3c{yel}\\bord3\\shad0\\fad(180,150)\\p1}}{_rr(bw, bh, 46)}{{\\p0}}")
        add(8, cta_s, cta_e, "CTAStyle",
            f"{{\\an5\\pos(540,{by + bh // 2})\\fad(180,150)\\fscx96\\fscy96\\t(0,300,\\fscx103\\fscy103)\\t(300,600,\\fscx98\\fscy98)}}🛒 {cta_btn}")
        add(8, cta_s, cta_e, "HeaderSub",
            f"{{\\an5\\pos(540,{by + bh + 34})\\1c{yel}\\fs26\\fad(180,150)}}{cta_sub}")

        # --- 6) POP-UP HIGHLIGHTED SUBTITLES (y=1455) ---
        kw_list = [str(k).strip().lower() for k in (storyboard.get("keywords") or []) if str(k).strip()]
        auto_hot = {"ai", "giá", "sale", "deal", "giỏ", "hàng", "miễn", "phí", "siêu", "hot", "chốt", "đơn", "giảm", "trợ"}

        for seg in sub_chunks:
            txt = _clean(seg["text"], 64)
            if not txt:
                continue
            words = txt.split()
            styled_words = []
            for w in words:
                w_clean = re.sub(r"[^\w%]", "", w.lower())
                is_num = bool(re.search(r"\d", w))
                is_kw = is_num or (w_clean in auto_hot) or any(k in w.lower() for k in kw_list)
                if is_kw:
                    styled_words.append(f"{{\\1c{yel}}}{w}{{\\1c{white}}}")
                else:
                    styled_words.append(w)
            line_txt = " ".join(styled_words)
            add(9, seg["s"], seg["e"], "SubPop",
                f"{{\\an5\\pos(540,1455)\\fscx88\\fscy88\\t(0,110,\\fscx103\\fscy103)\\t(110,190,\\fscx100\\fscy100)}}{line_txt}")

        with open(ass_path, "w", encoding="utf-8-sig") as f:
            f.write(header + "\n".join(events) + "\n")

        return ass_path, sfx_events

    # ------------------------------------------------------------------ #
    # 5. Main Pipeline: Render Full AI Affiliate TikTok Video
    # ------------------------------------------------------------------ #
    def generate_video(self, image_paths, script_text, output_dir):
        """End-to-end AI Affiliate video generation."""
        if not image_paths:
            raise ValueError("Chưa có ảnh sản phẩm đầu vào!")
        script_text = (script_text or "").strip()
        if not script_text:
            raise ValueError("Chưa nhập lời thoại hoặc kịch bản sản phẩm!")

        os.makedirs(output_dir, exist_ok=True)
        temp_dir = os.path.join(output_dir, "_temp_ai_affiliate")
        os.makedirs(temp_dir, exist_ok=True)

        try:
            self._set_progress(0.05)
            product_name = str(self.settings.get("ai_product_name", "")).strip() or "Siêu Phẩm AI"
            price_text = str(self.settings.get("ai_price_text", "")).strip()
            theme_key = str(self.settings.get("ai_theme", "cyber_ai")).strip()
            theme = AI_THEMES.get(theme_key, AI_THEMES["cyber_ai"])
            voice_id = str(self.settings.get("ai_voice", "vi-VN-HoaiMyNeural")).strip()
            voice_enabled = bool(self.settings.get("ai_voice_enabled", True))
            rate_str = str(self.settings.get("ai_voice_rate", "+12%")).strip()
            fps = int(self.settings.get("ai_fps", 30))
            if fps not in (24, 30, 60):
                fps = 30
            use_bgm = bool(self.settings.get("ai_bgm", True))
            use_sfx = bool(self.settings.get("ai_sfx", True))

            self._log(f"🚀 Bắt đầu tạo Video AI Affiliate: {product_name} ({len(image_paths)} ảnh, chủ đề: {theme['name']})")

            # Step 1: Gemini Storyboard Planning
            self._log("🧠 AI đang thiết kế kịch bản đồ họa, Hook, thẻ tính năng & SEO TikTok...")
            gemini = GeminiClient(
                self.settings.get("gemini_api_key", ""),
                self.settings.get("gemini_model", "Gemini 3.5 Flash-Lite (Google API Key - Khuyên dùng)")
            )
            storyboard = gemini.plan_affiliate_storyboard(
                script_text=script_text,
                num_images=len(image_paths),
                product_name=product_name,
                price_text=price_text,
                theme=theme["name"]
            )
            self._set_progress(0.16)

            # Step 2: Generate AI Voiceover & Timestamps
            raw_voice_wav = os.path.join(temp_dir, "voice_raw.wav")
            raw_voice_wav, voice_dur, sub_chunks = self._generate_voiceover(
                script_text, raw_voice_wav, voice_id, rate_str, voice_enabled=voice_enabled
            )
            total_dur = max(6.0, voice_dur + 0.6)
            self._log(f"✅ Đã tạo giọng đọc AI thành công ({voice_dur:.1f}s, {len(sub_chunks)} cụm phụ đề).")
            self._set_progress(0.30)

            # Step 3: Build ASS Vector Overlay & SFX cue list
            ass_path = os.path.join(temp_dir, "overlay.ass")
            ass_path, sfx_events = self._build_affiliate_ass(ass_path, storyboard, sub_chunks, total_dur, theme)

            # Add scene transition whoosh SFX
            n_imgs = len(image_paths)
            # Repeat images gently if only 1-2 images so scenes stay dynamic every ~4-5s
            n_scenes = max(n_imgs, min(8, int(math.ceil(total_dur / 4.2))))
            scene_dur = total_dur / n_scenes
            for si in range(1, n_scenes):
                sfx_events.append((si * scene_dur - 0.08, "whoosh", 0.36))

            # Step 4: Mix Audio (Voice + SFX + BGM + Loudnorm)
            final_audio_wav = os.path.join(temp_dir, "audio_final.wav")
            self._mix_final_audio(raw_voice_wav, sfx_events, final_audio_wav, total_dur, use_bgm=use_bgm, use_sfx=use_sfx)
            self._set_progress(0.42)

            # Step 5: Pre-compose Product Visual Assets
            self._log(f"🎨 Đang xử lý hiệu ứng ánh sáng AI & khung trưng bày cho {n_imgs} ảnh sản phẩm...")
            assets = self._prepare_scene_assets(image_paths, theme)
            card_w, card_h = 940, 820
            card_x, card_y = (W - card_w) // 2, 340
            card_mask = self._build_rounded_mask(card_w, card_h, radius=42)
            inv_mask = 1.0 - card_mask
            self._set_progress(0.52)

            # Step 6: Stream Animated Frames directly to FFmpeg with ASS burn-in
            slug = _slugify(product_name)
            ts_tag = time.strftime("%Y%m%d_%H%M%S")
            out_mp4 = os.path.join(output_dir, f"{slug}_AI_affiliate_{ts_tag}.mp4")

            encoder = self._detect_encoder()
            crf = int(self.settings.get("quality_crf", 18))
            ass_esc = _ff_escape(ass_path)
            fonts_esc = _ff_escape(FONTS_DIR)
            vf_str = f"ass='{ass_esc}':fontsdir='{fonts_esc}'"

            cmd = [
                self.ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                "-f", "rawvideo", "-vcodec", "rawvideo",
                "-s", f"{W}x{H}", "-pix_fmt", "bgr24", "-r", str(fps),
                "-i", "-",
                "-i", final_audio_wav,
                "-vf", vf_str,
                "-map", "0:v:0", "-map", "1:a:0",
                "-c:a", "aac", "-b:a", "192k", "-ar", str(SR),
                "-pix_fmt", "yuv420p",
                "-movflags", "+faststart",
            ]
            if encoder == "h264_nvenc":
                cmd += ["-c:v", "h264_nvenc", "-preset", "p4", "-cq", str(crf + 2)]
            elif encoder == "h264_qsv":
                cmd += ["-c:v", "h264_qsv", "-global_quality", str(crf + 2)]
            elif encoder == "h264_amf":
                cmd += ["-c:v", "h264_amf", "-quality", "balanced", "-qp_i", str(crf + 2), "-qp_p", str(crf + 2)]
            else:
                cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf)]
            cmd.append(out_mp4)

            total_frames = int(round(total_dur * fps))
            self._log(f"🎬 Đang render video AI ({W}x{H} @ {fps}fps, {total_frames} khung hình)...")

            proc = subprocess.Popen(
                cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                creationflags=_NO_WINDOW
            )

            stderr_lines = collections.deque(maxlen=40)

            def _drain_err():
                for line in iter(proc.stderr.readline, b""):
                    stderr_lines.append(line.decode("utf-8", errors="replace").strip())

            err_t = threading.Thread(target=_drain_err, daemon=True)
            err_t.start()

            glow_col = theme["glow1_bgr"]
            bar_col = theme["glow1_bgr"]
            use_scan = bool(theme.get("scanline"))

            for fidx in range(total_frames):
                t = fidx / fps
                si = min(n_scenes - 1, int(t / scene_dur))
                local_t = (t - si * scene_dur) / max(0.001, scene_dur)
                local_t = min(1.0, max(0.0, local_t))

                asset = assets[si % n_imgs]
                frame = asset["bg"].copy()

                # Smooth Ken Burns motion (alternating zoom-in, zoom-out, pan-right, pan-left)
                mode = si % 4
                prod = asset["prod"]
                ph, pw = prod.shape[:2]
                ease = local_t * local_t * (3.0 - 2.0 * local_t)

                if mode == 0:
                    z = 1.00 + 0.10 * ease
                    dx, dy = 0.0, 0.0
                elif mode == 1:
                    z = 1.10 - 0.10 * ease
                    dx, dy = 0.0, 0.0
                elif mode == 2:
                    z = 1.07
                    dx = -28.0 + 56.0 * ease
                    dy = 0.0
                else:
                    z = 1.07
                    dx = 28.0 - 56.0 * ease
                    dy = -10.0 + 20.0 * ease

                # Crop window from prod and resize to (card_w, card_h)
                cw_src = max(10, int(round(pw / z)))
                ch_src = max(10, int(round(ph / z)))
                x0 = int(round((pw - cw_src) / 2.0 + dx))
                y0 = int(round((ph - ch_src) / 2.0 + dy))
                x0 = max(0, min(pw - cw_src, x0))
                y0 = max(0, min(ph - ch_src, y0))
                crop = prod[y0:y0 + ch_src, x0:x0 + cw_src]
                card_img = cv2.resize(crop, (card_w, card_h), interpolation=cv2.INTER_LINEAR)

                # Composite rounded product showcase card onto frame
                roi = frame[card_y:card_y + card_h, card_x:card_x + card_w]
                blended = (card_img.astype(np.float32) * card_mask + roi.astype(np.float32) * inv_mask).astype(np.uint8)
                frame[card_y:card_y + card_h, card_x:card_x + card_w] = blended

                # Subtle pulsing neon AI frame border
                pulse = 0.72 + 0.28 * math.sin(t * 5.0)
                bcol = tuple(min(255, int(c * pulse)) for c in glow_col)
                cv2.rectangle(frame, (card_x, card_y), (card_x + card_w, card_y + card_h), bcol, 3, cv2.LINE_AA)

                # Optional Cyber AI HUD scanline sweeping gently across product card
                if use_scan:
                    scan_y = card_y + int(((t * 0.45) % 1.0) * (card_h - 8))
                    cv2.line(frame, (card_x + 12, scan_y), (card_x + card_w - 12, scan_y), bcol, 2)

                # Smooth progress bar right under showcase card
                bar_y = card_y + card_h + 14
                cv2.rectangle(frame, (card_x, bar_y), (card_x + card_w, bar_y + 8), (50, 55, 65), -1)
                prog_w = int(round(card_w * (fidx / max(1, total_frames - 1))))
                if prog_w > 0:
                    cv2.rectangle(frame, (card_x, bar_y), (card_x + prog_w, bar_y + 8), bar_col, -1)

                # Crisp white flash transition at scene cuts (first 0.14s of each new scene)
                time_in_scene = t - si * scene_dur
                if si > 0 and time_in_scene < 0.14:
                    alpha = (1.0 - time_in_scene / 0.14) * 0.65
                    frame = np.clip(frame.astype(np.float32) * (1.0 - alpha) + 255.0 * alpha, 0, 255).astype(np.uint8)

                try:
                    proc.stdin.write(frame.tobytes())
                except BrokenPipeError:
                    break

                if fidx % max(1, fps) == 0:
                    pct = 0.52 + 0.43 * (fidx / max(1, total_frames))
                    self._set_progress(pct)

            try:
                proc.stdin.close()
            except Exception:
                pass
            proc.wait()
            err_t.join(timeout=2)

            if proc.returncode != 0 or not os.path.exists(out_mp4):
                raise RuntimeError("Lỗi FFmpeg khi render video AI: " + " | ".join(stderr_lines))

            # Step 7: Export TikTok Affiliate SEO Guide
            seo_path = os.path.join(output_dir, f"TIKTOK_AFFILIATE_SEO_{slug}_{ts_tag}.md")
            self._write_seo_guide(seo_path, storyboard, script_text)

            self._set_progress(1.0)
            self._log(f"🎉 Xuất video AI Affiliate thành công: {os.path.basename(out_mp4)}")
            self._log(f"📝 Đã tạo hướng dẫn đăng bài SEO: {os.path.basename(seo_path)}")
            return out_mp4

        finally:
            try:
                shutil.rmtree(temp_dir, ignore_errors=True)
            except Exception:
                pass

    def _write_seo_guide(self, seo_path, storyboard, script_text):
        seo = storyboard.get("seo") or {}
        titles = seo.get("titles") or [f"Review {storyboard.get('product_name', 'Sản Phẩm AI')}"]
        caption = seo.get("caption") or "Bấm ngay vào giỏ hàng màu vàng góc trái để săn deal nhé!"
        hashtags = " ".join(seo.get("hashtags") or ["#tiktokshop", "#affiliate", "#aivideo", "#fyp"])

        md = f"""# 🚀 HƯỚNG DẪN ĐĂNG BÀI TIKTOK AFFILIATE (AI VIDEO)

## 🏷️ Sản phẩm: {storyboard.get('product_name', 'Sản phẩm')}
- **Giá / Ưu đãi:** {storyboard.get('price_text', '')}
- **Hook chính:** {storyboard.get('hook_main', '')}

---

## 🔥 3 Gợi Ý Tiêu Đề Giật Tít
""" + "\n".join(f"{i + 1}. {t}" for i, t in enumerate(titles)) + f"""

---

## 💬 Caption Chuẩn Chốt Đơn
{caption}

## #️⃣ Bộ Hashtag Trending
{hashtags}

---

## 🎙️ Lời Thoại Đã Sử Dụng
{script_text}
"""
        with open(seo_path, "w", encoding="utf-8") as f:
            f.write(md)
