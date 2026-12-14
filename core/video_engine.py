# -*- coding: utf-8 -*-
"""Video Engine: Automated silence cutting, hook stitching, dynamic zoom, subtitle burning, and FFmpeg render.

Tối ưu tốc độ (v2):
- Không còn dùng hàng trăm nhánh trim/concat trên cùng 1 input (gây đệm RAM khổng lồ, treo ở 70%).
  Thay bằng 1 bộ lọc select duy nhất / mỗi clip -> giải mã video đúng 1 lần.
- Gộp cắt ghép + zoom + phụ đề + âm thanh vào 1 lần encode duy nhất (trước đây encode 2-3 lần).
- Tự động dùng GPU encoder (NVIDIA NVENC / Intel QSV / AMD AMF) nếu có, fallback libx264.
- Giải mã phần cứng (-hwaccel auto) cho video 4K/HEVC từ điện thoại.
- Cắt âm thanh trực tiếp từ WAV theo lưới khung hình -> khớp tiếng/hình tuyệt đối.
- Hiển thị % tiến độ thực tế trong lúc render (không còn đứng yên ở 70%).
"""

import os
import re
import json
import time
import threading
import collections
import subprocess
import imageio_ffmpeg
from .audio_processor import AudioProcessor
from .transcriber import Transcriber
from .subtitle_generator import SubtitleGenerator
from .ai_gemini import GeminiClient


_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
_ENCODER_CACHE = {}
AUDIO_SR = 48000


def get_ffmpeg():
    return imageio_ffmpeg.get_ffmpeg_exe()


def _ff_escape_path(path):
    """Escape a Windows path for use inside an FFmpeg filter option value."""
    return path.replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


class VideoEngine:
    def __init__(self, settings, progress_callback=None, log_callback=None):
        self.settings = settings
        self.progress_cb = progress_callback or (lambda pct: None)
        self.log_cb = log_callback or (lambda msg: None)
        self.ffmpeg = get_ffmpeg()
        self.audio_proc = AudioProcessor(log_callback=self.log_cb)
        self.fps = self._resolve_fps()
        self._encoder = None

    def _log(self, msg):
        self.log_cb(msg)

    def _set_progress(self, pct):
        self.progress_cb(min(1.0, max(0.0, pct)))

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def _resolve_fps(self):
        try:
            f = int(round(float(self.settings.get("output_fps", 30))))
        except (TypeError, ValueError):
            f = 30
        # Audio frames must align exactly with video frames (48000 / fps integer)
        if f <= 0 or AUDIO_SR % f != 0:
            f = 30
        return f

    def get_video_info(self, video_path):
        """Get width, height (display orientation), fps, and duration of video."""
        cmd = [self.ffmpeg, "-hide_banner", "-i", video_path]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                             encoding="utf-8", errors="replace", creationflags=_NO_WINDOW)
        w, h, fps = 1080, 1920, 30.0
        dur = 0.0

        dur_match = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", res.stderr)
        if dur_match:
            hh, mm, ss = dur_match.groups()
            dur = int(hh) * 3600 + int(mm) * 60 + float(ss)

        v_match = re.search(r"Stream.*Video:.*?,\s*(\d{2,5})x(\d{2,5})", res.stderr)
        if v_match:
            w, h = int(v_match.group(1)), int(v_match.group(2))

        fps_match = re.search(r"(\d+(?:\.\d+)?)\s*fps", res.stderr)
        if fps_match:
            fps = float(fps_match.group(1))

        # Phone videos: stored landscape + rotation metadata -> displayed portrait (FFmpeg auto-rotates)
        rot = re.search(r"rotation of (-?\d+(?:\.\d+)?) degrees", res.stderr) or \
            re.search(r"rotate\s*:\s*(-?\d+)", res.stderr)
        if rot and int(round(abs(float(rot.group(1))))) % 180 == 90:
            w, h = h, w

        return {"width": w, "height": h, "fps": fps, "duration": dur}

    def _has_audio_stream(self, file_path):
        """Check if media file has an audio stream."""
        cmd = [self.ffmpeg, "-hide_banner", "-i", file_path]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                             encoding="utf-8", errors="replace", creationflags=_NO_WINDOW)
        return "Audio:" in res.stderr

    def _scale_filter(self, info, out_w, out_h):
        is_target_vertical = out_h > out_w
        is_orig_vertical = info["height"] > info["width"]
        if is_target_vertical and not is_orig_vertical:
            # 16:9 -> 9:16 center crop & scale
            return f"crop=w=trunc(ih*{out_w}/{out_h}/2)*2:h=ih,scale={out_w}:{out_h}"
        return (f"scale={out_w}:{out_h}:force_original_aspect_ratio=decrease,"
                f"pad={out_w}:{out_h}:(ow-iw)/2:(oh-ih)/2")

    def _snap(self, t):
        return round(t * self.fps) / self.fps

    def _snap_segments(self, segs, max_dur):
        """Snap cut points to the output frame grid so audio & video lengths match exactly."""
        F = self.fps
        limit = (int(max_dur * F) / F) if max_dur and max_dur > 0 else None
        out = []
        for a, b in segs:
            a = max(0.0, self._snap(a))
            b = self._snap(b)
            if limit is not None:
                b = min(b, limit)
            if b - a >= (1.0 / F) - 1e-9:
                out.append((round(a, 6), round(b, 6)))
        return out

    def _make_branch(self, video, wav, segs, scale_filter):
        frames = sum(int(round((b - a) * self.fps)) for a, b in segs)
        return {"video": video, "wav": wav, "segs": list(segs), "scale": scale_filter, "frames": frames}

    def _seek_args(self, br, pad=1.0):
        s0 = br["segs"][0][0]
        span = br["segs"][-1][1] - s0 + pad
        args = []
        if s0 > 0:
            args += ["-ss", f"{s0:.4f}"]
        args += ["-t", f"{span:.4f}"]
        return args

    def _select_expr(self, br):
        """Frame selection expression (times relative to the branch seek point, half-frame guards)."""
        s0 = br["segs"][0][0]
        hf = 0.5 / self.fps
        return "+".join(f"between(t,{a - s0 - hf:.4f},{b - s0 - hf:.4f})" for a, b in br["segs"])

    def _branch_video_filter(self, br, in_label, out_label):
        F = self.fps
        return (f"[{in_label}]fps={F},select='{self._select_expr(br)}',setpts=N/({F}*TB),"
                f"{br['scale']},setsar=1,format=yuv420p[{out_label}]")

    def _branch_audio_filter(self, br, in_label, out_label):
        spf = AUDIO_SR // self.fps
        fmt = f"aformat=sample_fmts=s16:sample_rates={AUDIO_SR}:channel_layouts=stereo"
        if in_label is None:
            return (f"anullsrc=r={AUDIO_SR}:cl=stereo,atrim=end_sample={br['frames'] * spf},"
                    f"asetpts=N/SR/TB,{fmt}[{out_label}]")
        return (f"[{in_label}]{fmt},asetnsamples=n={spf}:p=0,aselect='{self._select_expr(br)}',"
                f"asetpts=N/SR/TB[{out_label}]")

    def _zoom_intervals(self, cut_segments_dur_role):
        """Pacing-aware camera zoom: toggle only when >= 2.6s elapsed (F30 / SID215 aesthetic)."""
        out = []
        accum, last_toggle, zoomed = 0.0, 0.0, False
        for dur, role in cut_segments_dur_role:
            if role == "main":
                if (accum - last_toggle) >= 2.6:
                    zoomed = not zoomed
                    last_toggle = accum
                if zoomed:
                    if out and abs(out[-1][1] - accum) < 1e-6:
                        out[-1][1] = accum + dur
                    else:
                        out.append([accum, accum + dur])
            accum += dur
        return out

    def _write_script(self, work_dir, name, graph):
        path = os.path.join(work_dir, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(graph)
        return path

    # ---------------------------- encoders ---------------------------- #
    def _test_encoder(self, enc):
        if enc not in _ENCODER_CACHE:
            cmd = [self.ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin",
                   "-f", "lavfi", "-i", "color=c=black:s=1080x1920:d=0.2",
                   "-c:v", enc, "-f", "null", "-"]
            try:
                r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   timeout=30, creationflags=_NO_WINDOW)
                _ENCODER_CACHE[enc] = (r.returncode == 0)
            except Exception:
                _ENCODER_CACHE[enc] = False
        return _ENCODER_CACHE[enc]

    def _pick_encoder(self):
        if self._encoder:
            return self._encoder
        pref = str(self.settings.get("video_encoder", "auto")).lower()
        if pref in ("cpu", "libx264", "x264"):
            self._encoder = "libx264"
        else:
            order = {"nvenc": ["h264_nvenc"], "qsv": ["h264_qsv"], "amf": ["h264_amf"]}.get(
                pref, ["h264_nvenc", "h264_qsv", "h264_amf"])
            self._encoder = next((e for e in order if self._test_encoder(e)), "libx264")
        names = {"h264_nvenc": "GPU NVIDIA NVENC", "h264_qsv": "GPU Intel QuickSync",
                 "h264_amf": "GPU AMD AMF", "libx264": "CPU libx264"}
        self._log(f"⚡ Bộ mã hóa video: {names.get(self._encoder, self._encoder)}")
        return self._encoder

    def _encoder_args(self, enc, intermediate=False):
        q = int(self.settings.get("quality_crf", 18))
        if enc == "h264_nvenc":
            if intermediate:
                return ["-c:v", "h264_nvenc", "-preset", "p2", "-rc", "constqp", "-qp", "15", "-pix_fmt", "yuv420p"]
            return ["-c:v", "h264_nvenc", "-preset", "p5", "-tune", "hq", "-rc", "vbr", "-cq", str(q + 1),
                    "-b:v", "0", "-spatial-aq", "1", "-profile:v", "high", "-pix_fmt", "yuv420p"]
        if enc == "h264_qsv":
            return ["-c:v", "h264_qsv", "-preset", "veryfast" if intermediate else "medium",
                    "-global_quality", "16" if intermediate else str(q + 2), "-pix_fmt", "nv12"]
        if enc == "h264_amf":
            qi = 16 if intermediate else q
            return ["-c:v", "h264_amf", "-quality", "speed" if intermediate else "balanced", "-rc", "cqp",
                    "-qp_i", str(qi), "-qp_p", str(qi + 2), "-pix_fmt", "yuv420p"]
        if intermediate:
            return ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "14", "-pix_fmt", "yuv420p"]
        return ["-c:v", "libx264", "-preset", str(self.settings.get("cpu_preset", "veryfast")),
                "-crf", str(q), "-pix_fmt", "yuv420p"]

    def _hw_decode_args(self, allow=True):
        return ["-hwaccel", "auto"] if (allow and self.settings.get("hw_decode", True)) else []

    # ----------------------------- runner ----------------------------- #
    def _run_ffmpeg(self, cmd, total_dur=0.0, p0=None, p1=None):
        """Run FFmpeg, reporting real progress (out_time) mapped into [p0, p1]."""
        track = bool(total_dur and total_dur > 0 and p0 is not None and p1 is not None)
        full = [cmd[0], "-hide_banner", "-nostdin"]
        if track:
            full += ["-progress", "pipe:1", "-nostats"]
        full += cmd[1:]

        proc = subprocess.Popen(full, stdout=subprocess.PIPE if track else subprocess.DEVNULL,
                                stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                                creationflags=_NO_WINDOW)
        tail = collections.deque(maxlen=40)

        def _drain():
            for line in proc.stderr:
                tail.append(line.rstrip())

        t = threading.Thread(target=_drain, daemon=True)
        t.start()

        if track:
            last = 0.0
            for line in proc.stdout:
                line = line.strip()
                if line.startswith("out_time_us=") or line.startswith("out_time_ms="):
                    try:
                        us = int(line.split("=", 1)[1])
                    except ValueError:
                        continue
                    frac = min(1.0, max(0.0, us / 1e6 / total_dur))
                    now = time.time()
                    if now - last >= 0.5:
                        self._set_progress(p0 + (p1 - p0) * frac)
                        last = now

        proc.wait()
        t.join(timeout=5)
        return proc.returncode, "\n".join(tail)

    # ------------------------------------------------------------------ #
    # Render pipeline
    # ------------------------------------------------------------------ #
    def _build_cut_audio(self, branches, out_wav, work_dir):
        """Cut & join the voice track directly from WAV (fast, frame-exact)."""
        cmd = [self.ffmpeg, "-y"]
        parts, labels = [], []
        n_in = 0
        for k, br in enumerate(branches):
            if br["wav"] and os.path.exists(br["wav"]):
                cmd += self._seek_args(br) + ["-i", br["wav"]]
                parts.append(self._branch_audio_filter(br, f"{n_in}:a", f"a{k}"))
                n_in += 1
            else:
                parts.append(self._branch_audio_filter(br, None, f"a{k}"))
            labels.append(f"[a{k}]")
        if len(branches) > 1:
            parts.append(f"{''.join(labels)}concat=n={len(branches)}:v=0:a=1[aout]")
        else:
            parts.append(f"{labels[0]}anull[aout]")
        script = self._write_script(work_dir, "audio_graph.txt", ";\n".join(parts))
        cmd += ["-/filter_complex", script, "-map", "[aout]", "-c:a", "pcm_s16le",
                "-ar", str(AUDIO_SR), "-ac", "2", out_wav]
        code, err = self._run_ffmpeg(cmd)
        if code != 0:
            raise RuntimeError(f"Lỗi cắt ghép âm thanh: {err}")
        return out_wav

    def _post_filters(self, in_label, out_w, out_h, zoom_intervals, ass_path):
        """Zoom overlay + subtitle burn applied on the joined timeline."""
        parts = []
        cur = in_label
        if zoom_intervals:
            hf = 0.5 / self.fps
            expr = "+".join(f"between(t,{a - hf:.4f},{b - hf:.4f})" for a, b in zoom_intervals)
            parts.append(f"[{cur}]split=2[zb][zs]")
            parts.append(f"[zs]crop=trunc(iw/1.08/2)*2:trunc(ih/1.08/2)*2,scale={out_w}:{out_h},setsar=1[zz]")
            parts.append(f"[zb][zz]overlay=0:0:enable='{expr}':format=yuv420[vzoom]")
            cur = "vzoom"
        if ass_path and os.path.exists(ass_path):
            fonts_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "fonts")
            opt = f"filename='{_ff_escape_path(ass_path)}'"
            if os.path.exists(fonts_dir):
                opt += f":fontsdir='{_ff_escape_path(fonts_dir)}'"
            parts.append(f"[{cur}]ass={opt}[vsub]")
            cur = "vsub"
        parts.append(f"[{cur}]format=yuv420p[vout]")
        return parts

    def _render_video(self, branches, audio_wav, ass_path, out_path, out_w, out_h,
                      zoom_intervals, work_dir, p0=0.75, p1=0.99):
        """Final render with automatic fallbacks (GPU -> CPU, then without subtitles)."""
        total_dur = sum(br["frames"] for br in branches) / self.fps
        enc = self._pick_encoder()
        attempts = [(enc, True, ass_path)]
        if enc != "libx264" or self.settings.get("hw_decode", True):
            attempts.append(("libx264", False, ass_path))
        if ass_path:
            attempts.append(("libx264", False, None))

        last_err = ""
        for i, (a_enc, a_hw, a_ass) in enumerate(attempts):
            if i > 0:
                self._log(f"⚠ Thử lại chế độ tương thích ({a_enc}{', không phụ đề' if not a_ass else ''})...")
            try:
                if len(branches) <= 3:
                    code, last_err = self._render_direct(branches, audio_wav, a_ass, out_path, out_w, out_h,
                                                         zoom_intervals, work_dir, a_enc, a_hw, total_dur, p0, p1)
                else:
                    code, last_err = self._render_two_stage(branches, audio_wav, a_ass, out_path, out_w, out_h,
                                                            zoom_intervals, work_dir, a_enc, a_hw, total_dur, p0, p1)
            except RuntimeError as e:
                code, last_err = 1, str(e)
            if code == 0 and os.path.exists(out_path) and os.path.getsize(out_path) > 0:
                return out_path
        raise RuntimeError(f"Lỗi render video cuối cùng: {last_err}")

    def _render_direct(self, branches, audio_wav, ass_path, out_path, out_w, out_h,
                       zoom_intervals, work_dir, enc, hw, total_dur, p0, p1):
        """One single decode + encode pass: cut, zoom, subtitles and audio all at once."""
        cmd = [self.ffmpeg, "-y"]
        parts, labels = [], []
        for k, br in enumerate(branches):
            cmd += self._hw_decode_args(hw) + self._seek_args(br) + ["-i", br["video"]]
            parts.append(self._branch_video_filter(br, f"{k}:v", f"v{k}"))
            labels.append(f"[v{k}]")
        audio_idx = len(branches)
        cmd += ["-i", audio_wav]

        if len(branches) > 1:
            parts.append(f"{''.join(labels)}concat=n={len(branches)}:v=1:a=0[vcat]")
        else:
            parts.append(f"{labels[0]}null[vcat]")
        parts += self._post_filters("vcat", out_w, out_h, zoom_intervals, ass_path)

        script = self._write_script(work_dir, "video_graph.txt", ";\n".join(parts))
        cmd += ["-/filter_complex", script, "-map", "[vout]", "-map", f"{audio_idx}:a:0"]
        cmd += self._encoder_args(enc) + ["-r", str(self.fps),
                                          "-c:a", "aac", "-b:a", "192k", "-shortest",
                                          "-movflags", "+faststart", out_path]
        return self._run_ffmpeg(cmd, total_dur, p0, p1)

    def _render_two_stage(self, branches, audio_wav, ass_path, out_path, out_w, out_h,
                          zoom_intervals, work_dir, enc, hw, total_dur, p0, p1):
        """Many clips: render each clip's cuts separately (1 decoder at a time), then join + finish."""
        mid = p0 + (p1 - p0) * 0.6
        done = 0.0
        list_path = os.path.join(work_dir, "branches.txt")
        lines = []
        for k, br in enumerate(branches):
            dur_k = br["frames"] / self.fps
            bp0 = p0 + (mid - p0) * (done / total_dur)
            bp1 = p0 + (mid - p0) * ((done + dur_k) / total_dur)
            part_path = os.path.join(work_dir, f"branch_{k:03d}.mp4")
            cmd = [self.ffmpeg, "-y"] + self._hw_decode_args(hw) + self._seek_args(br) + ["-i", br["video"]]
            cmd += ["-filter_complex", self._branch_video_filter(br, "0:v", "vout"), "-map", "[vout]", "-an"]
            cmd += self._encoder_args(enc, intermediate=True) + ["-r", str(self.fps), part_path]
            self._log(f"  [🎞 {k + 1}/{len(branches)}] Cắt ghép {os.path.basename(br['video'])} ({dur_k:.1f}s)...")
            code, err = self._run_ffmpeg(cmd, dur_k, bp0, bp1)
            if code != 0:
                return code, err
            lines.append(f"file '{part_path.replace(chr(92), '/')}'")
            done += dur_k
        with open(list_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")

        F = self.fps
        parts = [f"[0:v]setpts=N/({F}*TB)[vcat]"]
        parts += self._post_filters("vcat", out_w, out_h, zoom_intervals, ass_path)
        script = self._write_script(work_dir, "video_graph.txt", ";\n".join(parts))
        cmd = [self.ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", list_path, "-i", audio_wav,
               "-/filter_complex", script, "-map", "[vout]", "-map", "1:a:0"]
        cmd += self._encoder_args(enc) + ["-r", str(F), "-c:a", "aac", "-b:a", "192k", "-shortest",
                                          "-movflags", "+faststart", out_path]
        self._log("  [🎬] Ghép nối + zoom + phụ đề + âm thanh (1 lần encode)...")
        return self._run_ffmpeg(cmd, total_dur, mid, p1)

    def _finish_audio(self, branches, work_dir):
        cut_audio_wav = os.path.join(work_dir, "cut_audio.wav")
        self._build_cut_audio(branches, cut_audio_wav, work_dir)

        bgm_path = self.settings.get("bgm_path", "")
        use_bgm = self.settings.get("bgm_enabled", False) and bool(bgm_path) and os.path.exists(bgm_path)
        bgm_vol = float(self.settings.get("bgm_volume", 0.14))
        enhanced_audio_wav = os.path.join(work_dir, "enhanced_audio.wav")
        self.audio_proc.enhance_audio(
            voice_wav=cut_audio_wav,
            output_wav=enhanced_audio_wav,
            bgm_path=bgm_path if use_bgm else None,
            bgm_vol=bgm_vol,
            loudnorm=self.settings.get("loudnorm", True),
            voice_enhancement=self.settings.get("voice_enhancement", True)
        )
        return enhanced_audio_wav

    # ------------------------------------------------------------------ #
    # Projects
    # ------------------------------------------------------------------ #
    def process_project(self, input_videos, output_dir):
        """
        Main pipeline:
        - By default ("tech_review_studio"), runs StudioEngine to produce the exact
          Tech Review Studio style (rounded window 1000x820, blurred dark-vignette background,
          2-line Hook + flash, persistent Header pill + 2-color product name, glass cards + icons,
          sound-demo spectrum, TỔNG KẾT checklist, price pop, pulsing-heart CTA, pop-up captions,
          HDR->SDR Hable tonemapping, and studio voice + synthesized SFX).
        - If "fullscreen_fast" is selected, runs the fast full-screen cut + subtitle pipeline.
        """
        edit_style = str(self.settings.get("edit_style", "tech_review_studio")).lower()
        if edit_style != "fullscreen_fast":
            from .studio_engine import StudioEngine
            studio = StudioEngine(
                self.settings,
                progress_callback=self.progress_cb,
                log_callback=self.log_cb
            )
            return studio.process_project(input_videos, output_dir)

        t_start = time.time()
        os.makedirs(output_dir, exist_ok=True)
        work_dir = os.path.join(output_dir, "_temp_work")
        os.makedirs(work_dir, exist_ok=True)

        self._set_progress(0.05)
        self._log(f"Bắt đầu xử lý {len(input_videos)} video đầu vào...")

        ar_setting = self.settings.get("aspect_ratio", "9:16")
        if ar_setting == "9:16":
            out_w, out_h = 1080, 1920
        elif ar_setting == "16:9":
            out_w, out_h = 1920, 1080
        elif ar_setting == "1:1":
            out_w, out_h = 1080, 1080
        else:
            first_info = self.get_video_info(input_videos[0])
            out_w = (first_info["width"] // 2) * 2
            out_h = (first_info["height"] // 2) * 2

        if len(input_videos) > 1:
            result = self._process_multi_clip_project(input_videos, output_dir, work_dir, out_w, out_h, ar_setting)
        else:
            result = self._process_single_clip_project(input_videos[0], output_dir, work_dir, out_w, out_h, ar_setting)
        mins, secs = divmod(int(time.time() - t_start), 60)
        self._log(f"⏱ Tổng thời gian xử lý: {mins} phút {secs} giây")
        return result

    def _process_single_clip_project(self, primary_video, output_dir, work_dir, out_w, out_h, ar_setting):
        """Standard processing for single raw video clip."""
        v_info = self.get_video_info(primary_video)
        total_duration = v_info["duration"]
        self._log(f"Video chính: {os.path.basename(primary_video)} ({v_info['width']}x{v_info['height']}, {total_duration:.1f}s)")

        # Step 2: Extract audio
        self._set_progress(0.10)
        raw_wav = os.path.join(work_dir, "audio_orig.wav")
        self.audio_proc.extract_audio(primary_video, raw_wav, sample_rate=AUDIO_SR)

        # Step 3: Transcribe with Whisper
        self._set_progress(0.15)
        transcriber = Transcriber(
            model_size=self.settings.get("whisper_model", "small"),
            status_callback=self._log,
            device=self.settings.get("whisper_device", "auto")
        )
        transcript_segments = transcriber.transcribe_wav(
            raw_wav, language="vi",
            progress_cb=lambda f: self._set_progress(0.15 + 0.25 * f), total_duration=total_duration
        )

        transcript_json_path = os.path.join(output_dir, "transcript.json")
        with open(transcript_json_path, "w", encoding="utf-8") as f:
            json.dump(transcript_segments, f, ensure_ascii=False, indent=2)

        # Step 4: AI Script Analysis (Gemini Pro or Fallback)
        self._set_progress(0.40)
        gemini_key = self.settings.get("gemini_api_key", "").strip()
        gemini_model = self.settings.get("gemini_model", "Gemini 3.8 Flash (Google API Key - Khuyên dùng)")
        gemini_client = GeminiClient(gemini_key, gemini_model)

        edit_script = str(self.settings.get("edit_script", "")).strip()
        use_ai_voice = bool(self.settings.get("edit_ai_voice_enabled", False))

        if gemini_key and self.settings.get("enable_gemini", True):
            self._log(f"Đang phân tích kịch bản bằng Gemini AI ({gemini_model})...")
            ai_data = gemini_client.analyze_script(transcript_segments, user_context=edit_script)
        else:
            self._log("Chưa cấu hình Gemini API Key -> Dùng AI nhận diện thông minh nội bộ...")
            ai_data = gemini_client._fallback_analysis(transcript_segments)

        # Step 5: Silence Detection & Cut Plan
        self._set_progress(0.50)
        if self.settings.get("cut_silence", True):
            s_db = float(self.settings.get("silence_db", -34.0))
            s_dur = float(self.settings.get("silence_min_dur", 0.35))
            s_pad = float(self.settings.get("silence_pad", 0.14))
            silences = self.audio_proc.detect_silences(raw_wav, silence_db=s_db, min_duration=s_dur)
            speech_ranges = self.audio_proc.calculate_speech_segments(
                total_duration, silences, pad_after=s_pad, pad_before=s_pad * 0.8
            )
        else:
            speech_ranges = [(0.0, total_duration)]
        speech_ranges = self._snap_segments(speech_ranges, total_duration)
        if not speech_ranges:
            speech_ranges = self._snap_segments([(0.0, total_duration)], total_duration)

        # Step 6: Viral Hook Integration
        cut_segments = []  # list of (start, end, role)
        hook_seg = None
        hook_info = ai_data.get("hook") if isinstance(ai_data, dict) else None
        if self.settings.get("create_hook", True) and isinstance(hook_info, dict) and hook_info.get("start") is not None:
            try:
                h_start = float(hook_info["start"])
                h_end = float(hook_info.get("end", h_start + self.settings.get("hook_duration", 3.8)))
                h_end = min(total_duration, max(h_start + 1.5, h_end))
                snapped = self._snap_segments([(h_start, h_end)], total_duration)
                if snapped:
                    hook_seg = snapped[0]
                    self._log(f"Đã tạo Viral Hook (0.00s -> {hook_seg[1] - hook_seg[0]:.2f}s): {hook_info.get('text', '')}")
                    cut_segments.append((hook_seg[0], hook_seg[1], "hook"))
            except (TypeError, ValueError):
                hook_seg = None

        for a, b in speech_ranges:
            cut_segments.append((a, b, "main"))

        # Step 7: Remap Subtitles onto Output Timeline
        self._set_progress(0.55)
        remapped_subtitles = self._remap_subtitles(transcript_segments, cut_segments)
        base_name = os.path.splitext(os.path.basename(primary_video))[0]
        timeline_dur = sum(b - a for a, b, r in cut_segments)

        # Optional AI Voiceover & Script-Aligned Timeline
        ai_voice_wav = None
        if edit_script and use_ai_voice:
            from .ai_video_generator import AIVideoGenerator
            self._log("🎙️ Đang tạo giọng AI đọc theo lời thoại & bối cảnh đã nhập...")
            ai_gen = AIVideoGenerator(self.settings, log_callback=self._log)
            ai_raw = os.path.join(work_dir, "edit_ai_voice.wav")
            ai_voice_wav, ai_dur, ai_subs = ai_gen._generate_voiceover(
                edit_script,
                ai_raw,
                voice_id=str(self.settings.get("edit_ai_voice", "vi-VN-HoaiMyNeural")),
                rate_str=str(self.settings.get("edit_ai_voice_rate", "+12%")),
                voice_enabled=True,
            )
            remapped_subtitles = [{"s": sc["s"], "e": sc["e"], "text": sc["text"], "words": []} for sc in ai_subs]
            target_dur = ai_dur + 0.4
            speech_ranges = self._fit_ranges_to_duration(speech_ranges, target_dur)
            hook_seg = None
            cut_segments = [(a, b, "main") for a, b in speech_ranges]
            timeline_dur = sum(b - a for a, b, _ in cut_segments)
            self._log(f"✂ Đã căn chỉnh video theo lời thoại AI ({timeline_dur:.1f}s, {len(remapped_subtitles)} phụ đề).")

        # Step 8: Generate Styled ASS Subtitle file
        ass_file = os.path.join(work_dir, "subtitles.ass")
        sub_gen = SubtitleGenerator(
            style=self.settings.get("subtitle_style", "tiktok_yellow"),
            position=self.settings.get("subtitle_pos", "bottom"),
            font_name="Segoe UI Black"
        )
        highlights = (ai_data.get("highlights") or []) if isinstance(ai_data, dict) else []
        sub_gen.generate_ass(
            segments=remapped_subtitles,
            output_path=ass_file,
            width=out_w,
            height=out_h,
            highlights=highlights,
            total_duration=timeline_dur,
            ai_data=ai_data,
            base_name=base_name
        )

        # Step 9: Build render plan
        scale = self._scale_filter(v_info, out_w, out_h)
        branches = []
        if hook_seg:
            branches.append(self._make_branch(primary_video, raw_wav, [hook_seg], scale))
        branches.append(self._make_branch(primary_video, raw_wav, speech_ranges, scale))

        zoom_iv = self._zoom_intervals([(b - a, r) for a, b, r in cut_segments]) \
            if self.settings.get("dynamic_zoom", True) else []

        # Step 10: Cut voice track + enhance audio & mix BGM (audio only -> fast)
        self._set_progress(0.62)
        if ai_voice_wav and os.path.exists(ai_voice_wav):
            enhanced_audio_wav = os.path.join(work_dir, "audio_ai_enhanced.wav")
            bgm_path = self.settings.get("bgm_path") if self.settings.get("bgm_enabled", False) else None
            self.audio_proc.enhance_audio(
                voice_wav=ai_voice_wav,
                output_wav=enhanced_audio_wav,
                bgm_path=bgm_path,
                bgm_vol=float(self.settings.get("bgm_volume", 0.14)),
                loudnorm=True,
                voice_enhancement=True,
            )
        else:
            self._log(f"Đang cắt ghép âm thanh ({len(speech_ranges)} đoạn, thời lượng mới {timeline_dur:.1f}s) & tối ưu giọng nói...")
            enhanced_audio_wav = self._finish_audio(branches, work_dir)

        # Step 11: Single-pass final render
        self._set_progress(0.70)
        final_video_name = f"{base_name}_edited_{ar_setting.replace(':', 'x')}.mp4"
        final_output_path = os.path.join(output_dir, final_video_name)
        has_subs = bool(remapped_subtitles) and self.settings.get("generate_subtitles", True)
        self._log(f"Đang render thành phẩm (cắt + zoom + phụ đề + âm thanh trong 1 lần): {final_video_name} "
                  f"(Có phụ đề: {'Có' if has_subs else 'Không'})...")
        self._render_video(branches, enhanced_audio_wav, ass_file if has_subs else None, final_output_path,
                           out_w, out_h, zoom_iv, work_dir, p0=0.70, p1=0.99)

        # Step 12: Export SEO Guide
        self._export_seo_guide(ai_data, output_dir, base_name)

        self._set_progress(1.0)
        self._log(f"🎉 XUẤT VIDEO HOÀN TẤT: {final_output_path}")
        return final_output_path

    def _process_multi_clip_project(self, input_videos, output_dir, work_dir, out_w, out_h, ar_setting):
        """Intelligently analyze, sequence, and edit multiple video clips according to overall context."""
        self._log(f"🎬 KÍCH HOẠT CHẾ ĐỘ DỰNG ĐA CLIP THEO BỐI CẢNH CHUNG ({len(input_videos)} video)...")

        clips_info = []
        transcriber = Transcriber(
            model_size=self.settings.get("whisper_model", "small"),
            status_callback=self._log,
            device=self.settings.get("whisper_device", "auto")
        )

        n = len(input_videos)
        for idx, v_path in enumerate(input_videos):
            info = self.get_video_info(v_path)
            self._log(f"  [🔍 Clip {idx+1}/{n}] Phân tích {os.path.basename(v_path)} ({info['width']}x{info['height']}, {info['duration']:.1f}s)...")
            self._set_progress(0.05 + 0.35 * (idx / n))

            clip_audio = os.path.join(work_dir, f"clip_{idx:02d}_audio.wav")
            has_audio = self._has_audio_stream(v_path)
            segments = []
            if has_audio:
                self.audio_proc.extract_audio(v_path, clip_audio, sample_rate=AUDIO_SR)
                segments = transcriber.transcribe_wav(clip_audio, language="vi")

            has_speech = len(segments) > 0 and sum(s["e"] - s["s"] for s in segments) >= 1.2
            clip_text = " ".join(s["text"] for s in segments)

            if has_speech and self.settings.get("cut_silence", True):
                s_db = float(self.settings.get("silence_db", -34.0))
                s_dur = float(self.settings.get("silence_min_dur", 0.35))
                s_pad = float(self.settings.get("silence_pad", 0.14))
                silences = self.audio_proc.detect_silences(clip_audio, silence_db=s_db, min_duration=s_dur)
                clip_cuts = self.audio_proc.calculate_speech_segments(
                    info["duration"], silences, pad_after=s_pad, pad_before=s_pad * 0.8
                )
            elif has_speech:
                clip_cuts = [(0.0, info["duration"])]
            else:
                b_dur = min(info["duration"], 4.5)
                b_start = 0.5 if info["duration"] > 3.0 else 0.0
                b_dur = min(b_dur, info["duration"] - b_start)
                clip_cuts = [(b_start, b_start + b_dur)]
                self._log(f"    ⭐ Nhận diện cảnh quay cận cảnh / B-roll không lời thoại: giữ lại đoạn {b_dur:.1f}s sắc nét nhất")
            clip_cuts = self._snap_segments(clip_cuts, info["duration"])

            clips_info.append({
                "clip_id": idx,
                "name": os.path.basename(v_path),
                "path": v_path,
                "wav": clip_audio if has_audio else None,
                "scale": self._scale_filter(info, out_w, out_h),
                "duration": info["duration"],
                "has_audio": has_audio,
                "has_speech": has_speech,
                "transcript_text": clip_text,
                "segments": segments,
                "speech_cuts": clip_cuts
            })

        all_transcripts_debug = []
        for c in clips_info:
            for s in c["segments"]:
                all_transcripts_debug.append({"clip": c["name"], **s})
        with open(os.path.join(output_dir, "transcript_all_clips.json"), "w", encoding="utf-8") as f:
            json.dump(all_transcripts_debug, f, ensure_ascii=False, indent=2)

        # 2. AI Contextual Sequencing
        self._set_progress(0.40)
        gemini_key = self.settings.get("gemini_api_key", "").strip()
        gemini_model = self.settings.get("gemini_model", "Gemini 3.8 Flash (Google API Key - Khuyên dùng)")
        gemini_client = GeminiClient(gemini_key, gemini_model)

        edit_script = str(self.settings.get("edit_script", "")).strip()
        use_ai_voice = bool(self.settings.get("edit_ai_voice_enabled", False))
        self._log(f"🧠 Gemini AI ({gemini_model}) đang phân tích bối cảnh chung của {len(clips_info)} video...")
        ai_data = gemini_client.analyze_multi_clip_script(clips_info, user_context=edit_script)
        if not isinstance(ai_data, dict):
            ai_data = {}

        ordered_ids = ai_data.get("clip_order") or [c["clip_id"] for c in clips_info]
        clean_ids = []
        for cid in ordered_ids:
            try:
                cid = int(cid)
            except (TypeError, ValueError):
                continue
            if 0 <= cid < len(clips_info) and cid not in clean_ids:
                clean_ids.append(cid)
        for c in clips_info:
            if c["clip_id"] not in clean_ids:
                clean_ids.append(c["clip_id"])
        ordered_ids = clean_ids

        ordered_names = [clips_info[i]["name"] for i in ordered_ids]
        self._log(f"🎬 Kịch bản kể chuyện tối ưu: {' ➔ '.join(ordered_names)}")
        if ai_data.get("story_summary"):
            self._log(f"  [+] Bối cảnh chung: {ai_data['story_summary']}")

        # 3. Assemble Cut List + render branches
        self._set_progress(0.55)
        cut_segments = []  # list of (clip_idx, start, end, role)
        branches = []

        hook_info = ai_data.get("hook") or {}
        if self.settings.get("create_hook", True) and isinstance(hook_info, dict) \
                and hook_info.get("clip_id") is not None and hook_info.get("start") is not None:
            try:
                h_cid = int(hook_info["clip_id"])
                if 0 <= h_cid < len(clips_info):
                    c = clips_info[h_cid]
                    h_start = float(hook_info["start"])
                    h_end = float(hook_info.get("end", h_start + self.settings.get("hook_duration", 3.8)))
                    h_end = min(c["duration"], max(h_start + 1.5, h_end))
                    snapped = self._snap_segments([(h_start, h_end)], c["duration"])
                    if snapped:
                        ha, hb = snapped[0]
                        self._log(f"🎯 Đã nhặt Viral Hook mở đầu từ {c['name']}: \"{hook_info.get('text', '')}\"")
                        cut_segments.append((h_cid, ha, hb, "hook"))
                        branches.append(self._make_branch(c["path"], c["wav"], [(ha, hb)], c["scale"]))
            except (TypeError, ValueError):
                pass

        for cid in ordered_ids:
            c = clips_info[cid]
            if not c["speech_cuts"]:
                continue
            for ca, cb in c["speech_cuts"]:
                cut_segments.append((cid, ca, cb, "main"))
            branches.append(self._make_branch(c["path"], c["wav"], c["speech_cuts"], c["scale"]))

        if not branches:
            raise RuntimeError("Không tìm thấy đoạn video hợp lệ nào để dựng.")

        timeline_dur = sum(cb - ca for cid, ca, cb, role in cut_segments)

        # 4. Remap Subtitles
        self._set_progress(0.58)
        remapped_subtitles = self._remap_subtitles_multi(clips_info, cut_segments)

        # Optional AI Voiceover & Script-Aligned Timeline (Multi-clip)
        ai_voice_wav = None
        if edit_script and use_ai_voice:
            from .ai_video_generator import AIVideoGenerator
            self._log("🎙️ Đang tạo giọng AI đọc theo lời thoại & bối cảnh đã nhập (đa clip)...")
            ai_gen = AIVideoGenerator(self.settings, log_callback=self._log)
            ai_raw = os.path.join(work_dir, "edit_ai_voice_multi.wav")
            ai_voice_wav, ai_dur, ai_subs = ai_gen._generate_voiceover(
                edit_script,
                ai_raw,
                voice_id=str(self.settings.get("edit_ai_voice", "vi-VN-HoaiMyNeural")),
                rate_str=str(self.settings.get("edit_ai_voice_rate", "+12%")),
                voice_enabled=True,
            )
            remapped_subtitles = [{"s": sc["s"], "e": sc["e"], "text": sc["text"], "words": []} for sc in ai_subs]
            target_dur = ai_dur + 0.4
            branches, cut_segments = self._fit_multi_branches(clips_info, ordered_ids, target_dur)
            timeline_dur = sum(cb - ca for cid, ca, cb, role in cut_segments)
            self._log(f"✂ Đã đồng bộ đa clip theo giọng đọc AI ({timeline_dur:.1f}s, {len(remapped_subtitles)} phụ đề).")

        parent_folder = os.path.basename(os.path.dirname(input_videos[0]))
        base_name = f"{parent_folder}_merged" if parent_folder and parent_folder.lower() not in {"desktop", "downloads"} else "video_merged"

        # 5. Generate Subtitles ASS
        ass_file = os.path.join(work_dir, "subtitles.ass")
        sub_gen = SubtitleGenerator(
            style=self.settings.get("subtitle_style", "tiktok_yellow"),
            position=self.settings.get("subtitle_pos", "bottom"),
            font_name="Segoe UI Black"
        )
        highlights = (ai_data.get("highlights") or []) if isinstance(ai_data, dict) else []
        sub_gen.generate_ass(
            segments=remapped_subtitles,
            output_path=ass_file,
            width=out_w,
            height=out_h,
            highlights=highlights,
            total_duration=timeline_dur,
            ai_data=ai_data,
            base_name=base_name
        )

        zoom_iv = self._zoom_intervals([(cb - ca, role) for cid, ca, cb, role in cut_segments]) \
            if self.settings.get("dynamic_zoom", True) else []

        # 6. Audio: cut voice track + enhance & mix BGM
        self._set_progress(0.62)
        if ai_voice_wav and os.path.exists(ai_voice_wav):
            enhanced_audio_wav = os.path.join(work_dir, "audio_ai_enhanced_multi.wav")
            bgm_path = self.settings.get("bgm_path") if self.settings.get("bgm_enabled", False) else None
            self.audio_proc.enhance_audio(
                voice_wav=ai_voice_wav,
                output_wav=enhanced_audio_wav,
                bgm_path=bgm_path,
                bgm_vol=float(self.settings.get("bgm_volume", 0.14)),
                loudnorm=True,
                voice_enhancement=True,
            )
        else:
            self._log(f"Đang cắt ghép âm thanh {len(cut_segments)} đoạn (thời lượng mới {timeline_dur:.1f}s) & tối ưu giọng nói...")
            enhanced_audio_wav = self._finish_audio(branches, work_dir)

        # 7. Render
        self._set_progress(0.70)
        final_video_name = f"{base_name}_edited_{ar_setting.replace(':', 'x')}.mp4"
        final_output_path = os.path.join(output_dir, final_video_name)
        has_subs = bool(remapped_subtitles) and self.settings.get("generate_subtitles", True)
        self._log(f"Đang render cắt ghép các đoạn video theo kịch bản: {final_video_name} "
                  f"(Có phụ đề: {'Có' if has_subs else 'Không'})...")
        self._render_video(branches, enhanced_audio_wav, ass_file if has_subs else None, final_output_path,
                           out_w, out_h, zoom_iv, work_dir, p0=0.70, p1=0.99)

        # 8. SEO Guide
        self._export_seo_guide(ai_data, output_dir, base_name)

        self._set_progress(1.0)
        self._log(f"🎉 XUẤT VIDEO HOÀN TẤT: {final_output_path}")
        return final_output_path

    def _fit_ranges_to_duration(self, ranges, target_dur):
        """Trim or repeat cut ranges so total duration matches AI voiceover cleanly."""
        if not ranges or target_dur <= 0.5:
            return ranges
        out = []
        acc = 0.0
        idx = 0
        while acc < target_dur - 0.05 and idx < 200:
            a, b = ranges[idx % len(ranges)]
            seg_d = b - a
            if seg_d <= 0.05:
                idx += 1
                continue
            rem = target_dur - acc
            if seg_d <= rem:
                out.append((a, b))
                acc += seg_d
            else:
                nb = self._snap(a + rem)
                if nb > a + 0.1:
                    out.append((a, nb))
                    acc += (nb - a)
                break
            idx += 1
        return out or ranges

    def _fit_multi_branches(self, clips_info, ordered_ids, target_dur):
        """Build multi-clip branches trimmed/repeated cleanly to match AI voiceover duration."""
        branches = []
        cut_segments = []
        acc = 0.0
        loop_idx = 0
        valid_ids = [cid for cid in ordered_ids if clips_info[cid]["speech_cuts"]]
        if not valid_ids:
            return branches, cut_segments
        while acc < target_dur - 0.05 and loop_idx < 40:
            for cid in valid_ids:
                if acc >= target_dur - 0.05:
                    break
                c = clips_info[cid]
                rem = target_dur - acc
                fitted = self._fit_ranges_to_duration(c["speech_cuts"], min(rem, sum(b - a for a, b in c["speech_cuts"])))
                if not fitted:
                    continue
                for ca, cb in fitted:
                    cut_segments.append((cid, ca, cb, "main"))
                    acc += (cb - ca)
                branches.append(self._make_branch(c["path"], c["wav"], fitted, c["scale"]))
            loop_idx += 1
        return branches, cut_segments

    def _remap_subtitles(self, original_segments, cut_segments):
        """Map speech timestamps from original cuts into the contiguous final timeline."""
        remapped = []
        out_time_cursor = 0.0

        for ca, cb, role in cut_segments:
            seg_dur = cb - ca
            # Find all words/segments that fall inside this cut
            for s in original_segments:
                if s["e"] <= ca or s["s"] >= cb:
                    continue
                # Overlaps
                new_s = max(0.0, s["s"] - ca) + out_time_cursor
                new_e = min(seg_dur, s["e"] - ca) + out_time_cursor
                if new_e - new_s >= 0.15:
                    remapped_words = []
                    for w in s.get("words", []):
                        if w["e"] <= ca or w["s"] >= cb:
                            continue
                        ws = max(0.0, w["s"] - ca) + out_time_cursor
                        we = min(seg_dur, w["e"] - ca) + out_time_cursor
                        remapped_words.append({"w": w["w"], "s": round(ws, 2), "e": round(we, 2)})

                    remapped.append({
                        "s": round(new_s, 2),
                        "e": round(new_e, 2),
                        "text": s["text"],
                        "words": remapped_words
                    })

            out_time_cursor += seg_dur

        return remapped

    def _remap_subtitles_multi(self, clips_info, cut_segments):
        """Map speech timestamps from multi-clip cuts into contiguous final timeline."""
        remapped = []
        out_time_cursor = 0.0

        for cid, ca, cb, role in cut_segments:
            seg_dur = cb - ca
            if 0 <= cid < len(clips_info):
                c = clips_info[cid]
                clip_segments = c.get("segments", [])
                for s in clip_segments:
                    if s["e"] <= ca or s["s"] >= cb:
                        continue
                    new_s = max(0.0, s["s"] - ca) + out_time_cursor
                    new_e = min(seg_dur, s["e"] - ca) + out_time_cursor
                    if new_e - new_s >= 0.15:
                        remapped_words = []
                        for w in s.get("words", []):
                            if w["e"] <= ca or w["s"] >= cb:
                                continue
                            ws = max(0.0, w["s"] - ca) + out_time_cursor
                            we = min(seg_dur, w["e"] - ca) + out_time_cursor
                            remapped_words.append({"w": w["w"], "s": round(ws, 2), "e": round(we, 2)})

                        remapped.append({
                            "s": round(new_s, 2),
                            "e": round(new_e, 2),
                            "text": s["text"],
                            "words": remapped_words
                        })

            out_time_cursor += seg_dur

        return remapped

    def _export_seo_guide(self, ai_data, output_dir, base_name):
        """Export TikTok / Reels SEO and Publishing Guide in Markdown format."""
        if not isinstance(ai_data, dict):
            ai_data = {}
        seo = ai_data.get("seo") or {}
        if not isinstance(seo, dict):
            seo = {}
        titles = seo.get("titles") or []
        caption = seo.get("caption") or ""
        raw_hashtags = seo.get("hashtags") or []
        hashtags = " ".join(raw_hashtags) if isinstance(raw_hashtags, list) else str(raw_hashtags)
        hook = ai_data.get("hook") or {}
        if not isinstance(hook, dict):
            hook = {}

        guide_content = f"""# 🎬 HƯỚNG DẪN ĐĂNG VIDEO & SEO TIKTOK / SHORTS
**Dự án:** `{base_name}`

---

### 🔥 1. TIÊU ĐỀ GIẬT TÍT ĐỀ XUẤT (Chọn 1 trong các tiêu đề sau)
{chr(10).join(f"- **{t}**" for t in titles) if titles else "- Review Trải Nghiệm Thực Tế Cực Đỉnh!"}

---

### 🪝 2. VIRAL HOOK (3-4 GIÂY ĐẦU TIÊN)
- **Nội dung:** "{hook.get('text', 'Đoạn cao trào mở đầu video')}"
- **Lý do:** {hook.get('reason', 'Giữ chân người xem trong 3 giây vàng của thuật toán TikTok/Reels')}

---

### 📝 3. NỘI DUNG CAPTION ĐĂNG BÀI
```text
{caption}

{hashtags}
```

---

### 💡 4. MẸO TĂNG TƯƠNG TÁC (TIPS FOR MAXIMUM REACH)
1. **Khung giờ vàng đăng video:**
   - Trưa: 11h30 - 13h00
   - Tối: 19h30 - 21h30
2. **Comment ghim:**
   - Ghim 1 câu hỏi gây tranh luận hoặc link sản phẩm để kích thích người xem để lại bình luận.
3. **Ảnh bìa (Thumbnail):**
   - Chọn frame ở giây thứ 1-2 có text to rõ, biểu cảm ngạc nhiên.
"""
        guide_path = os.path.join(output_dir, "TIKTOK_SEO_GUIDE.md")
        with open(guide_path, "w", encoding="utf-8") as f:
            f.write(guide_content)
        self._log(f"Đã tạo file hướng dẫn SEO: {os.path.basename(guide_path)}")
