import math
import os
import re
import json
import random
import subprocess
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

from .ai_engine import AIEngineError, MultiModelAIEngine
from .config import FFMPEG_PATH, TEMP_DIR
from .image_studio import ImageStudio
from .visual_style import DARK, YELLOW, legible_fill, readable_ink, rgb_to_hex

# High-impact typography paths with fallbacks
FONT_IMPACT = "C:/Windows/Fonts/impact.ttf"
FONT_ARIAL_BLACK = "C:/Windows/Fonts/ariblk.ttf"
FONT_ARIAL_BOLD = "C:/Windows/Fonts/arialbd.ttf"
FONT_SEGOE_BOLD = "C:/Windows/Fonts/segoeuib.ttf"
FONT_SEGOE_REG = "C:/Windows/Fonts/segoeui.ttf"
FONT_TREBUCHET_BOLD = "C:/Windows/Fonts/trebucbd.ttf"

def get_font(path: str, size: int) -> ImageFont.FreeTypeFont:
    """Loads a TTF font with multi-tier fallback to system bold fonts."""
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        fallback_candidates = [
            "C:/Windows/Fonts/impact.ttf",
            "C:/Windows/Fonts/ariblk.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
            "C:/Windows/Fonts/segoeuib.ttf",
            "arialbd.ttf"
        ]
        for fb in fallback_candidates:
            try:
                return ImageFont.truetype(fb, size)
            except Exception:
                continue
        return ImageFont.load_default()

def parse_color(color_val: Any, default_rgb: Tuple[int, int, int] = (255, 214, 0)) -> Tuple[int, int, int]:
    """Parses hex or name string into RGB tuple."""
    if isinstance(color_val, (tuple, list)) and len(color_val) >= 3:
        return (int(color_val[0]), int(color_val[1]), int(color_val[2]))
    if isinstance(color_val, str):
        c = color_val.strip().lower()
        named = {
            "yellow": (255, 214, 0),
            "gold": (255, 195, 0),
            "green": (34, 197, 94),
            "cyan": (0, 229, 255),
            "blue": (56, 189, 248),
            "red": (255, 59, 48),
            "orange": (255, 140, 0),
            "white": (255, 255, 255)
        }
        if c in named:
            return named[c]
        if c.startswith("#"):
            hex_str = c.lstrip("#")
            if len(hex_str) == 6:
                try:
                    return (
                        int(hex_str[0:2], 16),
                        int(hex_str[2:4], 16),
                        int(hex_str[4:6], 16)
                    )
                except Exception:
                    pass
    return default_rgb

def draw_text_with_stroke_and_shadow(
    draw: ImageDraw.ImageDraw,
    xy: tuple,
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: tuple,
    stroke_fill: tuple = (0, 0, 0, 255),
    stroke_width: int = 6,
    shadow_offset: tuple = (4, 6),
    shadow_color: tuple = (0, 0, 0, 240)
) -> None:
    """
    Draws text with a thick outline stroke plus directional 3D drop shadow
    to guarantee 100% crystal-clear readability against any video background.
    """
    x, y = xy
    sx, sy = shadow_offset
    for dx, dy in [(sx, sy), (sx + 2, sy + 2), (sx - 1, sy + 2)]:
        draw.text((x + dx, y + dy), text, font=font, fill=shadow_color, stroke_width=stroke_width, stroke_fill=shadow_color)
    draw.text((x, y), text, font=font, fill=fill, stroke_width=stroke_width, stroke_fill=stroke_fill)


class SmartFrameSelector:
    """
    Intelligent speaker frame extractor powered by OpenCV YuNet DNN:
    1. Analyzes multiple keyframes across the clip (at 10%, 25%, 40%, 55%, 70%, 85%).
    2. Measures face presence, face size, bounding box coordinates, and detection confidence.
    3. Evaluates image sharpness via Laplacian variance (detects & rejects motion blur).
    4. Evaluates eye/facial clarity and open expression.
    5. Preserves 100% of the real person's natural appearance (never AI-hallucinates or swaps).
    6. Identifies whether the clip has a single speaker or a host+guest pair.
    """

    @classmethod
    def _extract_ffmpeg_frame(
        cls,
        video_path: str,
        output_frame_path: str,
        timestamp_sec: float
    ) -> Dict[str, Any]:
        output_path = Path(output_frame_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            FFMPEG_PATH, "-y",
            "-ss", f"{max(0.0, timestamp_sec):.2f}",
            "-i", str(video_path),
            "-vframes", "1",
            "-q:v", "2",
            str(output_path)
        ]
        try:
            result = subprocess.run(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=8
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return {"success": False, "reason": f"FFmpeg frame extraction failed: {exc}"}
        if (
            result.returncode != 0
            or not output_path.is_file()
            or output_path.stat().st_size == 0
            or cv2.imread(str(output_path)) is None
        ):
            return {"success": False, "reason": "FFmpeg did not produce a speaker frame"}
        return {
            "success": True,
            "timestamp": max(0.0, timestamp_sec),
            "is_dual": False,
            "faces": [],
        }

    @classmethod
    def select_best_speaker_frame(
        cls,
        video_path: str,
        output_frame_path: str,
        start_sec: float = 0.0,
        duration: float = 60.0,
        crop_filter: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Samples candidates from video, scores them, and exports the highest-quality
        frame to output_frame_path.
        Returns metadata: {timestamp, faces, is_dual_speaker, face_coords, sharpness}
        """
        from .face_tracker import SmartFaceTracker
        tracker = SmartFaceTracker()

        vid_p = Path(video_path)
        if not vid_p.exists():
            return {"success": False, "reason": "Video file not found"}

        cap = cv2.VideoCapture(str(vid_p))
        if not cap.isOpened():
            cap.release()
            fallback_ts = max(0.0, start_sec + min(2.0, duration * 0.25))
            return cls._extract_ffmpeg_frame(
                str(video_path), output_frame_path, fallback_ts
            )

        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        total_video_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        video_total_sec = total_video_frames / fps if fps > 0 else 60.0

        clip_start = max(0.0, min(video_total_sec - 1.0, start_sec))
        clip_dur = max(1.0, min(video_total_sec - clip_start, duration))

        # Sample 7 distinct intervals inside the clip duration
        sample_ratios = [0.12, 0.25, 0.38, 0.52, 0.65, 0.78, 0.88]
        candidates = []

        for r in sample_ratios:
            target_sec = clip_start + (r * clip_dur)
            cap.set(cv2.CAP_PROP_POS_MSEC, target_sec * 1000.0)
            ret, frame = cap.read()
            if not ret or frame is None:
                continue

            faces = tracker.detect_faces(frame)
            if not faces:
                # Still record frame with low baseline score as fallback
                gray_all = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                blur_val = float(cv2.Laplacian(gray_all, cv2.CV_64F).var())
                candidates.append({
                    "score": 10.0 + min(50.0, blur_val * 0.5),
                    "timestamp": target_sec,
                    "frame": frame,
                    "faces": [],
                    "sharpness": blur_val,
                    "is_dual": False
                })
                continue

            # Classify single vs dual speaker
            is_dual = len(faces) >= 2
            # Prominent face
            best_face = max(faces, key=lambda f: f["w"] * f["h"])
            fx, fy, fw, fh = best_face["x"], best_face["y"], best_face["w"], best_face["h"]

            # Crop face area to measure sharpness precisely
            pad_h, pad_w = frame.shape[:2]
            f_crop = frame[max(0, fy):min(pad_h, fy + fh), max(0, fx):min(pad_w, fx + fw)]
            if f_crop.size > 0:
                gray_f = cv2.cvtColor(f_crop, cv2.COLOR_BGR2GRAY)
                sharpness = float(cv2.Laplacian(gray_f, cv2.CV_64F).var())
            else:
                sharpness = 20.0

            # Quality scoring function:
            # - Face detection confidence (0-1 -> 0-100)
            # - Face size (larger face = better resolution/clarity for thumbnail)
            # - Sharpness (Laplacian variance, penalty for blur < 15.0)
            # - Penalty for awkward face close to extreme edge
            face_area_ratio = (fw * fh) / float(pad_h * pad_w)
            blur_score = min(80.0, sharpness * 1.5)
            if sharpness < 12.0:
                blur_score -= 40.0  # heavy motion blur penalty

            edge_dist_x = min(best_face["cx"], pad_w - best_face["cx"]) / float(pad_w)
            center_bonus = 20.0 if edge_dist_x > 0.15 else 0.0

            total_score = (best_face["score"] * 100.0) + blur_score + (face_area_ratio * 300.0) + center_bonus

            candidates.append({
                "score": total_score,
                "timestamp": target_sec,
                "frame": frame,
                "faces": faces,
                "best_face": best_face,
                "sharpness": sharpness,
                "is_dual": is_dual
            })

        cap.release()

        if not candidates:
            fallback_ts = clip_start + min(2.0, clip_dur * 0.25)
            return cls._extract_ffmpeg_frame(
                str(video_path), output_frame_path, fallback_ts
            )

        # Select highest-scoring candidate
        candidates.sort(key=lambda c: c["score"], reverse=True)
        winner = candidates[0]

        best_ts = winner["timestamp"]
        # Save winner frame directly
        if not cv2.imwrite(str(output_frame_path), winner["frame"]):
            return {"success": False, "reason": "Could not save the selected speaker frame"}

        return {
            "success": True,
            "timestamp": best_ts,
            "score": winner["score"],
            "sharpness": winner["sharpness"],
            "faces": winner["faces"],
            "is_dual": winner["is_dual"],
            "best_face": winner.get("best_face")
        }


class TopicAwareBackdrop:
    """
    Renders high-end, subtle, topic-specific documentary elements into the thumbnail
    composition so the thumbnail looks like a multi-million-view podcast production.
    """

    @classmethod
    def detect_topic_genre(cls, topic: str, transcript: str) -> str:
        """Classifies topic into standard podcast documentary categories."""
        combined = f"{topic} {transcript}".lower()

        if any(k in combined for k in ["longevity", "aging", "lifespan", "dna", "cell", "mitochondria", "healthspan", "outlive"]):
            return "longevity"
        elif any(k in combined for k in ["heart", "cardio", "blood", "pressure", "artery", "ecg", "cardiovascular"]):
            return "heart_health"
        elif any(k in combined for k in ["brain", "mind", "memory", "focus", "dopamine", "neuro", "adhd", "psychology", "mental"]):
            return "brain_health"
        elif any(k in combined for k in ["nutrition", "diet", "sugar", "protein", "gut", "fasting", "food", "calorie", "eating"]):
            return "nutrition"
        elif any(k in combined for k in ["muscle", "fitness", "workout", "training", "gym", "body", "exercise", "strength"]):
            return "fitness"
        elif any(k in combined for k in ["money", "business", "wealth", "invest", "finance", "revenue", "scale", "ceo", "market", "sales"]):
            return "business_finance"
        elif any(k in combined for k in ["ai", "tech", "software", "code", "model", "algorithm", "robot", "future", "digital", "data"]):
            return "technology_ai"
        elif any(k in combined for k in ["scared", "fear", "danger", "warning", "mistake", "truth", "secret", "exposed", "burn"]):
            return "high_drama"
        else:
            return "editorial_studio"

    @classmethod
    def render_procedural_backdrop(
        cls,
        draw: ImageDraw.ImageDraw,
        W: int,
        H: int,
        genre: str,
        accent_rgb: Tuple[int, int, int] = (255, 214, 0)
    ) -> None:
        """
        Draws subtle, elegant, low-opacity scientific and technical visual accents
        into the left / upper-left / lower-left background areas.
        """
        if genre == "longevity":
            # 1. Subtle glowing DNA double-helix in upper left
            for t in range(0, 360, 14):
                y = 190 + t
                x1 = int(190 + 75 * np.sin(t * 0.038))
                x2 = int(190 - 75 * np.sin(t * 0.038))
                draw.line([(x1, y), (x2, y)], fill=(0, 200, 255, 60), width=2)
                draw.ellipse([x1 - 4, y - 4, x1 + 4, y + 4], fill=(0, 225, 255, 160))
                draw.ellipse([x2 - 4, y - 4, x2 + 4, y + 4], fill=(255, 130, 210, 140))

            # 2. Glowing cinematic hourglass in lower left (Y: 1350-1720)
            cls._draw_glowing_hourglass(draw, hx=170, hy=1530)

        elif genre == "heart_health":
            # Glowing ECG monitor line across mid-bottom
            pts = []
            for x in range(60, 480, 5):
                if 230 <= x <= 275:
                    if x == 235: y = 1485
                    elif x == 245: y = 1410
                    elif x == 255: y = 1580
                    elif x == 265: y = 1465
                    else: y = 1500
                else:
                    y = 1500 + int(np.sin(x * 0.08) * 5)
                pts.append((x, y))
            draw.line(pts, fill=(0, 229, 255, 140), width=3)
            draw.ellipse([243, 1408, 247, 1412], fill=(255, 255, 255, 240))

        elif genre == "brain_health":
            # Neural network constellation nodes in upper left
            nodes = [
                (120, 240), (220, 200), (320, 250), (160, 340),
                (280, 330), (210, 430), (340, 420), (130, 480)
            ]
            for i, n1 in enumerate(nodes):
                for n2 in nodes[i+1:]:
                    dist = math.hypot(n1[0]-n2[0], n1[1]-n2[1])
                    if dist < 160:
                        draw.line([n1, n2], fill=(0, 215, 255, 50), width=1)
            for n in nodes:
                draw.ellipse([n[0]-5, n[1]-5, n[0]+5, n[1]+5], fill=(0, 235, 255, 180))

        elif genre == "business_finance":
            # Clean financial grid & upward golden trajectory
            for i, gx in enumerate(range(80, 420, 55)):
                gy_base = 1540 - i * 32
                draw.line([gx, gy_base - 45, gx, gy_base + 25], fill=(34, 197, 94, 140), width=2)
                draw.rectangle([gx - 10, gy_base - 30, gx + 10, gy_base + 12], fill=(34, 197, 94, 180))
            trend_pts = [(80, 1520), (135, 1490), (190, 1465), (245, 1410), (300, 1375), (355, 1320), (410, 1260)]
            draw.line(trend_pts, fill=(255, 214, 0, 190), width=4)

        elif genre == "technology_ai":
            # Circuit lattice micro-grid
            for cx in range(80, 440, 70):
                draw.line([(cx, 1320), (cx, 1680)], fill=(0, 229, 255, 40), width=1)
            for cy in range(1320, 1700, 60):
                draw.line([(80, cy), (440, cy)], fill=(0, 229, 255, 40), width=1)
                draw.ellipse([220 - 4, cy - 4, 220 + 4, cy + 4], fill=(0, 240, 255, 160))

        else:
            # Universal cinematic rim vignette & architectural studio depth
            for r in range(240, 60, -30):
                alpha = int(14 * (1.0 - r / 240.0))
                draw.ellipse([W - r, 300 - r, W + r, 300 + r], fill=(255, 200, 100, alpha))

    @classmethod
    def _draw_glowing_hourglass(cls, draw: ImageDraw.ImageDraw, hx: int = 170, hy: int = 1530) -> None:
        """Draws a refined glowing hourglass icon matching the Peter Attia reference."""
        # Ambient warm glow
        for r in range(150, 40, -25):
            alpha = int(18 * (1.0 - r / 150.0))
            draw.ellipse([hx - r, hy - r, hx + r, hy + r], fill=(255, 180, 50, alpha))

        # Wooden caps (beveled mahogany & brass)
        draw.rounded_rectangle([hx - 90, hy - 180, hx + 90, hy - 158], radius=6, fill=(130, 80, 45, 240), outline=(210, 150, 90, 255), width=2)
        draw.rounded_rectangle([hx - 90, hy + 158, hx + 90, hy + 180], radius=6, fill=(130, 80, 45, 240), outline=(210, 150, 90, 255), width=2)

        # Pillars
        for px in [hx - 78, hx + 70]:
            draw.rectangle([px, hy - 158, px + 8, hy + 158], fill=(175, 125, 70, 240))
            draw.line([px + 2, hy - 158, px + 2, hy + 158], fill=(240, 200, 140, 220), width=2)

        # Glass bulbs
        draw.ellipse([hx - 68, hy - 154, hx + 68, hy - 20], outline=(140, 210, 255, 85), width=3)
        draw.ellipse([hx - 68, hy + 20, hx + 68, hy + 154], outline=(140, 210, 255, 85), width=3)
        draw.line([hx - 14, hy, hx + 14, hy], fill=(180, 225, 255, 120), width=3)

        # Glowing gold sand in bottom bulb
        sand_poly = [
            (hx - 56, hy + 148), (hx + 56, hy + 148),
            (hx + 28, hy + 112), (hx, hy + 62), (hx - 28, hy + 112)
        ]
        draw.polygon(sand_poly, fill=(245, 195, 75, 230))
        draw.line([hx, hy - 12, hx, hy + 65], fill=(255, 225, 120, 245), width=2)


class TikTokThumbnailDesigner:
    """
    Universal Premium AI Podcast Thumbnail Generator.
    Engineered to replicate the exact visual quality of world-class viral podcast
    thumbnails (Steven Bartlett / Peter Attia / Jay Shetty):
    1. Real speaker photo extraction via YuNet DNN + Laplacian sharpness scoring.
    2. Universal visual identity: Dark charcoal background, real speaker on RIGHT,
       high-impact bold condensed headline on LEFT.
    3. White headline + warm yellow/gold keyword brush highlight + red accent stroke.
    4. Topic-aware procedural background elements (DNA helix, hourglass, ECG, neural nets).
    5. Clean bottom authority nameplate badge.
    6. Safe for TikTok & Reels 9:16 vertical viewports and 3:4 profile grid previews.
    """

    STYLES = {
        "editorial_premium": "Universal Editorial Premium (Clean White + Warm Gold + Red Stroke)",
        "hormozi": "Universal Editorial (White + Yellow Highlight)",
        "podcast_authority": "Universal Editorial (Masterclass Edition)",
        "tiktok_native": "Universal Editorial (Sticker Edition)",
        "red_alert": "Universal Editorial (Caution Edition)"
    }

    HOOK_ARCHETYPES = {
        "curiosity": "Curiosity / Open-Loop (The Secret Nobody Tells You)",
        "warning": "Contradiction / Warning (Stop Doing This Right Now)",
        "formula": "3-Point Blueprint (The 3 Rules You Must Follow)",
        "callout": "Audience Callout (If You Want Results In 2026)"
    }

    ACCENT_COLORS = {
        "red": "#EF4444",
        "yellow": "#FFE600",
        "cyan": "#00CFE8",
        "green": "#22C55E",
    }

    @classmethod
    def fit_text_font(
        cls,
        text: str,
        max_w: int,
        base_size: int = 96,
        min_size: int = 44,
        font_path: str = FONT_IMPACT
    ) -> Tuple[ImageFont.FreeTypeFont, int, int]:
        """Dynamically scales font down to strictly fit within max_w pixels."""
        size = base_size
        font = get_font(font_path, size)
        bbox = font.getbbox(text)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        while tw > max_w and size > min_size:
            size -= 4
            font = get_font(font_path, size)
            bbox = font.getbbox(text)
            tw = bbox[2] - bbox[0]
            th = bbox[3] - bbox[1]
        return font, tw, th

    @classmethod
    def _fallback_accent_color(
        cls, topic: str, title: str, hook: str, transcript: str
    ) -> str:
        context = f"{topic} {title} {hook} {transcript}".casefold()
        def has_term(terms: Tuple[str, ...]) -> bool:
            return any(re.search(rf"\b{re.escape(term)}\b", context) for term in terms)

        if has_term((
            "risk", "warning", "danger", "side effect", "harmful", "mistake",
            "unsafe", "avoid", "killer", "threat",
        )):
            return cls.ACCENT_COLORS["red"]
        if has_term((
            "research", "study", "science", "evidence", "algorithm", "technology",
            "artificial intelligence", "data",
        )):
            return cls.ACCENT_COLORS["cyan"]
        if has_term((
            "progress", "growth", "strength", "fitness", "training", "wealth",
            "revenue", "improve", "improving", "build",
        )):
            return cls.ACCENT_COLORS["green"]
        return cls.ACCENT_COLORS["yellow"]

    @classmethod
    def _extract_grounded_takeaways(
        cls, topic: str, title: str, hook: str, transcript: str, candidates: Optional[List[Any]] = None
    ) -> List[str]:
        context = re.sub(r"\s+", " ", f"{topic} {title} {hook} {transcript}")
        source_phrases = list(candidates or [])
        source_phrases.extend(
            sentence
            for sentence in re.split(r"(?<=[.!?])\s+|[\r\n]+", str(transcript or ""))
            if sentence.strip()
        )

        takeaways: List[str] = []
        seen = set()
        for value in source_phrases:
            phrase = cls._clean_copy_field(value, max_words=6, max_chars=46)
            phrase = re.sub(r"[^\w\s'-]", "", phrase).strip()
            normalized = phrase.casefold()
            if (
                len(phrase.split()) < 3
                or normalized in seen
                or not cls._copy_is_grounded(phrase, context)
            ):
                continue
            seen.add(normalized)
            takeaways.append(phrase)
            if len(takeaways) == 3:
                break
        if len(takeaways) < 2:
            for value in (hook, title, topic):
                phrase = cls._clean_copy_field(value, max_words=6, max_chars=46)
                phrase = re.sub(r"[^\w\s'-]", "", phrase).strip()
                normalized = phrase.casefold()
                if (
                    len(phrase.split()) >= 3
                    and normalized not in seen
                    and cls._copy_is_grounded(phrase, context)
                ):
                    seen.add(normalized)
                    takeaways.append(phrase)
                if len(takeaways) == 2:
                    break
        return takeaways

    @classmethod
    def _load_speaker_portrait(
        cls,
        base_frame_path: str,
        frame_meta: Dict[str, Any],
        width: int = 1080,
        height: int = 1920,
        face_target_ratio: Optional[float] = 0.72
    ) -> Image.Image:
        raw_bgr = cv2.imread(str(base_frame_path))
        if raw_bgr is None:
            raise RuntimeError(f"Could not read extracted speaker frame: {base_frame_path}")
        raw_bgr = cv2.convertScaleAbs(raw_bgr, alpha=1.06, beta=3)
        portrait = Image.fromarray(cv2.cvtColor(raw_bgr, cv2.COLOR_BGR2RGB))
        image_width, image_height = portrait.size
        scale = max(width / float(image_width), height / float(image_height))
        resized_width = int(round(image_width * scale))
        resized_height = int(round(image_height * scale))
        portrait = portrait.resize(
            (resized_width, resized_height), Image.Resampling.LANCZOS
        )

        crop_x = (resized_width - width) // 2
        crop_y = (resized_height - height) // 2
        face = frame_meta.get("best_face")
        if (
            face_target_ratio is not None
            and not frame_meta.get("is_dual")
            and isinstance(face, dict)
        ):
            face_center_x = face.get("cx")
            if face_center_x is None:
                face_center_x = float(face.get("x", 0)) + float(face.get("w", 0)) / 2.0
            scaled_face_center_x = float(face_center_x) * scale
            target_face_x = width * face_target_ratio
            crop_x = round(scaled_face_center_x - target_face_x)
            crop_x = max(0, min(resized_width - width, crop_x))

        return portrait.crop((crop_x, crop_y, crop_x + width, crop_y + height))

    @classmethod
    def extract_clean_topic(
        cls,
        topic: str = "",
        title: str = "",
        hook: str = "",
        transcript: str = ""
    ) -> str:
        """
        Extracts a clean, punchy 2-3 word topic headline from the video segment.
        Strips conversational filler phrases and captures core subject matter (medical, financial, fitness, etc.).
        """
        raw = str(topic or title or hook or "").strip()
        # Clean conversational fillers from start
        cleaned = re.sub(
            r"^(?:(?:so|well|okay|ok|and|but|like|i mean|you know|honestly|actually|literally|basically|now|here is|this is|what is|why do|why are|do you know|did you know|can you|maybe we should shift to using|there are more patients with|let me tell you about|the question is)[,\s]+)+",
            "",
            raw,
            flags=re.IGNORECASE
        ).strip()

        explicit_words = [
            word for word in cleaned.split()
            if word.lower() not in {
                "a", "an", "the", "in", "on", "at", "to", "for", "of", "with", "by",
                "about", "why", "how", "what", "when", "do", "does", "did", "is", "are",
            }
            and not re.fullmatch(r"\d+", word)
        ]
        if len(explicit_words) >= 2:
            return " ".join(explicit_words[-3:]).upper()
        
        # Look for domain entities and subject matter in combined text
        combined = f"{raw} {hook} {transcript}".lower()
        if "statin" in combined and ("diabet" in combined or "blood sugar" in combined):
            return "STATINS & DIABETES"
        if "statin" in combined and ("cholesterol" in combined or "ovadia" in combined or "attia" in combined):
            return "ARE STATINS WORTH IT?"
        if "statin" in combined:
            return "STATIN COMPLICATIONS"
        if "cholesterol" in combined and "heart" in combined:
            return "CHOLESTEROL & HEART"
        if "cold plunge" in combined or "deliberate cold" in combined:
            return "COLD PLUNGE PROTOCOL"
        if "mitochondria" in combined or "aging" in combined or "longevity" in combined:
            return "MITOCHONDRIA & AGING"
        if "real estate" in combined or "property" in combined:
            return "REAL ESTATE INVESTING"
        if "wealth" in combined or "money" in combined or "passive income" in combined:
            return "WEALTH BUILDING SECRETS"
        if "dopamine" in combined:
            return "DOPAMINE PROTOCOL"
        if "fitness" in combined or "workout" in combined:
            return "FITNESS & HABITS"
        if "brain" in combined or "neuro" in combined:
            return "BRAIN OPTIMIZATION"
        if "sugar" in combined or "diet" in combined or "nutrition" in combined:
            return "NUTRITION & METABOLISM"

        # General extraction: take first 2-4 clean meaningful words
        words = [w for w in cleaned.split() if w.lower() not in {"a", "an", "the", "in", "on", "at", "to", "for", "of", "with", "by", "about"}]
        if len(words) >= 2:
            return " ".join(words[:4]).upper()
        if cleaned:
            return cleaned[:30].upper()
        return "PODCAST HIGHLIGHT"

    @classmethod
    def detect_visual_concept(
        cls,
        topic: str = "",
        title: str = "",
        hook: str = "",
        transcript: str = ""
    ) -> Dict[str, Any]:
        """
        Analyzes the clip context and detects the exact visual scene & graphic overlays
        matching top viral podcast thumbnails (Attia / Huberman / Bartlett):
        - glucose_spike (CGM phone graph + red spike + glowing red arrow)
        - artery_plaque (3D artery cross-section + ApoB/LDL particles + red pointer)
        - zone2_cardio (Holographic Zone 2 gauge meter + 132 BPM + treadmill/bike)
        - fasting_plate (Dinner plate with red glowing X + cellular hourglass)
        - muscle_loss (Muscle MRI scan cross-section + red loss arrows + protein plate)
        - brain_sleep (Split glowing brain scan + sleep hypnogram EEG wave)
        - longevity_strength (80+ fitness senior kettlebell strength)
        - finance_wealth (Upward exponential growth chart + money multiplier)
        """
        ctx = f"{topic} {title} {hook} {transcript}".lower()

        if any(w in ctx for w in ["glucose", "insulin", "sugar", "cgm", "spike", "diabetes", "hba1c", "carb"]):
            return {
                "concept": "glucose_spike",
                "pill_badge": "INSULIN SPIKE",
                "has_arrow": True,
                "accent_color": "#FFE600",
                "default_hl1": "THIS SPIKES YOUR",
                "default_hl2": "INSULIN!",
                "contra": "NORMAL ≠ OPTIMAL"
            }
        elif any(w in ctx for w in ["cholesterol", "ldl", "apob", "apo-b", "statin", "artery", "plaque", "heart attack", "cardiovascular"]):
            return {
                "concept": "artery_plaque",
                "pill_badge": "APO-B vs CHOLESTEROL",
                "has_arrow": True,
                "accent_color": "#FFE600",
                "default_hl1": "LDL ISN'T",
                "default_hl2": "WHAT YOU THINK",
                "contra": "COMMON ≠ SAFE"
            }
        elif any(w in ctx for w in ["zone 2", "cardio", "vo2", "vo2 max", "treadmill", "bpm", "endurance", "running", "heart rate"]):
            return {
                "concept": "zone2_cardio",
                "pill_badge": "ZONE 2",
                "has_arrow": True,
                "accent_color": "#FFE600",
                "default_hl1": "THE ONLY",
                "default_hl2": "CARDIO YOU NEED!",
                "contra": "MORE CARDIO ≠ FAT LOSS"
            }
        elif any(w in ctx for w in ["fasting", "intermittent", "autophagy", "eating window", "skip breakfast", "meal"]):
            return {
                "concept": "fasting_plate",
                "pill_badge": "FASTING MISTAKE",
                "has_arrow": False,
                "accent_color": "#FFE600",
                "default_hl1": "FASTING:",
                "default_hl2": "BIG MISTAKE?",
                "contra": "FASTING ≠ STARVING"
            }
        elif any(w in ctx for w in ["muscle", "sarcopenia", "protein", "loss", "atrophy", "hypertrophy", "lifting", "mass"]):
            return {
                "concept": "muscle_loss",
                "pill_badge": "MUSCLE LOSS ⚠️",
                "has_arrow": True,
                "accent_color": "#FFE600",
                "default_hl1": "YOU'RE LOSING",
                "default_hl2": "MUSCLE!",
                "contra": "WEIGHT LOSS ≠ FAT LOSS"
            }
        elif any(w in ctx for w in ["sleep", "night", "8 pm", "8pm", "bedtime", "circadian", "melatonin", "rem", "brain", "deep sleep"]):
            return {
                "concept": "brain_sleep",
                "pill_badge": "8 PM ROUTINE",
                "has_arrow": True,
                "accent_color": "#FFE600",
                "default_hl1": "STOP DOING THIS",
                "default_hl2": "AT 8 PM!",
                "contra": "SLEEPING ≠ RESTING"
            }
        elif any(w in ctx for w in ["80+", "80 years", "aging", "lifespan", "longevity", "senior", "centenarian", "kettlebell"]):
            return {
                "concept": "longevity_strength",
                "pill_badge": "80+ FITNESS",
                "has_arrow": False,
                "accent_color": "#FFE600",
                "default_hl1": "TRAIN FOR",
                "default_hl2": "80+ YEARS OLD",
                "contra": "AGE ≠ WEAKNESS"
            }
        elif any(w in ctx for w in ["money", "wealth", "invest", "finance", "rich", "income", "millionaire", "cash flow"]):
            return {
                "concept": "finance_wealth",
                "pill_badge": "WEALTH MULTIPLIER",
                "has_arrow": True,
                "accent_color": "#FFE600",
                "default_hl1": "HOW THE TOP 1%",
                "default_hl2": "BUILD WEALTH",
                "contra": "INCOME ≠ WEALTH"
            }
        else:
            return {
                "concept": "general_studio",
                "pill_badge": "EXCLUSIVE",
                "has_arrow": True,
                "accent_color": "#FFE600",
                "default_hl1": "THE REAL REASON",
                "default_hl2": "NOBODY TALKS ABOUT",
                "contra": "NORMAL ≠ HEALTHY"
            }

    @classmethod
    def generate_ai_copy(
        cls,
        topic: str = "",
        title: str = "",
        hook: str = "",
        transcript: str = "",
        archetype: str = "curiosity"
    ) -> Dict[str, Any]:
        arch = (archetype or "curiosity").strip().lower()
        arch = {
            "red_alert": "warning",
            "authority": "formula",
            "blueprint": "formula",
            "podcast_authority": "formula",
        }.get(arch, arch)
        return cls.generate_ai_copy_variations(
            topic=topic,
            title=title,
            hook=hook,
            transcript=transcript,
            archetypes=[arch],
        )[arch]

    @classmethod
    def generate_ai_copy_variations(
        cls,
        topic: str = "",
        title: str = "",
        hook: str = "",
        transcript: str = "",
        archetypes: Optional[List[str]] = None,
    ) -> Dict[str, Dict[str, Any]]:
        aliases = {
            "red_alert": "warning",
            "authority": "formula",
            "blueprint": "formula",
            "podcast_authority": "formula",
        }
        requested = list(dict.fromkeys(
            aliases.get((item or "curiosity").strip().lower(), (item or "curiosity").strip().lower())
            for item in (archetypes or ["curiosity", "warning", "formula", "callout"])
        ))
        supported = {"curiosity", "warning", "formula", "callout"}
        invalid = [item for item in requested if item not in supported]
        if invalid:
            raise ValueError(f"Unsupported thumbnail copy archetype: {invalid[0]}.")

        context = (
            f"Topic: {str(topic or '')[:300]}\n"
            f"Clip title: {str(title or '')[:300]}\n"
            f"Existing hook: {str(hook or '')[:400]}\n"
            f"Transcript excerpt: {str(transcript or '')[:3500]}"
        )
        response_shape = {
            arch: {
                "topic_phrase": "specific subject, 1-3 words",
                "badge": "short category, 1-2 words",
                "headline_white": "natural opening phrase, up to 4 words",
                "headline_yellow_1": "clearest supported idea, up to 4 words",
                "headline_yellow_2": "useful supporting phrase, up to 4 words or empty",
                "contradiction_banner": "paradigm shift formula (e.g., 'NORMAL ≠ HEALTHY'), 2-4 words",
                "urgency_badge": "high-stakes urgency badge (e.g., 'WATCH BEFORE YOUR NEXT APPT'), 3-5 words",
                "takeaways": ["2-3 short, specific ideas stated in the clip"],
                "accent_color": "red, yellow, cyan, or green",
            }
            for arch in requested
        }
        prompt = (
            "You are a master viral video cover designer and cognitive psychologist. "
            "Write short, high-CTR TikTok and YouTube Shorts cover copy using only facts and meaning supported by this clip. "
            "Use psychological triggers: cognitive dissonance ('YOUR LABS ARE LYING'), loss aversion ('WRONG TESTS?'), "
            "contradiction formulas ('NORMAL ≠ HEALTHY'), and urgency ('WATCH BEFORE YOUR NEXT APPT'). "
            "Return one JSON object with exactly these top-level keys and no list:\n"
            f"{json.dumps(response_shape, ensure_ascii=False)}\n"
            "Keep topic_phrase specific to the actual subject, not a hook or question. Make the opening and main "
            "idea sound natural when read aloud. Keep each headline phrase to 4 words or fewer. "
            "Prefer exact words or short direct paraphrases from the title and transcript. Never reverse a point "
            "or pair opposite descriptions (for example, do not call easy days hard unless the speaker does). "
            "contradiction_banner must be a punchy contradiction formula (e.g., 'NORMAL ≠ HEALTHY', 'BUSY ≠ PRODUCTIVE', 'DIET ≠ CURE'). "
            "urgency_badge must be a concise, grounded action warning (e.g., 'WATCH BEFORE YOUR NEXT APPT', 'BEFORE YOU START'). "
            "Use curiosity for a specific open loop, warning only for a risk actually discussed, formula only for "
            "steps or a framework present in the clip, and callout only for an audience supported by the context. "
            "Give 2-3 takeaways that summarize distinct, concrete points actually made in the clip; keep each to "
            "3-6 words. Choose one accent_color token: red for a real risk or warning, yellow for a practical "
            "insight or solution, cyan for science or technology, and green for progress or growth. "
            "Avoid generic slogans (including 'unlock your potential'), fake statistics, credentials, promises, "
            "false urgency, and claims not stated in the context. Do not invent a speaker name or numeric data. "
            f"Requested archetypes: {', '.join(requested)}.\n\nClip context:\n{context}"
        )

        ai_result = None
        ai_warning = None
        try:
            parsed, ai_result = MultiModelAIEngine.get_instance().generate_json(
                prompt,
                system_prompt="You write accurate, minimal social video cover copy. Never invent facts.",
                role="primary",
                task="copywriting",
                timeout=90.0,
            )
            if not isinstance(parsed, dict):
                raise AIEngineError("Thumbnail copy response did not contain a JSON object.")
            variations = parsed.get("variations")
            if isinstance(variations, list):
                by_arch = {
                    str(item.get("archetype", "")).strip().lower(): item
                    for item in variations
                    if isinstance(item, dict)
                }
            else:
                by_arch = {
                    arch: parsed.get(arch)
                    for arch in requested
                    if isinstance(parsed.get(arch), dict)
                }
        except AIEngineError as exc:
            by_arch = {}
            ai_warning = str(exc)
            print(f"[Thumbnail Copy] Local AI unavailable; using concise fallback copy: {exc}")

        result: Dict[str, Dict[str, Any]] = {}
        for arch in requested:
            data = by_arch.get(arch)
            if data is None:
                warning = ai_warning or f"The AI response omitted the {arch} variation."
                result[arch] = cls._fallback_ai_copy(
                    topic=topic,
                    title=title,
                    hook=hook,
                    transcript=transcript,
                    archetype=arch,
                    warning=warning,
                )
                continue

            exact_topic = cls._clean_ai_phrase(data.get("topic_phrase"), 3, 32) or cls._clean_copy_field(
                cls.extract_clean_topic(topic=topic, title=title, hook=hook, transcript=transcript),
                max_words=3,
                max_chars=32,
            )
            headline_white = cls._clean_ai_phrase(data.get("headline_white"), 4, 38)
            headline_yellow_1 = cls._clean_ai_phrase(data.get("headline_yellow_1"), 4, 38)
            headline_yellow_2 = cls._clean_ai_phrase(data.get("headline_yellow_2"), 4, 38)
            if not exact_topic or not headline_white or not headline_yellow_1:
                result[arch] = cls._fallback_ai_copy(
                    topic=topic,
                    title=title,
                    hook=hook,
                    transcript=transcript,
                    archetype=arch,
                    warning=f"The AI returned incomplete {arch} copy.",
                )
                continue

            source_context = re.sub(r"\s+", " ", f"{topic} {title} {hook} {transcript}")
            fallback = cls._fallback_ai_copy(
                topic=topic,
                title=title,
                hook=hook,
                transcript=transcript,
                archetype=arch,
                warning="AI copy did not stay grounded in the clip context.",
            )
            copy_warnings = [ai_result["warning"]] if ai_result and ai_result.get("warning") else []
            if not cls._copy_is_grounded(exact_topic, source_context):
                exact_topic = fallback["exact_topic"]
                copy_warnings.append("Replaced an unsupported topic phrase.")
            white_is_grounded = cls._copy_is_grounded(headline_white, source_context)
            main_is_grounded = cls._copy_is_grounded(headline_yellow_1, source_context)
            if not white_is_grounded and not main_is_grounded:
                warning = "; ".join(copy_warnings + ["AI headline phrases were not grounded in the clip context."])
                result[arch] = cls._fallback_ai_copy(
                    topic=topic,
                    title=title,
                    hook=hook,
                    transcript=transcript,
                    archetype=arch,
                    warning=warning,
                )
                continue
            if not white_is_grounded:
                headline_white = fallback["headline_white"]
                copy_warnings.append("Replaced an unsupported opening phrase.")
            if not main_is_grounded:
                headline_yellow_1 = exact_topic
                copy_warnings.append("Replaced an unsupported main phrase with the clip topic.")
            if headline_yellow_2 and not cls._copy_is_grounded(headline_yellow_2, source_context):
                headline_yellow_2 = ""
                copy_warnings.append("Removed an unsupported supporting phrase.")

            badge = cls._clean_ai_phrase(data.get("badge"), 2, 20) or "INSIGHT"
            if not cls._copy_is_grounded(badge, source_context):
                badge = fallback["pill_badge"]
                copy_warnings.append("Replaced an unsupported topic badge.")
            speaker_name = cls._clean_copy_field(data.get("speaker_name"), 4, 36) or "PODCAST GUEST"
            speaker_tag = cls._clean_copy_field(data.get("speaker_tag"), 3, 28) or "PODCAST CLIP"
            if speaker_name != "PODCAST GUEST" and speaker_name.casefold() not in source_context.casefold():
                speaker_name = "PODCAST GUEST"
            color_token = str(data.get("accent_color") or "").strip().lower()
            accent = cls.ACCENT_COLORS.get(color_token) or cls._fallback_accent_color(
                topic, title, hook, transcript
            )
            ai_takeaways = data.get("takeaways")
            if not isinstance(ai_takeaways, list):
                ai_takeaways = []
            takeaways = cls._extract_grounded_takeaways(
                topic, title, hook, transcript, ai_takeaways
            )
            if len(takeaways) < 2:
                for phrase in cls._extract_grounded_takeaways(
                    topic, title, hook, transcript
                ):
                    if phrase not in takeaways:
                        takeaways.append(phrase)
                    if len(takeaways) == 3:
                        break
            contradiction_banner = (
                cls._clean_copy_field(data.get("contradiction_banner"), 5, 34)
                or fallback.get("contradiction_banner", "NORMAL ≠ HEALTHY")
            )
            urgency_badge = (
                cls._clean_copy_field(data.get("urgency_badge"), 6, 38)
                or fallback.get("urgency_badge", "WATCH BEFORE YOUR NEXT APPT")
            )
            provider_source = ai_result.get("provider") if (ai_result and ai_result.get("provider") in ("gemini", "groq", "openrouter")) else "ollama"
            result[arch] = {
                "archetype": arch,
                "exact_topic": exact_topic,
                "pill_badge": badge,
                "headline_white": headline_white,
                "headline_yellow_1": headline_yellow_1,
                "headline_yellow_2": headline_yellow_2,
                "video_hook": " ".join(
                    phrase
                    for phrase in (headline_white, headline_yellow_1, headline_yellow_2)
                    if phrase
                ),
                "headline_1": headline_white,
                "headline_2": headline_yellow_1,
                "contradiction_banner": contradiction_banner,
                "urgency_badge": urgency_badge,
                "speaker_name": speaker_name,
                "speaker_tag": speaker_tag,
                "category": badge,
                "subheadline": headline_yellow_2,
                "takeaways": takeaways or [exact_topic],
                "tag_badge": badge,
                "stat_badge": "",
                "accent_color": accent,
                "generation_source": provider_source,
                "model": ai_result.get("model", "") if ai_result else "",
                "generation_warning": "; ".join(copy_warnings) or None,
            }
        return result

    @staticmethod
    def _clean_copy_field(value: Any, max_words: int, max_chars: int) -> str:
        text = re.sub(r"\s+", " ", str(value or "")).strip()
        words = text.split()[:max_words]
        return " ".join(words)[:max_chars].strip().upper()

    @staticmethod
    def _clean_ai_phrase(value: Any, max_words: int, max_chars: int) -> str:
        text = re.sub(r"\s+", " ", str(value or "")).strip()
        if not text or len(text) > max_chars or len(text.split()) > max_words:
            return ""
        return text.upper()

    @staticmethod
    def _copy_is_grounded(text: str, context: str) -> bool:
        stop_words = {
            "a", "an", "the", "for", "of", "and", "is", "are", "to", "what", "why", "how",
            "here", "now", "your", "you", "we", "it", "with", "from", "in", "on", "by", "if",
            "can", "will", "should", "must", "be", "no", "not", "does", "do", "that", "this",
            "as", "more", "less", "each", "then", "than",
        }
        number_words = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5"}

        def normalize(word: str) -> str:
            word = number_words.get(word, word)
            if len(word) > 5 and word.endswith("ing"):
                word = word[:-3]
            elif len(word) > 4 and word.endswith("ed"):
                word = word[:-2]
            elif len(word) > 3 and word.endswith("s"):
                word = word[:-1]
            return word

        source_terms = {
            normalize(word)
            for word in re.findall(r"[a-z0-9]+", context.casefold())
            if word not in stop_words
        }
        copy_terms = {
            normalize(word)
            for word in re.findall(r"[a-z0-9]+", text.casefold())
            if word not in stop_words
        }
        source_text = re.sub(r"\s+", " ", context.casefold())
        copy_text = re.sub(r"\s+", " ", text.casefold())
        easy_days_are_easy = re.search(
            r"\beasy days?\b[^.!?]{0,24}\beasy\b", source_text
        )
        easy_days_are_hard = re.search(
            r"\beasy days?\b[^.!?]{0,24}\bhard\b", source_text
        )
        if (
            re.search(r"\beasy days?\b[^.!?]{0,24}\bhard\b", copy_text)
            and easy_days_are_easy
            and not easy_days_are_hard
        ):
            return False
        return bool(copy_terms) and copy_terms.issubset(source_terms)

    @classmethod
    def _fallback_ai_copy(
        cls,
        topic: str,
        title: str,
        hook: str,
        transcript: str,
        archetype: str,
        warning: str,
    ) -> Dict[str, Any]:
        exact_topic = cls._clean_copy_field(
            cls.extract_clean_topic(topic=topic, title=title, hook=hook, transcript=transcript),
            max_words=3,
            max_chars=32,
        ) or "PODCAST HIGHLIGHT"
        fallback_lines = {
            "curiosity": ("INSIGHT", "THE REAL STORY", "WHAT MATTERS"),
            "warning": ("CAUTION", "WHAT TO WATCH", "A PRACTICAL NOTE"),
            "formula": ("FRAMEWORK", "A CLEAR GUIDE", "KEY STEPS"),
            "callout": ("FOR YOU", "START HERE", "A USEFUL IDEA"),
        }
        badge, headline_white, headline_yellow_2 = fallback_lines[archetype]
        speaker = "PODCAST GUEST"

        # Derive grounded psychological contradiction formula & urgency badge
        contradiction = "NORMAL ≠ HEALTHY"
        urgency = "WATCH BEFORE YOUR NEXT APPT"
        ctx_lower = f"{topic} {title} {hook} {transcript}".lower()
        if any(w in ctx_lower for w in ("lab", "test", "blood", "doctor", "medical", "clinic")):
            contradiction = "NORMAL ≠ HEALTHY"
            urgency = "WATCH BEFORE YOUR NEXT APPT"
        elif any(w in ctx_lower for w in ("statin", "cholesterol", "heart", "cardio")):
            contradiction = "COMMON ≠ SAFE"
            urgency = "WATCH BEFORE YOU TAKE STATINS"
        elif any(w in ctx_lower for w in ("diet", "food", "sugar", "fasting", "metabol", "insulin")):
            contradiction = "CALORIES ≠ METABOLISM"
            urgency = "WATCH BEFORE YOUR NEXT MEAL"
        elif any(w in ctx_lower for w in ("workout", "fitness", "muscle", "exercise", "training", "running", "marathon")):
            contradiction = "EXERCISE ≠ FAT LOSS" if "fat" in ctx_lower else "CONSISTENCY ≠ COMFORT"
            urgency = "WATCH BEFORE YOUR NEXT WORKOUT"
        elif any(w in ctx_lower for w in ("money", "invest", "wealth", "rich", "passive income")):
            contradiction = "INCOME ≠ WEALTH"
            urgency = "WATCH BEFORE YOU INVEST"
        elif any(w in ctx_lower for w in ("work", "focus", "productiv", "busy", "time")):
            contradiction = "BUSY ≠ PRODUCTIVE"
            urgency = "WATCH BEFORE YOU START WORK"
        elif any(w in ctx_lower for w in ("sleep", "dopamine", "brain", "neuro")):
            contradiction = "TIRED ≠ BROKEN"
            urgency = "WATCH BEFORE YOU SLEEP"
        else:
            contradiction = {
                "curiosity": "COMMON ≠ OPTIMAL",
                "warning": "POPULAR ≠ TRUE",
                "formula": "SIMPLE ≠ EASY",
                "callout": "NORMAL ≠ HEALTHY",
            }.get(archetype, "NORMAL ≠ HEALTHY")
            urgency = "DO NOT IGNORE THIS"

        takeaways = cls._extract_grounded_takeaways(
            topic, title, hook, transcript
        ) or [exact_topic]
        return {
            "archetype": archetype,
            "exact_topic": exact_topic,
            "pill_badge": badge,
            "headline_white": headline_white,
            "headline_yellow_1": exact_topic,
            "headline_yellow_2": headline_yellow_2,
            "headline_1": headline_white,
            "headline_2": exact_topic,
            "contradiction_banner": contradiction,
            "urgency_badge": urgency,
            "speaker_name": speaker,
            "speaker_tag": "PODCAST CLIP",
            "category": badge,
            "subheadline": headline_yellow_2,
            "takeaways": takeaways,
            "tag_badge": badge,
            "stat_badge": "",
            "accent_color": cls._fallback_accent_color(topic, title, hook, transcript),
            "generation_source": "heuristic_fallback",
            "model": "",
            "generation_warning": warning,
        }

    @classmethod
    def extract_speaker_frame(
        cls,
        video_path: str,
        output_frame_path: str,
        timestamp_sec: float = 1.2,
        crop_filter: Optional[str] = None
    ) -> bool:
        """
        Extracts real speaker frame using SmartFrameSelector.
        Preserves natural facial identity with zero artificial distortion.
        """
        res = SmartFrameSelector.select_best_speaker_frame(
            video_path=video_path,
            output_frame_path=output_frame_path,
            start_sec=max(0.0, timestamp_sec - 1.0),
            duration=30.0,
            crop_filter=crop_filter
        )
        return res.get("success", False) and Path(output_frame_path).exists()

    @classmethod
    def create_tiktok_thumbnail(
        cls,
        video_path: str,
        output_jpg_path: str,
        topic: str = "",
        title: str = "",
        hook: str = "",
        transcript: str = "",
        crop_filter: Optional[str] = None,
        source_clean_video: Optional[str] = None,
        timestamp_sec: float = 1.2,
        copy_data: Optional[Dict[str, Any]] = None,
        style: str = "editorial_premium",
        accent_color: Optional[str] = None,
        archetype: str = "curiosity",
        frame_window_sec: float = 45.0
    ) -> Path:
        """
        Creates the Universal Premium AI Podcast Thumbnail (1080x1920):
        1. Employs SmartFrameSelector to extract the clearest, sharpest real speaker frame.
        2. Generates punchy editorial headlines with warm gold highlights.
        3. Applies universal editorial design system with topic-aware procedural backdrop.
        4. Validates 9:16 vertical geometry and TikTok Safe Zones.
        """
        out_p = Path(output_jpg_path)
        archetype = {
            "red_alert": "warning",
            "authority": "formula",
            "blueprint": "formula",
            "podcast_authority": "formula",
        }.get((archetype or "curiosity").strip().lower(), (archetype or "curiosity").strip().lower())
        out_p.parent.mkdir(parents=True, exist_ok=True)
        temp_speaker_frame = TEMP_DIR / f"speaker_frame_{out_p.stem}.jpg"

        sample_vid = source_clean_video if (source_clean_video and Path(source_clean_video).exists()) else video_path

        # 1. Smart Real Speaker Frame Extraction
        if temp_speaker_frame.exists():
            temp_speaker_frame.unlink()
        frame_meta = SmartFrameSelector.select_best_speaker_frame(
            video_path=str(sample_vid),
            output_frame_path=str(temp_speaker_frame),
            start_sec=max(0.0, timestamp_sec - 1.0),
            duration=frame_window_sec,
            crop_filter=crop_filter
        )
        if (
            not temp_speaker_frame.exists()
            and Path(video_path).is_file()
            and Path(video_path).resolve() != Path(sample_vid).resolve()
        ):
            frame_meta = SmartFrameSelector.select_best_speaker_frame(
                video_path=str(video_path),
                output_frame_path=str(temp_speaker_frame),
                start_sec=0.0,
                duration=45.0,
                crop_filter=crop_filter
            )
        if not temp_speaker_frame.is_file():
            reason = frame_meta.get("reason", "No frame was extracted")
            raise RuntimeError(f"Could not extract a thumbnail speaker frame: {reason}")
        ImageStudio.get().enhance_photo(temp_speaker_frame, long_side=1920)

        # 2. Topic-Aware Editorial Headline Copy with Archetype Specialization
        if (
            not copy_data
            or copy_data.get("archetype") != archetype
            or not copy_data.get("exact_topic")
            or not copy_data.get("headline_white")
            or not copy_data.get("headline_yellow_1")
        ):
            copy_data = cls.generate_ai_copy(
                topic=topic,
                title=title,
                hook=hook,
                transcript=transcript,
                archetype=archetype
            )

        # 3. Detect Genre for Procedural Scientific / Technical Backdrop
        genre = TopicAwareBackdrop.detect_topic_genre(topic=topic, transcript=transcript)
        if not accent_color:
            ai_accent = str(copy_data.get("accent_color") or "").upper()
            accent_color = ai_accent if ai_accent == cls.ACCENT_COLORS["red"] else rgb_to_hex(YELLOW)
        accent_color = rgb_to_hex(legible_fill(accent_color, DARK, YELLOW))

        # Detect visual concept if not already present in copy_data
        if not copy_data.get("visual_concept"):
            concept_info = cls.detect_visual_concept(
                topic=topic,
                title=title,
                hook=hook,
                transcript=transcript
            )
            copy_data["visual_concept"] = concept_info.get("concept", "general_studio")
            if not copy_data.get("contradiction_banner"):
                copy_data["contradiction_banner"] = concept_info.get("contra", "NORMAL ≠ HEALTHY")
            if not copy_data.get("pill_badge"):
                copy_data["pill_badge"] = concept_info.get("pill_badge", "ATTENTION")

        # 4. Render Master Composition (Top Infographic vs Viral Split vs Editorial Master)
        if style in ("clean_bold", "clean_box", "clean_dark"):
            cover_words, cover_highlight = cls._clean_cover_headline(copy_data, title=title, hook=hook)
            cls._render_clean_cover_composition(
                base_frame_path=str(temp_speaker_frame),
                output_path=str(out_p),
                words=cover_words,
                highlight=cover_highlight,
                frame_meta=frame_meta,
                variant=style,
            )
        elif style in ("editorial_premium", "editorial_dark", "classic_editorial"):
            cls._render_editorial_master_composition(
                base_frame_path=str(temp_speaker_frame),
                output_path=str(out_p),
                copy_data=copy_data,
                genre=genre,
                frame_meta=frame_meta,
                accent_color=accent_color
            )
        elif style == "takeaway_card":
            cls._render_takeaway_card_composition(
                base_frame_path=str(temp_speaker_frame),
                output_path=str(out_p),
                copy_data=copy_data,
                frame_meta=frame_meta,
                accent_color=accent_color
            )
        elif style in ("viral_split", "evidence_split", "split_hook"):
            cls._render_diagonal_split_composition(
                base_frame_path=str(temp_speaker_frame),
                output_path=str(out_p),
                copy_data=copy_data,
                genre=genre,
                frame_meta=frame_meta,
                accent_color=accent_color,
                style=style
            )
        else:
            cls._render_top_infographic_composition(
                base_frame_path=str(temp_speaker_frame),
                output_path=str(out_p),
                copy_data=copy_data,
                genre=genre,
                frame_meta=frame_meta,
                accent_color=accent_color,
                style=style
            )

        # Cleanup temporary frame
        if temp_speaker_frame.exists():
            temp_speaker_frame.unlink()

        return out_p

    @classmethod
    def _draw_heavy_stroked_text(
        cls,
        draw: ImageDraw.ImageDraw,
        x: int,
        y: int,
        text: str,
        font: ImageFont.FreeTypeFont,
        fill_color: tuple,
        stroke_color: tuple = (0, 0, 0, 255),
        stroke_width: int = 9,
        shadow_offset: tuple = (8, 8)
    ) -> None:
        """Draws ultra-high-contrast typography with 3D drop shadow and circular outline."""
        sx, sy = shadow_offset
        # 1. Soft blurred drop shadow passes
        for dx in range(-3, 4):
            for dy in range(-3, 4):
                draw.text((x + sx + dx, y + sy + dy), text, font=font, fill=(0, 0, 0, 190))
        # 2. Multi-point circular stroke
        sw2 = stroke_width * stroke_width
        for dx in range(-stroke_width, stroke_width + 1):
            for dy in range(-stroke_width, stroke_width + 1):
                if dx * dx + dy * dy <= sw2:
                    draw.text((x + dx, y + dy), text, font=font, fill=stroke_color)
        # 3. Crisp interior text fill
        draw.text((x, y), text, font=font, fill=fill_color)

    @classmethod
    def _render_evidence_doc_prop(
        cls,
        canvas: Image.Image,
        genre: str,
        copy_data: Dict[str, Any]
    ) -> None:
        """Renders tilted physical evidence document prop with green checkmarks and stamped distressed Red X."""
        W_doc, H_doc = 340, 440
        doc = Image.new("RGBA", (W_doc + 20, H_doc + 20), (0, 0, 0, 0))
        d = ImageDraw.Draw(doc)

        # Multi-sheet paper stack for realistic physical depth
        for off in (8, 4, 0):
            bg_col = (238, 241, 245, 230) if off > 0 else (255, 255, 255, 255)
            d.rounded_rectangle(
                [off, off, W_doc - 10 + off, H_doc - 10 + off],
                radius=8,
                fill=bg_col,
                outline=(210, 216, 225, 255),
                width=2
            )

        f_hdr = get_font(FONT_ARIAL_BOLD, 15)
        f_norm = get_font(FONT_IMPACT, 29)
        spk = str(copy_data.get("speaker_name") or "LAB REPORT").strip()
        doc_title = "CLINICAL PROTOCOL" if genre == "health" else ("SYSTEM AUDIT" if genre == "finance" else "OFFICIAL LABS")

        d.text((22, 22), doc_title, fill=(65, 75, 90, 255), font=f_hdr)
        d.text((185, 22), "LAB RESULTS", fill=(65, 75, 90, 255), font=f_hdr)
        d.line([(22, 48), (305, 48)], fill=(220, 225, 232, 255), width=2)

        # 2 Diagnostic rows with green checkmarks and NORMAL badges
        for row_y in (105, 190):
            d.ellipse([30, row_y, 68, row_y + 38], outline=(34, 197, 94, 255), width=3)
            d.line([(38, row_y + 19), (48, row_y + 28), (60, row_y + 13)], fill=(34, 197, 94, 255), width=4)
            d.text((82, row_y + 5), "NORMAL", fill=(34, 197, 94, 255), font=f_norm)
            # Simulated test parameter lines
            d.line([(82, row_y + 44), (280, row_y + 44)], fill=(230, 234, 240, 255), width=2)

        # Stamped distressed RED X across the entire report
        red_x_col = (220, 38, 38, 240)
        d.line([(28, 55), (295, 395)], fill=red_x_col, width=17)
        d.line([(295, 55), (28, 395)], fill=red_x_col, width=17)
        # Texture lines to create ink stamp feel
        d.line([(30, 56), (297, 396)], fill=(190, 28, 28, 160), width=5)
        d.line([(297, 56), (30, 396)], fill=(190, 28, 28, 160), width=5)

        # Rotate doc slightly (+4 deg counterclockwise / natural tilt) and paste
        rot_doc = doc.rotate(4, resample=Image.BICUBIC, expand=True)
        canvas.paste(rot_doc, (595, 205), rot_doc)

    @classmethod
    def _render_urgency_badge(
        cls,
        draw: ImageDraw.ImageDraw,
        text: str,
        W: int
    ) -> None:
        """Renders top-right urgency anchor badge."""
        f_urg = get_font(FONT_IMPACT, 29)
        words = text.split()
        if len(words) > 3:
            mid = (len(words) + 1) // 2
            line1 = " ".join(words[:mid])
            line2 = " ".join(words[mid:])
            lines = [line1, line2]
        else:
            lines = [text]

        curr_y = 145
        for ln in lines:
            bbox = f_urg.getbbox(ln)
            lw = bbox[2] - bbox[0]
            # Center on the light section (approx X=600 to 1020)
            lx = 590 + (430 - lw) // 2
            draw.text((lx, curr_y), ln, fill=(14, 16, 20, 255), font=f_urg)
            curr_y += 34

    @classmethod
    def _render_contradiction_banner(
        cls,
        draw: ImageDraw.ImageDraw,
        W: int,
        H: int,
        text: str,
        accent_rgb: Tuple[int, int, int],
        style: str
    ) -> None:
        """Renders bottom paradigm-shift contradiction pill banner above TikTok safe zone."""
        bw, bh = 900, 98
        bx = (W - bw) // 2
        by = 1445

        # 3D Drop shadow
        draw.rounded_rectangle([bx, by + 6, bx + bw, by + bh + 6], radius=16, fill=(0, 0, 0, 110))

        is_red = style == "red_alert" or accent_rgb in ((239, 68, 68), (255, 59, 48), (255, 42, 58))
        if is_red:
            fill_c = (255, 255, 255, 255)
            outline_c = (210, 215, 222, 255)
            text_c = (12, 14, 18, 255)
        else:
            fill_c = (*accent_rgb, 255) if accent_rgb != (255, 255, 255) else (255, 230, 0, 255)
            outline_c = None
            text_c = (10, 12, 16, 255)

        draw.rounded_rectangle(
            [bx, by, bx + bw, by + bh],
            radius=16,
            fill=fill_c,
            outline=outline_c,
            width=2 if outline_c else 0
        )

        f_ban = get_font(FONT_SEGOE_BOLD, 52)
        # Ensure text fits inside banner
        bbox = f_ban.getbbox(text)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        if tw > bw - 40:
            f_ban = get_font(FONT_SEGOE_BOLD, max(36, int(52 * ((bw - 40) / float(tw)))))
            bbox = f_ban.getbbox(text)
            tw = bbox[2] - bbox[0]
            th = bbox[3] - bbox[1]

        draw.text((bx + bw // 2, by + bh // 2), text, fill=(*readable_ink(fill_c[:3]), 255), font=f_ban, anchor="mm")

    @classmethod
    def _render_diagonal_headline(
        cls,
        draw: ImageDraw.ImageDraw,
        canvas: Image.Image,
        W: int,
        H: int,
        copy_data: Dict[str, Any],
        accent_rgb: Tuple[int, int, int],
        style: str
    ) -> None:
        """Renders massive commanding center headline with psychological color contrast."""
        hw = str(copy_data.get("headline_white") or copy_data.get("headline_1") or "YOUR LABS").strip().upper()
        hy1 = str(copy_data.get("headline_yellow_1") or copy_data.get("headline_2") or "ARE LYING.").strip().upper()

        combined_words = f"{hw} {hy1}".split()
        is_question = "?" in hy1 or style in ("question_pill", "translucent_card") or len(combined_words) >= 5

        if is_question and len(combined_words) >= 4:
            # Multi-line stacked question hook (Image 3 design)
            # Break words into 3 or 4 balanced lines
            if len(combined_words) == 4:
                lines = [combined_words[0] + " " + combined_words[1], combined_words[2], combined_words[3]]
            elif len(combined_words) >= 6:
                lines = [
                    " ".join(combined_words[:3]),
                    " ".join(combined_words[3:5]),
                    " ".join(combined_words[5:])
                ]
            else:
                lines = [" ".join(combined_words[:2]), " ".join(combined_words[2:4]), " ".join(combined_words[4:])]

            # Sleek translucent dark card panel behind text for extreme legibility
            card_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            d_card = ImageDraw.Draw(card_layer)
            card_w = 920
            card_h = len(lines) * 115 + 60
            card_x = (W - card_w) // 2
            card_y = 1410 - card_h
            d_card.rounded_rectangle(
                [card_x, card_y, card_x + card_w, card_y + card_h],
                radius=24,
                fill=(14, 16, 20, 210),
                outline=(255, 255, 255, 35),
                width=2
            )
            canvas.alpha_composite(card_layer)

            font = get_font(FONT_IMPACT, 105)
            curr_y = card_y + 35
            for ln in lines:
                bbox = font.getbbox(ln)
                lw = bbox[2] - bbox[0]
                lx = card_x + (card_w - lw) // 2
                cls._draw_heavy_stroked_text(draw, lx, curr_y, ln, font, fill_color=(*accent_rgb, 255), stroke_width=8)
                curr_y += 115
        else:
            # Shock / Cognitive Dissonance 2-line layout (Images 1 & 2 design)
            line1 = hw
            line2 = hy1

            f1 = get_font(FONT_IMPACT, 145)
            f2 = get_font(FONT_IMPACT, 155)

            # Check sizing
            b1 = f1.getbbox(line1)
            b2 = f2.getbbox(line2)
            w1 = b1[2] - b1[0]
            w2 = b2[2] - b2[0]

            if w1 > 920:
                f1 = get_font(FONT_IMPACT, max(85, int(145 * (920.0 / float(w1)))))
                b1 = f1.getbbox(line1)
                w1 = b1[2] - b1[0]
            if w2 > 920:
                f2 = get_font(FONT_IMPACT, max(85, int(155 * (920.0 / float(w2)))))
                b2 = f2.getbbox(line2)
                w2 = b2[2] - b2[0]

            # Color assignment
            is_red = style == "red_alert" or accent_rgb in ((239, 68, 68), (255, 59, 48), (255, 42, 58))
            if is_red:
                c1 = (255, 255, 255, 255)
                c2 = (255, 42, 58, 255)  # Punchy alarm crimson red
            elif style == "curiosity" or accent_rgb == (255, 230, 0):
                c1 = (255, 230, 0, 255)
                c2 = (255, 230, 0, 255)  # Electric neon yellow
            else:
                c1 = (255, 255, 255, 255)
                c2 = (*accent_rgb, 255)

            y1 = 920
            y2 = y1 + 155
            x1 = 120
            x2 = 120

            cls._draw_heavy_stroked_text(draw, x1, y1, line1, f1, fill_color=c1, stroke_width=9)
            cls._draw_heavy_stroked_text(draw, x2, y2, line2, f2, fill_color=c2, stroke_width=9)

    @classmethod
    def _render_diagonal_split_composition(
        cls,
        base_frame_path: str,
        output_path: str,
        copy_data: Dict[str, Any],
        genre: str,
        frame_meta: Dict[str, Any],
        accent_color: str = "#FFE600",
        style: str = "viral_split",
    ) -> None:
        """
        Renders the Flagship High-CTR Diagonal Split Thumbnail (1080x1920):
        - Left: Real speaker in moody dark studio with mic and acoustic foam.
        - Angle: Sharp diagonal slice dividing the dark left and light right side.
        - Right: Clean high-contrast studio off-white (#F5F6F8).
        - Prop overlay: Authentic stacked report sheet with green checkmarks and stamped distressed RED X.
        - Top-Right: High-urgency action badge ("WATCH BEFORE YOUR NEXT APPT").
        - Center: Massive, commanding 3D-stroked Impact typography.
        - Lower: High-contrast Contradiction Pill Banner ("NORMAL ≠ HEALTHY") safely above TikTok UI safe zone.
        """
        W, H = 1080, 1920
        accent_rgb = parse_color(accent_color, default_rgb=(255, 230, 0))
        speaker_img = cls._load_speaker_portrait(
            base_frame_path, frame_meta, W, H, face_target_ratio=0.30
        )

        # Base canvas with speaker on the left
        canvas = Image.new("RGBA", (W, H), (0, 0, 0, 255))
        canvas.paste(speaker_img, (0, 0))

        # 2. Diagonal Split Layer (Right Side Light Studio)
        split_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw_split = ImageDraw.Draw(split_layer)

        split_top_x = 870
        split_bot_y = 1680
        split_polygon = [(split_top_x, 0), (W, 0), (W, H), (0, H), (0, split_bot_y)]

        # Soft shadow along the diagonal boundary to create depth
        for s_off in range(14, 0, -2):
            alpha = int(45 * (1.0 - s_off / 14.0))
            shadow_poly = [(split_top_x - s_off, 0), (W, 0), (W, H), (0, H), (0, split_bot_y + s_off)]
            draw_split.polygon(shadow_poly, fill=(0, 0, 0, alpha))

        # Crisp clean light studio background on the right (#F5F6F8)
        draw_split.polygon(split_polygon, fill=(245, 246, 248, 255))
        # Razor-sharp diagonal border line
        draw_split.line([(split_top_x, 0), (0, split_bot_y)], fill=(222, 226, 233, 255), width=3)

        canvas = Image.alpha_composite(canvas, split_layer)

        # 3. Evidence Document Prop with Stamped Red X (Right Side)
        cls._render_evidence_doc_prop(canvas, genre=genre, copy_data=copy_data)

        # 4. Top-Right Urgency Action Badge
        draw_text = ImageDraw.Draw(canvas)
        urgency_text = str(copy_data.get("urgency_badge") or "WATCH BEFORE YOUR NEXT APPT").strip().upper()
        if urgency_text:
            cls._render_urgency_badge(draw_text, urgency_text, W)

        # 5. Center Headline Typography (Hero Element)
        cls._render_diagonal_headline(
            draw=draw_text,
            canvas=canvas,
            W=W,
            H=H,
            copy_data=copy_data,
            accent_rgb=accent_rgb,
            style=style,
        )

        # 6. Lower Contradiction Banner ("NORMAL ≠ HEALTHY")
        contra_text = str(copy_data.get("contradiction_banner") or "NORMAL ≠ HEALTHY").strip().upper()
        cls._render_contradiction_banner(draw_text, W, H, contra_text, accent_rgb=accent_rgb, style=style)

        # Save high quality JPEG
        final_im = canvas.convert("RGB")
        final_im.save(output_path, "JPEG", quality=95)

    @classmethod
    def _render_editorial_master_composition(
        cls,
        base_frame_path: str,
        output_path: str,
        copy_data: Dict[str, Any],
        genre: str,
        frame_meta: Dict[str, Any],
        accent_color: str = "#FFE600"
    ) -> None:
        """
        Composites the 1080x1920 Universal Premium Podcast Thumbnail:
        - Dark charcoal / deep navy studio backdrop.
        - Real speaker positioned on RIGHT (or dual speaker balance).
        - Bold, condensed editorial typography on LEFT.
        - Primary words in WHITE, main keyword in WARM YELLOW with brush banner.
        - Subtle curved RED accent underline.
        - Topic-aware procedural backdrop (DNA, hourglass, ECG, neural).
        - Lower-third guest / authority badge above TikTok caption safe zone.
        """
        W, H = 1080, 1920
        accent_rgb = parse_color(accent_color, default_rgb=(255, 214, 0))
        speaker_img = cls._load_speaker_portrait(base_frame_path, frame_meta, W, H)

        # Check if dual-speaker layout
        is_dual = frame_meta.get("is_dual", False)

        # 2. Intelligent Composition & Subject Placement
        # In single-speaker layout, position speaker on the RIGHT so the LEFT is a clean text canvas.
        speaker_arr = np.array(speaker_img, dtype=np.float32)

        # Build deep dark charcoal studio canvas
        bg_canvas = np.zeros((H, W, 3), dtype=np.float32)
        for y in range(H):
            # Subtle vertical vignette: deep navy/charcoal top and bottom
            grad = 14.0 + (y / float(H)) * 8.0
            bg_canvas[y, :, 0] = grad * 0.95  # R
            bg_canvas[y, :, 1] = grad * 1.05  # G
            bg_canvas[y, :, 2] = grad * 1.25  # B (deep navy-slate touch)

        if not is_dual:
            # Shift speaker subject to right side to leave generous left text area
            # Left vignette mask: fade out left 0% to 58% so text has deep contrast
            left_mask = np.ones((H, W), dtype=np.float32)
            fade_w = int(W * 0.58)
            for x in range(fade_w):
                ratio = (x / float(fade_w)) ** 1.35
                left_mask[:, x] = ratio

            # Top & Bottom Safe Zone vignette
            top_h = int(H * 0.22)
            for y in range(top_h):
                r = float((1.0 - (y / float(top_h))) ** 1.4)
                left_mask[y, :] = left_mask[y, :] * float(1.0 - (r * 0.75))
            bot_start = int(H * 0.78)
            bot_h = H - bot_start
            for y in range(bot_start, H):
                r = float(((y - bot_start) / float(bot_h)) ** 1.3)
                left_mask[y, :] = left_mask[y, :] * float(1.0 - (r * 0.85))

            composite_arr = np.zeros_like(speaker_arr)
            for c in range(3):
                composite_arr[:, :, c] = speaker_arr[:, :, c] * left_mask + bg_canvas[:, :, c] * (1.0 - left_mask)
        else:
            # Dual speaker: dark central pillar vignette for center text placement
            center_mask = np.ones((H, W), dtype=np.float32)
            for x in range(int(W * 0.25), int(W * 0.75)):
                prog = abs(x - (W / 2.0)) / (W * 0.25)
                center_mask[:, x] = min(1.0, 0.25 + (prog ** 1.2) * 0.75)
            composite_arr = np.zeros_like(speaker_arr)
            for c in range(3):
                composite_arr[:, :, c] = speaker_arr[:, :, c] * center_mask + bg_canvas[:, :, c] * (1.0 - center_mask)

        base_canvas = Image.fromarray(np.clip(composite_arr, 0, 255).astype(np.uint8)).convert("RGBA")

        # 3. Transparent Overlay for Topic Graphics & Typography
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)

        # 4. Render Topic-Aware Procedural Background Accents
        TopicAwareBackdrop.render_procedural_backdrop(
            draw=draw,
            W=W,
            H=H,
            genre=genre,
            accent_rgb=accent_rgb
        )

        # 5. Render Universal Editorial Typography (Left-Aligned or Dual-Center)
        hw = copy_data.get("headline_white") or "THE"
        hy1 = copy_data.get("headline_yellow_1") or "SECRET TO"
        hy2 = copy_data.get("headline_yellow_2") or ""
        spk_name = copy_data.get("speaker_name") or "PODCAST INTERVIEW"
        spk_tag = copy_data.get("speaker_tag") or "EXCLUSIVE"
        exact_topic = copy_data.get("exact_topic") or hy1 or "PODCAST HIGHLIGHT"
        pill_badge = copy_data.get("pill_badge") or "TOPIC"

        if not is_dual:
            cls._render_left_editorial_typography(
                draw=draw,
                W=W,
                H=H,
                hw=hw,
                hy1=hy1,
                hy2=hy2,
                spk_name=spk_name,
                spk_tag=spk_tag,
                accent_rgb=accent_rgb,
                exact_topic=exact_topic,
                pill_badge=pill_badge
            )
        else:
            cls._render_dual_editorial_typography(
                draw=draw,
                W=W,
                H=H,
                hw=hw,
                hy1=hy1,
                hy2=hy2,
                spk_name=spk_name,
                spk_tag=spk_tag,
                accent_rgb=accent_rgb,
                exact_topic=exact_topic,
                pill_badge=pill_badge
            )

        # 6. Composite & Save 1080x1920 JPEG
        final_im = Image.alpha_composite(base_canvas, overlay).convert("RGB")
        final_im.save(output_path, "JPEG", quality=95)

    @classmethod
    def _render_left_editorial_typography(
        cls,
        draw: ImageDraw.ImageDraw,
        W: int,
        H: int,
        hw: str,
        hy1: str,
        hy2: str,
        spk_name: str,
        spk_tag: str,
        accent_rgb: Tuple[int, int, int],
        exact_topic: str = "",
        pill_badge: str = ""
    ) -> None:
        start_x = 72
        max_w = 640
        badge = cls._clean_copy_field(pill_badge or "INSIGHT", 2, 20)
        font_pill = get_font(FONT_SEGOE_BOLD, 23)
        badge_box = font_pill.getbbox(badge)
        badge_w = badge_box[2] - badge_box[0] + 36
        badge_y = 300
        draw.rounded_rectangle(
            [start_x, badge_y, start_x + badge_w, badge_y + 48],
            radius=13,
            fill=(10, 12, 16, 235),
            outline=(*accent_rgb, 255),
            width=2,
        )
        draw.text((start_x + 18, badge_y + 10), badge, font=font_pill, fill=(255, 255, 255, 255))

        opening_bottom = cls._draw_spaced_copy_block(
            draw, hw, start_x, 455, max_w, 112, 64, (255, 255, 255, 255),
            max_lines=2, stroke_width=6,
        )
        highlight_y = max(710, opening_bottom + 52)
        highlight_bottom = cls._draw_highlight_copy_block(
            draw, hy1, start_x, highlight_y, max_w, accent_rgb,
        )
        support_y = max(995, highlight_bottom + 48)
        cls._draw_spaced_copy_block(
            draw, hy2, start_x, support_y, max_w, 70, 50, (255, 255, 255, 255),
            max_lines=2, stroke_width=4,
        )

        cls._render_authority_nameplate(draw, W, H, spk_name, spk_tag, accent_rgb)

    @classmethod
    def _render_dual_editorial_typography(
        cls,
        draw: ImageDraw.ImageDraw,
        W: int,
        H: int,
        hw: str,
        hy1: str,
        hy2: str,
        spk_name: str,
        spk_tag: str,
        accent_rgb: Tuple[int, int, int],
        exact_topic: str = "",
        pill_badge: str = ""
    ) -> None:
        max_w = 840
        badge = cls._clean_copy_field(pill_badge or "INSIGHT", 2, 20)
        font_pill = get_font(FONT_SEGOE_BOLD, 23)
        badge_box = font_pill.getbbox(badge)
        badge_w = badge_box[2] - badge_box[0] + 36
        badge_x = (W - badge_w) // 2
        draw.rounded_rectangle(
            [badge_x, 300, badge_x + badge_w, 348],
            radius=13,
            fill=(10, 12, 16, 235),
            outline=(*accent_rgb, 255),
            width=2,
        )
        draw.text((badge_x + 18, 310), badge, font=font_pill, fill=(255, 255, 255, 255))
        opening_bottom = cls._draw_spaced_copy_block(
            draw, hw, (W - max_w) // 2, 455, max_w, 112, 64, (255, 255, 255, 255),
            max_lines=2, stroke_width=6, align="center",
        )
        highlight_y = max(710, opening_bottom + 52)
        highlight_bottom = cls._draw_highlight_copy_block(
            draw, hy1, (W - max_w) // 2, highlight_y, max_w, accent_rgb, align="center",
        )
        cls._draw_spaced_copy_block(
            draw, hy2, (W - max_w) // 2, max(995, highlight_bottom + 48), max_w,
            70, 50, (255, 255, 255, 255), max_lines=2, stroke_width=4, align="center",
        )
        cls._render_authority_nameplate(draw, W, H, spk_name, spk_tag, accent_rgb)

    @classmethod
    def _fit_wrapped_lines(
        cls,
        text: str,
        max_w: int,
        base_size: int,
        min_size: int,
        max_lines: int = 2,
    ) -> Tuple[ImageFont.FreeTypeFont, List[str]]:
        words = re.sub(r"\s+", " ", str(text or "")).strip().upper().split()
        if not words:
            return get_font(FONT_IMPACT, min_size), []

        size = base_size
        while size >= min_size:
            font = get_font(FONT_IMPACT, size)
            lines: List[str] = []
            current = ""
            for word in words:
                candidate = f"{current} {word}".strip()
                if font.getbbox(candidate)[2] - font.getbbox(candidate)[0] <= max_w:
                    current = candidate
                elif current:
                    lines.append(current)
                    current = word
                else:
                    current = word
            if current:
                lines.append(current)
            if len(lines) <= max_lines and all(
                font.getbbox(line)[2] - font.getbbox(line)[0] <= max_w for line in lines
            ):
                return font, lines
            size -= 4

        font = get_font(FONT_IMPACT, min_size)
        lines = []
        current = ""
        for word in words:
            candidate = f"{current} {word}".strip()
            if current and font.getbbox(candidate)[2] - font.getbbox(candidate)[0] > max_w:
                lines.append(current)
                current = word
            else:
                current = candidate
        if current:
            lines.append(current)
        if len(lines) > max_lines:
            lines = lines[:max_lines]
            last = lines[-1]
            while last and font.getbbox(last + "...")[2] - font.getbbox(last + "...")[0] > max_w:
                last = last.rsplit(" ", 1)[0] if " " in last else last[:-1]
            lines[-1] = (last + "...") if last else "..."
        return font, lines

    @classmethod
    def _draw_spaced_copy_block(
        cls,
        draw: ImageDraw.ImageDraw,
        text: str,
        x: int,
        y: int,
        max_w: int,
        base_size: int,
        min_size: int,
        fill: tuple,
        max_lines: int = 2,
        stroke_width: int = 4,
        align: str = "left",
    ) -> int:
        font, lines = cls._fit_wrapped_lines(text, max_w, base_size, min_size, max_lines)
        cursor_y = y
        for line in lines:
            bbox = font.getbbox(line)
            line_w = bbox[2] - bbox[0]
            line_h = bbox[3] - bbox[1]
            line_x = x + (max_w - line_w) // 2 if align == "center" else x
            draw_text_with_stroke_and_shadow(
                draw,
                (line_x, cursor_y),
                line,
                font,
                fill=fill,
                stroke_fill=(0, 0, 0, 245),
                stroke_width=stroke_width,
                shadow_offset=(3, 5),
            )
            cursor_y += line_h + 18
        return cursor_y

    @classmethod
    def _draw_highlight_copy_block(
        cls,
        draw: ImageDraw.ImageDraw,
        text: str,
        x: int,
        y: int,
        max_w: int,
        accent_rgb: Tuple[int, int, int],
        align: str = "left",
    ) -> int:
        font, lines = cls._fit_wrapped_lines(text, max_w - 24, 100, 64, 2)
        cursor_y = y
        for line in lines:
            bbox = font.getbbox(line)
            line_w = bbox[2] - bbox[0]
            line_h = bbox[3] - bbox[1]
            ribbon_w = min(max_w, line_w + 48)
            ribbon_x = x + (max_w - ribbon_w) // 2 if align == "center" else x
            ribbon_h = line_h + 28
            cls._draw_brush_ribbon(
                draw, ribbon_x - 6, cursor_y, ribbon_w, ribbon_h, fill=(*accent_rgb, 255)
            )
            text_x = ribbon_x + (ribbon_w - line_w) // 2 if align == "center" else ribbon_x + 22
            draw.text((text_x, cursor_y + 12), line, font=font, fill=(12, 12, 14, 255))
            cursor_y += ribbon_h + 14
        return cursor_y

    @classmethod
    def _draw_brush_ribbon(
        cls,
        draw: ImageDraw.ImageDraw,
        bx: int,
        by: int,
        bw: int,
        bh: int,
        fill: tuple
    ) -> None:
        """Renders an organic editorial brush highlight badge with distressed edges."""
        # Keep the brush accents proportional to the text height.
        edge = max(4, int(bh * 0.18))
        draw.rounded_rectangle(
            [bx + 12, by, bx + bw - 12, by + bh],
            radius=max(6, int(bh * 0.12)),
            fill=fill,
        )
        left_poly = [
            (bx + 16, by), (bx + 2, by + edge), (bx + 10, by + bh // 2),
            (bx - 4, by + int(bh * 0.72)), (bx + 12, by + bh), (bx + 24, by + bh),
        ]
        draw.polygon(left_poly, fill=fill)
        right_poly = [
            (bx + bw - 24, by), (bx + bw - 8, by + edge),
            (bx + bw + 6, by + int(bh * 0.42)), (bx + bw - 4, by + int(bh * 0.7)),
            (bx + bw + 10, by + bh), (bx + bw - 16, by + bh),
        ]
        draw.polygon(right_poly, fill=fill)

    @classmethod
    def _draw_red_curved_stroke(
        cls,
        draw: ImageDraw.ImageDraw,
        ux: int,
        uy: int,
        uw: int
    ) -> None:
        """Renders a cinematic curved red brush stroke underline."""
        red = (255, 59, 48, 255)
        pts_top = []
        pts_bot = []
        for x in range(ux, ux + uw, 6):
            prog = (x - ux) / float(uw)
            arch = np.sin(prog * np.pi)
            thick = 4.0 + arch * 11.0
            y_center = uy + np.sin(prog * 2.8) * 6.0
            pts_top.append((x, y_center - thick / 2.0))
            pts_bot.append((x, y_center + thick / 2.0))

        poly = pts_top + pts_bot[::-1]
        draw.polygon(poly, fill=red)

    @classmethod
    def _render_authority_nameplate(
        cls,
        draw: ImageDraw.ImageDraw,
        W: int,
        H: int,
        spk_name: str,
        spk_tag: str,
        accent_rgb: Tuple[int, int, int]
    ) -> None:
        """
        Renders the clean editorial guest authority nameplate:
        PETER ATTIA
        -----------
        LONGEVITY EXPERT
        Positioned cleanly at X: 640-680, Y: 1560 (safely inside 3:4 profile grid and above TikTok captions).
        """
        name_str = spk_name.strip().upper()
        tag_str = spk_tag.strip().upper()
        font_name, nw, _ = cls.fit_text_font(
            name_str, max_w=W - 144, base_size=30, min_size=20, font_path=FONT_SEGOE_BOLD
        )
        font_tag, _, _ = cls.fit_text_font(
            tag_str, max_w=W - 144, base_size=20, min_size=15, font_path=FONT_SEGOE_REG
        )
        nx = max(72, W - nw - 72)
        ny = 1510

        # Speaker Name
        draw_text_with_stroke_and_shadow(
            draw, (nx, ny), name_str, font_name,
            fill=(255, 255, 255, 255),
            stroke_fill=(0, 0, 0, 220),
            stroke_width=3,
            shadow_offset=(2, 3)
        )

        # Warm Gold Accent Rule
        line_w = min(W - nx - 72, max(nw, 220))
        draw.line([nx, ny + 40, nx + line_w, ny + 40], fill=(*accent_rgb, 240), width=3)

        # Authority Tag / Subtitle
        draw.text((nx, ny + 48), tag_str, font=font_tag, fill=(210, 210, 210, 240))

    @classmethod
    def _draw_curved_red_arrow(
        cls,
        canvas: Image.Image,
        start: Tuple[int, int],
        end: Tuple[int, int],
        control: Tuple[int, int],
        width: int = 18,
        color: Tuple[int, int, int, int] = (245, 34, 45, 255)
    ) -> None:
        """
        Renders an organic glowing curved red callout arrow (Quadratic Bezier)
        with a drop shadow and a sharp directional arrowhead pointing to the focal metric.
        """
        W, H = canvas.size
        arrow_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw_arrow = ImageDraw.Draw(arrow_layer)

        # 1. Sample quadratic Bezier points
        steps = 60
        pts = []
        for i in range(steps + 1):
            t = i / float(steps)
            bx = (1 - t) ** 2 * start[0] + 2 * (1 - t) * t * control[0] + (t ** 2) * end[0]
            by = (1 - t) ** 2 * start[1] + 2 * (1 - t) * t * control[1] + (t ** 2) * end[1]
            pts.append((bx, by))

        # 2. Draw thick stroke along curve with gentle taper
        for i in range(len(pts) - 1):
            t = i / float(steps)
            seg_w = max(8, int(width * (1.1 - 0.25 * t)))
            p_a = pts[i]
            p_b = pts[i + 1]
            draw_arrow.line([p_a, p_b], fill=color, width=seg_w)
            draw_arrow.ellipse(
                [p_a[0] - seg_w // 2, p_a[1] - seg_w // 2, p_a[0] + seg_w // 2, p_a[1] + seg_w // 2],
                fill=color
            )

        # 3. Arrowhead at tip (end point)
        dx = end[0] - control[0]
        dy = end[1] - control[1]
        angle = math.atan2(dy, dx)

        head_len = max(34, int(width * 2.2))
        head_w = max(24, int(width * 1.6))

        tip = (end[0], end[1])
        barb1 = (
            end[0] - head_len * math.cos(angle) + head_w * math.sin(angle),
            end[1] - head_len * math.sin(angle) - head_w * math.cos(angle)
        )
        barb2 = (
            end[0] - head_len * math.cos(angle) - head_w * math.sin(angle),
            end[1] - head_len * math.sin(angle) + head_w * math.cos(angle)
        )
        notch = (
            end[0] - (head_len * 0.72) * math.cos(angle),
            end[1] - (head_len * 0.72) * math.sin(angle)
        )
        draw_arrow.polygon([tip, barb1, notch, barb2], fill=color)

        # 4. Soft glow & shadow
        shadow_layer = arrow_layer.filter(ImageFilter.GaussianBlur(radius=8))
        canvas.paste(shadow_layer, (4, 6), shadow_layer)
        canvas.alpha_composite(arrow_layer)

    @classmethod
    def _render_cgm_phone_graphic(
        cls,
        canvas: Image.Image,
        px: int = 560,
        py: int = 680,
        pw: int = 440,
        ph: int = 660
    ) -> None:
        """
        Renders a realistic dark smartphone screen running a continuous glucose monitor (CGM) app,
        showing baseline glucose suddenly spiking to 215 mg/dL with a glowing red highlight.
        """
        W, H = canvas.size
        cgm_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(cgm_layer)

        # 1. Phone Body (Dark Slate Glass with drop shadow)
        draw.rounded_rectangle([px + 12, py + 16, px + pw + 12, py + ph + 16], radius=44, fill=(0, 0, 0, 160))
        draw.rounded_rectangle([px, py, px + pw, py + ph], radius=44, fill=(24, 28, 36, 255), outline=(65, 75, 95, 255), width=4)

        # Inner OLED Screen
        screen_margin = 14
        sx, sy, sw, sh = px + screen_margin, py + screen_margin, pw - 2 * screen_margin, ph - 2 * screen_margin
        draw.rounded_rectangle([sx, sy, sx + sw, sy + sh], radius=32, fill=(10, 14, 20, 255))

        # Top Status Bar
        font_small = get_font(FONT_SEGOE_BOLD, 18)
        font_tiny = get_font(FONT_SEGOE_REG, 15)
        draw.text((sx + 24, sy + 18), "09:41", font=font_small, fill=(180, 190, 205, 240))
        draw.text((sx + sw - 85, sy + 18), "●●● 5G", font=font_tiny, fill=(150, 165, 185, 220))

        # App Header: SENSOR LIVE
        font_med = get_font(FONT_SEGOE_BOLD, 22)
        draw.text((sx + 24, sy + 58), "CGM SENSOR", font=font_med, fill=(0, 240, 255, 255))
        draw.rounded_rectangle([sx + sw - 95, sy + 58, sx + sw - 20, sy + 84], radius=6, fill=(0, 240, 255, 40), outline=(0, 240, 255, 180), width=1)
        draw.text((sx + sw - 85, sy + 62), "LIVE", font=get_font(FONT_SEGOE_BOLD, 14), fill=(0, 240, 255, 255))

        # Big Number Readout: 215 mg/dL
        font_giant = get_font(FONT_IMPACT, 72)
        draw.text((sx + 24, sy + 95), "215", font=font_giant, fill=(255, 59, 48, 255))
        draw.text((sx + 150, sy + 120), "mg/dL", font=font_med, fill=(220, 220, 225, 220))
        draw.rounded_rectangle([sx + 150, sy + 150, sx + 290, sy + 180], radius=8, fill=(255, 59, 48, 60), outline=(255, 59, 48, 200), width=1)
        draw.text((sx + 160, sy + 154), "▲ HIGH SPIKE", font=get_font(FONT_SEGOE_BOLD, 16), fill=(255, 80, 70, 255))

        # Grid Lines inside chart area
        chart_x = sx + 20
        chart_y = sy + 210
        chart_w = sw - 40
        chart_h = sh - 250

        levels = [(240, "240"), (180, "180"), (120, "120"), (70, "70")]
        for val, lbl in levels:
            rel_y = chart_y + int(chart_h * (1.0 - (val - 50) / 200.0))
            for dx in range(0, chart_w, 12):
                draw.line([(chart_x + dx, rel_y), (chart_x + dx + 6, rel_y)], fill=(45, 55, 75, 180), width=1)
            draw.text((chart_x + chart_w - 36, rel_y - 12), lbl, font=get_font(FONT_SEGOE_REG, 13), fill=(100, 115, 140, 200))

        # Glucose Curve Data (Spike shape)
        curve_pts = []
        num_pts = 40
        for i in range(num_pts):
            prog = i / float(num_pts - 1)
            cx = chart_x + int(prog * (chart_w - 45))
            if prog < 0.35:
                glucose = 92 + math.sin(prog * 20) * 4
            elif prog < 0.72:
                sp_prog = (prog - 0.35) / 0.37
                glucose = 95 + (215 - 95) * (math.sin(sp_prog * math.pi * 0.5) ** 1.8)
            else:
                pl_prog = (prog - 0.72) / 0.28
                glucose = 215 - 35 * pl_prog
            cy = chart_y + int(chart_h * (1.0 - (glucose - 50) / 200.0))
            curve_pts.append((cx, cy))

        # Fill under curve
        base_y = chart_y + chart_h
        poly = [(curve_pts[0][0], base_y)] + curve_pts + [(curve_pts[-1][0], base_y)]
        draw.polygon(poly, fill=(255, 59, 48, 45))

        # Draw neon curve line
        for i in range(len(curve_pts) - 1):
            prog = i / float(len(curve_pts) - 1)
            c = (52, 199, 89, 255) if prog < 0.35 else ((255, 204, 0, 255) if prog < 0.5 else (255, 59, 48, 255))
            draw.line([curve_pts[i], curve_pts[i + 1]], fill=c, width=5)

        # Highlight peak dot
        peak_x, peak_y = curve_pts[int(num_pts * 0.72)]
        draw.ellipse([peak_x - 18, peak_y - 18, peak_x + 18, peak_y + 18], outline=(255, 59, 48, 120), width=3)
        draw.ellipse([peak_x - 9, peak_y - 9, peak_x + 9, peak_y + 9], fill=(255, 255, 255, 255), outline=(255, 59, 48, 255), width=3)

        canvas.alpha_composite(cgm_layer)

        # Glowing curved red callout arrow pointing to peak
        arrow_start = (px - 60, py + 120)
        arrow_control = (px + 40, py + 220)
        arrow_end = (peak_x - 12, peak_y - 12)
        cls._draw_curved_red_arrow(canvas, start=arrow_start, end=arrow_end, control=arrow_control, width=18)

    @classmethod
    def _render_artery_plaque_graphic(
        cls,
        canvas: Image.Image,
        cx: int = 740,
        cy: int = 940,
        r: int = 185
    ) -> None:
        """
        Renders an authentic 3D biological artery cross-section showing severe plaque blockage,
        Apo-B/LDL circulating particles, and a glowing red callout arrow.
        """
        W, H = canvas.size
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(layer)

        # Drop shadow
        draw.ellipse([cx - r + 10, cy - r + 14, cx + r + 10, cy + r + 14], fill=(0, 0, 0, 170))

        # Outer Artery Wall (Tunica Adventitia / Media - Dark Crimson / Pink Muscular Ring)
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(168, 28, 46, 255), outline=(220, 50, 70, 255), width=6)
        r_med = int(r * 0.86)
        draw.ellipse([cx - r_med, cy - r_med, cx + r_med, cy + r_med], fill=(215, 45, 65, 255), outline=(140, 20, 35, 255), width=3)
        # Endothelium Inner Circle (Normal Lumen channel)
        r_lum = int(r * 0.72)
        draw.ellipse([cx - r_lum, cy - r_lum, cx + r_lum, cy + r_lum], fill=(20, 22, 30, 255))

        # Atherosclerotic Plaque Lesion (Large fatty yellow dome intruding into lumen)
        plaque_pts = []
        start_ang = math.radians(20)
        end_ang = math.radians(190)
        for a in np.linspace(start_ang, end_ang, 30):
            px = cx + int(r_lum * math.cos(a))
            py = cy + int(r_lum * math.sin(a))
            plaque_pts.append((px, py))
        apex_x = cx - int(r_lum * 0.25)
        apex_y = cy - int(r_lum * 0.15)
        for t in np.linspace(0, 1, 20):
            bx = (1 - t) ** 2 * plaque_pts[-1][0] + 2 * (1 - t) * t * apex_x + (t ** 2) * plaque_pts[0][0]
            by = (1 - t) ** 2 * plaque_pts[-1][1] + 2 * (1 - t) * t * apex_y + (t ** 2) * plaque_pts[0][1]
            plaque_pts.append((bx, by))

        draw.polygon(plaque_pts, fill=(245, 195, 35, 255), outline=(215, 160, 20, 255))
        # Fatty Lipid Core streak
        draw.ellipse([cx - 40, cy + 20, cx + 80, cy + 90], fill=(255, 235, 120, 220))

        # Circulating Apo-B / LDL Cyan Particle Spheres
        particles = [
            (cx - int(r_lum * 0.45), cy - int(r_lum * 0.35), 11),
            (cx - int(r_lum * 0.15), cy - int(r_lum * 0.45), 9),
            (cx + int(r_lum * 0.25), cy - int(r_lum * 0.30), 12),
            (cx - int(r_lum * 0.20), cy - int(r_lum * 0.10), 10),
        ]
        for px, py, pr in particles:
            draw.ellipse([px - pr - 3, py - pr - 3, px + pr + 3, py + pr + 3], fill=(0, 240, 255, 90))
            draw.ellipse([px - pr, py - pr, px + pr, py + pr], fill=(0, 240, 255, 255))
            draw.ellipse([px - pr // 2, py - pr // 2, px, py], fill=(255, 255, 255, 240))

        # Floating Callout Badge: APO-B PLAQUE
        font_badge = get_font(FONT_SEGOE_BOLD, 20)
        bx, by, bw, bh = cx - 110, cy + r + 18, 220, 42
        draw.rounded_rectangle([bx + 4, by + 4, bx + bw + 4, by + bh + 4], radius=10, fill=(0, 0, 0, 160))
        draw.rounded_rectangle([bx, by, bx + bw, by + bh], radius=10, fill=(24, 28, 36, 250), outline=(245, 195, 35, 240), width=2)
        draw.text((bx + 20, by + 9), "⚠️ APO-B PLAQUE", font=font_badge, fill=(255, 230, 0, 255))

        canvas.alpha_composite(layer)

        # Curved red callout arrow pointing right into the plaque lesion
        arrow_start = (cx + r + 80, cy - 60)
        arrow_control = (cx + r + 20, cy + 40)
        arrow_end = (cx + 35, cy + 50)
        cls._draw_curved_red_arrow(canvas, start=arrow_start, end=arrow_end, control=arrow_control, width=18)

    @classmethod
    def _render_zone2_gauge_graphic(
        cls,
        canvas: Image.Image,
        cx: int = 740,
        cy: int = 940,
        radius: int = 195
    ) -> None:
        """
        Renders the Zone 2 Speedometer HUD Arc Gauge (Zones 1-5, neon cyan Zone 2 illuminated, 132 BPM).
        """
        W, H = canvas.size
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(layer)

        # Dark background plate
        draw.ellipse([cx - radius - 20, cy - radius - 20, cx + radius + 20, cy + radius + 20], fill=(16, 20, 28, 240), outline=(45, 55, 75, 220), width=3)

        # 5 Arc Segments from angle 140° to 400° (span 260°)
        zones = [
            ("Z1", 140, 190, (80, 95, 120, 255), "RECOVERY"),
            ("Z2", 192, 246, (0, 240, 255, 255), "FAT BURN"),   # HERO ZONE
            ("Z3", 248, 298, (52, 199, 89, 255), "AEROBIC"),
            ("Z4", 300, 350, (255, 149, 0, 255), "THRESHOLD"),
            ("Z5", 352, 400, (255, 59, 48, 255), "VO2 MAX"),
        ]

        for z_name, a_start, a_end, color, label in zones:
            thick = 26 if z_name == "Z2" else 16
            bbox = [cx - radius, cy - radius, cx + radius, cy + radius]
            draw.arc(bbox, start=a_start, end=a_end, fill=color, width=thick)

        # Big Readout in center: 132 BPM
        font_bpm_num = get_font(FONT_IMPACT, 78)
        font_bpm_lbl = get_font(FONT_SEGOE_BOLD, 24)
        draw.text((cx - 70, cy - 65), "132", font=font_bpm_num, fill=(255, 255, 255, 255))
        draw.text((cx - 28, cy + 18), "BPM", font=font_bpm_lbl, fill=(0, 240, 255, 255))

        # Zone 2 Status Pill
        font_status = get_font(FONT_SEGOE_BOLD, 18)
        bx, by, bw, bh = cx - 110, cy + 62, 220, 38
        draw.rounded_rectangle([bx, by, bx + bw, by + bh], radius=8, fill=(0, 240, 255, 45), outline=(0, 240, 255, 240), width=2)
        draw.text((cx - 82, by + 7), "★ ZONE 2 ACTIVE", font=font_status, fill=(0, 240, 255, 255))

        canvas.alpha_composite(layer)

        # Curved red pointer arrow pointing to Zone 2 arc segment
        ang = math.radians(219)
        target_x = cx + int(radius * math.cos(ang))
        target_y = cy + int(radius * math.sin(ang))
        cls._draw_curved_red_arrow(canvas, start=(target_x - 120, target_y - 120), end=(target_x - 10, target_y - 10), control=(target_x - 100, target_y - 30), width=18)

    @classmethod
    def _render_fasting_plate_graphic(
        cls,
        canvas: Image.Image,
        cx: int = 740,
        cy: int = 940,
        r: int = 180
    ) -> None:
        """Renders dinner plate with stamped distressed red X and 16:8 fasting window badge."""
        W, H = canvas.size
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(layer)

        draw.ellipse([cx - r + 8, cy - r + 12, cx + r + 8, cy + r + 12], fill=(0, 0, 0, 160))
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(235, 238, 245, 255), outline=(195, 202, 215, 255), width=6)
        r_in = int(r * 0.78)
        draw.ellipse([cx - r_in, cy - r_in, cx + r_in, cy + r_in], fill=(255, 255, 255, 255), outline=(210, 218, 230, 255), width=2)

        x_col = (235, 35, 45, 245)
        w_bar = 28
        draw.line([(cx - r_in + 20, cy - r_in + 20), (cx + r_in - 20, cy + r_in - 20)], fill=x_col, width=w_bar)
        draw.line([(cx + r_in - 20, cy - r_in + 20), (cx - r_in + 20, cy + r_in - 20)], fill=x_col, width=w_bar)

        bx, by, bw, bh = cx - 110, cy + r + 16, 220, 42
        draw.rounded_rectangle([bx, by, bx + bw, by + bh], radius=10, fill=(24, 28, 36, 250), outline=(235, 35, 45, 240), width=2)
        draw.text((bx + 28, by + 9), "⏳ 16 : 8 WINDOW", font=get_font(FONT_SEGOE_BOLD, 20), fill=(255, 255, 255, 255))

        canvas.alpha_composite(layer)

    @classmethod
    def _render_muscle_loss_graphic(
        cls,
        canvas: Image.Image,
        cx: int = 740,
        cy: int = 940,
        r: int = 180
    ) -> None:
        """Renders muscle cross-section MRI showing fatty marbling infiltration and downward loss arrow."""
        W, H = canvas.size
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(layer)

        draw.ellipse([cx - r + 8, cy - r + 12, cx + r + 8, cy + r + 12], fill=(0, 0, 0, 160))
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(60, 65, 80, 255), outline=(120, 130, 155, 255), width=4)
        r_m = int(r * 0.82)
        draw.ellipse([cx - r_m, cy - r_m, cx + r_m, cy + r_m], fill=(130, 32, 45, 255))

        for a in np.linspace(0.4, 2.7, 7):
            mx = cx + int(r_m * 0.55 * math.cos(a))
            my = cy + int(r_m * 0.55 * math.sin(a))
            draw.ellipse([mx - 18, my - 8, mx + 18, my + 8], fill=(245, 210, 80, 220))

        r_bone = int(r * 0.28)
        draw.ellipse([cx - r_bone, cy - r_bone, cx + r_bone, cy + r_bone], fill=(235, 240, 250, 255), outline=(180, 190, 205, 255), width=3)

        bx, by, bw, bh = cx - 110, cy + r + 16, 220, 42
        draw.rounded_rectangle([bx, by, bx + bw, by + bh], radius=10, fill=(24, 28, 36, 250), outline=(255, 59, 48, 240), width=2)
        draw.text((bx + 16, by + 9), "⚠️ MUSCLE LOSS", font=get_font(FONT_SEGOE_BOLD, 20), fill=(255, 75, 65, 255))

        canvas.alpha_composite(layer)
        cls._draw_curved_red_arrow(canvas, start=(cx + r + 60, cy - 80), end=(cx + 35, cy + 45), control=(cx + r + 10, cy + 10), width=18)

    @classmethod
    def _render_brain_sleep_graphic(
        cls,
        canvas: Image.Image,
        cx: int = 740,
        cy: int = 940,
        r: int = 180
    ) -> None:
        """Renders Sleep EEG monitor with red circled spike at 8 PM bedtime."""
        W, H = canvas.size
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(layer)

        mw, mh = int(r * 2.2), int(r * 1.8)
        mx, my = cx - mw // 2, cy - mh // 2
        draw.rounded_rectangle([mx + 8, my + 10, mx + mw + 8, my + mh + 10], radius=24, fill=(0, 0, 0, 160))
        draw.rounded_rectangle([mx, my, mx + mw, my + mh], radius=24, fill=(18, 24, 34, 255), outline=(45, 65, 95, 255), width=3)

        draw.text((mx + 20, my + 16), "SLEEP EEG • REM/DEEP", font=get_font(FONT_SEGOE_BOLD, 17), fill=(0, 240, 255, 255))
        draw.text((mx + mw - 95, my + 16), "🌙 8:00 PM", font=get_font(FONT_SEGOE_BOLD, 16), fill=(255, 230, 0, 255))

        chart_y = my + 80
        eeg_pts = []
        num_pts = 35
        for i in range(num_pts):
            prog = i / float(num_pts - 1)
            px = mx + 20 + int(prog * (mw - 40))
            if 0.45 < prog < 0.65:
                amp = math.sin((prog - 0.45) * math.pi / 0.2) * 55
            else:
                amp = math.sin(prog * 18) * 16
            py = chart_y + 40 - int(amp)
            eeg_pts.append((px, py))

        for i in range(len(eeg_pts) - 1):
            c = (255, 59, 48, 255) if (0.42 < i / float(num_pts) < 0.68) else (0, 240, 255, 220)
            draw.line([eeg_pts[i], eeg_pts[i + 1]], fill=c, width=4)

        sp_x, sp_y = eeg_pts[int(num_pts * 0.55)]
        draw.ellipse([sp_x - 24, sp_y - 24, sp_x + 24, sp_y + 24], outline=(255, 59, 48, 255), width=4)

        bx, by, bw, bh = cx - 110, my + mh + 14, 220, 42
        draw.rounded_rectangle([bx, by, bx + bw, by + bh], radius=10, fill=(24, 28, 36, 250), outline=(255, 230, 0, 240), width=2)
        draw.text((bx + 26, by + 9), "🛑 STOP AT 8 PM", font=get_font(FONT_SEGOE_BOLD, 20), fill=(255, 230, 0, 255))

        canvas.alpha_composite(layer)
        cls._draw_curved_red_arrow(canvas, start=(sp_x - 120, sp_y - 120), end=(sp_x - 18, sp_y - 18), control=(sp_x - 100, sp_y - 30), width=18)

    @classmethod
    def _render_longevity_strength_graphic(
        cls,
        canvas: Image.Image,
        cx: int = 740,
        cy: int = 940,
        r: int = 180
    ) -> None:
        """Renders senior fitness kettlebell meter & biological age readout."""
        W, H = canvas.size
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(layer)

        draw.ellipse([cx - r + 8, cy - r + 12, cx + r + 8, cy + r + 12], fill=(0, 0, 0, 160))
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(18, 24, 34, 255), outline=(52, 199, 89, 240), width=4)

        font_giant = get_font(FONT_IMPACT, 68)
        font_med = get_font(FONT_SEGOE_BOLD, 20)
        draw.text((cx - 75, cy - 60), "80+", font=font_giant, fill=(255, 230, 0, 255))
        draw.text((cx - 65, cy + 18), "STRENGTH", font=font_med, fill=(52, 199, 89, 255))

        bx, by, bw, bh = cx - 110, cy + r + 14, 220, 42
        draw.rounded_rectangle([bx, by, bx + bw, by + bh], radius=10, fill=(24, 28, 36, 250), outline=(52, 199, 89, 240), width=2)
        draw.text((bx + 18, by + 9), "💪 CENTENARIAN", font=font_med, fill=(255, 255, 255, 255))

        canvas.alpha_composite(layer)
        cls._draw_curved_red_arrow(canvas, start=(cx + r + 50, cy - 80), end=(cx + 40, cy + 30), control=(cx + r + 10, cy + 5), width=18)

    @classmethod
    def _render_finance_wealth_graphic(
        cls,
        canvas: Image.Image,
        cx: int = 740,
        cy: int = 940,
        r: int = 180
    ) -> None:
        """Renders financial exponential breakout chart HUD."""
        W, H = canvas.size
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(layer)

        mw, mh = int(r * 2.2), int(r * 1.8)
        mx, my = cx - mw // 2, cy - mh // 2
        draw.rounded_rectangle([mx + 8, my + 10, mx + mw + 8, my + mh + 10], radius=24, fill=(0, 0, 0, 160))
        draw.rounded_rectangle([mx, my, mx + mw, my + mh], radius=24, fill=(18, 24, 34, 255), outline=(52, 199, 89, 240), width=3)

        draw.text((mx + 20, my + 16), "PROFIT BREAKOUT", font=get_font(FONT_SEGOE_BOLD, 18), fill=(52, 199, 89, 255))
        draw.text((mx + mw - 85, my + 16), "▲ +340%", font=get_font(FONT_SEGOE_BOLD, 17), fill=(52, 199, 89, 255))

        chart_pts = []
        for i in range(25):
            prog = i / 24.0
            px = mx + 25 + int(prog * (mw - 50))
            py = my + mh - 35 - int((prog ** 2.4) * (mh - 80))
            chart_pts.append((px, py))

        for i in range(len(chart_pts) - 1):
            draw.line([chart_pts[i], chart_pts[i + 1]], fill=(52, 199, 89, 255), width=5)

        bx, by, bw, bh = cx - 110, my + mh + 14, 220, 42
        draw.rounded_rectangle([bx, by, bx + bw, by + bh], radius=10, fill=(24, 28, 36, 250), outline=(52, 199, 89, 240), width=2)
        draw.text((bx + 26, by + 9), "🚀 10X LEVERAGE", font=get_font(FONT_SEGOE_BOLD, 20), fill=(52, 199, 89, 255))

        canvas.alpha_composite(layer)
        cls._draw_curved_red_arrow(canvas, start=(chart_pts[-1][0] - 110, chart_pts[-1][1] - 80), end=(chart_pts[-1][0] - 10, chart_pts[-1][1] - 10), control=(chart_pts[-1][0] - 80, chart_pts[-1][1] - 20), width=18)

    @classmethod
    def _render_general_studio_graphic(
        cls,
        canvas: Image.Image,
        cx: int = 740,
        cy: int = 940
    ) -> None:
        """Renders dynamic camera HUD focus reticle with curved red pointer."""
        W, H = canvas.size
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(layer)

        r = 130
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(0, 240, 255, 140), width=2)
        draw.line([(cx - r - 20, cy), (cx - r + 15, cy)], fill=(0, 240, 255, 220), width=3)
        draw.line([(cx + r - 15, cy), (cx + r + 20, cy)], fill=(0, 240, 255, 220), width=3)
        draw.line([(cx, cy - r - 20), (cx, cy - r + 15)], fill=(0, 240, 255, 220), width=3)
        draw.line([(cx, cy + r - 15), (cx, cy + r + 20)], fill=(0, 240, 255, 220), width=3)

        canvas.alpha_composite(layer)
        cls._draw_curved_red_arrow(canvas, start=(cx - 140, cy - 140), end=(cx - 20, cy - 20), control=(cx - 120, cy - 40), width=18)

    @classmethod
    def _clean_cover_headline(
        cls,
        copy_data: Dict[str, Any],
        title: str = "",
        hook: str = "",
    ) -> Tuple[List[str], set]:
        filler = {"THE REAL STORY", "WHAT MATTERS", "INSIGHT", "KEY INSIGHT", "WATCH THIS", "PODCAST CLIP"}
        data = copy_data or {}
        white = " ".join(str(data.get("headline_white") or "").split())
        main = " ".join(str(data.get("headline_yellow_1") or "").split())
        ai_made = data.get("generation_source") in ("gemini", "ollama", "groq", "openrouter")
        words: List[str] = []
        highlight: set = set()
        if ai_made and main and white.upper() not in filler and main.upper() not in filler:
            if len(white.split()) + len(main.split()) <= 6:
                words = white.split() + main.split()
                highlight = set(range(len(white.split()), len(words)))
            elif len(main.split()) >= 2:
                words = main.split()
                from .subtitles import SubtitleGenerator
                pick = SubtitleGenerator._pick_highlight_word(words)
                highlight = {pick} if pick >= 0 else set()
        if len(words) < 3:
            source = " ".join(str(title or hook or "").split())
            source = re.sub(r"[\"“”#]", "", source).strip(" .,:;-")
            words = source.split()[:9]
            from .subtitles import SubtitleGenerator
            pick = SubtitleGenerator._pick_highlight_word(words)
            highlight = {pick} if pick >= 0 else set()
        if len(highlight) > 3:
            keep = sorted(highlight, key=lambda i: -len(words[i]))[:2]
            highlight = set(keep)
        return words, highlight

    COVER_VARIANTS = (
        ("thumb_1", "clean_bold", "curiosity", 0.2),
        ("thumb_2", "clean_box", "warning", 0.45),
        ("thumb_3", "clean_dark", "formula", 0.7),
    )

    @staticmethod
    def cover_titles(primary: str, hook: str = "", candidates: Optional[List[Any]] = None) -> List[str]:
        pool = [primary]
        for item in candidates or []:
            pool.append(item.get("hook") or item.get("text") if isinstance(item, dict) else item)
        pool.append(hook)
        seen, titles = set(), []
        for text in pool:
            text = " ".join(str(text or "").split())
            if text and text.lower() not in seen:
                seen.add(text.lower())
                titles.append(text)
        titles = titles or ["Podcast highlight"]
        return [titles[i % len(titles)] for i in range(3)]

    @classmethod
    def _render_clean_cover_composition(
        cls,
        base_frame_path: str,
        output_path: str,
        words: List[str],
        highlight: set,
        frame_meta: Dict[str, Any],
        variant: str = "clean_bold",
    ) -> None:
        from PIL import ImageEnhance
        from .config import FONTS_DIR
        W, H = 1080, 1920
        base = cls._load_speaker_portrait(base_frame_path, frame_meta, W, H, face_target_ratio=0.5).convert("RGB")
        base = ImageEnhance.Contrast(base).enhance(1.06)
        base = ImageEnhance.Color(base).enhance(1.1)
        canvas = base.convert("RGBA")

        is_box = variant in ("clean_box", "clean_dark")
        is_dark = variant == "clean_dark"
        font_file = FONTS_DIR / ("Poppins-ExtraBold.ttf" if is_box else "Anton-Regular.ttf")
        tokens = [w.upper() for w in words] if not is_box else list(words)
        max_w = 940 if is_box else 960
        sizes = (132, 120, 110, 100, 90, 80) if is_box else (210, 190, 172, 156, 140, 124, 110)
        lines: List[List[int]] = []
        font = None
        for size in sizes:
            font = get_font(str(font_file), size)
            lines = [[]]
            for idx, tok in enumerate(tokens):
                trial = " ".join(tokens[i] for i in lines[-1] + [idx])
                if lines[-1] and font.getlength(trial) > max_w:
                    lines.append([idx])
                else:
                    lines[-1].append(idx)
            if len(lines) <= 3 and all(font.getlength(" ".join(tokens[i] for i in ln)) <= max_w for ln in lines):
                break
        ascent, descent = font.getmetrics()
        line_h = int((ascent + descent) * (1.02 if is_box else 0.92))
        block_h = line_h * len(lines)
        top_y = 1180 if is_dark else 330
        face = frame_meta.get("best_face") if isinstance(frame_meta, dict) else None
        if isinstance(face, dict) and not frame_meta.get("is_dual"):
            try:
                raw_w, raw_h = Image.open(base_frame_path).size
                scale = max(W / float(raw_w), H / float(raw_h))
                crop_y = (int(round(raw_h * scale)) - H) // 2
                face_top = float(face.get("y", 0)) * scale - crop_y
                face_bottom = (float(face.get("y", 0)) + float(face.get("h", 0))) * scale - crop_y
                if face_top < top_y + block_h + 40 and face_bottom > top_y - 40:
                    above = face_top - 60 - block_h
                    below = face_bottom + 70
                    if above >= 240:
                        top_y = int(above)
                    elif below + block_h <= 1680:
                        top_y = int(below)
            except Exception:
                pass

        if not is_box:
            shade = Image.new("L", (1, H), 0)
            center = top_y + block_h / 2.0
            reach = block_h / 2.0 + 280
            for y in range(H):
                ratio = 1.0 - abs(y - center) / reach
                if ratio > 0:
                    shade.putpixel((0, y), int(165 * min(1.0, ratio * 1.6)))
            shade = shade.resize((W, H))
            dark = Image.new("RGBA", (W, H), (0, 0, 0, 255))
            dark.putalpha(shade)
            canvas = Image.alpha_composite(canvas, dark)

        accent = (254, 44, 85) if is_box and not is_dark else (255, 221, 0)
        text_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        shadow_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(text_layer)
        sdraw = ImageDraw.Draw(shadow_layer)
        space_w = font.getlength(" ")
        for li, line in enumerate(lines):
            line_text = " ".join(tokens[i] for i in line)
            line_w = font.getlength(line_text)
            x = (W - line_w) / 2.0
            y = top_y + li * line_h
            if is_box:
                pad_x, pad_y = 34, 14
                box = (x - pad_x, y - pad_y + descent * 0.25, x + line_w + pad_x, y + line_h + pad_y - descent * 0.35)
                sdraw.rounded_rectangle((box[0], box[1] + 10, box[2], box[3] + 10), radius=26, fill=(0, 0, 0, 110))
                draw.rounded_rectangle(box, radius=26, fill=(14, 14, 14, 228) if is_dark else (255, 255, 255, 255))
            for i in line:
                tok = tokens[i]
                if is_box:
                    fill = accent if i in highlight else ((255, 255, 255) if is_dark else (17, 17, 17))
                    draw.text((x, y), tok, font=font, fill=fill)
                else:
                    fill = accent if i in highlight else (255, 255, 255)
                    sdraw.text((x + 6, y + 12), tok, font=font, fill=(0, 0, 0, 200), stroke_width=12, stroke_fill=(0, 0, 0, 200))
                    draw.text((x, y), tok, font=font, fill=fill, stroke_width=9, stroke_fill=(0, 0, 0))
                x += font.getlength(tok) + space_w
        shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(10))
        canvas = Image.alpha_composite(canvas, shadow_layer)
        canvas = Image.alpha_composite(canvas, text_layer)
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        canvas.convert("RGB").save(output_path, "JPEG", quality=93, optimize=True)

    @classmethod
    def _render_takeaway_card_composition(
        cls,
        base_frame_path: str,
        output_path: str,
        copy_data: Dict[str, Any],
        frame_meta: Dict[str, Any],
        accent_color: str = "#FFE600"
    ) -> None:
        width, height = 1080, 1920
        accent_rgb = parse_color(accent_color, default_rgb=(255, 230, 0))
        canvas = cls._load_speaker_portrait(
            base_frame_path, frame_meta, width, height
        ).convert("RGBA")

        overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        for y in range(600, height):
            alpha = min(170, int((y - 600) * 0.22))
            draw.line([(0, y), (width, y)], fill=(5, 7, 11, alpha))

        badge = cls._clean_copy_field(
            copy_data.get("pill_badge") or "PODCAST CLIP", 2, 20
        )
        badge_font = get_font(FONT_SEGOE_BOLD, 23)
        badge_width = badge_font.getbbox(badge)[2] + 42
        draw.rounded_rectangle(
            [64, 210, 64 + badge_width, 264],
            radius=14,
            fill=(8, 10, 14, 220),
            outline=(*accent_rgb, 255),
            width=2,
        )
        draw.text((84, 222), badge, font=badge_font, fill=(255, 255, 255, 255))

        panel_top = 760
        panel_bottom = 1580
        draw.rounded_rectangle(
            [48, panel_top, width - 48, panel_bottom],
            radius=34,
            fill=(8, 10, 14, 238),
            outline=(*accent_rgb, 210),
            width=2,
        )
        draw.text(
            (82, 808),
            "CLIP SUMMARY",
            font=get_font(FONT_SEGOE_BOLD, 22),
            fill=(*accent_rgb, 255),
        )

        headline = " ".join(
            phrase
            for phrase in (
                copy_data.get("headline_white"),
                copy_data.get("headline_yellow_1"),
            )
            if phrase
        )
        headline_font, headline_lines = cls._fit_wrapped_lines(
            headline or copy_data.get("exact_topic") or "PODCAST HIGHLIGHT",
            max_w=910,
            base_size=66,
            min_size=44,
            max_lines=2,
        )
        line_y = 866
        for index, line in enumerate(headline_lines):
            draw.text(
                (82, line_y),
                line,
                font=headline_font,
                fill=(255, 255, 255, 255) if index == 0 else (*accent_rgb, 255),
                stroke_width=2,
                stroke_fill=(0, 0, 0, 220),
            )
            line_y += 78

        takeaway_label_y = max(1038, line_y + 18)
        draw.text(
            (82, takeaway_label_y),
            "KEY POINTS",
            font=get_font(FONT_SEGOE_BOLD, 20),
            fill=(190, 196, 206, 255),
        )
        takeaway_y = takeaway_label_y + 42
        raw_takeaways = copy_data.get("takeaways")
        takeaways = [
            str(item).strip()
            for item in (raw_takeaways if isinstance(raw_takeaways, list) else [])
            if str(item).strip()
        ][:3]
        if not takeaways:
            takeaways = [str(copy_data.get("exact_topic") or "PODCAST HIGHLIGHT")]

        for index, takeaway in enumerate(takeaways):
            row_y = takeaway_y + index * 108
            draw.rounded_rectangle(
                [76, row_y, width - 76, row_y + 86],
                radius=17,
                fill=(22, 25, 31, 240),
                outline=(58, 62, 70, 240),
                width=1,
            )
            draw.ellipse(
                [98, row_y + 31, 120, row_y + 53],
                fill=(*accent_rgb, 255),
            )
            takeaway_font, _, _ = cls.fit_text_font(
                takeaway,
                max_w=840,
                base_size=36,
                min_size=27,
                font_path=FONT_SEGOE_BOLD,
            )
            draw.text(
                (144, row_y + 23),
                takeaway,
                font=takeaway_font,
                fill=(255, 255, 255, 255),
            )

        canvas = Image.alpha_composite(canvas, overlay)
        canvas.convert("RGB").save(output_path, "JPEG", quality=95)

    @classmethod
    def _render_top_infographic_composition(
        cls,
        base_frame_path: str,
        output_path: str,
        copy_data: Dict[str, Any],
        genre: str,
        frame_meta: Dict[str, Any],
        accent_color: str = "#FFE600",
        style: str = "top_hook_infographic"
    ) -> None:
        """
        Renders the Flagship Top Viral Hook + Procedural Infographic Thumbnail (1080x1920):
        1. Top-mounted massive punchy viral headlines (neon yellow #FFE600 / white Impact font with 3D black outline & shadow).
        2. Real speaker frame in dark moody studio with vignette gradient.
        3. Topic-aware procedural infographic graphic (CGM phone spike, 3D artery plaque, Zone 2 gauge HUD, Fasting plate, etc.).
        4. Curved glowing red callout arrow pointing directly to the focal data spike.
        5. Lower contradiction pill banner (NORMAL ≠ HEALTHY, etc.) positioned above TikTok UI safe zones.
        """
        W, H = 1080, 1920
        accent_rgb = parse_color(accent_color, default_rgb=(255, 230, 0))
        speaker_img = cls._load_speaker_portrait(
            base_frame_path, frame_meta, W, H, face_target_ratio=None
        )

        # Canvas with speaker
        canvas = Image.new("RGBA", (W, H), (0, 0, 0, 255))
        canvas.paste(speaker_img, (0, 0))

        hw = str(copy_data.get("headline_white") or copy_data.get("headline_1") or "THE ONLY").strip().upper()
        hy1 = str(copy_data.get("headline_yellow_1") or copy_data.get("headline_2") or "CARDIO YOU NEED!").strip().upper()
        font_hl, lines = cls._fit_wrapped_lines(f"{hw} {hy1}", max_w=920, base_size=150, min_size=78, max_lines=3)
        font_size = font_hl.size
        line_spacing = int(font_size * 1.06)
        y_top = 135
        block_bottom = y_top + line_spacing * len(lines) + 30

        # Scrim sized to the headline block so text never sits on raw bright footage
        grad_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d_grad = ImageDraw.Draw(grad_layer)
        fade = 240
        for y in range(block_bottom + fade):
            alpha = 205 if y <= block_bottom else int(205 * (1.0 - (y - block_bottom) / fade) ** 1.4)
            d_grad.line([(0, y), (W, y)], fill=(0, 0, 0, alpha))
        # Subtle bottom vignette
        for y in range(1400, H):
            prog = (y - 1400) / float(H - 1400)
            alpha = int(140 * (prog ** 1.2))
            d_grad.line([(0, y), (W, y)], fill=(0, 0, 0, alpha))
        canvas = Image.alpha_composite(canvas, grad_layer)

        # 2. Hero headline: white lead words, accent payoff words, centred and width-safe
        draw_text = ImageDraw.Draw(canvas)
        white_words = len(hw.split())
        accent_fill = (*(accent_rgb if accent_rgb != (255, 255, 255) else YELLOW), 255)
        stroke = max(6, int(font_size * 0.075))
        space_w = font_hl.getlength(" ")
        word_idx = 0
        y_cursor = y_top
        for line in lines:
            words = line.split()
            lw = sum(font_hl.getlength(w) for w in words) + space_w * (len(words) - 1)
            x = (W - lw) / 2
            for word in words:
                col = (255, 255, 255, 255) if word_idx < white_words else accent_fill
                cls._draw_heavy_stroked_text(
                    draw=draw_text,
                    x=int(x),
                    y=y_cursor,
                    text=word,
                    font=font_hl,
                    fill_color=col,
                    stroke_color=(0, 0, 0, 255),
                    stroke_width=stroke,
                    shadow_offset=(stroke - 3, stroke - 3)
                )
                x += font_hl.getlength(word) + space_w
                word_idx += 1
            y_cursor += line_spacing

        # 3. Procedural Infographic Graphic Overlay (Middle Section)
        concept = str(copy_data.get("visual_concept") or "general_studio").strip().lower()
        if concept == "glucose_spike":
            cls._render_cgm_phone_graphic(canvas, px=560, py=680, pw=440, ph=660)
        elif concept == "artery_plaque":
            cls._render_artery_plaque_graphic(canvas, cx=740, cy=940, r=185)
        elif concept == "zone2_cardio":
            cls._render_zone2_gauge_graphic(canvas, cx=740, cy=940, radius=195)
        elif concept == "fasting_plate":
            cls._render_fasting_plate_graphic(canvas, cx=740, cy=940, r=180)
        elif concept == "muscle_loss":
            cls._render_muscle_loss_graphic(canvas, cx=740, cy=940, r=180)
        elif concept == "brain_sleep":
            cls._render_brain_sleep_graphic(canvas, cx=740, cy=940, r=180)
        elif concept == "longevity_strength":
            cls._render_longevity_strength_graphic(canvas, cx=740, cy=940, r=180)
        elif concept == "finance_wealth":
            cls._render_finance_wealth_graphic(canvas, cx=740, cy=940, r=180)
        else:
            cls._render_general_studio_graphic(canvas, cx=740, cy=940)

        # 4. Lower Contradiction Banner (Safe above TikTok UI at Y=1450)
        draw_contra = ImageDraw.Draw(canvas)
        contra_text = str(copy_data.get("contradiction_banner") or "NORMAL ≠ HEALTHY").strip().upper()
        cls._render_contradiction_banner(draw_contra, W, H, contra_text, accent_rgb=accent_rgb, style=style)

        # 5. Optional Authority Tag
        spk_name = str(copy_data.get("speaker_name") or "").strip()
        spk_tag = str(copy_data.get("speaker_tag") or "").strip()
        if spk_name:
            cls._render_authority_nameplate(draw_contra, W, H, spk_name, spk_tag or "AUTHORITY", accent_rgb)

        # Save final JPEG
        final_im = canvas.convert("RGB")
        final_im.save(output_path, "JPEG", quality=95)

