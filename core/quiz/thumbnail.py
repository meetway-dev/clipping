import logging
import re
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from PIL import Image, ImageDraw, ImageFilter, ImageOps

from .composer import QuizComposer
from .templates import draw_text, fit_text, make_glow
from core.visual_style import DARK, MUTED, RED, WHITE, YELLOW, legible_fill, readable_ink
from .timeline import frame_size, normalize_settings

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You write viral YouTube and TikTok quiz thumbnail text. Short, punchy, curiosity and challenge driven, "
    "in the same language as the quiz. Reply with JSON only."
)

STYLES: Dict[str, Dict[str, Any]] = {
    "viral_yellow": {"font": "anton", "headline": YELLOW, "subline": WHITE, "stroke": 12, "badge": (WHITE, DARK), "frame": YELLOW,
                     "dim": 0.45, "scrim": 190, "tilt": -4, "mono": False, "band": None, "rule": None, "letterbox": False, "border": None},
    "dark_cinematic": {"font": "anton", "headline": WHITE, "subline": YELLOW, "stroke": 8, "badge": (None, YELLOW), "frame": (40, 40, 40),
                       "dim": 0.62, "scrim": 210, "tilt": 0, "mono": True, "band": None, "rule": YELLOW, "letterbox": True, "border": None},
    "yellow_black": {"font": "anton", "headline": DARK, "subline": YELLOW, "stroke": 0, "badge": (WHITE, DARK), "frame": YELLOW,
                     "dim": 0.55, "scrim": 200, "tilt": 3, "mono": False, "band": YELLOW, "rule": None, "letterbox": False, "border": None},
    "red_alert": {"font": "anton", "headline": YELLOW, "subline": WHITE, "stroke": 12, "badge": (RED, DARK), "frame": RED,
                  "dim": 0.5, "scrim": 200, "tilt": -3, "mono": False, "band": None, "rule": None, "letterbox": False, "border": RED},
    "premium": {"font": "poppins_black", "headline": WHITE, "subline": MUTED, "stroke": 6, "badge": (None, YELLOW), "frame": YELLOW,
                "dim": 0.6, "scrim": 215, "tilt": 0, "mono": True, "band": None, "rule": YELLOW, "letterbox": False, "border": None},
}


def _clean(value: Any, words: int, chars: int) -> str:
    text = re.sub(r"\s+", " ", re.sub(r"[\"*#_`]", "", str(value or ""))).strip()
    return " ".join(text.split()[:words])[:chars].strip()


def fallback_copy(quiz: Dict[str, Any]) -> Dict[str, str]:
    n = len(quiz.get("questions") or [])
    title = _clean(quiz.get("title"), 6, 40) or "Quiz"
    return {"headline": f"ONLY 1% GET {n}/{n}" if n else "CAN YOU PASS?", "subline": title.upper(), "badge": "QUIZ TIME"}


def _default_llm(prompt: str) -> Any:
    from core.ai_engine import MultiModelAIEngine
    data, _ = MultiModelAIEngine.get_instance().generate_json(prompt, system_prompt=SYSTEM_PROMPT, role="primary", task="copywriting", timeout=60.0)
    return data


def ai_copy(quiz: Dict[str, Any], llm: Optional[Callable[[str], Any]] = None) -> Dict[str, str]:
    base = fallback_copy(quiz)
    sample = "\n".join(f"- {q.get('question', '')}" for q in (quiz.get("questions") or [])[:8])
    prompt = (
        f"Quiz title: {quiz.get('title') or ''}\nQuestions ({len(quiz.get('questions') or [])}):\n{sample[:2500]}\n\n"
        'Return {"headline": "max 5 words, a bold challenge", "subline": "max 6 words, names the topic", '
        '"badge": "max 3 words, e.g. HARD MODE"}'
    )
    try:
        data = (llm or _default_llm)(prompt)
    except Exception as exc:
        logger.warning("Quiz thumbnail copy fell back to heuristic: %s", exc)
        return base
    if not isinstance(data, dict):
        return base
    out = {"headline": _clean(data.get("headline"), 6, 48).upper(), "subline": _clean(data.get("subline"), 8, 60).upper(),
           "badge": _clean(data.get("badge"), 3, 20).upper()}
    return {k: v or base[k] for k, v in out.items()}


def render_thumbnail(quiz: Dict[str, Any], settings: Dict[str, Any], assets_dir: Optional[Path] = None,
                     width: Optional[int] = None) -> Image.Image:
    norm = normalize_settings(settings)
    norm["resolution"] = 720 if norm["format"] == "16:9" else 1080
    w, h = frame_size(norm)
    if width:
        k = min(1.0, max(160, width) / w)
        w, h = max(2, int(w * k)), max(2, int(h * k))
    copy = {**fallback_copy(quiz), **{k: v for k, v in norm["thumbnail"].items() if k in ("headline", "subline", "badge") and v}}
    comp = QuizComposer(quiz, norm, assets_dir, None, (w, h))
    tpl, s, portrait = comp.tpl, comp.ctx.s, comp.ctx.portrait
    seg = next((x for x in comp.timeline["segments"] if x["kind"] == "question"), None)
    span = (seg or {}).get("phases", {}).get("countdown") or (seg or {}).get("phases", {}).get("read")
    teaser = comp.render_frame(span[0] + 0.3 if span else 0).convert("RGBA")

    st = STYLES.get(norm["thumbnail"].get("style")) or STYLES["viral_yellow"]
    hero = comp.asset(norm.get("thumbnail_image") or "")
    if hero is not None:
        canvas = ImageOps.fit(hero.convert("RGB"), (w, h), Image.LANCZOS).convert("RGBA")
        if st["mono"]:
            canvas = ImageOps.grayscale(canvas.convert("RGB")).convert("RGBA")
    else:
        canvas = comp._background(0).convert("RGBA")
        if st["mono"]:
            canvas = ImageOps.grayscale(canvas.convert("RGB")).convert("RGBA")
        canvas = Image.blend(canvas, Image.new("RGBA", canvas.size, (0, 0, 0, 255)), st["dim"])
        frame = st["frame"]
        tw = int(w * (0.6 if portrait else 0.42))
        small = ImageOps.contain(teaser, (tw, int(h * (0.52 if portrait else 0.74))), Image.LANCZOS)
        b = max(2, int(8 * s))
        mask = Image.new("L", small.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, small.width - 1, small.height - 1), int(28 * s), fill=255)
        small.putalpha(mask)
        card = Image.new("RGBA", (small.width + 2 * b, small.height + 2 * b), (0, 0, 0, 0))
        ImageDraw.Draw(card).rounded_rectangle((0, 0, card.width - 1, card.height - 1), int(28 * s) + b, fill=frame + (255,))
        card.alpha_composite(small, (b, b))
        if st["tilt"]:
            card = card.rotate(st["tilt"], expand=True, resample=Image.BICUBIC)
        glow = make_glow(card, frame, int(30 * s), 0.8)
        cx, cy = (w * 0.5, h * 0.69) if portrait else (w * 0.74, h * 0.5)
        for layer in (glow, card):
            canvas.alpha_composite(layer, (int(cx - layer.width / 2), int(cy - layer.height / 2)))

    shade = Image.new("L", (w, h), 0)
    sd = ImageDraw.Draw(shade)
    sd.rectangle((0, 0, w, int(h * 0.44)) if portrait else (0, 0, int(w * 0.56), h), fill=st["scrim"])
    canvas = Image.composite(Image.new("RGBA", (w, h), (0, 0, 0, 255)), canvas, shade.filter(ImageFilter.GaussianBlur(50 * s)))

    d = ImageDraw.Draw(canvas, "RGBA")
    x0, x1 = (w * 0.07, w * 0.93) if portrait else (w * 0.055, w * 0.53)
    top = h * (0.05 if portrait else 0.1)
    if st["letterbox"]:
        bar = int(h * 0.055)
        d.rectangle((0, 0, w, bar), fill=(0, 0, 0, 255))
        d.rectangle((0, h - bar, w, h), fill=(0, 0, 0, 255))
        top += bar * (0.6 if portrait else 0.2)
    if st["border"]:
        d.rectangle((0, 0, w - 1, h - 1), outline=st["border"] + (255,), width=max(4, int(14 * s)))
    align = "center" if portrait else "left"
    head_h = h * (0.21 if portrait else 0.44)
    head_bg = st["band"]
    y = top
    badge_h = 72 * s if copy["badge"] else 0
    if copy["badge"]:
        font, _, _ = fit_text(copy["badge"], st["font"], x1 - x0 - 60 * s, badge_h, 50 * s, 22 * s)
        bw = min(x1 - x0, font.getlength(copy["badge"]) + 64 * s)
        bx = (w - bw) / 2 if portrait else x0
        fill, ink = st["badge"]
        if fill is None:
            d.rounded_rectangle((bx, y, bx + bw, y + badge_h), badge_h / 2, outline=ink + (255,), width=max(2, int(4 * s)))
        else:
            d.rounded_rectangle((bx, y, bx + bw, y + badge_h), badge_h / 2, fill=fill + (255,))
            ink = readable_ink(fill)
        draw_text(d, (bx + 22 * s, y, bx + bw - 22 * s, y + badge_h), copy["badge"], st["font"], 50 * s, 22 * s, ink)
        y += badge_h + (40 if head_bg else 22) * s
    if head_bg:
        used, _ = draw_text(ImageDraw.Draw(Image.new("RGBA", (1, 1))), (x0, 0, x1, head_h), copy["headline"], st["font"],
                            170 * s, 56 * s, (0, 0, 0), align=align, valign="top", spacing=1.08)
        d.rectangle((0, y - 16 * s, w if portrait else x1 + 30 * s, y + used + 14 * s), fill=head_bg + (255,))
    head_fill = legible_fill(norm["thumbnail"].get("headline_color"), head_bg or DARK, st["headline"]) if norm["thumbnail"].get("headline_color") else st["headline"]
    stroke = 0 if head_bg else int(st["stroke"] * s)
    if not head_bg:
        draw_text(d, (x0 + 6 * s, y + 9 * s, x1 + 6 * s, y + 9 * s + head_h), copy["headline"], st["font"], 170 * s, 56 * s,
                  (0, 0, 0, 170), align=align, valign="top", stroke=stroke, stroke_fill=(0, 0, 0, 170), spacing=1.08)
    used, _ = draw_text(d, (x0, y, x1, y + head_h), copy["headline"], st["font"], 170 * s, 56 * s, head_fill + (255,),
                        align=align, valign="top", stroke=stroke, stroke_fill=(0, 0, 0), spacing=1.08)
    y += used + (34 if head_bg else 20) * s
    if st["rule"]:
        rw = 120 * s
        rx = (w - rw) / 2 if portrait else x0
        d.rectangle((rx, y, rx + rw, y + max(3, 7 * s)), fill=st["rule"] + (255,))
        y += 26 * s
    if copy["subline"]:
        draw_text(d, (x0, y, x1, y + 110 * s), copy["subline"], st["font"], 62 * s, 26 * s, st["subline"] + (255,),
                  align=align, valign="top", stroke=int(5 * s), stroke_fill=(0, 0, 0))
    return canvas.convert("RGB")

