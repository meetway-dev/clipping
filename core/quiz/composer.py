import copy
import math
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageColor, ImageDraw, ImageFilter, ImageOps

from .templates import (
    GREEN, Ctx, clamp, contain, draw_check, ease_back, ease_in, ease_out, get_template, load_font, make_glow,
    paste, particles, FONT_FILES, OVERFLOW, TEMPLATES, font_path_for, fit_text,
)
from . import stickman
from .oddone import grid_answer
EXPL_MARK_RE = re.compile(r"(?m)^\s*(?:[-*+>]+|\d+[.)]|[a-zA-Z][.)](?=\s))\s+")
EXPL_SYM_RE = re.compile(r"\s*(?:=>|->|-->|<-|[\u2190-\u21ff\u2022\u2023\u2043\u25a0-\u25ff\u2700-\u27bf\u2b00-\u2bff\u2605\u2606\u2713\u2714\U0001f300-\U0001faff\ufe0f])\s*")


def clean_explanation(text: str) -> str:
    out = ""
    for line in str(text or "").replace("**", "").replace("__", "").split("\n"):
        line = re.sub(r"\s+", " ", EXPL_SYM_RE.sub(" ", EXPL_MARK_RE.sub("", line))).strip(" ,;:")
        if line:
            out += line if not out else (" " if out[-1] in ".!?" or line[0].islower() else ". ") + line
    return out + "." if out and out[-1] not in ".!?" else out


from .timeline import (
    build_timeline, countdown_fraction, countdown_value, frame_size, normalize_settings, segment_at,
)


SAFE_PORTRAIT = (0.08, 0.055, 0.92, 0.75)
SAFE_LANDSCAPE = (0.05, 0.07, 0.95, 0.88)


def compute_layout(w: int, h: int, n_opts: int, has_image: bool, timer_pos: str = "middle", safe_area: bool = True) -> Dict[str, Any]:
    s = min(w, h) / 1080
    portrait = h > w * 1.2
    if safe_area:
        fx0, fy0, fx1, fy1 = SAFE_PORTRAIT if portrait else SAFE_LANDSCAPE
        safe = (w * fx0, h * fy0, w * fx1, h * fy1)
    else:
        m = (56 if portrait else 80) * s
        safe = (m, h * 0.035, w - m, h * 0.965) if portrait else (m, h * 0.04, w - m, h * 0.975)
    sx0, sy0, sx1, sy1 = safe
    sh = sy1 - sy0
    header = (sx0, sy0, sx1, sy0 + (90 if portrait else 80) * s)
    sizes = {"q": 0.22, "t": 0.2, "o": 0.54} if portrait else {"q": 0.24, "t": 0.23, "o": 0.39}
    order = {"top": "tqo", "bottom": "qot"}.get(timer_pos, "qto")
    bands, y = {}, max(0.09 if portrait else 0.13, (header[3] - sy0) / sh + 0.025)
    fit = min(1.0, (1 - y - 0.03) / sum(sizes.values()))
    for key in order:
        bands[key] = (sx0, sy0 + sh * y, sx1, sy0 + sh * (y + sizes[key] * fit))
        y += sizes[key] * fit + 0.015
    qr, timer, orr = bands["q"], bands["t"], bands["o"]
    cols = 1 if portrait else (2 if n_opts > 1 else 1)
    image_box = None
    if has_image:
        x0, y0, x1, y1 = qr
        if portrait:
            image_box = (x0, y0, x1, y0 + (y1 - y0) * 0.55)
            qr = (x0, y0 + (y1 - y0) * 0.58, x1, y1)
        else:
            image_box = (x0, y0, x0 + (x1 - x0) * 0.3, y1)
            qr = (x0 + (x1 - x0) * 0.32, y0, x1, y1)
    rows = max(1, math.ceil(n_opts / cols))
    gap = (22 if portrait else 26) * s
    max_h = (200 if portrait else 175) * s
    ox0, oy0, ox1, oy1 = orr
    card_h = min(max_h, (oy1 - oy0 - gap * (rows - 1)) / rows)
    card_w = (ox1 - ox0 - gap * (cols - 1)) / cols
    total_h = rows * card_h + (rows - 1) * gap
    top = oy0 + (oy1 - oy0 - total_h) / 2
    cards = []
    for i in range(n_opts):
        r, c = divmod(i, cols)
        in_row = min(cols, n_opts - r * cols)
        row_w = in_row * card_w + (in_row - 1) * gap
        x = ox0 + (ox1 - ox0 - row_w) / 2 + c * (card_w + gap)
        y = top + r * (card_h + gap)
        cards.append((x + card_w / 2, y + card_h / 2, int(card_w), int(card_h)))
    ew = (sx1 - sx0) * (1.0 if portrait else 0.78)
    eh = sh * (0.4 if portrait else 0.46)
    return {"header": header, "question": qr, "image": image_box, "cards": cards, "timer": timer, "safe": safe, "options": orr,
            "explanation": (int(ew), int(eh)), "portrait": portrait, "s": s}


class QuizComposer:
    def __init__(self, quiz: Dict[str, Any], settings: Dict[str, Any], assets_dir: Optional[Path] = None,
                 narration: Optional[Dict[str, float]] = None, size: Optional[Tuple[int, int]] = None):
        self.settings = normalize_settings(settings)
        self.quiz = quiz
        self.questions = quiz.get("questions") or []
        self.w, self.h = size or frame_size(self.settings)
        self.ctx = Ctx(self.w, self.h)
        self.tpl = get_template(self.settings["template"])
        self.assets_dir = Path(assets_dir) if assets_dir else None
        self.timeline = build_timeline(quiz, self.settings, narration)
        self._cache: Dict[Any, Any] = {}
        self._bg: Optional[Image.Image] = None
        self._g = (0.0, 1.0, 1.0)

    @property
    def duration(self) -> float:
        return self.timeline["duration"]

    def asset(self, name: str) -> Optional[Image.Image]:
        if not name or not self.assets_dir:
            return None
        key = ("asset", name)
        if key not in self._cache:
            path = self.assets_dir / Path(name).name
            img = None
            if path.is_file():
                try:
                    with Image.open(path) as src:
                        img = ImageOps.exif_transpose(src).convert("RGBA")
                        img.thumbnail((2400, 2400))
                except (OSError, ValueError):
                    img = None
            self._cache[key] = img
        return self._cache[key]

    def _background(self, t: float) -> Image.Image:
        if self._bg is None:
            ai_bg = self.settings["background_image"] == self.settings["ai_visuals"]["generated"].get("background_image")
            custom = None if ai_bg and getattr(self.tpl, "spec", {}).get("art", {}).get("background") else self.asset(self.settings["background_image"])
            if custom is not None:
                bg = ImageOps.fit(custom.convert("RGB"), (self.w, self.h), Image.LANCZOS)
                if ai_bg:
                    bg = Image.blend(self.tpl.background(self.ctx).convert("RGB"), bg, 0.3)
                else:
                    bg = Image.blend(bg, Image.new("RGB", bg.size, (0, 0, 0)), 0.45)
            else:
                bg = self.tpl.background(self.ctx)
            self._bg = bg.convert("RGB")
            self._watermark(self._bg)
        frame = self._bg.copy()
        self.tpl.animate(frame, self.ctx, t)
        return frame

    def _watermark(self, bg: Image.Image):
        name = self.settings["channel_name"].strip()
        sy1 = compute_layout(self.w, self.h, 4, False, safe_area=self.settings["safe_area"])["safe"][3]
        room = self.h - sy1
        s = self.ctx.s
        if not name or room < 40 * s or self.tpl.id not in TEMPLATES:
            return
        size = min(96 * s, room * 0.55)
        font = load_font(font_path_for(name, "poppins_black"), int(size))
        track = size * 0.08
        widths = [font.getlength(ch) for ch in name]
        tw = sum(widths) + track * (len(name) - 1)
        layer = Image.new("RGBA", bg.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        x, cy = (self.w - tw) / 2, sy1 + room * 0.42
        for ch, cw in zip(name, widths):
            d.text((x, cy), ch, font=font, fill=self.tpl.text_color[:3] + (46,), anchor="lm")
            x += cw + track
        bg.paste(Image.alpha_composite(bg.convert("RGBA"), layer).convert("RGB"))

    def _put(self, frame: Image.Image, img: Image.Image, cx: float, cy: float, alpha: float = 1.0, scale: float = 1.0):
        dx, ga, gs = self._g
        alpha *= ga
        scale *= gs
        if alpha <= 0.01 or scale <= 0.02:
            return
        cx = self.w / 2 + (cx - self.w / 2) * gs + dx
        cy = self.h / 2 + (cy - self.h / 2) * gs
        if abs(scale - 1) > 0.004:
            img = img.resize((max(1, int(img.width * scale)), max(1, int(img.height * scale))), Image.BILINEAR)
        paste(frame, img, cx - img.width / 2, cy - img.height / 2, alpha)

    def _qdata(self, i: int) -> Dict[str, Any]:
        key = ("q", i)
        if key in self._cache:
            return self._cache[key]
        q = self.questions[i]
        opts, correct_id = self._choices(q)
        qimg = self.asset(q.get("image") or "")
        after = q.get("visual") == "ai"
        L = compute_layout(self.w, self.h, len(opts), qimg is not None and not after, self.settings["timer_position"], self.settings["safe_area"])
        x0, y0, x1, y1 = L["question"]
        data = {"layout": L, "panel": self.tpl.question_panel(self.ctx, int(x1 - x0), int(y1 - y0), q.get("question") or "")}
        if qimg is not None and not after:
            ix0, iy0, ix1, iy1 = L["image"]
            data["image"] = contain(qimg, int(ix1 - ix0), int(iy1 - iy0))
        cards = []
        for j, o in enumerate(opts):
            _, _, cw, ch = L["cards"][j]
            oimg = self.asset(o.get("image") or "")
            hidden = "?" if q.get("type") == "open" else o.get("text") or ""
            normal = self.tpl.card(self.ctx, cw, ch, o["id"], hidden, "normal", j, oimg)
            correct = self.tpl.card(self.ctx, cw, ch, o["id"], o.get("text") or "", "correct", j, oimg) if o["id"] == correct_id else None
            cards.append({"normal": normal, "correct": correct})
        data["cards"] = cards
        fx0, fy0, fx1, fy1 = L["timer"]
        answer = next((o for o in opts if o["id"] == correct_id), None)
        ew, eh = L["explanation"]
        bw = ew
        ec = copy.copy(self.ctx)
        ec.s *= 1.3 if L["portrait"] else 1.15
        bh = int(min(fy1 - fy0, 190 * ec.s))
        label = (answer["text"] if q.get("type") == "open" else f"{answer['id']}. {answer['text']}") if answer else ""
        if q.get("grid"):
            self._grid_data(data, q["grid"], L["options"])
            label = grid_answer(q["grid"])
        data["badge"] = self.tpl.badge(self.ctx, bw, bh, label)
        expl = clean_explanation(q.get("explanation"))
        if expl:
            s = ec.s
            _, lines, line_h = fit_text(expl, self.tpl.expl_font, ew - 80 * s, eh - 170 * s, self.tpl.expl_size * s, 30 * s)
            eh = int(min(eh, 170 * s + len(lines) * line_h))
            data["explanation"] = self.tpl.explanation_panel(ec, ew, eh, expl)
            data["stack"] = self._stack(L, data["badge"], data["explanation"], qimg if after else None)
        self._cache = {k: v for k, v in self._cache.items() if not (isinstance(k, tuple) and k[0] == "q" and abs(k[1] - i) > 1)}
        self._cache[key] = data
        return data

    @staticmethod
    def _image_reveal(img: Image.Image, mode: str, p: float) -> Image.Image:
        if p >= 1:
            return img
        hold = (1 - p) ** 0.7
        if mode == "zoom":
            z = 1 + 4 * hold
            w, h = img.size
            cw, ch = max(1, int(w / z)), max(1, int(h / z))
            box = ((w - cw) // 2, (h - ch) // 2, (w + cw) // 2, (h + ch) // 2)
            return img.resize((w, h), Image.BILINEAR, box=box)
        radius = max(img.size) * 0.05 * hold
        return img.filter(ImageFilter.GaussianBlur(radius)) if radius >= 0.5 else img

    @staticmethod
    def _choices(q: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], Optional[str]]:
        if q.get("type") == "open":
            return [{"id": "?", "text": q.get("answer") or ""}], "?"
        return q.get("options") or [], q.get("correctAnswer")

    def _grid_data(self, data: Dict[str, Any], g: Dict[str, Any], box):
        s = self.ctx.s
        pad = 26 * s
        cw = (box[2] - box[0] - 2 * pad) / g["cols"]
        ch = min(cw * 1.3, (box[3] - box[1] - 2 * pad) / g["rows"])
        cw = min(cw, ch * 1.3)
        cell = min(cw, ch)
        shades = str(g["base"]).startswith("#")
        if shades:
            cw = ch = cell
        pw, ph = int(cw * g["cols"] + 2 * pad), int(ch * g["rows"] + 2 * pad)
        font = load_font(FONT_FILES["poppins_xb"], max(8, int(cell * 0.78)))

        def paint(hit: bool) -> Image.Image:
            img = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            if not hit:
                d.rounded_rectangle((0, 0, pw - 1, ph - 1), radius=int(30 * s), fill=(255, 255, 255, 246),
                                    outline=self.tpl.accent + (255,), width=max(2, int(6 * s)))
            for r in range(g["rows"]):
                for c in range(g["cols"]):
                    odd = (r, c) == (g["row"], g["col"])
                    if shades:
                        gap = cell * 0.07
                        box = (pad + c * cw + gap, pad + r * ch + gap, pad + (c + 1) * cw - gap, pad + (r + 1) * ch - gap)
                        if not hit:
                            d.rounded_rectangle(box, radius=int(cell * 0.18), fill=ImageColor.getrgb(g["odd"] if odd else g["base"]))
                        elif not odd:
                            d.rounded_rectangle(box, radius=int(cell * 0.18), fill=(255, 255, 255, 200))
                        continue
                    if hit and not odd:
                        color = (255, 255, 255, 170)
                    else:
                        color = GREEN + (255,) if hit else (28, 28, 38, 255)
                    d.text((pad + (c + 0.5) * cw, pad + (r + 0.5) * ch), g["odd"] if odd else g["base"], font=font, fill=color, anchor="mm")
            return img

        data["grid"] = paint(False)
        data["grid_hit"] = paint(True)
        size = int(cell * 1.25)
        ring = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        ImageDraw.Draw(ring).ellipse((size * 0.06, size * 0.06, size * 0.94, size * 0.94), outline=GREEN + (255,), width=max(3, int(cell * 0.09)))
        data["ring"] = ring
        data["ring_glow"] = make_glow(ring, GREEN, int(16 * s), 1.8)
        data["odd_at"] = (pad + (g["col"] + 0.5) * cw - pw / 2, pad + (g["row"] + 0.5) * ch - ph / 2)

    def _glow(self, i: int, j: int, img: Image.Image) -> Image.Image:
        key = ("glow", i, j)
        if key not in self._cache:
            self._cache[key] = make_glow(img, GREEN, int(26 * self.ctx.s), 2.2)
        return self._cache[key]

    def _stamp(self, size: int) -> Image.Image:
        key = ("stamp", size)
        if key not in self._cache:
            k = 2
            S = size * k
            img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
            d = ImageDraw.Draw(img, "RGBA")
            d.ellipse((S * 0.04, S * 0.04, S * 0.96, S * 0.96), fill=GREEN + (255,), outline=(255, 255, 255, 255), width=int(S * 0.06))
            draw_check(d, S / 2, S / 2, S * 0.55, (255, 255, 255), S * 0.1)
            self._cache[key] = img.resize((size, size), Image.LANCZOS)
        return self._cache[key]

    def _confetti(self, frame: Image.Image, cx: float, cy: float, cw: float, ch: float, rp: float, seed: int):
        s = self.ctx.s
        d = ImageDraw.Draw(frame, "RGBA")
        colors = (GREEN, self.tpl.accent, self.tpl.accent2, (250, 204, 21), (236, 72, 153), (255, 255, 255))
        fade = 1 - clamp((rp - 1.1) / 0.7)
        for n, (x, y, z, vx, ph) in enumerate(particles(900 + seed, 72)):
            ang = (x - 0.5) * math.pi * 1.6 - math.pi / 2
            speed = (380 + 620 * y) * s
            px = cx + (x - 0.5) * cw * 0.8 + math.cos(ang) * speed * rp
            py = cy + math.sin(ang) * speed * rp + 900 * s * rp * rp
            r = (6 + 9 * z) * s
            spin = ph * 6 + rp * 9
            w2, h2 = r, r * abs(math.cos(spin)) * 0.6 + 1
            d.rectangle((px - w2, py - h2, px + w2, py + h2), fill=colors[n % len(colors)] + (int(255 * fade),))

    def _text_img(self, text: str, key: str, size: float, color) -> Image.Image:
        ck = ("txt", text, key, int(size), color)
        if ck not in self._cache:
            f = load_font(font_path_for(text, key) if key not in FONT_FILES else FONT_FILES[key], int(size))
            bbox = f.getbbox(text)
            img = Image.new("RGBA", (max(1, bbox[2] - bbox[0] + 8), max(1, bbox[3] - bbox[1] + 8)), (0, 0, 0, 0))
            ImageDraw.Draw(img).text((4 - bbox[0], 4 - bbox[1]), text, font=f, fill=color)
            self._cache[ck] = img
        return self._cache[ck]

    def render_frame(self, t: float) -> Image.Image:
        t = clamp(t, 0.0, max(0.0, self.duration - 1e-6))
        frame = self._background(t)
        seg = segment_at(self.timeline, t)
        self._g = (0.0, 1.0, 1.0)
        if seg is None:
            return frame
        if seg["kind"] == "intro":
            self._title_scene(frame, seg, t, intro=True)
        elif seg["kind"] == "outro":
            self._title_scene(frame, seg, t, intro=False)
        else:
            self._question_scene(frame, seg, t)
        self._g = (0.0, 1.0, 1.0)
        logo = self.asset(self.settings["logo"])
        if logo is not None and seg["kind"] == "question":
            key = ("logo_small",)
            if key not in self._cache:
                self._cache[key] = contain(logo, int(self.w * 0.16), int(90 * self.ctx.s))
            small = self._cache[key]
            paste(frame, small, self.w - small.width - 24 * self.ctx.s, self.h - small.height - 18 * self.ctx.s, 0.85)
        return frame

    def _title_scene(self, frame: Image.Image, seg: Dict[str, Any], t: float, intro: bool):
        s = self.ctx.s
        n = len(self.questions)
        key = ("title", intro)
        sx0, sy0, sx1, sy1 = compute_layout(self.w, self.h, 1, False, safe_area=self.settings["safe_area"])["safe"]
        if key not in self._cache:
            cw = int(min(self.w * 0.86, sx1 - sx0))
            ch = int(min(self.h * (0.42 if self.ctx.portrait else 0.6), (sy1 - sy0) * 0.72))
            if intro:
                card = self.tpl.title_card(self.ctx, cw, ch, self.settings["intro_title"] or self.quiz.get("title") or "Quiz Time",
                                           self.settings["intro_subtitle"], "1 QUESTION" if n == 1 else f"{n} QUESTIONS")
            else:
                card = self.tpl.title_card(self.ctx, cw, ch, self.settings["outro_title"], self.settings["outro_subtitle"], self.settings["outro_cta"])
            self._cache[key] = card
        card = self._cache[key]
        local = t - seg["start"]
        dur = seg["end"] - seg["start"]
        p = ease_back(local / 0.8)
        out = ease_in((local - (dur - 0.5)) / 0.5) if intro else 0.0
        alpha = clamp(local / 0.4) * (1 - out)
        cy = (sy0 + sy1) / 2
        cx = (sx0 + sx1) / 2
        logo = self.asset(self.settings["logo"])
        if logo is not None:
            lk = ("logo_big",)
            if lk not in self._cache:
                self._cache[lk] = contain(logo, int(self.w * 0.35), int(self.h * 0.13))
            big = self._cache[lk]
            self._put(frame, big, cx, cy - card.height / 2 - big.height / 2 - 20 * s, alpha)
        if not intro:
            done = self._text_img("QUIZ COMPLETE" if n == 1 else f"QUIZ COMPLETE  ·  {n} QUESTIONS", self.tpl.display, 44 * s, self.tpl.accent2 + (255,))
            self._put(frame, done, cx, cy - card.height / 2 + 10 * s, alpha)
        self._put(frame, card, cx, cy + (1 - p) * 80 * s, alpha, 0.85 + 0.15 * p + 0.2 * out)

    def _question_scene(self, frame: Image.Image, seg: Dict[str, Any], t: float):
        i = seg["index"]
        q = self.questions[i]
        P = seg["phases"]
        data = self._qdata(i)
        L = data["layout"]
        s = self.ctx.s
        tr = P["transition"]
        xp = ease_in((t - tr[0]) / (tr[1] - tr[0])) if tr and t >= tr[0] else 0.0
        style = self.settings["transition_style"]
        if style == "fade":
            self._g = (0.0, 1 - xp, 1.0)
        elif style == "zoom":
            self._g = (0.0, 1 - xp, 1 + 0.3 * xp)
        else:
            self._g = (-self.w * 1.05 * xp, 1.0, 1.0)
        es = seg["start"]
        ed = P["entrance"][1] - es
        ep = (t - es) / ed
        if style == "slide":
            enter_dx, enter_a, enter_s = self.w * 0.6 * (1 - ease_out(ep / 0.8)), clamp(ep / 0.4), 1.0
        elif style == "zoom":
            enter_dx, enter_a, enter_s = 0.0, clamp(ep / 0.6), 0.85 + 0.15 * ease_out(ep / 0.8)
        else:
            enter_dx, enter_a, enter_s = 0.0, ease_out(ep / 0.8), 1.0

        hx0, hy0, hx1, hy1 = L["header"]
        dx, ga, gs = self._g
        self.tpl.header(frame, self.ctx, (hx0 + dx, hy0 - (1 - ease_out(ep / 0.6)) * 60 * s, hx1 + dx, hy1), i + 1, len(self.questions), clamp(ep / 0.5) * ga * 0.7)

        if "image" in data:
            ix0, iy0, ix1, iy1 = L["image"]
            img = data["image"]
            if q.get("imageReveal") in ("zoom", "blur"):
                img = self._image_reveal(img, q["imageReveal"], clamp((t - es) / max(1e-6, P["reveal"][0] - es)))
            self._put(frame, img, (ix0 + ix1) / 2 + enter_dx, (iy0 + iy1) / 2, enter_a, enter_s)
        qx0, qy0, qx1, qy1 = L["question"]
        self._put(frame, data["panel"], (qx0 + qx1) / 2 + enter_dx, (qy0 + qy1) / 2, enter_a, enter_s)

        rs = P["reveal"][0]
        revealed = t >= rs
        rp = t - rs
        opts, correct_id = self._choices(q)
        mascot = seg.get("stickman") and "grid" not in data
        for j, o in enumerate(opts):
            cx, cy, cw, ch = L["cards"][j]
            start = es + ed * 0.35 + j * 0.12
            cp = (t - start) / 0.45
            if cp <= 0:
                continue
            alpha, scale, ox, oy = 1.0, 1.0, 0.0, 0.0
            mode = self.tpl.card_entrance
            if mode == "pop":
                scale = max(0.05, ease_back(cp))
                alpha = clamp(cp * 3)
            elif mode == "fade":
                alpha = ease_out(cp)
                oy = (1 - ease_out(cp)) * 40 * s
            else:
                alpha = clamp(cp * 2)
                ox = (1 - ease_out(cp)) * self.w * 0.5 * (1 if j % 2 == 0 else -1)
            img = data["cards"][j]["normal"]
            if mode == "wipe" and cp < 1:
                cut = max(1, int(img.width * ease_out(cp)))
                ox = -(img.width - cut) / 2
                img = img.crop((0, 0, cut, img.height))
            is_correct = o["id"] == correct_id
            if revealed and is_correct and data["cards"][j]["correct"] is not None:
                img = data["cards"][j]["correct"]
                rstyle = self.settings["reveal_style"]
                pop = 1 + 0.07 * math.sin(math.pi * clamp(rp / 0.45))
                if rstyle == "pulse":
                    scale *= pop + 0.035 * abs(math.sin(rp * 4.5))
                else:
                    scale *= pop
                if rstyle == "glow":
                    glow = self._glow(i, j, img)
                    self._put(frame, glow, cx + ox, cy + oy, alpha * (0.6 + 0.4 * math.sin(rp * 4) ** 2), scale)
                self._put(frame, img, cx + ox, cy + oy, alpha, scale)
                if mascot:
                    self._border(frame, cx + ox, cy + oy, cw * scale, ch * scale, alpha * ease_out(rp / 0.25))
                if rstyle == "confetti" and rp < 1.8:
                    self._confetti(frame, cx + ox + dx, cy + oy, cw, ch, rp, i * 10 + j)
                if rstyle == "stamp":
                    sp = clamp(rp / 0.35)
                    stamp = self._stamp(int(ch * 0.9))
                    self._put(frame, stamp, cx + cw / 2 - ch * 0.35, cy - ch * 0.3, clamp(sp * 2), 2.2 - 1.2 * ease_out(sp))
                continue
            if revealed and not is_correct and self.settings["dim_incorrect"]:
                alpha *= 1 - 0.65 * ease_out(rp / 0.3)
            self._put(frame, img, cx + ox, cy + oy, alpha, scale)

        if "grid" in data:
            gx0, gy0, gx1, gy1 = L["options"]
            gp = (t - es - ed * 0.35) / 0.5
            if gp > 0:
                gcx, gcy = (gx0 + gx1) / 2 + enter_dx, (gy0 + gy1) / 2
                ga2, gsc = clamp(gp * 2), 0.9 + 0.1 * ease_out(gp)
                self._put(frame, data["grid"], gcx, gcy, ga2, gsc)
                if revealed:
                    self._put(frame, data["grid_hit"], gcx, gcy, ga2 * ease_out(rp / 0.3), gsc)
                    ox, oy = data["odd_at"]
                    rsc = 2.2 - 1.2 * ease_out(rp / 0.4) + 0.06 * math.sin(rp * 5)
                    self._put(frame, data["ring_glow"], gcx + ox * gsc, gcy + oy * gsc, clamp(rp / 0.3) * (0.6 + 0.4 * math.sin(rp * 4) ** 2), rsc)
                    self._put(frame, data["ring"], gcx + ox * gsc, gcy + oy * gsc, clamp(rp / 0.25), rsc)

        fx0, fy0, fx1, fy1 = L["timer"]
        cs, ce = P["countdown"]
        if cs <= t < rs + 0.35:
            a_in = ease_out((t - cs) / 0.3)
            a_out = 1 - ease_out((t - rs) / 0.35) if revealed else 1.0
            value = countdown_value(seg, t)
            value = 0 if value is None else value
            frac = countdown_fraction(seg, t)
            box = (fx0 + dx, fy0, fx1 + dx, fy1)
            self.tpl.draw_countdown(frame, self.ctx, box, value, frac, t - cs, self.settings["countdown_style"], a_in * a_out * ga)

        if mascot:
            cj = next((j for j, o in enumerate(opts) if o["id"] == correct_id), None)
            if cj is not None:
                self._stickman(frame, seg, t, L, cj)

        ex = P["explanation"]
        if ex and "explanation" in data and t >= ex[0]:
            xp2 = ease_out((t - ex[0]) / 0.45)
            if self.settings["blur_explanation"]:
                self._blur_into(frame, xp2 * (1 - xp), seg["index"])
            sx0, sy0, sx1, sy1 = L["safe"]
            badge, panel, stack = data["badge"], data["explanation"], data["stack"]
            slide = (1 - xp2) * 70 * s
            cx = stack["cx"]
            if stack["fig"] and not stack["beside"]:
                self._explainer(frame, stack, t - ex[0], panel, slide, xp2, L["safe"])
            if stack["pic"] is not None:
                self._put(frame, stack["pic"], cx, stack["pic_y"] + slide, xp2)
            self._put(frame, badge, cx, stack["badge_y"] + slide, xp2)
            self._put(frame, panel, cx, stack["panel_y"] + slide, xp2)
            if stack["fig"] and stack["beside"]:
                self._explainer(frame, stack, t - ex[0], panel, slide, xp2, L["safe"])

    def _stack(self, L: Dict[str, Any], badge: Image.Image, panel: Image.Image, pic: Optional[Image.Image]) -> Dict[str, Any]:
        sx0, sy0, sx1, sy1 = L["safe"]
        s, sh = self.ctx.s, sy1 - sy0
        gap = 48 * s
        st = self.settings["stickman"]
        mode = st["explain"] if st["explain"] in stickman.EXPLAIN_MODES else ""
        used = badge.height + gap + panel.height
        H, beside, col = 0.0, False, 0.0
        if mode and not L["portrait"] and mode != "hold":
            H = min(0.5 * sh, 380 * s, (sx1 - sx0 - panel.width) / 1.05, used * 0.92)
            bw = self._host_bubble(H).width if st["explain_bubble"] != "none" and H > 0 else 0
            if panel.width + bw + 10 * s > sx1 - sx0:
                H = 0.0
            beside = H >= 90 * s
            col = max(1.05 * H, bw + 10 * s)
        if mode and not beside:
            drop = 1.0 if mode == "hold" else 1.08
            H = min(0.3 * sh, 420 * s, (sh - used - gap) / drop)
            H = H if H >= 90 * s else 0.0
            used += H * drop
        img = None
        if pic is not None:
            room = min(sh - used - gap, 0.32 * sh)
            if room >= 120 * s:
                img = contain(pic, panel.width, int(room))
                used += img.height + gap
        shift = (col / 2 if st["explain_side"] == "left" else -col / 2) if beside else 0.0
        top = sy0 + (sh - used) / 2
        out = {"fig": mode if H else "", "H": H, "beside": beside, "col": col if beside else 0.0, "pic": img, "cx": (sx0 + sx1) / 2 + shift}
        if img is not None:
            out["pic_y"] = top + img.height / 2
            top += img.height + gap
        out["badge_y"] = top + badge.height / 2
        top += badge.height + gap
        out["panel_y"] = top + panel.height / 2
        out["panel_bottom"] = top + panel.height
        return out

    def _host_bubble(self, H: float, facing: int = 1, side: bool = False) -> Image.Image:
        st = self.settings["stickman"]
        key = ("exb", st["explain_bubble"], int(H), facing, st["character"], side)
        if key not in self._cache:
            self._cache[key] = stickman.bubble(st["explain_bubble"], 0.26 * H, 1, facing, 1.8 * H, character=st["character"], side=side)
        return self._cache[key]

    def _explainer(self, frame: Image.Image, stack: Dict[str, Any], since: float, panel: Image.Image, slide: float, alpha: float, safe):
        st = self.settings["stickman"]
        H, mode = stack["H"], stack["fig"]
        px0 = stack["cx"] - panel.width / 2
        box = (px0, stack["panel_bottom"] + slide - panel.height, px0 + panel.width, stack["panel_bottom"] + slide)
        place = stickman.explain_place(mode, st["explain_side"], box, H, stack["beside"], stack["col"])
        x, enter = place["x"], 1.0
        if mode != "hold":
            enter = ease_out(clamp(since / 0.6))
            start = -0.6 * H if place["facing"] > 0 else self.w + 0.6 * H
            x = start + (x - start) * enter
        img = stickman.explain_figure(mode, st["character"], since, place, H, enter)
        ax, ay = stickman.anchor(H)
        sx, sy = self._screen(x, place["feet"])
        paste(frame, img, sx - ax, sy - ay, alpha * self._g[1])
        text = st["explain_bubble"]
        if text == "none" or since < 0.6:
            return
        bub = self._host_bubble(H, place["tail"], place["side"])
        bx, by = stickman.bubble_spot(place, x, H, bub.size)
        bx = min(safe[2] - bub.width / 2, max(safe[0] + bub.width / 2, bx))
        by = max(safe[1] + bub.height / 2, by)
        ba, bs = stickman.pop(since - 0.6)
        self._put(frame, bub, bx, by, alpha * ba, bs)

    def _screen(self, x: float, y: float) -> Tuple[float, float]:
        dx, _, gs = self._g
        return self.w / 2 + (x - self.w / 2) * gs + dx, self.h / 2 + (y - self.h / 2) * gs

    def _border(self, frame: Image.Image, cx: float, cy: float, cw: float, ch: float, alpha: float):
        if alpha <= 0.01:
            return
        gs = self._g[2]
        x, y = self._screen(cx, cy)
        hw, hh = cw * gs / 2, ch * gs / 2
        pad, width = 6 * self.ctx.s, max(3, int(8 * self.ctx.s * gs))
        a = int(255 * alpha * self._g[1])
        ImageDraw.Draw(frame, "RGBA").rounded_rectangle((x - hw - pad, y - hh - pad, x + hw + pad, y + hh + pad),
                                                       radius=min(hh, 34 * self.ctx.s) + pad, outline=GREEN + (a,), width=width)

    def _stickman(self, frame: Image.Image, seg: Dict[str, Any], t: float, L: Dict[str, Any], cj: int):
        st = self.settings["stickman"]
        P = seg["phases"]
        b = stickman.beats(P, st, self.settings["countdown_style"])
        state = stickman.state_at(t, b, st)
        if state is None:
            return
        ex = P["explanation"]
        fade = 1 - ease_out((t - ex[0]) / 0.3) if ex and t >= ex[0] else 1.0
        if fade * self._g[1] <= 0.01:
            return
        fx0, fy0, fx1, fy1 = L["timer"]
        H = min((fy1 - fy0) * 1.05, 340 * self.ctx.s)
        u = H / 100
        left = cj % 2 == 0
        facing = 1 if left else -1
        stand = fx0 + 0.36 * H if left else fx1 - 0.36 * H
        start = -0.7 * H if left else self.w + 0.7 * H
        x = start + (stand - start) * state["enter"]
        feet = fy1 - 0.02 * H
        ccx, ccy, cw, _ = L["cards"][cj]
        aim = stickman.aim((x, feet), (ccx - facing * 0.38 * cw, ccy), u, facing)
        img = stickman.draw(stickman.params_at(state, aim, st["character"]), H, facing)
        ax, ay = stickman.anchor(H)
        sx, sy = self._screen(x, feet)
        paste(frame, img, sx - ax, sy - ay, fade * self._g[1])
        hit = stickman.bubble_at(t, b)
        if hit is None:
            return
        kind, since = hit
        text = st["phrase1"] if kind == 1 else stickman.praise(st, seg["index"])
        key = ("smb", kind, text, int(H), facing, st["character"])
        if key not in self._cache:
            self._cache[key] = stickman.bubble(text, 0.3 * H, kind, facing, max(H, fx1 - fx0 - 1.0 * H), character=st["character"])
        bub = self._cache[key]
        ba, bs = stickman.pop(since)
        bx = x + facing * (0.42 * H + bub.width / 2)
        self._put(frame, bub, bx, feet - 0.78 * H, fade * ba, bs)

    def _blur_into(self, frame: Image.Image, amount: float, index: int = -1):
        if amount <= 0.01:
            return
        full = amount >= 0.999
        cached = self._cache.get("blur")
        if full and cached and cached[0] == index:
            frame.paste(cached[1])
            return
        small = frame.reduce(4) if self.w >= 4 and self.h >= 4 else frame.copy()
        small = small.filter(ImageFilter.GaussianBlur(max(2, 6 * self.ctx.s))).point(lambda v: v * 0.65)
        soft = small.resize(frame.size, Image.BILINEAR)
        if full:
            self._cache["blur"] = (index, soft)
            frame.paste(soft)
        else:
            frame.paste(Image.blend(frame, soft, amount))

    def question_at(self, t: float) -> Optional[int]:
        seg = segment_at(self.timeline, t)
        return seg["index"] if seg and seg["kind"] == "question" else None

    def text_overflow(self) -> List[Dict[str, Any]]:
        out = []
        for i, q in enumerate(self.questions):
            seen: List[str] = []
            token = OVERFLOW.set(seen)
            try:
                self._cache.pop(("q", i), None)
                self._qdata(i)
            finally:
                OVERFLOW.reset(token)
            hits = {t.casefold().removeprefix("> ").strip() for t in seen}
            named = [("Question", q.get("question"))] + [(f"Option {o['id']}", o.get("text")) for o in q.get("options") or []]
            named.append(("Explanation", clean_explanation(q.get("explanation"))))
            if q.get("type") == "open":
                named.append(("Answer", q.get("answer")))
            parts = [label for label, text in named if (text or "").strip() and text.casefold().strip() in hits]
            if hits and not parts:
                parts = ["Answer banner"]
            if parts:
                out.append({"index": i, "parts": parts})
        return out
