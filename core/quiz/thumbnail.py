import logging
import math
import re
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from PIL import Image, ImageDraw, ImageFilter, ImageOps

from .composer import QuizComposer
from .templates import FONT_FILES, TEMPLATES, draw_text, fit_text, font_path_for, load_font, make_glow, radial_gradient, supersample
from core.visual_style import DARK, MUTED, RED, WHITE, YELLOW, legible_fill, readable_ink
from .timeline import frame_size, normalize_settings

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You write viral YouTube and TikTok quiz thumbnail text. Short, punchy, curiosity and challenge driven, "
    "in the same language as the quiz. Reply with JSON only."
)

STYLES: Dict[str, Dict[str, Any]] = {
    "viral_yellow": {"font": "anton", "headline": WHITE, "accent": (235, 28, 36), "rays": ((255, 226, 40), (255, 140, 0)), "dark_bg": False,
                     "badge": ((235, 28, 36), WHITE), "sticker": ((235, 28, 36), WHITE), "card": (18, 18, 28), "band": None},
    "dark_cinematic": {"font": "anton", "headline": WHITE, "accent": YELLOW, "rays": ((44, 62, 110), (6, 8, 18)), "dark_bg": True,
                       "badge": (YELLOW, DARK), "sticker": (YELLOW, DARK), "card": (12, 14, 24), "band": None},
    "yellow_black": {"font": "anton", "headline": YELLOW, "accent": WHITE, "rays": ((70, 60, 0), (8, 8, 8)), "dark_bg": True,
                     "badge": (YELLOW, DARK), "sticker": (YELLOW, DARK), "card": (16, 16, 16), "band": None},
    "red_alert": {"font": "anton", "headline": WHITE, "accent": YELLOW, "rays": ((240, 40, 50), (110, 0, 12)), "dark_bg": False,
                  "badge": (YELLOW, DARK), "sticker": (YELLOW, DARK), "card": (24, 8, 12), "band": None},
    "premium": {"font": "poppins_black", "headline": WHITE, "accent": (0, 229, 255), "rays": ((130, 60, 255), (18, 6, 48)), "dark_bg": True,
                "badge": ((0, 229, 255), DARK), "sticker": ((255, 64, 160), WHITE), "card": (16, 10, 36), "band": None},
}
TILE_COLORS = ((235, 28, 36), (30, 110, 245), (255, 176, 0), (22, 170, 80), (150, 60, 230), (255, 100, 30))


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


def _rays(w: int, h: int, inner, outer, cx: float, cy: float, n: int = 18) -> Image.Image:
    bg = radial_gradient(w, h, inner, outer, cx / w, cy / h).convert("RGBA")
    rays = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(rays)
    r = math.hypot(w, h)
    for i in range(n):
        a0, a1 = 2 * math.pi * i / n, 2 * math.pi * (i + 0.5) / n
        d.polygon([(cx, cy), (cx + r * math.cos(a0), cy + r * math.sin(a0)), (cx + r * math.cos(a1), cy + r * math.sin(a1))], fill=34)
    bg.alpha_composite(Image.new("RGBA", (w, h), (255, 255, 255, 0)), (0, 0))
    bg = Image.composite(Image.new("RGBA", (w, h), (255, 255, 255, 255)), bg, rays)
    vig = Image.radial_gradient("L").resize((w, h)).point(lambda v: int(max(0, v - 120) * 1.3))
    return Image.composite(Image.new("RGBA", (w, h), (0, 0, 0, 255)), bg, vig)


def _shadowed(canvas: Image.Image, layer: Image.Image, x: float, y: float, s: float, glow=None):
    if glow is not None:
        g = make_glow(layer, glow, int(26 * s), 0.9)
        canvas.alpha_composite(g, (int(x - (g.width - layer.width) / 2), int(y - (g.height - layer.height) / 2)))
    sh = Image.new("RGBA", layer.size, (0, 0, 0, 0))
    sh.putalpha(layer.getchannel("A").point(lambda v: v * 0.55))
    sh = sh.filter(ImageFilter.GaussianBlur(max(1, 8 * s)))
    canvas.alpha_composite(sh, (int(x + 6 * s), int(y + 12 * s)))
    canvas.alpha_composite(layer, (int(x), int(y)))


def _headline(canvas: Image.Image, box, text: str, st: Dict[str, Any], first, s: float, align: str):
    x0, y0, x1, y1 = box
    font, lines, lh = fit_text(text, st["font"], x1 - x0, y1 - y0, 230 * s, 60 * s, 1.02)
    d = ImageDraw.Draw(canvas)
    stroke = max(2, int(font.size * 0.075))
    y = y0 + (y1 - y0 - len(lines) * lh) / 2
    words = [ln.split(" ") for ln in lines]
    total = sum(len(ws) for ws in words)
    cut = sum(len(ws) for ws in words[:len(lines) // 2]) if len(lines) > 1 else math.ceil(total / 2)
    n, space = 0, font.getlength(" ")
    for line, ws in zip(lines, words):
        x = x0 if align == "left" else x0 + (x1 - x0 - font.getlength(line)) / 2
        for word in ws:
            fill = first if n < cut or total == 1 else st["accent"]
            d.text((x + stroke * 0.9, y + stroke * 1.4), word, font=font, fill=(0, 0, 0, 200), stroke_width=stroke, stroke_fill=(0, 0, 0, 200))
            d.text((x, y), word, font=font, fill=fill + (255,), stroke_width=stroke, stroke_fill=(0, 0, 0, 255))
            x += font.getlength(word) + space
            n += 1
        y += lh


def _pill(text: str, font_key: str, h: float, fill, ink, s: float, tilt: float = 0, play: bool = False) -> Image.Image:
    font = load_font(font_path_for(text, font_key), int(h * 0.62))
    icon = h * 0.62 if play else 0
    w = int(font.getlength(text) + h * 1.1 + icon)
    img = Image.new("RGBA", (w, int(h)), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, w - 1, h - 1), int(h * 0.28), fill=fill + (255,), outline=(255, 255, 255, 255), width=max(2, int(5 * s)))
    if play:
        ix, r = h * 0.55, h * 0.24
        d.ellipse((ix - r * 1.25, h / 2 - r * 1.25, ix + r * 1.25, h / 2 + r * 1.25), fill=(235, 28, 36, 255))
        d.polygon([(ix - r * 0.45, h / 2 - r * 0.6), (ix - r * 0.45, h / 2 + r * 0.6), (ix + r * 0.65, h / 2)], fill=(255, 255, 255, 255))
    d.text(((w + icon) / 2, h / 2), text, font=font, fill=ink, anchor="mm")
    return img.rotate(tilt, expand=True, resample=Image.BICUBIC) if tilt else img


def _question_card(w: int, h: int, text: str, st: Dict[str, Any], s: float, pad: float) -> Image.Image:
    def paint(img, d, W, H, k):
        d.rounded_rectangle((0, 0, W - 1, H - 1), int(30 * s * k), fill=st["card"] + (250,), outline=st["accent"] + (255,), width=max(2, int(6 * s * k)))
        draw_text(d, (pad * k, 22 * s * k, W - pad * k, H - 22 * s * k), text, "poppins_black", 78 * s * k, 24 * s * k, WHITE, spacing=1.12)
    return supersample(w, h, paint)


def _tile(w: int, h: int, letter: str, text: str, color, s: float) -> Image.Image:
    def paint(img, d, W, H, k):
        depth, r = int(10 * s * k), int(26 * s * k)
        d.rounded_rectangle((0, depth, W - 1, H - 1), r, fill=tuple(int(c * 0.55) for c in color) + (255,))
        d.rounded_rectangle((0, 0, W - 1, H - 1 - depth), r, fill=(255, 255, 255, 255), outline=color + (255,), width=max(2, int(6 * s * k)))
        bh = H - depth
        cr = bh * 0.32
        cx = bh * 0.44
        d.ellipse((cx - cr, bh / 2 - cr, cx + cr, bh / 2 + cr), fill=color + (255,))
        d.text((cx, bh / 2), letter, font=load_font(FONT_FILES["poppins_black"], int(cr * 1.15)), fill=(255, 255, 255), anchor="mm")
        tx0, tx1 = cx + cr + 18 * s * k, W - 22 * s * k
        size, longest = bh * 0.4, max(text.split() or [""], key=len)
        while size > 14 * s * k and load_font(font_path_for(text, "poppins_black"), int(size)).getlength(longest) > tx1 - tx0:
            size *= 0.92
        draw_text(d, (tx0, 10 * s * k, tx1, bh - 10 * s * k), text, "poppins_black", size, 14 * s * k, DARK)
    return supersample(w, h, paint)


def _sticker(d_px: int, st: Dict[str, Any], s: float) -> Image.Image:
    fill, ink = st["sticker"]

    def paint(img, d, W, H, k):
        b = max(3, int(9 * s * k))
        d.ellipse((0, 0, W - 1, H - 1), fill=(255, 255, 255, 255))
        d.ellipse((b, b, W - 1 - b, H - 1 - b), fill=fill + (255,))
        d.text((W / 2, H * 0.53), "?", font=load_font(FONT_FILES["poppins_black"], int(H * 0.72)), fill=ink, anchor="mm")
    return supersample(d_px, d_px, paint).rotate(14, expand=True, resample=Image.BICUBIC)


def _teaser(quiz: Dict[str, Any]) -> Dict[str, Any]:
    qs = quiz.get("questions") or []
    for q in qs:
        opts = q.get("options") or []
        if q.get("question") and 2 <= len(opts) <= 6 and q.get("type") != "open" and not q.get("grid"):
            return {"question": q["question"], "options": opts[:4]}
    return {"question": (qs[0].get("question") if qs else "") or "", "options": []}


def _answers(canvas: Image.Image, box, options, s: float):
    x0, y0, x1, y1 = box
    n = len(options)
    cols = 1 if n == 3 else 2
    rows = math.ceil(n / cols)
    gap = 26 * s
    tw = (x1 - x0 - gap * (cols - 1)) / cols
    th = min(230 * s, (y1 - y0 - gap * (rows - 1)) / rows)
    top = y0 + (y1 - y0 - (rows * th + (rows - 1) * gap)) / 2
    for i, o in enumerate(options):
        r, c = divmod(i, cols)
        tile = _tile(int(tw), int(th), str(o.get("id") or "ABCDEF"[i]), str(o.get("text") or ""), TILE_COLORS[i % len(TILE_COLORS)], s)
        _shadowed(canvas, tile, x0 + c * (tw + gap), top + r * (th + gap), s)


def render_thumbnail(quiz: Dict[str, Any], settings: Dict[str, Any], assets_dir: Optional[Path] = None,
                     width: Optional[int] = None) -> Image.Image:
    norm = normalize_settings(settings)
    norm["resolution"] = 720 if norm["format"] == "16:9" else 1080
    w, h = frame_size(norm)
    if width:
        k = min(1.0, max(160, width) / w)
        w, h = max(2, int(w * k)), max(2, int(h * k))
    copy = {**fallback_copy(quiz), **{k: v for k, v in norm["thumbnail"].items() if k in ("headline", "subline", "badge") and v}}
    st = STYLES.get(norm["thumbnail"].get("style")) or STYLES["viral_yellow"]
    s = min(w, h) / 1080
    tall, wide = h >= w * 1.15, w > h * 1.2
    first = legible_fill(norm["thumbnail"].get("headline_color"), DARK, st["headline"]) if norm["thumbnail"].get("headline_color") else st["headline"]
    teaser = _teaser(quiz)
    hero = QuizComposer(quiz, norm, assets_dir, None, (w, h)).asset(norm.get("thumbnail_image") or "")

    if tall:
        L = {"badge": (0.5, 0.045), "head": (0.06, 0.08, 0.94, 0.26), "sub": (0.06, 0.29, 0.94, 0.327), "card": (0.06, 0.36, 0.94, 0.5),
             "tiles": (0.06, 0.54, 0.94, 0.87), "sticker": (0.89, 0.352), "brand": (0.5, 0.925), "burst": (0.5, 0.62)}
    elif wide:
        L = {"badge": (0.045, 0.1), "head": (0.04, 0.19, 0.49, 0.66), "sub": (0.04, 0.68, 0.49, 0.77), "card": (0.52, 0.1, 0.96, 0.38),
             "tiles": (0.52, 0.44, 0.96, 0.93), "sticker": (0.945, 0.1), "brand": (0.045, 0.87), "burst": (0.74, 0.55)}
    else:
        L = {"badge": (0.5, 0.06), "head": (0.06, 0.11, 0.94, 0.33), "sub": None, "card": (0.06, 0.4, 0.94, 0.55),
             "tiles": (0.06, 0.59, 0.94, 0.89), "sticker": (0.915, 0.395), "brand": (0.5, 0.945), "burst": (0.5, 0.6)}
    px = lambda b: (b[0] * w, b[1] * h, b[2] * w, b[3] * h)

    bx, by = L["burst"]
    canvas = _rays(w, h, st["rays"][0], st["rays"][1], bx * w, by * h)
    if hero is not None:
        photo = ImageOps.fit(hero.convert("RGB"), (w, h), Image.LANCZOS).convert("RGBA")
        canvas = Image.blend(photo, Image.new("RGBA", (w, h), (0, 0, 0, 255)), 0.35)

    cx0, cy0, cx1, cy1 = px(L["card"])
    hero_q = not teaser["options"]
    size = int(min(w, h) * (0.5 if hero_q else 0.22 if tall else 0.2 if wide else 0.16))
    sticker = _sticker(size, st, s)
    if hero_q:
        tx0, ty0, tx1, ty1 = px(L["tiles"])
        L["sticker"] = ((tx0 + tx1) / 2 / w, (ty0 + ty1) / 2 / h)
    if teaser["question"]:
        pad = 40 * s if hero_q else max(40 * s, size * (0.7 if tall or wide else 0.8))
        card = _question_card(int(cx1 - cx0), int(cy1 - cy0), teaser["question"], st, s, pad)
        _shadowed(canvas, card, cx0, cy0, s, glow=st["accent"])
    if teaser["options"]:
        _answers(canvas, px(L["tiles"]), teaser["options"], s)
    sx, sy = L["sticker"]
    _shadowed(canvas, sticker, sx * w - sticker.width / 2, sy * h - sticker.height / 2, s, glow=st["sticker"][0])

    align = "left" if wide else "center"
    if copy["badge"]:
        fill, ink = st["badge"]
        pill = _pill(copy["badge"], st["font"], (70 if wide else 86) * s, fill, readable_ink(fill) if ink is None else ink, s, tilt=-5)
        x = L["badge"][0] * w if wide else L["badge"][0] * w - pill.width / 2
        _shadowed(canvas, pill, x, L["badge"][1] * h - pill.height / 2 + (pill.height / 2 if wide else 0), s)
    _headline(canvas, px(L["head"]), copy["headline"], st, first, s, align)
    if copy["subline"] and L["sub"]:
        draw_text(ImageDraw.Draw(canvas), px(L["sub"]), copy["subline"], st["font"], 74 * s, 28 * s, WHITE, align=align,
                  stroke=max(2, int(6 * s)), stroke_fill=(0, 0, 0))
    name = (norm.get("channel_name") or "").strip()
    if name and norm.get("template") in TEMPLATES:
        pill = _pill(name, "poppins_black", (56 if wide else 64) * s, (0, 0, 0), WHITE, s, play=True)
        x = L["brand"][0] * w if wide else L["brand"][0] * w - pill.width / 2
        _shadowed(canvas, pill, x, L["brand"][1] * h - pill.height / 2, s)
    return canvas.convert("RGB")
