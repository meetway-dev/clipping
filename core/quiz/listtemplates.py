import math
from typing import Any, Dict, List

from PIL import Image, ImageDraw

from .templates import draw_text, ease_back, font_path_for, load_font, paste, radial_gradient, supersample
from .wordtemplates import WordTemplate

PACK_VERSION = 2


def _mix(a, b, t: float):
    return tuple(int(x + (y - x) * t) for x, y in zip(a, b))


class ListBoard(WordTemplate):
    list_board = True
    display = "poppins_black"
    row_font = ""
    pattern = "dots"
    bg_inner, bg_outer = (110, 22, 36), (40, 6, 14)
    dots = (255, 255, 255, 14)
    banner_fill, banner_edge = (200, 30, 58), (120, 14, 34)
    title_ink, title_stroke, sub_ink = (255, 224, 0), (40, 6, 14), (255, 255, 255)
    word_ink, solved_word = (255, 224, 0), (74, 222, 128)
    row_ink, num_ink = (255, 255, 255), (255, 255, 255)
    row_plate = (255, 255, 255, 16)
    current_edge = (255, 224, 0)
    shadow = (20, 4, 8)
    outline = 0.05
    word_style = "text"
    tile_fill, tile_ink, tile_edge = (255, 255, 255), (30, 20, 20), (200, 200, 210)
    blank_fill = (255, 255, 255)
    bar_track, bar_fill = (255, 255, 255), (34, 197, 94)
    bar_shift = True

    def background(self, ctx):
        img = radial_gradient(ctx.w, ctx.h, self.bg_inner, self.bg_outer, 0.5, 0.35)
        d = ImageDraw.Draw(img, "RGBA")
        s, p = ctx.s, self.pattern
        if p == "dots":
            step, r = max(1, int(38 * s)), 4 * s
            for y in range(0, ctx.h, step):
                for x in range((y // step % 2) * step // 2, ctx.w, step):
                    d.ellipse((x - r, y - r, x + r, y + r), outline=self.dots, width=max(1, int(1.5 * s)))
        elif p == "halftone":
            step = max(2, int(30 * s))
            for y in range(0, ctx.h, step):
                for x in range((y // step % 2) * step // 2, ctx.w, step):
                    r = step * 0.42 * (0.25 + 0.75 * math.hypot(x / ctx.w - 0.5, y / ctx.h - 0.4))
                    d.ellipse((x - r, y - r, x + r, y + r), fill=self.dots)
        elif p == "lines":
            step = max(2, int(54 * s))
            for y in range(int(step * 1.5), ctx.h, step):
                d.line((0, y, ctx.w, y), fill=self.dots, width=max(1, int(2 * s)))
            x = int(ctx.w * 0.07)
            d.line((x, 0, x, ctx.h), fill=(239, 68, 68, 90), width=max(1, int(3 * s)))
        elif p == "grid":
            step = max(2, int(60 * s))
            for v in range(0, max(ctx.w, ctx.h), step):
                d.line((v, 0, v, ctx.h), fill=self.dots, width=1)
                d.line((0, v, ctx.w, v), fill=self.dots, width=1)
        elif p == "rays":
            cx, cy, R = ctx.w / 2, ctx.h * 0.3, max(ctx.w, ctx.h) * 1.2
            for k in range(24):
                a0, a1 = k * math.pi / 12, k * math.pi / 12 + math.pi / 24
                d.polygon([(cx, cy), (cx + R * math.cos(a0), cy + R * math.sin(a0)), (cx + R * math.cos(a1), cy + R * math.sin(a1))], fill=self.dots)
        return img

    def _stroke(self, h: float) -> int:
        return int(h * self.outline)

    def _rows_font(self) -> str:
        return self.row_font or self.display

    def banner(self, ctx, w: int, h: int, title: str, sub: str) -> Image.Image:
        def paint(img, d, W, H, k):
            dep = H * 0.06
            d.rounded_rectangle((0, dep, W, H), radius=H * 0.16, fill=self.banner_edge + (255,))
            d.rounded_rectangle((0, 0, W, H - dep), radius=H * 0.16, fill=self.banner_fill + (255,))
            top = H - dep
            split = top * (0.66 if sub else 1)
            draw_text(d, (W * 0.05, top * 0.06, W * 0.95, split), title.upper(), self.display, H * 0.42, H * 0.14, self.title_ink,
                      stroke=self._stroke(H * 0.6), stroke_fill=self.title_stroke)
            if sub:
                draw_text(d, (W * 0.05, split - top * 0.02, W * 0.95, top * 0.95), sub.upper(), self.display, H * 0.16, H * 0.08, self.sub_ink)
        return supersample(w, h, paint)

    def big_word(self, ctx, w: int, h: int, text: str, solved: bool) -> Image.Image:
        if self.word_style == "tiles":
            return self._tiles(w, h, text, solved)

        def paint(img, d, W, H, k):
            path = font_path_for(text, self.display)
            size = H * 0.9
            for _ in range(2):
                font = load_font(path, int(size))
                track = size * 0.09 if "_" in text else size * 0.02
                widths = [font.getlength(ch) for ch in text]
                total = sum(widths) + track * max(0, len(text) - 1)
                if total <= W * 0.96:
                    break
                size *= W * 0.96 / total
            x, sw = (W - total) / 2, self._stroke(size)
            ink = self.solved_word if solved else self.word_ink
            for ch, cw in zip(text, widths):
                if sw:
                    d.text((x + size * 0.035, H / 2 + size * 0.05), ch, font=font, fill=self.shadow + (150,), anchor="lm", stroke_width=sw, stroke_fill=self.shadow + (150,))
                d.text((x, H / 2), ch, font=font, fill=ink, anchor="lm", stroke_width=sw, stroke_fill=self.shadow)
                x += cw + track
        return supersample(w, h, paint)

    def reveal_word(self, w: int, h: int, cells, prog: Dict[int, float], style: str, dashes: bool, solved: bool) -> Image.Image:
        if self.word_style == "tiles":
            return self._reveal_tiles(w, h, cells, prog, style, solved)

        def paint(img, d, W, H, k):
            chars = [c[0] if c else " " for c in cells]
            path = font_path_for("".join(chars), self.display)
            size = H * 0.78
            for _ in range(2):
                font = load_font(path, int(size))
                track = size * 0.09
                widths = [font.getlength(ch) for ch in chars]
                total = sum(widths) + track * max(0, len(chars) - 1)
                if total <= W * 0.96:
                    break
                size *= W * 0.96 / total
            x, sw, cy = (W - total) / 2, self._stroke(size), H * 0.45
            base = font.getbbox("A", anchor="lm")[3]
            dy, dh = cy + base + size * 0.08, max(2, size * 0.07)
            for n, (ch, cw) in enumerate(zip(chars, widths)):
                miss = bool(cells[n] and cells[n][1])
                p = prog.get(n, 1.0) if miss else 1.0
                ink = self.solved_word if solved or (miss and p > 0) else self.word_ink
                if miss and (p < 1 or dashes):
                    d.rounded_rectangle((x + cw * 0.05, dy, x + cw * 0.95, dy + dh), radius=dh / 2,
                                        fill=(self.solved_word if p >= 1 else self.word_ink) + (255,), outline=self.shadow + (255,), width=max(1, int(dh * 0.25)))
                if ch != " " and p > 0:
                    layer = Image.new("RGBA", (int(cw + size), H), (0, 0, 0, 0))
                    ld, lx = ImageDraw.Draw(layer, "RGBA"), size / 2
                    if sw:
                        ld.text((lx + size * 0.035, cy + size * 0.05), ch, font=font, fill=self.shadow + (150,), anchor="lm", stroke_width=sw, stroke_fill=self.shadow + (150,))
                    ld.text((lx, cy), ch, font=font, fill=ink, anchor="lm", stroke_width=sw, stroke_fill=self.shadow)
                    self._animate(img, layer, x - lx, 0, (lx + cw / 2, cy), p, style, H)
                x += cw + track
        return supersample(w, h, paint)

    def _animate(self, img, layer, x, y, center, p: float, style: str, H: float):
        alpha = 1.0
        if p < 1:
            cx, cy = center
            if style == "flip":
                sy = max(0.02, abs(math.sin(p * math.pi / 2)))
                layer = layer.resize((layer.width, max(1, int(layer.height * sy))))
                y += cy * (1 - sy)
            elif style == "pop":
                sc = max(0.05, ease_back(p))
                nw, nh = max(1, int(layer.width * sc)), max(1, int(layer.height * sc))
                layer = layer.resize((nw, nh))
                x, y = x + cx - cx * sc, y + cy - cy * sc
            elif style == "drop":
                y -= (1 - p) ** 3 * H * 0.6
                alpha = min(1.0, p * 2)
            else:
                alpha = p
        paste(img, layer, x, y, alpha)

    def _reveal_tiles(self, w: int, h: int, cells, prog: Dict[int, float], style: str, solved: bool) -> Image.Image:
        def paint(img, d, W, H, k):
            n = max(1, len(cells))
            gap = H * 0.1
            t = min(H * 0.92, (W * 0.98 - gap * (n - 1)) / n)
            x, y0 = (W - (t * n + gap * (n - 1))) / 2, (H - t) / 2
            font = load_font(font_path_for("".join(c[0] for c in cells if c), self.display), int(t * 0.66))
            dep = t * 0.08
            for i, c in enumerate(cells):
                if c:
                    p = prog.get(i, 1.0) if c[1] else 1.0
                    on = solved or (c[1] and p > 0)
                    fill, edge = (self.solved_fill, self.solved_edge) if on else (self.blank_fill if c[1] else self.tile_fill, self.tile_edge)
                    if c[1] and p <= 0:
                        d.rounded_rectangle((x, y0 + dep, x + t, y0 + t), radius=t * 0.2, fill=edge + (255,))
                        d.rounded_rectangle((x, y0, x + t, y0 + t - dep), radius=t * 0.2, fill=fill + (70,), outline=edge + (255,), width=max(1, int(t * 0.05)))
                    else:
                        layer = Image.new("RGBA", (int(t), int(t) + 1), (0, 0, 0, 0))
                        ld = ImageDraw.Draw(layer, "RGBA")
                        ld.rounded_rectangle((0, dep, t, t), radius=t * 0.2, fill=edge + (255,))
                        ld.rounded_rectangle((0, 0, t, t - dep), radius=t * 0.2, fill=fill + (255,))
                        ld.text((t / 2, (t - dep) / 2), c[0], font=font, fill=self.solved_ink if on else self.tile_ink, anchor="mm")
                        self._animate(img, layer, x, y0, (t / 2, t / 2), p, style, H)
                x += t + gap
        return supersample(w, h, paint)

    def _tiles(self, w: int, h: int, text: str, solved: bool) -> Image.Image:
        def paint(img, d, W, H, k):
            n = max(1, len(text))
            gap = H * 0.1
            t = min(H * 0.92, (W * 0.98 - gap * (n - 1)) / n)
            x, y0 = (W - (t * n + gap * (n - 1))) / 2, (H - t) / 2
            font = load_font(font_path_for(text, self.display), int(t * 0.66))
            for ch in text:
                if ch != " ":
                    blank = ch == "_"
                    fill = self.solved_fill if solved else self.blank_fill if blank else self.tile_fill
                    edge = self.solved_edge if solved else self.tile_edge
                    dep = t * 0.08
                    d.rounded_rectangle((x, y0 + dep, x + t, y0 + t), radius=t * 0.2, fill=edge + (255,))
                    if blank and not solved:
                        d.rounded_rectangle((x, y0, x + t, y0 + t - dep), radius=t * 0.2, fill=fill + (70,), outline=edge + (255,), width=max(1, int(t * 0.05)))
                    else:
                        d.rounded_rectangle((x, y0, x + t, y0 + t - dep), radius=t * 0.2, fill=fill + (255,))
                        d.text((x + t / 2, y0 + (t - dep) / 2), ch, font=font, fill=self.solved_ink if solved else self.tile_ink, anchor="mm")
                x += t + gap
        return supersample(w, h, paint)

    def bar(self, ctx, w: int, h: int, frac: float) -> Image.Image:
        fill = self.bar_fill
        if self.bar_shift:
            fill = _mix((239, 68, 68), (250, 204, 21), frac / 0.5) if frac < 0.5 else _mix((250, 204, 21), self.bar_fill, (frac - 0.5) / 0.5)

        def paint(img, d, W, H, k):
            d.rounded_rectangle((0, 0, W, H), radius=H / 2, fill=self.bar_track + (255,), outline=self.shadow + (90,), width=max(1, int(H * 0.08)))
            if frac > 0.01:
                i = H * 0.16
                x1 = i + (W - 2 * i) * frac
                d.rounded_rectangle((i, i, x1, H - i), radius=(H - 2 * i) / 2, fill=fill + (255,))
                d.rounded_rectangle((i + H * 0.15, i + H * 0.08, max(i + H * 0.3, x1 - H * 0.15), H * 0.42), radius=H * 0.12, fill=(255, 255, 255, 70))
        return supersample(w, h, paint)

    def row(self, ctx, w: int, h: int, num: int, text: str, numw: float, state: str = "") -> Image.Image:
        def paint(img, d, W, H, k):
            if state != "filled" and (self.row_plate or state == "current"):
                inset = H * 0.07
                plate = self.row_plate or (255, 255, 255, 0)
                if state == "current":
                    plate = self.current_edge + (40,)
                d.rounded_rectangle((0, inset, W, H - inset), radius=H * 0.22, fill=plate,
                                    outline=self.current_edge + (255,) if state == "current" else None, width=max(1, int(H * 0.05)))
            nf = self._rows_font()
            size = H * 0.66
            font = load_font(font_path_for("0", nf), int(size))
            sw = self._stroke(size)
            if state != "filled":
                d.text((numw * k, H / 2), f"{num})", font=font, fill=self.num_ink, anchor="rm", stroke_width=sw, stroke_fill=self.shadow)
            if state == "current" and not text:
                d.text((numw * k + H * 0.3, H / 2), "?", font=font, fill=self.current_edge, anchor="lm", stroke_width=sw, stroke_fill=self.shadow)
            if text:
                x = numw * k + H * 0.3
                path = font_path_for(text, nf)
                tf = load_font(path, int(size))
                while tf.getlength(text) > W - x - H * 0.2 and size > H * 0.3:
                    size *= 0.92
                    tf = load_font(path, int(size))
                d.text((x, H / 2), text, font=tf, fill=self.row_ink, anchor="lm", stroke_width=self._stroke(size), stroke_fill=self.shadow)
        return supersample(w, h, paint)


class CrimsonBoard(ListBoard):
    id = "wl_crimson"
    label = "Crimson Board"
    description = "Deep red board, yellow word, answers fill a numbered list."
    row_plate = None
    accent, accent2 = (200, 30, 58), (255, 224, 0)
    text_color, muted = (255, 255, 255), (240, 190, 200)


class MidnightBoard(ListBoard):
    id = "wl_midnight"
    label = "Midnight Board"
    description = "Navy night board with a blue banner and cyan word."
    bg_inner, bg_outer = (28, 46, 110), (6, 10, 34)
    banner_fill, banner_edge = (37, 99, 235), (23, 55, 150)
    title_ink, title_stroke = (255, 255, 255), (10, 20, 60)
    word_ink = (103, 232, 249)
    current_edge = (103, 232, 249)
    row_plate = (255, 255, 255, 14)
    shadow = (4, 8, 28)
    accent, accent2 = (37, 99, 235), (103, 232, 249)
    text_color, muted = (255, 255, 255), (170, 190, 240)


class ChalkBoard(ListBoard):
    id = "wl_chalk"
    label = "Chalk Board"
    description = "Green chalkboard, cream banner, chalk-white answers."
    bg_inner, bg_outer = (40, 92, 66), (14, 40, 28)
    pattern = "grid"
    dots = (255, 255, 255, 9)
    banner_fill, banner_edge = (245, 240, 225), (180, 170, 140)
    title_ink, title_stroke, sub_ink = (30, 70, 48), (245, 240, 225), (70, 100, 80)
    word_ink, solved_word = (255, 255, 255), (253, 224, 71)
    row_font = "segoe_print"
    row_plate = None
    current_edge = (253, 224, 71)
    shadow = (8, 28, 18)
    outline = 0.03
    bar_fill = (253, 224, 71)
    bar_shift = False
    accent, accent2 = (40, 92, 66), (253, 224, 71)
    text_color, muted = (255, 255, 255), (200, 225, 210)


class SunnyBoard(ListBoard):
    id = "wl_sunny"
    label = "Sunny Paper"
    description = "Light cream page, orange banner, dark ink. Bright and kid friendly."
    bg_inner, bg_outer = (255, 250, 235), (253, 226, 160)
    dots = (180, 120, 20, 22)
    banner_fill, banner_edge = (249, 115, 22), (194, 65, 12)
    title_ink, title_stroke = (255, 255, 255), (154, 52, 18)
    word_ink, solved_word = (194, 65, 12), (22, 163, 74)
    row_ink, num_ink = (60, 40, 20), (194, 65, 12)
    row_plate = (255, 255, 255, 150)
    current_edge = (249, 115, 22)
    shadow = (255, 250, 235)
    outline = 0.0
    bar_track = (255, 255, 255)
    accent, accent2 = (249, 115, 22), (22, 163, 74)
    text_color, muted = (60, 40, 20), (140, 110, 70)


class NeonBoard(ListBoard):
    id = "wl_neon"
    label = "Neon Arcade"
    description = "Black arcade screen, hot pink banner, glowing cyan letters."
    display = "luckiest"
    bg_inner, bg_outer = (40, 10, 60), (5, 2, 12)
    pattern = "grid"
    dots = (236, 72, 153, 26)
    banner_fill, banner_edge = (236, 72, 153), (131, 24, 67)
    title_ink, title_stroke, sub_ink = (255, 255, 255), (80, 7, 36), (253, 230, 255)
    word_ink, solved_word = (34, 211, 238), (163, 230, 53)
    row_ink, num_ink = (255, 255, 255), (236, 72, 153)
    row_plate = (34, 211, 238, 18)
    current_edge = (34, 211, 238)
    shadow = (5, 2, 12)
    bar_track, bar_fill = (30, 20, 45), (34, 211, 238)
    bar_shift = False
    accent, accent2 = (236, 72, 153), (34, 211, 238)
    text_color, muted = (255, 255, 255), (200, 160, 220)


class NotebookBoard(ListBoard):
    id = "wl_notebook"
    label = "School Notebook"
    description = "Lined paper, blue banner, handwritten answers. Great for study channels."
    row_font = "segoe_print"
    bg_inner, bg_outer = (255, 255, 252), (236, 240, 245)
    pattern = "lines"
    dots = (96, 165, 250, 70)
    banner_fill, banner_edge = (37, 99, 235), (30, 64, 175)
    title_ink, title_stroke = (255, 255, 255), (30, 58, 138)
    word_ink, solved_word = (30, 41, 59), (22, 163, 74)
    row_ink, num_ink = (30, 64, 175), (100, 116, 139)
    row_plate = None
    current_edge = (37, 99, 235)
    shadow = (255, 255, 255)
    outline = 0.0
    bar_track = (226, 232, 240)
    accent, accent2 = (37, 99, 235), (22, 163, 74)
    text_color, muted = (30, 41, 59), (100, 116, 139)


class ComicBoard(ListBoard):
    id = "wl_comic"
    label = "Comic Pop"
    description = "Yellow halftone page, bold comic letters, thick black outlines."
    display = "bangers"
    bg_inner, bg_outer = (254, 240, 138), (250, 204, 21)
    pattern = "halftone"
    dots = (234, 88, 12, 60)
    banner_fill, banner_edge = (220, 38, 38), (17, 17, 17)
    title_ink, title_stroke, sub_ink = (255, 255, 255), (17, 17, 17), (255, 240, 200)
    word_ink, solved_word = (37, 99, 235), (22, 163, 74)
    row_ink, num_ink = (17, 17, 17), (220, 38, 38)
    row_plate = (255, 255, 255, 190)
    current_edge = (17, 17, 17)
    shadow = (255, 255, 255)
    outline = 0.07
    accent, accent2 = (220, 38, 38), (37, 99, 235)
    text_color, muted = (17, 17, 17), (90, 70, 20)


class TileBoard(ListBoard):
    id = "wl_tiles"
    label = "Ocean Tiles"
    description = "Teal sea board, each letter on its own tile, empty tiles for missing letters."
    display = "lilita"
    word_style = "tiles"
    bg_inner, bg_outer = (20, 140, 150), (8, 50, 70)
    dots = (255, 255, 255, 12)
    banner_fill, banner_edge = (255, 255, 255), (148, 190, 200)
    title_ink, title_stroke, sub_ink = (8, 80, 100), (255, 255, 255), (20, 120, 140)
    tile_fill, tile_ink, tile_edge = (255, 255, 255), (8, 60, 80), (120, 170, 185)
    blank_fill = (255, 255, 255)
    row_ink, num_ink = (255, 255, 255), (253, 224, 71)
    row_plate = (255, 255, 255, 20)
    current_edge = (253, 224, 71)
    shadow = (6, 40, 55)
    outline = 0.04
    accent, accent2 = (20, 140, 150), (253, 224, 71)
    text_color, muted = (255, 255, 255), (180, 220, 225)


class GoldBoard(ListBoard):
    id = "wl_gold"
    label = "Black Gold"
    description = "Premium black and gold with tall bold letters and sun rays."
    display = "anton"
    bg_inner, bg_outer = (40, 34, 24), (8, 7, 5)
    pattern = "rays"
    dots = (250, 204, 21, 10)
    banner_fill, banner_edge = (234, 179, 8), (133, 77, 14)
    title_ink, title_stroke, sub_ink = (20, 16, 8), (234, 179, 8), (60, 40, 8)
    word_ink, solved_word = (250, 204, 21), (255, 255, 255)
    row_ink, num_ink = (255, 255, 255), (234, 179, 8)
    row_plate = (250, 204, 21, 14)
    current_edge = (250, 204, 21)
    shadow = (0, 0, 0)
    outline = 0.03
    bar_track, bar_fill = (50, 44, 30), (250, 204, 21)
    bar_shift = False
    accent, accent2 = (234, 179, 8), (255, 255, 255)
    text_color, muted = (255, 255, 255), (200, 180, 130)


class CandyBoard(ListBoard):
    id = "wl_candy"
    label = "Candy Pop"
    description = "Pastel pink and purple, round friendly letters. Kids and fun facts."
    display = "lilita"
    bg_inner, bg_outer = (253, 242, 248), (233, 213, 255)
    dots = (168, 85, 247, 30)
    banner_fill, banner_edge = (168, 85, 247), (107, 33, 168)
    title_ink, title_stroke, sub_ink = (255, 255, 255), (88, 28, 135), (250, 232, 255)
    word_ink, solved_word = (219, 39, 119), (22, 163, 74)
    row_ink, num_ink = (88, 28, 135), (219, 39, 119)
    row_plate = (255, 255, 255, 170)
    current_edge = (219, 39, 119)
    shadow = (255, 255, 255)
    outline = 0.05
    accent, accent2 = (168, 85, 247), (219, 39, 119)
    text_color, muted = (88, 28, 135), (150, 100, 180)


LIST_TEMPLATES: Dict[str, ListBoard] = {cls.id: cls() for cls in (
    CrimsonBoard, MidnightBoard, NeonBoard, TileBoard, ComicBoard, NotebookBoard, ChalkBoard, SunnyBoard, GoldBoard, CandyBoard)}
LIST_SAMPLE = {"title": "Guess the Math Terms", "questions": [
    {"type": "open", "question": f"Guess the math term: {masked}", "answer": answer, "options": [], "correctAnswer": None, "explanation": ""}
    for masked, answer in (("A N _ L E", "ANGLE"), ("D I _ I D E", "DIVIDE"), ("P E R C _ N T", "PERCENT"), ("T R I _ N G L E", "TRIANGLE"))]}


def list_templates() -> List[Dict[str, Any]]:
    return [{"id": t.id, "label": t.label, "description": t.description, "countdown": "bar",
             "group": "list", "updated_at": PACK_VERSION} for t in LIST_TEMPLATES.values()]
