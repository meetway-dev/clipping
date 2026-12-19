import copy
import math
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageColor, ImageDraw, ImageFilter, ImageOps

from .templates import (
    GREEN, Ctx, clamp, contain, draw_check, ease_back, ease_in, ease_out, get_template, load_font, make_glow,
    paste, particles, FONT_FILES, OVERFLOW, REVEAL_STYLES, TEMPLATES, font_path_for, fit_text, draw_text, supersample,
)
from . import explain_style, stickman
from .oddone import grid_answer
from .wordguess import puzzle as word_puzzle
from .hooks import batch_count, hook_mode, hook_sub, hook_text, teaser_index
from .audio import audio_events, narration_lines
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
    SPLIT_COPY, build_timeline, countdown_fraction, countdown_value, frame_size, list_reveal_time, normalize_settings, segment_at,
)


SAFE_PORTRAIT = (0.08, 0.055, 0.92, 0.75)
SAFE_LANDSCAPE = (0.05, 0.07, 0.95, 0.88)


def compute_layout(w: int, h: int, n_opts: int, has_image: bool, timer_pos: str = "middle", safe_area: bool = True, wide_cols: int = 0,
                   side_list: bool = False) -> Dict[str, Any]:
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
    side_list = side_list and not portrait
    if side_list:
        sw = sx1 - sx0
        qr = (sx0, sy0 + sh * 0.1, sx0 + sw * 0.64, sy0 + sh * 0.34)
        orr = (sx0, sy0 + sh * 0.37, sx0 + sw * (0.56 if has_image else 0.8), sy0 + sh * 0.78)
        timer = (sx0, sy0 + sh * 0.8, sx1, sy1)
    cols = 1 if portrait or side_list else (wide_cols or (2 if n_opts > 1 else 1))
    if n_opts == 3 and cols == 2:
        cols = 3 if w >= h * 1.5 else 1
    image_box = None
    if has_image and side_list:
        image_box = (sx0 + sw * 0.62, sy0 + sh * 0.34, sx1, sy0 + sh * 0.76)
    elif has_image:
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
        self.expl_style = explain_style.resolve(self.settings, self.tpl)
        self.assets_dir = Path(assets_dir) if assets_dir else None
        self.narr = dict(narration or {})
        self.timeline = build_timeline(quiz, self.settings, narration)
        mode = hook_mode(quiz, self.settings)
        self.batch = max(1, batch_count(quiz, self.settings))
        self.hook = hook_text(quiz, self.settings) if mode == "short" else ""
        self.hook_long = (hook_text(quiz, self.settings), hook_sub(quiz, self.settings)) if mode == "long" else None
        self._cache: Dict[Any, Any] = {}
        self._bg: Optional[Image.Image] = None
        self._bg_level: Optional[str] = None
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
        level = None
        if hasattr(self.tpl, "level_background") and self.questions:
            seg = segment_at(self.timeline, t)
            q = self.questions[seg["index"]] if seg and seg["kind"] == "question" else self.questions[0 if not seg or seg["kind"] in ("intro", "hook") else -1]
            level = q.get("difficulty") or "easy"
        if self._bg is None or level != self._bg_level:
            self._bg_level = level
            ai_bg = self.settings["background_image"] == self.settings["ai_visuals"]["generated"].get("background_image")
            custom = None if ai_bg and getattr(self.tpl, "spec", {}).get("art", {}).get("background") else self.asset(self.settings["background_image"])
            if custom is not None:
                bg = ImageOps.fit(custom.convert("RGB"), (self.w, self.h), Image.LANCZOS)
                if ai_bg:
                    bg = Image.blend(self.tpl.background(self.ctx).convert("RGB"), bg, 0.3)
                else:
                    bg = Image.blend(bg, Image.new("RGB", bg.size, (0, 0, 0)), 0.45)
            elif level is not None:
                bg = self._cache.get(("level_bg", level))
                if bg is None:
                    bg = self._cache[("level_bg", level)] = self.tpl.level_background(self.ctx, level)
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
        L = compute_layout(self.w, self.h, len(opts), qimg is not None and not after, self.settings["timer_position"], self.settings["safe_area"],
                           len(opts) if getattr(self.tpl, "row_options", False) and len(opts) <= 3 else 0,
                           getattr(self.tpl, "side_list", False))
        self.ctx.number = i + 1
        wp = word_puzzle(q) if hasattr(self.tpl, "word_tile") else None
        if wp:
            L = self._word_layout(L, wp)
        x0, y0, x1, y1 = L["question"]
        data = {"layout": L, "panel": None if wp else self.tpl.question_panel(self.ctx, int(x1 - x0), int(y1 - y0), q.get("question") or "")}
        if qimg is not None and not after:
            ix0, iy0, ix1, iy1 = L["image"]
            data["image"] = contain(qimg, int(ix1 - ix0), int(iy1 - iy0))
        if wp:
            self._word_data(data, wp, L)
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
            st = self.expl_style
            if st:
                ew = int(ew * st["width"] / 100)
                head = explain_style.header_height(st, s)
                _, lines, line_h = fit_text(expl, st["font"], ew - 80 * s, eh - head, st["text_size"] * s, 30 * s)
                eh = int(min(eh, head + len(lines) * line_h))
                data["explanation"] = explain_style.panel(st, ec, ew, eh, expl)
            else:
                _, lines, line_h = fit_text(expl, self.tpl.expl_font, ew - 80 * s, eh - 170 * s, self.tpl.expl_size * s, 30 * s)
                eh = int(min(eh, 170 * s + len(lines) * line_h))
                data["explanation"] = self.tpl.explanation_panel(ec, ew, eh, expl)
            data["stack"] = self._stack(L, data["badge"], data["explanation"], qimg if after else None, i)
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

    def _word_layout(self, L: Dict[str, Any], wp: Dict[str, Any]) -> Dict[str, Any]:
        sx0, sy0, sx1, sy1 = L["safe"]
        s = self.ctx.s
        top = L["header"][3] + 24 * s
        avail = sy1 - top
        bw = sx1 - sx0
        chip_h, timer_h, gap = min(avail * 0.12, 130 * s), avail * (0.26 if L["portrait"] else 0.3), avail * 0.05
        tile_max = avail - chip_h - timer_h - 2 * gap
        cells = wp["cells"]
        words, cur = [], []
        for c in cells:
            if c is None:
                words.append(cur)
                cur = []
            else:
                cur.append(c)
        words.append(cur)
        options = [[cells]]
        split = len(words) > 1
        if split:
            options.append([[c for c in w] for w in words])
        else:
            for n in (2, 3):
                per = math.ceil(len(cells) / n)
                if per >= 3:
                    options.append([cells[k:k + per] for k in range(0, len(cells), per)])
        best = None
        for rows in options:
            units = max(sum(0.5 if c is None else 1 for c in r) for r in rows)
            size = min(bw / (units * 1.1), tile_max / (len(rows) * 1.16), 230 * s)
            if best is None or ((split or best[0] < 80 * s) and size > best[0] * 1.15):
                best = (size, rows)
        size, rows = best
        tile_h = size * 1.16 * len(rows)
        y = top + (avail - (chip_h + tile_h + timer_h + 2 * gap)) * 0.5
        boxes = {}
        for key, h in (("t", timer_h), ("c", chip_h), ("w", tile_h)) if self.settings["timer_position"] == "top" else (("c", chip_h), ("w", tile_h), ("t", timer_h)):
            boxes[key] = (sx0, y, sx1, y + h)
            y += h + gap
        wx0, wy0, wx1, wy1 = boxes["w"]
        units = max(sum(0.5 if c is None else 1 for c in r) for r in rows)
        card = ((wx0 + wx1) / 2, (wy0 + wy1) / 2, int(units * size * 1.1), int(wy1 - wy0))
        return {**L, "question": boxes["c"], "options": boxes["w"], "timer": boxes["t"], "cards": [card], "word_rows": rows, "word_size": size}

    def _word_data(self, data: Dict[str, Any], wp: Dict[str, Any], L: Dict[str, Any]):
        cx0, cy0, cx1, cy1 = L["question"]
        data["panel"] = self.tpl.hint_chip(self.ctx, int(cx1 - cx0), int(cy1 - cy0), wp["prompt"])
        x0, y0, x1, y1 = L["options"]
        size, rows = L["word_size"], L["word_rows"]
        T = max(8, int(size))
        step, line = size * 1.1, size * 1.16
        made: Dict[Any, Image.Image] = {}

        def tile(letter, state):
            if (letter, state) not in made:
                made[(letter, state)] = self.tpl.word_tile(self.ctx, T, letter, state)
            return made[(letter, state)]

        tiles = []
        for r, row in enumerate(rows):
            width = sum(step * (0.5 if c is None else 1) for c in row)
            x = x0 + (x1 - x0 - width) / 2
            for c in row:
                if c is None:
                    x += step * 0.5
                    continue
                letter, hidden = c
                tiles.append((x + step / 2, y0 + (r + 0.5) * line, tile(letter, "blank" if hidden else "shown"), tile(letter, "solved") if hidden else None))
                x += step
        data["word"] = tiles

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
        if getattr(self.tpl, "list_board", False) and seg["kind"] in ("intro", "question") and self.questions:
            self._board_scene(frame, seg, t)
        elif seg["kind"] == "hook":
            self._hook_scene(frame, seg, t)
        elif seg["kind"] == "intro":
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

    def _board_word(self, q: Dict[str, Any]) -> str:
        wp = word_puzzle(q)
        if not wp:
            return str(q.get("answer") or q.get("question") or "").upper()
        return "".join(" " if c is None else "_" if c[1] else c[0] for c in wp["cells"])

    def _board(self) -> Dict[str, Any]:
        key = ("board",)
        if key in self._cache:
            return self._cache[key]
        s, tpl = self.ctx.s, self.tpl
        sx0, sy0, sx1, sy1 = compute_layout(self.w, self.h, 1, False, safe_area=self.settings["safe_area"])["safe"]
        width = min(sx1 - sx0, (sy1 - sy0) * 0.78) if self.ctx.portrait else (sx1 - sx0) * 0.8
        x0 = (self.w - width) / 2
        if self.ctx.portrait:
            sy1 = max(sy1, self.h * 0.88)
        H = sy1 - sy0
        n = min(self.batch, len(self.questions))
        title = self.settings["intro_title"] or self.quiz.get("title") or "Guess the words"
        sub = self.settings["intro_subtitle"]
        sub = f"{n} WORDS • FILL IN THE MISSING LETTERS" if not sub or sub in SPLIT_COPY["intro_subtitle"] else sub
        bh = int(min(H * (0.13 if self.ctx.portrait else 0.17), 240 * s))
        native = self.settings["countdown_style"] in ("template", "bar")
        pos = self.settings["timer_position"]
        bar_h = max(10, int(H * 0.028)) if native else int(H * (0.1 if self.ctx.portrait else 0.13))
        cap_h = H * (0.05 if self.ctx.portrait else 0.07) if self._captions()[0] else 0
        y = sy0 + bh + H * 0.02 + cap_h
        if pos == "top":
            bar_y, y = y, y + bar_h + H * 0.015
        word = (y, H * (0.12 if self.ctx.portrait else 0.15))
        y = word[0] + word[1] + H * 0.015
        if pos == "middle":
            bar_y, y = y, y + bar_h + H * 0.015
        name = self.settings["channel_name"].strip()
        foot = H * 0.07 if name else 0
        top, bottom = y + H * 0.015, sy1 - foot
        if pos == "bottom":
            bottom -= bar_h + H * 0.02
            bar_y = bottom + H * 0.01
        cols = 2 if n > (12 if self.ctx.portrait else 6) else 1
        per = math.ceil(n / cols)
        row_h = int(min((bottom - top) / max(1, per), 150 * s))
        top += (bottom - top - row_h * per) / 2
        numw = load_font(FONT_FILES[tpl._rows_font()], int(row_h * 0.66)).getlength(f"{n})") + row_h * 0.12
        col_w = width / cols
        rows = [(x0 + (k // per) * col_w, top + (k % per) * row_h) for k in range(n)]
        data = {"x0": x0, "width": width, "n": n, "banner": tpl.banner(self.ctx, int(width), bh, title, sub), "banner_y": sy0 + bh / 2,
                "word": word, "bar": (int(width * 0.82), bar_h, bar_y), "native": native, "rows": rows, "row_h": row_h, "col_w": int(col_w * 0.96),
                "numw": numw, "name": self._text_img(name, tpl.display, foot * 0.52, tpl.text_color + (235,)) if name else None,
                "name_y": sy1 - foot / 2, "cap": (sy0 + bh + H * 0.01 + cap_h / 2, cap_h)}
        self._cache[key] = data
        return data

    def _board_row(self, B: Dict[str, Any], num: int, text: str, state: str = "") -> Image.Image:
        key = ("row", num, text, state)
        if key not in self._cache:
            self._cache[key] = self.tpl.row(self.ctx, B["col_w"], B["row_h"], num, text, B["numw"], state)
        return self._cache[key]

    def _board_scene(self, frame: Image.Image, seg: Dict[str, Any], t: float):
        B, s = self._board(), self.ctx.s
        cx = self.w / 2
        intro = seg["kind"] == "intro"
        i = 0 if intro else seg["index"]
        b0 = i // self.batch * self.batch
        group = self.questions[b0:b0 + self.batch]
        local = t - seg["start"]
        paste(frame, B["banner"], B["x0"], B["banner_y"] - B["banner"].height / 2)
        wy, wh = B["word"]
        if intro:
            pop = ease_back(clamp(local / 0.6))
            self._put(frame, self._board_big(str(len(group)), False), cx, wy + wh / 2, clamp(local / 0.3), max(0.05, pop))
        else:
            P = seg["phases"]
            rs = P["reveal"][0]
            tr = P["transition"]
            fade = 1 - ease_in((t - tr[0]) / max(1e-6, tr[1] - tr[0])) if tr and t >= tr[0] else 1.0
            enter = ease_out(clamp(local / 0.4))
            solved = t >= rs
            D = list_reveal_time(self.settings)
            img = self._board_reveal(i, t - rs, D)
            pop = 1 + 0.12 * math.sin(math.pi * clamp((t - rs - D) / 0.4)) if t >= rs + D else 1.0 if solved else 0.9 + 0.1 * enter
            self._put(frame, img, cx, wy + wh / 2, enter * fade, pop)
            bw, bh, by = B["bar"]
            ba = enter * clamp((t - P["countdown"][0]) / 0.2) * (1 - ease_out((t - rs) / 0.3) if solved else 1.0)
            if ba > 0.01 and B["native"]:
                paste(frame, self.tpl.bar(self.ctx, bw, bh, countdown_fraction(seg, t)), cx - bw / 2, by, ba)
            elif ba > 0.01:
                cs = P["countdown"][0]
                self.tpl.draw_countdown(frame, self.ctx, (cx - bw / 2, by, cx + bw / 2, by + bh), countdown_value(seg, t) or 0,
                                        countdown_fraction(seg, t), max(0.0, t - cs), self.settings["countdown_style"], ba)
        filled = 0.0 if intro else seg["phases"]["reveal"][0] + list_reveal_time(self.settings)
        for k, q in enumerate(group):
            x, y = B["rows"][k]
            n = b0 + k
            shown = not intro and (n < i or (n == i and t >= filled))
            current = not intro and n == i and t < seg["phases"]["reveal"][0]
            paste(frame, self._board_row(B, k + 1, "", "current" if current else ""), x, y)
            if shown:
                rp = 1.0 if n < i else ease_out(clamp((t - filled - 0.1) / 0.35))
                full = self._board_row(B, k + 1, str(q.get("answer") or "").upper(), "filled")
                paste(frame, full, x + (1 - rp) * 60 * s, y, rp)
        if B["name"] is not None:
            paste(frame, B["name"], cx - B["name"].width / 2, B["name_y"] - B["name"].height / 2)
        self._draw_caption(frame, B, t)
        self._draw_like(frame, B, t)

    def _captions(self) -> Tuple[List[List[Tuple[str, float, float]]], Optional[float]]:
        key = ("caps",)
        if key in self._cache:
            return self._cache[key]
        chunks: List[List[Tuple[str, float, float]]] = []
        like = None
        if self.settings["voice"]["captions"] and self.narr and getattr(self.tpl, "list_board", False):
            lines = narration_lines(self.quiz, self.settings)
            for start, name, _ in audio_events(self.timeline, self.settings, self.narr):
                k = name[6:] if name.startswith("voice:") else ""
                words = lines.get(k, "").split()
                if not words:
                    continue
                # shortcut: word times are spread by word length, not real TTS timestamps; switch if the TTS returns alignments
                weights = [len(w) + 2 for w in words]
                dur, total, at, timed = max(0.3, self.narr.get(k, 0.0)), sum(weights), start, []
                for w, wt in zip(words, weights):
                    timed.append((w, at, at + dur * wt / total))
                    at += dur * wt / total
                for j, w in enumerate(words):
                    if like is None and w == "Like" and words[j + 1:j + 3] == ["the", "video"]:
                        like = timed[j][1]
                chunk: List[Tuple[str, float, float]] = []
                for item in timed:
                    chunk.append(item)
                    if len(chunk) == 3 or item[0][-1] in ".!?":
                        chunks.append(chunk)
                        chunk = []
                if chunk:
                    chunks.append(chunk)
        self._cache[key] = (chunks, like)
        return self._cache[key]

    def _caption_img(self, idx: int, words: List[str], hi: int, width: int, height: int) -> Image.Image:
        key = ("capimg", idx, hi)
        if key in self._cache:
            return self._cache[key]
        tpl = self.tpl
        text = [re.sub(r"[.,!?;:]+$", "", w).upper() for w in words]
        size = int(height * 0.78)
        font = load_font(font_path_for(" ".join(text), tpl.display), size)
        gap = size * 0.28
        total = sum(font.getlength(w) for w in text) + gap * (len(text) - 1)
        if total > width * 0.96:
            size = max(8, int(size * width * 0.96 / total))
            font = load_font(font_path_for(" ".join(text), tpl.display), size)
            gap = size * 0.28
            total = sum(font.getlength(w) for w in text) + gap * (len(text) - 1)
        stroke = max(2, int(size * 0.12))
        img = Image.new("RGBA", (int(width), int(height + stroke * 2)), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        x = (width - total) / 2
        for n, w in enumerate(text):
            ink = getattr(tpl, "title_ink", (255, 224, 0)) if n == hi else getattr(tpl, "sub_ink", (255, 255, 255))
            d.text((x, img.height / 2), w, font=font, fill=ink, anchor="lm", stroke_width=stroke, stroke_fill=getattr(tpl, "title_stroke", (0, 0, 0)))
            x += font.getlength(w) + gap
        self._cache[key] = img
        return img

    def _draw_caption(self, frame: Image.Image, B: Dict[str, Any], t: float):
        chunks = self._captions()[0]
        cy, ch = B["cap"]
        if not chunks or ch <= 0:
            return
        idx = next((n for n in range(len(chunks) - 1, -1, -1) if chunks[n][0][1] <= t), None)
        if idx is None or t > chunks[idx][-1][2] + 0.35:
            return
        chunk = chunks[idx]
        hi = max(n for n, c in enumerate(chunk) if c[1] <= t)
        img = self._caption_img(idx, [c[0] for c in chunk], hi, int(B["width"]), int(ch))
        pop = 0.85 + 0.15 * ease_back(clamp((t - chunk[0][1]) / 0.18))
        self._put(frame, img, self.w / 2, cy, 1.0, pop)

    def _like_img(self, size: int) -> Image.Image:
        key = ("like", size)
        if key not in self._cache:
            def paint(img, d, W, H, k):
                d.ellipse((0, 0, W - 1, H - 1), fill=(24, 119, 242, 255))
                u, white = W / 100, (255, 255, 255, 255)
                d.rounded_rectangle((22 * u, 46 * u, 34 * u, 76 * u), 3 * u, fill=white)
                d.rounded_rectangle((38 * u, 44 * u, 74 * u, 76 * u), 8 * u, fill=white)
                d.polygon([(38 * u, 48 * u), (46 * u, 26 * u), (50 * u, 21 * u), (56 * u, 23 * u), (57 * u, 32 * u), (53 * u, 46 * u)], fill=white)
                for y in (55, 66):
                    d.line((60 * u, y * u, 74 * u, y * u), fill=(24, 119, 242, 255), width=max(1, int(2 * u)))
            self._cache[key] = supersample(size, size, paint, 3)
        return self._cache[key]

    def _draw_like(self, frame: Image.Image, B: Dict[str, Any], t: float):
        like = self._captions()[1]
        if like is None or not like <= t < like + 2.2:
            return
        local = t - like
        rows = B["rows"]
        mid = (rows[0][1] + rows[-1][1] + B["row_h"]) / 2 if rows else self.h / 2
        self._put(frame, self._like_img(int(B["row_h"] * 1.7)), B["x0"] + B["width"] * 0.72, mid, clamp((2.2 - local) / 0.3),
                  max(0.05, ease_back(clamp(local / 0.35))))

    def _board_reveal(self, i: int, tau: float, D: float) -> Image.Image:
        q = self.questions[i]
        wp = word_puzzle(q)
        if not wp:
            return self._board_big(str(q.get("answer") or "").upper() if tau >= 0 else self._board_word(q), tau >= 0)
        cells = wp["cells"]
        miss = [n for n, c in enumerate(cells) if c and c[1]]
        state = 0 if tau < 0 else 1 if tau >= D else None
        key = ("reveal", i, state)
        if state is not None and key in self._cache:
            return self._cache[key]
        prog = {}
        d = D * 0.55 if len(miss) > 1 else D
        for j, n in enumerate(miss):
            if state is not None:
                prog[n] = float(state)
                continue
            start = (D - d) * j / max(1, len(miss) - 1)
            prog[n] = (1.0 if tau >= start else 0.0) if self.settings["list_reveal"] == "type" else clamp((tau - start) / d)
        B = self._board()
        img = self.tpl.reveal_word(int(B["width"]), int(B["word"][1]), cells, prog, self.settings["list_reveal"],
                                   self.settings["list_dashes"], state == 1)
        if state is not None:
            self._cache[key] = img
        return img

    def _board_big(self, text: str, solved: bool) -> Image.Image:
        key = ("big", text, solved)
        if key not in self._cache:
            B = self._board()
            self._cache[key] = self.tpl.big_word(self.ctx, int(B["width"]), int(B["word"][1]), text, solved)
        return self._cache[key]

    def _title_scene(self, frame: Image.Image, seg: Dict[str, Any], t: float, intro: bool):
        s = self.ctx.s
        n = batch_count(self.quiz, self.settings)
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
        self.ctx.level = q.get("difficulty") or ""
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
        self.tpl.header(frame, self.ctx, (hx0 + dx, hy0 - (1 - ease_out(ep / 0.6)) * 60 * s, hx1 + dx, hy1), i % self.batch + 1, min(self.batch, len(self.questions) - i // self.batch * self.batch), clamp(ep / 0.5) * ga * 0.7)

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
        rstyle = self.settings["reveal_style"]
        if rstyle == "mix":
            rstyle = REVEAL_STYLES[i % (len(REVEAL_STYLES) - 1)]
        rp = t - rs
        opts, correct_id = self._choices(q)
        mascot = seg.get("stickman") and "grid" not in data
        for j, o in enumerate(() if "word" in data else opts):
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
                pop = 1 + 0.07 * math.sin(math.pi * clamp(rp / 0.45))
                if rstyle == "pulse":
                    scale *= pop + 0.035 * abs(math.sin(rp * 4.5))
                elif rstyle == "flip":
                    fp = clamp(rp / 0.4)
                    face = data["cards"][j]["normal"] if fp < 0.5 else img
                    img = face.resize((max(1, int(face.width * max(0.04, abs(math.cos(math.pi * fp))))), face.height), Image.BILINEAR) if fp < 1 else img
                elif rstyle == "bounce":
                    scale *= 1 + 0.16 * math.exp(-rp * 2.5) * abs(math.sin(rp * 9))
                elif rstyle == "wiggle":
                    ox += math.sin(rp * 24) * math.exp(-rp * 2.2) * cw * 0.05
                    scale *= pop
                elif rstyle == "spotlight":
                    scale *= 1 + 0.12 * ease_out(rp / 0.4)
                else:
                    scale *= pop
                if rstyle in ("glow", "spotlight", "celebrate"):
                    glow = self._glow(i, j, img)
                    self._put(frame, glow, cx + ox, cy + oy, alpha * (0.6 + 0.4 * math.sin(rp * 4) ** 2), scale)
                self._put(frame, img, cx + ox, cy + oy, alpha, scale)
                if mascot:
                    self._border(frame, cx + ox, cy + oy, cw * scale, ch * scale, alpha * ease_out(rp / 0.25))
                if rstyle in ("confetti", "celebrate") and rp < 1.8:
                    self._confetti(frame, cx + ox + dx, cy + oy, cw, ch, rp, i * 10 + j)
                if rstyle in ("stamp", "celebrate"):
                    sp = clamp(rp / 0.35)
                    stamp = self._stamp(int(ch * 0.9))
                    self._put(frame, stamp, cx + cw / 2 - ch * 0.35, cy - ch * 0.3, clamp(sp * 2), 2.2 - 1.2 * ease_out(sp))
                continue
            if revealed and not is_correct and (self.settings["dim_incorrect"] or rstyle == "spotlight"):
                alpha *= 1 - (0.8 if rstyle == "spotlight" else 0.65) * ease_out(rp / 0.3)
            self._put(frame, img, cx + ox, cy + oy, alpha, scale)

        if "word" in data:
            m = 0
            for n, (tx, ty, img, solved) in enumerate(data["word"]):
                cp = (t - es - ed * 0.3 - n * 0.07) / 0.4
                if cp <= 0:
                    continue
                a, sc = clamp(cp * 3), max(0.05, ease_back(cp))
                if revealed and solved is not None:
                    fp = (rp - m * 0.14) / 0.3
                    m += 1
                    if fp > 0:
                        flip = abs(math.cos(math.pi * clamp(fp)))
                        face = img if fp < 0.5 else solved
                        sq = face.resize((face.width, max(1, int(face.height * max(0.06, flip)))), Image.BILINEAR) if flip < 0.995 else face
                        self._put(frame, sq, tx + enter_dx, ty, a, sc * (1 + 0.12 * math.sin(math.pi * clamp((fp - 0.5) * 2)) if fp > 0.5 else sc))
                        if rstyle in ("confetti", "celebrate") and m == 1 and rp < 1.8:
                            ox0, oy0, ox1, oy1 = L["options"]
                            self._confetti(frame, (ox0 + ox1) / 2 + dx, (oy0 + oy1) / 2, ox1 - ox0, oy1 - oy0, rp, i * 10)
                        continue
                self._put(frame, img, tx + enter_dx, ty, a, sc)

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
            ent = self.expl_style["entrance"] if self.expl_style else "slide"
            if ent == "none":
                xp2 = 1.0
            slide = (1 - xp2) * 70 * s if ent == "slide" else 0.0
            pop = 0.85 + 0.15 * ease_back((t - ex[0]) / 0.45) if ent == "pop" else 1.0
            cx = stack["cx"]
            if stack["fig"] and not stack["beside"]:
                self._explainer(frame, stack, t - ex[0], panel, slide, xp2, L["safe"])
            if stack["pic"] is not None:
                self._put(frame, stack["pic"], cx, stack["pic_y"] + slide, xp2)
            if stack["badge"]:
                self._put(frame, badge, cx, stack["badge_y"] + slide, xp2, pop)
            self._put(frame, panel, cx, stack["panel_y"] + slide, xp2, pop)
            if stack["fig"] and stack["beside"]:
                self._explainer(frame, stack, t - ex[0], panel, slide, xp2, L["safe"])
        if i == 0 and self.hook:
            self._hook(frame, t - es, P["countdown"][0] - es, L["header"], dx, ga)

    def _hook_scene(self, frame: Image.Image, seg: Dict[str, Any], t: float):
        s, portrait = self.ctx.s, self.ctx.portrait
        p, dur = t - seg["start"], seg["end"] - seg["start"]
        out = 1 - ease_in(clamp((p - dur + 0.3) / 0.3))
        sx0, sy0, sx1, sy1 = compute_layout(self.w, self.h, 1, False, safe_area=self.settings["safe_area"])["safe"]
        bw, bh = sx1 - sx0, sy1 - sy0
        if "hook_scene" not in self._cache:
            head, sub = self.hook_long
            font = self.tpl.display if self.tpl.display in FONT_FILES else "anton"
            idx = teaser_index(self.quiz)

            def paint_head(img, d, W, H, k):
                sh = 14 * s * k
                d.rounded_rectangle((sh, sh, W - 1, H - 1), radius=H * 0.16, fill=(0, 0, 0, 130))
                d.rounded_rectangle((0, 0, W - 1 - sh, H - 1 - sh), radius=H * 0.16, fill=(255, 214, 0, 255), outline=(20, 20, 20, 255), width=max(1, int(8 * s * k)))
                draw_text(d, (H * 0.12, H * 0.08, W - sh - H * 0.12, H - sh - H * 0.08), head, font, H * 0.4, H * 0.12, (20, 20, 20))

            def paint_card(img, d, W, H, k):
                d.rounded_rectangle((0, 0, W - 1, H - 1), radius=30 * s * k, fill=(14, 14, 24, 235), outline=(255, 255, 255, 255), width=max(1, int(5 * s * k)))
                label = f"CAN YOU SOLVE #{idx + 1}?"
                f = load_font(FONT_FILES["poppins_black"], int(H * 0.13))
                lw = f.getlength(label) / 2 + H * 0.12
                d.rounded_rectangle((W / 2 - lw, H * 0.06, W / 2 + lw, H * 0.25), radius=H * 0.08, fill=(235, 28, 36, 255))
                d.text((W / 2, H * 0.155), label, font=f, fill=(255, 255, 255), anchor="mm")
                draw_text(d, (H * 0.15, H * 0.3, W - H * 0.15, H * 0.94), str(self.questions[idx].get("question") or ""), "poppins_black", H * 0.26, H * 0.08, (255, 255, 255))

            def paint_sub(img, d, W, H, k):
                draw_text(d, (0, 0, W, H), sub, "poppins_black", H * 0.55, H * 0.18, (255, 255, 255), stroke=max(1, int(6 * s * k)), stroke_fill=(0, 0, 0))
            hw, hh = int(bw * (0.96 if portrait else 0.78)), int(bh * (0.24 if portrait else 0.3))
            cw, ch = int(bw * (0.9 if portrait else 0.6)), int(bh * (0.24 if portrait else 0.3))
            self._cache["hook_scene"] = (supersample(hw, hh, paint_head).rotate(2.5, resample=Image.BICUBIC, expand=True),
                                         supersample(cw, ch, paint_card), supersample(int(bw * 0.92), int(bh * 0.13), paint_sub) if sub else None)
        head, card, sub = self._cache["hook_scene"]
        ImageDraw.Draw(frame, "RGBA").rectangle((0, 0, self.w, self.h), fill=(0, 0, 0, int(70 * out)))
        cx = (sx0 + sx1) / 2
        pop = ease_back(clamp(p / 0.4)) * (1 + 0.025 * math.sin(p * 6))
        self._put(frame, head, cx, sy0 + bh * (0.2 if portrait else 0.19), clamp(p / 0.2) * out, max(0.05, pop))
        cp = clamp((p - 0.5) / 0.45)
        self._put(frame, card, cx, sy0 + bh * (0.52 if portrait else 0.57) + (1 - ease_out(cp)) * 80 * s, cp * out)
        if sub is not None:
            sp = clamp((p - 0.9) / 0.4)
            self._put(frame, sub, cx, sy0 + bh * (0.78 if portrait else 0.88), sp * out, 0.9 + 0.1 * ease_back(sp))

    def _hook(self, frame: Image.Image, t: float, until: float, header, dx: float, ga: float):
        t -= 0.15
        if t <= 0 or t > until + 0.35:
            return
        s = self.ctx.s
        x0, y0, x1, y1 = header
        key = ("hook", self.hook)
        if key not in self._cache:
            w, h = int((x1 - x0) * 0.94), int(124 * s)

            def paint(img, d, W, H, k):
                sh = 10 * s * k
                d.rounded_rectangle((sh, sh, W - 1, H - 1), radius=H * 0.22, fill=(0, 0, 0, 120))
                d.rounded_rectangle((0, 0, W - 1 - sh, H - 1 - sh), radius=H * 0.22, fill=(255, 214, 0, 255), outline=(20, 20, 20, 255), width=max(1, int(6 * s * k)))
                draw_text(d, (H * 0.25, H * 0.1, W - sh - H * 0.25, H - sh - H * 0.1), self.hook, self.tpl.display if self.tpl.display in FONT_FILES else "anton", H * 0.46, H * 0.2, (20, 20, 20))
            self._cache[key] = supersample(w, h, paint).rotate(-3, resample=Image.BICUBIC, expand=True)
        img = self._cache[key]
        pop = ease_back(clamp(t / 0.35))
        wobble = 1 + 0.03 * math.sin(t * 7) * (1 - clamp((t - 0.35) / 1.2))
        out = 1 - ease_in(clamp((t - until) / 0.35))
        self._put(frame, img, (x0 + x1) / 2 + dx, (y0 + y1) / 2 + 4 * s, clamp(t / 0.15) * out * ga, max(0.05, pop * wobble * (0.6 + 0.4 * out)))

    def _stack(self, L: Dict[str, Any], badge: Image.Image, panel: Image.Image, pic: Optional[Image.Image], index: int = 0) -> Dict[str, Any]:
        sx0, sy0, sx1, sy1 = L["safe"]
        s, sh = self.ctx.s, sy1 - sy0
        gap = 48 * s
        st = stickman.pick(self.settings["stickman"], index)
        mode = st["explain"] if st["explain"] in stickman.EXPLAIN_MODES else ""
        show_badge = not self.expl_style or self.expl_style["show_answer"]
        used = (badge.height + gap if show_badge else 0) + panel.height
        H, beside, col = 0.0, False, 0.0
        if mode and not L["portrait"] and mode != "hold":
            H = min(0.5 * sh, 380 * s, (sx1 - sx0 - panel.width) / 1.05, used * 0.92)
            bw = self._host_bubble(st, H).width if st["explain_bubble"] != "none" and H > 0 else 0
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
        pos = self.expl_style["position"] if self.expl_style else "center"
        top = sy0 + {"top": gap / 2, "bottom": sh - used - gap / 2}.get(pos, (sh - used) / 2)
        out = {"badge": show_badge, "st": st, "fig": mode if H else "", "H": H, "beside": beside, "col": col if beside else 0.0, "pic": img, "cx": (sx0 + sx1) / 2 + shift}
        if img is not None:
            out["pic_y"] = top + img.height / 2
            top += img.height + gap
        out["badge_y"] = top + badge.height / 2
        top += badge.height + gap if show_badge else 0
        out["panel_y"] = top + panel.height / 2
        out["panel_bottom"] = top + panel.height
        return out

    def _host_bubble(self, st: Dict[str, Any], H: float, facing: int = 1, side: bool = False) -> Image.Image:
        key = ("exb", st["explain_bubble"], int(H), facing, st["character"], side)
        if key not in self._cache:
            self._cache[key] = stickman.bubble(st["explain_bubble"], 0.26 * H, 1, facing, 1.8 * H, character=st["character"], side=side)
        return self._cache[key]

    def _explainer(self, frame: Image.Image, stack: Dict[str, Any], since: float, panel: Image.Image, slide: float, alpha: float, safe):
        st = stack["st"]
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
        bub = self._host_bubble(st, H, place["tail"], place["side"])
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
        st = stickman.pick(self.settings["stickman"], seg["index"])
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
