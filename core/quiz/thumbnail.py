import logging
import re
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from PIL import Image, ImageDraw, ImageFilter, ImageOps

from .composer import QuizComposer
from .templates import draw_text, fit_text, make_glow
from .timeline import frame_size, normalize_settings

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You write viral YouTube and TikTok quiz thumbnail text. Short, punchy, curiosity and challenge driven, "
    "in the same language as the quiz. Reply with JSON only."
)


def _clean(value: Any, words: int, chars: int) -> str:
    text = re.sub(r"\s+", " ", re.sub(r"[\"*#_`]", "", str(value or ""))).strip()
    return " ".join(text.split()[:words])[:chars].strip()


def fallback_copy(quiz: Dict[str, Any]) -> Dict[str, str]:
    n = len(quiz.get("questions") or [])
    title = _clean(quiz.get("title"), 6, 40) or "Quiz"
    return {"headline": f"ONLY 1% GET {n}/{n}" if n else "CAN YOU PASS?", "subline": title.upper(), "badge": "QUIZ TIME"}


def _default_llm(prompt: str) -> Any:
    from core.ai_engine import MultiModelAIEngine
    data, _ = MultiModelAIEngine.get_instance().generate_json(prompt, system_prompt=SYSTEM_PROMPT, role="primary", timeout=60.0)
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

    canvas = comp._background(0).convert("RGBA")
    canvas = Image.blend(canvas, Image.new("RGBA", canvas.size, (0, 0, 0, 255)), 0.35)
    tw = int(w * (0.62 if portrait else 0.44))
    small = ImageOps.contain(teaser, (tw, int(h * (0.56 if portrait else 0.78))), Image.LANCZOS)
    b = max(2, int(8 * s))
    mask = Image.new("L", small.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, small.width - 1, small.height - 1), int(28 * s), fill=255)
    small.putalpha(mask)
    card = Image.new("RGBA", (small.width + 2 * b, small.height + 2 * b), (0, 0, 0, 0))
    ImageDraw.Draw(card).rounded_rectangle((0, 0, card.width - 1, card.height - 1), int(28 * s) + b, fill=tpl.accent + (255,))
    card.alpha_composite(small, (b, b))
    card = card.rotate(-4, expand=True, resample=Image.BICUBIC)
    glow = make_glow(card, tpl.accent, int(30 * s))
    cx, cy = (w * 0.5, h * 0.66) if portrait else (w * 0.73, h * 0.5)
    for layer in (glow, card):
        canvas.alpha_composite(layer, (int(cx - layer.width / 2), int(cy - layer.height / 2)))

    shade = Image.new("L", (w, h), 0)
    sd = ImageDraw.Draw(shade)
    if portrait:
        sd.rectangle((0, 0, w, int(h * 0.42)), fill=150)
    else:
        sd.rectangle((0, 0, int(w * 0.54), h), fill=150)
    canvas = Image.composite(Image.new("RGBA", (w, h), (0, 0, 0, 255)), canvas, shade.filter(ImageFilter.GaussianBlur(60 * s)))

    d = ImageDraw.Draw(canvas, "RGBA")
    x0, x1 = (w * 0.06, w * 0.94) if portrait else (w * 0.05, w * 0.52)
    y = h * (0.05 if portrait else 0.1)
    if copy["badge"]:
        bh = 74 * s
        font, _, _ = fit_text(copy["badge"], tpl.display, x1 - x0 - 60 * s, bh, 52 * s, 24 * s)
        bw = min(x1 - x0, font.getlength(copy["badge"]) + 60 * s)
        bx = (w - bw) / 2 if portrait else x0
        d.rounded_rectangle((bx, y, bx + bw, y + bh), bh / 2, fill=tpl.accent + (255,))
        draw_text(d, (bx + 20 * s, y, bx + bw - 20 * s, y + bh), copy["badge"], tpl.display, 52 * s, 24 * s, (10, 10, 10))
        y += bh + 24 * s
    head_h = h * (0.22 if portrait else 0.5)
    align = "center" if portrait else "left"
    used, _ = draw_text(d, (x0, y, x1, y + head_h), copy["headline"], tpl.display, 170 * s, 56 * s, (255, 255, 255),
                        align=align, valign="top", stroke=int(10 * s), stroke_fill=(0, 0, 0), spacing=1.16)
    y += used + 24 * s
    if copy["subline"]:
        draw_text(d, (x0, y, x1, y + 110 * s), copy["subline"], tpl.display, 64 * s, 28 * s, tpl.accent2 + (255,),
                  align=align, valign="top", stroke=int(6 * s), stroke_fill=(0, 0, 0))
    return canvas.convert("RGB")

