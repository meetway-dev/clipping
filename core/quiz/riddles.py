import math
import random
from typing import Any, Dict, List

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from .templates import (
    FONT_FILES, GREEN, GREEN_DEEP, Template, draw_check, draw_text, font_path_for, load_font, noise_texture, particles, paste,
    radial_gradient, supersample, vertical_gradient,
)

PACK_NAME = "Maaz"
PACK_VERSION = 2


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
            f = load_font(FONT_FILES[self.display], int(42 * ctx.s * k))
            d.text((W / 2, 26 * ctx.s * k), self.trick, font=f, fill=self.head_fill if ink_on(self.head_fill) != ink else ink, anchor="mt")
            draw_text(d, (40 * ctx.s * k, 104 * ctx.s * k, W - 40 * ctx.s * k, H - 24 * ctx.s * k), text, self.expl_font, self.expl_size * ctx.s * k, 30 * ctx.s * k, ink, align="center", valign="top")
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


# ============================================================ Clean base

def _orbs(w, h, orbs, blur):
    q = 8
    small = Image.new("RGBA", (max(1, w // q), max(1, h // q)), (0, 0, 0, 0))
    d = ImageDraw.Draw(small, "RGBA")
    for cx, cy, r, col in orbs:
        rr = r / q
        d.ellipse((cx * w / q - rr, cy * h / q - rr, cx * w / q + rr, cy * h / q + rr), fill=col)
    return small.filter(ImageFilter.GaussianBlur(max(1, blur / q))).resize((w, h), Image.BILINEAR)


class Clean(Riddle):
    display = "poppins_black"
    text_font = "poppins_xb"
    countdown = "ring"
    card_entrance = "slide"
    bg_top, bg_bottom = (245, 246, 248), (232, 235, 240)
    card_fill, card_line, card_alpha = (255, 255, 255), (220, 224, 232), 255
    panel_fill, panel_line, panel_alpha = (255, 255, 255), (220, 224, 232), 255
    ink = (22, 26, 34)
    radius = 0.28
    shadow = 26
    line_w = 2
    dust = None

    def decor(self, ctx, lay, d):
        return None

    def background(self, ctx):
        img = vertical_gradient(ctx.w, ctx.h, self.bg_top, self.bg_bottom)
        lay, d = _layer(ctx)
        self.decor(ctx, lay, d)
        return _over(img, lay)

    def animate(self, frame, ctx, t):
        if not self.dust:
            return
        d = ImageDraw.Draw(frame, "RGBA")
        for x, y, z, vx, ph in particles(len(self.id) * 7, 14):
            r = (2 + 3 * z) * ctx.s
            px = x * ctx.w + math.sin(t * 0.4 + ph * 6) * 18 * ctx.s
            py = ctx.h - ((y * ctx.h + t * 14 * z * ctx.s) % ctx.h)
            d.ellipse((px - r, py - r, px + r, py + r), fill=self.dust + (int(60 + 90 * z),))

    def _box(self, d, W, H, k, ctx, fill, line, alpha, good=False):
        u = ctx.s * k
        sh = 6 * u
        r = min(H, 160 * u) * self.radius
        if self.shadow:
            d.rounded_rectangle((2 * u, sh + 2 * u, W - 2 * u, H - 1), radius=r, fill=(10, 14, 30, self.shadow // 2))
            d.rounded_rectangle((1 * u, sh, W - 1 * u, H - 3 * u), radius=r, fill=(10, 14, 30, self.shadow // 2))
        d.rounded_rectangle((0, 0, W - 1, H - sh - 1), radius=r, fill=(GREEN if good else fill) + (255 if good else alpha,),
                            outline=None if good or not line else line + (255,), width=max(1, int(self.line_w * u)))
        return H - sh

    def panel_face(self, img, d, W, H, k, ctx):
        self._box(d, W, H, k, ctx, self.panel_fill, self.panel_line, self.panel_alpha)
        return self.ink if self.panel_fill == self.card_fill else ink_on(self.panel_fill), 0

    def card_face(self, d, img, W, H, k, ctx, good, index):
        self._box(d, W, H, k, ctx, self.card_fill, self.card_line, self.card_alpha, good)
        ink = (255, 255, 255) if good else self.ink
        return ink, self.accent, ink_on(self.accent), 0


# ============================================================ Slate Pro

class SlatePro(Clean):
    id = "mz_slate"
    label = "Slate Pro"
    description = "Deep charcoal, one indigo accent, calm product-grade cards."
    label_shape = "square"
    accent, accent2 = (124, 108, 255), (124, 108, 255)
    text_color, muted = (240, 242, 248), (150, 156, 172)
    head_fill, badge_fill = (124, 108, 255), (30, 33, 42)
    bg_top, bg_bottom = (24, 26, 33), (14, 15, 20)
    card_fill, card_line = (34, 37, 47), (56, 60, 74)
    panel_fill, panel_line = (40, 44, 56), (70, 74, 92)
    ink = (240, 242, 248)
    timer_track = (255, 255, 255, 30)
    shadow = 70

    def decor(self, ctx, lay, d):
        lay.alpha_composite(_orbs(ctx.w, ctx.h, [(0.9, 0.08, 420 * ctx.s, (124, 108, 255, 70)), (0.05, 0.95, 380 * ctx.s, (60, 140, 255, 45))], 160 * ctx.s))
        for i in range(3):
            r = (260 + i * 110) * ctx.s
            d.ellipse((ctx.w - r * 0.6 - r, -r * 0.4 - r, ctx.w - r * 0.6 + r, -r * 0.4 + r), outline=(255, 255, 255, 14), width=max(1, int(2 * ctx.s)))


# ============================================================ Paper White

class PaperWhite(Clean):
    id = "mz_paper"
    label = "Paper White"
    description = "Swiss minimal: warm white, black ink, one red accent."
    display = "archivo"
    text_font = "segoe_b"
    countdown = "bar"
    label_shape = "square"
    accent, accent2 = (230, 57, 70), (22, 22, 22)
    text_color, muted = (18, 18, 18), (110, 110, 110)
    head_fill, badge_fill = (18, 18, 18), (18, 18, 18)
    bg_top, bg_bottom = (250, 249, 246), (244, 242, 237)
    card_fill, card_line = (255, 255, 255), (18, 18, 18)
    panel_fill, panel_line = (255, 255, 255), (18, 18, 18)
    ink = (18, 18, 18)
    timer_track = (18, 18, 18, 30)
    radius = 0.06
    shadow = 0
    line_w = 3

    def decor(self, ctx, lay, d):
        m = 40 * ctx.s
        d.rectangle((m, m, m + 90 * ctx.s, m + 10 * ctx.s), fill=self.accent + (255,))
        for i in range(1, 6):
            x = ctx.w * i / 6
            d.line((x, 0, x, ctx.h), fill=(18, 18, 18, 10), width=max(1, int(1.5 * ctx.s)))


# ============================================================ Midnight Glass

class MidnightGlass(Clean):
    id = "mz_glass"
    label = "Midnight Glass"
    description = "Navy depth, soft colour glow, frosted glass panels."
    accent, accent2 = (96, 165, 250), (192, 132, 252)
    text_color, muted = (255, 255, 255), (186, 196, 222)
    head_fill, badge_fill = (255, 255, 255), (20, 28, 60)
    bg_top, bg_bottom = (12, 18, 44), (8, 10, 26)
    card_fill, card_line, card_alpha = (255, 255, 255), (255, 255, 255), 30
    panel_fill, panel_line, panel_alpha = (255, 255, 255), (255, 255, 255), 38
    ink = (255, 255, 255)
    timer_track = (255, 255, 255, 40)
    radius = 0.34
    shadow = 40
    line_w = 1.5
    dust = (200, 220, 255)

    def decor(self, ctx, lay, d):
        lay.alpha_composite(_orbs(ctx.w, ctx.h, [(0.15, 0.18, 380 * ctx.s, (96, 165, 250, 120)), (0.9, 0.5, 420 * ctx.s, (192, 132, 252, 110)),
                                                 (0.3, 0.92, 360 * ctx.s, (45, 212, 191, 80))], 170 * ctx.s))

    def panel_face(self, img, d, W, H, k, ctx):
        self._box(d, W, H, k, ctx, self.panel_fill, self.panel_line, self.panel_alpha)
        return self.ink, 0


# ============================================================ Mint Studio

class MintStudio(Clean):
    id = "mz_mint"
    label = "Mint Studio"
    description = "Fresh mint, deep teal type, friendly rounded pills."
    countdown = "segments"
    accent, accent2 = (13, 148, 136), (13, 148, 136)
    text_color, muted = (15, 61, 62), (70, 120, 116)
    head_fill, badge_fill = (15, 61, 62), (15, 61, 62)
    bg_top, bg_bottom = (224, 247, 240), (204, 238, 228)
    card_line = (180, 226, 214)
    panel_line = (180, 226, 214)
    ink = (15, 61, 62)
    timer_track = (15, 61, 62, 35)
    radius = 0.5
    shadow = 22

    def decor(self, ctx, lay, d):
        for cx, cy, r, a in ((1.02, 0.04, 300, 70), (-0.05, 0.98, 360, 60), (0.95, 0.88, 120, 50)):
            rr = r * ctx.s
            d.ellipse((ctx.w * cx - rr, ctx.h * cy - rr, ctx.w * cx + rr, ctx.h * cy + rr), fill=(255, 255, 255, a))


# ============================================================ Sunset Duo

class SunsetDuo(Clean):
    id = "mz_sunset"
    label = "Sunset Duo"
    description = "Warm peach-to-coral glow, white cards, deep plum ink."
    accent, accent2 = (234, 88, 12), (190, 24, 93)
    text_color, muted = (60, 20, 50), (120, 70, 90)
    head_fill, badge_fill = (60, 20, 50), (60, 20, 50)
    bg_top, bg_bottom = (255, 214, 170), (251, 146, 140)
    card_line = None
    panel_line = None
    ink = (60, 20, 50)
    timer_track = (60, 20, 50, 40)
    radius = 0.36
    shadow = 40

    def decor(self, ctx, lay, d):
        r = 200 * ctx.s
        cx, cy = ctx.w * 0.8, ctx.h * 0.97
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(255, 236, 200, 110))
        for i in range(5):
            y = cy + (i - 1) * 26 * ctx.s
            d.line((cx - r * 1.3, y, cx + r * 1.3, y), fill=(251, 146, 140, 160), width=max(1, int((4 + i * 2) * ctx.s)))


# ============================================================ Ink & Gold

class InkGold(Clean):
    id = "mz_noir"
    label = "Ink & Gold"
    description = "Near-black, fine gold hairlines, elegant serif."
    display = "georgia_b"
    text_font = "georgia_b"
    expl_font = "georgia_b"
    countdown = "ring"
    label_shape = "diamond"
    accent, accent2 = (212, 175, 106), (212, 175, 106)
    text_color, muted = (246, 240, 228), (170, 160, 140)
    head_fill, badge_fill = (212, 175, 106), (18, 17, 16)
    bg_top, bg_bottom = (22, 21, 20), (10, 10, 10)
    card_fill, card_line = (24, 23, 21), (120, 100, 64)
    panel_fill, panel_line = (20, 19, 18), (212, 175, 106)
    ink = (246, 240, 228)
    timer_track = (212, 175, 106, 40)
    radius = 0.08
    shadow = 0
    line_w = 1.5
    trick, solved = "THE REASON", "ANSWER"

    def decor(self, ctx, lay, d):
        m = 28 * ctx.s
        g = (212, 175, 106)
        d.rectangle((m, m, ctx.w - m, ctx.h - m), outline=g + (120,), width=max(1, int(1.5 * ctx.s)))
        m2 = m + 10 * ctx.s
        d.rectangle((m2, m2, ctx.w - m2, ctx.h - m2), outline=g + (60,), width=max(1, int(1 * ctx.s)))
        s = 10 * ctx.s
        for cx, cy in ((m, m), (ctx.w - m, m), (m, ctx.h - m), (ctx.w - m, ctx.h - m)):
            d.polygon([(cx, cy - s), (cx + s, cy), (cx, cy + s), (cx - s, cy)], fill=g + (220,))

    def panel_face(self, img, d, W, H, k, ctx):
        self._box(d, W, H, k, ctx, self.panel_fill, self.panel_line, self.panel_alpha)
        return self.ink, 0


# ============================================================ Grid Studio

class GridStudio(Clean):
    id = "mz_grid"
    label = "Grid Studio"
    description = "Cool grey dot grid, navy type, crisp blue product UI."
    label_shape = "square"
    accent, accent2 = (37, 99, 235), (37, 99, 235)
    text_color, muted = (15, 23, 42), (100, 116, 139)
    head_fill, badge_fill = (37, 99, 235), (15, 23, 42)
    bg_top, bg_bottom = (241, 245, 249), (226, 232, 240)
    card_line = (203, 213, 225)
    panel_line = (203, 213, 225)
    ink = (15, 23, 42)
    timer_track = (15, 23, 42, 30)
    radius = 0.22
    shadow = 24

    def decor(self, ctx, lay, d):
        step = 34 * ctx.s
        r = 1.8 * ctx.s
        for i in range(int(ctx.w / step) + 2):
            for j in range(int(ctx.h / step) + 2):
                x, y = i * step, j * step
                d.ellipse((x - r, y - r, x + r, y + r), fill=(100, 116, 139, 70))


# ============================================================ Lavender Soft

class LavenderSoft(Clean):
    id = "mz_lavender"
    label = "Lavender Soft"
    description = "Pastel lilac haze, airy white cards, violet accents."
    countdown = "bubble"
    accent, accent2 = (139, 92, 246), (236, 72, 153)
    text_color, muted = (46, 16, 101), (110, 86, 160)
    head_fill, badge_fill = (91, 33, 182), (46, 16, 101)
    bg_top, bg_bottom = (243, 236, 255), (252, 231, 243)
    card_fill, card_line, card_alpha = (255, 255, 255), (255, 255, 255), 225
    panel_fill, panel_line, panel_alpha = (255, 255, 255), (255, 255, 255), 235
    ink = (46, 16, 101)
    timer_track = (46, 16, 101, 35)
    radius = 0.4
    shadow = 22
    dust = (167, 139, 250)

    def decor(self, ctx, lay, d):
        lay.alpha_composite(_orbs(ctx.w, ctx.h, [(0.1, 0.1, 360 * ctx.s, (196, 181, 253, 150)), (0.95, 0.6, 400 * ctx.s, (249, 168, 212, 130)),
                                                 (0.2, 0.95, 300 * ctx.s, (165, 180, 252, 120))], 160 * ctx.s))



RIDDLES: Dict[str, Riddle] = {cls.id: cls() for cls in (
    SlatePro, PaperWhite, MidnightGlass, MintStudio, SunsetDuo, InkGold, GridStudio, LavenderSoft, CaseFile, MidnightMoon, MindMaze, MysteryMark)}
RETIRED = {"mz_candle": "mz_noir", "mz_scroll": "mz_paper", "mz_escape": "mz_slate", "mz_oracle": "mz_lavender", "mz_jigsaw": "mz_mint", "mz_map": "mz_sunset"}
RIDDLES.update({old: RIDDLES[new] for old, new in RETIRED.items()})


def pack_templates() -> List[Dict[str, Any]]:
    return [{"id": t.id, "label": t.label, "description": t.description, "countdown": t.countdown,
             "updated_at": PACK_VERSION, "builtin": True} for tid, t in RIDDLES.items() if tid == t.id]
