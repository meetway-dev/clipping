import math
from typing import Any, Dict, List

from PIL import Image, ImageDraw

from .templates import FONT_FILES, GREEN, Template, draw_check, draw_text, load_font, paste, radial_gradient, supersample

PACK_VERSION = 1
LEVELS = ("easy", "medium", "hard", "expert")
LEVEL_LABELS = {"easy": "EASY", "medium": "MEDIUM", "hard": "HARD", "expert": "IMPOSSIBLE"}
HOOKS = [("ONLY GENIUSES CAN", "SOLVE THIS"), ("PROVE YOU'RE A", "GENIUS"), ("SOLVE THIS", "PROBLEM"),
         ("CAN YOU", "SOLVE IT?"), ("THINK", "FAST!"), ("ONLY 1% CAN", "ANSWER THIS")]
YELLOW = (255, 222, 0)


class MathTemplate(Template):
    display = "poppins_black"
    text_font = "poppins_black"
    countdown = "bar"
    card_entrance = "pop"
    row_options = True
    text_color, muted = (255, 255, 255), (230, 230, 240)
    accent, accent2 = (124, 58, 237), YELLOW
    star_fill = (124, 58, 237)
    letter_fill = (239, 35, 80)
    pattern = "ABCD"
    levels: Dict[str, tuple] = {}

    def level_of(self, ctx) -> str:
        lvl = getattr(ctx, "level", "")
        return lvl if lvl in LEVELS else "easy"

    def level_background(self, ctx, level: str) -> Image.Image:
        inner, outer = self.levels.get(level) or self.levels["easy"]
        img = radial_gradient(ctx.w, ctx.h, inner, outer, 0.5, 0.45)
        d = ImageDraw.Draw(img, "RGBA")
        step = int(170 * ctx.s) or 1
        f = load_font(FONT_FILES["poppins_black"], int(step * 0.32))
        for row, y in enumerate(range(-step // 2, ctx.h + step, step)):
            for col, x in enumerate(range((row % 2) * step // 2 - step // 2, ctx.w + step, step)):
                r = step * 0.26
                d.rounded_rectangle((x - r, y - r, x + r, y + r), radius=r * 0.3, outline=(255, 255, 255, 16), width=max(1, int(4 * ctx.s)))
                d.text((x, y), self.pattern[(row + col) % len(self.pattern)], font=f, fill=(255, 255, 255, 11), anchor="mm")
        return img

    def background(self, ctx):
        return self.level_background(ctx, "easy")

    def header(self, frame, ctx, box, number, total, alpha):
        if alpha <= 0.01:
            return
        x0, y0, x1, y1 = box
        level = self.level_of(ctx)
        key = (number, level, int(x1 - x0), int(y1 - y0))
        cache = self.__dict__.setdefault("_hcache", {})
        if key not in cache:
            W, H = key[2], int(key[3] * 1.9)
            lead, hot = HOOKS[(number - 1) % len(HOOKS)]

            def paint(img, d, PW, PH, k):
                h = PH / 1.9
                cx, cy, R = h * 0.95, h * 0.95, h * 0.9
                pts = [(cx + math.cos(math.pi / 2 * 3 + i * math.pi / 5) * (R if i % 2 == 0 else R * 0.5),
                        cy + math.sin(math.pi / 2 * 3 + i * math.pi / 5) * (R if i % 2 == 0 else R * 0.5)) for i in range(10)]
                d.polygon(pts, fill=self.star_fill + (255,), outline=(255, 255, 255, 255), width=max(1, int(4 * k)))
                d.text((cx, cy + R * 0.12), str(number), font=load_font(FONT_FILES[self.display], int(R * 0.62)), fill=(255, 255, 255), anchor="mm")
                f = load_font(FONT_FILES[self.display], int(h * 0.62))
                gap = h * 0.25
                lw, hw = f.getlength(lead), f.getlength(hot)
                scale = min(1.0, (PW - 4.4 * R) / max(1, lw + gap + hw))
                if scale < 1:
                    f = load_font(FONT_FILES[self.display], max(8, int(h * 0.62 * scale)))
                    lw, hw, gap = f.getlength(lead), f.getlength(hot), gap * scale
                tx = (PW - lw - gap - hw) / 2
                d.text((tx, h * 0.55), lead, font=f, fill=(255, 255, 255), anchor="lm")
                d.text((tx + lw + gap, h * 0.55), hot, font=f, fill=YELLOW, anchor="lm")
                label = f"Level: {LEVEL_LABELS[level].title()}"
                pf = load_font(FONT_FILES["poppins_xb"], int(h * 0.42))
                pw = pf.getlength(label) + h * 0.9
                px = (PW - pw) / 2
                d.rounded_rectangle((px, h * 1.12, px + pw, h * 1.86), radius=h * 0.2, fill=self.level_pill(level) + (255,))
                d.text((PW / 2, h * 1.49), label, font=pf, fill=(255, 255, 255), anchor="mm")
            if len(cache) > 64:
                cache.clear()
            cache[key] = supersample(W, H, paint)
        paste(frame, cache[key], x0, y0, alpha)
        if not ctx.portrait:
            self._ladder(frame, ctx, level, alpha)

    def level_pill(self, level: str):
        return {"easy": (34, 160, 70), "medium": (234, 88, 12), "hard": (29, 78, 216), "expert": (124, 58, 237)}[level]

    def _ladder(self, frame, ctx, level, alpha):
        key = ("ladder", level, ctx.w, ctx.h)
        cache = self.__dict__.setdefault("_hcache", {})
        if key not in cache:
            row = 46 * ctx.s
            W, H = int(300 * ctx.s), int(row * 4)

            def paint(img, d, PW, PH, k):
                rh = PH / 4
                for i, name in enumerate(LEVELS):
                    on = name == level
                    f = load_font(FONT_FILES["poppins_black"], int(rh * (0.62 if on else 0.5)))
                    y = rh * (i + 0.5)
                    if on:
                        tw = f.getlength(LEVEL_LABELS[name])
                        d.rounded_rectangle((0, y - rh * 0.46, tw + rh * 0.6, y + rh * 0.46), radius=rh * 0.2, fill=(0, 0, 0, 90), outline=YELLOW + (255,), width=max(1, int(2 * k)))
                    d.text((rh * 0.3, y), LEVEL_LABELS[name], font=f, fill=(YELLOW if on else (255, 255, 255)) + (255 if on else 190,), anchor="lm")
            cache[key] = supersample(W, H, paint)
        img = cache[key]
        paste(frame, img, 24 * ctx.s, ctx.h - img.height - 22 * ctx.s, alpha)

    def question_panel(self, ctx, w, h, text):
        def paint(img, d, W, H, k):
            size, pad = 150 * ctx.s * k, 20 * ctx.s * k
            sh = 6 * ctx.s * k
            draw_text(d, (pad + sh, pad + sh, W - pad + sh, H - pad + sh), text, self.text_font, size, 40 * ctx.s * k, (0, 0, 0, 70))
            draw_text(d, (pad, pad, W - pad, H - pad), text, self.text_font, size, 40 * ctx.s * k, (255, 255, 255))
        return supersample(w, h, paint)

    def card(self, ctx, w, h, label, text, state, index, image=None):
        good = state == "correct"

        def paint(img, d, W, H, k):
            r = H * 0.5
            d.rounded_rectangle((r * 0.5, H * 0.1, W - 2, H * 0.9), radius=H * 0.18, fill=(255, 255, 255, 255),
                                outline=(GREEN + (255,)) if good else None, width=max(1, int(6 * ctx.s * k)))
            d.ellipse((2, 2, H - 2, H - 2), fill=(GREEN if good else self.letter_fill) + (255,), outline=(255, 255, 255, 255), width=max(1, int(5 * ctx.s * k)))
            if good:
                draw_check(d, r, r, H * 0.42, (255, 255, 255), 8 * ctx.s * k)
            else:
                d.text((r, r), label, font=load_font(FONT_FILES[self.display], int(H * 0.46)), fill=(255, 255, 255), anchor="mm")
            self._card_text(d, k, H * 1.05, H * 0.18, W - H * 0.35, H * 0.82, text, ctx, (24, 24, 32), image, img, size=56)
        return supersample(w, h, paint)


class MathBlitz(MathTemplate):
    id = "mt_blitz"
    label = "Math Blitz"
    description = "Level-colored boards: green easy, orange medium, blue hard, purple impossible."
    levels = {"easy": ((60, 205, 100), (20, 135, 60)), "medium": ((255, 120, 70), (214, 60, 30)),
              "hard": ((70, 140, 250), (25, 70, 200)), "expert": ((200, 60, 210), (100, 25, 120))}


class MathCandy(MathTemplate):
    id = "mt_candy"
    label = "Math Candy"
    description = "Pink, violet and teal candy boards with question-mark patterns."
    pattern = "?!+="
    star_fill = (236, 72, 153)
    letter_fill = (124, 58, 237)
    levels = {"easy": ((45, 212, 191), (13, 148, 136)), "medium": ((244, 114, 182), (219, 39, 119)),
              "hard": ((167, 139, 250), (109, 40, 217)), "expert": ((251, 113, 133), (159, 18, 57))}

    def level_pill(self, level):
        return {"easy": (15, 118, 110), "medium": (190, 24, 93), "hard": (91, 33, 182), "expert": (136, 19, 55)}[level]


class MathNight(MathTemplate):
    id = "mt_night"
    label = "Math Night"
    description = "Dark navy chalkboard feel with glowing level colors."
    pattern = "+-×÷"
    star_fill = (234, 179, 8)
    letter_fill = (59, 130, 246)
    levels = {"easy": ((22, 78, 64), (6, 26, 24)), "medium": ((90, 50, 20), (28, 14, 6)),
              "hard": ((25, 48, 110), (6, 12, 34)), "expert": ((80, 20, 90), (20, 4, 28))}


MATH_TEMPLATES: Dict[str, MathTemplate] = {cls.id: cls() for cls in (MathBlitz, MathCandy, MathNight)}
MATH_SAMPLE = {"title": "Sample", "questions": [{"question": "4 + 8 = ?", "options": [{"id": "A", "text": "11"}, {"id": "B", "text": "13"}, {"id": "C", "text": "12"}],
                                                 "correctAnswer": "C", "explanation": "", "difficulty": "easy", "kind": "math"}]}


def math_templates() -> List[Dict[str, Any]]:
    return [{"id": t.id, "label": t.label, "description": t.description, "countdown": t.countdown,
             "group": "math", "updated_at": PACK_VERSION} for t in MATH_TEMPLATES.values()]
