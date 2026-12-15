import math
import random
from typing import Any, Dict, List

from PIL import Image, ImageDraw, ImageFilter

from .templates import (
    FONT_FILES, GREEN, GREEN_DEEP, Template, draw_check, draw_text, load_font, make_glow, particles, paste,
    radial_gradient, sketch_rect, supersample, vertical_gradient,
)

PACK_VERSION = 3


class WordTemplate(Template):
    display = "poppins_black"
    text_font = "poppins_xb"
    countdown = "ring"
    card_entrance = "pop"
    tile_style = "block"
    tile_gloss = False
    tile_font = "poppins_black"
    tile_fill = (255, 248, 231)
    tile_ink = (40, 32, 24)
    tile_edge = (196, 160, 110)
    blank_fill = (255, 255, 255)
    blank_alpha = 60
    blank_ink = (255, 255, 255)
    solved_fill = GREEN
    solved_ink = (255, 255, 255)
    solved_edge = GREEN_DEEP
    chip_fill = (255, 196, 0)
    chip_ink = (30, 24, 10)
    colors: List[tuple] = []
    level_word = "LEVEL"

    def word_tile(self, ctx, size: int, letter: str, state: str) -> Image.Image:
        blank, solved = state == "blank", state == "solved"
        fill = self.solved_fill if solved else self.blank_fill if blank else self.shown_fill(letter)
        ink = self.solved_ink if solved else self.blank_ink if blank else self.tile_ink
        edge = self.solved_edge if solved else self.tile_edge

        def paint(img, d, W, H, k):
            u = W / 100
            if self.tile_style == "outline":
                line = (self.solved_fill if solved else self.blank_ink if blank else self.tile_edge) + (255,)
                d.rounded_rectangle((5 * u, 5 * u, W - 5 * u, H - 5 * u), radius=16 * u, fill=fill + (70 if solved else 30,), outline=line, width=int(5 * u))
            elif self.tile_style == "chalk":
                col = (self.solved_fill if solved else self.tile_ink) + (235,)
                d.rounded_rectangle((12 * u, 12 * u, W - 12 * u, H - 12 * u), radius=14 * u, fill=col[:3] + (34 if solved else 18,))
                sketch_rect(d, (12 * u, 12 * u, W - 12 * u, H - 12 * u), col, max(1, int(4 * u)), ord(letter[0]), 0.9 * u, passes=1)
            elif self.tile_style == "paper":
                off = 0 if solved else 7 * u
                d.rounded_rectangle((4 * u + off, 4 * u + off, W - 4 * u, H - 4 * u), radius=12 * u, fill=self.tile_edge + (255,))
                d.rounded_rectangle((4 * u, 4 * u, W - 4 * u - off, H - 4 * u - off), radius=12 * u, fill=fill + (255,),
                                    outline=self.tile_edge + (255,), width=max(1, int(5 * u)))
            elif self.tile_style == "glass":
                d.rounded_rectangle((4 * u, 4 * u, W - 4 * u, H - 4 * u), radius=20 * u,
                                    fill=fill + (230 if solved else self.blank_alpha if blank else 70,), outline=(255, 255, 255, 170), width=max(1, int(3 * u)))
                d.rounded_rectangle((12 * u, 10 * u, W - 12 * u, 34 * u), radius=12 * u, fill=(255, 255, 255, 40))
            else:
                depth = 0 if blank else 9 * u
                if depth:
                    d.rounded_rectangle((3 * u, 3 * u + depth, W - 3 * u, H - 3 * u), radius=18 * u, fill=edge + (255,))
                d.rounded_rectangle((3 * u, 3 * u, W - 3 * u, H - 3 * u - depth), radius=18 * u,
                                    fill=fill + ((self.blank_alpha,) if blank else (255,)),
                                    outline=(self.blank_ink + (150,)) if blank else None, width=int(3 * u))
                if self.tile_gloss and not blank:
                    d.rounded_rectangle((14 * u, 8 * u, W - 14 * u, 20 * u), radius=6 * u, fill=(255, 255, 255, 80))
            cy = (H - (0 if blank or self.tile_style != "block" else 9 * u) - (0 if solved or self.tile_style != "paper" else 7 * u)) / 2
            cx = (W - (0 if solved or self.tile_style != "paper" else 7 * u)) / 2
            if blank:
                d.rounded_rectangle((cx - 24 * u, H * 0.72, cx + 24 * u, H * 0.72 + 6 * u), radius=3 * u, fill=ink + (230,))
                d.text((cx, cy - 4 * u), "?", font=load_font(FONT_FILES[self.tile_font], int(44 * u)), fill=ink + (120,), anchor="mm")
            else:
                d.text((cx, cy), letter, font=load_font(FONT_FILES[self.tile_font], int(60 * u)), fill=ink + (255,), anchor="mm")
        img = supersample(size, size, paint)
        if self.tile_style == "outline" and not blank:
            glow = make_glow(img, self.solved_fill if solved else self.tile_edge, max(2, size // 12), 1.4)
            glow.alpha_composite(img, ((glow.width - img.width) // 2, (glow.height - img.height) // 2))
            return glow
        return img

    def shown_fill(self, letter: str):
        return self.tile_fill

    def hint_chip(self, ctx, w: int, h: int, prompt: str) -> Image.Image:
        text = (prompt or "Guess the word").upper()

        def paint(img, d, W, H, k):
            f = load_font(FONT_FILES[self.display], int(H * 0.42))
            tw = min(W, f.getlength(text) + H * 1.2)
            x0 = (W - tw) / 2
            d.rounded_rectangle((x0, H * 0.08, x0 + tw, H * 0.92), radius=H * 0.42, fill=self.chip_fill + (255,))
            draw_text(d, (x0 + H * 0.4, H * 0.1, x0 + tw - H * 0.4, H * 0.9), text, self.display, H * 0.42, H * 0.2, self.chip_ink)
        return supersample(w, h, paint)

    def header(self, frame, ctx, box, number, total, alpha):
        if alpha <= 0.01:
            return
        x0, y0, x1, y1 = box
        key = (number, total, int(x1 - x0), int(y1 - y0))
        cache = self.__dict__.setdefault("_hcache", {})
        if key not in cache:
            def paint(img, d, W, H, k):
                f = load_font(FONT_FILES[self.display], int(H * 0.42))
                label = f"{self.level_word} {number}"
                pw = f.getlength(label) + H * 0.8
                d.rounded_rectangle((0, H * 0.1, pw, H * 0.9), radius=H * 0.4, fill=self.accent + (255,))
                d.text((pw / 2, H / 2), label, font=f, fill=(255, 255, 255), anchor="mm")
                f2 = load_font(FONT_FILES[self.display], int(H * 0.34))
                cnt = f"{number} / {total}"
                d.text((W, H / 2), cnt, font=f2, fill=self.text_color, anchor="rm")
                bw = W * 0.3
                bx = W - f2.getlength(cnt) - H * 0.35 - bw
                d.rounded_rectangle((bx, H * 0.44, bx + bw, H * 0.56), radius=H * 0.06, fill=self.text_color + (50,))
                d.rounded_rectangle((bx, H * 0.44, bx + bw * number / max(1, total), H * 0.56), radius=H * 0.06, fill=self.accent2 + (255,))
            if len(cache) > 64:
                cache.clear()
            cache[key] = supersample(key[2], key[3], paint)
        paste(frame, cache[key], x0, y0, alpha)

    def question_panel(self, ctx, w, h, text):
        def paint(img, d, W, H, k):
            d.rounded_rectangle((0, 0, W - 1, H - 1), radius=34 * ctx.s * k, fill=self.text_color + (24,), outline=self.accent + (255,), width=int(4 * ctx.s * k))
            draw_text(d, (40 * ctx.s * k, 28 * ctx.s * k, W - 40 * ctx.s * k, H - 28 * ctx.s * k), text, self.text_font, 84 * ctx.s * k, 26 * ctx.s * k, self.text_color)
        return supersample(w, h, paint)

    def card(self, ctx, w, h, label, text, state, index, image=None):
        good = state == "correct"

        def paint(img, d, W, H, k):
            d.rounded_rectangle((0, 0, W - 1, H - 1), radius=H * 0.3, fill=(GREEN if good else self.tile_fill) + (250,))
            ink = (255, 255, 255) if good else self.tile_ink
            d.text((H * 0.5, H / 2), label, font=load_font(FONT_FILES[self.display], int(H * 0.38)), fill=ink, anchor="mm")
            right = W - H * 0.4
            if good:
                draw_check(d, W - H * 0.55, H / 2, H * 0.36, ink, 7 * ctx.s * k)
                right = W - H * 0.95
            self._card_text(d, k, H * 0.95, H * 0.14, right, H * 0.86, text, ctx, ink, image, img, size=44)
        return supersample(w, h, paint)


class LetterTiles(WordTemplate):
    id = "wg_tiles"
    label = "Letter Tiles"
    description = "Warm teal board, chunky cream letter tiles that flip green."
    accent, accent2 = (255, 138, 61), (255, 214, 102)
    text_color, muted = (255, 255, 255), (190, 230, 228)

    def background(self, ctx):
        img = radial_gradient(ctx.w, ctx.h, (22, 128, 128), (8, 52, 62), 0.5, 0.42)
        d = ImageDraw.Draw(img, "RGBA")
        step = int(64 * ctx.s) or 1
        for y in range(0, ctx.h, step):
            for x in range((y // step % 2) * step // 2, ctx.w, step):
                d.ellipse((x - 3 * ctx.s, y - 3 * ctx.s, x + 3 * ctx.s, y + 3 * ctx.s), fill=(255, 255, 255, 16))
        return img


class NeonArcade(WordTemplate):
    id = "wg_neon"
    label = "Neon Arcade"
    description = "Dark arcade glow, outlined tiles, pink blanks, cyan letters."
    display = "anton"
    tile_font = "archivo"
    tile_style = "outline"
    tile_fill = (34, 211, 238)
    tile_ink = (230, 250, 255)
    tile_edge = (34, 211, 238)
    blank_fill = (236, 72, 153)
    blank_ink = (244, 114, 182)
    chip_fill = (236, 72, 153)
    chip_ink = (255, 255, 255)
    accent, accent2 = (168, 85, 247), (34, 211, 238)
    text_color, muted = (240, 240, 255), (160, 150, 200)
    countdown = "segments"

    def background(self, ctx):
        img = vertical_gradient(ctx.w, ctx.h, (20, 8, 44), (6, 4, 18))
        d = ImageDraw.Draw(img, "RGBA")
        hz = ctx.h * 0.82
        for i in range(-12, 13):
            d.line((ctx.w / 2 + i * 40 * ctx.s, hz, ctx.w / 2 + i * 220 * ctx.s, ctx.h), fill=(168, 85, 247, 46), width=max(1, int(2 * ctx.s)))
        for j in range(8):
            y = hz + (ctx.h - hz) * (j / 8) ** 1.7
            d.line((0, y, ctx.w, y), fill=(168, 85, 247, 46), width=max(1, int(2 * ctx.s)))
        return img

    def animate(self, frame, ctx, t):
        d = ImageDraw.Draw(frame, "RGBA")
        for x, y, z, vx, ph in particles(41, 22):
            r = (1.5 + 2.5 * z) * ctx.s
            px, py = x * ctx.w, (y * ctx.h * 0.8 + math.sin(t + ph * 6) * 8 * ctx.s)
            d.ellipse((px - r, py - r, px + r, py + r), fill=(255, 255, 255, int(60 + 120 * math.sin(t * 2.4 + ph * 9) ** 2)))


class SunnyPop(WordTemplate):
    id = "wg_sunny"
    label = "Sunny Pop"
    description = "Bright yellow sunburst, rainbow tiles, bold kid-friendly letters."
    tile_ink = (255, 255, 255)
    tile_edge = (30, 30, 40)
    blank_fill = (255, 255, 255)
    blank_alpha = 235
    blank_ink = (60, 60, 80)
    chip_fill = (30, 30, 40)
    chip_ink = (255, 214, 0)
    accent, accent2 = (239, 68, 68), (37, 99, 235)
    text_color, muted = (30, 30, 40), (90, 80, 40)
    countdown = "bubble"
    colors = [(239, 68, 68), (249, 115, 22), (37, 99, 235), (168, 85, 247), (236, 72, 153), (20, 184, 166)]

    def shown_fill(self, letter):
        return self.colors[ord(letter[0]) % len(self.colors)]

    def background(self, ctx):
        img = radial_gradient(ctx.w, ctx.h, (255, 230, 90), (255, 186, 20), 0.5, 0.4)
        d = ImageDraw.Draw(img, "RGBA")
        cx, cy, R = ctx.w / 2, ctx.h * 0.4, max(ctx.w, ctx.h)
        for i in range(24):
            a0, a1 = i * math.pi / 12, i * math.pi / 12 + math.pi / 24
            d.polygon([(cx, cy), (cx + math.cos(a0) * R, cy + math.sin(a0) * R), (cx + math.cos(a1) * R, cy + math.sin(a1) * R)], fill=(255, 255, 255, 34))
        return img


class ChalkClass(WordTemplate):
    id = "wg_chalk"
    label = "Chalk Class"
    description = "Green chalkboard, hand-drawn tiles, yellow chalk reveal."
    display = "comic_b"
    text_font = "comic_b"
    tile_font = "comic_b"
    tile_style = "chalk"
    tile_ink = (245, 245, 235)
    blank_ink = (245, 245, 235)
    solved_fill = (253, 224, 71)
    solved_ink = (253, 224, 71)
    chip_fill = (245, 245, 235)
    chip_ink = (34, 70, 50)
    accent, accent2 = (234, 88, 12), (253, 224, 71)
    text_color, muted = (245, 245, 235), (190, 210, 195)
    countdown = "sketch"
    level_word = "WORD"

    def background(self, ctx):
        img = radial_gradient(ctx.w, ctx.h, (52, 92, 70), (26, 52, 40), 0.5, 0.45)
        d = ImageDraw.Draw(img, "RGBA")
        rnd = random.Random(7)
        for _ in range(140):
            x, y = rnd.random() * ctx.w, rnd.random() * ctx.h
            ln = rnd.uniform(20, 90) * ctx.s
            d.line((x, y, x + ln, y + rnd.uniform(-6, 6) * ctx.s), fill=(255, 255, 255, rnd.randint(5, 14)), width=max(1, int(3 * ctx.s)))
        return img


class CleanType(WordTemplate):
    id = "wg_clean"
    label = "Clean Type"
    description = "Soft white studio, crisp tiles with shadows, one blue accent."
    tile_fill = (255, 255, 255)
    tile_ink = (22, 26, 34)
    tile_edge = (214, 219, 228)
    blank_fill = (37, 99, 235)
    blank_alpha = 26
    blank_ink = (37, 99, 235)
    chip_fill = (37, 99, 235)
    chip_ink = (255, 255, 255)
    accent, accent2 = (37, 99, 235), (37, 99, 235)
    text_color, muted = (22, 26, 34), (110, 118, 132)
    countdown = "bubble"

    def background(self, ctx):
        return vertical_gradient(ctx.w, ctx.h, (248, 249, 251), (231, 235, 242))


class WoodBoard(WordTemplate):
    id = "wg_wood"
    label = "Wood Board"
    description = "Warm walnut planks, ivory letter blocks, cozy game-night look."
    display = "georgia_b"
    tile_font = "georgia_b"
    tile_fill = (250, 240, 218)
    tile_ink = (74, 44, 22)
    tile_edge = (176, 128, 78)
    blank_fill = (60, 34, 18)
    blank_alpha = 120
    blank_ink = (250, 228, 190)
    chip_fill = (250, 240, 218)
    chip_ink = (74, 44, 22)
    accent, accent2 = (196, 92, 40), (250, 204, 120)
    text_color, muted = (255, 244, 225), (220, 190, 150)

    def background(self, ctx):
        img = vertical_gradient(ctx.w, ctx.h, (122, 78, 44), (78, 46, 24))
        d = ImageDraw.Draw(img, "RGBA")
        rnd = random.Random(5)
        plank = max(1, int(150 * ctx.s))
        for i, y in enumerate(range(0, ctx.h, plank)):
            d.rectangle((0, y, ctx.w, y + plank), fill=(255, 255, 255, 10 if i % 2 else 0))
            d.line((0, y, ctx.w, y), fill=(40, 20, 8, 110), width=max(1, int(3 * ctx.s)))
            for _ in range(5):
                gy = y + rnd.uniform(0.15, 0.85) * plank
                d.line((0, gy, ctx.w, gy + rnd.uniform(-8, 8) * ctx.s), fill=(40, 20, 8, rnd.randint(14, 30)), width=max(1, int(2 * ctx.s)))
        return img


class CandyPop(WordTemplate):
    id = "wg_candy"
    label = "Candy Pop"
    description = "Pink-peach gradient, glossy pastel tiles, soft bubbles."
    tile_gloss = True
    tile_ink = (255, 255, 255)
    tile_edge = (200, 90, 140)
    blank_fill = (255, 255, 255)
    blank_alpha = 200
    blank_ink = (219, 39, 119)
    chip_fill = (255, 255, 255)
    chip_ink = (219, 39, 119)
    accent, accent2 = (236, 72, 153), (255, 255, 255)
    text_color, muted = (255, 255, 255), (255, 220, 235)
    countdown = "bubble"
    colors = [(244, 114, 182), (167, 139, 250), (96, 165, 250), (52, 211, 153), (251, 146, 60)]

    def shown_fill(self, letter):
        return self.colors[ord(letter[0]) % len(self.colors)]

    def background(self, ctx):
        img = vertical_gradient(ctx.w, ctx.h, (255, 128, 176), (255, 190, 140))
        d = ImageDraw.Draw(img, "RGBA")
        for x, y, z, vx, ph in particles(17, 14):
            r = (30 + 90 * z) * ctx.s
            d.ellipse((x * ctx.w - r, y * ctx.h - r, x * ctx.w + r, y * ctx.h + r), fill=(255, 255, 255, 22))
        return img


class MidnightGold(WordTemplate):
    id = "wg_luxe"
    label = "Midnight Gold"
    description = "Deep navy, thin gold frames, elegant serif letters."
    display = "georgia_b"
    tile_font = "georgia_b"
    tile_style = "outline"
    tile_fill = (230, 190, 100)
    tile_ink = (250, 236, 200)
    tile_edge = (230, 190, 100)
    blank_fill = (230, 190, 100)
    blank_ink = (230, 190, 100)
    solved_fill = (240, 200, 110)
    solved_ink = (255, 248, 225)
    chip_fill = (230, 190, 100)
    chip_ink = (16, 22, 44)
    accent, accent2 = (200, 160, 80), (240, 200, 110)
    text_color, muted = (240, 232, 210), (150, 150, 175)
    countdown = "number"

    def background(self, ctx):
        img = radial_gradient(ctx.w, ctx.h, (28, 38, 74), (8, 10, 26), 0.5, 0.4)
        d = ImageDraw.Draw(img, "RGBA")
        m = 34 * ctx.s
        d.rectangle((m, m, ctx.w - m, ctx.h - m), outline=(230, 190, 100, 70), width=max(1, int(2 * ctx.s)))
        return img

    def animate(self, frame, ctx, t):
        d = ImageDraw.Draw(frame, "RGBA")
        for x, y, z, vx, ph in particles(9, 26):
            r = (1 + 2 * z) * ctx.s
            px, py = x * ctx.w, y * ctx.h
            d.ellipse((px - r, py - r, px + r, py + r), fill=(240, 200, 110, int(40 + 140 * math.sin(t * 1.6 + ph * 9) ** 2)))


class OceanGlass(WordTemplate):
    id = "wg_glass"
    label = "Ocean Glass"
    description = "Blue-teal gradient, frosted glass tiles, soft light blobs."
    display = "poppins_black"
    tile_style = "glass"
    tile_fill = (255, 255, 255)
    tile_ink = (255, 255, 255)
    blank_fill = (255, 255, 255)
    blank_alpha = 26
    blank_ink = (255, 255, 255)
    solved_fill = (16, 185, 129)
    chip_fill = (255, 255, 255)
    chip_ink = (14, 80, 130)
    accent, accent2 = (14, 165, 233), (255, 255, 255)
    text_color, muted = (255, 255, 255), (200, 235, 250)

    def background(self, ctx):
        img = vertical_gradient(ctx.w, ctx.h, (37, 99, 235), (13, 148, 136)).convert("RGBA")
        blobs = Image.new("RGBA", (ctx.w, ctx.h), (0, 0, 0, 0))
        d = ImageDraw.Draw(blobs)
        for cx, cy, r, col in ((0.15, 0.2, 0.45, (125, 211, 252)), (0.9, 0.55, 0.5, (94, 234, 212)), (0.3, 0.9, 0.4, (165, 180, 252))):
            R = r * ctx.w
            d.ellipse((cx * ctx.w - R, cy * ctx.h - R, cx * ctx.w + R, cy * ctx.h + R), fill=col + (90,))
        blobs = blobs.filter(ImageFilter.GaussianBlur(80 * ctx.s))
        return Image.alpha_composite(img, blobs).convert("RGB")


class ComicPaper(WordTemplate):
    id = "wg_comic"
    label = "Comic Paper"
    description = "Cream halftone paper, bold ink outlines, punchy offset shadows."
    display = "archivo"
    tile_font = "archivo"
    tile_style = "paper"
    tile_ink = (20, 20, 20)
    tile_edge = (20, 20, 20)
    blank_fill = (255, 255, 255)
    blank_ink = (20, 20, 20)
    solved_fill = (34, 197, 94)
    solved_ink = (20, 20, 20)
    solved_edge = (20, 20, 20)
    chip_fill = (20, 20, 20)
    chip_ink = (255, 222, 0)
    accent, accent2 = (239, 68, 68), (20, 20, 20)
    text_color, muted = (20, 20, 20), (90, 80, 60)
    countdown = "bubble"
    colors = [(255, 222, 0), (96, 200, 255), (255, 140, 170), (255, 170, 60)]

    def shown_fill(self, letter):
        return self.colors[ord(letter[0]) % len(self.colors)]

    def background(self, ctx):
        img = Image.new("RGB", (ctx.w, ctx.h), (255, 246, 222))
        d = ImageDraw.Draw(img, "RGBA")
        step = max(4, int(26 * ctx.s))
        for y in range(0, ctx.h, step):
            for x in range((y // step % 2) * step // 2, ctx.w, step):
                r = 2.6 * ctx.s * (0.4 + y / ctx.h)
                d.ellipse((x - r, y - r, x + r, y + r), fill=(230, 120, 60, 40))
        return img


class SunsetGlow(WordTemplate):
    id = "wg_sunset"
    label = "Sunset Glow"
    description = "Purple-to-coral sky, glowing sun, crisp white tiles."
    tile_fill = (255, 255, 255)
    tile_ink = (88, 28, 135)
    tile_edge = (251, 146, 60)
    blank_fill = (255, 255, 255)
    blank_alpha = 50
    blank_ink = (255, 255, 255)
    chip_fill = (255, 255, 255)
    chip_ink = (190, 24, 93)
    accent, accent2 = (244, 63, 94), (253, 186, 116)
    text_color, muted = (255, 255, 255), (255, 214, 220)

    def background(self, ctx):
        img = vertical_gradient(ctx.w, ctx.h, (76, 29, 149), (251, 113, 133))
        d = ImageDraw.Draw(img, "RGBA")
        cx, cy, R = ctx.w / 2, ctx.h * 0.84, ctx.w * 0.42
        for i in range(6):
            r = R * (1 + i * 0.18)
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(253, 186, 116, 18))
        d.ellipse((cx - R, cy - R, cx + R, cy + R), fill=(254, 215, 170, 150))
        for j in range(5):
            y = cy - R * 0.1 + j * R * 0.2
            d.rectangle((0, y, ctx.w, y + R * 0.06 * (1 + j * 0.5)), fill=(251, 113, 133, 150))
        return img


WORD_TEMPLATES: Dict[str, WordTemplate] = {cls.id: cls() for cls in (LetterTiles, NeonArcade, SunnyPop, ChalkClass, CleanType,
                                                                      WoodBoard, CandyPop, MidnightGold, OceanGlass, ComicPaper, SunsetGlow)}
WORD_SAMPLE = {"title": "Sample", "questions": [{"type": "open", "question": "Guess the fruit: A _ _ L E", "answer": "APPLE",
                                                 "options": [], "correctAnswer": None, "explanation": ""}]}


def word_templates() -> List[Dict[str, Any]]:
    return [{"id": t.id, "label": t.label, "description": t.description, "countdown": t.countdown,
             "group": "word", "updated_at": PACK_VERSION} for t in WORD_TEMPLATES.values()]
