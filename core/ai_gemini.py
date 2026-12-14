# -*- coding: utf-8 -*-
"""Gemini AI Client supporting direct Antigravity session linking (Gemini 3.8 Flash & Gemini 4 Argon) and Google API Key."""

import json
import re
import os
import subprocess
import requests

AGENTAPI_BAT = r"C:\Users\ADMIN\.gemini\antigravity\bin\agentapi.bat"


class GeminiClient:
    def __init__(self, api_key="", model="Gemini 3.8 Flash (Antigravity Linked)"):
        self.api_key = api_key.strip()
        self.model = model.strip() or "Gemini 3.8 Flash (Antigravity Linked)"
        self.base_url = "https://generativelanguage.googleapis.com/v1beta/models"

    def is_antigravity_mode(self):
        return "Antigravity" in self.model

    def _resolve_api_model(self):
        """Map user selection to valid Google Generative Language API model names."""
        m = self.model.lower()
        if "2.5-pro" in m or "argon" in m or "4" in m:
            return "gemini-2.5-pro"
        if "2.5-flash" in m or "3.8" in m:
            return "gemini-2.5-flash"
        if "3.5" in m or "lite" in m:
            return "gemini-2.5-flash"
        return "gemini-2.5-flash"

    def _candidate_api_models(self):
        primary = self._resolve_api_model()
        candidates = [primary]
        for fb in [
            "gemini-2.5-flash",
            "gemini-2.0-flash",
            "gemini-flash-latest",
            "gemini-2.5-pro",
            "gemini-3.5-flash-lite",
            "gemini-flash-lite-latest",
        ]:
            if fb not in candidates:
                candidates.append(fb)
        return candidates

    def test_connection(self):
        """Test API key connection or Antigravity local agent connection."""
        if self.is_antigravity_mode():
            if not os.path.exists(AGENTAPI_BAT):
                return False, "Không tìm thấy agentapi.bat của Antigravity trên máy tính."
            try:
                model_flag = "flash" if "flash" in self.model.lower() else "pro"
                cmd = [AGENTAPI_BAT, "new-conversation", f"--model={model_flag}", "Tra loi duy nhat tu OK"]
                res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=15)
                full_out = ((res.stdout or "") + " " + (res.stderr or "")).strip()
                if res.returncode == 0:
                    try:
                        data = json.loads(res.stdout)
                        if "error" not in data or not data["error"]:
                            return True, f"Kết nối Antigravity thành công! (Dùng Quota Antigravity - {self.model})"
                    except Exception:
                        return True, f"Đã kết nối Antigravity! ({self.model})"
                return False, (
                    "Antigravity Agent chưa bật cổng daemon nhận lệnh ngoài. "
                    "Vui lòng chọn chế độ 'Gemini 3.5 Flash-Lite (Google API Key)' và dán API Key để dùng trực tiếp!"
                )
            except Exception as e:
                return False, f"Lỗi gọi Antigravity: {e}"

        # Otherwise test via Google API Key
        if not self.api_key:
            return False, "Chưa nhập API Key. Hãy dán API Key từ Google AI Studio vào ô 'Gemini API Key'."

        candidate_models = self._candidate_api_models()
        clean_model = candidate_models[0]
        payload = {
            "contents": [{"parts": [{"text": "Reply with 'OK' only."}]}],
            "generationConfig": {"maxOutputTokens": 10}
        }
        last_err = ""
        for target_model in candidate_models:
            url = f"{self.base_url}/{target_model}:generateContent?key={self.api_key}"
            try:
                resp = requests.post(url, json=payload, timeout=(10, 20))
                if resp.status_code == 200:
                    if target_model == clean_model:
                        return True, f"Kết nối Google API thành công! (Mô hình: {target_model})"
                    return True, f"Kết nối thành công! (Đã tự động chọn mô hình khả dụng: {target_model})"
                try:
                    err_json = resp.json()
                    last_err = f"({resp.status_code}) " + err_json.get("error", {}).get("message", resp.text)
                except Exception:
                    last_err = f"({resp.status_code}) {resp.text}"
            except requests.exceptions.Timeout:
                last_err = "Quá thời gian chờ phản hồi (Read timed out)."
            except Exception as e:
                last_err = str(e)

        return False, f"Lỗi kết nối Gemini API: {last_err}"

    def _send_prompt(self, prompt, timeout=90, json_mode=False, media_parts=None):
        """Send prompt (optionally with multimodal image parts) to Antigravity local agent or Gemini API."""
        # Try Antigravity Link first if in Antigravity mode (text-only fallback if no media_parts)
        if self.is_antigravity_mode() and os.path.exists(AGENTAPI_BAT) and not media_parts:
            try:
                model_flag = "flash" if "flash" in self.model.lower() else "pro"
                cmd = [AGENTAPI_BAT, "new-conversation", f"--model={model_flag}", prompt]
                res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=max(45, int(timeout)))
                if res.returncode == 0:
                    raw_out = res.stdout.strip()
                    try:
                        agent_data = json.loads(raw_out)
                        text_resp = agent_data.get("response", {}).get("content", raw_out)
                    except Exception:
                        text_resp = raw_out

                    cleaned = re.sub(r"^```json\s*", "", text_resp.strip(), flags=re.MULTILINE)
                    cleaned = re.sub(r"```$", "", cleaned.strip(), flags=re.MULTILINE)
                    json_match = re.search(r"(\{.*\})", cleaned, re.DOTALL)
                    if json_match:
                        return json.loads(json_match.group(1))
            except Exception as e:
                print(f"Antigravity local agent notice: {e}")

        # Try Google API Key if provided
        if self.api_key:
            candidate_models = self._candidate_api_models()
            clean_model = candidate_models[0]
            gen_cfg = {"temperature": 0.25}
            if json_mode:
                gen_cfg["responseMimeType"] = "application/json"
            parts = []
            if media_parts:
                parts.extend(media_parts)
            parts.append({"text": prompt})
            payload = {
                "contents": [{"parts": parts}],
                "generationConfig": gen_cfg
            }

            read_to = max(30, int(timeout))
            for target_model in candidate_models:
                url = f"{self.base_url}/{target_model}:generateContent?key={self.api_key}"
                try:
                    resp = requests.post(url, json=payload, timeout=(15, read_to))
                    if resp.status_code == 400 and json_mode:
                        fb_payload = {
                            "contents": [{"parts": parts}],
                            "generationConfig": {"temperature": 0.25}
                        }
                        resp = requests.post(url, json=fb_payload, timeout=(15, read_to))
                    if resp.status_code == 200:
                        raw_text = resp.json().get("candidates", [{}])[0].get("content", {}).get("parts", [{}])[0].get("text", "")
                        cleaned = re.sub(r"^```json\s*", "", raw_text.strip(), flags=re.MULTILINE)
                        cleaned = re.sub(r"```$", "", cleaned.strip(), flags=re.MULTILINE)
                        json_match = re.search(r"(\{.*\})", cleaned, re.DOTALL)
                        if json_match:
                            if target_model != clean_model:
                                print(f"Gemini API: Đã chuyển qua mô hình {target_model} thành công.")
                            return json.loads(json_match.group(1))
                    elif resp.status_code in (404, 503, 429):
                        print(f"Gemini API ({target_model}) HTTP {resp.status_code}, chuyển sang mô hình dự phòng...")
                        continue
                except requests.exceptions.Timeout:
                    print(f"Gemini API ({target_model}) Read Timeout, chuyển sang mô hình dự phòng...")
                    continue
                except Exception as e:
                    print(f"Gemini API ({target_model}) notice: {e}")

        return None

    def analyze_script(self, transcript_items, user_context=""):
        """Analyze transcript segments using Antigravity Agent or Gemini API."""
        if not transcript_items and not (user_context or "").strip():
            return self._fallback_analysis(transcript_items)

        simplified_lines = []
        for item in transcript_items:
            simplified_lines.append(f"[{item['s']:.2f} - {item['e']:.2f}] {item['text']}")
        transcript_text = "\n".join(simplified_lines[:150])
        ctx_block = ""
        if (user_context or "").strip():
            ctx_block = (
                "\n--- BỐI CẢNH & LỜI THOẠI YÊU CẦU TỪ NGƯỜI DÙNG (ƯU TIÊN CAO NHẤT) ---\n"
                f"{user_context.strip()}\n"
                "--- HẾT YÊU CẦU ---\n"
                "Hãy chọn Hook, từ khóa highlight và viết tiêu đề/caption/SEO bám sát bối cảnh và lời thoại yêu cầu ở trên.\n"
            )

        prompt = f"""
Bạn là chuyên gia dựng video ngắn (TikTok, Reels, YouTube Shorts) triệu view.
Dưới đây là bản transcript của một video quay thô:

--- TRANSCRIPT ---
{transcript_text}
--- HẾT TRANSCRIPT ---
{ctx_block}

Nhiệm vụ của bạn:
1. VIRAL HOOK: Tìm 1 đoạn thoại ấn tượng nhất (dài khoảng 3 đến 5 giây) trong video có tính tò mò, gây sốc, báo giá, hoặc câu hỏi giật gân để đặt lên 3-5 giây đầu tiên của video.
2. SUBTITLE KEYWORDS: Với từng dòng phụ đề, hãy chọn ra 1-3 từ khóa đắt giá nhất cần được highlight màu vàng nổi bật.
3. SEO TIKTOK / REELS: Đặt 3 tiêu đề giật tít, 1 đoạn caption hấp dẫn và danh sách 8-10 hashtag trending tiếng Việt.

HÃY TRẢ VỀ DUY NHẤT ĐỊNH DẠNG JSON HỢP LỆ (không có chữ markdown nào ngoài JSON) theo cấu trúc sau:
{{
  "hook": {{
    "start": 32.4,
    "end": 35.8,
    "text": "câu nói được chọn làm hook",
    "reason": "lý do chọn"
  }},
  "highlights": [
    {{"time_start": 0.0, "keywords": ["từ 1", "từ 2"]}}
  ],
  "seo": {{
    "titles": [
      "Tiêu đề 1...",
      "Tiêu đề 2...",
      "Tiêu đề 3..."
    ],
    "caption": "Mô tả ngắn kèm call to action...",
    "hashtags": ["#review", "#congnghe", "..."]
  }}
}}
"""
        parsed = self._send_prompt(prompt)
        if parsed:
            return parsed

        return self._fallback_analysis(transcript_items)

    def analyze_multi_clip_script(self, clips_info, user_context=""):
        """
        Contextually analyze and order multiple raw video clips to match the overall story arc.
        clips_info: list of dicts {
            "clip_id": int,
            "name": str,
            "duration": float,
            "has_speech": bool,
            "transcript_text": str,
            "segments": list
        }
        """
        if not clips_info:
            return self._fallback_multi_clip_analysis(clips_info)

        clip_prompts = []
        for c in clips_info:
            header_str = f"Clip #{c['clip_id']} [{c['name']}] (Thời lượng: {c['duration']:.1f}s, Có lời thoại: {'Có' if c['has_speech'] else 'Không - B-roll cận cảnh'}):"
            body_str = c.get("transcript_text", "").strip() or "[Không có lời thoại / Cảnh quay cận cảnh sản phẩm B-roll]"
            clip_prompts.append(f"{header_str}\n{body_str}")

        all_clips_text = "\n\n".join(clip_prompts)
        ctx_block = ""
        if (user_context or "").strip():
            ctx_block = (
                "\n--- BỐI CẢNH & LỜI THOẠI YÊU CẦU TỪ NGƯỜI DÙNG (ƯU TIÊN CAO NHẤT) ---\n"
                f"{user_context.strip()}\n"
                "--- HẾT YÊU CẦU ---\n"
                "Hãy sắp xếp thứ tự clip, chọn Hook và viết SEO bám sát 100% bối cảnh và lời thoại người dùng yêu cầu ở trên!\n"
            )

        prompt = f"""
Bạn là đạo diễn và chuyên gia dựng phim TikTok / Reels / Shorts công nghệ triệu view.
Người dùng cung cấp {len(clips_info)} video clip quay thô từ cùng một buổi review sản phẩm.
Dưới đây là nội dung và transcript của từng clip:

--- DANH SÁCH CLIPS ---
{all_clips_text}
--- HẾT DANH SÁCH ---
{ctx_block}

Nhiệm vụ của bạn là kết nối các clip này thành 1 VIDEO REVIEW HOÀN CHỈNH, MẠCH LẠC, ĐÚNG BỐI CẢNH CHUNG:
1. XẾP THỨ TỰ CÁC CLIP (clip_order): Sắp xếp thứ tự ID các clip [0, 1, 2...] để tạo thành mạch câu chuyện hấp dẫn nhất:
   - Mở đầu: Lời chào, mở hộp, hoặc cảnh cầm sản phẩm gây ấn tượng (Intro).
   - Thân bài: Chi tiết thiết kế, cổng kết nối, kết hợp các cảnh B-roll cận cảnh sản phẩm, trải nghiệm thử nghiệm tính năng (Testing / Features).
   - Kết bài: Đánh giá ưu nhược điểm, báo giá, khuyến mãi voucher và kêu gọi hành động (Conclusion / Price).
2. VIRAL HOOK: Chọn 1 đoạn thoại ấn tượng nhất (3 đến 5 giây) từ bất kỳ clip nào để đặt lên 3-5s đầu tiên của video làm mồi câu view.
3. B-ROLL INSERTION: Nếu có clip không có lời thoại (B-roll), hãy sắp xếp nó nằm ở vị trí minh họa phù hợp với lời thoại.
4. HIGHLIGHTS & SEO: Trích xuất các từ khóa công nghệ, giá tiền nổi bật và bộ tiêu đề, caption, hashtags TikTok tiếng Việt cực cuốn.

HÃY TRẢ VỀ DUY NHẤT ĐỊNH DẠNG JSON HỢP LỆ (không có chữ markdown nào ngoài JSON):
{{
  "clip_order": [0, 1, 2],
  "hook": {{
    "clip_id": 0,
    "start": 12.5,
    "end": 16.0,
    "text": "câu nói ấn tượng nhất làm hook",
    "reason": "lý do chọn câu này làm hook"
  }},
  "story_summary": "Tóm tắt mạch kịch bản hoàn chỉnh...",
  "highlights": [
    {{"keywords": ["từ 1", "từ 2"]}}
  ],
  "seo": {{
    "titles": [
      "Tiêu đề 1...",
      "Tiêu đề 2...",
      "Tiêu đề 3..."
    ],
    "caption": "Mô tả ngắn kèm call to action...",
    "hashtags": ["#review", "#congnghe", "..."]
  }}
}}
"""
        parsed = self._send_prompt(prompt)
        if parsed and isinstance(parsed, dict) and "clip_order" in parsed:
            return parsed

        return self._fallback_multi_clip_analysis(clips_info)

    def _fallback_multi_clip_analysis(self, clips_info):
        """Rule-based narrative organizer for multiple clips when offline."""
        if not clips_info:
            return {"clip_order": [], "hook": None, "highlights": [], "seo": {}}

        intro_clips = []
        body_clips = []
        outro_clips = []
        broll_clips = []

        hook = None

        for c in clips_info:
            cid = c["clip_id"]
            txt = c.get("transcript_text", "").lower()
            if not c.get("has_speech", True) or len(txt.strip()) < 10:
                broll_clips.append(cid)
                continue

            # Check hook candidate
            for s in c.get("segments", []):
                stxt = s.get("text", "").lower()
                dur = s.get("e", 0) - s.get("s", 0)
                if not hook and 2.5 <= dur <= 6.0 and any(k in stxt for k in ["giá", "k", "triệu", "ngon", "đáng", "sốc", "chính hãng"]):
                    hook = {
                        "clip_id": cid,
                        "start": s["s"],
                        "end": s["e"],
                        "text": s["text"],
                        "reason": "Câu nói gây chú ý về giá hoặc tính năng"
                    }

            if any(w in txt for w in ["chào", "hôm nay", "mình trên tay", "mở hộp", "đầu tiên", "con này là"]):
                intro_clips.append(cid)
            elif any(w in txt for w in ["tổng kết", "kết luận", "giá bán", "voucher", "mua", "link", "follow", "chào mọi người"]):
                outro_clips.append(cid)
            else:
                body_clips.append(cid)

        # Fallback hook if none found
        if not hook:
            for c in clips_info:
                if c.get("segments"):
                    first_seg = c["segments"][0]
                    hook = {
                        "clip_id": c["clip_id"],
                        "start": first_seg["s"],
                        "end": min(first_seg["s"] + 3.8, first_seg["e"]),
                        "text": first_seg["text"],
                        "reason": "Đoạn mở đầu video"
                    }
                    break

        # Assemble logical story order: Intro -> B-roll insert -> Body -> Outro
        final_order = []
        for cid in intro_clips:
            if cid not in final_order:
                final_order.append(cid)

        # Insert first half of broll if available
        if broll_clips:
            final_order.append(broll_clips[0])

        for cid in body_clips:
            if cid not in final_order:
                final_order.append(cid)

        # Insert remaining broll
        for b_id in broll_clips[1:]:
            if b_id not in final_order:
                final_order.append(b_id)

        for cid in outro_clips:
            if cid not in final_order:
                final_order.append(cid)

        # Make sure any clip not categorized is still included
        for c in clips_info:
            if c["clip_id"] not in final_order:
                final_order.append(c["clip_id"])

        return {
            "clip_order": final_order,
            "hook": hook,
            "story_summary": "Sắp xếp theo thứ tự: Mở đầu -> Chi tiết ngoại quan/B-roll -> Trải nghiệm tính năng -> Tổng kết báo giá",
            "highlights": [],
            "seo": {
                "titles": [
                    "Đánh Giá Trải Nghiệm Thực Tế Toàn Diện!",
                    "Có Đáng Mua Không? Review Chi Tiết A Đến Z",
                    "Sự Thật Cần Biết Trước Khi Xuống Tiền!"
                ],
                "caption": "Video tổng hợp đánh giá và trải nghiệm thực tế. Xem hết video để nắm rõ chi tiết nhé!",
                "hashtags": ["#review", "#congnghe", "#fyp", "#xuhuong", "#danhgia", "#trending"]
            }
        }

    def _fallback_analysis(self, transcript_items):
        """Rule-based fallback when offline or no API response."""
        if not transcript_items:
            return {"hook": None, "highlights": [], "seo": {"titles": ["Video Review"], "caption": "", "hashtags": []}}

        hook = None
        for item in transcript_items:
            txt = item["text"].lower()
            dur = item["e"] - item["s"]
            if 2.5 <= dur <= 6.0 and any(k in txt for k in ["giá", "triệu", "nghìn", "k", "?", "sốc", "ngon", "đẹp", "chính hãng"]):
                hook = {
                    "start": item["s"],
                    "end": item["e"],
                    "text": item["text"],
                    "reason": "Phát hiện câu thoại báo giá hoặc từ khóa gây chú ý"
                }
                break

        if not hook and transcript_items:
            first = transcript_items[0]
            hook = {
                "start": first["s"],
                "end": min(first["s"] + 3.8, first["e"]),
                "text": first["text"],
                "reason": "Đoạn mở đầu video"
            }

        return {
            "hook": hook,
            "highlights": [],
            "seo": {
                "titles": [
                    "Review Trải Nghiệm Thực Tế Cực Chi Tiết!",
                    "Có Nên Mua Không? Đánh Giá Nhanh Sau Khi Dùng",
                    "Sự Thật Bất Ngờ Bạn Cần Biết Trước Khi Xuống Tiền!"
                ],
                "caption": "Mọi người xem hết video để biết thêm chi tiết nhé! Đừng quên bấm Like và Follow kênh để đón xem những video review tiếp theo.",
                "hashtags": ["#review", "#trending", "#fyp", "#xuhuong", "#congnghe", "#danhgia"]
            }
        }

    # ------------------------------------------------------------------ #
    # AI Affiliate TikTok Video Script & Storyboard Generator
    # ------------------------------------------------------------------ #
    def generate_affiliate_script(self, product_name, raw_notes="", price_text="", theme="Cyber AI Tech"):
        """Generate or upgrade a high-converting TikTok Affiliate voiceover script in Vietnamese."""
        product_name = (product_name or "Sản phẩm công nghệ AI").strip()
        raw_notes = (raw_notes or "").strip()
        price_text = (price_text or "").strip()

        prompt = f"""
Bạn là bậc thầy viết kịch bản bán hàng TikTok Affiliate triệu view, chuyên phong cách AI công nghệ cuốn hút, nhịp nhanh, chốt đơn cực mạnh.
Thông tin sản phẩm:
- Tên sản phẩm: {product_name}
- Giá / Ưu đãi: {price_text or "Đang có deal hời trong giỏ hàng"}
- Phong cách chủ đề: {theme}
- Ý tưởng / ghi chú gốc của người dùng:
{raw_notes or "(Chưa có, hãy tự sáng tạo kịch bản hấp dẫn dựa trên tên sản phẩm)"}

Yêu cầu kịch bản lời thoại (chỉ viết lời đọc voiceover thuần túy, KHÔNG ghi chú đạo diễn, KHÔNG ký tự đặc biệt thừa, KHÔNG dấu ngoặc vuông):
1. Dài khoảng 90–140 từ (đọc khoảng 25–40 giây), câu ngắn, gãy gọn, cuốn hút như reviewer TikTok chuyên nghiệp.
2. Cấu trúc 5 phần liền mạch:
   - Câu Hook 3 giây đầu cực sốc/tò mò (nhắc đến xu hướng AI hoặc nỗi đau người xem).
   - Giới thiệu nhanh sản phẩm & điểm ăn tiền số 1.
   - 2–3 lợi ích thực tế khiến người xem muốn sở hữu ngay.
   - Báo giá / ưu đãi hời ({price_text or "mức giá bất ngờ"}).
   - Kêu gọi hành động chốt đơn rõ ràng: nhắc bấm ngay vào giỏ hàng màu vàng góc trái màn hình trước khi hết deal.

Trả về DUY NHẤT JSON hợp lệ theo định dạng:
{{
  "script": "Toàn bộ lời thoại tiếng Việt liền mạch ở đây...",
  "hook_top": "CHỦ ĐỀ AI HOT TREND",
  "hook_main": "TIÊU ĐỀ HOOK NGẮN 4-6 TỪ",
  "badge": "AI AFFILIATE HOT"
}}
"""
        parsed = self._send_prompt(prompt, timeout=60, json_mode=True)
        if parsed and isinstance(parsed, dict) and str(parsed.get("script", "")).strip():
            return str(parsed["script"]).strip()

        # Smart fallback if offline / no API key
        price_line = f"Mà mức giá hôm nay đang trợ giá chỉ {price_text}, quá hời luôn!" if price_text else "Mà mức giá hôm nay đang được trợ giá cực hời luôn!"
        if raw_notes and len(raw_notes) >= 40:
            return raw_notes
        return (
            f"Khoan đã, đừng lướt qua nếu bạn chưa biết đến {product_name} đang gây sốt thời gian gần đây! "
            f"Nhìn thiết kế hiện đại chuẩn công nghệ AI thế này thôi đã thấy mê rồi. "
            f"Điểm ăn tiền nhất là cực kỳ tiện lợi, giúp bạn tiết kiệm thời gian mỗi ngày mà trải nghiệm lại mượt mà vượt mong đợi. "
            f"{raw_notes + ' ' if raw_notes else ''}"
            f"{price_line} "
            f"Số lượng ưu đãi có hạn, bạn bấm ngay vào giỏ hàng màu vàng góc trái màn hình để chốt đơn liền tay nhé!"
        )

    def plan_affiliate_storyboard(self, script_text, num_images, product_name="", price_text="", theme="Cyber AI Tech"):
        """Create a complete TikTok Affiliate visual storyboard (hook, cards, price pop, CTA, keywords, SEO)."""
        script_text = (script_text or "").strip()
        product_name = (product_name or "SẢN PHẨM HOT").strip()
        price_text = (price_text or "").strip()
        num_images = max(1, int(num_images or 1))

        prompt = f"""
Bạn là đạo diễn sáng tạo video quảng cáo TikTok Affiliate chủ đề AI công nghệ.
Người dùng có {num_images} ảnh sản phẩm và lời thoại sau:
- Tên sản phẩm: {product_name}
- Giá / Ưu đãi: {price_text or "Deal sốc giỏ hàng"}
- Chủ đề: {theme}
- Lời thoại:
{script_text}

Hãy thiết kế kế hoạch đồ họa (storyboard) thật lôi cuốn, ngắn gọn, chữ in hoa sắc nét trên màn hình dọc 9:16:
Trả về DUY NHẤT JSON hợp lệ:
{{
  "product_name": "{product_name.upper()}",
  "header_pill": "AI DEAL HOT",
  "header_sub": "Tóm tắt 3 điểm mạnh ngắn nối bằng dấu •",
  "hook_top": "Dòng mở đầu 3-5 từ (VD: CÔNG NGHỆ AI GÂY SỐT)",
  "hook_main": "Tiêu đề Hook cực gắt 4-6 từ (VD: CHỐT ĐƠN KHÔNG CẦN NGHĨ)",
  "hook_badge": "TOP TRENDING",
  "cards": [
    {{"title": "TÊN ĐIỂM MẠNH 1", "sub": "Mô tả siêu ngắn 4-6 từ", "icon": "star", "accent": "cyan"}},
    {{"title": "TÊN ĐIỂM MẠNH 2", "sub": "Mô tả siêu ngắn 4-6 từ", "icon": "speed", "accent": "green"}},
    {{"title": "TÊN ĐIỂM MẠNH 3", "sub": "Mô tả siêu ngắn 4-6 từ", "icon": "gift", "accent": "red"}}
  ],
  "price_text": "{price_text or 'DEAL SỐC HÔM NAY'}",
  "price_tag": "SĂN NGAY KẺO LỠ",
  "cta_button": "BẤM GIỎ HÀNG GÓC TRÁI ↙",
  "cta_sub": "Ưu đãi trợ giá có hạn • Freeship",
  "keywords": ["từ khóa 1", "từ khóa 2", "từ khóa 3", "từ khóa 4", "từ khóa 5"],
  "seo": {{
    "titles": [
      "Tiêu đề TikTok giật tít 1",
      "Tiêu đề TikTok giật tít 2",
      "Tiêu đề TikTok giật tít 3"
    ],
    "caption": "Caption bán hàng TikTok Affiliate cuốn hút kèm lời kêu gọi bấm giỏ hàng...",
    "hashtags": ["#tiktokshop", "#reviewcongnghe", "#aivideo", "#affiliate", "#xuhuong", "#fyp", "#dealhot"]
  }}
}}
Lưu ý: icon chỉ dùng trong tập: ["star", "speed", "gift", "check", "battery", "drop", "plug", "lock", "box", "hand"].
accent chỉ dùng trong tập: ["cyan", "green", "red", "yellow"].
"""
        parsed = self._send_prompt(prompt, timeout=60, json_mode=True)
        if parsed and isinstance(parsed, dict) and parsed.get("hook_main"):
            return parsed

        return self._fallback_affiliate_storyboard(script_text, product_name, price_text, theme)

    def _fallback_affiliate_storyboard(self, script_text, product_name, price_text, theme):
        """Rule-based fallback storyboard for AI Affiliate video."""
        prod = (product_name or "SIÊU PHẨM AI").strip().upper()
        # Extract price from script if not explicitly given
        if not price_text:
            m = re.search(r"(\d+[\.,]?\d*\s*(?:k|nghìn|ngàn|triệu|tr|đ|vnd))", script_text, re.IGNORECASE)
            price_text = m.group(1).upper() if m else "GIÁ ƯU ĐÃI HÔM NAY"

        # Split script sentences to build short feature cards
        sents = [s.strip() for s in re.split(r"[.!?\n]+", script_text) if len(s.strip()) > 8]
        default_cards = [
            {"title": "THIẾT KẾ CHUẨN AI", "sub": "Nổi bật • Hiện đại • Tinh tế", "icon": "star", "accent": "cyan"},
            {"title": "HIỆU NĂNG VƯỢT TRỘI", "sub": "Tiện lợi • Tối ưu trải nghiệm", "icon": "speed", "accent": "green"},
            {"title": "DEAL HỜI GIỎ HÀNG", "sub": "Trợ giá sốc • Số lượng có hạn", "icon": "gift", "accent": "red"},
        ]
        if len(sents) >= 3:
            for idx in range(min(3, len(sents) - 1)):
                snippet = sents[idx + 1]
                words = snippet.split()
                short_sub = " ".join(words[:7]) + ("..." if len(words) > 7 else "")
                default_cards[idx]["sub"] = short_sub

        # Extract numeric / high-impact keywords
        kws = ["AI", "SIÊU PHẨM", "GIỎ HÀNG", "TRỢ GIÁ", "SALE", "DEAL", "CHỐT ĐƠN"]
        for m in re.findall(r"\b\d+[\.,]?\d*\s*(?:k|%|triệu|nghìn|giây|phút|giờ|w|mah)?\b", script_text, re.IGNORECASE):
            if m.strip():
                kws.append(m.strip())

        return {
            "product_name": prod,
            "header_pill": "AI DEAL HOT",
            "header_sub": "Chính Hãng • Deal Hời • Bấm Giỏ Hàng Góc Trái",
            "hook_top": f"🔥 {theme.upper()}" if theme else "🔥 AI REVIEW HOT TREND",
            "hook_main": f"{prod} CÓ GÌ HOT?",
            "hook_badge": "AFFILIATE HOT",
            "cards": default_cards,
            "price_text": price_text.upper(),
            "price_tag": "SĂN NGAY KẺO LỠ",
            "cta_button": "BẤM GIỎ HÀNG GÓC TRÁI ↙",
            "cta_sub": "Trợ giá TikTok Shop • Số lượng có hạn",
            "keywords": list(dict.fromkeys(kws))[:10],
            "seo": {
                "titles": [
                    f"🔥 {prod} đang gây sốt TikTok — Giá quá hời!",
                    f"Đừng bỏ lỡ {prod} nếu bạn đang tìm deal ngon!",
                    f"Review nhanh {prod}: Đáng tiền hay chỉ là trend?"
                ],
                "caption": f"Siêu phẩm {prod} đang có ưu đãi trợ giá cực tốt! Bấm ngay vào giỏ hàng màu vàng góc trái màn hình để săn deal nhé 👇",
                "hashtags": ["#tiktokshop", "#affiliate", "#review", "#aivideo", "#congnghe", "#dealhot", "#xuhuong", "#fyp"]
            }
        }
