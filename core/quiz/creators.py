import colorsys
import copy
import json
import math
import os
import random
import re
import threading
import time
import uuid
from typing import Any, Callable, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageOps

from core.config import QUIZ_ART_DIR, QUIZ_DIR
from .templates import (
    COUNTDOWN_STYLES, FONT_FILES, FUN_COUNTDOWNS, GREEN, GREEN_DEEP, Template, draw_check, draw_text, load_font, particles,
    radial_gradient, supersample, vertical_gradient,
)
from .timeline import TIMING_LIMITS

STORE_PATH = QUIZ_DIR / "creators.json"
STORE_LOCK = threading.Lock()
MAX_CREATORS = 50
MAX_TEMPLATES = 40
HEX = re.compile(r"#[0-9A-Fa-f]{6}")
ART_RE = re.compile(r"^[0-9a-f]{32}\.png$")
ART_SIZE = (1440, 1440)
_ART_CACHE: Dict[Tuple[str, int, int], Image.Image] = {}

FONTS = tuple(FONT_FILES)
COUNTDOWNS = tuple(c for c in COUNTDOWN_STYLES if c != "template" and c not in FUN_COUNTDOWNS)
ENTRANCES = ("slide", "pop", "fade", "wipe")
HEADERS = ("pill", "text")
BG_STYLES = ("solid", "vertical", "radial", "diagonal")
PATTERNS = ("none", "dots", "grid", "stripes", "rings", "waves")
PARTICLES = ("none", "dots", "bubbles", "stars", "confetti", "lines")
CARD_SHAPES = ("pill", "rounded", "square", "slant", "ticket")
LABEL_STYLES = ("circle", "square", "plain")
PANEL_SHAPES = ("rounded", "square", "pill", "none")
CHOICES = {"fonts": FONTS, "countdowns": COUNTDOWNS, "entrances": ENTRANCES, "headers": HEADERS, "bg_styles": BG_STYLES, "patterns": PATTERNS,
           "particles": PARTICLES, "card_shapes": CARD_SHAPES, "label_styles": LABEL_STYLES, "panel_shapes": PANEL_SHAPES}

DEFAULT_SPEC: Dict[str, Any] = {
    "label": "Custom template",
    "description": "",
    "display_font": "archivo",
    "text_font": "poppins_xb",
    "countdown": "ring",
    "header_style": "pill",
    "card_entrance": "pop",
    "background": {"style": "vertical", "color1": "#1E1B4B", "color2": "#0F172A", "pattern": "dots", "pattern_color": "#FFFFFF", "pattern_opacity": 12},
    "motion": {"particles": "bubbles", "count": 18, "speed": 1.0},
    "colors": {"text": "#FFFFFF", "muted": "#C7D2FE", "accent": "#F97316", "accent2": "#22D3EE",
               "options": ["#312E81", "#1E3A8A", "#3730A3", "#1E40AF", "#4338CA", "#1D4ED8"]},
    "card": {"shape": "rounded", "fill_opacity": 92, "outline_width": 4, "shadow": True, "label_style": "circle"},
    "panel": {"shape": "rounded", "fill": "#FFFFFF", "opacity": 14, "outline": "#FFFFFF", "outline_width": 3, "text_size": 82},
    "timing": {},
    "art": {"background": "", "prompt": "", "strength": 50},
}
SPEC_DOC = """{
 "label": str (max 40), "description": str (max 120),
 "display_font": one of FONTS, "text_font": one of FONTS,
 "countdown": one of COUNTDOWNS, "header_style": "pill"|"text", "card_entrance": one of ENTRANCES,
 "background": {"style": one of BG_STYLES, "color1": "#RRGGBB", "color2": "#RRGGBB", "pattern": one of PATTERNS, "pattern_color": "#RRGGBB", "pattern_opacity": 0-60},
 "motion": {"particles": one of PARTICLES, "count": 0-60, "speed": 0.1-3},
 "colors": {"text": "#RRGGBB", "muted": "#RRGGBB", "accent": "#RRGGBB", "accent2": "#RRGGBB", "options": ["#RRGGBB" x 2-6]},
 "card": {"shape": one of CARD_SHAPES, "fill_opacity": 30-100, "outline_width": 0-12, "shadow": bool, "label_style": one of LABEL_STYLES},
 "panel": {"shape": one of PANEL_SHAPES, "fill": "#RRGGBB", "opacity": 0-100, "outline": "#RRGGBB", "outline_width": 0-12, "text_size": 50-110},
 "timing": {optional seconds: "countdown" 3-30, "read" 0-15, "reveal" 1-10, "explanation" 2-15, "entrance" 0.3-3, "transition" 0.3-2, "intro" 0-15, "outro" 0-20}
}""".replace("one of FONTS", "|".join(FONTS)).replace("one of COUNTDOWNS", "|".join(COUNTDOWNS)).replace(
    "one of ENTRANCES", "|".join(ENTRANCES)).replace("one of BG_STYLES", "|".join(BG_STYLES)).replace(
    "one of PATTERNS", "|".join(PATTERNS)).replace("one of PARTICLES", "|".join(PARTICLES)).replace(
    "one of CARD_SHAPES", "|".join(CARD_SHAPES)).replace("one of LABEL_STYLES", "|".join(LABEL_STYLES)).replace(
    "one of PANEL_SHAPES", "|".join(PANEL_SHAPES))


# ============================================================ Validation

def _hex(v: Any, default: str) -> str:
    v = str(v or "").strip()
    if re.fullmatch(r"#[0-9A-Fa-f]{3}", v):
        v = "#" + "".join(c * 2 for c in v[1:])
    return v.upper() if HEX.fullmatch(v) else default


def _pick(v: Any, allowed, default):
    v = str(v or "").strip().lower()
    return v if v in allowed else default


def _num(v: Any, default: float, lo: float, hi: float) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return default
    return default if not math.isfinite(f) else min(hi, max(lo, f))


def _text(v: Any, default: str, n: int) -> str:
    v = re.sub(r"[\x00-\x1f<>]", "", str(v if v is not None else default)).strip()
    return v[:n] or default


def validate_spec(raw: Any) -> Dict[str, Any]:
    raw = raw if isinstance(raw, dict) else {}
    d = DEFAULT_SPEC
    sub = lambda k: raw.get(k) if isinstance(raw.get(k), dict) else {}
    bg, mo, co, ca, pa, art = sub("background"), sub("motion"), sub("colors"), sub("card"), sub("panel"), sub("art")
    art_bg = str(art.get("background") or "")
    opts = co.get("options") if isinstance(co.get("options"), list) else []
    opts = [_hex(c, "") for c in opts[:6]]
    opts = [c for c in opts if c] or list(d["colors"]["options"])
    if len(opts) < 2:
        opts = opts * 2
    timing = {}
    for k, v in (sub("timing")).items():
        if k in TIMING_LIMITS:
            timing[k] = round(_num(v, TIMING_LIMITS[k][0], *TIMING_LIMITS[k]), 2)
    return {
        "label": _text(raw.get("label"), d["label"], 40),
        "description": _text(raw.get("description"), "", 120),
        "display_font": _pick(raw.get("display_font"), FONTS, d["display_font"]),
        "text_font": _pick(raw.get("text_font"), FONTS, d["text_font"]),
        "countdown": _pick(raw.get("countdown"), COUNTDOWNS, d["countdown"]),
        "header_style": _pick(raw.get("header_style"), HEADERS, d["header_style"]),
        "card_entrance": _pick(raw.get("card_entrance"), ENTRANCES, d["card_entrance"]),
        "background": {
            "style": _pick(bg.get("style"), BG_STYLES, d["background"]["style"]),
            "color1": _hex(bg.get("color1"), d["background"]["color1"]),
            "color2": _hex(bg.get("color2"), d["background"]["color2"]),
            "pattern": _pick(bg.get("pattern"), PATTERNS, d["background"]["pattern"]),
            "pattern_color": _hex(bg.get("pattern_color"), d["background"]["pattern_color"]),
            "pattern_opacity": int(_num(bg.get("pattern_opacity"), d["background"]["pattern_opacity"], 0, 60)),
        },
        "motion": {
            "particles": _pick(mo.get("particles"), PARTICLES, d["motion"]["particles"]),
            "count": int(_num(mo.get("count"), d["motion"]["count"], 0, 60)),
            "speed": round(_num(mo.get("speed"), d["motion"]["speed"], 0.1, 3.0), 2),
        },
        "colors": {k: _hex(co.get(k), d["colors"][k]) for k in ("text", "muted", "accent", "accent2")} | {"options": opts},
        "card": {
            "shape": _pick(ca.get("shape"), CARD_SHAPES, d["card"]["shape"]),
            "fill_opacity": int(_num(ca.get("fill_opacity"), d["card"]["fill_opacity"], 30, 100)),
            "outline_width": int(_num(ca.get("outline_width"), d["card"]["outline_width"], 0, 12)),
            "shadow": bool(ca.get("shadow", d["card"]["shadow"])),
            "label_style": _pick(ca.get("label_style"), LABEL_STYLES, d["card"]["label_style"]),
        },
        "panel": {
            "shape": _pick(pa.get("shape"), PANEL_SHAPES, d["panel"]["shape"]),
            "fill": _hex(pa.get("fill"), d["panel"]["fill"]),
            "opacity": int(_num(pa.get("opacity"), d["panel"]["opacity"], 0, 100)),
            "outline": _hex(pa.get("outline"), d["panel"]["outline"]),
            "outline_width": int(_num(pa.get("outline_width"), d["panel"]["outline_width"], 0, 12)),
            "text_size": int(_num(pa.get("text_size"), d["panel"]["text_size"], 50, 110)),
        },
        "timing": timing,
        "art": {
            "background": art_bg if ART_RE.match(art_bg) else "",
            "prompt": _text(art.get("prompt"), "", 400),
            "strength": int(_num(art.get("strength"), d["art"]["strength"], 15, 90)),
        },
    }


def merge_spec(base: Dict[str, Any], patch: Any) -> Dict[str, Any]:
    out = copy.deepcopy(base)
    if isinstance(patch, dict):
        for k, v in patch.items():
            if isinstance(v, dict) and isinstance(out.get(k), dict):
                out[k] = {**out[k], **v}
            else:
                out[k] = v
    return validate_spec(out)


# ============================================================ Colour helpers

def rgb(h: str) -> Tuple[int, int, int]:
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def to_hex(c) -> str:
    return "#%02X%02X%02X" % tuple(max(0, min(255, int(round(x)))) for x in c[:3])


def luminance(c) -> float:
    def ch(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = c[:3]
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def ink_for(c) -> Tuple[int, int, int]:
    return (17, 17, 24) if luminance(c) > 0.42 else (255, 255, 255)


def hue_of(h: str) -> float:
    r, g, b = (x / 255 for x in rgb(h))
    return colorsys.rgb_to_hls(r, g, b)[0] * 360


def hue_gap(a: float, b: float) -> float:
    d = abs(a - b) % 360
    return min(d, 360 - d)


def rotate_hex(h: str, deg: float) -> str:
    r, g, b = (x / 255 for x in rgb(h))
    hh, l, s = colorsys.rgb_to_hls(r, g, b)
    return to_hex(tuple(x * 255 for x in colorsys.hls_to_rgb((hh + deg / 360) % 1.0, l, s)))


def _hsl(h: float, s: float, l: float) -> str:
    return to_hex(tuple(x * 255 for x in colorsys.hls_to_rgb((h % 360) / 360, l, s)))


def separate(spec: Dict[str, Any], taken: List[str], min_gap: float = 40.0) -> Dict[str, Any]:
    """Rotate every colour so this template's accent hue stays clear of other creators' accents."""
    hues = [hue_of(h) for h in taken if HEX.fullmatch(str(h))]
    if not hues:
        return spec
    acc = hue_of(spec["colors"]["accent"])
    if min(hue_gap(acc, h) for h in hues) >= min_gap:
        return spec
    best = max(range(0, 360, 10), key=lambda t: min(hue_gap(t, h) for h in hues))
    deg = best - acc
    out = copy.deepcopy(spec)
    for k in ("text", "muted", "accent", "accent2"):
        out["colors"][k] = rotate_hex(out["colors"][k], deg)
    out["colors"]["options"] = [rotate_hex(c, deg) for c in out["colors"]["options"]]
    for k in ("color1", "color2", "pattern_color"):
        out["background"][k] = rotate_hex(out["background"][k], deg)
    for k in ("fill", "outline"):
        out["panel"][k] = rotate_hex(out["panel"][k], deg)
    return out


# ============================================================ Heuristic generator

ADJ = ["Bright", "Bold", "Quiet", "Electric", "Velvet", "Sunny", "Midnight", "Paper", "Crisp", "Glow", "Mellow", "Prism"]
NOUN = ["Wave", "Arena", "Studio", "Stack", "Signal", "Garden", "Orbit", "Board", "Pulse", "Atlas", "Loop", "Spark"]


def heuristic_spec(seed: Any, taken: List[str], brief: str = "") -> Dict[str, Any]:
    rnd = random.Random(str(seed))
    hues = [hue_of(h) for h in taken if HEX.fullmatch(str(h))]
    cands = [rnd.uniform(0, 360) for _ in range(24)]
    hue = max(cands, key=lambda h: min([hue_gap(h, x) for x in hues] or [180]) + rnd.random() * 5)
    dark = rnd.random() < 0.6
    scheme = rnd.choice((150, 180, 210, 30, 120))
    if dark:
        bg1, bg2 = _hsl(hue + 200, 0.45, 0.16), _hsl(hue + 230, 0.5, 0.07)
        text, muted, panel_fill = "#FFFFFF", _hsl(hue, 0.4, 0.8), "#FFFFFF"
        opts = [_hsl(hue + 200 + i * 14, 0.45, 0.24 + 0.03 * (i % 2)) for i in range(6)]
    else:
        bg1, bg2 = _hsl(hue + 30, 0.7, 0.92), _hsl(hue + 60, 0.6, 0.82)
        text, muted, panel_fill = _hsl(hue + 200, 0.5, 0.15), _hsl(hue + 200, 0.25, 0.38), "#FFFFFF"
        opts = [_hsl(hue + i * 55, 0.75, 0.82) for i in range(6)]
    spec = {
        "label": f"{rnd.choice(ADJ)} {rnd.choice(NOUN)}",
        "description": (brief or f"{'Dark' if dark else 'Light'} {rnd.choice(('bold', 'clean', 'playful'))} look")[:120],
        "display_font": rnd.choice(("anton", "archivo", "poppins_black", "georgia_b", "segoe_b", "comic_b")),
        "text_font": rnd.choice(("poppins_xb", "segoe_b", "segoe_sb", "archivo")),
        "countdown": rnd.choice(COUNTDOWNS),
        "header_style": rnd.choice(HEADERS),
        "card_entrance": rnd.choice(ENTRANCES),
        "background": {"style": rnd.choice(BG_STYLES[1:]), "color1": bg1, "color2": bg2, "pattern": rnd.choice(PATTERNS),
                       "pattern_color": "#FFFFFF" if dark else text, "pattern_opacity": rnd.randint(6, 18)},
        "motion": {"particles": rnd.choice(PARTICLES), "count": rnd.randint(8, 30), "speed": round(rnd.uniform(0.5, 1.6), 2)},
        "colors": {"text": text, "muted": muted, "accent": _hsl(hue, 0.85, 0.55), "accent2": _hsl(hue + scheme, 0.8, 0.6), "options": opts},
        "card": {"shape": rnd.choice(CARD_SHAPES), "fill_opacity": rnd.randint(80, 100), "outline_width": rnd.choice((0, 2, 4, 6)),
                 "shadow": rnd.random() < 0.6, "label_style": rnd.choice(LABEL_STYLES)},
        "panel": {"shape": rnd.choice(PANEL_SHAPES), "fill": panel_fill, "opacity": rnd.choice((12, 18, 85, 92)) if not dark else rnd.choice((10, 16, 22)),
                  "outline": _hsl(hue, 0.85, 0.55), "outline_width": rnd.choice((0, 3, 5)), "text_size": rnd.randint(72, 90)},
    }
    return validate_spec(spec)


COLOR_WORDS = {
    "red": "#EF4444", "orange": "#F97316", "yellow": "#FACC15", "gold": "#EAB308", "green": "#22C55E", "lime": "#84CC16",
    "teal": "#14B8A6", "cyan": "#06B6D4", "blue": "#3B82F6", "navy": "#1E3A8A", "indigo": "#6366F1", "purple": "#A855F7",
    "violet": "#8B5CF6", "pink": "#EC4899", "magenta": "#D946EF", "brown": "#92400E", "black": "#0A0A0A", "white": "#FFFFFF",
    "gray": "#6B7280", "grey": "#6B7280", "cream": "#FEF3C7", "mint": "#A7F3D0", "coral": "#FB7185",
}
FONT_WORDS = {"serif": "georgia_b", "georgia": "georgia_b", "handwritten": "segoe_print", "handwriting": "segoe_print",
              "comic": "comic_b", "mono": "consolas_b", "code": "consolas_b", "condensed": "anton", "tall": "anton",
              "rounded": "poppins_black", "clean": "segoe_b", "heavy": "archivo", "marker": "inkfree"}


def heuristic_edit(spec: Dict[str, Any], message: str) -> Tuple[Dict[str, Any], str]:
    msg = message.lower()
    s = copy.deepcopy(spec)
    done: List[str] = []
    for word, hexv in COLOR_WORDS.items():
        if not re.search(rf"\b{word}\b", msg):
            continue
        if re.search(r"background|bg|backdrop", msg):
            s["background"]["color1"], s["background"]["color2"] = hexv, to_hex(tuple(c * 0.55 for c in rgb(hexv)))
            done.append(f"background → {word}")
        elif re.search(r"card|option|answer", msg):
            s["colors"]["options"] = [hexv] * len(s["colors"]["options"])
            done.append(f"cards → {word}")
        elif re.search(r"text|font colou?r|words", msg):
            s["colors"]["text"] = hexv
            done.append(f"text → {word}")
        else:
            s["colors"]["accent"] = hexv
            done.append(f"accent → {word}")
        break
    for word, font in FONT_WORDS.items():
        if re.search(rf"\b{word}\b", msg):
            s["display_font"] = font
            done.append(f"title font → {font}")
            break
    for c in COUNTDOWNS:
        if re.search(rf"\b{c}\b", msg) and ("timer" in msg or "countdown" in msg):
            s["countdown"], _ = c, done.append(f"countdown → {c}")
    for c in CARD_SHAPES:
        if re.search(rf"\b{c}\b", msg) and ("card" in msg or "shape" in msg):
            s["card"]["shape"], _ = c, done.append(f"card shape → {c}")
    for p in PARTICLES[1:]:
        if re.search(rf"\b{p}\b", msg):
            s["motion"]["particles"], _ = p, done.append(f"particles → {p}")
    if re.search(r"no (particles|animation|motion)", msg):
        s["motion"]["particles"] = "none"
        done.append("particles off")
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:s|sec|second)", msg)
    if m and re.search(r"countdown|timer", msg):
        s["timing"]["countdown"] = float(m.group(1))
        done.append(f"countdown {m.group(1)}s")
    if re.search(r"bigger|larger", msg) and "text" in msg:
        s["panel"]["text_size"] += 10
        done.append("bigger question text")
    if re.search(r"smaller", msg) and "text" in msg:
        s["panel"]["text_size"] -= 10
        done.append("smaller question text")
    if re.search(r"\b(faster|quicker)\b", msg):
        s["motion"]["speed"] *= 1.5
        done.append("faster motion")
    if re.search(r"\b(slower|calmer)\b", msg):
        s["motion"]["speed"] /= 1.5
        done.append("slower motion")
    out = validate_spec(s)
    if not done:
        return out, "The AI model is offline and I couldn't match that request. Try e.g. \"blue background\", \"serif font\", \"pill cards\", \"bar timer\", \"countdown 8s\"."
    return out, "AI offline, applied simple edits: " + ", ".join(done) + "."


# ============================================================ AI

SYSTEM = ("You are a senior motion designer who builds ORIGINAL quiz-video templates as JSON for vertical and landscape videos. "
          "Never imitate a real TV show, YouTube/TikTok channel, brand, logo or trademarked look, and never use their names. "
          "Design rules: a clear mood that matches the brief; a coherent palette (one dominant background, one accent, one support "
          "accent); text at least 4.5:1 contrast against the background and the answer cards; answer card colours distinct from each "
          "other yet in one family; a readable display font for questions; motion that supports, never distracts. "
          "Use only the exact option names and value ranges in the schema. Reply with ONE JSON object only, no prose.")


def _engine():
    from core.ai_engine import MultiModelAIEngine
    return MultiModelAIEngine.get_instance()


def _ask_json(prompt: str, check: Callable[[Any], Any], tries: int = 2) -> Any:
    err = ""
    for _ in range(tries):
        ask = prompt + (f"\n\nYour previous reply was rejected: {err}. Fix it and reply with valid JSON only." if err else "")
        try:
            data, _ = _engine().generate_json(ask, system_prompt=SYSTEM, role="primary", task="quiz", timeout=180.0)
            return check(data)
        except Exception as exc:
            err = str(exc)[:200] or type(exc).__name__
    raise ValueError(err)


def ai_generate(creator: str, taken: List[str], brief: str = "", seed: Any = None) -> Tuple[Dict[str, Any], str]:
    seed = seed if seed is not None else uuid.uuid4().hex
    prompt = (f"Create a brand-new quiz template for the creator \"{creator}\".\n"
              f"Brief: {brief or 'surprise me with a distinctive original look'}\n"
              f"Its accent hue must be clearly different from these accents used by other creators: {', '.join(taken) or 'none'}.\n"
              f"Variety seed: {seed}\nSchema:\n{SPEC_DOC}\n"
              "Fill EVERY field of the schema except timing (leave timing empty). Give it a short catchy label and a one-line "
              "description of the look. Return the full JSON object.")

    def check(data: Any) -> Dict[str, Any]:
        if not isinstance(data, dict):
            raise ValueError("reply is not a JSON object")
        missing = [k for k in ("label", "display_font", "background", "colors", "card", "panel") if k not in data]
        if missing:
            raise ValueError("missing fields: " + ", ".join(missing))
        return data
    try:
        data = _ask_json(prompt, check)
        return separate(validate_spec({**data, "art": {}, "timing": {}}), taken), "ai"
    except Exception:
        return separate(heuristic_spec(seed, taken, brief), taken), "heuristic"


def ai_edit(spec: Dict[str, Any], message: str, history: Optional[List[Dict[str, Any]]] = None,
            taken: Optional[List[str]] = None) -> Tuple[Dict[str, Any], str, str]:
    spec = validate_spec(spec)
    message = str(message or "").strip()[:1000]
    convo = "\n".join(f"{h.get('role', 'user')}: {str(h.get('text', ''))[:300]}" for h in (history or [])[-6:] if isinstance(h, dict))
    cur = {k: v for k, v in spec.items() if k != "art"}
    prompt = (f"Current template JSON:\n{json.dumps(cur)}\n\nSchema:\n{SPEC_DOC}\n\nRecent chat:\n{convo or '(none)'}\n\n"
              f"User request: {message}\n\n"
              "Apply the request fully. Change what it asks, plus any closely tied field needed to keep the result readable and "
              "coherent (for example, when the background turns light, make the text dark). Leave everything else as it is. "
              "Vague requests like 'more premium' or 'more fun' mean a confident redesign of colours, fonts, cards and motion. "
              "Return {\"reply\": \"one or two short sentences naming what you changed\", "
              "\"changes\": {only the changed fields, nested like the template}}.")

    def check(data: Any) -> Dict[str, Any]:
        if not isinstance(data, dict):
            raise ValueError("reply is not a JSON object")
        patch = data.get("changes") if isinstance(data.get("changes"), dict) else data.get("template")
        if not isinstance(patch, dict) or not patch:
            raise ValueError("no \"changes\" object")
        return {"reply": data.get("reply"), "patch": patch}
    try:
        data = _ask_json(prompt, check)
        tpl = data["patch"]
        reply = _text(data.get("reply"), "Updated the template.", 300)
        out = separate(merge_spec(spec, tpl), taken or [])
        out["art"] = spec["art"]
        return out, reply, "ai"
    except Exception:
        out, reply = heuristic_edit(spec, message)
        return separate(out, taken or []), reply, "heuristic"


ART_SYSTEM = ("You are the art director of an original quiz-video channel. You write one prompt for a photorealistic "
              "text-to-image model that paints the background behind a quiz template. Reply with JSON only.")


def art_prompt(spec: Dict[str, Any], brief: str = "", llm: Optional[Callable[[str], Any]] = None) -> Tuple[str, str]:
    from .visuals import clean_prompt
    sp = validate_spec(spec)
    co, bg = sp["colors"], sp["background"]
    fallback = (f"Atmospheric abstract backdrop for a quiz video called {sp['label']}. {sp['description']} "
                f"Smooth soft-focus shapes and gentle light, a calm empty center, cinematic depth, matching the colours "
                f"{bg['color1']}, {bg['color2']} and {co['accent']}.")
    if brief:
        fallback = f"{brief}. Soft focus, calm empty center, cinematic depth."
    ask = (f"Template: {json.dumps({k: sp[k] for k in ('label', 'description', 'background', 'colors')})}\n"
           f"Creator brief: {brief or 'none'}\n"
           + ("Turn the creator brief into the background image prompt: keep its subject and mood, and blend in this template's colours. "
              if brief else "Write a background image prompt that fits this template's mood and colours. ")
           + "Rules: a soft, uncluttered scene or "
           "abstract texture, calm empty center where the question cards go, no people, no animals, nothing that suggests a "
           "specific quiz topic, describe colours in words. 30-60 words. Return {\"prompt\": \"...\"}.")
    try:
        if llm is None:
            data, _ = _engine().generate_json(ask, system_prompt=ART_SYSTEM, role="primary", task="quiz", timeout=180.0)
        else:
            data = llm(ask)
        prompt = clean_prompt((data or {}).get("prompt") if isinstance(data, dict) else "")
        if prompt:
            return prompt, "ai"
    except Exception:
        pass
    return clean_prompt(fallback) or "Soft abstract gradient backdrop with gentle light and a calm empty center.", "fallback"


def generate_art(spec: Dict[str, Any], brief: str = "", studio=None, llm=None, release_llm=None,
                 cancelled=None, progress=None) -> Dict[str, Any]:
    if studio is None:
        from core.image_studio import ImageStudio
        studio = ImageStudio.get()
    step = progress or (lambda stage: None)
    step("AI writing the art prompt")
    prompt, source = art_prompt(spec, brief, llm)
    if release_llm:
        try:
            release_llm()
        except Exception:
            pass
    try:
        step("AI painting the template background")
        img, model = studio.generate("background", prompt, ART_SIZE, cancelled=cancelled)
        QUIZ_ART_DIR.mkdir(parents=True, exist_ok=True)
        name = f"{uuid.uuid4().hex}.png"
        img.convert("RGB").save(QUIZ_ART_DIR / name)
    finally:
        studio.free()
    return {"background": name, "prompt": prompt, "model": model, "planner": source}


# ============================================================ Store

def _load() -> Dict[str, Any]:
    try:
        data = json.loads(STORE_PATH.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("creators"), list):
            return data
    except (OSError, ValueError):
        pass
    return {"creators": []}


def _save(data: Dict[str, Any]):
    STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = STORE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, STORE_PATH)


def _find(data, cid: str) -> Dict[str, Any]:
    c = next((c for c in data["creators"] if c.get("id") == cid), None)
    if c is None:
        raise KeyError("Creator not found")
    return c


def _public(t: Dict[str, Any]) -> Dict[str, Any]:
    spec = validate_spec(t.get("spec"))
    return {"id": t["id"], "label": spec["label"], "description": spec["description"], "countdown": spec["countdown"],
            "updated_at": t.get("updated_at", 0), "spec": spec}


def list_creators() -> List[Dict[str, Any]]:
    with STORE_LOCK:
        data = _load()
    from .riddles import PACK_NAME, pack_templates
    out = [{"id": c["id"], "name": c["name"], "created_at": c.get("created_at", 0),
            "templates": [_public(t) for t in c.get("templates", [])]} for c in data["creators"]]
    for c in out:
        if c["name"].lower() == PACK_NAME.lower():
            c["templates"] = pack_templates() + c["templates"]
    return out


def create_creator(name: Any) -> Dict[str, Any]:
    name = _text(name, "", 40)
    if not name:
        raise ValueError("Enter a creator name")
    if name.lower() == "default":
        raise ValueError("\"Default\" is reserved for the built-in templates")
    with STORE_LOCK:
        data = _load()
        if any(c["name"].lower() == name.lower() for c in data["creators"]):
            raise ValueError("A creator with that name already exists")
        if len(data["creators"]) >= MAX_CREATORS:
            raise ValueError(f"Up to {MAX_CREATORS} creators")
        c = {"id": "cr_" + uuid.uuid4().hex[:10], "name": name, "created_at": time.time(), "templates": []}
        data["creators"].append(c)
        _save(data)
    return {"id": c["id"], "name": name, "created_at": c["created_at"], "templates": []}


def delete_creator(cid: str):
    with STORE_LOCK:
        data = _load()
        _find(data, cid)
        data["creators"] = [c for c in data["creators"] if c["id"] != cid]
        _save(data)


def save_template(cid: str, spec: Any, tid: Optional[str] = None) -> Dict[str, Any]:
    spec = validate_spec(spec)
    with STORE_LOCK:
        data = _load()
        c = _find(data, cid)
        tpls = c.setdefault("templates", [])
        t = next((t for t in tpls if t["id"] == tid), None) if tid else None
        if tid and t is None:
            raise KeyError("Template not found")
        if t is None:
            if len(tpls) >= MAX_TEMPLATES:
                raise ValueError(f"Up to {MAX_TEMPLATES} templates per creator")
            t = {"id": "cx_" + uuid.uuid4().hex[:10], "created_at": time.time()}
            tpls.append(t)
        t.update(spec=spec, updated_at=time.time())
        _save(data)
    return _public(t)


def delete_template(cid: str, tid: str):
    with STORE_LOCK:
        data = _load()
        c = _find(data, cid)
        if not any(t["id"] == tid for t in c.get("templates", [])):
            raise KeyError("Template not found")
        c["templates"] = [t for t in c["templates"] if t["id"] != tid]
        _save(data)


def delete_all_templates(cid: str) -> int:
    with STORE_LOCK:
        data = _load()
        c = _find(data, cid)
        n = len(c.get("templates", []))
        c["templates"] = []
        _save(data)
    return n


def creator_name(cid: str) -> str:
    with STORE_LOCK:
        return _find(_load(), cid)["name"]


def taken_accents(cid: str) -> List[str]:
    with STORE_LOCK:
        data = _load()
    return [validate_spec(t.get("spec"))["colors"]["accent"] for c in data["creators"] if c["id"] != cid for t in c.get("templates", [])]


def get_spec(tid: str) -> Optional[Dict[str, Any]]:
    with STORE_LOCK:
        data = _load()
    for c in data["creators"]:
        for t in c.get("templates", []):
            if t.get("id") == tid:
                return validate_spec(t.get("spec"))
    return None


def has_art(tid: Any) -> bool:
    spec = get_spec(str(tid)) if str(tid or "").startswith("cx_") else None
    return bool(spec and spec["art"]["background"] and (QUIZ_ART_DIR / spec["art"]["background"]).is_file())


def load_template(tid: str) -> Optional[Template]:
    spec = get_spec(tid)
    return SpecTemplate(spec, tid) if spec else None


# ============================================================ Spec-driven template engine

class SpecTemplate(Template):
    def __init__(self, spec: Dict[str, Any], tid: str = "cx_preview"):
        sp = validate_spec(spec)
        self.spec, self.id = sp, tid
        self.label, self.description = sp["label"], sp["description"]
        self.display, self.text_font = sp["display_font"], sp["text_font"]
        self.countdown, self.header_style, self.card_entrance = sp["countdown"], sp["header_style"], sp["card_entrance"]
        co = sp["colors"]
        self.text_color, self.muted, self.accent, self.accent2 = (rgb(co[k]) for k in ("text", "muted", "accent", "accent2"))
        self.option_colors = [rgb(c) for c in co["options"]]
        self.timer_track = self.text_color + (40,)

    def _art(self, w: int, h: int) -> Optional[Image.Image]:
        name = self.spec["art"]["background"]
        if not name:
            return None
        key = (name, w, h)
        if key not in _ART_CACHE:
            try:
                with Image.open(QUIZ_ART_DIR / name) as src:
                    _ART_CACHE[key] = ImageOps.fit(src.convert("RGB"), (w, h), Image.LANCZOS)
            except (OSError, ValueError):
                return None
            if len(_ART_CACHE) > 24:
                _ART_CACHE.pop(next(iter(_ART_CACHE)))
        return _ART_CACHE[key]

    def background(self, ctx):
        bg = self.spec["background"]
        c1, c2 = rgb(bg["color1"]), rgb(bg["color2"])
        st = bg["style"]
        if st == "solid":
            img = Image.new("RGB", (ctx.w, ctx.h), c1)
        elif st == "radial":
            img = radial_gradient(ctx.w, ctx.h, c1, c2)
        elif st == "diagonal":
            g = Image.linear_gradient("L")
            mask = Image.blend(g, g.rotate(90), 0.5).resize((ctx.w, ctx.h), Image.BILINEAR)
            img = Image.composite(Image.new("RGB", (ctx.w, ctx.h), c2), Image.new("RGB", (ctx.w, ctx.h), c1), mask)
        else:
            img = vertical_gradient(ctx.w, ctx.h, c1, c2)
        art = self._art(ctx.w, ctx.h)
        if art is not None:
            img = Image.blend(img.convert("RGB"), art, self.spec["art"]["strength"] / 100)
        pat, a = bg["pattern"], int(bg["pattern_opacity"] * 2.55)
        if pat == "none" or a <= 0:
            return img
        layer = Image.new("RGBA", (ctx.w, ctx.h), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        col = rgb(bg["pattern_color"]) + (a,)
        step = max(8, int(64 * ctx.s))
        lw = max(1, int(2 * ctx.s))
        if pat == "dots":
            r = max(2, int(4 * ctx.s))
            for y in range(0, ctx.h, step):
                for x in range((y // step % 2) * step // 2, ctx.w, step):
                    d.ellipse((x - r, y - r, x + r, y + r), fill=col)
        elif pat == "grid":
            for x in range(0, ctx.w, step):
                d.line((x, 0, x, ctx.h), fill=col, width=lw)
            for y in range(0, ctx.h, step):
                d.line((0, y, ctx.w, y), fill=col, width=lw)
        elif pat == "stripes":
            for x in range(-ctx.h, ctx.w, step):
                d.line((x, ctx.h, x + ctx.h, 0), fill=col, width=max(lw, step // 8))
        elif pat == "rings":
            cx, cy = ctx.w * 0.5, ctx.h * 0.45
            for r in range(step, int(max(ctx.w, ctx.h)), step):
                d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=col, width=lw)
        elif pat == "waves":
            for y0 in range(0, ctx.h + step, step):
                pts = [(x, y0 + math.sin(x / (step * 1.2)) * step * 0.25) for x in range(0, ctx.w + 8, 8)]
                d.line(pts, fill=col, width=lw)
        img = img.convert("RGBA")
        img.alpha_composite(layer)
        return img.convert("RGB")

    def animate(self, frame, ctx, t):
        mo = self.spec["motion"]
        kind, n, sp = mo["particles"], mo["count"], mo["speed"]
        if kind == "none" or n <= 0:
            return
        d = ImageDraw.Draw(frame, "RGBA")
        cols = [self.accent, self.accent2] + self.option_colors
        for i, (x, y, z, vx, ph) in enumerate(particles(97, n)):
            r = (4 + 14 * z) * ctx.s
            px = (x * ctx.w + math.sin(t * 0.7 * sp + ph * 6) * 26 * ctx.s) % ctx.w
            py = ctx.h - ((y * ctx.h + t * 60 * sp * (0.4 + z) * ctx.s) % (ctx.h + 4 * r)) + 2 * r
            col = cols[i % len(cols)]
            if kind == "dots":
                d.ellipse((px - r * 0.5, py - r * 0.5, px + r * 0.5, py + r * 0.5), fill=col + (150,))
            elif kind == "bubbles":
                d.ellipse((px - r, py - r, px + r, py + r), outline=col + (150,), width=max(1, int(2 * ctx.s)))
            elif kind == "stars":
                a = 120 + int(120 * abs(math.sin(t * 2 * sp + ph * 9)))
                d.line((px - r, py, px + r, py), fill=(255, 255, 255, a), width=max(1, int(2 * ctx.s)))
                d.line((px, py - r, px, py + r), fill=(255, 255, 255, a), width=max(1, int(2 * ctx.s)))
            elif kind == "confetti":
                ang = t * 3 * sp + ph * 10
                dx, dy = math.cos(ang) * r, math.sin(ang) * r * 0.45
                d.polygon([(px - dx, py - dy), (px + dy, py - dx * 0.3), (px + dx, py + dy), (px - dy, py + dx * 0.3)], fill=col + (200,))
            else:
                d.line((px, py, px, py + r * 4), fill=col + (110,), width=max(1, int(3 * ctx.s)))

    def _shape(self, d, box, shape, fill, outline=None, width=0):
        x0, y0, x1, y1 = box
        h = y1 - y0
        if shape == "pill":
            d.rounded_rectangle(box, radius=h * 0.5, fill=fill, outline=outline, width=width)
        elif shape == "rounded":
            d.rounded_rectangle(box, radius=h * 0.22, fill=fill, outline=outline, width=width)
        elif shape == "slant":
            k = h * 0.3
            pts = [(x0 + k, y0), (x1, y0), (x1 - k, y1), (x0, y1)]
            d.polygon(pts, fill=fill)
            if outline and width:
                d.line(pts + [pts[0]], fill=outline, width=width, joint="curve")
        elif shape == "ticket":
            d.rounded_rectangle(box, radius=h * 0.12, fill=fill, outline=outline, width=width)
            dash = h * 0.08
            for y in range(int(y0 + dash), int(y1 - dash), int(dash * 2) or 1):
                d.line((x0 + h, y, x0 + h, y + dash), fill=(0, 0, 0, 90), width=max(1, int(h * 0.025)))
        else:
            d.rectangle(box, fill=fill, outline=outline, width=width)

    def card(self, ctx, w, h, label, text, state, index, image=None):
        cs = self.spec["card"]
        good = state == "correct"
        col = GREEN if good else self.option_colors[index % len(self.option_colors)]
        a = 255 if good else int(cs["fill_opacity"] * 2.55)
        ink = ink_for(tuple(c * a / 255 + b * (1 - a / 255) for c, b in zip(col, rgb(self.spec["background"]["color1"]))))
        def paint(img, d, W, H, k):
            sh = (8 * ctx.s * k) if cs["shadow"] else 0
            hh = H - sh
            lw = int(cs["outline_width"] * ctx.s * k)
            if sh:
                self._shape(d, (0, sh, W - 1, H - 1), cs["shape"], (0, 0, 0, 90))
            self._shape(d, (0, 0, W - 1, hh), cs["shape"], col + (a,), (GREEN_DEEP if good else self.accent) + (255,) if lw else None, lw)
            r = hh * 0.3
            cx, cy = hh * 0.55, hh / 2
            f = load_font(FONT_FILES[self.display], int(r * 1.1))
            if cs["label_style"] == "circle":
                d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=self.accent + (255,))
                d.text((cx, cy), label, font=f, fill=ink_for(self.accent), anchor="mm")
            elif cs["label_style"] == "square":
                d.rounded_rectangle((cx - r, cy - r, cx + r, cy + r), radius=r * 0.25, fill=self.accent2 + (255,))
                d.text((cx, cy), label, font=f, fill=ink_for(self.accent2), anchor="mm")
            else:
                d.text((cx, cy), label + ".", font=f, fill=ink, anchor="mm")
            right = W - hh * 0.45
            if good:
                draw_check(d, W - hh * 0.6, cy, hh * 0.38, ink, 7 * ctx.s * k)
                right = W - hh * 0.95
            self._card_text(d, k, hh * 1.05, hh * 0.14, right, hh * 0.88, text, ctx, ink, image, img, size=44)
        return supersample(w, h, paint)

    def question_panel(self, ctx, w, h, text):
        pa = self.spec["panel"]
        fill = rgb(pa["fill"])
        a = int(pa["opacity"] * 2.55)
        blended = tuple(int(f * a / 255 + b * (1 - a / 255)) for f, b in zip(fill, rgb(self.spec["background"]["color1"])))
        ink = ink_for(blended) if pa["shape"] != "none" else self.text_color
        def paint(img, d, W, H, k):
            if pa["shape"] != "none":
                lw = int(pa["outline_width"] * ctx.s * k)
                box = (0, 0, W - 1, H - 1)
                if pa["shape"] == "pill":
                    d.rounded_rectangle(box, radius=min(W, H) * 0.45, fill=fill + (a,), outline=rgb(pa["outline"]) + (255,) if lw else None, width=lw)
                else:
                    self._shape(d, box, pa["shape"], fill + (a,), rgb(pa["outline"]) + (255,) if lw else None, lw)
            draw_text(d, (44 * ctx.s * k, 30 * ctx.s * k, W - 44 * ctx.s * k, H - 30 * ctx.s * k), text, self.text_font,
                      pa["text_size"] * ctx.s * k, 24 * ctx.s * k, ink)
        return supersample(w, h, paint)


# ============================================================ Built-in template overrides

OVERRIDES_PATH = QUIZ_DIR / "template_overrides.json"
BUILTIN_KEYS = ("display_font", "text_font", "countdown", "header_style", "card_entrance", "colors", "timing")


def _builtins() -> Dict[str, Template]:
    from .templates import TEMPLATES
    return TEMPLATES


def _load_overrides() -> Dict[str, Any]:
    try:
        data = json.loads(OVERRIDES_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_overrides(data: Dict[str, Any]):
    OVERRIDES_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = OVERRIDES_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, OVERRIDES_PATH)


def _builtin_or_404(tid: str) -> Template:
    tpl = _builtins().get(str(tid))
    if tpl is None:
        raise KeyError("Template not found")
    return tpl


def default_spec(tid: str) -> Dict[str, Any]:
    t = _builtin_or_404(tid)
    opts = [to_hex(c) for c in (t.option_colors or [])] or None
    return validate_spec({
        "label": t.label, "description": t.description, "display_font": t.display, "text_font": t.text_font,
        "countdown": t.countdown, "header_style": t.header_style, "card_entrance": t.card_entrance,
        "colors": {"text": to_hex(t.text_color), "muted": to_hex(t.muted), "accent": to_hex(t.accent), "accent2": to_hex(t.accent2),
                   **({"options": opts} if opts else {})},
    })


def builtin_spec(tid: str) -> Tuple[Dict[str, Any], Optional[Dict[str, Any]]]:
    base = default_spec(tid)
    with STORE_LOCK:
        o = _load_overrides().get(tid)
    if not isinstance(o, dict) or not isinstance(o.get("spec"), dict):
        return base, None
    return merge_spec(base, {k: o["spec"][k] for k in BUILTIN_KEYS if k in o["spec"]}), o


def save_override(tid: str, spec: Any) -> Dict[str, Any]:
    base = default_spec(tid)
    sp = merge_spec(base, {k: spec[k] for k in BUILTIN_KEYS if isinstance(spec, dict) and k in spec})
    entry = {"spec": {k: sp[k] for k in BUILTIN_KEYS}, "updated_at": time.time()}
    with STORE_LOCK:
        data = _load_overrides()
        data[tid] = entry
        _write_overrides(data)
    return {"id": tid, "spec": sp, "edited": True, "updated_at": entry["updated_at"]}


def reset_override(tid: str) -> Dict[str, Any]:
    base = default_spec(tid)
    with STORE_LOCK:
        data = _load_overrides()
        if data.pop(tid, None) is not None:
            _write_overrides(data)
    return {"id": tid, "spec": base, "edited": False, "updated_at": 0}


def overrides_info() -> Dict[str, Dict[str, Any]]:
    with STORE_LOCK:
        data = _load_overrides()
    out = {}
    for tid, o in data.items():
        if tid in _builtins() and isinstance(o, dict):
            out[tid] = {"edited": True, "updated_at": o.get("updated_at", 0), "spec": builtin_spec(tid)[0]}
    return out


def apply_spec(tpl: Template, spec: Dict[str, Any]) -> Template:
    sp = validate_spec(spec)
    t = type(tpl)()
    t.display, t.text_font = sp["display_font"], sp["text_font"]
    t.countdown, t.header_style, t.card_entrance = sp["countdown"], sp["header_style"], sp["card_entrance"]
    co = sp["colors"]
    t.text_color, t.muted, t.accent, t.accent2 = (rgb(co[k]) for k in ("text", "muted", "accent", "accent2"))
    t.option_colors = [rgb(c) for c in co["options"]]
    return t


def load_builtin(tid: str) -> Optional[Template]:
    if tid not in _builtins():
        return None
    spec, o = builtin_spec(tid)
    return apply_spec(_builtins()[tid], spec) if o else None
