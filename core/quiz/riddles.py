import math
import random
from typing import Any, Dict, List

from PIL import Image, ImageChops, ImageDraw

from .templates import (
    FONT_FILES, GREEN, GREEN_DEEP, Template, draw_check, draw_text, font_path_for, load_font, noise_texture, particles, paste,
    radial_gradient, supersample, vertical_gradient,
)

PACK_NAME = "Maaz"
PACK_VERSION = 1


def ink_on(c):
    return (20, 20, 24) if 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2] > 150 else (255, 255, 255)


def _layer(ctx):
    lay = Image.new("RGBA", (ctx.w, ctx.h), (0, 0, 0, 0))
    return lay, ImageDraw.Draw(lay, "RGBA")


def _over(img, lay):
    img = img.convert("RGBA")
    img.alpha_composite(lay)
    return img.convert("RGB")


def _star(cx, cy, r_out, r_in, n=4, rot=-90):
    return [(cx + math.cos(math.radians(rot + i * 180 / n)) * (r_out if i % 2 == 0 else r_in),
             cy + math.sin(math.radians(rot + i * 180 / n)) * (r_out if i % 2 == 0 else r_in)) for i in range(2 * n)]


# ============================================================ Riddle base

class Riddle(Template):
    word = "RIDDLE"
    trick = "THE TRICK"
    solved = "SOLVED"
    header_style = "text"
    card_entrance = "pop"
    head_fill = (255, 255, 255)
    badge_fill = (20, 20, 24)
    label_shape = "circle"
    panel_pad = 48

    def header(self, frame, ctx, box, number, total, alpha):
        if alpha <= 0.01:
            return
        x0, y0, x1, y1 = box
        key = (number, total, int(x1 - x0), int(y1 - y0))
        cache = self.__dict__.setdefault("_hcache", {})
        if key not in cache:
            ink = ink_on(self.head_fill)

            def paint(img, d, W, H, k):
                f = load_font(FONT_FILES[self.display], int(H * 0.4))
                label = f"{self.word} {number:02d}"
                r = H * 0.3
                pw = H * 0.24 + 2 * r + H * 0.2 + f.getlength(label) + H * 0.36
                d.rounded_rectangle((0, H * 0.1, pw, H * 0.9), radius=H * 0.4, fill=self.head_fill + (255,))
                cx = H * 0.24 + r
                d.ellipse((cx - r, H / 2 - r, cx + r, H / 2 + r), fill=ink + (255,))
                d.text((cx, H / 2), "?", font=load_font(FONT_FILES[self.display], int(r * 1.5)), fill=self.head_fill, anchor="mm")
                d.text((cx + r + H * 0.2, H / 2), label, font=f, fill=ink, anchor="lm")
                f2 = load_font(FONT_FILES[self.display], int(H * 0.34))
                cnt = f"{number} / {total}"
                cw = f2.getlength(cnt) + H * 0.6
                d.rounded_rectangle((W - cw, H * 0.18, W, H * 0.82), radius=H * 0.32, fill=self.head_fill + (215,))
                d.text((W - cw / 2, H / 2), cnt, font=f2, fill=ink, anchor="mm")
            if len(cache) > 64:
                cache.clear()
            cache[key] = supersample(key[2], key[3], paint)
        paste(frame, cache[key], x0, y0, alpha)

    def draw_label(self, d, img, cx, cy, r, label, fill, ink, ctx, k):
        f = load_font(FONT_FILES[self.display], int(r * 1.15))
        s = self.label_shape
        if s == "seal":
            pts = _star(cx, cy, r * 1.08, r * 0.9, 12)
            d.polygon(pts, fill=fill + (255,))
            d.ellipse((cx - r * 0.72, cy - r * 0.72, cx + r * 0.72, cy + r * 0.72), outline=ink + (150,), width=max(1, int(2 * ctx.s * k)))
        elif s == "square":
            d.rounded_rectangle((cx - r, cy - r, cx + r, cy + r), radius=r * 0.22, fill=fill + (255,))
        elif s == "stamp":
            d.rounded_rectangle((cx - r, cy - r, cx + r, cy + r), radius=r * 0.12, outline=fill + (255,), width=max(1, int(4 * ctx.s * k)))
            ink = fill
        elif s == "diamond":
            d.polygon([(cx, cy - r * 1.2), (cx + r * 1.2, cy), (cx, cy + r * 1.2), (cx - r * 1.2, cy)], fill=fill + (255,))
        else:
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=fill + (255,))
        d.text((cx, cy), label, font=f, fill=ink, anchor="mm")

    def card_face(self, d, img, W, H, k, ctx, good, index):
        raise NotImplementedError

    def card(self, ctx, w, h, label, text, state, index, image=None):
        good = state == "correct"

        def paint(img, d, W, H, k):
            ink, lab_fill, lab_ink, left = self.card_face(d, img, W, H, k, ctx, good, index)
            if good:
                lab_fill, lab_ink = (255, 255, 255), GREEN_DEEP
            r = H * 0.27
            self.draw_label(d, img, left + H * 0.5, H / 2, r, label, lab_fill, lab_ink, ctx, k)
            right = W - H * 0.4
            if good:
                draw_check(d, W - H * 0.58, H / 2, H * 0.36, ink, 7 * ctx.s * k)
                right = W - H * 0.95
            self._card_text(d, k, left + H * 0.98, H * 0.14, right, H * 0.86, text, ctx, ink, image, img, size=44)
        return supersample(w, h, paint)

    def panel_face(self, img, d, W, H, k, ctx):
        raise NotImplementedError

    def question_panel(self, ctx, w, h, text):
        def paint(img, d, W, H, k):
            ink, top = self.panel_face(img, d, W, H, k, ctx)
            p = self.panel_pad * ctx.s * k
            draw_text(d, (p, top + p * 0.7, W - p, H - p * 0.7), text, self.text_font, 74 * ctx.s * k, 24 * ctx.s * k, ink)
        return supersample(w, h, paint)

    def badge(self, ctx, w, h, answer):
        ink = ink_on(self.badge_fill)

        def paint(img, d, W, H, k):
            d.rounded_rectangle((0, 0, W - 1, H - 1), radius=H * 0.24, fill=self.badge_fill + (245,), outline=self.head_fill + (255,), width=int(4 * ctx.s * k))
            f = load_font(FONT_FILES[self.display], int(H * 0.19))
            d.text((W / 2, H * 0.26), self.solved, font=f, fill=self.head_fill if ink_on(self.head_fill) != ink else ink, anchor="mm")
            draw_text(d, (H * 0.3, H * 0.42, W - H * 0.3, H * 0.92), answer, self.text_font, H * 0.34, H * 0.18, ink)
        return supersample(w, h, paint)

    def explanation_panel(self, ctx, w, h, text):
        ink = ink_on(self.badge_fill)

        def paint(img, d, W, H, k):
            d.rounded_rectangle((0, 0, W - 1, H - 1), radius=24 * ctx.s * k, fill=self.badge_fill + (238,), outline=self.head_fill + (255,), width=int(3 * ctx.s * k))
            f = load_font(FONT_FILES[self.display], int(32 * ctx.s * k))
            d.text((W / 2, 26 * ctx.s * k), self.trick, font=f, fill=self.head_fill if ink_on(self.head_fill) != ink else ink, anchor="mt")
            draw_text(d, (30 * ctx.s * k, 78 * ctx.s * k, W - 30 * ctx.s * k, H - 24 * ctx.s * k), text, self.text_font, 42 * ctx.s * k,
                      18 * ctx.s * k, ink, align="center", valign="top")
        return supersample(w, h, paint)

    def title_card(self, ctx, w, h, title, subtitle, chip):
        def paint(img, d, W, H, k):
            draw_text(d, (0, 0, W, H * 0.58), title, self.display, 124 * ctx.s * k, 40 * ctx.s * k, self.text_color)
            draw_text(d, (0, H * 0.6, W, H * 0.78), subtitle, self.text_font, 52 * ctx.s * k, 22 * ctx.s * k, self.muted)
            if chip:
                f = load_font(font_path_for(chip, self.display), int(44 * ctx.s * k))
                cw = f.getlength(chip) + 70 * ctx.s * k
                cy = H * 0.9
                d.rounded_rectangle((W / 2 - cw / 2, cy - 40 * ctx.s * k, W / 2 + cw / 2, cy + 40 * ctx.s * k), radius=40 * ctx.s * k, fill=self.head_fill + (255,))
                d.text((W / 2, cy), chip, font=f, fill=ink_on(self.head_fill), anchor="mm")
        return supersample(w, h, paint)


# ============================================================ 1. Candle Vault

class CandleVault(Riddle):
    id = "mz_candle"
    label = "Candle Vault"
    description = "Candlelit stone vault, parchment riddle, wax-seal answers."
    display = "georgia_b"
    text_font = "georgia_b"
    countdown = "ring"
    accent, accent2 = (232, 168, 76), (255, 196, 110)
    text_color, muted = (255, 236, 205), (214, 184, 140)
    timer_track = (255, 200, 140, 40)
    head_fill, badge_fill = (232, 168, 76), (40, 24, 12)
    label_shape = "seal"

    def background(self, ctx):
        img = radial_gradient(ctx.w, ctx.h, (84, 50, 24), (8, 5, 4), 0.5, 0.3)
        lay, d = _layer(ctx)
        bh, bw, lw = int(76 * ctx.s), int(160 * ctx.s), max(1, int(2 * ctx.s))
        for r, y in enumerate(range(0, ctx.h, bh)):
            d.line((0, y, ctx.w, y), fill=(0, 0, 0, 80), width=lw)
            for x in range(-((r % 2) * bw // 2), ctx.w, bw):
                d.line((x, y, x, y + bh), fill=(0, 0, 0, 80), width=lw)
        return _over(img, lay)

    def animate(self, frame, ctx, t):
        d = ImageDraw.Draw(frame, "RGBA")
        f = 0.5 + 0.5 * math.sin(t * 7.3) * math.sin(t * 3.1 + 1)
        r = ctx.w * 0.6
        d.ellipse((ctx.w / 2 - r, -r * 0.8, ctx.w / 2 + r, r * 0.8), fill=(255, 150, 60, int(8 + 12 * f)))
        for x, y, z, vx, ph in particles(11, 22):
            py = ctx.h - ((y * ctx.h + t * 70 * z * ctx.s) % ctx.h)
            px = x * ctx.w + math.sin(t * 1.3 + ph * 6) * 20 * ctx.s
            rr = (2 + 3 * z) * ctx.s
            d.ellipse((px - rr, py - rr, px + rr, py + rr), fill=(255, 170, 70, int(210 * py / ctx.h)))

    def panel_face(self, img, d, W, H, k, ctx):
        r = 18 * ctx.s * k
        d.rounded_rectangle((0, 0, W - 1, H - 1), radius=r, fill=(238, 216, 172, 252), outline=(120, 78, 36, 255), width=int(4 * ctx.s * k))
        g = 13 * ctx.s * k
        d.rounded_rectangle((g, g, W - 1 - g, H - 1 - g), radius=r * 0.6, outline=(150, 100, 50, 150), width=max(1, int(1.5 * ctx.s * k)))
        return (52, 32, 16), 0

    def card_face(self, d, img, W, H, k, ctx, good, index):
        d.rounded_rectangle((0, 0, W - 1, H - 1), radius=H * 0.18, fill=(GREEN if good else (46, 28, 16)) + (240,),
                            outline=(GREEN_DEEP if good else (196, 140, 60)) + (255,), width=int(3 * ctx.s * k))
        return ((255, 255, 255) if good else (255, 236, 205)), (150, 28, 28), (255, 228, 196), 0


# ============================================================ 2. Case File

class CaseFile(Riddle):
    id = "mz_casefile"
    label = "Case File"
    description = "Manila case folder, typed index card, red evidence stamps."
    display = "archivo"
    text_font = "consolas_b"
    countdown = "ring"
    word, trick, solved = "CASE", "EVIDENCE", "CASE CLOSED"
    accent, accent2 = (178, 34, 34), (250, 200, 60)
    text_color, muted = (48, 34, 18), (100, 76, 44)
    timer_track = (255, 255, 255, 40)
    head_fill, badge_fill = (178, 34, 34), (30, 26, 22)
    label_shape = "stamp"

    def background(self, ctx):
        img = vertical_gradient(ctx.w, ctx.h, (58, 44, 34), (28, 22, 18))
        lay, d = _layer(ctx)
        rnd = random.Random(3)
        for y in range(0, ctx.h, max(4, int(14 * ctx.s))):
            d.line((0, y, ctx.w, y + rnd.uniform(-6, 6) * ctx.s), fill=(0, 0, 0, rnd.randint(10, 40)), width=max(1, int(2 * ctx.s)))
        m, top, bot = ctx.w * 0.05, ctx.h * 0.08, ctx.h * 0.97
        d.rounded_rectangle((m + 6 * ctx.s, top + 10 * ctx.s, ctx.w - m + 6 * ctx.s, bot + 10 * ctx.s), radius=16 * ctx.s, fill=(0, 0, 0, 90))
        d.rounded_rectangle((m, top - 52 * ctx.s, m + 330 * ctx.s, top + 30 * ctx.s), radius=14 * ctx.s, fill=(200, 162, 96, 255))
        d.rounded_rectangle((m, top, ctx.w - m, bot), radius=16 * ctx.s, fill=(216, 180, 114, 255))
        d.text((m + 24 * ctx.s, top - 12 * ctx.s), "CASE FILE", font=load_font(FONT_FILES["consolas_b"], int(30 * ctx.s)), fill=(96, 64, 24, 255), anchor="lm")
        cx, cy = ctx.w - m - 110 * ctx.s, top
        for i, rr in enumerate((1.0, 0.68)):
            d.rounded_rectangle((cx - 22 * ctx.s * rr, cy - 70 * ctx.s * rr, cx + 22 * ctx.s * rr, cy + 70 * ctx.s * rr),
                                radius=22 * ctx.s * rr, outline=(150, 156, 164, 255), width=max(2, int(5 * ctx.s)))
        stamp = Image.new("RGBA", (int(640 * ctx.s), int(150 * ctx.s)), (0, 0, 0, 0))
        sd = ImageDraw.Draw(stamp)
        sd.rounded_rectangle((4, 4, stamp.width - 5, stamp.height - 5), radius=12 * ctx.s, outline=(178, 34, 34, 70), width=max(2, int(7 * ctx.s)))
        sd.text((stamp.width / 2, stamp.height / 2), "UNSOLVED", font=load_font(FONT_FILES["archivo"], int(92 * ctx.s)), fill=(178, 34, 34, 70), anchor="mm")
        stamp = stamp.rotate(14, expand=True, resample=Image.BICUBIC)
        lay.alpha_composite(stamp, (int(ctx.w * 0.5 - stamp.width / 2), int(ctx.h * 0.84 - stamp.height / 2)))
        return _over(img, lay)

    def panel_face(self, img, d, W, H, k, ctx):
        sh = 8 * ctx.s * k
        d.rectangle((sh, sh, W - 1, H - 1), fill=(0, 0, 0, 60))
        d.rectangle((0, 0, W - 1 - sh, H - 1 - sh), fill=(252, 250, 242, 255))
        top = 26 * ctx.s * k
        d.line((0, top, W - sh, top), fill=(200, 40, 40, 200), width=max(1, int(3 * ctx.s * k)))
        step = int(50 * ctx.s * k) or 1
        for y in range(int(top + step), int(H - sh), step):
            d.line((0, y, W - sh, y), fill=(70, 120, 200, 55), width=max(1, int(1.5 * ctx.s * k)))
        return (28, 28, 28), top * 0.5

    def card_face(self, d, img, W, H, k, ctx, good, index):
        sh = 6 * ctx.s * k
        d.rectangle((sh, sh, W - 1, H - 1), fill=(0, 0, 0, 70))
        d.rectangle((0, 0, W - 1 - sh, H - 1 - sh), fill=(GREEN if good else (248, 244, 232)) + (255,),
                    outline=(GREEN_DEEP if good else (150, 120, 80)) + (255,), width=max(1, int(2 * ctx.s * k)))
        return ((255, 255, 255) if good else (35, 30, 25)), (178, 34, 34), (178, 34, 34), 0


# ============================================================ 3. Desert Scroll

class DesertScroll(Riddle):
    id = "mz_scroll"
    label = "Desert Scroll"
    description = "Sandstone glyph border, rolled papyrus riddle, stone tablets."
    display = "georgia_b"
    text_font = "georgia_b"
    countdown = "sketch"
    solved = "REVEALED"
    accent, accent2 = (150, 80, 30), (120, 70, 30)
    text_color, muted = (70, 44, 20), (110, 80, 45)
    timer_track = (90, 60, 30, 90)
    head_fill, badge_fill = (110, 62, 26), (70, 46, 24)
    label_shape = "diamond"

    def background(self, ctx):
        img = Image.blend(vertical_gradient(ctx.w, ctx.h, (228, 204, 156), (178, 136, 86)),
                          noise_texture(ctx.w, ctx.h, (210, 180, 130), 14, 5), 0.3)
        lay, d = _layer(ctx)
        col, band, lw = (110, 70, 30, 120), 40 * ctx.s, max(1, int(3 * ctx.s))
        for side in range(4):
            n = int((ctx.h if side < 2 else ctx.w) / (band * 1.4))
            for i in range(n):
                p = (i + 0.5) * band * 1.4
                cx, cy = [(band, p), (ctx.w - band, p), (p, band), (p, ctx.h - band)][side]
                r = band * 0.32
                g = (i + side) % 5
                if g == 0:
                    d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=col, width=lw)
                elif g == 1:
                    d.polygon([(cx, cy - r), (cx + r, cy + r), (cx - r, cy + r)], outline=col)
                elif g == 2:
                    d.line([(cx - r + j * r / 3, cy + (r * 0.4 if j % 2 else -r * 0.4)) for j in range(7)], fill=col, width=lw)
                elif g == 3:
                    d.ellipse((cx - r, cy - r * 0.5, cx + r, cy + r * 0.5), outline=col, width=lw)
                    d.ellipse((cx - r * 0.25, cy - r * 0.25, cx + r * 0.25, cy + r * 0.25), fill=col)
                else:
                    for j in (-1, 0, 1):
                        d.line((cx + j * r * 0.6, cy - r, cx + j * r * 0.6, cy + r), fill=col, width=lw)
        e = band * 2
        d.rectangle((e, e, ctx.w - e, ctx.h - e), outline=(110, 70, 30, 90), width=lw)
        return _over(img, lay)

    def animate(self, frame, ctx, t):
        d = ImageDraw.Draw(frame, "RGBA")
        for x, y, z, vx, ph in particles(23, 26):
            px = (x * ctx.w + t * 50 * z * ctx.s) % ctx.w
            py = y * ctx.h + math.sin(t + ph * 6) * 12 * ctx.s
            rr = (1.5 + 2.5 * z) * ctx.s
            d.ellipse((px - rr, py - rr, px + rr, py + rr), fill=(255, 240, 200, 110))

    def panel_face(self, img, d, W, H, k, ctx):
        rod = 24 * ctx.s * k
        d.rectangle((rod * 0.6, rod * 0.5, W - rod * 0.6, H - rod * 0.5), fill=(242, 224, 180, 255))
        rnd = random.Random(9)
        for _ in range(int(W / (14 * ctx.s * k))):
            x = rnd.uniform(rod, W - rod)
            d.line((x, rod, x, H - rod), fill=(180, 140, 80, 28), width=max(1, int(2 * ctx.s * k)))
        for y in (0, H - rod):
            d.rounded_rectangle((0, y, W - 1, y + rod), radius=rod / 2, fill=(92, 56, 24, 255))
            d.line((rod * 0.5, y + rod * 0.3, W - rod * 0.5, y + rod * 0.3), fill=(160, 110, 60, 200), width=max(1, int(2 * ctx.s * k)))
        return (60, 38, 16), rod * 0.4

    def card_face(self, d, img, W, H, k, ctx, good, index):
        fill = GREEN if good else (128, 106, 84)
        d.rounded_rectangle((0, 0, W - 1, H - 1), radius=H * 0.1, fill=fill + (250,), outline=(GREEN_DEEP if good else (84, 66, 48)) + (255,), width=int(4 * ctx.s * k))
        g = 9 * ctx.s * k
        d.rounded_rectangle((g, g, W - 1 - g, H - 1 - g), radius=H * 0.07, outline=(255, 255, 255, 50), width=max(1, int(2 * ctx.s * k)))
        return ((255, 255, 255) if good else (255, 244, 222)), (234, 198, 122), (70, 44, 20), 0


# ============================================================ 4. Midnight Moon

class MidnightMoon(Riddle):
    id = "mz_moon"
    label = "Midnight Moon"
    description = "Indigo night sky, glowing crescent, twinkling stars, frosted glass."
    display = "poppins_black"
    text_font = "poppins_xb"
    countdown = "segments"
    accent, accent2 = (250, 226, 140), (176, 156, 255)
    text_color, muted = (255, 255, 255), (196, 196, 236)
    head_fill, badge_fill = (250, 226, 140), (20, 22, 60)

    def background(self, ctx):
        img = vertical_gradient(ctx.w, ctx.h, (8, 12, 40), (40, 24, 72))
        lay, d = _layer(ctx)
        for x, y, z, vx, ph in particles(21, 110):
            r = (0.8 + 1.8 * z) * ctx.s
            d.ellipse((x * ctx.w - r, y * ctx.h - r, x * ctx.w + r, y * ctx.h + r), fill=(255, 255, 255, int(70 + 140 * z)))
        mx, my, mr = ctx.w * 0.8, ctx.h * 0.86, min(ctx.w, ctx.h) * 0.14
        for i in range(10, 0, -1):
            rr = mr * (1 + i * 0.12)
            d.ellipse((mx - rr, my - rr, mx + rr, my + rr), fill=(250, 226, 160, 7))
        moon = Image.new("RGBA", (int(mr * 2) + 2, int(mr * 2) + 2), (0, 0, 0, 0))
        md = ImageDraw.Draw(moon)
        md.ellipse((0, 0, mr * 2, mr * 2), fill=(250, 240, 210, 255))
        md.ellipse((mr * 0.55, -mr * 0.25, mr * 2.55, mr * 1.75), fill=(0, 0, 0, 0))
        lay.alpha_composite(moon, (int(mx - mr), int(my - mr)))
        for i in range(5):
            fy = ctx.h * (0.82 + i * 0.05)
            d.ellipse((-ctx.w * 0.3 + i * 90 * ctx.s, fy - 90 * ctx.s, ctx.w * 1.1 + i * 40 * ctx.s, fy + 90 * ctx.s), fill=(220, 210, 255, 12))
        return _over(img, lay)

    def animate(self, frame, ctx, t):
        d = ImageDraw.Draw(frame, "RGBA")
        for x, y, z, vx, ph in particles(77, 16):
            a = math.sin(t * 1.6 + ph * 9) ** 8
            if a < 0.05:
                continue
            r = (5 + 9 * z) * ctx.s * a
            d.polygon(_star(x * ctx.w, y * ctx.h * 0.7, r * 2, r * 0.35), fill=(255, 250, 220, int(230 * a)))

    def panel_face(self, img, d, W, H, k, ctx):
        d.rounded_rectangle((0, 0, W - 1, H - 1), radius=32 * ctx.s * k, fill=(255, 255, 255, 34), outline=(255, 255, 255, 110), width=int(2.5 * ctx.s * k))
        return (255, 255, 255), 0

    def card_face(self, d, img, W, H, k, ctx, good, index):
        d.rounded_rectangle((0, 0, W - 1, H - 1), radius=H * 0.5, fill=(GREEN if good else (22, 24, 66)) + (225,),
                            outline=(GREEN_DEEP if good else self.accent2) + (255,), width=int(3 * ctx.s * k))
        return (255, 255, 255), self.accent, (24, 22, 50), H * 0.06


# ============================================================ 5. Mind Maze

class MindMaze(Riddle):
    id = "mz_maze"
    label = "Mind Maze"
    description = "Neon labyrinth, scanning beam, glowing logic panel."
    display = "archivo"
    text_font = "segoe_b"
    countdown = "ring"
    trick = "THE LOGIC"
    accent, accent2 = (45, 230, 190), (255, 210, 70)
    text_color, muted = (225, 255, 246), (140, 210, 190)
    timer_track = (45, 230, 190, 50)
    head_fill, badge_fill = (45, 230, 190), (4, 20, 17)
    label_shape = "square"

    def background(self, ctx):
        img = radial_gradient(ctx.w, ctx.h, (10, 34, 30), (2, 8, 7), 0.5, 0.45)
        lay, d = _layer(ctx)
        cell = max(12, int(66 * ctx.s))
        cols, rows = ctx.w // cell + 1, ctx.h // cell + 1
        rnd = random.Random(7)
        seen, stack, open_ = {(0, 0)}, [(0, 0)], set()
        while stack:
            cx, cy = stack[-1]
            nxt = [(cx + dx, cy + dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))
                   if 0 <= cx + dx < cols and 0 <= cy + dy < rows and (cx + dx, cy + dy) not in seen]
            if not nxt:
                stack.pop()
                continue
            n = rnd.choice(nxt)
            open_.add(frozenset(((cx, cy), n)))
            seen.add(n)
            stack.append(n)
        lw, col = max(1, int(3 * ctx.s)), (45, 230, 190, 38)
        for x in range(cols):
            for y in range(rows):
                if frozenset(((x, y), (x + 1, y))) not in open_:
                    d.line(((x + 1) * cell, y * cell, (x + 1) * cell, (y + 1) * cell), fill=col, width=lw)
                if frozenset(((x, y), (x, y + 1))) not in open_:
                    d.line((x * cell, (y + 1) * cell, (x + 1) * cell, (y + 1) * cell), fill=col, width=lw)
        return _over(img, lay)

    def animate(self, frame, ctx, t):
        d = ImageDraw.Draw(frame, "RGBA")
        y = (t * 0.22 % 1.0) * (ctx.h + 200 * ctx.s) - 100 * ctx.s
        for i in range(6):
            hh = (6 - i) * 14 * ctx.s
            d.rectangle((0, y - hh, ctx.w, y + hh), fill=(45, 230, 190, 5))
        cell = max(12, int(66 * ctx.s))
        for x, yy, z, vx, ph in particles(41, 14):
            a = 0.5 + 0.5 * math.sin(t * 2.4 + ph * 7)
            px, py = (int(x * ctx.w / cell) + 0.5) * cell, (int(yy * ctx.h / cell) + 0.5) * cell
            r = (3 + 5 * a) * ctx.s
            d.ellipse((px - r, py - r, px + r, py + r), fill=(45, 230, 190, int(60 + 150 * a)))

    def panel_face(self, img, d, W, H, k, ctx):
        r = 20 * ctx.s * k
        d.rounded_rectangle((0, 0, W - 1, H - 1), radius=r, fill=(3, 16, 14, 238), outline=self.accent + (255,), width=int(3 * ctx.s * k))
        g = 10 * ctx.s * k
        d.rounded_rectangle((g, g, W - 1 - g, H - 1 - g), radius=r * 0.6, outline=self.accent + (70,), width=max(1, int(1.5 * ctx.s * k)))
        L = 40 * ctx.s * k
        for (x, y, sx, sy) in ((0, 0, 1, 1), (W - 1, 0, -1, 1), (0, H - 1, 1, -1), (W - 1, H - 1, -1, -1)):
            d.line((x, y + sy * L, x, y, x + sx * L, y), fill=self.accent2 + (255,), width=int(5 * ctx.s * k))
        return self.text_color, 0

    def card_face(self, d, img, W, H, k, ctx, good, index):
        d.rounded_rectangle((0, 0, W - 1, H - 1), radius=H * 0.16, fill=(GREEN if good else (5, 28, 24)) + (232,),
                            outline=(GREEN_DEEP if good else self.accent) + (220,), width=int(2.5 * ctx.s * k))
        return ((255, 255, 255) if good else self.text_color), self.accent, (4, 20, 17), 0


# ============================================================ 6. Escape Room

class EscapeRoom(Riddle):
    id = "mz_escape"
    label = "Escape Room"
    description = "Riveted steel, hazard stripes, LCD riddle screen, keypad answers."
    display = "archivo"
    text_font = "consolas_b"
    countdown = "digital"
    word, trick, solved = "LOCK", "HOW IT OPENS", "UNLOCKED"
    accent, accent2 = (255, 190, 30), (120, 255, 140)
    text_color, muted = (240, 242, 244), (170, 176, 184)
    head_fill, badge_fill = (255, 190, 30), (20, 22, 24)
    label_shape = "square"

    def background(self, ctx):
        img = vertical_gradient(ctx.w, ctx.h, (84, 88, 94), (34, 36, 40))
        lay, d = _layer(ctx)
        rnd = random.Random(5)
        for y in range(0, ctx.h, max(2, int(3 * ctx.s))):
            d.line((0, y, ctx.w, y), fill=((255, 255, 255) if rnd.random() < 0.5 else (0, 0, 0)) + (rnd.randint(4, 14),))
        band = ctx.h * 0.035
        for y0 in (0, ctx.h - band):
            d.rectangle((0, y0, ctx.w, y0 + band), fill=self.accent + (255,))
            st = band * 1.2
            for x in range(int(-band), ctx.w + int(band), int(st * 2) or 1):
                d.polygon([(x, y0 + band), (x + st, y0 + band), (x + st + band, y0), (x + band, y0)], fill=(20, 20, 20, 255))
        m = band + 26 * ctx.s
        r = 7 * ctx.s
        n = 8
        for i in range(n + 1):
            for (x, y) in ((m + (ctx.w - 2 * m) * i / n, m), (m + (ctx.w - 2 * m) * i / n, ctx.h - m),
                           (m, m + (ctx.h - 2 * m) * i / n), (ctx.w - m, m + (ctx.h - 2 * m) * i / n)):
                d.ellipse((x - r, y - r, x + r, y + r), fill=(120, 124, 130, 255), outline=(20, 20, 22, 255), width=max(1, int(1.5 * ctx.s)))
                d.ellipse((x - r * 0.5, y - r * 0.7, x + r * 0.1, y - r * 0.1), fill=(255, 255, 255, 120))
        return _over(img, lay)

    def animate(self, frame, ctx, t):
        d = ImageDraw.Draw(frame, "RGBA")
        on = (t % 1.2) < 0.6
        x, y, r = ctx.w - 64 * ctx.s, ctx.h * 0.035 + 64 * ctx.s, 11 * ctx.s
        d.ellipse((x - r * 2.2, y - r * 2.2, x + r * 2.2, y + r * 2.2), fill=(255, 40, 40, 60 if on else 0))
        d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 60, 60, 255) if on else (90, 20, 20, 255))

    def panel_face(self, img, d, W, H, k, ctx):
        r = 16 * ctx.s * k
        d.rounded_rectangle((0, 0, W - 1, H - 1), radius=r, fill=(24, 26, 28, 255), outline=(10, 10, 12, 255), width=int(3 * ctx.s * k))
        g = 14 * ctx.s * k
        d.rounded_rectangle((g, g, W - 1 - g, H - 1 - g), radius=r * 0.5, fill=(14, 36, 22, 255))
        for y in range(int(g), int(H - g), max(2, int(6 * ctx.s * k))):
            d.line((g, y, W - g, y), fill=(0, 0, 0, 60), width=max(1, int(1.5 * ctx.s * k)))
        return (150, 255, 150), 0

    def card_face(self, d, img, W, H, k, ctx, good, index):
        r = H * 0.2
        d.rounded_rectangle((0, 6 * ctx.s * k, W - 1, H - 1), radius=r, fill=(14, 15, 17, 255))
        d.rounded_rectangle((0, 0, W - 1, H - 1 - 6 * ctx.s * k), radius=r, fill=(GREEN if good else (56, 60, 66)) + (255,),
                            outline=(GREEN_DEEP if good else (24, 26, 28)) + (255,), width=int(2 * ctx.s * k))
        d.line((r, 4 * ctx.s * k, W - r, 4 * ctx.s * k), fill=(255, 255, 255, 60), width=max(1, int(2 * ctx.s * k)))
        return (255, 255, 255) if good else self.text_color, self.accent, (24, 20, 8), 0


# ============================================================ 7. Crystal Oracle

class CrystalOracle(Riddle):
    id = "mz_oracle"
    label = "Crystal Oracle"
    description = "Velvet purple, pulsing crystal orb, gold tarot frames."
    display = "georgia_b"
    text_font = "georgia_b"
    countdown = "ring"
    trick, solved = "THE VISION", "FORETOLD"
    accent, accent2 = (230, 190, 90), (206, 150, 255)
    text_color, muted = (255, 242, 255), (214, 186, 236)
    timer_track = (230, 190, 90, 50)
    head_fill, badge_fill = (230, 190, 90), (28, 8, 40)
    label_shape = "diamond"
    GOLD = (230, 190, 90)

    def background(self, ctx):
        img = radial_gradient(ctx.w, ctx.h, (84, 24, 108), (12, 4, 22), 0.5, 0.4)
        lay, d = _layer(ctx)
        for x, y, z, vx, ph in particles(61, 70):
            r = (0.8 + 1.6 * z) * ctx.s
            d.ellipse((x * ctx.w - r, y * ctx.h - r, x * ctx.w + r, y * ctx.h + r), fill=(255, 220, 255, int(40 + 110 * z)))
        cx, cy, R = ctx.w / 2, ctx.h * 0.4, min(ctx.w, ctx.h) * 0.42
        for i, a in ((0, 70), (1, 35)):
            rr = R * (1 + i * 0.08)
            d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), outline=self.GOLD + (a,), width=max(1, int(2 * ctx.s)))
        for i in range(12):
            ang = math.radians(i * 30)
            px, py = cx + math.cos(ang) * R * 1.04, cy + math.sin(ang) * R * 1.04
            d.polygon(_star(px, py, 9 * ctx.s, 2.5 * ctx.s), fill=self.GOLD + (110,))
        return _over(img, lay)

    def animate(self, frame, ctx, t):
        d = ImageDraw.Draw(frame, "RGBA")
        p = 0.5 + 0.5 * math.sin(t * 1.4)
        cx, cy = ctx.w / 2, ctx.h * 0.4
        for i in range(6):
            rr = min(ctx.w, ctx.h) * (0.18 + i * 0.04 + p * 0.03)
            d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), fill=(200, 140, 255, int(6 + 5 * p)))
        for x, y, z, vx, ph in particles(62, 18):
            py = ctx.h - ((y * ctx.h + t * 40 * z * ctx.s) % ctx.h)
            a = math.sin(t * 2 + ph * 9) ** 4
            r = (4 + 6 * z) * ctx.s
            d.polygon(_star(x * ctx.w, py, r * 2, r * 0.4), fill=self.GOLD + (int(200 * a),))

    def panel_face(self, img, d, W, H, k, ctx):
        d.rectangle((0, 0, W - 1, H - 1), fill=(26, 8, 38, 222), outline=self.GOLD + (255,), width=int(3 * ctx.s * k))
        g = 10 * ctx.s * k
        d.rectangle((g, g, W - 1 - g, H - 1 - g), outline=self.GOLD + (120,), width=max(1, int(1.5 * ctx.s * k)))
        for x, y in ((g, g), (W - g, g), (g, H - g), (W - g, H - g)):
            d.polygon(_star(x, y, 18 * ctx.s * k, 5 * ctx.s * k), fill=self.GOLD + (255,))
        return self.text_color, 0

    def card_face(self, d, img, W, H, k, ctx, good, index):
        d.rounded_rectangle((0, 0, W - 1, H - 1), radius=H * 0.08, fill=(GREEN if good else (40, 12, 58)) + (238,),
                            outline=(GREEN_DEEP if good else self.GOLD) + (255,), width=int(2.5 * ctx.s * k))
        g = 7 * ctx.s * k
        d.rounded_rectangle((g, g, W - 1 - g, H - 1 - g), radius=H * 0.06, outline=((255, 255, 255) if good else self.GOLD) + (90,), width=max(1, int(1.2 * ctx.s * k)))
        return ((255, 255, 255) if good else (250, 236, 255)), self.GOLD, (40, 12, 58), 0


# ============================================================ 8. Puzzle Pieces

class PuzzlePieces(Riddle):
    id = "mz_jigsaw"
    label = "Puzzle Pieces"
    description = "Cream puzzle board, pastel jigsaw answer pieces, bouncy fun."
    display = "archivo"
    text_font = "poppins_xb"
    countdown = "bubble"
    word, trick = "PUZZLE", "HOW IT FITS"
    accent, accent2 = (255, 92, 92), (60, 130, 250)
    text_color, muted = (32, 32, 44), (96, 96, 116)
    timer_track = (32, 32, 44, 40)
    head_fill, badge_fill = (32, 32, 44), (32, 32, 44)
    option_colors = [(255, 156, 136), (126, 198, 255), (255, 206, 96), (156, 224, 156), (206, 170, 255), (255, 170, 210)]

    def background(self, ctx):
        img = Image.new("RGB", (ctx.w, ctx.h), (255, 246, 230))
        lay, d = _layer(ctx)
        cell, lw, col = 180 * ctx.s, max(1, int(3 * ctx.s)), (226, 206, 176, 255)
        for i in range(int(ctx.w / cell) + 2):
            x = i * cell
            d.line((x, 0, x, ctx.h), fill=col, width=lw)
        for j in range(int(ctx.h / cell) + 2):
            y = j * cell
            d.line((0, y, ctx.w, y), fill=col, width=lw)
        r = cell * 0.13
        for i in range(int(ctx.w / cell) + 2):
            for j in range(int(ctx.h / cell) + 2):
                x, y = i * cell, j * cell
                for (px, py) in ((x + cell / 2, y), (x, y + cell / 2)):
                    off = r * (0.6 if (i + j) % 2 else -0.6)
                    vx, vy = (px, py + off) if py == y else (px + off, py)
                    d.ellipse((vx - r, vy - r, vx + r, vy + r), fill=(255, 246, 230, 255), outline=col, width=lw)
        return _over(img, lay)

    def animate(self, frame, ctx, t):
        d = ImageDraw.Draw(frame, "RGBA")
        for i, (x, y, z, vx, ph) in enumerate(particles(31, 12)):
            py = ctx.h - ((y * ctx.h + t * 30 * z * ctx.s) % ctx.h)
            r = (8 + 10 * z) * ctx.s
            col = self.option_colors[i % len(self.option_colors)]
            d.rounded_rectangle((x * ctx.w - r, py - r, x * ctx.w + r, py + r), radius=r * 0.3, fill=col + (110,))

    def panel_face(self, img, d, W, H, k, ctx):
        kn = 22 * ctx.s * k
        sh = 8 * ctx.s * k
        d.rounded_rectangle((sh, kn + sh, W - 1, H - 1), radius=28 * ctx.s * k, fill=(0, 0, 0, 40))
        d.ellipse((W / 2 - kn * 1.4 + sh / 2, sh / 2, W / 2 + kn * 1.4 + sh / 2, kn * 2.8 + sh / 2), fill=(0, 0, 0, 40))
        d.rounded_rectangle((0, kn, W - 1 - sh, H - 1 - sh), radius=28 * ctx.s * k, fill=(255, 255, 255, 255))
        d.ellipse((W / 2 - kn * 1.4, 0, W / 2 + kn * 1.4, kn * 2.8), fill=(255, 255, 255, 255))
        return (32, 32, 44), kn

    def card_face(self, d, img, W, H, k, ctx, good, index):
        kn = H * 0.21
        col = GREEN if good else self.option_colors[index % len(self.option_colors)]
        d.rounded_rectangle((0, 0, W - 1 - kn * 1.4, H - 1), radius=H * 0.16, fill=col + (255,))
        d.ellipse((W - 1 - kn * 2.6, H / 2 - kn, W - 1 - kn * 0.6, H / 2 + kn), fill=col + (255,))
        ImageDraw.Draw(img).ellipse((-kn, H / 2 - kn, kn, H / 2 + kn), fill=(0, 0, 0, 0))
        return ((255, 255, 255) if good else (32, 32, 44)), (255, 255, 255), (32, 32, 44), kn * 0.6


# ============================================================ 9. Treasure Map

class TreasureMap(Riddle):
    id = "mz_map"
    label = "Treasure Map"
    description = "Aged parchment map, dashed trail to X, compass, wooden signs."
    display = "georgia_b"
    text_font = "georgia_b"
    countdown = "sketch"
    word, trick, solved = "CLUE", "THE MAP SAYS", "TREASURE FOUND"
    accent, accent2 = (190, 40, 30), (120, 70, 30)
    text_color, muted = (70, 40, 20), (110, 74, 40)
    timer_track = (110, 70, 30, 90)
    head_fill, badge_fill = (120, 70, 30), (60, 36, 16)
    X = (0.8, 0.2)

    def background(self, ctx):
        base = noise_texture(ctx.w, ctx.h, (228, 202, 152), 12, 8)
        img = ImageChops.multiply(base, radial_gradient(ctx.w, ctx.h, (255, 255, 255), (150, 104, 56), 0.5, 0.5))
        lay, d = _layer(ctx)
        lw = max(1, int(2 * ctx.s))
        for j in range(9):
            y0 = ctx.h * (0.1 + j * 0.1)
            d.line([(x, y0 + math.sin(x / (120 * ctx.s) + j) * 18 * ctx.s) for x in range(0, ctx.w + 10, 10)], fill=(120, 80, 40, 30), width=lw)
        pts = []
        for i in range(61):
            p = i / 60
            pts.append((ctx.w * (0.12 + 0.68 * p) + math.sin(p * 9) * 60 * ctx.s, ctx.h * (0.9 - 0.7 * p) + math.cos(p * 7) * 40 * ctx.s))
        for i in range(0, len(pts) - 1, 2):
            d.line((pts[i], pts[i + 1]), fill=(150, 40, 30, 190), width=max(2, int(6 * ctx.s)))
        xx, xy, s = ctx.w * self.X[0], ctx.h * self.X[1], 34 * ctx.s
        for a, b in (((-1, -1), (1, 1)), ((-1, 1), (1, -1))):
            d.line((xx + a[0] * s, xy + a[1] * s, xx + b[0] * s, xy + b[1] * s), fill=(190, 40, 30, 255), width=max(3, int(12 * ctx.s)))
        cx, cy, R = ctx.w * 0.16, ctx.h * 0.88, 80 * ctx.s
        d.ellipse((cx - R, cy - R, cx + R, cy + R), outline=(100, 64, 30, 170), width=lw)
        d.polygon(_star(cx, cy, R * 0.95, R * 0.2, 4), fill=(100, 64, 30, 170))
        d.polygon(_star(cx, cy, R * 0.6, R * 0.14, 4, -45), fill=(150, 100, 50, 150))
        d.text((cx, cy - R * 1.2), "N", font=load_font(FONT_FILES["georgia_b"], int(30 * ctx.s)), fill=(100, 64, 30, 200), anchor="mm")
        return _over(img, lay)

    def animate(self, frame, ctx, t):
        d = ImageDraw.Draw(frame, "RGBA")
        p = (t % 1.6) / 1.6
        xx, xy = ctx.w * self.X[0], ctx.h * self.X[1]
        r = (40 + 70 * p) * ctx.s
        d.ellipse((xx - r, xy - r, xx + r, xy + r), outline=(190, 40, 30, int(200 * (1 - p))), width=max(1, int(4 * ctx.s)))

    def panel_face(self, img, d, W, H, k, ctx):
        d.rounded_rectangle((0, 0, W - 1, H - 1), radius=10 * ctx.s * k, fill=(246, 230, 196, 250), outline=(110, 70, 30, 255), width=int(4 * ctx.s * k))
        g = 12 * ctx.s * k
        dash = 14 * ctx.s * k
        x = g
        while x < W - g:
            for y in (g, H - g):
                d.line((x, y, min(W - g, x + dash), y), fill=(110, 70, 30, 130), width=max(1, int(2 * ctx.s * k)))
            x += dash * 2
        return (60, 35, 15), 0

    def card_face(self, d, img, W, H, k, ctx, good, index):
        fill = GREEN if good else (150, 98, 52)
        d.rounded_rectangle((0, 0, W - 1, H - 1), radius=H * 0.1, fill=fill + (255,), outline=(GREEN_DEEP if good else (90, 56, 26)) + (255,), width=int(3 * ctx.s * k))
        if not good:
            rnd = random.Random(index)
            for _ in range(5):
                y = rnd.uniform(H * 0.15, H * 0.85)
                d.line((H * 0.1, y, W - H * 0.1, y + rnd.uniform(-4, 4) * ctx.s * k), fill=(110, 70, 35, 110), width=max(1, int(2 * ctx.s * k)))
        r = 5 * ctx.s * k
        for x in (H * 0.16, W - H * 0.16):
            d.ellipse((x - r, H / 2 - r, x + r, H / 2 + r), fill=(50, 30, 14, 255))
        return (255, 255, 255) if good else (255, 242, 215), self.accent, (255, 255, 255), H * 0.12


# ============================================================ 10. Mystery Mark

class MysteryMark(Riddle):
    id = "mz_mark"
    label = "Mystery Mark"
    description = "Jet black, giant yellow question marks, halftone, bold pop boxes."
    display = "archivo"
    text_font = "poppins_xb"
    countdown = "segments"
    trick, solved = "THE TWIST", "GOT IT!"
    accent, accent2 = (255, 214, 0), (255, 214, 0)
    text_color, muted = (255, 255, 255), (210, 210, 210)
    head_fill, badge_fill = (255, 214, 0), (14, 14, 14)
    label_shape = "square"
    Y = (255, 214, 0)

    def background(self, ctx):
        img = Image.new("RGB", (ctx.w, ctx.h), (14, 14, 14))
        lay, d = _layer(ctx)
        step = 26 * ctx.s
        for (ox, oy) in ((0, 0), (ctx.w, ctx.h)):
            for i in range(int(ctx.w / step) + 1):
                for j in range(int(ctx.h / step) + 1):
                    x, y = i * step, j * step
                    dist = math.hypot(x - ox, y - oy) / (min(ctx.w, ctx.h) * 0.6)
                    r = step * 0.42 * (1 - dist)
                    if r > 0.6:
                        d.ellipse((x - r, y - r, x + r, y + r), fill=self.Y + (60,))
        for (cx, cy, size, rot) in ((0.72, 0.62, 1.1, -14), (0.18, 0.2, 0.55, 12)):
            fs = int(min(ctx.w, ctx.h) * size)
            q = Image.new("RGBA", (int(fs * 0.8), int(fs * 1.2)), (0, 0, 0, 0))
            ImageDraw.Draw(q).text((q.width / 2, q.height / 2), "?", font=load_font(FONT_FILES["archivo"], fs), fill=self.Y + (26,), anchor="mm")
            q = q.rotate(rot, expand=True, resample=Image.BICUBIC)
            lay.alpha_composite(q, (int(ctx.w * cx - q.width / 2), int(ctx.h * cy - q.height / 2)))
        return _over(img, lay)

    def animate(self, frame, ctx, t):
        d = ImageDraw.Draw(frame, "RGBA")
        for x, y, z, vx, ph in particles(83, 10):
            py = ctx.h - ((y * ctx.h + t * 45 * z * ctx.s) % ctx.h)
            f = load_font(FONT_FILES["archivo"], int((22 + 30 * z) * ctx.s))
            d.text((x * ctx.w + math.sin(t + ph * 6) * 16 * ctx.s, py), "?", font=f, fill=self.Y + (int(50 + 70 * z),), anchor="mm")

    def panel_face(self, img, d, W, H, k, ctx):
        off = 12 * ctx.s * k
        d.rectangle((off, off, W - 1, H - 1), fill=(255, 255, 255, 255))
        d.rectangle((0, 0, W - 1 - off, H - 1 - off), fill=self.Y + (255,), outline=(14, 14, 14, 255), width=int(5 * ctx.s * k))
        return (14, 14, 14), 0

    def card_face(self, d, img, W, H, k, ctx, good, index):
        off = 8 * ctx.s * k
        d.rectangle((off, off, W - 1, H - 1), fill=self.Y + (255,))
        d.rectangle((0, 0, W - 1 - off, H - 1 - off), fill=(GREEN if good else (255, 255, 255)) + (255,), outline=(14, 14, 14, 255), width=int(4 * ctx.s * k))
        return (255, 255, 255) if good else (14, 14, 14), (14, 14, 14), self.Y, 0


RIDDLES: Dict[str, Riddle] = {cls.id: cls() for cls in (
    CandleVault, CaseFile, DesertScroll, MidnightMoon, MindMaze, EscapeRoom, CrystalOracle, PuzzlePieces, TreasureMap, MysteryMark)}


def pack_templates() -> List[Dict[str, Any]]:
    return [{"id": t.id, "label": t.label, "description": t.description, "countdown": t.countdown,
             "updated_at": PACK_VERSION, "builtin": True} for t in RIDDLES.values()]
