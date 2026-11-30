# -*- coding: utf-8 -*-
"""Audio extraction, silence detection, noise reduction, and BGM mixing."""

import os
import re
import subprocess
import imageio_ffmpeg


def get_ffmpeg():
    return imageio_ffmpeg.get_ffmpeg_exe()


class AudioProcessor:
    def __init__(self, log_callback=None):
        self.ffmpeg = get_ffmpeg()
        self.log_cb = log_callback or (lambda msg: None)

    def _log(self, msg):
        self.log_cb(msg)

    def extract_audio(self, video_path, output_wav, sample_rate=48000):
        """Extract clean 16-bit PCM WAV audio from video."""
        self._log(f"Trích xuất âm thanh từ {os.path.basename(video_path)}...")
        cmd = [
            self.ffmpeg, "-y",
            "-i", video_path,
            "-vn",
            "-acodec", "pcm_s16le",
            "-ar", str(sample_rate),
            "-ac", "2",
            output_wav
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"Lỗi trích xuất audio: {res.stderr}")
        return output_wav

    def get_duration(self, media_path):
        """Get media duration in seconds via ffmpeg."""
        cmd = [self.ffmpeg, "-i", media_path]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        dur_match = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", res.stderr)
        if dur_match:
            h, m, s = dur_match.groups()
            return int(h) * 3600 + int(m) * 60 + float(s)
        return 0.0

    def detect_silences(self, wav_path, silence_db=-32.0, min_duration=0.32):
        """Detect silence intervals using FFmpeg silencedetect."""
        self._log(f"Phân tích khoảng lặng (ngưỡng {silence_db}dB, tối thiểu {min_duration}s)...")
        cmd = [
            self.ffmpeg, "-y",
            "-i", wav_path,
            "-af", f"silencedetect=noise={silence_db}dB:d={min_duration}",
            "-f", "null", "-"
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

        silences = []
        cur_start = None
        for line in res.stderr.splitlines():
            s_match = re.search(r"silence_start:\s*([\d\.]+)", line)
            if s_match:
                cur_start = float(s_match.group(1))

            e_match = re.search(r"silence_end:\s*([\d\.]+)\s*\|\s*silence_duration:\s*([\d\.]+)", line)
            if e_match:
                end_t = float(e_match.group(1))
                dur_t = float(e_match.group(2))
                start_t = cur_start if cur_start is not None else max(0.0, end_t - dur_t)
                silences.append((start_t, end_t, dur_t))
                cur_start = None

        self._log(f"Tìm thấy {len(silences)} khoảng lặng/ngắt nghỉ.")
        return silences

    def calculate_speech_segments(self, total_duration, silences, pad_after=0.12, pad_before=0.10, min_speech_dur=0.15):
        """
        Convert silence periods to speech cut ranges with smooth padding.
        Returns list of (start_time, end_time).
        """
        if not silences:
            return [(0.0, total_duration)]

        # Cut intervals (silence minus padding)
        removed_intervals = []
        for s_start, s_end, dur in silences:
            a = max(0.0, s_start + pad_after)
            b = max(a, s_end - pad_before)
            if b - a >= 0.15:  # Only cut if significant enough
                removed_intervals.append([a, b])

        # Merge overlapping cut intervals
        removed_intervals.sort()
        merged_cuts = []
        for a, b in removed_intervals:
            if merged_cuts and a <= merged_cuts[-1][1]:
                merged_cuts[-1][1] = max(merged_cuts[-1][1], b)
            else:
                merged_cuts.append([a, b])

        # Invert cuts to get speech intervals
        speech_segments = []
        cur = 0.0
        for ca, cb in merged_cuts:
            if ca > cur:
                speech_segments.append((cur, ca))
            cur = max(cur, cb)
        if cur < total_duration:
            speech_segments.append((cur, total_duration))

        # Filter out tiny blips
        return [(round(a, 3), round(b, 3)) for a, b in speech_segments if (b - a) >= min_speech_dur]

    def enhance_audio(self, voice_wav, output_wav, bgm_path=None, bgm_vol=0.14, loudnorm=True, voice_enhancement=True):
        """Clean voice, apply clarity EQ, mix BGM, and normalize loudness."""
        has_bgm = bool(bgm_path and os.path.exists(bgm_path))
        if not voice_enhancement and not has_bgm:
            self._log("Giữ nguyên âm thanh gốc (đã tắt xử lý giọng & nhạc nền)...")
            import shutil
            shutil.copy2(voice_wav, output_wav)
            return output_wav

        if voice_enhancement:
            self._log("Đang tối ưu hóa âm thanh (khử ồn afftdn, clarity EQ, loudnorm)...")
            # F30 studio broadcast vocal chain: Highpass 80Hz + de-noise afftdn -26dB + presence EQ + vocal compressor
            voice_filter = (
                "highpass=f=80,afftdn=nf=-26,"
                "equalizer=f=3500:t=q:w=1.2:g=2.5,"
                "acompressor=threshold=-22dB:ratio=3:attack=5:release=120:makeup=2"
            )
            norm_str = ",loudnorm=I=-14:TP=-1.5:LRA=9" if loudnorm else ""
        else:
            self._log("Giữ nguyên giọng gốc, chỉ trộn nhạc nền...")
            voice_filter = "anull"
            norm_str = ""

        if has_bgm:
            self._log(f"Trộn nhạc nền: {os.path.basename(bgm_path)} (volume: {bgm_vol * 100:.0f}%)...")
            filter_complex = (
                f"[0:a]{voice_filter}[voice];"
                f"[1:a]aloop=loop=-1:size=2e+09,volume={bgm_vol}[bgm];"
                f"[voice][bgm]amix=inputs=2:duration=first:dropout_transition=2{norm_str}[aout]"
            )
            cmd = [
                self.ffmpeg, "-y",
                "-i", voice_wav,
                "-stream_loop", "-1",
                "-i", bgm_path,
                "-filter_complex", filter_complex,
                "-map", "[aout]",
                "-ac", "2",
                "-ar", "48000",
                output_wav
            ]
        else:
            af = f"{voice_filter}{norm_str}"
            cmd = [
                self.ffmpeg, "-y",
                "-i", voice_wav,
                "-af", af,
                "-ac", "2",
                "-ar", "48000",
                output_wav
            ]

        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"Lỗi xử lý âm thanh: {res.stderr}")

        return output_wav
