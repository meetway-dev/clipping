import json
import math
import re
from pathlib import Path
from typing import List, Dict, Any, Optional

class SubtitleGenerator:
    """
    Generates professional, viral-style Advanced SubStation Alpha (.ass) subtitles
    with:
    1. Word-by-word kinetic karaoke highlighting in the lower third.
    2. Submagic-style Power Keyword Color Highlighting (Gold, Neon Green, Coral Red, Cyan).
    3. Auto-Emoji Injection (💰, 🔥, 🚀, 💡, ⚠️, 🤯) on high-impact spoken words.
    4. Opus Clip-style Top Topic Headline Banners with series part badges.
    """

    CAPTION_SIDE_MARGIN_PX = 130
    CAPTION_BASELINE_LIFT_PX = 120  # Lifts bottom captions further above the bottom edge

    # ASS alpha is inverted: &H00 = fully opaque, &HFF = fully transparent.
    TOP_CAPTION_STYLES = {
        "editorial_glass": {
            "name": "Editorial Glass Card",
            "fontname": "Segoe UI",
            "has_card": True,
            "card_alpha": "90",              # ~44% black scrim, video still reads through
            "card_border_alpha": "C8",       # whisper-thin 22% hairline
            "accent_bar": "&H0000E5FF",      # Warm gold accent rail
            "hook_color": "&H00FFFFFF",      # Title reads as clean white
            "body_color": "&H00C8C2BC",      # Muted follow-up line
            "outline_color": "&H00000000",
            "outline": 0.0,
            "shadow": 0.6,
            "uppercase": False,
            "accent_align": "left",
        },
        "neon_cinema": {
            "name": "Neon Cinema Card",
            "fontname": "Segoe UI",
            "has_card": True,
            "card_alpha": "CC",
            "card_border_alpha": "AE",
            "accent_bar": "&H00FFFF00",      # Electric cyan rail
            "hook_color": "&H00FFFFFF",
            "body_color": "&H00BFD4D6",
            "outline_color": "&H00000000",
            "outline": 0.0,
            "shadow": 0.6,
            "uppercase": False,
            "accent_align": "left",
        },
        "clean_light": {
            "name": "Clean Editorial Light",
            "fontname": "Segoe UI",
            "has_card": True,
            "card_alpha": "E4",              # faint ivory wash, lets the video through
            "card_border_alpha": "C8",
            "accent_bar": "&H002635D9",      # Deep editorial crimson rail
            "hook_color": "&H00141414",
            "body_color": "&H004A4A4A",
            "outline_color": "&H00FFFFFF",
            "outline": 0.0,
            "shadow": 0.0,
            "uppercase": False,
            "accent_align": "left",
        },
        "bold_impact": {
            "name": "Bold Floating Text",
            "fontname": "Segoe UI",
            "has_card": False,
            "card_alpha": "FF",
            "card_border_alpha": "FF",
            "accent_bar": "&H0000E5FF",
            "hook_color": "&H00FFFFFF",
            "body_color": "&H00D8D2CC",
            "outline_color": "&H00000000",
            "back_color": "&H90000000",
            "outline": 5.0,
            "shadow": 2.0,
            "uppercase": False,
            "accent_align": "none",
        },
        "tiktok_box": {
            "name": "TikTok White Box",
            "renderer": "boxes",
            "font_file": "Poppins-ExtraBold.ttf",
            "fontname": "Poppins ExtraBold",
            "box_color": "&H00FFFFFF",
            "box_alpha": "00",
            "text_color": "&H00111111",
            "highlight_color": "&H00552CFE",
            "outline_color": "&H00000000",
            "outline": 0.0,
            "shadow": 0.0,
            "uppercase": False,
            "has_card": False,
            "bold": 0,
            "hook_color": "&H00111111",
            "body_color": "&H00111111",
            "accent_bar": "&H00552CFE",
        },
        "tiktok_dark": {
            "name": "TikTok Dark Pill",
            "renderer": "boxes",
            "font_file": "Poppins-ExtraBold.ttf",
            "fontname": "Poppins ExtraBold",
            "box_color": "&H00000000",
            "box_alpha": "26",
            "text_color": "&H00FFFFFF",
            "highlight_color": "&H0000E1FF",
            "outline_color": "&H00000000",
            "outline": 0.0,
            "shadow": 0.0,
            "uppercase": False,
            "has_card": False,
            "bold": 0,
            "hook_color": "&H00FFFFFF",
            "body_color": "&H00FFFFFF",
            "accent_bar": "&H0000E1FF",
        },
        "tiktok_bold": {
            "name": "Bold Outline Headline",
            "renderer": "boxes",
            "font_file": "Anton-Regular.ttf",
            "fontname": "Anton",
            "box_color": "&H00000000",
            "box_alpha": "FF",
            "text_color": "&H00FFFFFF",
            "highlight_color": "&H0000E1FF",
            "outline_color": "&H00000000",
            "outline": 7.0,
            "shadow": 3.0,
            "uppercase": True,
            "has_card": False,
            "bold": 0,
            "hook_color": "&H00FFFFFF",
            "body_color": "&H00FFFFFF",
            "accent_bar": "&H0000E1FF",
        },
    }

    HIGHLIGHT_SKIP_WORDS = {
        "the", "a", "an", "and", "or", "but", "to", "of", "in", "on", "at", "for", "with", "is", "are",
        "was", "were", "be", "this", "that", "it", "you", "your", "he", "she", "they", "we", "i", "my",
        "his", "her", "their", "our", "how", "why", "what", "when", "who", "from", "about", "into",
        "will", "can", "just", "than", "then", "so", "if", "do", "does", "did", "has", "have", "had",
    }

    STYLES = {
        "hormozi": {
            "name": "Hormozi",
            "fontname": "Impact",
            "fontsize": 76,
            "primary_color": "&H00FFFFFF",     # White (inactive words)
            "secondary_color": "&H0000E5FF",   # Vivid Amber/Gold Yellow (active word)
            "outline_color": "&H00000000",     # Deep Black Outline
            "back_color": "&H60000000",        # Subtle shadow
            "bold": 1,
            "outline": 5.5,
            "shadow": 3.5,
            "margin_v": 340,                   # Lower third (chest level in 1080x1920)
            "uppercase": True
        },
        "beast": {
            "name": "Beast Green",
            "fontname": "Arial Black",
            "fontsize": 72,
            "primary_color": "&H00FFFFFF",
            "secondary_color": "&H0000FF55",   # Neon Toxic Green
            "outline_color": "&H00000000",
            "back_color": "&H80000000",
            "bold": 1,
            "outline": 5.5,
            "shadow": 3.5,
            "margin_v": 340,
            "uppercase": True
        },
        "clean": {
            "name": "Clean Modern",
            "fontname": "Arial",
            "fontsize": 68,
            "primary_color": "&H00FFFFFF",
            "secondary_color": "&H001EB7FF",   # Warm Coral/Gold
            "outline_color": "&H00111111",
            "back_color": "&H40000000",
            "bold": 1,
            "outline": 3.5,
            "shadow": 2.5,
            "margin_v": 330,
            "uppercase": False
        },
        "viral_3d": {
            "name": "Viral 3D",
            "fontname": "Impact",
            "fontsize": 82,
            "primary_color": "&H00FFFFFF",
            "secondary_color": "&H0000E5FF",
            "outline_color": "&H00101010",
            "back_color": "&H60000000",
            "bold": 1,
            "outline": 7.0,
            "shadow": 7.0,
            "margin_v": 340,
            "uppercase": True
        },
        "slide_up": {
            "name": "Multiple Word Slide Up",
            "fontname": "Anton",
            "fontsize": 70,
            "primary_color": "&H00FFFFFF",
            "secondary_color": "&H0000E5FF",
            "outline_color": "&H00101010",
            "back_color": "&H70000000",
            "bold": 1,
            "outline": 4.5,
            "shadow": 2.5,
            "margin_v": 340,
            "uppercase": True,
            "animation": "slide_up",
            "words_per_batch": 3
        },
        "pop": {
            "name": "Pop Animated",
            "fontname": "Anton",
            "fontsize": 76,
            "primary_color": "&H00FFFFFF",
            "secondary_color": "&H00CE4DFF",
            "outline_color": "&H00101010",
            "back_color": "&H70000000",
            "bold": 1,
            "outline": 5.0,
            "shadow": 2.5,
            "margin_v": 340,
            "uppercase": True,
            "animation": "pop"
        },
        "bounce": {
            "name": "Bounce Word",
            "fontname": "Arial Black",
            "fontsize": 74,
            "primary_color": "&H00FFFFFF",
            "secondary_color": "&H0000E5FF",
            "outline_color": "&H00000000",
            "back_color": "&H80000000",
            "bold": 1,
            "outline": 5.5,
            "shadow": 2.5,
            "margin_v": 340,
            "uppercase": True,
            "active_word": "bounce",
            "words_per_batch": 3
        },
        "one_word": {
            "name": "One Word Punch",
            "fontname": "Anton",
            "fontsize": 104,
            "primary_color": "&H00FFFFFF",
            "secondary_color": "&H0000E5FF",
            "outline_color": "&H00000000",
            "back_color": "&H80000000",
            "bold": 1,
            "outline": 6.5,
            "shadow": 3.0,
            "margin_v": 360,
            "uppercase": True,
            "animation": "pop",
            "words_per_batch": 1
        },
        "typewriter": {
            "name": "Word Reveal",
            "fontname": "Poppins",
            "fontsize": 70,
            "primary_color": "&H00FFFFFF",
            "secondary_color": "&H0000E5FF",
            "outline_color": "&H00101010",
            "back_color": "&H70000000",
            "bold": 1,
            "outline": 4.5,
            "shadow": 2.0,
            "margin_v": 340,
            "uppercase": False,
            "active_word": "reveal",
            "words_per_batch": 4
        },
        "neon_glow": {
            "name": "Neon Glow",
            "fontname": "Arial Black",
            "fontsize": 72,
            "primary_color": "&H00FFFFFF",
            "secondary_color": "&H00FF4DFF",
            "outline_color": "&H00201020",
            "back_color": "&H60000000",
            "bold": 1,
            "outline": 4.5,
            "shadow": 0.0,
            "margin_v": 340,
            "uppercase": True,
            "active_word": "glow",
            "words_per_batch": 3
        },
        "premium_stack": {
            "name": "Premium Caption Stack",
            "fontname": "Arial Black",
            "fontsize": 70,
            "primary_color": "&H00FFFFFF",
            "secondary_color": "&H0000E5FF",
            "outline_color": "&H00101010",
            "back_color": "&H80000000",
            "bold": 1,
            "outline": 5.0,
            "shadow": 4.0,
            "margin_v": 340,
            "uppercase": True,
            "animation": "premium_stack",
            "words_per_batch": 4,
            "stack_after": 2
        },
        "classic_viral": {
            "name": "Classic Viral",
            "fontname": "Impact",
            "fontsize": 80,
            "primary_color": "&H00FFFFFF",
            "secondary_color": "&H00FFFFFF",
            "outline_color": "&H00000000",
            "back_color": "&H80000000",
            "bold": 1,
            "outline": 6.0,
            "shadow": 3.0,
            "spacing": 1,
            "margin_v": 340,
            "uppercase": True,
            "keyword_color": "&H0000D4FF",
            "keyword_pick": True,
            "words_per_batch": 3
        },
        "yellow_impact": {
            "name": "Yellow Impact",
            "fontname": "Anton",
            "fontsize": 84,
            "primary_color": "&H0000D4FF",
            "secondary_color": "&H0000D4FF",
            "outline_color": "&H00000000",
            "back_color": "&H90000000",
            "bold": 1,
            "outline": 7.0,
            "shadow": 3.5,
            "spacing": 1,
            "margin_v": 340,
            "uppercase": True,
            "keyword_color": "&H00FFFFFF",
            "keyword_pick": True,
            "words_per_batch": 3
        },
        "clean_modern": {
            "name": "Clean Modern",
            "emojis": False,
            "fontname": "Poppins ExtraBold",
            "fontsize": 66,
            "primary_color": "&H00FFFFFF",
            "secondary_color": "&H0000D4FF",
            "outline_color": "&H00111111",
            "back_color": "&H70000000",
            "bold": 0,
            "outline": 2.5,
            "shadow": 3.0,
            "spacing": 0,
            "margin_v": 330,
            "uppercase": False,
            "keyword_color": "",
            "active_word": "highlight",
            "words_per_batch": 4
        },
        "cinematic": {
            "name": "Cinematic",
            "emojis": False,
            "fontname": "Segoe UI Semibold",
            "fontsize": 60,
            "primary_color": "&H00FFFFFF",
            "secondary_color": "&H00FFFFFF",
            "outline_color": "&H40000000",
            "back_color": "&H40000000",
            "bold": 0,
            "outline": 14.0,
            "shadow": 0.0,
            "border_style": 3,
            "spacing": 0.5,
            "margin_v": 320,
            "uppercase": False,
            "keyword_color": "",
            "words_per_batch": 5
        },
        "word_highlight": {
            "name": "Word Highlight",
            "fontname": "Poppins ExtraBold",
            "fontsize": 74,
            "primary_color": "&H00FFFFFF",
            "secondary_color": "&H0000D4FF",
            "outline_color": "&H00000000",
            "back_color": "&H80000000",
            "bold": 0,
            "outline": 5.0,
            "shadow": 2.5,
            "spacing": 0,
            "margin_v": 340,
            "uppercase": True,
            "keyword_color": "",
            "active_word": "highlight",
            "words_per_batch": 3
        },
        "bold_creator": {
            "name": "Bold Creator",
            "fontname": "Anton",
            "fontsize": 98,
            "primary_color": "&H00FFFFFF",
            "secondary_color": "&H0000D4FF",
            "outline_color": "&H00000000",
            "back_color": "&H90000000",
            "bold": 1,
            "outline": 7.5,
            "shadow": 4.0,
            "spacing": 1,
            "margin_v": 360,
            "uppercase": True,
            "keyword_color": "&H0000D4FF",
            "active_word": "bounce",
            "words_per_batch": 2
        },
        "minimal_pro": {
            "name": "Minimal Professional",
            "emojis": False,
            "fontname": "Segoe UI Semibold",
            "fontsize": 56,
            "primary_color": "&H00FFFFFF",
            "secondary_color": "&H00FFFFFF",
            "outline_color": "&H00111111",
            "back_color": "&H60000000",
            "bold": 0,
            "outline": 2.5,
            "shadow": 1.5,
            "spacing": 0.5,
            "margin_v": 300,
            "uppercase": False,
            "keyword_color": "",
            "words_per_batch": 6
        }
    }
    CAPTION_OVERRIDE_LIMITS = {"outline": (0.0, 12.0), "shadow": (0.0, 8.0), "box_opacity": (0.0, 100.0)}
    STYLE_ALIASES = {
        "hype": "beast", "mrbeast": "beast", "cyber": "neon_glow", "flicker": "neon_glow",
        "shine": "neon_glow", "real_estate": "clean", "apple": "clean", "gradient": "pop",
        "highlighter": "bounce",
    }

    # High-impact emotional and contextual keyword categories
    POWER_CATEGORIES = {
        "money": {
            "words": {"money", "wealth", "cash", "million", "billion", "dollar", "dollars", "rich", "profit", "revenue", "broke", "financial", "fund", "funds", "cost", "costs", "price", "pay", "paid", "buy", "buying", "invest", "investor", "investors", "crypto", "bitcoin"},
            "color": "&H0000E5FF",  # Vivid Gold
            "emoji": "💰"
        },
        "fire": {
            "words": {"secret", "secrets", "truth", "viral", "crazy", "craziest", "hack", "power", "explosive", "massive", "insane", "fast", "huge", "shocking", "wild", "unbelievable"},
            "color": "&H000080FF",  # Bright Orange/Amber
            "emoji": "🔥"
        },
        "growth": {
            "words": {"growth", "scale", "scaling", "launch", "grow", "success", "winning", "win", "10x", "millionaire", "business", "company", "career", "champion", "freedom"},
            "color": "&H0000FF55",  # Neon Toxic Green
            "emoji": "🚀"
        },
        "warning": {
            "words": {"mistake", "mistakes", "wrong", "fail", "failed", "failure", "danger", "stop", "never", "ruin", "ruined", "lose", "lost", "disaster", "trap", "warning", "dead", "crisis", "worst", "fatal"},
            "color": "&H003333FF",  # Vivid Coral Red
            "emoji": "⚠️"
        },
        "brain": {
            "words": {"mindset", "focus", "focused", "brain", "think", "thinking", "lesson", "realize", "realized", "smart", "genius", "idea", "advice", "rule", "rules", "learn", "psychology"},
            "color": "&H00FFFF00",  # Electric Cyan
            "emoji": "💡"
        }
    }

    @staticmethod
    def format_timestamp(seconds: float) -> str:
        """Format seconds into ASS timestamp format: H:MM:SS.cs"""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        centiseconds = int(round((seconds - int(seconds)) * 100))
        if centiseconds >= 100:
            centiseconds = 99
        return f"{hours}:{minutes:02d}:{secs:02d}.{centiseconds:02d}"

    @classmethod
    def resolve_style(cls, style_key: str = "hormozi", overrides: Any = None) -> Dict[str, Any]:
        from core.visual_style import DARK, WHITE, YELLOW, hex_to_rgb, legible_fill, rgb_to_ass
        key = cls.STYLE_ALIASES.get(style_key, style_key)
        style = dict(cls.STYLES.get(key, cls.STYLES["hormozi"]))
        if isinstance(overrides, str):
            try:
                overrides = json.loads(overrides)
            except ValueError:
                overrides = None
        o = overrides if isinstance(overrides, dict) else {}
        static = style["secondary_color"] == style["primary_color"]

        def num(name: str) -> Optional[float]:
            lo, hi = cls.CAPTION_OVERRIDE_LIMITS[name]
            try:
                return max(lo, min(hi, float(o[name])))
            except (KeyError, TypeError, ValueError):
                return None

        if hex_to_rgb(o.get("text_color")):
            style["primary_color"] = rgb_to_ass(legible_fill(o["text_color"], DARK, WHITE))
            if static:
                style["secondary_color"] = style["primary_color"]
        if hex_to_rgb(o.get("highlight_color")):
            hl = rgb_to_ass(legible_fill(o["highlight_color"], DARK, YELLOW))
            if not static:
                style["secondary_color"] = hl
            if style.get("keyword_color", None) != "":
                style["keyword_color"] = hl
        if "bold" in o:
            style["bold"] = 1 if o["bold"] in (True, 1, "1", "true") else 0
        for name in ("outline", "shadow"):
            value = num(name)
            if value is not None:
                style[name] = value
        box = num("box_opacity")
        if box is not None:
            if box > 0:
                style["border_style"] = 3
                style["outline_color"] = rgb_to_ass((0, 0, 0), int(round(255 - box * 2.55)))
                style["outline"] = 14.0
                style["shadow"] = 0.0
            elif style.get("border_style") == 3:
                style["border_style"] = 1
                style["outline_color"] = "&H00000000"
                style["outline"] = max(3.0, num("outline") or 0.0)
        if style.get("border_style", 1) != 3:
            style["outline"] = max(float(style["outline"]), 1.5 if float(style["shadow"]) >= 3 else 2.5)
        return style

    @classmethod
    def _active_word_lines(
        cls,
        batch: List[Dict[str, Any]],
        batch_end: float,
        style: Dict[str, Any],
        enable_auto_emojis: bool,
    ) -> List[tuple]:
        mode = style["active_word"]
        prim = style["primary_color"]
        sec = style["secondary_color"]
        lines = []
        for active in range(len(batch)):
            w_start = batch[active]["start"]
            w_end = batch[active + 1]["start"] if active < len(batch) - 1 else batch_end
            parts = []
            for idx, info in enumerate(batch):
                word = info["word"]
                emph = info.get("emphasis") or {}
                if enable_auto_emojis and emph.get("is_power") and emph.get("emoji"):
                    word = f"{word} {{\\fnSegoe UI Emoji}}{emph['emoji']}{{\\fn{style['fontname']}}}"
                color = emph.get("color") or sec
                if mode == "reveal" and idx > active:
                    parts.append(f"{{\\alpha&HFF&}}{word}{{\\alpha&H00&}}")
                elif idx != active and style.get("keyword_color") and emph.get("color"):
                    parts.append(f"{{\\1c{emph['color']}}}{word}{{\\1c{prim}}}")
                elif idx != active:
                    parts.append(word)
                elif mode == "bounce":
                    parts.append(
                        f"{{\\1c{color}\\fscx132\\fscy132\\t(0,110,\\fscx114\\fscy114)}}{word}"
                        f"{{\\1c{prim}\\fscx100\\fscy100}}"
                    )
                elif mode == "glow":
                    parts.append(
                        f"{{\\1c{color}\\3c{color}\\blur8\\t(0,120,\\blur5)}}{word}"
                        f"{{\\1c{prim}\\3c{style['outline_color']}\\blur0}}"
                    )
                else:
                    parts.append(f"{{\\1c{color}\\fscy112\\t(0,90,\\fscy100)}}{word}{{\\1c{prim}}}")
            entry = "{\\fscx92\\fscy92\\t(0,90,\\fscx100\\fscy100)}" if active == 0 else ""
            lines.append((w_start, max(w_end, w_start + 0.08), entry + " ".join(parts)))
        return lines

    @classmethod
    def _analyze_word_emphasis(cls, raw_word: str) -> Dict[str, Any]:
        """Detects if a word belongs to a power category and returns emoji + custom color."""
        clean = re.sub(r"[^\w]", "", raw_word).lower()
        for cat_name, cat_data in cls.POWER_CATEGORIES.items():
            if clean in cat_data["words"]:
                return {
                    "is_power": True,
                    "color": cat_data["color"],
                    "emoji": cat_data["emoji"]
                }
        return {"is_power": False, "color": None, "emoji": None}

    @classmethod
    def _condense_headline(cls, text: str, max_words: int = 11, max_chars: int = 64) -> str:
        """
        Reduces an over-long caption to a readable on-screen title.
        Prefers the natural lead clause, then a word-budget trim. Never ends mid-word.
        """
        clean = " ".join(str(text or "").split()).strip(" .:-")
        if not clean:
            return ""
        if len(clean.split()) <= max_words and len(clean) <= max_chars:
            return clean

        # 1. Lead clause before a colon / dash / question mark is already a title.
        for sep in [": ", " \u2014 ", " - ", "? "]:
            if sep in clean:
                lead = clean.split(sep)[0].strip(" .,:;-")
                if 3 <= len(lead.split()) <= max_words and len(lead) <= max_chars:
                    return lead

        # 2. Drop a trailing explanatory clause after a comma when the lead still reads.
        if ", " in clean:
            lead = clean.split(", ")[0].strip(" .,:;-")
            if 4 <= len(lead.split()) <= max_words and len(lead) <= max_chars:
                return lead

        # 3. Word-budget trim, cutting at a word boundary.
        words: List[str] = []
        for w in clean.split():
            candidate = " ".join(words + [w])
            if len(candidate) > max_chars or len(words) >= max_words:
                break
            words.append(w)
        return " ".join(words).rstrip(" .,:;-") or clean[:max_chars].rstrip()

    @classmethod
    def format_multiline_headline(
        cls,
        text: str,
        max_chars_per_line: int = 36,
        max_lines: int = 8,
    ) -> str:
        """
        Formats top-of-video explanatory captions into balanced, readable lines for 9:16 video.
        Never drops trailing text when a caption is lengthy.
        """
        if not text:
            return ""
        clean = " ".join(re.sub(r"[\[\]]", "", str(text)).split()).strip()
        if not clean:
            return ""

        if len(clean) <= max_chars_per_line:
            return clean

        # Natural hook-to-explanation split (: — - ? !)
        for sep in [": ", " — ", " - ", "? ", "! "]:
            if sep in clean:
                idx = clean.find(sep)
                p0 = clean[:idx].strip()
                p1 = clean[idx + len(sep):].strip()
                sep_char = sep.strip()
                lead = f"{p0}{sep_char}" if sep_char in {":", "?", "!"} else f"{p0} {sep_char}"
                if p0 and p1 and len(p0.split()) >= 2:
                    lead_wrapped = cls._wrap_balanced_lines(
                        lead, max_chars_per_line=max_chars_per_line, max_lines=2
                    )
                    lead_line_count = len(lead_wrapped.split("\\N"))
                    body_wrapped = cls._wrap_balanced_lines(
                        p1,
                        max_chars_per_line=max_chars_per_line,
                        max_lines=max(1, max_lines - lead_line_count),
                    )
                    return f"{lead_wrapped}\\N{body_wrapped}"

        return cls._wrap_balanced_lines(clean, max_chars_per_line=max_chars_per_line, max_lines=max_lines)

    @classmethod
    def _wrap_balanced_lines(cls, text: str, max_chars_per_line: int = 36, max_lines: int = 6) -> str:
        clean = " ".join(str(text or "").split()).strip()
        if not clean or len(clean) <= max_chars_per_line:
            return clean

        words = clean.split()
        if len(words) <= 1:
            return clean

        # Try 2 balanced lines first if total length fits comfortably
        if len(clean) <= max_chars_per_line * 2 - 2:
            best_split = None
            best_diff = 9999
            for i in range(1, len(words)):
                l1 = " ".join(words[:i])
                l2 = " ".join(words[i:])
                if len(l1) <= max_chars_per_line and len(l2) <= max_chars_per_line:
                    diff = abs(len(l1) - len(l2))
                    if diff < best_diff:
                        best_diff = diff
                        best_split = f"{l1}\\N{l2}"
            if best_split:
                return best_split

        # Wrap into balanced lines without truncating any words
        est_lines = max(2, math.ceil(len(clean) / max(18, max_chars_per_line - 3)))
        target_len = max(16, min(max_chars_per_line, math.ceil(len(clean) / est_lines) + 4))
        lines: List[str] = []
        curr: List[str] = []
        curr_len = 0
        for w in words:
            next_len = curr_len + len(w) + (1 if curr else 0)
            if curr and (next_len > max_chars_per_line or (next_len > target_len and len(curr) >= 2)):
                lines.append(" ".join(curr))
                curr = [w]
                curr_len = len(w)
            else:
                curr.append(w)
                curr_len = next_len
        if curr:
            lines.append(" ".join(curr))

        # Avoid a single-word orphan on the final line when possible
        if len(lines) >= 2 and len(lines[-1].split()) == 1:
            prev_words = lines[-2].split()
            if len(prev_words) >= 3:
                moved = prev_words.pop()
                candidate_last = f"{moved} {lines[-1]}"
                if len(candidate_last) <= max_chars_per_line + 4:
                    lines[-2] = " ".join(prev_words)
                    lines[-1] = candidate_last

        # Merge excess lines only if strictly above max_lines by widening gently, never dropping words
        while len(lines) > max_lines:
            lines[-2] = f"{lines[-2]} {lines[-1]}"
            lines.pop()

        return "\\N".join(lines)

    @staticmethod
    def _split_hook_and_body_lines(line_elements: List[str]) -> tuple[List[str], List[str]]:
        if not line_elements:
            return [], []
        if len(line_elements) == 1:
            return line_elements, []
        for idx in range(min(2, len(line_elements) - 1)):
            stripped = line_elements[idx].rstrip()
            if stripped.endswith((":", "?", "!", "—", " -")):
                return line_elements[: idx + 1], line_elements[idx + 1 :]
        return [line_elements[0]], line_elements[1:]

    @classmethod
    def ass_filter(cls, ass_path: Any) -> str:
        from core.config import FONTS_DIR
        safe_ass = Path(ass_path).resolve().as_posix().replace(":", r"\:")
        if FONTS_DIR.exists():
            safe_fonts = FONTS_DIR.resolve().as_posix().replace(":", r"\:")
            return f"ass='{safe_ass}':fontsdir='{safe_fonts}'"
        return f"ass='{safe_ass}'"

    @staticmethod
    def _load_caption_font(font_file: str, size: int):
        try:
            from PIL import ImageFont
            from core.config import FONTS_DIR
            path = FONTS_DIR / font_file
            if path.exists():
                return ImageFont.truetype(str(path), size)
        except Exception:
            pass
        return None

    @classmethod
    def _measure_ass_width(cls, font, fs: int, text: str) -> float:
        if font is None:
            return len(text) * fs * 0.52
        ascent, descent = font.getmetrics()
        return font.getlength(text) * fs / max(1, ascent + descent)

    @classmethod
    def _pick_highlight_word(cls, words: List[str]) -> int:
        best_idx, best_score = -1, 0.0
        for idx, raw in enumerate(words):
            clean = re.sub(r"[^\w$%]", "", raw).lower()
            if not clean or clean in cls.HIGHLIGHT_SKIP_WORDS:
                continue
            score = float(len(clean))
            if re.search(r"\d", clean):
                score += 8.0
            if cls._analyze_word_emphasis(clean).get("is_power"):
                score += 6.0
            if score > best_score:
                best_idx, best_score = idx, score
        return best_idx if best_score >= 5 else -1

    @classmethod
    def _layout_box_caption(cls, text: str, tc_style: Dict[str, Any], max_width: int = 940):
        words = text.split() or [""]
        for fs in (96, 90, 84, 78, 72, 66, 60):
            font = cls._load_caption_font(tc_style.get("font_file", ""), fs)
            lines: List[List[str]] = [[]]
            for w in words:
                trial = " ".join(lines[-1] + [w])
                if lines[-1] and cls._measure_ass_width(font, fs, trial) > max_width:
                    lines.append([w])
                else:
                    lines[-1].append(w)
            if len(lines) <= 3:
                break
        count = len(lines)
        if 2 <= count <= 3 and len(words) <= 16:
            best = None
            n = len(words)
            cuts = [(i,) for i in range(1, n)] if count == 2 else [
                (i, j) for i in range(1, n - 1) for j in range(i + 1, n)
            ]
            for cut in cuts:
                bounds = (0,) + cut + (n,)
                trial = [words[bounds[k]:bounds[k + 1]] for k in range(count)]
                trial_w = [cls._measure_ass_width(font, fs, " ".join(ln)) for ln in trial]
                if max(trial_w) > max_width:
                    continue
                score = max(trial_w) - min(trial_w) * 0.35
                if best is None or score < best[0]:
                    best = (score, trial)
            if best:
                lines = best[1]
        widths = [cls._measure_ass_width(font, fs, " ".join(ln)) for ln in lines]
        return lines, widths, fs

    @classmethod
    def _box_caption_events(
        cls,
        text: str,
        tc_style: Dict[str, Any],
        top_y: int,
        h_start: str,
        h_end: str,
    ) -> List[str]:
        lines, widths, fs = cls._layout_box_caption(text, tc_style)
        all_words = [w for ln in lines for w in ln]
        hi = cls._pick_highlight_word(all_words)
        line_h = fs + 12
        pad_x, pad_y = 34, 7
        has_box = tc_style.get("box_alpha", "FF").upper() != "FF"
        events: List[str] = []
        cursor = 0
        center_x = 540
        for i, (line_words, width) in enumerate(zip(lines, widths)):
            y = top_y + i * line_h
            if has_box:
                half = int(width / 2) + pad_x
                rect = cls._rounded_rect_ass_path(
                    center_x - half, y - pad_y, center_x + half, y + fs + pad_y, radius=20
                )
                events.append(
                    f"Dialogue: 0,{h_start},{h_end},TopicHeaderBg,,0,0,0,,"
                    f"{{\\pos(0,0)\\p1\\bord0\\shad0\\1c{tc_style['box_color']}\\1a&H{tc_style['box_alpha']}&}}{rect}{{\\p0}}"
                )
            parts = []
            for w in line_words:
                if cursor == hi:
                    parts.append(f"{{\\1c{tc_style['highlight_color']}}}{w}{{\\1c{tc_style['text_color']}}}")
                else:
                    parts.append(w)
                cursor += 1
            events.append(
                f"Dialogue: 2,{h_start},{h_end},TopicHeader,,0,0,0,,"
                f"{{\\an8\\pos({center_x},{y})\\fs{fs}\\1c{tc_style['text_color']}}}" + " ".join(parts)
            )
        return events

    @staticmethod
    def _rounded_rect_ass_path(left: int, top: int, right: int, bottom: int, radius: int = 24) -> str:
        r = max(4, min(radius, (right - left) // 3, (bottom - top) // 3))
        c = max(2, int(round(r * 0.45)))
        return (
            f"m {left + r} {top} "
            f"l {right - r} {top} "
            f"b {right - c} {top} {right} {top + c} {right} {top + r} "
            f"l {right} {bottom - r} "
            f"b {right} {bottom - c} {right - c} {bottom} {right - r} {bottom} "
            f"l {left + r} {bottom} "
            f"b {left + c} {bottom} {left} {bottom - c} {left} {bottom - r} "
            f"l {left} {top + r} "
            f"b {left} {top + c} {left + c} {top} {left + r} {top}"
        )

    @classmethod
    def create_ass_file(
        cls,
        words: List[Dict[str, Any]],
        output_path: Path,
        style_key: str = "hormozi",
        words_per_batch: int = 3,
        clip_start_offset: float = 0.0,
        clip_duration: Optional[float] = None,
        topic_headline: Optional[str] = None,
        part_info: Optional[str] = None,
        show_headline_banner: bool = True,
        enable_auto_emojis: bool = True,
        layout_mode: str = "speaker_focus",
        top_space: int = 450,
        video_h: int = 608,
        top_padding: float = 0.0,
        bottom_padding: float = 0.0,
        caption_font_size: Optional[int] = None,
        caption_bottom_margin: Optional[int] = None,
        headline_top_margin: Optional[int] = None,
        top_caption_style: str = "editorial_glass",
        caption_overrides: Any = None
    ) -> Path:
        """
        Creates an animated .ass subtitle file with:
        1. Word-by-word kinetic karaoke highlighting in the lower third or dedicated bottom canvas.
        2. Submagic-style Power Keyword Highlighting and Auto-Emojis.
        3. Styled Explanatory Top Caption Card/Banner visible across the whole clip.
        4. Multi-part series indicator (e.g. PART 1/2) if in parting mode.
        5. Adaptive vertical alignment respecting Top and Bottom Safe Area Padding,
           automatically allowing lengthy top captions to overlap smoothly onto the video.
        """
        style = cls.resolve_style(style_key, caption_overrides)
        enable_auto_emojis = enable_auto_emojis and style.get("emojis", True)
        tc_style_key = str(top_caption_style or "editorial_glass").strip().lower()
        tc_style = cls.TOP_CAPTION_STYLES.get(tc_style_key, cls.TOP_CAPTION_STYLES["editorial_glass"])
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        top_pct = max(0.0, min(45.0, float(top_padding))) / 100.0
        bottom_pct = max(0.0, min(45.0, float(bottom_padding))) / 100.0
        if top_pct + bottom_pct > 0.80:
            scale_pad = 0.80 / (top_pct + bottom_pct)
            top_pct *= scale_pad
            bottom_pct *= scale_pad

        top_pad_px = int(round(1920 * top_pct))
        bottom_pad_px = int(round(1920 * bottom_pct))
        available_h = max(100, 1920 - top_pad_px - bottom_pad_px)
        has_padding = (top_pad_px > 0 or bottom_pad_px > 0)

        is_fit_canvas = layout_mode in ["fit_canvas", "fit_center", "fit_hook", "fit_video"]

        # 1. Pre-format Top Explanatory Caption to dynamically compute adaptive dimensions
        line_count = 1
        line_elements: List[str] = []
        hook_lines: List[str] = []
        body_lines: List[str] = []
        formatted_headline = ""
        raw_headline = ""
        if show_headline_banner:
            raw_headline = " ".join(re.sub(r"[\[\]]", "", str(topic_headline or "Viral Podcast Highlight")).split()).strip()
            if tc_style.get("uppercase"):
                raw_headline = raw_headline.upper()
            if part_info and part_info.lower() not in raw_headline.lower():
                part_badge = part_info.upper() if tc_style.get("uppercase") else part_info
                raw_headline = f"{raw_headline} ({part_badge})"
            is_box_caption = tc_style.get("renderer") == "boxes"
            if is_box_caption:
                raw_headline = cls._condense_headline(raw_headline, max_words=12, max_chars=72)
            else:
                raw_headline = cls._condense_headline(raw_headline, max_words=11, max_chars=64)
            max_chars = 22
            formatted_headline = cls.format_multiline_headline(raw_headline, max_chars_per_line=max_chars, max_lines=3)
            line_elements = [ln for ln in formatted_headline.split("\\N") if ln.strip()]
            line_count = max(1, len(line_elements))
            hook_lines = line_elements

        # One uniform, confident title size. No per-line-size jitter.
        if line_count <= 1:
            header_font_size = 66
        elif line_count == 2:
            header_font_size = 60
        else:
            header_font_size = 54
        line_h = int(round(header_font_size * 1.24))
        est_text_h = line_h * line_count
        card_pad_v = 30 if tc_style["has_card"] else 0
        est_banner_h = est_text_h + card_pad_v * 2
        if tc_style.get("renderer") == "boxes" and raw_headline:
            box_lines, _, box_fs = cls._layout_box_caption(raw_headline, tc_style)
            est_banner_h = len(box_lines) * (box_fs + 12) + 14

        banner_dialogue_line = ""
        if show_headline_banner and formatted_headline:
            hook_tag = f"\\fs{header_font_size}\\b1\\c{tc_style['hook_color']}&"
            banner_dialogue_line = f"{{{hook_tag}}}" + "\\N".join(hook_lines)

        if is_fit_canvas:
            actual_top_space = top_pad_px if has_padding else max(80, min(950, top_space))
            bottom_space = max(160, 1920 - (actual_top_space + video_h))
            active_margin_v = max(120, int(bottom_space / 2))
            if bottom_pad_px > 0:
                fit_video_h = min(max(1, video_h), available_h)
                video_bottom_px = top_pad_px + (available_h + fit_video_h) / 2
                active_margin_v = max(0, int(round(1920 - video_bottom_px)))
            if est_banner_h <= max(0, actual_top_space - 60):
                header_margin_v = max(35, int((actual_top_space - est_banner_h) / 2))
                if top_pad_px > 0:
                    header_margin_v += 20
            else:
                # Lengthy caption exceeds free top space: anchor cleanly and let it overlap onto the video
                header_margin_v = 104
        elif layout_mode == "split_screen":
            if bottom_pad_px > 0:
                active_margin_v = bottom_pad_px
            else:
                split_h = available_h // 2
                active_margin_v = max(240, bottom_pad_px + split_h - 70)

            if top_pad_px > 0 and est_banner_h <= max(0, top_pad_px - 60):
                header_margin_v = max(35, int((top_pad_px - est_banner_h) / 2)) + 20
            else:
                header_margin_v = 104 if top_pad_px > 0 else 124
        else:
            if bottom_pad_px > 0:
                active_margin_v = bottom_pad_px
            else:
                active_margin_v = style.get("margin_v", 340)

            if top_pad_px >= 180 and est_banner_h <= max(0, top_pad_px - 60):
                header_margin_v = max(35, int((top_pad_px - est_banner_h) / 2)) + 20
            else:
                # Either little/no top padding or lengthy caption: anchor near top safe zone and overlap video
                header_margin_v = 104 if top_pad_px > 0 else 124

        if bottom_pad_px > 0:
            active_margin_v += 10
        active_margin_v += cls.CAPTION_BASELINE_LIFT_PX

        if caption_font_size is not None:
            caption_font_size = max(56, min(96, int(caption_font_size)))
        else:
            caption_font_size = style["fontsize"]
        if caption_bottom_margin is not None:
            active_margin_v = max(
                0,
                min(1000, int(caption_bottom_margin)),
                bottom_pad_px + 10
            )
        if headline_top_margin is not None:
            header_margin_v = max(
                0,
                min(800, int(headline_top_margin))
            )

        card_alpha = tc_style.get("card_alpha", "00")
        card_border_alpha = tc_style.get("card_border_alpha", "00")
        # Card geometry, shared by the drawn panel and the text style margins.
        card_side_margin = 54
        card_rail_w = 8
        card_pad_l = 34
        card_pad_r = 26
        text_left_px = card_side_margin + card_pad_l + card_rail_w + 10
        header = f"""[Script Info]
Title: Hookline Subtitles
ScriptType: v4.00+
WrapStyle: 0
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.601
PlayResX: 1080
PlayResY: 1920

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{style['fontname']},{caption_font_size},{style['primary_color']},{style['secondary_color']},{style['outline_color']},{style['back_color']},{style['bold']},{style.get('italic', 0)},0,0,100,100,{style.get('spacing', 2)},0,{style.get('border_style', 1)},{style['outline']},{style['shadow']},2,{cls.CAPTION_SIDE_MARGIN_PX},{cls.CAPTION_SIDE_MARGIN_PX},{active_margin_v},1
Style: TopicHeaderBg,Arial,20,&H{card_alpha}000000,&H{card_alpha}000000,&H{card_border_alpha}000000,&H00000000,0,0,0,0,100,100,0,0,1,1.2,0,7,0,0,0,1
Style: TopicHeaderAccent,Arial,20,{tc_style['accent_bar']},{tc_style['accent_bar']},{tc_style['accent_bar']},&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1
Style: TopicHeader,{tc_style['fontname']},{header_font_size},{tc_style['hook_color']},{tc_style['body_color']},{tc_style['outline_color']},{tc_style.get('back_color', '&H00000000')},{tc_style.get('bold', 1)},0,0,0,100,100,0.2,0,1,{tc_style['outline']},{tc_style['shadow']},7,{text_left_px},0,{header_margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

        events = []
        total_duration = clip_duration if clip_duration and clip_duration > 0 else 60.0

        # 1. Top Explanatory Caption Card & Text (0:00 to End; overlaps video cleanly if lengthy)
        if show_headline_banner and formatted_headline:
            h_start = cls.format_timestamp(0.0)
            h_end = cls.format_timestamp(total_duration)
            if tc_style.get("renderer") == "boxes":
                events.extend(cls._box_caption_events(raw_headline, tc_style, header_margin_v, h_start, h_end))
            elif tc_style["has_card"] and line_elements:
                side_margin = card_side_margin
                rail_w = card_rail_w
                pad_l = card_pad_l
                pad_r = card_pad_r
                pad_v = 26
                # Segoe UI Semibold averages ~0.44em per character at these sizes.
                char_w = header_font_size * 0.44
                longest_chars = max(len(ln) for ln in line_elements)
                text_w = int(longest_chars * char_w)
                card_w = max(420, min(1080 - side_margin * 2, text_w + pad_l + pad_r + rail_w))
                card_left = side_margin
                card_right = card_left + card_w
                card_top = max(14, header_margin_v - pad_v)
                card_bottom = min(1900, header_margin_v + est_text_h + pad_v)
                rect_path = cls._rounded_rect_ass_path(card_left, card_top, card_right, card_bottom, radius=16)
                events.append(
                    f"Dialogue: 0,{h_start},{h_end},TopicHeaderBg,,0,0,0,,{{\\pos(0,0)\\p1}}{rect_path}{{\\p0}}"
                )
                if tc_style.get("accent_align") == "left":
                    rail_top = card_top + 16
                    rail_bottom = card_bottom - 16
                    rail_path = (
                        f"m {card_left + 14} {rail_top} "
                        f"l {card_left + 14 + rail_w} {rail_top} "
                        f"l {card_left + 14 + rail_w} {rail_bottom} "
                        f"l {card_left + 14} {rail_bottom}"
                    )
                    events.append(
                        f"Dialogue: 1,{h_start},{h_end},TopicHeaderAccent,,0,0,0,,{{\\pos(0,0)\\p1}}{rail_path}{{\\p0}}"
                    )
            # Text is anchored to the same left rail via the style's MarginL/MarginV.
            if tc_style.get("renderer") != "boxes":
                events.append(
                    f"Dialogue: 2,{h_start},{h_end},TopicHeader,,0,0,0,,{banner_dialogue_line}"
                )

        # 2. Filter and normalize spoken words relative to clip start
        normalized_words = []
        for w in words:
            w_start = max(0.0, w["start"] - clip_start_offset)
            w_end = max(w_start + 0.08, w["end"] - clip_start_offset)
            text = w["word"].strip()
            if style["uppercase"]:
                text = text.upper()
            if text:
                emphasis = cls._analyze_word_emphasis(w["word"])
                if "keyword_color" in style and emphasis["is_power"]:
                    emphasis["color"] = style["keyword_color"] or None
                normalized_words.append({
                    "word": text,
                    "start": w_start,
                    "end": w_end,
                    "emphasis": emphasis
                })

        if not normalized_words:
            output_path.write_text(header + "\n".join(events) + "\n", encoding="utf-8")
            return output_path

        # Group words into short punchy spoken batches (2-3 words for vertical)
        batches = []
        curr_batch = []
        batch_size = max(1, min(6, int(style.get("words_per_batch", words_per_batch))))
        for w in normalized_words:
            curr_batch.append(w)
            has_break = any(p in w["word"] for p in [".", "?", "!", ","])
            if len(curr_batch) >= batch_size or (has_break and len(curr_batch) >= 2):
                batches.append(curr_batch)
                curr_batch = []
        if curr_batch:
            batches.append(curr_batch)

        # Generate karaoke events for each batch
        for batch_index, batch in enumerate(batches):
            batch_start = batch[0]["start"]
            batch_end = batch[-1]["end"]
            batch_end = max(batch_end, batch_start + 0.35)

            start_str = cls.format_timestamp(batch_start)
            end_str = cls.format_timestamp(batch_end)

            if style.get("active_word"):
                for w_start, w_end, w_text in cls._active_word_lines(batch, batch_end, style, enable_auto_emojis):
                    events.append(
                        f"Dialogue: 0,{cls.format_timestamp(w_start)},{cls.format_timestamp(w_end)},Default,,0,0,0,,{w_text}"
                    )
                continue

            karaoke_text_parts = []
            if style.get("keyword_pick") and style.get("keyword_color") and not any(
                (w.get("emphasis") or {}).get("color") for w in batch
            ):
                pick = cls._pick_highlight_word([w["word"] for w in batch])
                if pick >= 0:
                    batch[pick]["emphasis"] = {**batch[pick]["emphasis"], "is_power": True, "color": style["keyword_color"], "emoji": None}
            for w_idx, word_info in enumerate(batch):
                # Calculate active duration until next word or word end to keep highlight perfectly synced
                if w_idx < len(batch) - 1:
                    next_start = batch[w_idx + 1]["start"]
                    dur_sec = max(0.10, next_start - word_info["start"])
                else:
                    dur_sec = max(0.12, word_info["end"] - word_info["start"])

                dur_cs = int(round(dur_sec * 100))
                dur_cs = max(8, dur_cs)

                display_word = word_info["word"]
                emph = word_info.get("emphasis") or {}
                kw_color = emph.get("color")
                color_tag = f"\\1c{kw_color}" if kw_color else ""
                if kw_color and "keyword_color" in style:
                    color_tag += f"\\2c{kw_color}"

                # If word has power keyword and auto-emojis are enabled
                if enable_auto_emojis and emph.get("is_power") and emph.get("emoji"):
                    # Use explicit font switch for emoji to prevent Impact baseline jumping or font fallback corruption
                    display_word = f"{display_word} {{\\fnSegoe UI Emoji\\1c&H00FFFFFF}}{emph['emoji']}{{\\fn{style['fontname']}}}"
                    karaoke_text_parts.append(
                        f"{{\\kf{dur_cs}{color_tag}}}{display_word}"
                        f"{{\\1c{style['primary_color']}\\2c{style['secondary_color']}}}"
                    )
                elif emph.get("is_power") and kw_color:
                    karaoke_text_parts.append(
                        f"{{\\kf{dur_cs}{color_tag}}}{display_word}"
                        f"{{\\1c{style['primary_color']}\\2c{style['secondary_color']}}}"
                    )
                elif style.get("word_gradient"):
                    gradient = style["word_gradient"][(batch_index + w_idx) % len(style["word_gradient"])]
                    karaoke_text_parts.append(
                        f"{{\\kf{dur_cs}\\2c{gradient}}}{display_word}"
                        f"{{\\1c{style['primary_color']}\\2c{style['secondary_color']}}}"
                    )
                else:
                    karaoke_text_parts.append(f"{{\\kf{dur_cs}}}{display_word}")

            stack_after = int(style.get("stack_after", 0))
            if stack_after:
                batch_text = "".join(
                    ("" if idx == 0 else ("\\N" if idx == stack_after else " "))
                    + part
                    for idx, part in enumerate(karaoke_text_parts)
                )
            else:
                batch_text = " ".join(karaoke_text_parts)

            animation = style.get("animation")
            if animation == "slide_up":
                end_y = max(0, 1920 - active_margin_v)
                start_y = min(1919, end_y + 36)
                animated_line = (
                    f"{{\\move(540,{start_y},540,{end_y},0,170)\\fad(0,100)"
                    f"\\fscx94\\fscy94\\t(0,170,\\fscx100\\fscy100)}}{batch_text}"
                )
            elif animation == "pop":
                animated_line = (
                    f"{{\\fscx72\\fscy72\\t(0,120,\\fscx112\\fscy112)"
                    f"\\t(120,210,\\fscx100\\fscy100)}}{batch_text}"
                )
            elif animation == "premium_stack":
                animated_line = f"{{\\fad(90,120)\\fscx96\\t(0,130,\\fscx100)}}{batch_text}"
            else:
                animated_line = f"{{\\fscx106\\fscy106\\t(0,70,\\fscx100\\fscy100)}}{batch_text}"

            events.append(f"Dialogue: 0,{start_str},{end_str},Default,,0,0,0,,{animated_line}")

        content = header + "\n".join(events) + "\n"
        output_path.write_text(content, encoding="utf-8")
        return output_path
