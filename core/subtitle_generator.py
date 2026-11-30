# -*- coding: utf-8 -*-
"""ASS subtitle & graphics generator matching F30 / SID215 viral TikTok review aesthetics."""

import os
import re


def sec_to_ass_time(seconds):
    """Convert seconds to ASS format: H:MM:SS.cs"""
    seconds = max(0.0, float(seconds))
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    cs = int(round((seconds - int(seconds)) * 100))
    if cs >= 100:
        cs = 99
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


class SubtitleGenerator:
    def __init__(self, style="tiktok_yellow", position="bottom", font_name="Segoe UI Black"):
        self.style = style
        self.position = position
        self.font_name = font_name or "Segoe UI Black"

    def generate_ass(self, segments, output_path, width=1080, height=1920,
                     highlights=None, total_duration=0.0, ai_data=None, base_name=""):
        """
        Generate ASS subtitle file with viral F30/SID215 motion graphics:
        - Bouncy spring-pop captions (Segoe UI Black, size 84, centered at Y=1355)
        - Neon Gold/Yellow keyword highlights (&H0AD6FF&)
        - Top animated progress bar
        - Top product header & category badge
        - Hook opening banner (0s - 3.5s)
        - Outro CTA follow banner
        """
        highlight_keywords = set()
        if highlights:
            if isinstance(highlights, list):
                for item in highlights:
                    if isinstance(item, dict):
                        for kw in item.get("keywords", []):
                            highlight_keywords.add(kw.strip().lower())
                    elif isinstance(item, str):
                        highlight_keywords.add(item.strip().lower())

        # Determine typography & placement based on resolution
        if height >= 1920:
            cap_size = 84
            cap_y = 1355
            header_y = 250
            header_sub_y = 315
            bar_y = 195
        elif height >= 1080:
            cap_size = 54
            cap_y = int(height * 0.72)
            header_y = int(height * 0.13)
            header_sub_y = int(height * 0.17)
            bar_y = int(height * 0.10)
        else:
            cap_size = 42
            cap_y = int(height * 0.72)
            header_y = int(height * 0.13)
            header_sub_y = int(height * 0.17)
            bar_y = int(height * 0.10)

        # Highlight color (&HAABBGGRR&)
        # F30 signature Neon Gold / Yellow: &H0AD6FF& (Hex #FFD60A)
        hl_color = "&H0AD6FF&"
        if self.style == "modern_glow":
            hl_color = "&H00FFFF00&"  # Cyan
        elif self.style == "minimal_vlog":
            hl_color = "&H5EC522&"    # Neon Green

        header = f"""[Script Info]
Title: TikTok Viral Tech Review ASS
ScriptType: v4.00+
WrapStyle: 2
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709
PlayResX: {width}
PlayResY: {height}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: D,{self.font_name},60,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,0
Style: Cap,{self.font_name},{cap_size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,6,3,5,60,60,0,0
Style: Card,{self.font_name},64,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,0,3,4,40,40,0,0

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
        events = []
        tot_dur = float(total_duration or (segments[-1]["e"] if segments else 60.0))
        tot_dur_str = sec_to_ass_time(tot_dur)
        tot_dur_ms = int(tot_dur * 1000)

        # Extract SEO metadata for Top Header & Hook Banner
        ai_data = ai_data or {}
        seo = ai_data.get("seo") or {}
        titles = seo.get("titles") or []
        hook_dict = ai_data.get("hook") or {}
        hook_len = float(hook_dict.get("end", 3.8) - hook_dict.get("start", 0.0)) if isinstance(hook_dict, dict) else 3.8
        hook_len = max(2.5, min(hook_len, 5.0))
        hook_end_str = sec_to_ass_time(hook_len)

        # Clean product title
        product_name = self._extract_clean_product_name(base_name, titles)

        # ----------------- 1. Top Animated Progress Bar -----------------
        bar_w = int(width * 0.88)
        bar_x = int((width - bar_w) / 2)
        # Background bar (semi-transparent white)
        events.append(
            f"Dialogue: 2,0:00:00.00,{tot_dur_str},D,,0,0,0,,{{\\an7\\pos({bar_x},{bar_y})\\bord0\\shad0\\1c&HFFFFFF&\\1a&HB0&\\p1}}m 4 0 l {bar_w - 4} 0 b {bar_w - 1} 0 {bar_w} 1 {bar_w} 4 l {bar_w} 4 b {bar_w} 7 {bar_w - 1} 8 {bar_w - 4} 8 l 4 8 b 1 8 0 7 0 4 l 0 4 b 0 1 1 0 4 0"
        )
        # Progress filling bar (Electric Purple/Cyan filling left to right)
        events.append(
            f"Dialogue: 3,0:00:00.00,{tot_dur_str},D,,0,0,0,,{{\\an7\\pos({bar_x},{bar_y})\\bord0\\shad0\\1c&H0AD6FF&\\fscx0\\t(0,{tot_dur_ms},\\fscx100)\\p1}}m 4 0 l {bar_w - 4} 0 b {bar_w - 1} 0 {bar_w} 1 {bar_w} 4 l {bar_w} 4 b {bar_w} 7 {bar_w - 1} 8 {bar_w - 4} 8 l 4 8 b 1 8 0 7 0 4 l 0 4 b 0 1 1 0 4 0"
        )

        # ----------------- 2. Viral Hook Opener (0s -> hook_len) -----------------
        hook_header = product_name
        events.append(
            f"Dialogue: 6,0:00:00.05,{hook_end_str},D,,0,0,0,,{{\\an5\\pos({width//2},{header_y - 20})\\fn{self.font_name}\\fs96\\1c&HFFFFFF&\\bord0\\shad3\\4c&H000000&\\4a&H60&\\fscx60\\fscy60\\alpha&HFF&\\t(0,180,\\fscx106\\fscy106\\alpha&H00&)\\t(180,280,\\fscx100\\fscy100)}}{hook_header.upper()}"
        )
        events.append(
            f"Dialogue: 6,0:00:00.35,{hook_end_str},D,,0,0,0,,{{\\an5\\pos({width//2},{header_sub_y + 40})\\fn{self.font_name}\\fs126\\1c{hl_color}\\bord0\\shad4\\4c&H000000&\\4a&H50&\\fscx40\\fscy40\\alpha&HFF&\\t(0,200,\\fscx112\\fscy112\\alpha&H00&)\\t(200,320,\\fscx100\\fscy100)}}CÓ ĐÁNG TIỀN?"
        )

        # ----------------- 3. Main Product Header (hook_len -> End) -----------------
        tagline = self._extract_tagline(titles, ai_data)
        events.append(
            f"Dialogue: 6,{hook_end_str},{tot_dur_str},D,,0,0,0,,{{\\an5\\move({width//2},{header_y + 30},{width//2},{header_y},0,300)\\fad(200,300)\\fn{self.font_name}\\fs86\\1c&HFFFFFF&\\bord0\\shad3\\4a&H60&}}{product_name} {{\\1c{hl_color}}}REVIEW"
        )
        if tagline:
            events.append(
                f"Dialogue: 6,{hook_end_str},{tot_dur_str},D,,0,0,0,,{{\\an5\\move({width//2},{header_sub_y + 30},{width//2},{header_sub_y},0,300)\\fad(200,300)\\fnSegoe UI\\b1\\fs38\\1c&HD6CEC9&\\bord0\\shad2\\4a&H70&}}{tagline}"
            )

        # ----------------- 4. Outro Call-To-Action (Last 6s) -----------------
        if tot_dur >= 10.0:
            cta_start = max(tot_dur - 6.0, hook_len + 1.0)
            cta_start_str = sec_to_ass_time(cta_start)
            events.append(
                f"Dialogue: 6,{cta_start_str},{tot_dur_str},D,,0,0,0,,{{\\an5\\pos({width//2},{cap_y - 180})\\fad(150,0)\\fn{self.font_name}\\fs68\\1c{hl_color}\\bord0\\shad4\\4a&H60&\\fscx40\\fscy40\\t(0,200,\\fscx106\\fscy106)\\t(200,320,\\fscx100\\fscy100)}}FOLLOW ĐỂ XEM REVIEW TIẾP"
            )

        # ----------------- 5. Dynamic Captions with Pop Bounce -----------------
        blocks = self._split_into_punchy_blocks(segments, max_words=5)

        for b in blocks:
            start_str = sec_to_ass_time(b["s"])
            end_str = sec_to_ass_time(b["e"])
            text = b["text"].strip()
            if not text:
                continue

            styled_text = self._apply_highlights(text, highlight_keywords, hl_color)
            # F30 signature bouncy scale pop tag on each phrase
            anim_tag = f"{{\\an5\\pos({width//2},{cap_y})\\fs{cap_size}\\fscx82\\fscy82\\t(0,90,\\fscx106\\fscy106)\\t(90,170,\\fscx100\\fscy100)}}"

            events.append(f"Dialogue: 8,{start_str},{end_str},Cap,,0,0,0,,{anim_tag}{styled_text}")

        with open(output_path, "w", encoding="utf-8") as f:
            f.write(header + "\n".join(events) + "\n")

        return output_path

    def _extract_clean_product_name(self, base_name, titles):
        """Derive punchy product brand name for header badge."""
        clean = re.sub(r"(_edited.*|_merged.*|download|review|tiktok)", "", base_name, flags=re.IGNORECASE).strip("_- ")
        if clean and len(clean) >= 3:
            return clean.replace("_", " ").title()
        if titles:
            first_t = titles[0]
            m = re.search(r"(?:review|đánh giá|trên tay)\s+([A-Za-z0-9\s\+\-]+)", first_t, flags=re.IGNORECASE)
            if m:
                return m.group(1).strip()[:20].title()
        return "TECH REVIEW"

    def _extract_tagline(self, titles, ai_data):
        """Extract short 3-bullet feature tagline for header."""
        seo = ai_data.get("seo") or {}
        hashtags = [h.replace("#", "") for h in seo.get("hashtags", []) if len(h) <= 12]
        if len(hashtags) >= 3:
            return "  •  ".join(hashtags[:3]).title()
        return "Trải nghiệm thực tế  •  Đánh giá chi tiết  •  Chính hãng"

    def _apply_highlights(self, text, highlight_keywords, hl_color):
        """Highlight numbers, tech specs, units, and AI keywords in bright Neon Gold."""
        tagged_text = text
        sorted_kw = sorted(list(highlight_keywords), key=lambda x: len(x), reverse=True)
        for kw in sorted_kw:
            if not kw or len(kw) < 2:
                continue
            pattern = re.compile(rf"\b({re.escape(kw)})\b", re.IGNORECASE)
            tagged_text = pattern.sub(lambda m: f"{{\\1c{hl_color}}}{m.group(0)}{{\\1c&HFFFFFF&}}", tagged_text)

        words = tagged_text.split()
        styled_words = []
        spec_pattern = re.compile(r"^\d+[\w%]*$|(?:^\d+$)|(?:k$)|(?:tr$)|(?:w$)|(?:mah$)|(?:gb$)|(?:hz$)|(?:fps$)", re.IGNORECASE)
        hot_words = {"giá", "tiền", "voucher", "sale", "mua", "ngon", "xịn", "đẹp", "chính hãng", "nhanh", "bền", "bảo hành", "công nghệ"}

        for w in words:
            if "{\\1c" in w:
                styled_words.append(w)
                continue

            clean_w = re.sub(r"[^\w\s]", "", w).lower()
            is_spec_or_number = bool(spec_pattern.search(clean_w)) or any(c.isdigit() for c in w)
            is_hot = clean_w in hot_words or (len(clean_w) >= 3 and clean_w.isupper())

            if is_spec_or_number or is_hot:
                styled_words.append(f"{{\\1c{hl_color}}}{w}{{\\1c&HFFFFFF&}}")
            else:
                styled_words.append(w)

        result = " ".join(styled_words)
        result = result.replace("{\\1c&HFFFFFF&} {\\1c&HFFFFFF&}", "{\\1c&HFFFFFF&}")
        return result

    def _split_into_punchy_blocks(self, segments, max_words=5):
        """Break down segments into short 3-5 word bite-sized blocks for fast reading."""
        blocks = []
        for s in segments:
            words = s.get("words", [])
            if not words:
                raw_words = s.get("text", "").split()
                if len(raw_words) <= max_words:
                    blocks.append(s)
                else:
                    dur = s["e"] - s["s"]
                    chunk_dur = dur / (len(raw_words) / max_words)
                    for i in range(0, len(raw_words), max_words):
                        chunk = raw_words[i:i + max_words]
                        t0 = s["s"] + (i / len(raw_words)) * dur
                        t1 = min(s["e"], t0 + chunk_dur)
                        blocks.append({"s": round(t0, 2), "e": round(t1, 2), "text": " ".join(chunk)})
                continue

            current_group = []
            for w in words:
                current_group.append(w)
                if len(current_group) >= max_words:
                    t_start = current_group[0]["s"]
                    t_end = current_group[-1]["e"]
                    txt = " ".join([item["w"] for item in current_group])
                    blocks.append({"s": t_start, "e": t_end, "text": txt})
                    current_group = []

            if current_group:
                t_start = current_group[0]["s"]
                t_end = current_group[-1]["e"]
                txt = " ".join([item["w"] for item in current_group])
                blocks.append({"s": t_start, "e": t_end, "text": txt})

        return blocks
