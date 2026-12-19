import math
from typing import Any, Dict

from PIL import Image, ImageDraw, ImageFilter

from core.visual_style import contrast_ratio, readable_ink

from .templates import (
    FONT_FILES, GREEN, GREEN_DEEP, RED, Template, draw_check, draw_text, fit_text, load_font, noise_texture, particles, paste, radial_gradient,
    supersample, vertical_gradient,
)

WHITE = (255, 255, 255)
INK = (24, 26, 33)
RAINBOW = ((239, 68, 68), (245, 159, 0), (34, 160, 90), (124, 58, 237), (14, 165, 233), (236, 72, 153))


class Studio(Template):
    def __init__(self, id: str, label: str, description: str, group: str, cfg: Dict[str, Any]):
        self.id, self.label, self.description, self.group = id, label, description, group
        self.cfg = cfg
        self.display = cfg.get("display", "poppins_black")
        self.text_font = cfg.get("text_font", "poppins_xb")
        self.expl_font = self.text_font
        self.countdown = cfg.get("countdown", "ring")
        self.header_style = cfg.get("header", "pill")
        self.card_entrance = cfg.get("entrance", "slide")
        self.accent, self.accent2 = cfg["accent"], cfg["accent2"]
        dark = cfg.get("dark", True)
        self.text_color = WHITE if dark else INK
        self.muted = (205, 210, 225) if dark else (90, 96, 110)
        self.timer_track = (255, 255, 255, 45) if dark else (0, 0, 0, 35)
        self._bg: Dict[Any, Image.Image] = {}

    def background(self, ctx):
        key = (ctx.w, ctx.h)
        if key not in self._bg:
            self._bg[key] = self._paint_bg(ctx)
        return self._bg[key].copy()

    def _paint_bg(self, ctx) -> Image.Image:
        c1, c2, kind = self.cfg["bg"]
        if kind == "radial":
            img = radial_gradient(ctx.w, ctx.h, c1, c2, 0.5, 0.35).convert("RGB")
        elif kind == "vertical":
            img = vertical_gradient(ctx.w, ctx.h, c1, c2).convert("RGB")
        else:
            img = Image.new("RGB", (ctx.w, ctx.h), c1)
        motif, tint = self.cfg.get("motif", "none"), self.cfg.get("motif_color", WHITE + (18,))
        d = ImageDraw.Draw(img, "RGBA")
        step = max(10, int(64 * ctx.s))
        lw = max(1, int(2 * ctx.s))
        if motif == "dots":
            for y in range(step // 2, ctx.h, step):
                for x in range((y // step % 2) * step // 2, ctx.w + step, step):
                    r = 4 * ctx.s
                    d.ellipse((x - r, y - r, x + r, y + r), fill=tint)
        elif motif == "diag":
            for x in range(-ctx.h, ctx.w, step * 2):
                d.polygon([(x, 0), (x + step, 0), (x + step + ctx.h, ctx.h), (x + ctx.h, ctx.h)], fill=tint)
        elif motif == "grid":
            for x in range(0, ctx.w, step):
                d.line((x, 0, x, ctx.h), fill=tint, width=lw)
            for y in range(0, ctx.h, step):
                d.line((0, y, ctx.w, y), fill=tint, width=lw)
        elif motif == "rings":
            cx, cy = ctx.w / 2, ctx.h * 0.35
            for i in range(1, 16):
                r = i * step * 1.4
                d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=tint, width=max(1, int(3 * ctx.s)))
        elif motif == "waves":
            for j in range(0, ctx.h + step, int(step * 1.5)):
                pts = [(x, j + math.sin(x / (step * 1.6)) * step * 0.35) for x in range(0, ctx.w + 8, 8)]
                d.line(pts, fill=tint, width=max(1, int(4 * ctx.s)))
        elif motif in ("confetti", "blobs"):
            for i, (x, y, z, vx, ph) in enumerate(particles(17, 22 if motif == "confetti" else 7)):
                px, py = x * ctx.w, y * ctx.h
                if motif == "blobs":
                    r = (160 + 220 * z) * ctx.s
                    d.ellipse((px - r, py - r, px + r, py + r), fill=tint)
                else:
                    a, r = ph * math.tau, (10 + 14 * z) * ctx.s
                    col = RAINBOW[i % len(RAINBOW)] + (tint[3],)
                    d.polygon([(px + math.cos(a + j * math.pi / 2) * r * (1 if j % 2 == 0 else 0.4),
                                py + math.sin(a + j * math.pi / 2) * r * (1 if j % 2 == 0 else 0.4)) for j in range(4)], fill=col)
        return img

    def header(self, frame, ctx, box, number, total, alpha):
        if alpha <= 0.01:
            return
        x0, y0, x1, y1 = box
        layer = Image.new("RGBA", (int(x1 - x0), int(y1 - y0)), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer, "RGBA")
        hh = layer.height
        f = load_font(FONT_FILES[self.display], int(hh * 0.42))
        label = f"QUESTION {number:02d}"
        tw = f.getlength(label)
        d.rounded_rectangle((0, hh * 0.12, tw + hh * 0.7, hh * 0.88), radius=hh * 0.38, fill=self.accent + (255,))
        d.text((hh * 0.35, hh * 0.5), label, font=f, fill=readable_ink(self.accent), anchor="lm")
        f2 = load_font(FONT_FILES[self.display], int(hh * 0.34))
        count = f"{number} / {total}"
        d.text((layer.width, hh * 0.5), count, font=f2, fill=self.text_color, anchor="rm")
        bar_w = layer.width * 0.34
        bx = layer.width - bar_w - f2.getlength(count) - hh * 0.3
        d.rounded_rectangle((bx, hh * 0.44, bx + bar_w, hh * 0.58), radius=hh * 0.07, fill=self.timer_track)
        d.rounded_rectangle((bx, hh * 0.44, bx + bar_w * number / max(1, total), hh * 0.58), radius=hh * 0.07, fill=self.accent + (255,))
        paste(frame, layer, x0, y0, alpha)

    def _chip(self, index: int):
        chips = self.cfg["card"]["chips"]
        return chips[index % len(chips)] if isinstance(chips[0], tuple) else chips

    def card(self, ctx, w, h, label, text, state, index, image=None):
        c = self.cfg["card"]
        good = state == "correct"
        fill = GREEN if good else c["fill"]
        ink = WHITE if good else c["text"]
        chip = WHITE if good else self._chip(index)
        chip_ink = GREEN_DEEP if good else c.get("chip_text", WHITE)
        shape = c.get("shape", "round")

        def paint(img, d, W, H, k):
            u = ctx.s * k
            depth = 8 * u if c.get("depth") else 0
            hh = H - depth
            r = {"pill": hh / 2, "square": hh * 0.1, "tab": hh * 0.16}.get(shape, hh * 0.24)
            if depth:
                shade = c.get("depth_color") or tuple(int(v * 0.7) for v in fill)
                d.rounded_rectangle((0, depth, W - 1, H - 1), radius=r, fill=(GREEN_DEEP if good else shade) + (255,))
            ol = c.get("outline")
            if shape == "tab":
                d.rounded_rectangle((0, 0, W - 1, hh - 1), radius=r, fill=chip + (255,))
                d.rounded_rectangle((hh * 0.95, 0, W - 1, hh - 1), radius=r, fill=fill + (255,))
                d.rectangle((hh * 0.95, 0, hh * 0.95 + r, hh - 1), fill=fill + (255,))
                if ol and not good:
                    d.rounded_rectangle((0, 0, W - 1, hh - 1), radius=r, outline=ol + (255,), width=max(1, int(3 * u)))
                d.text((hh * 0.475, hh / 2), label, font=load_font(FONT_FILES[self.display], int(hh * 0.46)), fill=chip_ink, anchor="mm")
                x0 = hh * 1.2
            else:
                d.rounded_rectangle((0, 0, W - 1, hh - 1), radius=r, fill=fill + (255,),
                                    outline=(ol + (255,)) if ol and not good else None, width=max(1, int(c.get("outline_width", 3) * u)))
                cr = hh * 0.31
                cx = hh * 0.5
                if shape == "square":
                    d.rounded_rectangle((cx - cr, hh / 2 - cr, cx + cr, hh / 2 + cr), radius=cr * 0.25, fill=chip + (255,))
                else:
                    d.ellipse((cx - cr, hh / 2 - cr, cx + cr, hh / 2 + cr), fill=chip + (255,))
                d.text((cx, hh / 2), label, font=load_font(FONT_FILES[self.display], int(cr * 1.15)), fill=chip_ink, anchor="mm")
                x0 = hh * 0.98
            right = W - hh * 0.35
            if good:
                draw_check(d, W - hh * 0.5, hh / 2, hh * 0.4, WHITE, 7 * u)
                right = W - hh * 0.85
            self._card_text(d, k, x0, hh * 0.12, right, hh * 0.88, text, ctx, ink, image, img, size=50)
        return supersample(w, h, paint)

    def question_panel(self, ctx, w, h, text):
        p = self.cfg["panel"]

        def paint(img, d, W, H, k):
            u = ctx.s * k
            style = p.get("style", "card")
            pad = 40 * u
            if style != "plain":
                depth = 10 * u if p.get("depth") else 0
                if depth:
                    d.rounded_rectangle((0, depth, W - 1, H - 1), radius=34 * u, fill=tuple(int(v * 0.7) for v in p["fill"]) + (255,))
                d.rounded_rectangle((0, 0, W - 1, H - 1 - depth), radius=34 * u, fill=p["fill"] + (255,),
                                    outline=(p["outline"] + (255,)) if p.get("outline") else None, width=max(1, int(p.get("outline_width", 4) * u)))
                if style == "bar":
                    d.rounded_rectangle((W * 0.38, 0, W * 0.62, 12 * u), radius=6 * u, fill=self.accent + (255,))
                H -= depth
            else:
                pad = 16 * u
                d.rounded_rectangle((W * 0.42, 0, W * 0.58, 8 * u), radius=4 * u, fill=self.accent + (255,))
            draw_text(d, (pad, 26 * u, W - pad, H - 22 * u), text, self.text_font, 104 * u, 30 * u, p["text"], spacing=1.1)
        return supersample(w, h, paint)

    def explanation_panel(self, ctx, w, h, text):
        p = self.cfg["panel"]
        fill = p["fill"] if p.get("style") != "plain" else ((22, 24, 32) if self.text_color == WHITE else (255, 255, 255))
        ink = p["text"] if p.get("style") != "plain" else self.text_color

        def paint(img, d, W, H, k):
            u = ctx.s * k
            d.rounded_rectangle((0, 0, W - 1, H - 1), radius=28 * u, fill=fill + (245,), outline=self.accent + (255,), width=max(1, int(4 * u)))
            title = self.accent if contrast_ratio(self.accent, fill) >= 3 else ink
            d.text((W / 2, 26 * u), "DID YOU KNOW?", font=load_font(FONT_FILES[self.display], int(40 * u)), fill=title, anchor="mt")
            draw_text(d, (40 * u, 100 * u, W - 40 * u, H - 24 * u), text, self.expl_font, self.expl_size * u, 30 * u, ink, align="center", valign="top")
        return supersample(w, h, paint)


class Whiteboard(Template):
    id, label, group = "whiteboard", "Whiteboard Class", "clean"
    description = "Plaster wall, coloured numbered question, red marker underline, radio answers and a picture on the side. Long 16:9 quizzes."
    display = text_font = expl_font = "segoe_b"
    countdown, card_entrance, side_list = "template", "fade", True
    text_color, muted, accent, accent2 = INK, (90, 96, 110), (214, 51, 132), (214, 51, 132)
    timer_track = (0, 0, 0, 30)
    INKS = ((124, 58, 237), (21, 128, 61), (29, 78, 216), (194, 65, 12), (190, 24, 93))

    def __init__(self):
        self._bg: Dict[Any, Image.Image] = {}

    def background(self, ctx):
        key = (ctx.w, ctx.h)
        if key not in self._bg:
            self._bg[key] = noise_texture(ctx.w, ctx.h, (224, 222, 216), 16, 7).filter(ImageFilter.GaussianBlur(max(1, 2 * ctx.s)))
        return self._bg[key].copy()

    def header(self, frame, ctx, box, number, total, alpha):
        return None

    def question_panel(self, ctx, w, h, text):
        n = getattr(ctx, "number", 1)
        text = f"{n}. {text}"
        ink = self.INKS[(n - 1) % len(self.INKS)]

        def paint(img, d, W, H, k):
            u = ctx.s * k
            font, lines, line_h = fit_text(text, self.text_font, W, H - 30 * u, 64 * u, 30 * u, 1.2)
            for j, line in enumerate(lines):
                d.text((0, j * line_h), line, font=font, fill=ink)
            y = len(lines) * line_h + 6 * u
            d.line((0, y, max(font.getlength(x) for x in lines), y), fill=RED + (255,), width=max(1, int(5 * u)))
        return supersample(w, h, paint)

    def card(self, ctx, w, h, label, text, state, index, image=None):
        good = state == "correct"

        def paint(img, d, W, H, k):
            u = ctx.s * k
            r = min(H * 0.2, 20 * u)
            cx, cy = r + 4 * u, H / 2
            d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=RED + (255,), width=max(1, int(4 * u)))
            if good:
                ri = r * 0.55
                d.ellipse((cx - ri, cy - ri, cx + ri, cy + ri), fill=GREEN_DEEP + (255,))
            x0 = cx + r * 2
            if image is not None:
                self._card_text(d, k, x0, H * 0.1, W, H * 0.9, text, ctx, INK, image, img)
            else:
                draw_text(d, (x0, H * 0.1, W, H * 0.9), text, "segoe_sb", min(H * 0.42, 46 * u), 22 * u,
                          (GREEN_DEEP if good else INK), align="left")
        return supersample(w, h, paint)

    def draw_countdown(self, frame, ctx, box, value, frac, t, style, alpha=1.0):
        if style not in ("", "template"):
            return super().draw_countdown(frame, ctx, box, value, frac, t, style, alpha)
        x0, y0, x1, y1 = box
        size = int(min(x1 - x0, y1 - y0, 150 * ctx.s))

        def paint(img, d, W, H, k):
            p = W * 0.06
            d.ellipse((p, p, W - p, H - p), fill=WHITE + (255,), outline=(0, 0, 0, 40), width=max(1, int(W * 0.015)))
            d.arc((p, p, W - p, H - p), -90, -90 + 360 * frac, fill=(RED if value <= 3 else self.accent) + (255,), width=max(1, int(W * 0.05)))
            d.text((W / 2, H / 2), str(value), font=load_font(FONT_FILES[self.display], int(H * 0.42)), fill=INK, anchor="mm")
        paste(frame, supersample(size, size, paint), (x0 + x1) / 2 - size / 2, (y0 + y1) / 2 - size / 2, alpha)


def _s(id, label, description, group, **cfg) -> Studio:
    return Studio(id, label, description, group, cfg)


CLEAN = [
    _s("blitz", "Quiz Blitz", "Royal blue stage, white answer bars, rainbow letters. The classic Shorts quiz look.", "bold",
       bg=((44, 108, 255), (20, 46, 140), "radial"), motif="rings", accent=(255, 196, 0), accent2=(255, 214, 10), countdown="ring", entrance="pop",
       panel={"fill": WHITE, "text": INK, "depth": True}, card={"fill": WHITE, "text": INK, "chips": RAINBOW, "shape": "pill", "depth": True}),
    _s("sunny", "Sunny Trivia", "Sunshine yellow, black outlines, chunky blocks. Loud and friendly.", "playful",
       bg=((255, 212, 59), (252, 196, 25), "vertical"), motif="diag", motif_color=(255, 255, 255, 40), dark=False,
       accent=(20, 20, 20), accent2=(230, 50, 50), countdown="bubble", entrance="pop",
       panel={"fill": WHITE, "text": INK, "outline": INK, "outline_width": 6},
       card={"fill": WHITE, "text": INK, "chips": INK, "shape": "square", "outline": INK, "outline_width": 5, "depth": True, "depth_color": INK}),
    _s("prize_night", "Prize Night", "Midnight navy and gold, glowing timer. Big-money game show feel.", "bold",
       bg=((24, 44, 112), (4, 9, 32), "radial"), motif="rings", motif_color=(245, 197, 66, 14), accent=(245, 197, 66), accent2=(245, 197, 66),
       countdown="digital", entrance="fade",
       panel={"fill": (10, 20, 56), "text": WHITE, "outline": (245, 197, 66)},
       card={"fill": (10, 20, 56), "text": WHITE, "chips": (245, 197, 66), "chip_text": INK, "shape": "pill", "outline": (245, 197, 66)}),
    _s("mint_class", "Mint Class", "Fresh mint paper, white cards, teal letters. Calm and studious.", "clean",
       bg=((236, 252, 245), (195, 250, 232), "vertical"), motif="dots", motif_color=(12, 166, 120, 28), dark=False,
       accent=(12, 166, 120), accent2=(12, 166, 120), countdown="bar", entrance="fade",
       panel={"fill": WHITE, "text": INK, "style": "bar", "outline": (178, 242, 216)},
       card={"fill": WHITE, "text": INK, "chips": (12, 166, 120), "shape": "round", "outline": (178, 242, 216)}),
    _s("coral", "Coral Pop", "Coral-to-pink gradient, soft waves, crisp white answers.", "playful",
       bg=((255, 107, 107), (240, 101, 149), "vertical"), motif="waves", motif_color=(255, 255, 255, 30), accent=(255, 224, 102), accent2=WHITE,
       countdown="ring", entrance="pop",
       panel={"fill": WHITE, "text": INK, "depth": True}, card={"fill": WHITE, "text": INK, "chips": (194, 37, 92), "shape": "pill", "depth": True}),
    _s("grape", "Grape Rush", "Deep purple with confetti and rainbow letter chips.", "bold",
       bg=((124, 74, 240), (60, 20, 140), "radial"), motif="confetti", motif_color=(255, 255, 255, 70), accent=(255, 196, 0), accent2=(56, 217, 169),
       countdown="segments", entrance="pop",
       panel={"fill": WHITE, "text": INK}, card={"fill": WHITE, "text": INK, "chips": RAINBOW, "shape": "round", "depth": True}),
    _s("slate", "Slate Pro", "Dark slate, quiet grid, sky-blue accents. Sharp and modern.", "clean",
       bg=((15, 23, 42), (15, 23, 42), "solid"), motif="grid", motif_color=(148, 163, 184, 14), accent=(56, 189, 248), accent2=(56, 189, 248),
       countdown="ring", entrance="slide",
       panel={"fill": (30, 41, 59), "text": WHITE, "style": "bar"},
       card={"fill": (30, 41, 59), "text": WHITE, "chips": (56, 189, 248), "chip_text": INK, "shape": "round", "outline": (51, 65, 85)}),
    _s("paper_white", "Paper White", "Bright white page, big black type, nothing in the way.", "clean",
       bg=((248, 249, 250), (233, 236, 239), "vertical"), dark=False, accent=(33, 37, 41), accent2=(230, 73, 128), countdown="bar", entrance="fade",
       panel={"fill": WHITE, "text": INK, "style": "plain"},
       card={"fill": WHITE, "text": INK, "chips": INK, "shape": "square", "outline": (206, 212, 218)}),
    _s("jungle", "Jungle Quiz", "Leafy green, cream cards, orange letters. Nature and animal quizzes.", "playful",
       bg=((47, 158, 68), (11, 61, 27), "radial"), motif="dots", motif_color=(255, 255, 255, 18), accent=(247, 103, 7), accent2=(255, 212, 59),
       countdown="ring", entrance="pop",
       panel={"fill": (255, 249, 219), "text": INK, "depth": True},
       card={"fill": (255, 249, 219), "text": INK, "chips": (247, 103, 7), "shape": "round", "depth": True}),
    _s("cherry", "Cherry Red", "Bold red with diagonal shine, yellow letter chips. High energy.", "bold",
       bg=((240, 62, 62), (125, 20, 20), "radial"), motif="diag", motif_color=(255, 255, 255, 14), accent=(252, 196, 25), accent2=(252, 196, 25),
       countdown="ring", entrance="slide",
       panel={"fill": WHITE, "text": INK, "depth": True},
       card={"fill": WHITE, "text": INK, "chips": (252, 196, 25), "chip_text": INK, "shape": "pill", "depth": True}),
    _s("lagoon", "Sky Lagoon", "Turquoise water gradient, bubbly ripples, orange letters.", "playful",
       bg=((34, 184, 207), (11, 114, 133), "vertical"), motif="rings", motif_color=(255, 255, 255, 16), accent=(253, 126, 20), accent2=(255, 236, 153),
       countdown="bubble", entrance="pop",
       panel={"fill": WHITE, "text": INK}, card={"fill": WHITE, "text": INK, "chips": (253, 126, 20), "shape": "pill"}),
    _s("midnight_tabs", "Midnight Tabs", "Near-black, colour-coded answer tabs, clean white type.", "bold",
       bg=((12, 12, 18), (12, 12, 18), "solid"), accent=(244, 114, 182), accent2=(34, 211, 238), countdown="segments", entrance="slide",
       panel={"fill": (23, 23, 31), "text": WHITE, "style": "plain"},
       card={"fill": (23, 23, 31), "text": WHITE, "chips": ((34, 211, 238), (244, 114, 182), (163, 230, 53), (251, 191, 36), (167, 139, 250), (251, 113, 133)),
             "chip_text": INK, "shape": "tab"}),
    _s("peach", "Peach Soft", "Warm peach paper, white cards, orange accents. Gentle lifestyle look.", "clean",
       bg=((255, 244, 230), (255, 224, 190), "vertical"), dark=False, accent=(232, 89, 12), accent2=(232, 89, 12), countdown="bar", entrance="fade",
       panel={"fill": WHITE, "text": (59, 40, 30), "style": "bar"},
       card={"fill": WHITE, "text": (59, 40, 30), "chips": (232, 89, 12), "shape": "round", "outline": (255, 216, 168)}),
    _s("royal", "Royal Blue & Gold", "Royal blue, a gold question plate and white answers.", "bold",
       bg=((36, 76, 190), (11, 31, 92), "radial"), motif="diag", motif_color=(255, 255, 255, 10), accent=(252, 196, 25), accent2=(252, 196, 25),
       countdown="ring", entrance="slide",
       panel={"fill": (252, 196, 25), "text": INK, "depth": True},
       card={"fill": WHITE, "text": INK, "chips": (28, 61, 156), "shape": "round", "depth": True}),
    _s("bubblegum", "Bubblegum", "Hot pink gradient, white pills, purple letters. Fun and bright.", "playful",
       bg=((247, 131, 172), (214, 51, 108), "vertical"), motif="blobs", motif_color=(255, 255, 255, 22), accent=(112, 72, 232), accent2=WHITE,
       countdown="bubble", entrance="pop",
       panel={"fill": WHITE, "text": INK}, card={"fill": WHITE, "text": INK, "chips": (112, 72, 232), "shape": "pill", "depth": True}),
    _s("steel", "Steel & Red", "Graphite backdrop, white answer plates, red square letters. Sport-show style.", "bold",
       bg=((52, 58, 64), (18, 20, 23), "radial"), motif="diag", motif_color=(255, 255, 255, 8), accent=(224, 49, 49), accent2=(224, 49, 49),
       countdown="digital", entrance="slide",
       panel={"fill": WHITE, "text": INK, "style": "bar"},
       card={"fill": WHITE, "text": INK, "chips": (224, 49, 49), "shape": "square"}),
    _s("lime_volt", "Lime Volt", "Black and electric lime. Maximum contrast for fast quizzes.", "bold",
       bg=((13, 13, 13), (13, 13, 13), "solid"), motif="grid", motif_color=(169, 227, 75, 10), accent=(169, 227, 75), accent2=(169, 227, 75),
       countdown="ring", entrance="pop",
       panel={"fill": (169, 227, 75), "text": INK},
       card={"fill": (28, 28, 28), "text": WHITE, "chips": (169, 227, 75), "chip_text": INK, "shape": "round", "outline": (60, 60, 60)}),
    _s("kids_sky", "Kids Sky", "Sky blue, confetti, chunky outlined cards. Made for kids quizzes.", "playful",
       bg=((116, 192, 252), (51, 154, 240), "vertical"), motif="confetti", motif_color=(255, 255, 255, 120), accent=(250, 82, 82), accent2=(255, 212, 59),
       display="luckiest", text_font="lilita", countdown="bubble", entrance="pop",
       panel={"fill": WHITE, "text": INK, "outline": INK, "outline_width": 5},
       card={"fill": WHITE, "text": INK, "chips": RAINBOW, "shape": "round", "outline": INK, "outline_width": 5, "depth": True, "depth_color": INK}),
    _s("sand", "Classic Sand", "Warm sand, serif type, brown letters. History and culture quizzes.", "clean",
       bg=((244, 233, 216), (234, 219, 192), "vertical"), dark=False, accent=(139, 94, 52), accent2=(139, 94, 52),
       display="georgia_b", text_font="georgia_b", countdown="number", entrance="fade",
       panel={"fill": (255, 253, 248), "text": (45, 33, 20), "style": "plain"},
       card={"fill": (255, 253, 248), "text": (45, 33, 20), "chips": (139, 94, 52), "shape": "square", "outline": (201, 180, 143)}),
    _s("indigo", "Indigo Clean", "Indigo gradient with soft light blobs, white cards. Polished all-rounder.", "clean",
       bg=((76, 110, 245), (30, 42, 120), "radial"), motif="blobs", motif_color=(255, 255, 255, 14), accent=(255, 212, 59), accent2=(116, 192, 252),
       countdown="ring", entrance="fade",
       panel={"fill": WHITE, "text": INK}, card={"fill": WHITE, "text": INK, "chips": (59, 91, 219), "shape": "round"}),
    Whiteboard(),
]
