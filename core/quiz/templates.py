import math
import random
from contextvars import ContextVar
from functools import lru_cache
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from core.config import FONTS_DIR

SYSTEM_FONTS = "C:/Windows/Fonts/"
OVERFLOW: ContextVar[Optional[List[str]]] = ContextVar("quiz_overflow", default=None)
FONT_FILES = {
    "anton": str(FONTS_DIR / "Anton-Regular.ttf"),
    "archivo": str(FONTS_DIR / "ArchivoBlack-Regular.ttf"),
    "poppins_black": str(FONTS_DIR / "Poppins-Black.ttf"),
    "poppins_xb": str(FONTS_DIR / "Poppins-ExtraBold.ttf"),
    "segoe_b": SYSTEM_FONTS + "segoeuib.ttf",
    "segoe_sb": SYSTEM_FONTS + "seguisb.ttf",
    "georgia_b": SYSTEM_FONTS + "georgiab.ttf",
    "segoe_print": SYSTEM_FONTS + "segoeprb.ttf",
    "inkfree": SYSTEM_FONTS + "Inkfree.ttf",
    "comic_b": SYSTEM_FONTS + "comicbd.ttf",
    "consolas_b": SYSTEM_FONTS + "consolab.ttf",
}
SCRIPT_FONTS = [
    ((0x0900, 0x0DFF), SYSTEM_FONTS + "Nirmala.ttc"),
    ((0x3040, 0x30FF), SYSTEM_FONTS + "YuGothB.ttc"),
    ((0xAC00, 0xD7AF), SYSTEM_FONTS + "malgunbd.ttf"),
    ((0x1100, 0x11FF), SYSTEM_FONTS + "malgunbd.ttf"),
    ((0x4E00, 0x9FFF), SYSTEM_FONTS + "msyhbd.ttc"),
    ((0x3400, 0x4DBF), SYSTEM_FONTS + "msyhbd.ttc"),
    ((0x0E00, 0x0E7F), SYSTEM_FONTS + "tahomabd.ttf"),
    ((0x0370, 0x05FF), SYSTEM_FONTS + "segoeuib.ttf"),
    ((0x0600, 0x06FF), SYSTEM_FONTS + "segoeuib.ttf"),
    ((0x0100, 0x024F), None),
]

GREEN = (34, 197, 94)
GREEN_DEEP = (21, 128, 61)
RED = (239, 68, 68)


def clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, v))


def ease_out(p: float) -> float:
    p = clamp(p)
    return 1 - (1 - p) ** 3


def ease_in(p: float) -> float:
    p = clamp(p)
    return p ** 3


def ease_back(p: float) -> float:
    p = clamp(p)
    c1 = 1.70158
    return 1 + (c1 + 1) * (p - 1) ** 3 + c1 * (p - 1) ** 2


@lru_cache(maxsize=512)
def load_font(path: str, size: int) -> ImageFont.FreeTypeFont:
    for candidate in (path, SYSTEM_FONTS + "segoeuib.ttf", SYSTEM_FONTS + "arialbd.ttf"):
        try:
            return ImageFont.truetype(candidate, max(6, int(size)))
        except OSError:
            continue
    return ImageFont.load_default()


def font_path_for(text: str, key: str) -> str:
    for ch in text:
        code = ord(ch)
        if code < 0x0250:
            continue
        for (lo, hi), path in SCRIPT_FONTS:
            if lo <= code <= hi and path:
                return path
    return FONT_FILES.get(key, key)


def _wrap(text: str, font: ImageFont.FreeTypeFont, max_w: float) -> List[str]:
    words = text.split()
    if len(words) <= 1 and font.getlength(text) > max_w:
        words = list(text)
        joiner = ""
    else:
        joiner = " "
    lines: List[str] = []
    cur = ""
    for word in words:
        trial = f"{cur}{joiner}{word}" if cur else word
        if font.getlength(trial) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    out: List[str] = []
    for line in lines:
        while font.getlength(line) > max_w and len(line) > 1:
            cut = len(line)
            while cut > 1 and font.getlength(line[:cut]) > max_w:
                cut -= 1
            out.append(line[:cut])
            line = line[cut:]
        out.append(line)
    return out or [""]


def fit_text(text: str, key: str, max_w: float, max_h: float, size: float, min_size: float, spacing: float = 1.18):
    path = font_path_for(text, key)
    size = int(size)
    while True:
        font = load_font(path, size)
        lines = _wrap(text, font, max_w)
        line_h = size * spacing
        if len(lines) * line_h <= max_h or size <= min_size:
            seen = OVERFLOW.get()
            if seen is not None and len(lines) * line_h > max_h + 1:
                seen.append(text)
            return font, lines, line_h
        size = max(int(min_size), int(size * 0.92))


def draw_text(draw: ImageDraw.ImageDraw, box: Tuple[float, float, float, float], text: str, key: str, size: float,
              min_size: float, fill, align: str = "center", valign: str = "center", stroke: int = 0, stroke_fill=None,
              spacing: float = 1.18) -> Tuple[float, float]:
    x0, y0, x1, y1 = box
    font, lines, line_h = fit_text(text, key, x1 - x0, y1 - y0, size, min_size, spacing)
    total = len(lines) * line_h
    y = y0 if valign == "top" else y0 + (y1 - y0 - total) / 2
    asc, desc = font.getmetrics()
    pad = (line_h - (asc + desc)) / 2
    for line in lines:
        w = font.getlength(line)
        x = x0 if align == "left" else (x0 + (x1 - x0 - w) / 2 if align == "center" else x1 - w)
        draw.text((x, y + pad), line, font=font, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill)
        y += line_h
    return total, font.size


def supersample(w: int, h: int, paint, k: int = 2) -> Image.Image:
    big = Image.new("RGBA", (max(1, w * k), max(1, h * k)), (0, 0, 0, 0))
    paint(big, ImageDraw.Draw(big, "RGBA"), w * k, h * k, k)
    return big.resize((max(1, w), max(1, h)), Image.LANCZOS)


def make_glow(img: Image.Image, color, radius: int, strength: float = 1.0) -> Image.Image:
    pad = radius * 2
    small = max(1, radius // 3)
    alpha = img.getchannel("A")
    canvas = Image.new("L", (img.width + pad * 2, img.height + pad * 2), 0)
    canvas.paste(alpha, (pad, pad))
    w, h = canvas.size
    blurred = canvas.resize((max(1, w // 4), max(1, h // 4)), Image.BILINEAR).filter(ImageFilter.GaussianBlur(small)).resize((w, h), Image.BILINEAR)
    if strength != 1.0:
        blurred = blurred.point(lambda v: min(255, int(v * strength)))
    glow = Image.new("RGBA", (w, h), tuple(color[:3]) + (0,))
    glow.putalpha(blurred)
    return glow


def draw_check(draw: ImageDraw.ImageDraw, cx: float, cy: float, size: float, fill, width: float):
    pts = [(cx - size * 0.45, cy), (cx - size * 0.12, cy + size * 0.32), (cx + size * 0.48, cy - size * 0.35)]
    draw.line(pts, fill=fill, width=max(1, int(width)), joint="curve")


def contain(img: Image.Image, w: int, h: int) -> Image.Image:
    ratio = min(w / img.width, h / img.height)
    return img.resize((max(1, int(img.width * ratio)), max(1, int(img.height * ratio))), Image.LANCZOS)


def vertical_gradient(w: int, h: int, top, bottom) -> Image.Image:
    col = Image.new("RGB", (1, 256))
    for y in range(256):
        p = y / 255
        col.putpixel((0, y), tuple(int(top[i] + (bottom[i] - top[i]) * p) for i in range(3)))
    return col.resize((w, h), Image.BILINEAR)


def radial_gradient(w: int, h: int, inner, outer, cx: float = 0.5, cy: float = 0.4) -> Image.Image:
    size = 256
    mask = Image.radial_gradient("L").resize((size, size))
    base = Image.composite(Image.new("RGB", (size, size), outer), Image.new("RGB", (size, size), inner), mask)
    big = base.resize((int(w * 1.6), int(h * 1.6)), Image.BILINEAR)
    left = int(big.width * 0.5 - w * cx)
    top = int(big.height * 0.5 - h * cy)
    return big.crop((left, top, left + w, top + h))


def particles(seed: int, n: int) -> List[Tuple[float, float, float, float, float]]:
    rnd = random.Random(seed)
    return [(rnd.random(), rnd.random(), rnd.uniform(0.3, 1.0), rnd.uniform(-1, 1), rnd.random()) for _ in range(n)]


def sketch_line(d, pts, color, width, rnd: random.Random, jitter: float):
    out = []
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        n = max(2, int(math.hypot(x1 - x0, y1 - y0) / (jitter * 12 + 1)))
        for i in range(n):
            p = i / n
            out.append((x0 + (x1 - x0) * p + rnd.uniform(-jitter, jitter), y0 + (y1 - y0) * p + rnd.uniform(-jitter, jitter)))
    out.append(pts[-1])
    d.line(out, fill=color, width=max(1, int(width)), joint="curve")


def sketch_rect(d, box, color, width, seed: int, jitter: float, passes: int = 2):
    x0, y0, x1, y1 = box
    rnd = random.Random(seed)
    for _ in range(passes):
        o = jitter * 0.6
        sketch_line(d, [(x0 + rnd.uniform(-o, o), y0 + rnd.uniform(-o, o)), (x1 + rnd.uniform(-o, o), y0 + rnd.uniform(-o, o)),
                        (x1 + rnd.uniform(-o, o), y1 + rnd.uniform(-o, o)), (x0 + rnd.uniform(-o, o), y1 + rnd.uniform(-o, o)),
                        (x0 + rnd.uniform(-o, o), y0 + rnd.uniform(-o, o))], color, width, rnd, jitter)


def sketch_ellipse(d, cx, cy, rx, ry, color, width, seed: int, jitter: float, sweep: float = 1.0, start: float = -90):
    rnd = random.Random(seed)
    n = max(8, int(48 * sweep))
    pts = []
    for i in range(n + 1):
        a = math.radians(start + 360 * sweep * i / n)
        pts.append((cx + math.cos(a) * rx + rnd.uniform(-jitter, jitter), cy + math.sin(a) * ry + rnd.uniform(-jitter, jitter)))
    if len(pts) > 1:
        d.line(pts, fill=color, width=max(1, int(width)), joint="curve")


def noise_texture(w: int, h: int, base, amount: int, seed: int) -> Image.Image:
    import numpy as np
    rng = np.random.default_rng(seed)
    small = rng.integers(-amount, amount + 1, size=(max(1, h // 2), max(1, w // 2), 1), dtype=np.int16)
    arr = np.clip(np.array(base, dtype=np.int16)[None, None, :] + small, 0, 255).astype("uint8")
    return Image.fromarray(arr, "RGB").resize((w, h), Image.BILINEAR)


class Ctx:
    def __init__(self, w: int, h: int):
        self.w, self.h = w, h
        self.s = min(w, h) / 1080
        self.portrait = h > w * 1.2


class Template:
    id = "base"
    label = "Base"
    description = ""
    display = "anton"
    text_font = "poppins_xb"
    countdown = "ring"
    header_style = "pill"
    card_entrance = "slide"
    text_color = (255, 255, 255)
    muted = (190, 190, 210)
    accent = (255, 139, 51)
    accent2 = (0, 229, 255)
    timer_track = (255, 255, 255, 40)
    option_colors: List[Tuple[int, int, int]] = []

    def background(self, ctx: Ctx) -> Image.Image:
        return Image.new("RGB", (ctx.w, ctx.h), (16, 16, 24))

    def animate(self, frame: Image.Image, ctx: Ctx, t: float):
        return None

    def card(self, ctx: Ctx, w: int, h: int, label: str, text: str, state: str, index: int, image: Optional[Image.Image] = None) -> Image.Image:
        raise NotImplementedError

    def question_panel(self, ctx: Ctx, w: int, h: int, text: str) -> Image.Image:
        raise NotImplementedError

    def _card_text(self, draw, k, x0, y0, x1, y1, text, ctx, fill, image=None, img_target=None, size=46):
        if image is not None and img_target is not None:
            side = int(y1 - y0)
            thumb = contain(image, side, side)
            img_target.alpha_composite(thumb.convert("RGBA"), (int(x0), int(y0 + (side - thumb.height) / 2)))
            x0 += side + 16 * ctx.s * k
        draw_text(draw, (x0, y0, x1, y1), text, self.text_font, max(size * ctx.s * k, (y1 - y0) * 0.6), 20 * ctx.s * k, fill, align="center")

    def header(self, frame: Image.Image, ctx: Ctx, box, number: int, total: int, alpha: float):
        if alpha <= 0.01:
            return
        x0, y0, x1, y1 = box
        layer = Image.new("RGBA", (int(x1 - x0), int(y1 - y0)), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer, "RGBA")
        hh = y1 - y0
        f = load_font(FONT_FILES[self.display], int(hh * 0.42))
        label = f"QUESTION {number:02d}"
        tw = f.getlength(label)
        if self.header_style == "pill":
            d.rounded_rectangle((0, hh * 0.12, tw + hh * 0.7, hh * 0.88), radius=hh * 0.38, fill=self.accent + (255,))
            d.text((hh * 0.35, hh * 0.5), label, font=f, fill=(255, 255, 255), anchor="lm")
        else:
            d.text((0, hh * 0.5), label, font=f, fill=self.accent, anchor="lm")
        f2 = load_font(FONT_FILES[self.display], int(hh * 0.32))
        d.text((layer.width, hh * 0.5), f"{number} / {total}", font=f2, fill=self.muted, anchor="rm")
        bar_w = layer.width * 0.34
        bx = layer.width - bar_w - f2.getlength(f"{number} / {total}") - hh * 0.3
        d.rounded_rectangle((bx, hh * 0.46, bx + bar_w, hh * 0.56), radius=hh * 0.05, fill=self.timer_track)
        d.rounded_rectangle((bx, hh * 0.46, bx + bar_w * number / max(1, total), hh * 0.56), radius=hh * 0.05, fill=self.accent2 + (255,))
        paste(frame, layer, x0, y0, alpha)

    def badge(self, ctx: Ctx, w: int, h: int, answer: str) -> Image.Image:
        def paint(img, d, W, H, k):
            d.rounded_rectangle((0, 0, W, H), radius=H * 0.3, fill=GREEN + (255,))
            draw_check(d, H * 0.5, H * 0.5, H * 0.42, (255, 255, 255), 7 * ctx.s * k)
            f = load_font(FONT_FILES[self.display], int(H * 0.22))
            d.text(((H * 0.95 + W - H * 0.3) / 2, H * 0.3), "CORRECT ANSWER", font=f, fill=(220, 252, 231), anchor="mm")
            draw_text(d, (H * 0.95, H * 0.45, W - H * 0.3, H * 0.95), answer, self.text_font, H * 0.36, H * 0.2, (255, 255, 255), align="center")
        return supersample(w, h, paint)

    def explanation_panel(self, ctx: Ctx, w: int, h: int, text: str) -> Image.Image:
        def paint(img, d, W, H, k):
            d.rounded_rectangle((0, 0, W, H), radius=26 * ctx.s * k, fill=(10, 10, 18, 225), outline=self.accent2 + (255,), width=int(3 * ctx.s * k))
            f = load_font(FONT_FILES[self.display], int(34 * ctx.s * k))
            d.text((W / 2, 26 * ctx.s * k), "WHY?", font=f, fill=self.accent2, anchor="mt")
            draw_text(d, (30 * ctx.s * k, 80 * ctx.s * k, W - 30 * ctx.s * k, H - 24 * ctx.s * k), text, self.text_font, 42 * ctx.s * k, 18 * ctx.s * k, (255, 255, 255), align="center", valign="top")
        return supersample(w, h, paint)

    def title_card(self, ctx: Ctx, w: int, h: int, title: str, subtitle: str, chip: str) -> Image.Image:
        def paint(img, d, W, H, k):
            draw_text(d, (0, 0, W, H * 0.58), title, self.display, 130 * ctx.s * k, 40 * ctx.s * k, self.text_color, stroke=int(2 * ctx.s * k), stroke_fill=(0, 0, 0, 120))
            draw_text(d, (0, H * 0.6, W, H * 0.78), subtitle, self.text_font, 54 * ctx.s * k, 22 * ctx.s * k, self.muted)
            if chip:
                f = load_font(font_path_for(chip, self.display), int(44 * ctx.s * k))
                cw = f.getlength(chip) + 70 * ctx.s * k
                cy = H * 0.9
                d.rounded_rectangle((W / 2 - cw / 2, cy - 40 * ctx.s * k, W / 2 + cw / 2, cy + 40 * ctx.s * k), radius=40 * ctx.s * k, fill=self.accent + (255,))
                d.text((W / 2, cy), chip, font=f, fill=(255, 255, 255), anchor="mm")
        return supersample(w, h, paint)

    def draw_countdown(self, frame: Image.Image, ctx: Ctx, box, value: int, frac: float, t: float, style: str, alpha: float = 1.0):
        style = self.countdown if style in ("", "template") else style
        x0, y0, x1, y1 = box
        urgent = value <= 3
        sub = 1 - ((t % 1.0))
        color = RED if urgent else self.accent2
        if style == "bar":
            draw_bar_timer(frame, ctx, box, value, frac, color, self, alpha)
            return
        if style == "terminal":
            draw_terminal_timer(frame, ctx, box, value, frac, RED if urgent else self.accent, self, alpha)
            return
        size = int(min(x1 - x0, y1 - y0))
        pulse = 1 + (0.12 * ease_out(sub) if urgent else 0.0)
        k = 2
        S = int(size * k)
        img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        d = ImageDraw.Draw(img, "RGBA")
        fpath = FONT_FILES[self.display]
        if style == "ring":
            pad = S * 0.06
            d.ellipse((pad, pad, S - pad, S - pad), fill=(0, 0, 0, 140))
            wdt = int(S * 0.07)
            d.arc((pad, pad, S - pad, S - pad), 0, 360, fill=self.timer_track, width=wdt)
            d.arc((pad, pad, S - pad, S - pad), -90, -90 + 360 * frac, fill=color + (255,), width=wdt)
            d.text((S / 2, S / 2), str(value), font=load_font(fpath, int(S * 0.42)), fill=(255, 255, 255), anchor="mm")
        elif style == "segments":
            n = 30
            lit = math.ceil(frac * n - 1e-9)
            for i in range(n):
                a0 = -90 + i * 360 / n + 2
                on = i < lit
                d.arc((S * 0.08, S * 0.08, S * 0.92, S * 0.92), a0, a0 + 360 / n - 4, fill=(color + (255,)) if on else (255, 255, 255, 30), width=int(S * 0.08))
            d.text((S / 2, S / 2), str(value), font=load_font(fpath, int(S * 0.4)), fill=color + (255,), anchor="mm")
        elif style == "bubble":
            squash = 1 + 0.1 * math.sin(sub * math.pi) if sub > 0.75 else 1
            r = S * 0.4
            d.ellipse((S / 2 - r * squash + S * 0.03, S / 2 - r / squash + S * 0.05, S / 2 + r * squash + S * 0.03, S / 2 + r / squash + S * 0.05), fill=(0, 0, 0, 255))
            d.ellipse((S / 2 - r * squash, S / 2 - r / squash, S / 2 + r * squash, S / 2 + r / squash), fill=(RED if urgent else (255, 255, 255)) + (255,), outline=(0, 0, 0, 255), width=int(S * 0.03))
            d.text((S / 2, S / 2), str(value), font=load_font(fpath, int(S * 0.42)), fill=(255, 255, 255) if urgent else (20, 20, 20), anchor="mm")
        elif style == "digital":
            d.rounded_rectangle((0, S * 0.22, S, S * 0.78), radius=S * 0.08, fill=(5, 10, 35, 235), outline=self.accent + (255,), width=int(S * 0.025))
            d.text((S / 2, S / 2), f"00:{value:02d}", font=load_font(fpath, int(S * 0.3)), fill=color + (255,), anchor="mm")
            d.rectangle((S * 0.08, S * 0.7, S * 0.08 + (S * 0.84) * frac, S * 0.73), fill=color + (255,))
        elif style == "sketch":
            ink = (RED if urgent else self.text_color) + (255,)
            sketch_ellipse(d, S / 2, S / 2, S * 0.4, S * 0.38, self.timer_track[:3] + (110,), S * 0.02, 7, S * 0.01)
            sketch_ellipse(d, S / 2, S / 2, S * 0.43, S * 0.41, (RED if urgent else self.accent) + (255,), S * 0.035, value, S * 0.012, max(0.02, frac))
            d.text((S / 2, S / 2), str(value), font=load_font(fpath, int(S * 0.42)), fill=ink, anchor="mm")
        else:
            d.ellipse((S * 0.1, S * 0.1, S * 0.9, S * 0.9), outline=color + (int(120 + 135 * sub),), width=int(S * 0.02 + S * 0.03 * sub))
            d.text((S / 2, S / 2), str(value), font=load_font(fpath, int(S * 0.5)), fill=color + (255,), anchor="mm")
        img = img.resize((max(1, int(size * pulse)), max(1, int(size * pulse))), Image.LANCZOS)
        paste(frame, img, (x0 + x1) / 2 - img.width / 2, (y0 + y1) / 2 - img.height / 2, alpha)


def draw_bar_timer(frame, ctx, box, value, frac, color, tpl, alpha):
    x0, y0, x1, y1 = box
    w = int(x1 - x0)
    h = int(min(y1 - y0, 120 * ctx.s))
    def paint(img, d, W, H, k):
        d.rounded_rectangle((0, H * 0.35, W, H * 0.65), radius=H * 0.15, fill=tpl.timer_track)
        d.rounded_rectangle((0, H * 0.35, max(H * 0.3, W * frac), H * 0.65), radius=H * 0.15, fill=color + (255,))
        f = load_font(FONT_FILES[tpl.display], int(H * 0.3))
        d.text((W, H * 0.12), f"{value}s", font=f, fill=color + (255,), anchor="rm")
    img = supersample(w, h, paint)
    paste(frame, img, x0, (y0 + y1) / 2 - h / 2, alpha)


def draw_terminal_timer(frame, ctx, box, value, frac, color, tpl, alpha):
    x0, y0, x1, y1 = box
    w = int(x1 - x0)
    h = int(min(y1 - y0, 110 * ctx.s))
    cells = 20
    lit = math.ceil(frac * cells - 1e-9)
    text = f"[{'#' * lit}{'.' * (cells - lit)}] {value:02d}s"
    def paint(img, d, W, H, k):
        f = load_font(FONT_FILES["consolas_b"], int(H * 0.5))
        while f.getlength(text) > W * 0.98 and f.size > 8:
            f = load_font(FONT_FILES["consolas_b"], f.size - 2)
        d.text((W / 2, H / 2), text, font=f, fill=color + (255,), anchor="mm")
    img = supersample(w, h, paint)
    paste(frame, img, x0, (y0 + y1) / 2 - h / 2, alpha)


def with_alpha(img: Image.Image, alpha: float) -> Image.Image:
    if alpha >= 0.995:
        return img
    out = img.copy()
    out.putalpha(img.getchannel("A").point(lambda v: int(v * alpha)))
    return out


def paste(frame: Image.Image, img: Image.Image, x: float, y: float, alpha: float = 1.0):
    if alpha <= 0.01:
        return
    x, y = int(round(x)), int(round(y))
    left, top = max(0, -x), max(0, -y)
    right, bottom = min(img.width, frame.width - x), min(img.height, frame.height - y)
    if right <= left or bottom <= top:
        return
    part = img if (left, top, right, bottom) == (0, 0, img.width, img.height) else img.crop((left, top, right, bottom))
    part = with_alpha(part, alpha)
    if frame.mode == "RGBA":
        frame.alpha_composite(part, (x + left, y + top))
    else:
        frame.paste(part, (x + left, y + top), part)


class GameShow(Template):
    id = "game_show"
    label = "Modern Game Show"
    description = "Dark stage, neon accents, spotlight beams, circular countdown."
    display = "anton"
    text_font = "poppins_xb"
    countdown = "ring"
    accent = (236, 72, 153)
    accent2 = (34, 211, 238)

    def background(self, ctx):
        return radial_gradient(ctx.w, ctx.h, (58, 20, 110), (8, 6, 24), 0.5, 0.25)

    def animate(self, frame, ctx, t):
        d = ImageDraw.Draw(frame, "RGBA")
        top = -ctx.h * 0.05
        for i, base in enumerate((-0.35, 0.0, 0.35)):
            ang = base + 0.22 * math.sin(t * 0.6 + i * 2.1)
            cx = ctx.w * (0.2 + 0.3 * i)
            ln = ctx.h * 1.3
            spread = 0.11
            p1 = (cx + math.sin(ang - spread) * ln, top + math.cos(ang - spread) * ln)
            p2 = (cx + math.sin(ang + spread) * ln, top + math.cos(ang + spread) * ln)
            d.polygon([(cx, top), p1, p2], fill=(self.accent if i % 2 else self.accent2) + (16,))
        for x, y, z, vx, ph in particles(11, 26):
            px = (x * ctx.w + vx * 20 * t * ctx.s) % ctx.w
            py = (y * ctx.h - t * 30 * z * ctx.s) % ctx.h
            r = 3 * ctx.s * z
            d.ellipse((px - r, py - r, px + r, py + r), fill=(255, 255, 255, int(70 + 80 * math.sin(t * 2 + ph * 6) ** 2)))

    def card(self, ctx, w, h, label, text, state, index, image=None):
        def paint(img, d, W, H, k):
            fill = (22, 163, 74, 240) if state == "correct" else (24, 18, 56, 235)
            border = (134, 239, 172) if state == "correct" else self.accent2
            d.rounded_rectangle((0, 0, W - 1, H - 1), radius=H * 0.5, fill=fill, outline=border + (255,), width=int(5 * ctx.s * k))
            r = H * 0.33
            cx = H * 0.5
            d.ellipse((cx - r, H / 2 - r, cx + r, H / 2 + r), fill=((255, 255, 255) if state == "correct" else self.accent) + (255,))
            d.text((cx, H / 2), label, font=load_font(FONT_FILES[self.display], int(r * 1.15)), fill=GREEN_DEEP if state == "correct" else (255, 255, 255), anchor="mm")
            right = W - H * 0.45
            if state == "correct":
                draw_check(d, W - H * 0.5, H / 2, H * 0.42, (255, 255, 255), 7 * ctx.s * k)
                right = W - H * 0.85
            self._card_text(d, k, H * 0.98, H * 0.12, right, H * 0.88, text, ctx, (255, 255, 255), image, img)
        return supersample(w, h, paint)

    def question_panel(self, ctx, w, h, text):
        def paint(img, d, W, H, k):
            d.rounded_rectangle((0, 0, W - 1, H - 1), radius=36 * ctx.s * k, fill=(255, 255, 255, 18), outline=self.accent + (255,), width=int(4 * ctx.s * k))
            draw_text(d, (40 * ctx.s * k, 30 * ctx.s * k, W - 40 * ctx.s * k, H - 30 * ctx.s * k), text, self.text_font, 89 * ctx.s * k, 26 * ctx.s * k, (255, 255, 255))
        return supersample(w, h, paint)


class Knowledge(Template):
    id = "knowledge"
    label = "Knowledge Challenge"
    description = "Clean light classroom look, progress bar, calm motion."
    display = "poppins_black"
    text_font = "segoe_b"
    countdown = "bar"
    header_style = "text"
    card_entrance = "fade"
    text_color = (15, 23, 42)
    muted = (71, 85, 105)
    accent = (37, 99, 235)
    accent2 = (16, 185, 129)
    timer_track = (15, 23, 42, 30)

    def background(self, ctx):
        return vertical_gradient(ctx.w, ctx.h, (241, 245, 255), (219, 234, 254))

    def animate(self, frame, ctx, t):
        d = ImageDraw.Draw(frame, "RGBA")
        for x, y, z, vx, ph in particles(5, 7):
            r = (120 + 160 * z) * ctx.s
            px = x * ctx.w + math.sin(t * 0.25 + ph * 6) * 60 * ctx.s
            py = y * ctx.h + math.cos(t * 0.2 + ph * 6) * 60 * ctx.s
            d.ellipse((px - r, py - r, px + r, py + r), fill=(147, 197, 253, 28))
        step = int(80 * ctx.s)
        off = int(t * 8 * ctx.s) % step
        for gx in range(-step + off, ctx.w, step):
            d.line((gx, 0, gx, ctx.h), fill=(37, 99, 235, 10), width=1)

    def header(self, frame, ctx, box, number, total, alpha):
        super().header(frame, ctx, box, number, total, alpha)
        d = ImageDraw.Draw(frame, "RGBA")
        d.rectangle((0, 0, ctx.w * number / max(1, total), int(10 * ctx.s)), fill=self.accent + (int(255 * alpha),))

    def card(self, ctx, w, h, label, text, state, index, image=None):
        def paint(img, d, W, H, k):
            sh = 8 * ctx.s * k
            d.rounded_rectangle((0, sh, W - 1, H - 1), radius=24 * ctx.s * k, fill=(15, 23, 42, 30))
            fill = (220, 252, 231, 255) if state == "correct" else (255, 255, 255, 255)
            border = GREEN if state == "correct" else (203, 213, 225)
            d.rounded_rectangle((0, 0, W - 1, H - 1 - sh), radius=24 * ctx.s * k, fill=fill, outline=border + (255,), width=int((5 if state == "correct" else 2) * ctx.s * k))
            sq = (H - sh) * 0.62
            y0 = (H - sh - sq) / 2
            d.rounded_rectangle((H * 0.18, y0, H * 0.18 + sq, y0 + sq), radius=sq * 0.25, fill=(GREEN if state == "correct" else self.accent) + (255,))
            d.text((H * 0.18 + sq / 2, y0 + sq / 2), label, font=load_font(FONT_FILES[self.display], int(sq * 0.55)), fill=(255, 255, 255), anchor="mm")
            right = W - H * 0.3
            if state == "correct":
                draw_check(d, W - H * 0.45, (H - sh) / 2, H * 0.36, GREEN, 7 * ctx.s * k)
                right = W - H * 0.8
            self._card_text(d, k, H * 0.18 + sq + H * 0.22, y0, right, y0 + sq, text, ctx, self.text_color, image, img)
        return supersample(w, h, paint)

    def question_panel(self, ctx, w, h, text):
        def paint(img, d, W, H, k):
            d.rounded_rectangle((0, 0, W - 1, H - 1), radius=30 * ctx.s * k, fill=(255, 255, 255, 255), outline=(191, 219, 254, 255), width=int(3 * ctx.s * k))
            d.rectangle((0, H * 0.15, 10 * ctx.s * k, H * 0.85), fill=self.accent + (255,))
            draw_text(d, (44 * ctx.s * k, 30 * ctx.s * k, W - 44 * ctx.s * k, H - 30 * ctx.s * k), text, self.text_font, 79 * ctx.s * k, 24 * ctx.s * k, self.text_color)
        return supersample(w, h, paint)

    def explanation_panel(self, ctx, w, h, text):
        def paint(img, d, W, H, k):
            d.rounded_rectangle((0, 0, W, H), radius=24 * ctx.s * k, fill=(255, 255, 255, 245), outline=self.accent2 + (255,), width=int(3 * ctx.s * k))
            f = load_font(FONT_FILES[self.display], int(32 * ctx.s * k))
            d.text((W / 2, 24 * ctx.s * k), "Did you know?", font=f, fill=self.accent2, anchor="mt")
            draw_text(d, (30 * ctx.s * k, 80 * ctx.s * k, W - 30 * ctx.s * k, H - 24 * ctx.s * k), text, self.text_font, 40 * ctx.s * k, 18 * ctx.s * k, self.text_color, align="center", valign="top")
        return supersample(w, h, paint)


class Neon(Template):
    id = "neon"
    label = "Neon Trivia"
    description = "Synthwave grid, glowing borders, segmented timer, particles."
    display = "archivo"
    text_font = "poppins_xb"
    countdown = "segments"
    header_style = "text"
    card_entrance = "pop"
    accent = (217, 70, 239)
    accent2 = (34, 238, 255)
    option_colors = [(34, 238, 255), (217, 70, 239), (163, 230, 53), (251, 191, 36), (96, 165, 250), (251, 113, 133)]

    def background(self, ctx):
        return vertical_gradient(ctx.w, ctx.h, (4, 2, 18), (32, 6, 48))

    def animate(self, frame, ctx, t):
        d = ImageDraw.Draw(frame, "RGBA")
        horizon = ctx.h * 0.72
        for i in range(14):
            p = ((i + (t * 0.6) % 1) / 14) ** 2
            y = horizon + (ctx.h - horizon) * p
            d.line((0, y, ctx.w, y), fill=(217, 70, 239, int(30 + 90 * p)), width=max(1, int(2 * ctx.s)))
        for i in range(-10, 11):
            d.line((ctx.w / 2 + i * ctx.w * 0.02, horizon, ctx.w / 2 + i * ctx.w * 0.25, ctx.h), fill=(34, 238, 255, 45), width=max(1, int(2 * ctx.s)))
        for x, y, z, vx, ph in particles(23, 40):
            px = (x * ctx.w + math.sin(t + ph * 9) * 30 * ctx.s) % ctx.w
            py = (y * ctx.h - t * 60 * z * ctx.s) % ctx.h
            r = 2.5 * ctx.s * (1 + z)
            col = self.option_colors[int(ph * 4)]
            d.ellipse((px - r * 3, py - r * 3, px + r * 3, py + r * 3), fill=col + (25,))
            d.ellipse((px - r, py - r, px + r, py + r), fill=col + (200,))

    def card(self, ctx, w, h, label, text, state, index, image=None):
        col = GREEN if state == "correct" else self.option_colors[index % len(self.option_colors)]
        def paint(img, d, W, H, k):
            pad = 22 * ctx.s * k
            d.rounded_rectangle((pad, pad, W - pad, H - pad), radius=18 * ctx.s * k, fill=(6, 40, 20, 225) if state == "correct" else (5, 4, 20, 210), outline=col + (255,), width=int(4 * ctx.s * k))
            d.text((pad + H * 0.32, H / 2), label, font=load_font(FONT_FILES[self.display], int(H * 0.32)), fill=col + (255,), anchor="mm")
            d.line((pad + H * 0.62, H * 0.3, pad + H * 0.62, H * 0.7), fill=col + (160,), width=int(3 * ctx.s * k))
            right = W - pad - H * 0.25
            if state == "correct":
                draw_check(d, W - pad - H * 0.4, H / 2, H * 0.3, col, 6 * ctx.s * k)
                right = W - pad - H * 0.7
            self._card_text(d, k, pad + H * 0.8, pad + 8 * ctx.s * k, right, H - pad - 8 * ctx.s * k, text, ctx, (255, 255, 255), image, img, size=44)
        base = supersample(w, h, paint)
        glow = make_glow(base, col, int(18 * ctx.s), 1.6)
        out = Image.new("RGBA", base.size, (0, 0, 0, 0))
        g = glow.crop((glow.width / 2 - w / 2, glow.height / 2 - h / 2, glow.width / 2 + w / 2, glow.height / 2 + h / 2))
        out.alpha_composite(g)
        out.alpha_composite(base)
        return out

    def question_panel(self, ctx, w, h, text):
        def paint(img, d, W, H, k):
            draw_text(d, (30 * ctx.s * k, 20 * ctx.s * k, W - 30 * ctx.s * k, H - 20 * ctx.s * k), text, self.text_font, 91 * ctx.s * k, 26 * ctx.s * k, (255, 255, 255))
        base = supersample(w, h, paint)
        glow = make_glow(base, self.accent2, int(14 * ctx.s), 1.3)
        out = Image.new("RGBA", base.size, (0, 0, 0, 0))
        out.alpha_composite(glow.crop((glow.width / 2 - w / 2, glow.height / 2 - h / 2, glow.width / 2 + w / 2, glow.height / 2 + h / 2)))
        out.alpha_composite(base)
        return out


class Minimal(Template):
    id = "minimal"
    label = "Minimal Professional"
    description = "Serif headline, quiet charcoal backdrop, thin rules, minimal motion."
    display = "georgia_b"
    text_font = "segoe_sb"
    countdown = "number"
    header_style = "text"
    card_entrance = "fade"
    muted = (161, 161, 170)
    accent = (212, 175, 105)
    accent2 = (212, 175, 105)
    timer_track = (255, 255, 255, 25)

    def background(self, ctx):
        return radial_gradient(ctx.w, ctx.h, (39, 39, 42), (14, 14, 16), 0.5, 0.45)

    def animate(self, frame, ctx, t):
        d = ImageDraw.Draw(frame, "RGBA")
        y = ctx.h * (0.5 + 0.35 * math.sin(t * 0.15))
        d.line((0, y, ctx.w, y), fill=(255, 255, 255, 10), width=max(1, int(ctx.s)))

    def card(self, ctx, w, h, label, text, state, index, image=None):
        col = GREEN if state == "correct" else (255, 255, 255)
        def paint(img, d, W, H, k):
            d.rectangle((0, 0, W, H), fill=(255, 255, 255, 8 if state != "correct" else 18))
            d.line((0, H - 2 * k, W, H - 2 * k), fill=(col if state == "correct" else self.accent) + (255 if state == "correct" else 120,), width=int((4 if state == "correct" else 2) * ctx.s * k))
            d.text((H * 0.28, H / 2), label, font=load_font(FONT_FILES[self.display], int(H * 0.34)), fill=(col if state == "correct" else self.accent) + (255,), anchor="mm")
            right = W - H * 0.2
            if state == "correct":
                draw_check(d, W - H * 0.4, H / 2, H * 0.3, GREEN, 4 * ctx.s * k)
                right = W - H * 0.7
            self._card_text(d, k, H * 0.62, H * 0.12, right, H * 0.88, text, ctx, col, image, img, size=44)
        return supersample(w, h, paint)

    def question_panel(self, ctx, w, h, text):
        def paint(img, d, W, H, k):
            d.line((W * 0.42, 6 * k, W * 0.58, 6 * k), fill=self.accent + (255,), width=int(3 * ctx.s * k))
            draw_text(d, (20 * ctx.s * k, 30 * ctx.s * k, W - 20 * ctx.s * k, H - 10 * ctx.s * k), text, self.display, 86 * ctx.s * k, 26 * ctx.s * k, (250, 250, 250))
        return supersample(w, h, paint)

    def badge(self, ctx, w, h, answer):
        def paint(img, d, W, H, k):
            d.rectangle((0, 0, W, H), fill=(255, 255, 255, 10))
            d.line((0, 0, 0, H), fill=GREEN + (255,), width=int(6 * ctx.s * k))
            f = load_font(FONT_FILES[self.text_font], int(H * 0.2))
            d.text((W / 2, H * 0.28), "Correct answer", font=f, fill=GREEN, anchor="mm")
            draw_text(d, (H * 0.3, H * 0.45, W - H * 0.3, H * 0.92), answer, self.display, H * 0.34, H * 0.2, (255, 255, 255), align="center")
        return supersample(w, h, paint)

    def explanation_panel(self, ctx, w, h, text):
        def paint(img, d, W, H, k):
            d.line((0, 0, W * 0.2, 0), fill=self.accent + (255,), width=int(3 * ctx.s * k))
            draw_text(d, (0, 24 * ctx.s * k, W, H), text, self.text_font, 42 * ctx.s * k, 18 * ctx.s * k, (228, 228, 231), align="center", valign="top")
        return supersample(w, h, paint)


class Cartoon(Template):
    id = "cartoon"
    label = "Cartoon Quiz"
    description = "Sunburst, bouncing shapes, chunky outlined cards, bubble timer."
    display = "poppins_black"
    text_font = "poppins_black"
    countdown = "bubble"
    card_entrance = "pop"
    text_color = (20, 20, 20)
    muted = (60, 40, 20)
    accent = (239, 68, 68)
    accent2 = (59, 130, 246)
    timer_track = (0, 0, 0, 40)
    option_colors = [(255, 107, 107), (77, 171, 247), (255, 212, 59), (105, 219, 124), (204, 93, 232), (255, 146, 43)]

    def background(self, ctx):
        return radial_gradient(ctx.w, ctx.h, (255, 214, 102), (255, 146, 43), 0.5, 0.45)

    def animate(self, frame, ctx, t):
        d = ImageDraw.Draw(frame, "RGBA")
        cx, cy = ctx.w / 2, ctx.h * 0.45
        R = max(ctx.w, ctx.h)
        rot = t * 8
        for i in range(16):
            a0 = math.radians(rot + i * 22.5)
            a1 = math.radians(rot + i * 22.5 + 11)
            d.polygon([(cx, cy), (cx + math.cos(a0) * R, cy + math.sin(a0) * R), (cx + math.cos(a1) * R, cy + math.sin(a1) * R)], fill=(255, 255, 255, 34))
        for i, (x, y, z, vx, ph) in enumerate(particles(31, 12)):
            px = x * ctx.w
            py = y * ctx.h + abs(math.sin(t * (1.5 + z) + ph * 6)) * -40 * ctx.s
            r = (18 + 26 * z) * ctx.s
            col = self.option_colors[i % len(self.option_colors)] + (230,)
            kind = i % 3
            if kind == 0:
                d.ellipse((px - r, py - r, px + r, py + r), fill=col, outline=(0, 0, 0, 255), width=int(4 * ctx.s))
            elif kind == 1:
                a = t * (1 + z) + ph * 6
                pts = [(px + math.cos(a + j * 2.094) * r, py + math.sin(a + j * 2.094) * r) for j in range(3)]
                d.polygon(pts, fill=col, outline=(0, 0, 0, 255))
            else:
                a = -t * (0.8 + z) + ph * 6
                pts = []
                for j in range(10):
                    rr = r if j % 2 == 0 else r * 0.45
                    pts.append((px + math.cos(a + j * math.pi / 5) * rr, py + math.sin(a + j * math.pi / 5) * rr))
                d.polygon(pts, fill=col, outline=(0, 0, 0, 255))

    def card(self, ctx, w, h, label, text, state, index, image=None):
        col = GREEN if state == "correct" else self.option_colors[index % len(self.option_colors)]
        def paint(img, d, W, H, k):
            off = 10 * ctx.s * k
            line = int(6 * ctx.s * k)
            d.rounded_rectangle((off, off, W - 1, H - 1), radius=28 * ctx.s * k, fill=(0, 0, 0, 255))
            d.rounded_rectangle((0, 0, W - 1 - off, H - 1 - off), radius=28 * ctx.s * k, fill=col + (255,), outline=(0, 0, 0, 255), width=line)
            hh = H - off
            r = hh * 0.3
            cx = hh * 0.48
            d.ellipse((cx - r, hh / 2 - r, cx + r, hh / 2 + r), fill=(255, 255, 255, 255), outline=(0, 0, 0, 255), width=line)
            d.text((cx, hh / 2), label, font=load_font(FONT_FILES[self.display], int(r * 1.1)), fill=(0, 0, 0), anchor="mm")
            right = W - off - hh * 0.3
            if state == "correct":
                draw_check(d, W - off - hh * 0.5, hh / 2, hh * 0.45, (255, 255, 255), 10 * ctx.s * k)
                right = W - off - hh * 0.9
            self._card_text(d, k, hh * 0.95, hh * 0.12, right, hh * 0.88, text, ctx, (20, 20, 20), image, img)
        return supersample(w, h, paint)

    def question_panel(self, ctx, w, h, text):
        def paint(img, d, W, H, k):
            off = 12 * ctx.s * k
            tail = 40 * ctx.s * k
            d.rounded_rectangle((off, off, W - 1, H - 1 - tail), radius=48 * ctx.s * k, fill=(0, 0, 0, 255))
            d.rounded_rectangle((0, 0, W - 1 - off, H - 1 - tail - off), radius=48 * ctx.s * k, fill=(255, 255, 255, 255), outline=(0, 0, 0, 255), width=int(6 * ctx.s * k))
            d.polygon([(W * 0.42, H - tail - off - 4 * k), (W * 0.5, H - 1), (W * 0.54, H - tail - off - 4 * k)], fill=(255, 255, 255, 255), outline=(0, 0, 0, 255))
            draw_text(d, (44 * ctx.s * k, 30 * ctx.s * k, W - 54 * ctx.s * k, H - tail - 40 * ctx.s * k), text, self.text_font, 84 * ctx.s * k, 26 * ctx.s * k, (20, 20, 20))
        return supersample(w, h, paint)

    def title_card(self, ctx, w, h, title, subtitle, chip):
        def paint(img, d, W, H, k):
            draw_text(d, (0, 0, W, H * 0.58), title, self.display, 120 * ctx.s * k, 40 * ctx.s * k, (255, 255, 255), stroke=int(10 * ctx.s * k), stroke_fill=(0, 0, 0))
            draw_text(d, (0, H * 0.6, W, H * 0.78), subtitle, self.text_font, 52 * ctx.s * k, 22 * ctx.s * k, (40, 20, 0))
            if chip:
                f = load_font(font_path_for(chip, self.display), int(44 * ctx.s * k))
                cw = f.getlength(chip) + 70 * ctx.s * k
                cy = H * 0.9
                d.rounded_rectangle((W / 2 - cw / 2, cy - 42 * ctx.s * k, W / 2 + cw / 2, cy + 42 * ctx.s * k), radius=42 * ctx.s * k, fill=self.accent + (255,), outline=(0, 0, 0, 255), width=int(6 * ctx.s * k))
                d.text((W / 2, cy), chip, font=f, fill=(255, 255, 255), anchor="mm")
        return supersample(w, h, paint)


class Television(Template):
    id = "tv"
    label = "Premium Television"
    description = "Broadcast stage, sweeping spotlights, gold-trimmed angled bars, digital clock."
    display = "anton"
    text_font = "archivo"
    countdown = "digital"
    accent = (234, 179, 8)
    accent2 = (250, 204, 21)
    muted = (191, 219, 254)

    def background(self, ctx):
        img = vertical_gradient(ctx.w, ctx.h, (2, 6, 40), (10, 30, 100))
        d = ImageDraw.Draw(img, "RGBA")
        floor = ctx.h * 0.78
        d.ellipse((-ctx.w * 0.2, floor, ctx.w * 1.2, ctx.h * 1.25), fill=(59, 130, 246, 50))
        d.ellipse((ctx.w * 0.1, floor + ctx.h * 0.03, ctx.w * 0.9, ctx.h * 1.15), fill=(147, 197, 253, 30))
        return img

    def animate(self, frame, ctx, t):
        d = ImageDraw.Draw(frame, "RGBA")
        for i in range(2):
            sx = ctx.w * (0.5 + 0.45 * math.sin(t * 0.5 + i * math.pi))
            sy = ctx.h * 0.82
            r = ctx.w * 0.28
            d.ellipse((sx - r, sy - r * 0.25, sx + r, sy + r * 0.25), fill=(255, 255, 255, 22))
            d.polygon([(ctx.w * (0.15 + 0.7 * i), 0), (sx - r * 0.6, sy), (sx + r * 0.6, sy)], fill=(255, 255, 255, 10))
        y = (t * 0.25 % 1) * ctx.h
        d.rectangle((0, y, ctx.w, y + 2 * ctx.s), fill=(255, 255, 255, 12))

    def _bar(self, d, W, H, k, ctx, fill, border):
        sl = min(H * 0.35, 70 * ctx.s * k)
        pts = [(sl, 0), (W - sl, 0), (W - 1, H / 2), (W - sl, H - 1), (sl, H - 1), (0, H / 2)]
        d.polygon(pts, fill=fill)
        d.line(pts + [pts[0]], fill=border, width=int(4 * ctx.s * k), joint="curve")

    def card(self, ctx, w, h, label, text, state, index, image=None):
        def paint(img, d, W, H, k):
            fill = (21, 128, 61, 245) if state == "correct" else (8, 20, 70, 240)
            self._bar(d, W, H, k, ctx, fill, (self.accent if state != "correct" else (134, 239, 172)) + (255,))
            d.text((H * 0.6, H / 2), f"{label}:", font=load_font(FONT_FILES[self.display], int(H * 0.4)), fill=self.accent2 if state != "correct" else (255, 255, 255), anchor="lm")
            right = W - H * 0.45
            if state == "correct":
                draw_check(d, W - H * 0.7, H / 2, H * 0.36, (255, 255, 255), 7 * ctx.s * k)
                right = W - H * 1.0
            self._card_text(d, k, H * 1.1, H * 0.14, right, H * 0.86, text, ctx, (255, 255, 255), image, img, size=42)
        return supersample(w, h, paint)

    def question_panel(self, ctx, w, h, text):
        def paint(img, d, W, H, k):
            self._bar(d, W, H, k, ctx, (8, 20, 70, 245), self.accent + (255,))
            d.line((H * 0.3, H * 0.08, W - H * 0.3, H * 0.08), fill=(255, 255, 255, 40), width=int(2 * ctx.s * k))
            inset = min(H * 0.35, 70 * ctx.s * k) + 20 * ctx.s * k
            draw_text(d, (inset, H * 0.12, W - inset, H * 0.88), text, self.text_font, 74 * ctx.s * k, 24 * ctx.s * k, (255, 255, 255))
        return supersample(w, h, paint)


class Chalkboard(Template):
    id = "chalkboard"
    label = "Chalkboard Class"
    description = "Green chalkboard, hand-drawn chalk cards, sketchy timer."
    display = "segoe_print"
    text_font = "segoe_print"
    countdown = "sketch"
    header_style = "text"
    card_entrance = "fade"
    text_color = (245, 245, 238)
    muted = (196, 214, 200)
    accent = (255, 224, 102)
    accent2 = (147, 220, 255)
    timer_track = (255, 255, 255, 60)

    def background(self, ctx):
        img = noise_texture(ctx.w, ctx.h, (36, 66, 50), 9, 3)
        d = ImageDraw.Draw(img, "RGBA")
        for i, (x, y, z, vx, ph) in enumerate(particles(41, 9)):
            r = (140 + 220 * z) * ctx.s
            d.ellipse((x * ctx.w - r, y * ctx.h - r * 0.4, x * ctx.w + r, y * ctx.h + r * 0.4), fill=(255, 255, 255, 7))
        b = int(18 * ctx.s)
        d.rectangle((0, 0, ctx.w, b), fill=(120, 78, 44))
        d.rectangle((0, ctx.h - b, ctx.w, ctx.h), fill=(120, 78, 44))
        d.rectangle((0, 0, b, ctx.h), fill=(108, 70, 40))
        d.rectangle((ctx.w - b, 0, ctx.w, ctx.h), fill=(108, 70, 40))
        return img

    def animate(self, frame, ctx, t):
        d = ImageDraw.Draw(frame, "RGBA")
        for x, y, z, vx, ph in particles(43, 30):
            px = x * ctx.w + math.sin(t * 0.7 + ph * 9) * 14 * ctx.s
            py = (y * ctx.h + t * 18 * z * ctx.s) % ctx.h
            r = 1.6 * ctx.s * (1 + z)
            d.ellipse((px - r, py - r, px + r, py + r), fill=(255, 255, 255, int(40 + 60 * z)))

    def card(self, ctx, w, h, label, text, state, index, image=None):
        good = state == "correct"
        ink = (134, 239, 172) if good else (245, 245, 238)
        def paint(img, d, W, H, k):
            if good:
                d.rectangle((6 * k, 6 * k, W - 6 * k, H - 6 * k), fill=(134, 239, 172, 40))
            sketch_rect(d, (6 * k, 6 * k, W - 6 * k, H - 6 * k), ink + (230,), 3 * ctx.s * k, index * 13 + 1, 2.2 * ctx.s * k)
            sketch_ellipse(d, H * 0.5, H / 2, H * 0.27, H * 0.25, (self.accent if not good else ink) + (255,), 3 * ctx.s * k, index * 7 + 2, 1.6 * ctx.s * k)
            d.text((H * 0.5, H / 2), label, font=load_font(FONT_FILES[self.display], int(H * 0.3)), fill=(self.accent if not good else ink), anchor="mm")
            right = W - H * 0.3
            if good:
                draw_check(d, W - H * 0.5, H / 2, H * 0.4, ink, 6 * ctx.s * k)
                right = W - H * 0.85
            self._card_text(d, k, H * 0.9, H * 0.1, right, H * 0.9, text, ctx, ink, image, img, size=44)
        return supersample(w, h, paint)

    def question_panel(self, ctx, w, h, text):
        def paint(img, d, W, H, k):
            used, _ = draw_text(d, (30 * ctx.s * k, 10 * ctx.s * k, W - 30 * ctx.s * k, H - 50 * ctx.s * k), text, self.display, 84 * ctx.s * k, 24 * ctx.s * k, self.text_color)
            y = min(H - 24 * ctx.s * k, (H - 40 * ctx.s * k) / 2 + used / 2 + 24 * ctx.s * k)
            sketch_line(d, [(W * 0.3, y), (W * 0.7, y)], self.accent + (220,), 4 * ctx.s * k, random.Random(5), 2.5 * ctx.s * k)
        return supersample(w, h, paint)


class Terminal(Template):
    id = "terminal"
    label = "Retro Terminal"
    description = "Hacker console, falling code, typed answers, text progress timer."
    display = "consolas_b"
    text_font = "consolas_b"
    countdown = "terminal"
    header_style = "text"
    card_entrance = "wipe"
    text_color = (190, 255, 200)
    muted = (110, 190, 130)
    accent = (57, 255, 20)
    accent2 = (0, 255, 170)
    timer_track = (57, 255, 20, 40)

    def background(self, ctx):
        img = radial_gradient(ctx.w, ctx.h, (6, 30, 12), (0, 4, 1), 0.5, 0.45)
        d = ImageDraw.Draw(img, "RGBA")
        step = max(2, int(4 * ctx.s))
        for y in range(0, ctx.h, step):
            d.line((0, y, ctx.w, y), fill=(0, 0, 0, 70), width=1)
        return img

    def _strips(self, ctx):
        key = (ctx.w, ctx.h)
        cache = getattr(self, "_strip_cache", {})
        if key not in cache:
            rnd = random.Random(9)
            size = max(8, int(26 * ctx.s))
            f = load_font(FONT_FILES["consolas_b"], size)
            strips = []
            for _ in range(8):
                n = rnd.randint(10, 22)
                im = Image.new("RGBA", (size, n * size), (0, 0, 0, 0))
                d = ImageDraw.Draw(im)
                for j in range(n):
                    a = int(25 + 150 * (j / n) ** 2)
                    d.text((size / 2, j * size + size / 2), rnd.choice("01ABCDEF<>{}#$%&*+=?"), font=f, fill=(57, 255, 20, a), anchor="mm")
                strips.append(im)
            cache[key] = strips
            self._strip_cache = cache
        return cache[key]

    def animate(self, frame, ctx, t):
        strips = self._strips(ctx)
        cols = 22
        for i, (x, y, z, vx, ph) in enumerate(particles(57, cols)):
            st = strips[i % len(strips)]
            span = ctx.h + st.height
            py = (y * span + t * (90 + 160 * z) * ctx.s) % span - st.height
            paste(frame, st, x * ctx.w, py, 0.45 + 0.35 * z)
        d = ImageDraw.Draw(frame, "RGBA")
        yy = (t * 0.3 % 1) * ctx.h
        d.rectangle((0, yy, ctx.w, yy + 3 * ctx.s), fill=(57, 255, 20, 18))

    def card(self, ctx, w, h, label, text, state, index, image=None):
        good = state == "correct"
        def paint(img, d, W, H, k):
            d.rectangle((0, 0, W - 1, H - 1), fill=(57, 255, 20, 235) if good else (0, 16, 4, 225), outline=self.accent + (255,), width=int(3 * ctx.s * k))
            ink = (0, 20, 4) if good else self.text_color
            d.text((H * 0.22, H / 2), f"[{label}]", font=load_font(FONT_FILES[self.display], int(H * 0.32)), fill=ink, anchor="lm")
            right = W - H * 0.25
            if good:
                d.text((W - H * 0.25, H / 2), "OK", font=load_font(FONT_FILES[self.display], int(H * 0.3)), fill=ink, anchor="rm")
                right = W - H * 0.85
            self._card_text(d, k, H * 1.05, H * 0.12, right, H * 0.88, text, ctx, ink, image, img, size=42)
        return supersample(w, h, paint)

    def question_panel(self, ctx, w, h, text):
        def paint(img, d, W, H, k):
            d.rectangle((0, 0, W - 1, H - 1), fill=(0, 10, 2, 200), outline=self.accent + (180,), width=int(2 * ctx.s * k))
            d.rectangle((0, 0, W - 1, 44 * ctx.s * k), fill=self.accent + (220,))
            d.text((16 * ctx.s * k, 22 * ctx.s * k), "C:\\QUIZ> run question.exe", font=load_font(FONT_FILES[self.display], int(24 * ctx.s * k)), fill=(0, 20, 4), anchor="lm")
            draw_text(d, (34 * ctx.s * k, 64 * ctx.s * k, W - 34 * ctx.s * k, H - 24 * ctx.s * k), "> " + text, self.text_font, 72 * ctx.s * k, 22 * ctx.s * k, self.text_color)
        return supersample(w, h, paint)

    def badge(self, ctx, w, h, answer):
        def paint(img, d, W, H, k):
            d.rectangle((0, 0, W - 1, H - 1), fill=self.accent + (255,))
            f = load_font(FONT_FILES[self.display], int(H * 0.22))
            d.text((W / 2, H * 0.3), "ACCESS GRANTED", font=f, fill=(0, 40, 8), anchor="mm")
            draw_text(d, (H * 0.3, H * 0.45, W - H * 0.3, H * 0.95), answer, self.text_font, H * 0.36, H * 0.2, (0, 20, 4), align="center")
        return supersample(w, h, paint)


class Notebook(Template):
    id = "notebook"
    label = "Notebook Doodle"
    description = "Lined paper, sticky-note answers, red-pen reveal."
    display = "inkfree"
    text_font = "comic_b"
    countdown = "sketch"
    header_style = "text"
    card_entrance = "pop"
    text_color = (30, 41, 59)
    muted = (71, 85, 105)
    accent = (220, 38, 38)
    accent2 = (37, 99, 235)
    timer_track = (30, 41, 59, 50)
    option_colors = [(254, 240, 138), (251, 207, 232), (191, 219, 254), (187, 247, 208), (233, 213, 255), (254, 215, 170)]

    def background(self, ctx):
        img = noise_texture(ctx.w, ctx.h, (252, 249, 238), 5, 8)
        d = ImageDraw.Draw(img, "RGBA")
        gap = int(58 * ctx.s)
        for y in range(int(130 * ctx.s), ctx.h, gap):
            d.line((0, y, ctx.w, y), fill=(96, 165, 250, 90), width=max(1, int(2 * ctx.s)))
        mx = int(70 * ctx.s)
        d.line((mx, 0, mx, ctx.h), fill=(239, 68, 68, 140), width=max(1, int(3 * ctx.s)))
        for fy in (0.2, 0.5, 0.8):
            r = 14 * ctx.s
            d.ellipse((mx * 0.45 - r, ctx.h * fy - r, mx * 0.45 + r, ctx.h * fy + r), fill=(226, 222, 210))
        return img

    def animate(self, frame, ctx, t):
        d = ImageDraw.Draw(frame, "RGBA")
        cx, cy, r = ctx.w - 80 * ctx.s, ctx.h - 90 * ctx.s, 34 * ctx.s
        a = t * 0.8
        pts = [(cx + math.cos(a + j * math.pi / 5) * (r if j % 2 == 0 else r * 0.45), cy + math.sin(a + j * math.pi / 5) * (r if j % 2 == 0 else r * 0.45)) for j in range(11)]
        d.line(pts, fill=(37, 99, 235, 160), width=max(1, int(3 * ctx.s)), joint="curve")
        sx, sy = 110 * ctx.s, ctx.h - 90 * ctx.s
        spiral = [(sx + math.cos(i * 0.35 + t) * i * 1.6 * ctx.s, sy + math.sin(i * 0.35 + t) * i * 1.6 * ctx.s) for i in range(40)]
        d.line(spiral, fill=(220, 38, 38, 120), width=max(1, int(3 * ctx.s)), joint="curve")

    def card(self, ctx, w, h, label, text, state, index, image=None):
        good = state == "correct"
        col = (187, 247, 208) if good else self.option_colors[index % len(self.option_colors)]
        def paint(img, d, W, H, k):
            sh = 8 * ctx.s * k
            m = 10 * ctx.s * k
            d.rectangle((m + sh, m + sh, W - m + sh * 0.3, H - m + sh * 0.3), fill=(0, 0, 0, 40))
            d.rectangle((m, m, W - m - sh, H - m - sh), fill=col + (255,))
            d.rectangle((W / 2 - 60 * ctx.s * k, m - 6 * ctx.s * k, W / 2 + 60 * ctx.s * k, m + 16 * ctx.s * k), fill=(255, 255, 255, 140))
            hh = H - m - sh
            d.text((m + hh * 0.42, (m + hh) / 2 + m / 2), label, font=load_font(FONT_FILES["comic_b"], int(hh * 0.34)), fill=self.text_color, anchor="mm")
            right = W - m - sh - hh * 0.3
            if good:
                sketch_ellipse(d, m + hh * 0.42, (m + hh) / 2 + m / 2, hh * 0.3, hh * 0.28, self.accent + (255,), 4 * ctx.s * k, index + 3, 1.6 * ctx.s * k, 1.1)
                draw_check(d, W - m - sh - hh * 0.5, (m + hh) / 2 + m / 2, hh * 0.42, self.accent, 7 * ctx.s * k)
                right = W - m - sh - hh * 0.9
            self._card_text(d, k, m + hh * 0.85, m + hh * 0.12, right, hh * 0.92, text, ctx, self.text_color, image, img, size=44)
        base = supersample(w, h, paint)
        return base.rotate((-1 if index % 2 else 1) * 0.8, resample=Image.BICUBIC, expand=False)

    def question_panel(self, ctx, w, h, text):
        def paint(img, d, W, H, k):
            used, _ = draw_text(d, (40 * ctx.s * k, 10 * ctx.s * k, W - 40 * ctx.s * k, H - 40 * ctx.s * k), text, self.text_font, 79 * ctx.s * k, 24 * ctx.s * k, self.text_color)
            y = min(H - 16 * ctx.s * k, (H - 30 * ctx.s * k) / 2 + used / 2 + 18 * ctx.s * k)
            sketch_line(d, [(W * 0.2, y), (W * 0.8, y)], self.accent + (200,), 4 * ctx.s * k, random.Random(3), 3 * ctx.s * k)
        return supersample(w, h, paint)

    def explanation_panel(self, ctx, w, h, text):
        def paint(img, d, W, H, k):
            d.rectangle((0, 0, W, H), fill=(255, 255, 255, 235))
            sketch_rect(d, (4 * k, 4 * k, W - 4 * k, H - 4 * k), self.accent2 + (200,), 3 * ctx.s * k, 11, 1.8 * ctx.s * k)
            d.text((W / 2, 26 * ctx.s * k), "Why?", font=load_font(FONT_FILES[self.display], int(36 * ctx.s * k)), fill=self.accent2, anchor="mt")
            draw_text(d, (30 * ctx.s * k, 80 * ctx.s * k, W - 30 * ctx.s * k, H - 24 * ctx.s * k), text, self.text_font, 40 * ctx.s * k, 18 * ctx.s * k, self.text_color, align="center", valign="top")
        return supersample(w, h, paint)


class Aurora(Template):
    id = "aurora"
    label = "Aurora Glass"
    description = "Flowing aurora light, frosted glass cards, soft ring timer."
    display = "poppins_xb"
    text_font = "poppins_xb"
    countdown = "ring"
    header_style = "pill"
    card_entrance = "fade"
    accent = (139, 92, 246)
    accent2 = (45, 212, 191)
    muted = (203, 213, 225)

    def _blobs(self, sw, sh):
        key = (sw, sh)
        cache = getattr(self, "_blob_cache", {})
        if key not in cache:
            blobs = []
            for col in ((45, 212, 191), (139, 92, 246), (236, 72, 153), (59, 130, 246)):
                size = int(max(sw, sh) * 0.9)
                m = Image.new("L", (size, size), 0)
                ImageDraw.Draw(m).ellipse((size * 0.2, size * 0.2, size * 0.8, size * 0.8), fill=210)
                m = m.filter(ImageFilter.GaussianBlur(size * 0.12))
                b = Image.new("RGBA", (size, size), col + (0,))
                b.putalpha(m)
                blobs.append(b)
            cache[key] = blobs
            self._blob_cache = cache
        return cache[key]

    def background(self, ctx):
        return Image.new("RGB", (ctx.w, ctx.h), (8, 10, 32))

    def animate(self, frame, ctx, t):
        sw, sh = max(2, ctx.w // 6), max(2, ctx.h // 6)
        small = Image.new("RGBA", (sw, sh), (8, 10, 32, 255))
        for i, b in enumerate(self._blobs(sw, sh)):
            x = sw * (0.5 + 0.42 * math.sin(t * (0.13 + i * 0.04) + i * 1.7)) - b.width / 2
            y = sh * (0.5 + 0.42 * math.cos(t * (0.11 + i * 0.05) + i * 2.3)) - b.height / 2
            small.alpha_composite(b, (int(x), int(y))) if x >= 0 and y >= 0 else paste(small, b, x, y)
        frame.paste(small.convert("RGB").resize((ctx.w, ctx.h), Image.BILINEAR))

    def card(self, ctx, w, h, label, text, state, index, image=None):
        good = state == "correct"
        def paint(img, d, W, H, k):
            d.rounded_rectangle((0, 0, W - 1, H - 1), radius=H * 0.3, fill=(34, 197, 94, 150) if good else (255, 255, 255, 34), outline=(187, 247, 208, 255) if good else (255, 255, 255, 110), width=int(2.5 * ctx.s * k))
            d.line((H * 0.4, 3 * k, W - H * 0.4, 3 * k), fill=(255, 255, 255, 90), width=int(2 * k))
            r = H * 0.3
            d.ellipse((H * 0.5 - r, H / 2 - r, H * 0.5 + r, H / 2 + r), fill=(255, 255, 255, 230 if good else 60))
            d.text((H * 0.5, H / 2), label, font=load_font(FONT_FILES[self.display], int(r * 1.05)), fill=GREEN_DEEP if good else (255, 255, 255), anchor="mm")
            right = W - H * 0.35
            if good:
                draw_check(d, W - H * 0.5, H / 2, H * 0.38, (255, 255, 255), 6 * ctx.s * k)
                right = W - H * 0.85
            self._card_text(d, k, H * 0.95, H * 0.12, right, H * 0.88, text, ctx, (255, 255, 255), image, img, size=44)
        return supersample(w, h, paint)

    def question_panel(self, ctx, w, h, text):
        def paint(img, d, W, H, k):
            d.rounded_rectangle((0, 0, W - 1, H - 1), radius=44 * ctx.s * k, fill=(255, 255, 255, 30), outline=(255, 255, 255, 100), width=int(2.5 * ctx.s * k))
            draw_text(d, (44 * ctx.s * k, 30 * ctx.s * k, W - 44 * ctx.s * k, H - 30 * ctx.s * k), text, self.text_font, 86 * ctx.s * k, 26 * ctx.s * k, (255, 255, 255))
        return supersample(w, h, paint)


class Arcade(Template):
    id = "arcade"
    label = "Retro Arcade"
    description = "Pixel scanlines, 8-bit colors, chunky blocks with hard shadows."
    display = "archivo"
    text_font = "archivo"
    countdown = "digital"
    header_style = "pill"
    card_entrance = "pop"
    accent = (255, 0, 128)
    accent2 = (255, 214, 0)
    muted = (170, 170, 210)
    option_colors = [(0, 200, 255), (255, 0, 128), (255, 214, 0), (0, 230, 118), (170, 0, 255), (255, 120, 0)]

    def background(self, ctx):
        img = Image.new("RGB", (ctx.w, ctx.h), (10, 8, 26))
        d = ImageDraw.Draw(img, "RGBA")
        px = max(4, int(40 * ctx.s))
        rnd = random.Random(4)
        for _ in range(70):
            x, y = rnd.randrange(0, ctx.w // px + 1) * px, rnd.randrange(0, ctx.h // px + 1) * px
            d.rectangle((x, y, x + px, y + px), fill=rnd.choice(self.option_colors) + (26,))
        step = max(3, int(6 * ctx.s))
        for y in range(0, ctx.h, step):
            d.line((0, y, ctx.w, y), fill=(0, 0, 0, 80), width=max(1, step // 2))
        return img

    def animate(self, frame, ctx, t):
        d = ImageDraw.Draw(frame, "RGBA")
        px = max(2, int(16 * ctx.s))
        for x, y, z, vx, ph in particles(21, 16):
            gy = int((y * ctx.h + t * 140 * z * ctx.s) % ctx.h) // px * px
            gx = int(x * ctx.w) // px * px
            d.rectangle((gx, gy, gx + px, gy + px), fill=self.option_colors[int(ph * 6) % 6] + (int(80 + 110 * z),))

    def card(self, ctx, w, h, label, text, state, index, image=None):
        good = state == "correct"
        col = GREEN if good else self.option_colors[index % len(self.option_colors)]
        def paint(img, d, W, H, k):
            sh = 10 * ctx.s * k
            hh = H - sh
            d.rectangle((sh, sh, W, H), fill=(0, 0, 0, 255))
            d.rectangle((0, 0, W - sh, hh), fill=(20, 16, 48, 255), outline=col + (255,), width=int(6 * ctx.s * k))
            d.rectangle((0, 0, hh, hh), fill=col + (255,))
            d.text((hh / 2, hh / 2), label, font=load_font(FONT_FILES[self.display], int(hh * 0.42)), fill=(10, 8, 26), anchor="mm")
            right = W - sh - hh * 0.3
            if good:
                draw_check(d, W - sh - hh * 0.5, hh / 2, hh * 0.42, (255, 255, 255), 7 * ctx.s * k)
                right = W - sh - hh * 0.9
            self._card_text(d, k, hh * 1.2, hh * 0.12, right, hh * 0.88, text, ctx, (255, 255, 255), image, img, size=40)
        return supersample(w, h, paint)

    def question_panel(self, ctx, w, h, text):
        def paint(img, d, W, H, k):
            d.rectangle((0, 0, W - 1, H - 1), fill=(0, 0, 0, 175), outline=self.accent2 + (255,), width=int(6 * ctx.s * k))
            c = 22 * ctx.s * k
            for x, y in ((0, 0), (W - c, 0), (0, H - c), (W - c, H - c)):
                d.rectangle((x, y, x + c, y + c), fill=self.accent + (255,))
            draw_text(d, (44 * ctx.s * k, 30 * ctx.s * k, W - 44 * ctx.s * k, H - 30 * ctx.s * k), text, self.text_font, 79 * ctx.s * k, 24 * ctx.s * k, (255, 255, 255))
        return supersample(w, h, paint)


class Synthwave(Template):
    id = "synthwave"
    label = "Synthwave Sunset"
    description = "Striped retro sun, glowing horizon grid rolling toward you."
    display = "anton"
    text_font = "poppins_xb"
    countdown = "segments"
    header_style = "pill"
    card_entrance = "wipe"
    accent = (236, 72, 153)
    accent2 = (34, 211, 238)
    muted = (251, 207, 232)

    def _hz(self, ctx):
        return int(ctx.h * 0.62)

    def background(self, ctx):
        hz = self._hz(ctx)
        img = vertical_gradient(ctx.w, ctx.h, (24, 6, 58), (255, 94, 120))
        r = int(ctx.w * 0.3)
        sun = vertical_gradient(2 * r, 2 * r, (255, 230, 90), (255, 60, 150))
        mask = Image.new("L", (2 * r, 2 * r), 0)
        md = ImageDraw.Draw(mask)
        md.ellipse((0, 0, 2 * r - 1, 2 * r - 1), fill=255)
        for i in range(7):
            y = int(r * (1.0 + i * 0.14))
            md.rectangle((0, y, 2 * r, y + max(1, int(r * 0.02 * (i + 1)))), fill=0)
        img.paste(sun, (ctx.w // 2 - r, hz - int(r * 1.25)), mask)
        d = ImageDraw.Draw(img, "RGBA")
        d.rectangle((0, hz, ctx.w, ctx.h), fill=(18, 4, 40))
        for i in range(-14, 15):
            d.line((ctx.w / 2 + i * ctx.w * 0.03, hz, ctx.w / 2 + i * ctx.w * 0.22, ctx.h), fill=(236, 72, 153, 150), width=max(1, int(2 * ctx.s)))
        d.line((0, hz, ctx.w, hz), fill=(255, 200, 240, 255), width=max(1, int(4 * ctx.s)))
        return img

    def animate(self, frame, ctx, t):
        d = ImageDraw.Draw(frame, "RGBA")
        hz = self._hz(ctx)
        for j in range(10):
            p = ((j + t * 0.8) % 10) / 10
            y = hz + (ctx.h - hz) * p * p
            d.line((0, y, ctx.w, y), fill=(236, 72, 153, int(60 + 150 * p)), width=max(1, int((1 + 3 * p) * ctx.s)))

    def card(self, ctx, w, h, label, text, state, index, image=None):
        good = state == "correct"
        def paint(img, d, W, H, k):
            d.rounded_rectangle((0, 0, W - 1, H - 1), radius=H * 0.18, fill=(34, 197, 94, 220) if good else (24, 6, 58, 215),
                                outline=((187, 247, 208) if good else self.accent) + (255,), width=int(4 * ctx.s * k))
            d.line((H * 0.2, H - 6 * ctx.s * k, W - H * 0.2, H - 6 * ctx.s * k), fill=self.accent2 + (200,), width=int(3 * ctx.s * k))
            d.text((H * 0.5, H / 2), label, font=load_font(FONT_FILES[self.display], int(H * 0.42)), fill=(255, 255, 255) if good else self.accent2, anchor="mm")
            right = W - H * 0.35
            if good:
                draw_check(d, W - H * 0.5, H / 2, H * 0.4, (255, 255, 255), 7 * ctx.s * k)
                right = W - H * 0.85
            self._card_text(d, k, H * 0.95, H * 0.12, right, H * 0.88, text, ctx, (255, 255, 255), image, img, size=44)
        return supersample(w, h, paint)

    def question_panel(self, ctx, w, h, text):
        def paint(img, d, W, H, k):
            d.rounded_rectangle((0, 0, W - 1, H - 1), radius=30 * ctx.s * k, fill=(24, 6, 58, 190), outline=self.accent2 + (255,), width=int(3 * ctx.s * k))
            draw_text(d, (40 * ctx.s * k, 30 * ctx.s * k, W - 40 * ctx.s * k, H - 30 * ctx.s * k), text, self.text_font, 86 * ctx.s * k, 26 * ctx.s * k,
                      (255, 255, 255), stroke=int(3 * ctx.s * k), stroke_fill=self.accent + (160,))
        return supersample(w, h, paint)


class Comic(Template):
    id = "comic"
    label = "Comic Pop"
    description = "Halftone dots, speech-bubble question, bold inked panels."
    display = "anton"
    text_font = "comic_b"
    countdown = "bubble"
    header_style = "pill"
    card_entrance = "pop"
    text_color = (15, 15, 15)
    muted = (60, 40, 0)
    accent = (220, 38, 38)
    accent2 = (37, 99, 235)
    timer_track = (0, 0, 0, 50)
    option_colors = [(56, 189, 248), (244, 114, 182), (163, 230, 53), (251, 146, 60), (192, 132, 252), (250, 204, 21)]

    def background(self, ctx):
        img = Image.new("RGB", (ctx.w, ctx.h), (255, 214, 10))
        d = ImageDraw.Draw(img, "RGBA")
        cx, cy = ctx.w / 2, ctx.h * 0.42
        for i in range(24):
            a0, a1 = i * math.tau / 24, (i + 0.5) * math.tau / 24
            ln = max(ctx.w, ctx.h)
            d.polygon([(cx, cy), (cx + math.cos(a0) * ln, cy + math.sin(a0) * ln), (cx + math.cos(a1) * ln, cy + math.sin(a1) * ln)], fill=(255, 240, 120, 120))
        gap = max(6, int(28 * ctx.s))
        for gy in range(0, ctx.h + gap, gap):
            for gx in range((gy // gap % 2) * gap // 2, ctx.w + gap, gap):
                r = gap * 0.18 * (0.4 + 0.6 * math.hypot(gx - cx, gy - cy) / max(ctx.w, ctx.h))
                d.ellipse((gx - r, gy - r, gx + r, gy + r), fill=(230, 90, 20, 110))
        return img

    def animate(self, frame, ctx, t):
        d = ImageDraw.Draw(frame, "RGBA")
        for i, (fx, fy) in enumerate(((0.12, 0.9), (0.88, 0.1))):
            cx, cy = ctx.w * fx, ctx.h * fy
            r = (60 + 8 * math.sin(t * 3 + i)) * ctx.s
            pts = [(cx + math.cos(j * math.pi / 8 + t * 0.4) * (r if j % 2 == 0 else r * 0.55),
                    cy + math.sin(j * math.pi / 8 + t * 0.4) * (r if j % 2 == 0 else r * 0.55)) for j in range(16)]
            d.polygon(pts, fill=(255, 255, 255, 230), outline=(0, 0, 0, 255), width=max(1, int(4 * ctx.s)))

    def card(self, ctx, w, h, label, text, state, index, image=None):
        good = state == "correct"
        col = (134, 239, 172) if good else (255, 255, 255)
        def paint(img, d, W, H, k):
            sh = 10 * ctx.s * k
            ow = int(6 * ctx.s * k)
            hh = H - sh
            d.rounded_rectangle((sh, sh, W, H), radius=hh * 0.2, fill=(0, 0, 0, 255))
            d.rounded_rectangle((0, 0, W - sh, hh), radius=hh * 0.2, fill=col + (255,), outline=(0, 0, 0, 255), width=ow)
            r = hh * 0.32
            d.ellipse((hh * 0.5 - r, hh / 2 - r, hh * 0.5 + r, hh / 2 + r), fill=self.option_colors[index % len(self.option_colors)] + (255,), outline=(0, 0, 0, 255), width=ow)
            d.text((hh * 0.5, hh / 2), label, font=load_font(FONT_FILES[self.display], int(r * 1.1)), fill=(0, 0, 0), anchor="mm")
            right = W - sh - hh * 0.3
            if good:
                draw_check(d, W - sh - hh * 0.5, hh / 2, hh * 0.42, (0, 0, 0), 8 * ctx.s * k)
                right = W - sh - hh * 0.9
            self._card_text(d, k, hh * 0.95, hh * 0.12, right, hh * 0.88, text, ctx, (0, 0, 0), image, img, size=44)
        return supersample(w, h, paint)

    def question_panel(self, ctx, w, h, text):
        def paint(img, d, W, H, k):
            ow = int(6 * ctx.s * k)
            tail = 40 * ctx.s * k
            d.polygon([(W * 0.2, H - tail - ow), (W * 0.16, H - 2), (W * 0.32, H - tail - ow)], fill=(255, 255, 255, 255), outline=(0, 0, 0, 255), width=ow)
            d.rounded_rectangle((0, 0, W - 1, H - tail), radius=(H - tail) * 0.3, fill=(255, 255, 255, 255), outline=(0, 0, 0, 255), width=ow)
            d.rectangle((W * 0.2 + ow, H - tail - ow * 2, W * 0.32 - ow, H - tail + ow), fill=(255, 255, 255, 255))
            draw_text(d, (44 * ctx.s * k, 24 * ctx.s * k, W - 44 * ctx.s * k, H - tail - 24 * ctx.s * k), text, self.text_font, 79 * ctx.s * k, 24 * ctx.s * k, (0, 0, 0))
        return supersample(w, h, paint)


class Newspaper(Template):
    id = "newspaper"
    label = "Morning Paper"
    description = "Newsprint, serif headlines, ruled columns and a news ticker."
    display = "georgia_b"
    text_font = "georgia_b"
    countdown = "number"
    header_style = "text"
    card_entrance = "fade"
    text_color = (20, 20, 20)
    muted = (90, 84, 72)
    accent = (170, 20, 20)
    accent2 = (40, 40, 40)
    timer_track = (20, 20, 20, 40)

    def background(self, ctx):
        img = noise_texture(ctx.w, ctx.h, (244, 238, 224), 6, 13)
        d = ImageDraw.Draw(img, "RGBA")
        m = 40 * ctx.s
        for y, wd in ((60 * ctx.s, 6), (74 * ctx.s, 2)):
            d.line((m, y, ctx.w - m, y), fill=(20, 20, 20, 220), width=max(1, int(wd * ctx.s)))
        for i in range(1, 4):
            x = ctx.w * i / 4
            d.line((x, 100 * ctx.s, x, ctx.h - 100 * ctx.s), fill=(20, 20, 20, 25), width=max(1, int(2 * ctx.s)))
        for y in range(int(120 * ctx.s), int(ctx.h - 120 * ctx.s), max(4, int(22 * ctx.s))):
            d.line((m, y, ctx.w - m, y), fill=(20, 20, 20, 10), width=max(1, int(6 * ctx.s)))
        return img

    def animate(self, frame, ctx, t):
        d = ImageDraw.Draw(frame, "RGBA")
        bh = 56 * ctx.s
        y0 = ctx.h - bh
        d.rectangle((0, y0, ctx.w, ctx.h), fill=(20, 20, 20, 235))
        f = load_font(FONT_FILES[self.display], int(bh * 0.5))
        msg = "BREAKING  •  QUIZ TIME  •  TEST YOUR KNOWLEDGE  •  "
        tw = f.getlength(msg)
        x = -((t * 120 * ctx.s) % tw)
        while x < ctx.w:
            d.text((x, y0 + bh / 2), msg, font=f, fill=(244, 238, 224), anchor="lm")
            x += tw

    def card(self, ctx, w, h, label, text, state, index, image=None):
        good = state == "correct"
        def paint(img, d, W, H, k):
            d.rectangle((0, 0, W - 1, H - 1), fill=(220, 252, 231, 255) if good else (255, 252, 244, 255),
                        outline=(GREEN_DEEP if good else (20, 20, 20)) + (255,), width=int((5 if good else 3) * ctx.s * k))
            d.rectangle((0, 0, H, H - 1), fill=(GREEN_DEEP if good else (20, 20, 20)) + (255,))
            d.text((H / 2, H / 2), label, font=load_font(FONT_FILES[self.display], int(H * 0.46)), fill=(255, 255, 255), anchor="mm")
            right = W - H * 0.3
            if good:
                draw_check(d, W - H * 0.5, H / 2, H * 0.4, GREEN_DEEP, 7 * ctx.s * k)
                right = W - H * 0.85
            self._card_text(d, k, H * 1.25, H * 0.12, right, H * 0.88, text, ctx, (20, 20, 20), image, img, size=42)
        return supersample(w, h, paint)

    def question_panel(self, ctx, w, h, text):
        def paint(img, d, W, H, k):
            d.line((0, 6 * ctx.s * k, W, 6 * ctx.s * k), fill=(20, 20, 20, 255), width=int(5 * ctx.s * k))
            d.line((0, H - 6 * ctx.s * k, W, H - 6 * ctx.s * k), fill=(20, 20, 20, 255), width=int(2 * ctx.s * k))
            draw_text(d, (20 * ctx.s * k, 30 * ctx.s * k, W - 20 * ctx.s * k, H - 30 * ctx.s * k), text, self.display, 89 * ctx.s * k, 26 * ctx.s * k, (20, 20, 20))
        return supersample(w, h, paint)

    def explanation_panel(self, ctx, w, h, text):
        def paint(img, d, W, H, k):
            d.rectangle((0, 0, W, H), fill=(255, 252, 244, 245), outline=(20, 20, 20, 255), width=int(3 * ctx.s * k))
            d.text((W / 2, 26 * ctx.s * k), "THE STORY", font=load_font(FONT_FILES[self.display], int(32 * ctx.s * k)), fill=self.accent, anchor="mt")
            draw_text(d, (30 * ctx.s * k, 80 * ctx.s * k, W - 30 * ctx.s * k, H - 24 * ctx.s * k), text, self.text_font, 40 * ctx.s * k, 18 * ctx.s * k, (20, 20, 20), align="center", valign="top")
        return supersample(w, h, paint)


class Space(Template):
    id = "space"
    label = "Deep Space"
    description = "Twinkling stars, ringed planet, shooting stars, cosmic glass cards."
    display = "poppins_black"
    text_font = "poppins_xb"
    countdown = "ring"
    header_style = "pill"
    card_entrance = "fade"
    accent = (124, 58, 237)
    accent2 = (56, 189, 248)
    muted = (186, 200, 235)

    def background(self, ctx):
        img = radial_gradient(ctx.w, ctx.h, (28, 30, 90), (2, 3, 14), 0.3, 0.3)
        d = ImageDraw.Draw(img, "RGBA")
        for x, y, z, vx, ph in particles(31, 160):
            r = 1.6 * ctx.s * z
            d.ellipse((x * ctx.w - r, y * ctx.h - r, x * ctx.w + r, y * ctx.h + r), fill=(255, 255, 255, int(60 + 120 * z)))
        cx, cy, r = ctx.w * 0.85, ctx.h * 0.86, ctx.w * 0.26
        d.ellipse((cx - r * 1.9, cy - r * 0.45, cx + r * 1.9, cy + r * 0.45), outline=(196, 181, 253, 150), width=max(1, int(8 * ctx.s)))
        planet = vertical_gradient(int(2 * r), int(2 * r), (167, 139, 250), (49, 46, 129))
        mask = Image.new("L", planet.size, 0)
        ImageDraw.Draw(mask).ellipse((0, 0, planet.width - 1, planet.height - 1), fill=255)
        img.paste(planet, (int(cx - r), int(cy - r)), mask)
        d.arc((cx - r * 1.9, cy - r * 0.45, cx + r * 1.9, cy + r * 0.45), 0, 180, fill=(196, 181, 253, 200), width=max(1, int(8 * ctx.s)))
        return img

    def animate(self, frame, ctx, t):
        d = ImageDraw.Draw(frame, "RGBA")
        for x, y, z, vx, ph in particles(32, 30):
            tw = math.sin(t * (2 + 3 * z) + ph * 9) ** 2
            r = (1.5 + 3 * tw) * ctx.s
            px, py = x * ctx.w, y * ctx.h * 0.75
            d.line((px - r * 2, py, px + r * 2, py), fill=(255, 255, 255, int(200 * tw)), width=max(1, int(ctx.s)))
            d.line((px, py - r * 2, px, py + r * 2), fill=(255, 255, 255, int(200 * tw)), width=max(1, int(ctx.s)))
        p = (t % 4.0) / 1.2
        if p < 1:
            sx, sy = ctx.w * (1.1 - p * 1.2), ctx.h * (0.05 + p * 0.3)
            d.line((sx, sy, sx + 160 * ctx.s, sy - 40 * ctx.s), fill=(255, 255, 255, int(230 * (1 - p))), width=max(1, int(3 * ctx.s)))

    def card(self, ctx, w, h, label, text, state, index, image=None):
        good = state == "correct"
        def paint(img, d, W, H, k):
            d.rounded_rectangle((0, 0, W - 1, H - 1), radius=H * 0.22, fill=(22, 163, 74, 225) if good else (12, 16, 48, 215),
                                outline=((134, 239, 172) if good else self.accent2) + (255,), width=int(3 * ctx.s * k))
            r = H * 0.3
            d.ellipse((H * 0.5 - r, H / 2 - r, H * 0.5 + r, H / 2 + r), outline=((255, 255, 255) if good else self.accent2) + (255,), width=int(4 * ctx.s * k))
            d.text((H * 0.5, H / 2), label, font=load_font(FONT_FILES[self.display], int(r * 1.0)), fill=(255, 255, 255), anchor="mm")
            right = W - H * 0.35
            if good:
                draw_check(d, W - H * 0.5, H / 2, H * 0.4, (255, 255, 255), 7 * ctx.s * k)
                right = W - H * 0.85
            self._card_text(d, k, H * 0.95, H * 0.12, right, H * 0.88, text, ctx, (255, 255, 255), image, img, size=44)
        return supersample(w, h, paint)

    def question_panel(self, ctx, w, h, text):
        def paint(img, d, W, H, k):
            d.rounded_rectangle((0, 0, W - 1, H - 1), radius=40 * ctx.s * k, fill=(12, 16, 48, 170), outline=self.accent + (255,), width=int(3 * ctx.s * k))
            draw_text(d, (40 * ctx.s * k, 30 * ctx.s * k, W - 40 * ctx.s * k, H - 30 * ctx.s * k), text, self.text_font, 86 * ctx.s * k, 26 * ctx.s * k, (255, 255, 255))
        return supersample(w, h, paint)


class Ocean(Template):
    id = "ocean"
    label = "Ocean Deep"
    description = "Underwater light rays, rising bubbles, smooth pebble cards."
    display = "poppins_black"
    text_font = "poppins_xb"
    countdown = "ring"
    header_style = "pill"
    card_entrance = "fade"
    accent = (6, 148, 189)
    accent2 = (250, 204, 21)
    muted = (186, 230, 253)

    def background(self, ctx):
        img = vertical_gradient(ctx.w, ctx.h, (14, 165, 233), (8, 30, 60))
        d = ImageDraw.Draw(img, "RGBA")
        for i in range(7):
            x = ctx.w * (0.05 + i * 0.16)
            d.polygon([(x, 0), (x + ctx.w * 0.08, 0), (x + ctx.w * 0.25, ctx.h), (x + ctx.w * 0.12, ctx.h)], fill=(255, 255, 255, 14))
        sy = ctx.h * 0.93
        for i in range(-1, 12):
            x = ctx.w * i / 10
            d.ellipse((x - ctx.w * 0.09, sy - ctx.h * 0.03, x + ctx.w * 0.09, sy + ctx.h * 0.1), fill=(214, 186, 128, 120))
        return img

    def animate(self, frame, ctx, t):
        d = ImageDraw.Draw(frame, "RGBA")
        for x, y, z, vx, ph in particles(41, 24):
            r = (6 + 14 * z) * ctx.s
            px = x * ctx.w + math.sin(t * 1.5 + ph * 8) * 14 * ctx.s
            py = ctx.h - ((y * ctx.h + t * 90 * z * ctx.s) % (ctx.h + 2 * r)) + r
            d.ellipse((px - r, py - r, px + r, py + r), outline=(255, 255, 255, int(90 + 90 * z)), width=max(1, int(2 * ctx.s)))
            d.ellipse((px - r * 0.45, py - r * 0.55, px - r * 0.15, py - r * 0.25), fill=(255, 255, 255, 140))
        wave = [(x, 30 * ctx.s + math.sin(x / (90 * ctx.s) + t * 1.4) * 12 * ctx.s) for x in range(0, ctx.w + 20, max(4, int(20 * ctx.s)))]
        d.line(wave, fill=(255, 255, 255, 70), width=max(1, int(4 * ctx.s)))

    def card(self, ctx, w, h, label, text, state, index, image=None):
        good = state == "correct"
        ink = (8, 47, 73)
        def paint(img, d, W, H, k):
            d.rounded_rectangle((0, 0, W - 1, H - 1), radius=H * 0.5, fill=(187, 247, 208, 250) if good else (255, 255, 255, 235))
            r = H * 0.34
            d.ellipse((H * 0.5 - r, H / 2 - r, H * 0.5 + r, H / 2 + r), fill=(GREEN if good else self.accent) + (255,))
            d.text((H * 0.5, H / 2), label, font=load_font(FONT_FILES[self.display], int(r * 1.05)), fill=(255, 255, 255), anchor="mm")
            right = W - H * 0.45
            if good:
                draw_check(d, W - H * 0.55, H / 2, H * 0.4, GREEN_DEEP, 7 * ctx.s * k)
                right = W - H * 0.9
            self._card_text(d, k, H * 0.98, H * 0.12, right, H * 0.88, text, ctx, ink, image, img, size=44)
        return supersample(w, h, paint)

    def question_panel(self, ctx, w, h, text):
        def paint(img, d, W, H, k):
            d.rounded_rectangle((0, 0, W - 1, H - 1), radius=50 * ctx.s * k, fill=(8, 47, 73, 150), outline=(255, 255, 255, 120), width=int(3 * ctx.s * k))
            draw_text(d, (44 * ctx.s * k, 30 * ctx.s * k, W - 44 * ctx.s * k, H - 30 * ctx.s * k), text, self.text_font, 86 * ctx.s * k, 26 * ctx.s * k, (255, 255, 255))
        return supersample(w, h, paint)


class Luxury(Template):
    id = "luxury"
    label = "Black & Gold"
    description = "Velvet black, fine gold frames, serif type, slow shimmer."
    display = "georgia_b"
    text_font = "georgia_b"
    countdown = "number"
    header_style = "text"
    card_entrance = "fade"
    accent = (212, 175, 55)
    accent2 = (240, 208, 110)
    muted = (190, 170, 120)
    timer_track = (212, 175, 55, 50)
    GOLD = (212, 175, 55)

    def background(self, ctx):
        img = radial_gradient(ctx.w, ctx.h, (38, 32, 22), (4, 4, 4), 0.5, 0.35)
        d = ImageDraw.Draw(img, "RGBA")
        m = 28 * ctx.s
        d.rectangle((m, m, ctx.w - m, ctx.h - m), outline=self.GOLD + (160,), width=max(1, int(2 * ctx.s)))
        d.rectangle((m * 1.5, m * 1.5, ctx.w - m * 1.5, ctx.h - m * 1.5), outline=self.GOLD + (70,), width=max(1, int(ctx.s)))
        return img

    def animate(self, frame, ctx, t):
        d = ImageDraw.Draw(frame, "RGBA")
        p = (t % 6.0) / 6.0
        x = -ctx.w * 0.5 + p * ctx.w * 2
        band = ctx.w * 0.12
        d.polygon([(x, 0), (x + band, 0), (x + band - ctx.h * 0.4, ctx.h), (x - ctx.h * 0.4, ctx.h)], fill=(255, 230, 160, 12))
        for xx, y, z, vx, ph in particles(51, 18):
            a = math.sin(t * 1.2 + ph * 9) ** 6
            if a < 0.05:
                continue
            px, py, r = xx * ctx.w, y * ctx.h, (3 + 6 * a) * ctx.s
            d.polygon([(px, py - r * 2), (px + r * 0.4, py), (px, py + r * 2), (px - r * 0.4, py)], fill=self.accent2 + (int(220 * a),))
            d.polygon([(px - r * 2, py), (px, py + r * 0.4), (px + r * 2, py), (px, py - r * 0.4)], fill=self.accent2 + (int(220 * a),))

    def card(self, ctx, w, h, label, text, state, index, image=None):
        good = state == "correct"
        def paint(img, d, W, H, k):
            g = 6 * ctx.s * k
            d.rectangle((0, 0, W - 1, H - 1), fill=self.GOLD + (255,) if good else (10, 9, 6, 225), outline=self.GOLD + (255,), width=int(2.5 * ctx.s * k))
            d.rectangle((g, g, W - 1 - g, H - 1 - g), outline=((20, 16, 6) if good else self.GOLD) + (150,), width=int(1.2 * ctx.s * k))
            ink = (20, 16, 6) if good else self.accent2
            d.text((H * 0.5, H / 2), label, font=load_font(FONT_FILES[self.display], int(H * 0.42)), fill=ink, anchor="mm")
            d.line((H * 0.92, H * 0.25, H * 0.92, H * 0.75), fill=ink + (160,), width=int(1.5 * ctx.s * k))
            right = W - H * 0.35
            if good:
                draw_check(d, W - H * 0.5, H / 2, H * 0.38, (20, 16, 6), 6 * ctx.s * k)
                right = W - H * 0.85
            self._card_text(d, k, H * 1.1, H * 0.12, right, H * 0.88, text, ctx, (20, 16, 6) if good else (245, 238, 220), image, img, size=42)
        return supersample(w, h, paint)

    def question_panel(self, ctx, w, h, text):
        def paint(img, d, W, H, k):
            y = 8 * ctx.s * k
            for yy in (y, H - y):
                d.line((W * 0.25, yy, W * 0.75, yy), fill=self.GOLD + (255,), width=int(2 * ctx.s * k))
                d.polygon([(W / 2, yy - 9 * ctx.s * k), (W / 2 + 9 * ctx.s * k, yy), (W / 2, yy + 9 * ctx.s * k), (W / 2 - 9 * ctx.s * k, yy)], fill=self.GOLD + (255,))
            draw_text(d, (30 * ctx.s * k, 34 * ctx.s * k, W - 30 * ctx.s * k, H - 34 * ctx.s * k), text, self.display, 84 * ctx.s * k, 26 * ctx.s * k, (250, 244, 228))
        return supersample(w, h, paint)

    def badge(self, ctx, w, h, answer):
        def paint(img, d, W, H, k):
            d.rectangle((0, 0, W, H), fill=(10, 9, 6, 240), outline=self.GOLD + (255,), width=int(3 * ctx.s * k))
            d.text((W / 2, H * 0.28), "THE ANSWER", font=load_font(FONT_FILES[self.display], int(H * 0.2)), fill=self.GOLD, anchor="mm")
            draw_text(d, (H * 0.3, H * 0.42, W - H * 0.3, H * 0.92), answer, self.text_font, H * 0.34, H * 0.2, (250, 244, 228))
        return supersample(w, h, paint)


class Stadium(Template):
    id = "stadium"
    label = "Stadium Scoreboard"
    description = "Striped pitch, floodlight flares, LED scoreboard answers."
    display = "anton"
    text_font = "archivo"
    countdown = "digital"
    header_style = "pill"
    card_entrance = "slide"
    accent = (220, 38, 38)
    accent2 = (250, 204, 21)
    muted = (220, 252, 231)

    def background(self, ctx):
        img = Image.new("RGB", (ctx.w, ctx.h), (22, 101, 52))
        d = ImageDraw.Draw(img, "RGBA")
        band = max(2, int(ctx.h / 12))
        for i in range(0, 12, 2):
            d.rectangle((0, i * band, ctx.w, (i + 1) * band), fill=(21, 128, 61))
        lw = max(1, int(5 * ctx.s))
        m = 30 * ctx.s
        d.rectangle((m, m, ctx.w - m, ctx.h - m), outline=(255, 255, 255, 130), width=lw)
        d.line((m, ctx.h / 2, ctx.w - m, ctx.h / 2), fill=(255, 255, 255, 130), width=lw)
        r = min(ctx.w, ctx.h) * 0.18
        d.ellipse((ctx.w / 2 - r, ctx.h / 2 - r, ctx.w / 2 + r, ctx.h / 2 + r), outline=(255, 255, 255, 130), width=lw)
        vertical = vertical_gradient(1, 256, (0, 0, 0), (255, 255, 255)).convert("L").resize((ctx.w, ctx.h))
        img.paste(Image.new("RGB", (ctx.w, ctx.h), (5, 20, 10)), (0, 0), vertical.point(lambda v: int(150 * (1 - v / 255) ** 2)))
        return img

    def animate(self, frame, ctx, t):
        d = ImageDraw.Draw(frame, "RGBA")
        for i, fx in enumerate((0.08, 0.92)):
            a = 0.6 + 0.4 * math.sin(t * 2.2 + i * 1.3)
            cx, cy = ctx.w * fx, 20 * ctx.s
            for j in range(4):
                rr = (30 + j * 34) * ctx.s
                d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), fill=(255, 255, 220, int(40 * a / (j + 1))))
            for j in range(3):
                px = cx + (j - 1) * 22 * ctx.s
                d.ellipse((px - 8 * ctx.s, cy - 8 * ctx.s, px + 8 * ctx.s, cy + 8 * ctx.s), fill=(255, 255, 240, int(255 * a)))

    def card(self, ctx, w, h, label, text, state, index, image=None):
        good = state == "correct"
        def paint(img, d, W, H, k):
            d.rectangle((0, 0, W - 1, H - 1), fill=(15, 15, 15, 240), outline=((134, 239, 172) if good else (80, 80, 80)) + (255,), width=int(4 * ctx.s * k))
            d.rectangle((0, 0, H * 1.05, H - 1), fill=(GREEN if good else self.accent2) + (255,))
            d.text((H * 0.52, H / 2), label, font=load_font(FONT_FILES[self.display], int(H * 0.56)), fill=(15, 15, 15), anchor="mm")
            dot = 3 * ctx.s * k
            for x in range(int(H * 1.2), int(W - 10 * k), int(14 * ctx.s * k)):
                d.ellipse((x - dot, 6 * ctx.s * k, x + dot, 6 * ctx.s * k + dot * 2), fill=(250, 204, 21, 90))
            right = W - H * 0.35
            if good:
                draw_check(d, W - H * 0.5, H / 2, H * 0.4, (134, 239, 172), 7 * ctx.s * k)
                right = W - H * 0.85
            self._card_text(d, k, H * 1.3, H * 0.16, right, H * 0.88, text.upper(), ctx, (255, 255, 255), image, img, size=40)
        return supersample(w, h, paint)

    def question_panel(self, ctx, w, h, text):
        def paint(img, d, W, H, k):
            d.rectangle((0, 0, W - 1, H - 1), fill=(15, 15, 15, 225), outline=self.accent2 + (255,), width=int(5 * ctx.s * k))
            d.rectangle((0, 0, W, 14 * ctx.s * k), fill=self.accent + (255,))
            draw_text(d, (40 * ctx.s * k, 40 * ctx.s * k, W - 40 * ctx.s * k, H - 30 * ctx.s * k), text, self.text_font, 79 * ctx.s * k, 24 * ctx.s * k, (255, 255, 255))
        return supersample(w, h, paint)


class Candy(Template):
    id = "candy"
    label = "Candy Pastel"
    description = "Soft pastel gradient, floating hearts, bouncy jelly pills."
    display = "poppins_black"
    text_font = "poppins_xb"
    countdown = "bubble"
    header_style = "pill"
    card_entrance = "pop"
    text_color = (88, 28, 135)
    muted = (157, 92, 160)
    accent = (236, 72, 153)
    accent2 = (139, 92, 246)
    timer_track = (88, 28, 135, 40)
    option_colors = [(251, 207, 232), (186, 230, 253), (217, 249, 157), (254, 215, 170), (221, 214, 254), (167, 243, 208)]

    def background(self, ctx):
        return vertical_gradient(ctx.w, ctx.h, (255, 222, 238), (214, 244, 250))

    def animate(self, frame, ctx, t):
        d = ImageDraw.Draw(frame, "RGBA")
        for x, y, z, vx, ph in particles(61, 16):
            r = (10 + 22 * z) * ctx.s
            px = x * ctx.w + math.sin(t * 0.9 + ph * 7) * 30 * ctx.s
            py = ctx.h - ((y * ctx.h + t * 50 * z * ctx.s) % (ctx.h + 3 * r)) + r
            col = self.option_colors[int(ph * 6) % 6]
            if int(ph * 10) % 2:
                d.ellipse((px - r, py - r, px + r, py + r), fill=col + (170,))
            else:
                d.ellipse((px - r, py - r * 0.6, px, py + r * 0.3), fill=(244, 114, 182, 150))
                d.ellipse((px, py - r * 0.6, px + r, py + r * 0.3), fill=(244, 114, 182, 150))
                d.polygon([(px - r * 0.95, py), (px + r * 0.95, py), (px, py + r * 1.1)], fill=(244, 114, 182, 150))

    def card(self, ctx, w, h, label, text, state, index, image=None):
        good = state == "correct"
        col = (134, 239, 172) if good else self.option_colors[index % len(self.option_colors)]
        def paint(img, d, W, H, k):
            sh = 8 * ctx.s * k
            hh = H - sh
            d.rounded_rectangle((0, sh, W, H), radius=hh * 0.5, fill=tuple(int(c * 0.82) for c in col) + (255,))
            d.rounded_rectangle((0, 0, W, hh), radius=hh * 0.5, fill=col + (255,), outline=(255, 255, 255, 255), width=int(4 * ctx.s * k))
            d.rounded_rectangle((hh * 0.4, hh * 0.12, W - hh * 0.4, hh * 0.24), radius=hh * 0.06, fill=(255, 255, 255, 110))
            r = hh * 0.32
            d.ellipse((hh * 0.5 - r, hh / 2 - r, hh * 0.5 + r, hh / 2 + r), fill=(255, 255, 255, 255))
            d.text((hh * 0.5, hh / 2), label, font=load_font(FONT_FILES[self.display], int(r * 1.05)), fill=self.accent, anchor="mm")
            right = W - hh * 0.45
            if good:
                draw_check(d, W - hh * 0.55, hh / 2, hh * 0.4, GREEN_DEEP, 7 * ctx.s * k)
                right = W - hh * 0.9
            self._card_text(d, k, hh * 0.98, hh * 0.14, right, hh * 0.9, text, ctx, self.text_color, image, img, size=44)
        return supersample(w, h, paint)

    def question_panel(self, ctx, w, h, text):
        def paint(img, d, W, H, k):
            d.rounded_rectangle((0, 0, W - 1, H - 1), radius=56 * ctx.s * k, fill=(255, 255, 255, 215), outline=(251, 207, 232, 255), width=int(6 * ctx.s * k))
            draw_text(d, (44 * ctx.s * k, 30 * ctx.s * k, W - 44 * ctx.s * k, H - 30 * ctx.s * k), text, self.text_font, 84 * ctx.s * k, 26 * ctx.s * k, self.text_color)
        return supersample(w, h, paint)

    def explanation_panel(self, ctx, w, h, text):
        def paint(img, d, W, H, k):
            d.rounded_rectangle((0, 0, W, H), radius=36 * ctx.s * k, fill=(255, 255, 255, 235), outline=self.accent2 + (255,), width=int(3 * ctx.s * k))
            d.text((W / 2, 26 * ctx.s * k), "WHY?", font=load_font(FONT_FILES[self.display], int(34 * ctx.s * k)), fill=self.accent, anchor="mt")
            draw_text(d, (30 * ctx.s * k, 80 * ctx.s * k, W - 30 * ctx.s * k, H - 24 * ctx.s * k), text, self.text_font, 40 * ctx.s * k, 18 * ctx.s * k, self.text_color, align="center", valign="top")
        return supersample(w, h, paint)


class Blueprint(Template):
    id = "blueprint"
    label = "Blueprint"
    description = "Engineering grid, white line-work, scanning crosshair."
    display = "archivo"
    text_font = "segoe_b"
    countdown = "bar"
    header_style = "text"
    card_entrance = "wipe"
    accent = (255, 255, 255)
    accent2 = (125, 211, 252)
    muted = (191, 219, 254)

    def background(self, ctx):
        img = Image.new("RGB", (ctx.w, ctx.h), (18, 64, 140))
        d = ImageDraw.Draw(img, "RGBA")
        fine = max(4, int(27 * ctx.s))
        for i, x in enumerate(range(0, ctx.w, fine)):
            d.line((x, 0, x, ctx.h), fill=(255, 255, 255, 60 if i % 5 == 0 else 22), width=max(1, int(ctx.s * (2 if i % 5 == 0 else 1))))
        for i, y in enumerate(range(0, ctx.h, fine)):
            d.line((0, y, ctx.w, y), fill=(255, 255, 255, 60 if i % 5 == 0 else 22), width=max(1, int(ctx.s * (2 if i % 5 == 0 else 1))))
        cx, cy, r = ctx.w * 0.82, ctx.h * 0.88, ctx.w * 0.12
        d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(255, 255, 255, 90), width=max(1, int(2 * ctx.s)))
        d.rectangle((ctx.w * 0.06, ctx.h * 0.84, ctx.w * 0.4, ctx.h * 0.95), outline=(255, 255, 255, 90), width=max(1, int(2 * ctx.s)))
        return img

    def animate(self, frame, ctx, t):
        d = ImageDraw.Draw(frame, "RGBA")
        y = (t * 0.12 % 1.0) * ctx.h
        d.line((0, y, ctx.w, y), fill=(125, 211, 252, 120), width=max(1, int(3 * ctx.s)))
        cx, cy, r = ctx.w * 0.82, ctx.h * 0.88, ctx.w * 0.12
        a = t * 0.8
        d.line((cx, cy, cx + math.cos(a) * r, cy + math.sin(a) * r), fill=(255, 255, 255, 200), width=max(1, int(3 * ctx.s)))
        d.line((cx - r * 1.2, cy, cx + r * 1.2, cy), fill=(255, 255, 255, 60), width=max(1, int(ctx.s)))
        d.line((cx, cy - r * 1.2, cx, cy + r * 1.2), fill=(255, 255, 255, 60), width=max(1, int(ctx.s)))

    def card(self, ctx, w, h, label, text, state, index, image=None):
        good = state == "correct"
        def paint(img, d, W, H, k):
            lw = int(3 * ctx.s * k)
            d.rectangle((0, 0, W - 1, H - 1), fill=(22, 163, 74, 200) if good else (18, 64, 140, 215))
            c = H * 0.25
            for (x, y, sx, sy) in ((0, 0, 1, 1), (W - 1, 0, -1, 1), (0, H - 1, 1, -1), (W - 1, H - 1, -1, -1)):
                d.line((x, y, x + c * sx, y), fill=(255, 255, 255, 255), width=lw)
                d.line((x, y, x, y + c * sy), fill=(255, 255, 255, 255), width=lw)
            d.rectangle((0, 0, W - 1, H - 1), outline=(255, 255, 255, 90), width=int(1.2 * ctx.s * k))
            d.text((H * 0.5, H / 2), label, font=load_font(FONT_FILES["consolas_b"], int(H * 0.44)), fill=(255, 255, 255), anchor="mm")
            d.line((H * 0.95, H * 0.2, H * 0.95, H * 0.8), fill=(255, 255, 255, 120), width=int(1.5 * ctx.s * k))
            right = W - H * 0.35
            if good:
                draw_check(d, W - H * 0.5, H / 2, H * 0.4, (255, 255, 255), 6 * ctx.s * k)
                right = W - H * 0.85
            self._card_text(d, k, H * 1.15, H * 0.12, right, H * 0.88, text, ctx, (255, 255, 255), image, img, size=42)
        return supersample(w, h, paint)

    def question_panel(self, ctx, w, h, text):
        def paint(img, d, W, H, k):
            d.rectangle((0, 0, W - 1, H - 1), fill=(10, 40, 100, 170), outline=(255, 255, 255, 200), width=int(2 * ctx.s * k))
            f = load_font(FONT_FILES["consolas_b"], int(22 * ctx.s * k))
            d.text((16 * ctx.s * k, 12 * ctx.s * k), "FIG. Q", font=f, fill=self.accent2, anchor="lt")
            draw_text(d, (40 * ctx.s * k, 40 * ctx.s * k, W - 40 * ctx.s * k, H - 30 * ctx.s * k), text, self.text_font, 84 * ctx.s * k, 26 * ctx.s * k, (255, 255, 255))
        return supersample(w, h, paint)


TEMPLATES = {cls.id: cls() for cls in (Notebook, GameShow, Knowledge, Neon, Minimal, Cartoon, Television, Chalkboard, Terminal, Aurora,
                                    Arcade, Synthwave, Comic, Newspaper, Space, Ocean, Luxury, Stadium, Candy, Blueprint)}
TEMPLATE_GROUPS = {"game_show": "bold", "neon": "bold", "tv": "bold", "terminal": "bold", "knowledge": "clean", "minimal": "clean",
                   "aurora": "clean", "cartoon": "playful", "chalkboard": "playful", "notebook": "playful",
                   "arcade": "bold", "synthwave": "bold", "space": "bold", "stadium": "bold", "newspaper": "clean", "luxury": "clean",
                   "blueprint": "clean", "comic": "playful", "ocean": "playful", "candy": "playful"}
COUNTDOWN_STYLES = ("template", "ring", "number", "bar", "digital", "segments", "bubble", "sketch", "terminal")
REVEAL_STYLES = ("glow", "pulse", "stamp", "confetti")
TRANSITION_STYLES = ("slide", "fade", "zoom")


def get_template(template_id: str) -> Template:
    if str(template_id).startswith("cx_"):
        from .creators import load_template
        tpl = load_template(template_id)
        if tpl is not None:
            return tpl
    if str(template_id).startswith("mz_"):
        from .riddles import RIDDLES
        if template_id in RIDDLES:
            return RIDDLES[template_id]
    return TEMPLATES.get(template_id) or TEMPLATES["game_show"]


def list_templates() -> List[Dict[str, Any]]:
    return [{"id": t.id, "label": t.label, "description": t.description, "countdown": t.countdown, "group": TEMPLATE_GROUPS.get(t.id, "bold")} for t in TEMPLATES.values()]
