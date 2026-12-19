import json
import os
import re
import threading
import time
from typing import Any, Dict, Optional

from core.config import QUIZ_DIR

from .templates import FONT_FILES, draw_text, load_font, supersample

STORE_PATH = QUIZ_DIR / "explanation_styles.json"
_LOCK = threading.Lock()
HEX = re.compile(r"#[0-9A-Fa-f]{6}")
TID = re.compile(r"[A-Za-z0-9_\-]{1,60}")

FONTS = tuple(FONT_FILES)
ALIGNS = ("center", "left")
POSITIONS = ("center", "top", "bottom")
ENTRANCES = ("slide", "fade", "pop", "none")
COLORS = ("bg_color", "border_color", "title_color", "text_color")
NUMBERS = {"bg_opacity": (0, 100), "border_width": (0, 12), "radius": (0, 60), "text_size": (30, 90), "title_size": (24, 80), "width": (50, 100)}
FLAGS = ("show_title", "show_answer")


def _hex(c) -> str:
    return "#{:02X}{:02X}{:02X}".format(*c[:3])


def _num(v: Any, default: float, lo: float, hi: float) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return default
    return default if f != f else max(lo, min(hi, f))


def default_style(tpl) -> Dict[str, Any]:
    dark = sum(tpl.text_color[:3]) > 380
    bg, ink = ((10, 10, 18), (255, 255, 255)) if dark else ((255, 255, 255), (24, 26, 33))
    return {"title": "DID YOU KNOW?", "show_title": True, "show_answer": True,
            "font": tpl.expl_font if tpl.expl_font in FONT_FILES else "poppins_xb",
            "title_font": tpl.display if tpl.display in FONT_FILES else "poppins_black",
            "text_size": int(_num(tpl.expl_size, 58, 30, 90)), "title_size": 42, "align": "center",
            "bg_color": _hex(bg), "bg_opacity": 90, "border_color": _hex(tpl.accent2), "border_width": 3, "radius": 26,
            "title_color": _hex(tpl.accent2), "text_color": _hex(ink), "width": 100, "position": "center", "entrance": "slide"}


def normalize(raw: Any, base: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    if not isinstance(raw, dict) or not raw:
        return {}
    d = base or {}
    out: Dict[str, Any] = {"title": re.sub(r"[\x00-\x1f<>]", "", str(raw.get("title", d.get("title", "DID YOU KNOW?")))).strip()[:40]}
    for k in FLAGS:
        out[k] = bool(raw.get(k, d.get(k, True)))
    for k, allowed, fb in (("font", FONTS, "poppins_xb"), ("title_font", FONTS, "poppins_black"), ("align", ALIGNS, "center"),
                           ("position", POSITIONS, "center"), ("entrance", ENTRANCES, "slide")):
        v = raw.get(k, d.get(k))
        out[k] = v if v in allowed else d.get(k, fb)
    for k in COLORS:
        v = str(raw.get(k) or d.get(k) or "")
        out[k] = v.upper() if HEX.fullmatch(v) else d.get(k, "#FFFFFF")
    for k, (lo, hi) in NUMBERS.items():
        out[k] = int(round(_num(raw.get(k, d.get(k)), d.get(k, lo), lo, hi)))
    return out


def _rgb(h: str):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def panel(style: Dict[str, Any], ctx, w: int, h: int, text: str):
    def paint(img, d, W, H, k):
        u = ctx.s * k
        fill = _rgb(style["bg_color"]) + (int(255 * style["bg_opacity"] / 100),)
        bw = int(style["border_width"] * u)
        d.rounded_rectangle((0, 0, W - 1, H - 1), radius=style["radius"] * u, fill=fill,
                            outline=(_rgb(style["border_color"]) + (255,)) if bw else None, width=max(1, bw))
        top = 26 * u
        if style["show_title"] and style["title"]:
            f = load_font(FONT_FILES[style["title_font"]], int(style["title_size"] * u))
            d.text((W / 2, top), style["title"], font=f, fill=_rgb(style["title_color"]), anchor="mt")
            top += style["title_size"] * u * 1.3 + 20 * u
        draw_text(d, (40 * u, top, W - 40 * u, H - 24 * u), text, style["font"], style["text_size"] * u, 30 * u, _rgb(style["text_color"]),
                  align=style["align"], valign="top")
    return supersample(w, h, paint)


def header_height(style: Dict[str, Any], s: float) -> float:
    return 26 * s + (style["title_size"] * s * 1.3 + 20 * s if style["show_title"] and style["title"] else 0) + 24 * s


def _load() -> Dict[str, Any]:
    try:
        data = json.loads(STORE_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def saved(tid: str) -> Optional[Dict[str, Any]]:
    with _LOCK:
        entry = _load().get(str(tid))
    return entry if isinstance(entry, dict) and isinstance(entry.get("style"), dict) else None


def save(tid: str, style: Any, blur: Any = True, duration: Any = 4.0) -> Dict[str, Any]:
    from .timeline import TIMING_LIMITS
    lo, hi = TIMING_LIMITS["explanation"]
    entry = {"style": normalize(style), "blur": bool(blur), "duration": round(_num(duration, 4.0, lo, hi), 2), "updated_at": time.time()}
    with _LOCK:
        data = _load()
        data[tid] = entry
        STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = STORE_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, STORE_PATH)
    return entry


def reset(tid: str) -> bool:
    with _LOCK:
        data = _load()
        if data.pop(tid, None) is None:
            return False
        tmp = STORE_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, STORE_PATH)
    return True


def resolve(settings: Dict[str, Any], tpl) -> Optional[Dict[str, Any]]:
    raw = settings.get("explanation_style") or (saved(settings.get("template", "")) or {}).get("style")
    return normalize(raw, default_style(tpl)) if raw else None
