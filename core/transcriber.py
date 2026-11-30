# -*- coding: utf-8 -*-
"""Whisper speech-to-text transcriber with word-level timestamps using faster-whisper."""

import os
import subprocess
import wave
import imageio_ffmpeg
import numpy as np

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
_MODEL_CACHE = {}


class Transcriber:
    def __init__(self, model_size="small", status_callback=None, device="auto"):
        self.model_size = model_size
        self.status_cb = status_callback or (lambda msg: None)
        self.device = (device or "auto").lower()
        self.model = None

    def _log(self, msg):
        self.status_cb(msg)

    def _model_name(self):
        if self.model_size == "large-v3-turbo":
            return "mobiuslabsgmbh/faster-whisper-large-v3-turbo"
        return "Systran/faster-whisper-small"

    def load_model(self):
        if self.model is not None:
            return self.model

        os.environ["HF_HUB_OFFLINE"] = "1"
        from faster_whisper import WhisperModel

        model_name = self._model_name()
        key = (model_name, self.device)
        if key in _MODEL_CACHE:
            self.model = _MODEL_CACHE[key]
            return self.model

        self._log(f"Đang nạp mô hình Whisper ({self.model_size})...")

        # 1) GPU (CUDA) if available AND the CUDA runtime libraries really work
        if self.device in ("auto", "cuda"):
            try:
                import ctranslate2
                cuda_ok = ctranslate2.get_cuda_device_count() > 0
                if cuda_ok and os.name == "nt":
                    import ctypes
                    try:
                        ctypes.CDLL("cublas64_12.dll")
                    except OSError:
                        cuda_ok = False  # pip install nvidia-cublas-cu12 nvidia-cudnn-cu12 để bật GPU
                if cuda_ok:
                    m = WhisperModel(model_name, device="cuda", compute_type="int8_float16")
                    # Validate (cuBLAS/cuDNN DLLs are only loaded on first inference)
                    list(m.transcribe(np.zeros(16000, dtype=np.float32), language="vi")[0])
                    self.model = m
                    self._log(f"⚡ Đã nạp Whisper ({self.model_size}) trên GPU CUDA!")
            except Exception:
                self.model = None

        # 2) CPU int8 using all cores
        if self.model is None:
            threads = max(1, (os.cpu_count() or 4))
            try:
                self.model = WhisperModel(model_name, device="cpu", compute_type="int8", cpu_threads=threads)
            except Exception as e:
                self._log(f"Fallback nạp mô hình mặc định: {e}")
                self.model = WhisperModel("Systran/faster-whisper-small", device="cpu",
                                          compute_type="int8", cpu_threads=threads)
            self._log(f"Đã nạp mô hình Whisper ({self.model_size}) trên CPU ({threads} luồng).")

        _MODEL_CACHE[key] = self.model
        return self.model

    def transcribe_wav(self, wav_path, language="vi", progress_cb=None, total_duration=None):
        """Transcribe an audio file and return segments with word timestamps."""
        model = self.load_model()
        self._log(f"Đang nhận diện giọng nói từ: {os.path.basename(wav_path)}...")

        # Convert to 16kHz Mono float32 array in memory via FFmpeg
        cmd = [
            imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-nostdin",
            "-i", wav_path,
            "-vn",
            "-acodec", "pcm_s16le",
            "-ar", "16000",
            "-ac", "1",
            "-f", "s16le",
            "-"
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=_NO_WINDOW)
        if res.returncode == 0 and res.stdout:
            audio = np.frombuffer(res.stdout, dtype=np.int16).astype(np.float32) / 32768.0
        else:
            with wave.open(wav_path, "rb") as wf:
                channels = wf.getnchannels()
                frames = wf.readframes(wf.getnframes())
                raw = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
                if channels > 1:
                    raw = raw.reshape(-1, channels).mean(axis=1)
                audio = raw

        total = total_duration or (len(audio) / 16000.0)

        segs, info = model.transcribe(
            audio,
            language=language,
            word_timestamps=True,
            vad_filter=True,
            vad_parameters=dict(min_silence_duration_ms=300)
        )

        out = []
        for s in segs:
            words = []
            for w in (s.words or []):
                words.append({
                    "w": w.word.strip(),
                    "s": round(w.start, 2),
                    "e": round(w.end, 2)
                })
            out.append({
                "s": round(s.start, 2),
                "e": round(s.end, 2),
                "text": s.text.strip(),
                "words": words
            })
            if progress_cb and total > 0:
                try:
                    progress_cb(min(1.0, s.end / total))
                except Exception:
                    pass

        self._log(f"Hoàn thành nhận diện: {len(out)} câu thoại.")
        return out
