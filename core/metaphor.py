import io
import json
import math
import random
import re
import subprocess
import threading
from collections import OrderedDict
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

from core.bgm_manager import BGMManager
from core.config import FFMPEG_PATH
from core.thumbnail_designer import get_font

W, H = 1080, 1920
SS = 2
DURATION = (8.0, 30.0)
FPS_OPTIONS = (24, 30, 60)
SCENES = {
    "stairs": {"label": "Endless stairs", "about": "The hero climbs a moonlit staircase while the rival stays seated at the bottom."},
    "track": {"label": "Night stadium", "about": "The rival sprints off first, the hero starts slow and overtakes on a running track."},
    "crowd": {"label": "Rise from the crowd", "about": "The hero stands up and walks out of a frozen crowd."},
    "cliff": {"label": "Mountain climb", "about": "The hero climbs a steep cliff while the rival sits by a warm campfire."},
    "couch": {"label": "Comfort zone", "about": "The rival lounges on a couch with a phone, the hero walks out through a bright door."},
    "gap": {"label": "Leap of faith", "about": "Both run to a rooftop edge: the rival freezes, the hero jumps the gap."},
    "boulder": {"label": "Push the weight", "about": "The hero pushes a huge boulder up a hill while the rival watches from below."},
}
PALETTES = {
    "midnight": {"label": "Midnight", "tones": None, "swatch": ("#07090F", "#262B3C", "#ECEEF4")},
    "crimson": {"label": "Crimson", "tones": ((12, 2, 4), (120, 18, 26), (255, 205, 195))},
    "golden": {"label": "Golden hour", "tones": ((14, 8, 10), (120, 66, 38), (255, 228, 180))},
    "emerald": {"label": "Emerald", "tones": ((2, 12, 10), (22, 92, 72), (205, 255, 232))},
    "violet": {"label": "Neon violet", "tones": ((8, 4, 20), (76, 40, 140), (232, 212, 255))},
    "ocean": {"label": "Deep ocean", "tones": ((2, 8, 18), (14, 70, 120), (200, 236, 255))},
    "noir": {"label": "Noir", "tones": ((0, 0, 0), (62, 62, 62), (255, 255, 255))},
    "custom": {"label": "Custom", "tones": None},
}
PARTICLES = {"none": "None", "dust": "Floating dust", "snow": "Snow", "rain": "Rain", "embers": "Embers"}
CAMERAS = {"follow": "Smooth follow", "push": "Slow push-in", "handheld": "Handheld"}
POSITIONS = ("top", "middle", "bottom")
HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
DEFAULT_SPEC = {
    "title": "Growth Hurts. Staying Hurts More", "scene": "stairs", "hero": "DISCIPLINE", "rival": "COMFORT",
    "message": "Comfort is the most expensive thing you own.", "duration": 15.0, "bgm": "deep_mystery",
    "palette": "midnight", "custom_tones": ["#0A0612", "#3C2A6E", "#F4ECFF"], "hero_color": "#F2F4F8", "rival_color": "#CCD0DA",
    "glow": 0.35, "labels": True, "label_size": 1.0, "particles": "dust", "particle_amount": 0.5, "camera": "follow", "zoom": 1.0,
    "vignette": 0.7, "message_pos": "top", "message_size": 52, "intro_title": False, "watermark": "", "fps": 30,
    "music_volume": 0.85, "seed": 7,
}


def clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if v < lo else hi if v > hi else v


def ease(k: float) -> float:
    k = clamp(k)
    return k * k * (3 - 2 * k)


def lerp(a: float, b: float, k: float) -> float:
    return a + (b - a) * k


def hex_rgb(value: str) -> Tuple[int, int, int]:
    return tuple(int(value[i:i + 2], 16) for i in (1, 3, 5))


def _label(raw: Any, fallback: str) -> str:
    text = re.sub(r"[^A-Z0-9 '!?&-]", "", str(raw or "").upper()).strip()
    text = re.sub(r"\s+", " ", text)[:18].strip()
    return text or fallback


def _text(raw: Any, size: int) -> str:
    return re.sub(r"\s+", " ", str(raw or "")).strip()[:size]


def _num(raw: Any, fallback: float, lo: float, hi: float) -> float:
    try:
        v = float(raw)
    except (TypeError, ValueError):
        return fallback
    return clamp(v, lo, hi) if math.isfinite(v) else fallback


def _hex(raw: Any, fallback: str) -> str:
    return raw.upper() if isinstance(raw, str) and HEX_RE.match(raw) else fallback


def _pick(raw: Any, options, fallback):
    return raw if raw in options else fallback


def normalize_spec(raw: Any) -> Dict[str, Any]:
    raw = raw if isinstance(raw, dict) else {}
    D = DEFAULT_SPEC
    bgm = str(raw.get("bgm") or D["bgm"])
    tones = raw.get("custom_tones") if isinstance(raw.get("custom_tones"), list) and len(raw["custom_tones"]) == 3 else D["custom_tones"]
    fps = int(_num(raw.get("fps"), D["fps"], 1, 120))
    return {
        "title": _text(raw.get("title"), 80) or D["title"],
        "scene": _pick(raw.get("scene"), SCENES, D["scene"]),
        "hero": _label(raw.get("hero"), D["hero"]),
        "rival": _label(raw.get("rival"), D["rival"]),
        "message": _text(raw.get("message"), 90),
        "duration": round(_num(raw.get("duration"), D["duration"], *DURATION), 1),
        "bgm": bgm if bgm == "none" or any(t["id"] == bgm for t in BGMManager.TRACKS) else D["bgm"],
        "palette": _pick(raw.get("palette"), PALETTES, D["palette"]),
        "custom_tones": [_hex(v, d) for v, d in zip(tones, D["custom_tones"])],
        "hero_color": _hex(raw.get("hero_color"), D["hero_color"]),
        "rival_color": _hex(raw.get("rival_color"), D["rival_color"]),
        "glow": round(_num(raw.get("glow"), D["glow"], 0, 1), 2),
        "labels": raw.get("labels", D["labels"]) is not False,
        "label_size": round(_num(raw.get("label_size"), D["label_size"], 0.6, 1.8), 2),
        "particles": _pick(raw.get("particles"), PARTICLES, D["particles"]),
        "particle_amount": round(_num(raw.get("particle_amount"), D["particle_amount"], 0, 1), 2),
        "camera": _pick(raw.get("camera"), CAMERAS, D["camera"]),
        "zoom": round(_num(raw.get("zoom"), D["zoom"], 1.0, 1.5), 2),
        "vignette": round(_num(raw.get("vignette"), D["vignette"], 0, 1), 2),
        "message_pos": _pick(raw.get("message_pos"), POSITIONS, D["message_pos"]),
        "message_size": int(_num(raw.get("message_size"), D["message_size"], 32, 84)),
        "intro_title": raw.get("intro_title") is True,
        "watermark": _text(raw.get("watermark"), 40),
        "fps": fps if fps in FPS_OPTIONS else D["fps"],
        "music_volume": round(_num(raw.get("music_volume"), D["music_volume"], 0, 1), 2),
        "seed": int(_num(raw.get("seed"), D["seed"], 0, 99999)),
    }


# ==== Script writing

SCENE_WORDS = {
    "track": ("run", "race", "speed", "win", "talent", "fast", "slow", "compet", "first"),
    "gap": ("risk", "jump", "leap", "fear", "courage", "brave", "doubt", "faith"),
    "couch": ("comfort", "lazy", "couch", "phone", "scroll", "procrast", "zone"),
    "boulder": ("burden", "weight", "push", "struggle", "persever", "never give"),
    "crowd": ("crowd", "follow", "alone", "different", "get up", "stand", "others", "people", "ego"),
    "cliff": ("climb", "mountain", "fall", "fail", "hard", "pain", "top", "summit"),
    "stairs": ("step", "stairs", "daily", "habit", "progress", "consisten", "growth"),
}
PROMPT = """You plan one animated YouTube Short in the style of minimalist white stick-figure metaphor animations.
Two labeled stick figures act out a life lesson. The hero wins, the rival stays behind.
Theme from the user: {theme}

Pick exactly ONE scene id:
{scenes}

Return JSON only, no prose:
{{"title": "...", "scene": "...", "hero": "...", "rival": "...", "message": "..."}}
- hero: the virtue that wins, 1 or 2 words, e.g. DISCIPLINE
- rival: the force that stays behind, 1 or 2 words, e.g. COMFORT
- title: punchy Shorts title, under 60 characters
- message: one short line shown at the end, under 60 characters"""


def fallback_script(theme: str) -> Dict[str, Any]:
    low = theme.lower()
    parts = re.split(r"\s+(?:vs\.?|versus|over|beats|or)\s+", theme, maxsplit=1, flags=re.I)
    scene = next((s for s, words in SCENE_WORDS.items() if any(w in low for w in words)), "stairs")
    spec = {"title": theme.strip().title()[:80], "scene": scene, "message": ""}
    if len(parts) == 2:
        spec.update(hero=parts[0], rival=parts[1])
    return normalize_spec(spec)


def write_script(theme: str) -> Dict[str, Any]:
    theme = re.sub(r"\s+", " ", str(theme or "")).strip()[:300]
    if not theme:
        raise ValueError("Type a theme first")
    try:
        from core.ai_engine import MultiModelAIEngine
        scenes = "\n".join(f"- {k}: {v['about']}" for k, v in SCENES.items())
        data, _ = MultiModelAIEngine.get_instance().generate_json(PROMPT.format(theme=theme, scenes=scenes), task="copywriting", timeout=120.0)
        if isinstance(data, dict) and data.get("hero") and data.get("rival"):
            spec = normalize_spec(data)
            return {k: spec[k] for k in ("title", "scene", "hero", "rival", "message")} | {"source": "ai"}
    except Exception:
        pass
    spec = fallback_script(theme)
    return {k: spec[k] for k in ("title", "scene", "hero", "rival", "message")} | {"source": "fallback"}


# ==== Drawing helpers

@lru_cache(maxsize=24)
def _font(size: int):
    return get_font("C:/Windows/Fonts/arialbd.ttf", size)


@lru_cache(maxsize=1)
def _radial() -> Image.Image:
    return ImageOps.invert(Image.radial_gradient("L")).point(lambda v: int(clamp((v - 128) / 127) ** 2.2 * 255))


@lru_cache(maxsize=64)
def _glow_patch(r: int, color: Tuple[int, int, int]) -> Image.Image:
    mask = _radial().resize((2 * r, 2 * r), Image.BILINEAR)
    return Image.composite(Image.new("RGB", mask.size, color), Image.new("RGB", mask.size, (0, 0, 0)), mask)


def add_glow(img: Image.Image, cx: float, cy: float, r: float, color: Tuple[int, int, int], k: float = 1.0):
    r = max(2, int(r))
    x, y = int(cx - r), int(cy - r)
    if x > img.width or y > img.height or x + 2 * r < 0 or y + 2 * r < 0 or k <= 0.01:
        return
    region = img.crop((x, y, x + 2 * r, y + 2 * r))
    lit = ImageChops.screen(region, _glow_patch(r, color))
    img.paste(lit if k >= 0.99 else Image.blend(region, lit, clamp(k)), (x, y))


def gradient(size: Tuple[int, int], top: Tuple[int, int, int], bottom: Tuple[int, int, int]) -> Image.Image:
    g = Image.linear_gradient("L").resize(size)
    return Image.merge("RGB", [g.point(lambda v, a=a, b=b: int(a + (b - a) * v / 255)) for a, b in zip(top, bottom)])


def tone_luts(tones) -> List[List[int]]:
    (s, m, h), luts = tones, []
    for c in range(3):
        luts.append([int(lerp(s[c], m[c], v / 48)) if v < 48 else int(lerp(m[c], h[c], (v - 48) / 207)) for v in range(256)])
    return luts


def spaced_text(img: Image.Image, cx: float, cy: float, text: str, size: int, color=(255, 255, 255), spacing: float = 0.12, alpha: float = 1.0):
    if not text or alpha <= 0.01:
        return
    font = _font(size)
    gap = size * spacing
    widths = [font.getlength(c) for c in text]
    total = sum(widths) + gap * (len(text) - 1)
    pad = size
    layer = Image.new("RGBA", (int(total + 2 * pad), int(size * 1.6 + 2 * pad)), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for ink, off in (((0, 0, 0, int(170 * alpha)), 3), (tuple(color) + (int(255 * alpha),), 0)):
        x = pad
        for c, w in zip(text, widths):
            d.text((x + off, pad + off), c, font=font, fill=ink)
            x += w + gap
    img.paste(layer, (int(cx - layer.width / 2), int(cy - pad - size * 0.6)), layer)


def wrap(text: str, size: int, max_w: float) -> List[str]:
    font, lines, cur = _font(size), [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if cur and font.getlength(trial) * 1.1 > max_w:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    return lines + ([cur] if cur else [])


# ==== Stick figure

POSES = ("stand", "walk", "run", "climb", "kneel", "sit", "hug", "slump", "phone", "cheer", "reach", "push", "jump", "lounge")


def pose(name: str, ph: float = 0.0) -> Dict[str, Any]:
    s, c = math.sin(ph), math.cos(ph)
    p = {"lean": 0.0, "drop": 0.0, "head": 0.0, "fa": (96.0, 92.0), "ba": (84.0, 88.0), "fl": (94.0, 90.0), "bl": (86.0, 90.0)}
    if name in ("walk", "climb", "push"):
        lift = 18 if name == "climb" else 0
        p.update(lean=8.0 if name == "climb" else 3.0, drop=1.5 * abs(c),
                 fl=(90 - 26 * s - lift * max(0, s), 98 - 26 * s + 34 * max(0, -c)), bl=(90 + 26 * s - lift * max(0, -s), 98 + 26 * s + 34 * max(0, c)),
                 fa=(90 + 22 * s, 72 + 22 * s), ba=(90 - 22 * s, 72 - 22 * s))
        if name == "push":
            p.update(lean=40.0, head=-18.0, fa=(-14.0 + 4 * s, -8.0), ba=(-4.0 - 4 * s, 2.0),
                     fl=(70 - 22 * s, 100 - 22 * s + 30 * max(0, -c)), bl=(110 + 22 * s, 112 + 22 * s + 30 * max(0, c)))
    elif name == "run":
        p.update(lean=14.0, drop=3 * abs(c),
                 fl=(80 - 44 * s, 110 - 30 * s + 60 * max(0, -c)), bl=(80 + 44 * s, 110 + 30 * s + 60 * max(0, c)),
                 fa=(90 + 48 * s, 20 + 48 * s), ba=(90 - 48 * s, 20 - 48 * s))
    elif name == "kneel":
        p.update(lean=34.0, drop=16.0, fl=(12.0, 92.0), bl=(118.0, 176.0), fa=(96.0, 94.0), ba=(84.0, 92.0), head=-10.0)
    elif name == "sit":
        p.update(lean=-8.0, drop=40.0, fl=(4.0, 8.0), bl=(-4.0, 6.0), fa=(118.0, 112.0), ba=(126.0, 118.0))
    elif name == "hug":
        p.update(lean=10.0, drop=38.0, fl=(-38.0, 78.0), bl=(-30.0, 86.0), fa=(30.0, -14.0), ba=(36.0, -6.0), head=14.0)
    elif name == "slump":
        p.update(lean=20.0, head=28.0, fa=(100.0, 100.0), ba=(96.0, 98.0))
    elif name == "phone":
        p.update(lean=6.0, head=26.0, drop=38.0, fl=(-34.0, 80.0), bl=(-26.0, 88.0), fa=(70.0, -40.0), ba=(62.0, -30.0))
    elif name == "lounge":
        p.update(lean=-34.0, head=22.0, fl=(6.0, 74.0), bl=(12.0, 82.0), fa=(64.0, -44.0), ba=(150.0, 112.0))
    elif name == "cheer":
        bob = 6 * math.sin(ph)
        p.update(lean=-4.0, head=-14.0, fa=(-62.0 + bob, -84.0 + bob), ba=(-118.0 - bob, -96.0 - bob), fl=(98.0, 92.0), bl=(80.0, 88.0))
    elif name == "reach":
        p.update(lean=10.0, fa=(-4.0, -10.0), ba=(8.0, 2.0))
    elif name == "jump":
        p.update(lean=12.0, head=-8.0, fl=(-18.0, 70.0), bl=(20.0, 110.0), fa=(-40.0, -62.0), ba=(-74.0, -96.0))
    return p


def _mix(a: float, b: float, k: float) -> float:
    return a + ((b - a + 180) % 360 - 180) * k


def blend(a: Dict[str, Any], b: Dict[str, Any], k: float) -> Dict[str, Any]:
    k = ease(k)
    out = {key: lerp(a[key], b[key], k) for key in ("lean", "drop", "head")}
    for key in ("fa", "ba", "fl", "bl"):
        out[key] = (_mix(a[key][0], b[key][0], k), _mix(a[key][1], b[key][1], k))
    return out


def draw_figure(frame: Image.Image, x: float, y: float, size: float, p: Dict[str, Any], facing: int = 1,
                color=(242, 244, 248), alpha: float = 1.0, glow: float = 0.0, shade: float = 0.74) -> Dict[str, Tuple[float, float]]:
    u = size / 100.0 * SS
    lw, lh = int(160 * u) + 4, int(160 * u) + 4
    ox, oy = lw / 2, 136 * u
    layer = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)

    def at(base, length, deg):
        r = math.radians(deg)
        return (base[0] + math.cos(r) * length * u * facing, base[1] + math.sin(r) * length * u)

    def limb(pts, width, ink):
        d.line(pts, fill=ink, width=max(1, int(width)), joint="curve")
        for px, py in pts:
            d.ellipse((px - width / 2, py - width / 2, px + width / 2, py + width / 2), fill=ink)

    back = tuple(int(v * shade) for v in color) + (255,)
    front = tuple(color) + (255,)
    d.ellipse((ox - 18 * u, oy - 3 * u, ox + 18 * u, oy + 3 * u), fill=(0, 0, 0, 80))
    hip = (ox, oy + (-46 + p["drop"]) * u)
    torso = -90 + p["lean"]
    shoulder = at(hip, 30, torso)
    neck = at(shoulder, 5, torso)
    head = at(neck, 8.5, torso + p["head"])
    joints = {}
    for side, ink in (("b", back), ("f", front)):
        if side == "f":
            limb([hip, shoulder, neck], 7.4 * u, front)
        knee = at(hip, 22, p[side + "l"][0])
        limb([hip, knee, at(knee, 23, p[side + "l"][1])], 5.6 * u, ink)
        elbow = at(shoulder, 16, p[side + "a"][0])
        hand = at(elbow, 15, p[side + "a"][1])
        limb([shoulder, elbow, hand], 5.0 * u, ink)
        joints["hand_" + side] = hand
    r = 7.8 * u
    d.ellipse((head[0] - r, head[1] - r, head[0] + r, head[1] + r), fill=front)
    small = layer.resize((lw // SS, lh // SS), Image.LANCZOS)
    if alpha < 0.99:
        small.putalpha(small.getchannel("A").point(lambda v: int(v * alpha)))
    pos = (int(x - ox / SS), int(y - oy / SS))
    if glow > 0.01:
        halo = small.getchannel("A").filter(ImageFilter.GaussianBlur(max(2, size * 0.05))).point(lambda v: int(min(255, v * glow)))
        frame.paste(Image.new("RGB", small.size, tuple(min(255, int(v * 0.8 + 50)) for v in color)), pos, halo)
    frame.paste(small, pos, small)
    to_frame = lambda pt: (pos[0] + pt[0] / SS, pos[1] + pt[1] / SS)
    out = {k: to_frame(v) for k, v in joints.items()}
    out["head_top"] = to_frame((head[0], head[1] - r))
    return out


def actor(x, y, size, name, ph=0.0, facing=1, color=(242, 244, 248), label="", prev=None, k=1.0, glow=0.0, alpha=1.0, phone=False, label_alpha=1.0):
    p = pose(name, ph) if prev is None or k >= 1 else blend(pose(prev, ph), pose(name, ph), k)
    return {"x": x, "y": y, "size": size, "p": p, "facing": facing, "color": color, "label": label, "glow": glow,
            "alpha": alpha, "phone": phone, "label_alpha": label_alpha}


def phased(t: float, steps: List[Tuple[float, str]]) -> Tuple[str, Optional[str], float]:
    cur, prev, start = steps[0][1], None, 0.0
    for at, name in steps[1:]:
        if t >= at:
            cur, prev, start = name, cur, at
    return cur, prev, clamp((t - start) / 0.45) if prev else 1.0


# ==== Particles

class Particles:
    def __init__(self, kind: str, amount: float, seed: int):
        rng = random.Random(seed + 101)
        n = int({"none": 0, "dust": 90, "snow": 220, "rain": 260, "embers": 80}[kind] * amount)
        self.kind = kind
        self.items = [(rng.uniform(0, W), rng.uniform(0, H), rng.uniform(0.5, 1.0), rng.uniform(0, 6.28)) for _ in range(n)]

    def draw(self, img: Image.Image, t: float):
        if not self.items:
            return
        d = ImageDraw.Draw(img)
        for x0, y0, z, ph in self.items:
            if self.kind == "rain":
                x, y = (x0 - t * 260 * z) % W, (y0 + t * 1500 * z) % H
                v = int(110 + 70 * z)
                d.line([x, y, x - 9 * z, y + 46 * z], fill=(v, v + 6, v + 18), width=max(1, int(2 * z)))
            elif self.kind == "snow":
                x, y = (x0 + 30 * math.sin(t * 0.9 + ph)) % W, (y0 + t * 110 * z) % H
                r, v = 2 + 3.5 * z, int(170 + 80 * z)
                d.ellipse([x - r, y - r, x + r, y + r], fill=(v, v, v))
            elif self.kind == "dust":
                x, y = (x0 + t * 18 * z + 12 * math.sin(t * 0.6 + ph)) % W, (y0 - t * 10 * z) % H
                r, v = 1.2 + 1.8 * z, int(90 + 90 * z * (0.6 + 0.4 * math.sin(t * 2 + ph)))
                d.ellipse([x - r, y - r, x + r, y + r], fill=(v, v, min(255, v + 12)))
            else:
                x, y = (x0 + 25 * math.sin(t * 1.3 + ph)) % W, (y0 - t * 170 * z) % H
                r, f = 1.5 + 2.5 * z, 0.6 + 0.4 * math.sin(t * 9 + ph)
                d.ellipse([x - r, y - r, x + r, y + r], fill=(255, int(120 + 90 * f), int(40 * f)))


# ==== Scenes

class Scene:
    world: Tuple[int, int] = (W, H)

    def __init__(self, spec: Dict[str, Any]):
        self.spec, self.T, self.rng = spec, spec["duration"], random.Random(spec["seed"])
        self.hc, self.rc, self.glow = hex_rgb(spec["hero_color"]), hex_rgb(spec["rival_color"]), spec["glow"]
        tones = [hex_rgb(v) for v in spec["custom_tones"]] if spec["palette"] == "custom" else PALETTES[spec["palette"]]["tones"]
        self.luts = tone_luts(tones) if tones else None
        bg = self.build()
        self.bg = self.grade(bg)

    def grade(self, img: Image.Image) -> Image.Image:
        if not self.luts:
            return img
        lum = img.convert("L")
        return Image.merge("RGB", [lum.point(lut) for lut in self.luts])

    def tone(self, color: Tuple[int, int, int]) -> Tuple[int, int, int]:
        if not self.luts:
            return color
        v = int(0.299 * color[0] + 0.587 * color[1] + 0.114 * color[2])
        return tuple(lut[v] for lut in self.luts)

    def canvas(self, top, bottom) -> Tuple[Image.Image, ImageDraw.ImageDraw]:
        img = gradient((self.world[0] * SS, self.world[1] * SS), top, bottom)
        return img, ImageDraw.Draw(img)

    def finish(self, img: Image.Image) -> Image.Image:
        return img.resize(self.world, Image.LANCZOS)

    def follow(self, t: float, fn: Callable[[float], Tuple[float, float]], zoom: float = 1.0) -> Tuple[float, float, float]:
        pts = [fn(max(0.0, t - i * 0.12)) for i in range(8)]
        return sum(p[0] for p in pts) / 8, sum(p[1] for p in pts) / 8, zoom

    def build(self) -> Image.Image:
        raise NotImplementedError

    def plan(self, t: float) -> Tuple[Tuple[float, float, float], List[Dict[str, Any]]]:
        raise NotImplementedError

    def effects(self, frame: Image.Image, cam, t: float):
        pass

    def moon(self, img, d, x, y, r=60):
        s = SS
        add_glow(img, x * s, y * s, r * 8.5 * s, (70, 80, 110))
        d.ellipse([(x - r) * s, (y - r) * s, (x + r) * s, (y + r) * s], fill=(236, 238, 244))

    def stars(self, d, n, y_max):
        s = SS
        for _ in range(n):
            x, y, r = self.rng.uniform(0, self.world[0]), self.rng.uniform(0, y_max), self.rng.uniform(0.8, 2.2)
            v = self.rng.randint(120, 230)
            d.ellipse([(x - r) * s, (y - r) * s, (x + r) * s, (y + r) * s], fill=(v, v, min(255, v + 15)))


class Stairs(Scene):
    world = (2300, 2900)
    FLOOR, X0, RUN, RISE, N = 2700, 420, 66, 70, 24

    def build(self):
        img, d = self.canvas((7, 9, 17), (30, 34, 48))
        s, rng = SS, self.rng
        self.moon(img, d, 1900, 520)
        for _ in range(14):
            x, w, top, g = rng.randint(0, 2300), rng.randint(60, 180), rng.randint(700, 2100), rng.randint(0, 6)
            d.rectangle([x * s, top * s, (x + w) * s, self.FLOOR * s], fill=(16 + g, 18 + g, 28 + g))
        F, X0, R, Y, N = self.FLOOR, self.X0, self.RUN, self.RISE, self.N
        pts = [(X0, F)]
        for i in range(N):
            pts += [(X0 + i * R, F - (i + 1) * Y), (X0 + (i + 1) * R, F - (i + 1) * Y)]
        pts += [(2300, F - N * Y), (2300, 2900), (X0, 2900)]
        d.polygon([(a * s, b * s) for a, b in pts], fill=(34, 37, 50))
        d.rectangle([0, F * s, X0 * s, 2900 * s], fill=(22, 24, 34))
        d.line([0, F * s, X0 * s, F * s], fill=(74, 80, 98), width=3 * s)
        for i in range(N):
            x, y = X0 + i * R, F - (i + 1) * Y
            d.rectangle([x * s, y * s, (x + R) * s, (y + Y) * s], fill=(42 + i // 3, 46 + i // 3, 60 + i // 3))
            d.line([x * s, y * s, (x + R) * s, y * s], fill=(128, 136, 158), width=3 * s)
        d.line([(X0 + N * R) * s, (F - N * Y) * s, 2300 * s, (F - N * Y) * s], fill=(128, 136, 158), width=3 * s)
        return self.finish(img)

    def hero_xy(self, t):
        c0, c1 = 2.2, self.T - 2.4
        if t < 1.2:
            return 300.0, float(self.FLOOR)
        if t < c0:
            return lerp(300, self.X0 - 20, ease((t - 1.2) / (c0 - 1.2))), float(self.FLOOR)
        p = self.N * clamp((t - c0) / (c1 - c0))
        if p < self.N:
            i = math.floor(p)
            return self.X0 - 20 + p * self.RUN, self.FLOOR - self.RISE * (i + ease((p - i) / 0.6))
        return lerp(self.X0 - 20 + self.N * self.RUN, 2040, ease((t - c1) / 1.0)), float(self.FLOOR - self.N * self.RISE)

    def plan(self, t):
        c0, c1 = 2.2, self.T - 2.4
        x, y = self.hero_xy(t)
        name, prev, k = phased(t, [(0, "stand"), (1.2, "walk"), (c0, "climb"), (c1 + 1.0, "cheer")])
        ph = self.N * math.pi * clamp((t - c0) / (c1 - c0)) if name == "climb" else t * 7
        cam = self.follow(t, lambda q: (self.hero_xy(q)[0] + 60, self.hero_xy(q)[1] - 420))
        return cam, [
            actor(150, self.FLOOR, 240, "phone", facing=1, color=self.rc, label=self.spec["rival"], phone=True),
            actor(x, y, 240, name, ph, 1, self.hc, self.spec["hero"], prev, k, glow=self.glow),
        ]


class Track(Scene):
    world = (3200, 1920)

    def build(self):
        img, d = self.canvas((5, 7, 13), (20, 22, 32))
        s, rng = SS, self.rng
        for x in (300, 1100, 1900, 2700):
            add_glow(img, x * s, 90 * s, 560 * s, (120, 130, 160))
            d.ellipse([(x - 40) * s, 70 * s, (x + 40) * s, 104 * s], fill=(235, 238, 245))
        for j in range(15):
            r = 8 + j * 0.8
            y = 280 + j * 46
            x = rng.uniform(0, r)
            while x < 3200:
                g = rng.randint(26, 50) + j * 2
                d.ellipse([(x - r * 1.6) * s, (y + r * 0.7) * s, (x + r * 1.6) * s, (y + r * 3) * s], fill=(g - 8, g - 6, g))
                d.ellipse([(x - r) * s, (y - r) * s, (x + r) * s, (y + r) * s], fill=(g, g + 2, g + 10))
                x += r * 2.6 + rng.uniform(0, r)
        d.rectangle([0, 980 * s, 3200 * s, 1040 * s], fill=(13, 15, 22))
        d.line([0, 980 * s, 3200 * s, 980 * s], fill=(92, 98, 116), width=3 * s)
        d.rectangle([0, 1040 * s, 3200 * s, 1920 * s], fill=(40, 44, 58))
        for k in range(1, 7):
            y = 1040 + 880 * (k / 6) ** 1.35
            d.line([0, y * s, 3200 * s, y * s], fill=(150, 156, 172), width=int((2 + k * 0.6) * s))
        for x in (430, 2700):
            d.line([x * s, 1040 * s, (x - 50) * s, 1920 * s], fill=(236, 238, 244), width=8 * s)
        self.lights = [(rng.uniform(0, 3200), rng.uniform(280, 940), rng.uniform(0, 6.28)) for _ in range(110)]
        return self.finish(img)

    def hero_x(self, t):
        a, b = 0.12 * self.T, 0.95 * self.T
        return 430 + 2220 * clamp((t - a) / (b - a)) ** 1.1

    def rival_x(self, t):
        T = self.T
        if t < 0.45 * T:
            return 700 + 1200 * (1 - (1 - t / (0.45 * T)) ** 2)
        return 1900 + 150 * ease((t - 0.45 * T) / (0.15 * T))

    def plan(self, t):
        T = self.T
        hn, hp, hk = phased(t, [(0, "kneel"), (0.12 * T, "run"), (0.95 * T, "cheer")])
        rn, rp, rk = phased(t, [(0, "run"), (0.45 * T, "walk"), (0.6 * T, "slump")])
        cam = self.follow(t, lambda q: (self.hero_x(q) + 220, 960))
        return cam, [
            actor(self.rival_x(t), 1330, 230, rn, t * 11, 1, self.rc, self.spec["rival"], rp, rk),
            actor(self.hero_x(t), 1720, 300, hn, t * 11, 1, self.hc, self.spec["hero"], hp, hk, glow=self.glow),
        ]

    def effects(self, frame, cam, t):
        d = ImageDraw.Draw(frame)
        cx, cy, z = cam
        for x, y, ph in self.lights:
            sx, sy = (x - cx) * z + W / 2, (y - cy) * z + H / 2
            if -5 < sx < W + 5:
                v = clamp(0.6 + 0.4 * math.sin(t * 3 + ph))
                c = self.tone((235, 238, 245))
                d.ellipse([sx - 2.5, sy - 2.5, sx + 2.5, sy + 2.5], fill=tuple(int(a * v) for a in c))


class Crowd(Scene):
    def build(self):
        img, d = self.canvas((5, 6, 11), (20, 22, 32))
        s, rng = SS, self.rng
        cone = Image.new("L", img.size, 0)
        ImageDraw.Draw(cone).polygon([(470 * s, 0), (610 * s, 0), (820 * s, 1920 * s), (260 * s, 1920 * s)], fill=70)
        cone = cone.filter(ImageFilter.GaussianBlur(60 * s))
        img = Image.composite(Image.new("RGB", img.size, (120, 130, 160)), img, cone)
        img = self.finish(img)
        self.members = []
        for j in range(8):
            y = 980 + j * 125
            size = 110 + j * 34
            x = rng.uniform(-size * 0.2, size * 0.3)
            while x < W + size * 0.3:
                if abs(x - 540) > size * 0.5:
                    g = 42 + j * 8 + rng.randint(-6, 6)
                    name = rng.choice(("stand", "stand", "slump", "slump", "phone"))
                    draw_figure(img, x, y, size, pose(name), rng.choice((1, -1)), (g, g + 3, g + 12), shade=0.85)
                    self.members.append((x, y, size))
                x += size * 0.42 + rng.uniform(0, size * 0.12)
        return img

    def hero_xy(self, t):
        k = ease((t - 0.3 * self.T) / (0.55 * self.T))
        y = lerp(1105, 1780, k)
        return 540 + 30 * math.sin(k * math.pi), y, 130 + (y - 1105) * 0.42

    def plan(self, t):
        T = self.T
        x, y, size = self.hero_xy(t)
        name, prev, k = phased(t, [(0, "hug"), (0.18 * T, "stand"), (0.3 * T, "walk"), (0.85 * T, "cheer")])
        tag = min(self.members[:30], key=lambda m: abs(m[0] - 260) + abs(m[1] - 1105))
        return (540, lerp(1150, 1300, ease(t / T)), lerp(1.0, 1.08, ease(t / T))), [
            {"x": tag[0], "y": tag[1], "size": tag[2], "p": None, "label": self.spec["rival"], "label_alpha": 0.8},
            actor(x, y, size, name, t * 7, 1, self.hc, self.spec["hero"], prev, k, glow=self.glow * lerp(0.6, 1.7, ease(t / T))),
        ]


class Cliff(Scene):
    world = (1080, 2400)
    FLOOR, BASE, TOP = 2250, (760, 2250), (180, 1000)

    def build(self):
        img, d = self.canvas((4, 6, 15), (26, 30, 46))
        s, rng = SS, self.rng
        self.stars(d, 170, 1500)
        self.moon(img, d, 250, 430, 70)
        ridge = [(0, 1600)] + [(x, 1450 + rng.uniform(-160, 140)) for x in range(0, 1200, 120)] + [(1080, 2400), (0, 2400)]
        d.polygon([(a * s, b * s) for a, b in ridge], fill=(15, 17, 28))
        (bx, by), (tx, ty) = self.BASE, self.TOP
        d.polygon([(0, ty * s), (tx * s, ty * s), (bx * s, by * s), (1080 * s, by * s), (1080 * s, 2400 * s), (0, 2400 * s)], fill=(30, 33, 46))
        d.line([0, ty * s, tx * s, ty * s, bx * s, by * s, 1080 * s, by * s], fill=(104, 112, 134), width=4 * s, joint="curve")
        for _ in range(26):
            k = rng.random()
            x, y = lerp(bx, tx, k) + rng.uniform(5, 60), lerp(by, ty, k) + rng.uniform(10, 90)
            r = rng.uniform(10, 26)
            d.polygon([((x - r) * s, (y + r * 0.5) * s), (x * s, (y - r * 0.6) * s), ((x + r) * s, (y + r * 0.4) * s)], fill=(22, 24, 34))
        for a in (-18, 18):
            d.line([(995 - 34) * s, (self.FLOOR - 6 - a * 0.2) * s, (995 + 34) * s, (self.FLOOR - 6 + a * 0.2) * s], fill=(70, 44, 30), width=9 * s)
        return self.finish(img)

    def hero_xy(self, t):
        c0, c1 = 1.6, self.T - 2.4
        (bx, by), (tx, ty) = self.BASE, self.TOP
        if t < c0:
            return lerp(740, bx, ease((t - 0.8) / 0.8)), float(by)
        if t < c1:
            k = (t - c0) / (c1 - c0)
            return lerp(bx, tx, k), lerp(by, ty, k)
        return lerp(tx, 110, ease((t - c1) / 1.0)), float(ty)

    def plan(self, t):
        c1 = self.T - 2.4
        x, y = self.hero_xy(t)
        name, prev, k = phased(t, [(0, "stand"), (0.8, "walk"), (1.6, "climb"), (c1, "walk"), (c1 + 1.0, "cheer")])
        cam = self.follow(t, lambda q: (540, self.hero_xy(q)[1] - 240))
        return cam, [
            actor(900, self.FLOOR, 240, "hug", facing=1, color=self.rc, label=self.spec["rival"]),
            actor(x, y, 240, name, t * 8, -1, self.hc, self.spec["hero"], prev, k, glow=self.glow),
        ]

    def effects(self, frame, cam, t):
        cx, cy, z = cam
        sx, sy = (995 - cx) * z + W / 2, (self.FLOOR - 14 - cy) * z + H / 2
        if sy > H + 300:
            return
        flick = 0.78 + 0.22 * math.sin(t * 13) * math.sin(t * 7.3 + 1)
        add_glow(frame, sx, sy, 560 * z, (210, 90, 30), flick)
        d = ImageDraw.Draw(frame)
        for color, hgt, wid in (((230, 80, 30), 70, 30), ((255, 170, 50), 46, 19), ((255, 236, 150), 24, 10)):
            h = hgt * z * (0.85 + 0.25 * flick)
            sway = 6 * z * math.sin(t * 9)
            d.polygon([(sx - wid * z, sy), (sx + sway, sy - h), (sx + wid * z, sy)], fill=color)


class Couch(Scene):
    world = (2000, 1920)
    FLOOR, DOOR = 1560, (1700, 1860, 1040)

    def build(self):
        img, d = self.canvas((9, 9, 15), (26, 26, 36))
        s = SS
        x0, x1, top = self.DOOR
        spill = Image.new("L", img.size, 0)
        ImageDraw.Draw(spill).polygon([(x0 * s, self.FLOOR * s), (x1 * s, self.FLOOR * s), (x1 * s, 1920 * s), (900 * s, 1920 * s)], fill=120)
        img = Image.composite(Image.new("RGB", img.size, (150, 156, 176)), img, spill.filter(ImageFilter.GaussianBlur(40 * s)))
        d = ImageDraw.Draw(img)
        d.rectangle([0, self.FLOOR * s, 2000 * s, 1920 * s], fill=(19, 19, 27))
        d.line([0, self.FLOOR * s, 2000 * s, self.FLOOR * s], fill=(70, 72, 88), width=3 * s)
        d.rectangle([330 * s, 520 * s, 640 * s, 900 * s], outline=(52, 56, 74), width=6 * s, fill=(16, 18, 30))
        d.line([485 * s, 520 * s, 485 * s, 900 * s], fill=(52, 56, 74), width=5 * s)
        add_glow(img, x0 * s + (x1 - x0) * s / 2, (top + 260) * s, 620 * s, (150, 160, 190))
        d.rectangle([x0 * s, top * s, x1 * s, self.FLOOR * s], fill=(238, 240, 246))
        d.rectangle([(x0 - 14) * s, (top - 14) * s, (x1 + 14) * s, self.FLOOR * s], outline=(60, 62, 78), width=10 * s)
        for box, fill in (([280, 1240, 760, 1400], (52, 46, 52)), ([260, 1380, 780, 1520], (60, 52, 58)),
                          ([232, 1320, 312, 1520], (68, 60, 66)), ([728, 1320, 808, 1520], (68, 60, 66))):
            d.rounded_rectangle([v * s for v in box], radius=22 * s, fill=fill)
        for x in (280, 760):
            d.rectangle([x * s, 1520 * s, (x + 16) * s, self.FLOOR * s], fill=(30, 28, 34))
        d.line([140 * s, self.FLOOR * s, 140 * s, 1150 * s], fill=(50, 50, 60), width=6 * s)
        d.polygon([(95 * s, 1150 * s), (185 * s, 1150 * s), (165 * s, 1090 * s), (115 * s, 1090 * s)], fill=(120, 100, 80))
        return self.finish(img)

    def hero_x(self, t):
        return lerp(900, 1600, ease((t - 0.22 * self.T) / (0.6 * self.T)))

    def plan(self, t):
        T = self.T
        name, prev, k = phased(t, [(0, "stand"), (0.22 * T, "walk"), (0.82 * T, "cheer")])
        facing = -1 if t < 0.2 * T else 1
        x = self.hero_x(t)
        cam = self.follow(t, lambda q: (self.hero_x(q) - 120, 960))
        return cam, [
            actor(500, 1495, 240, "lounge", facing=1, color=self.rc, label=self.spec["rival"], phone=True),
            actor(x, self.FLOOR, 250, name, t * 7, facing, self.hc, self.spec["hero"], prev, k, glow=self.glow),
        ]

    def effects(self, frame, cam, t):
        cx, cy, z = cam
        sx, sy = (140 - cx) * z + W / 2, (1125 - cy) * z + H / 2
        add_glow(frame, sx, sy, 420 * z, (230, 150, 70), 0.9 + 0.05 * math.sin(t * 2))


class Gap(Scene):
    world = (2700, 1920)
    LEFT, RIGHT = (1250, 1350), (1600, 1300)

    def build(self):
        img, d = self.canvas((6, 8, 16), (28, 32, 46))
        s, rng = SS, self.rng
        self.stars(d, 120, 900)
        self.moon(img, d, 2200, 420, 64)
        x = -40
        while x < 2700:
            w, top = rng.randint(90, 220), rng.randint(760, 1150)
            g = rng.randint(14, 22)
            d.rectangle([x * s, top * s, (x + w) * s, 1920 * s], fill=(g, g + 2, g + 10))
            for wy in range(top + 30, 1700, 46):
                for wx in range(x + 16, x + w - 20, 34):
                    if rng.random() < 0.22:
                        v = rng.randint(70, 130)
                        d.rectangle([wx * s, wy * s, (wx + 14) * s, (wy + 20) * s], fill=(v, v, v + 12))
            x += w + rng.randint(10, 40)
        (lx, ly), (rx, ry) = self.LEFT, self.RIGHT
        d.rectangle([0, ly * s, lx * s, 1920 * s], fill=(30, 32, 44))
        d.rectangle([rx * s, ry * s, 2700 * s, 1920 * s], fill=(30, 32, 44))
        d.line([0, ly * s, lx * s, ly * s], fill=(120, 128, 150), width=4 * s)
        d.line([rx * s, ry * s, 2700 * s, ry * s], fill=(120, 128, 150), width=4 * s)
        return self.finish(img)

    def hero_xy(self, t):
        T, (lx, ly), (rx, ry) = self.T, self.LEFT, self.RIGHT
        a, j0, j1 = 0.12 * T, 0.5 * T, 0.62 * T
        if t < j0:
            return lerp(250, lx - 60, clamp((t - a) / (j0 - a)) ** 1.25), float(ly)
        if t < j1:
            k = (t - j0) / (j1 - j0)
            return lerp(lx - 60, rx + 80, k), lerp(ly, ry, k) - 300 * math.sin(k * math.pi)
        return lerp(rx + 80, 2150, ease((t - j1) / (0.25 * T))), float(ry)

    def plan(self, t):
        T = self.T
        x, y = self.hero_xy(t)
        name, prev, k = phased(t, [(0, "stand"), (0.12 * T, "run"), (0.5 * T, "jump"), (0.62 * T, "run"), (0.72 * T, "walk"), (0.87 * T, "cheer")])
        rn, rp, rk = phased(t, [(0, "stand"), (0.1 * T, "walk"), (0.42 * T, "slump")])
        rx = lerp(520, 1110, ease((t - 0.1 * T) / (0.32 * T)))
        cam = self.follow(t, lambda q: (self.hero_xy(q)[0] + 150, 960))
        return cam, [
            actor(rx, self.LEFT[1], 225, rn, t * 7, 1, self.rc, self.spec["rival"], rp, rk),
            actor(x, y, 245, name, t * 11, 1, self.hc, self.spec["hero"], prev, k, glow=self.glow),
        ]


class Boulder(Scene):
    world = (2600, 1920)
    R = 170

    def gy(self, x):
        return 1650.0 if x < 500 else 1010.0 if x > 2100 else 1650 - (x - 500) * 0.4

    def build(self):
        img, d = self.canvas((5, 7, 15), (26, 30, 44))
        s, rng = SS, self.rng
        self.stars(d, 150, 1000)
        self.moon(img, d, 2200, 380, 66)
        ridge = [(0, 1300)] + [(x, 1150 + rng.uniform(-170, 120)) for x in range(0, 2800, 160)] + [(2600, 1920), (0, 1920)]
        d.polygon([(a * s, b * s) for a, b in ridge], fill=(15, 17, 28))
        pts = [(0, 1650), (500, 1650), (2100, 1010), (2600, 1010)]
        d.polygon([(a * s, b * s) for a, b in pts + [(2600, 1920), (0, 1920)]], fill=(30, 33, 46))
        d.line([v * s for p in pts for v in p], fill=(104, 112, 134), width=4 * s, joint="curve")
        return self.finish(img)

    def hero_x(self, t):
        T = self.T
        if t < 0.15 * T:
            return lerp(360, 520, ease(t / (0.15 * T)))
        return lerp(520, 1880, clamp((t - 0.15 * T) / (0.7 * T)))

    def plan(self, t):
        T = self.T
        x = self.hero_x(t)
        name, prev, k = phased(t, [(0, "walk"), (0.15 * T, "push"), (0.86 * T, "cheer")])
        cam = self.follow(t, lambda q: (self.hero_x(q) + 160, self.gy(self.hero_x(q)) - 320))
        return cam, [
            actor(200, 1650, 230, "hug", facing=1, color=self.rc, label=self.spec["rival"]),
            actor(x, self.gy(x), 240, name, t * 5, 1, self.hc, self.spec["hero"], prev, k, glow=self.glow),
        ]

    def effects(self, frame, cam, t):
        cx, cy, z = cam
        bx = self.hero_x(t) + 130 + self.R * 0.9
        by = self.gy(bx) - self.R * 0.96
        sx, sy, r = (bx - cx) * z + W / 2, (by - cy) * z + H / 2, self.R * z
        d = ImageDraw.Draw(frame)
        d.ellipse([sx - r, sy - r, sx + r, sy + r], fill=self.tone((52, 55, 68)), outline=self.tone((96, 102, 122)), width=max(2, int(4 * z)))
        rot = (bx - 650) / self.R
        for a, l in ((0.3, 0.7), (2.2, 0.55), (4.1, 0.8)):
            ang = a + rot
            d.line([sx + math.cos(ang) * r * 0.15, sy + math.sin(ang) * r * 0.15, sx + math.cos(ang) * r * l, sy + math.sin(ang) * r * l],
                   fill=self.tone((34, 36, 46)), width=max(2, int(5 * z)))


SCENE_CLASSES = {"stairs": Stairs, "track": Track, "crowd": Crowd, "cliff": Cliff, "couch": Couch, "gap": Gap, "boulder": Boulder}


# ==== Render

class MetaphorRenderer:
    def __init__(self, spec: Dict[str, Any]):
        self.spec = normalize_spec(spec)
        self.scene = SCENE_CLASSES[self.spec["scene"]](self.spec)
        self.particles = Particles(self.spec["particles"], self.spec["particle_amount"], self.spec["seed"])
        lo = 255 - 200 * self.spec["vignette"]
        v = ImageOps.invert(Image.radial_gradient("L")).resize((W // 10, H // 10)).point(lambda a: int(lo + (255 - lo) * (a / 255) ** 0.35))
        self.vignette = Image.merge("RGB", [v.resize((W, H), Image.BILINEAR)] * 3)

    @property
    def fps(self) -> int:
        return self.spec["fps"]

    @property
    def frames(self) -> int:
        return int(round(self.spec["duration"] * self.fps))

    def camera(self, cam, t: float):
        cx, cy, z = cam
        sp, T = self.spec, self.spec["duration"]
        z *= sp["zoom"]
        if sp["camera"] == "push":
            z *= lerp(1.0, 1.16, ease(t / T))
        elif sp["camera"] == "handheld":
            cx += 9 * math.sin(t * 1.3) + 4 * math.sin(t * 3.7)
            cy += 7 * math.sin(t * 1.7 + 1) + 3 * math.sin(t * 4.3)
            z *= 1.03
        ww, wh = self.scene.world
        z = max(z, W / ww, H / wh)
        hw, hh = W / 2 / z, H / 2 / z
        return clamp(cx, hw, ww - hw), clamp(cy, hh, wh - hh), z

    def text_block(self, img, text, size, y, alpha):
        for i, line in enumerate(wrap(text.upper(), size, W * 0.82)):
            spaced_text(img, W / 2, y + i * size * 1.42, line, size, spacing=0.05, alpha=alpha)

    def frame(self, t: float) -> Image.Image:
        scene, sp, T = self.scene, self.spec, self.spec["duration"]
        cam, actors = scene.plan(t)
        cx, cy, z = self.camera(cam, t)
        hw, hh = W / 2 / z, H / 2 / z
        img = scene.bg.resize((W, H), Image.BILINEAR, box=(cx - hw, cy - hh, cx + hw, cy + hh))
        scene.effects(img, (cx, cy, z), t)
        to = lambda px, py: ((px - cx) * z + W / 2, (py - cy) * z + H / 2)
        for a in actors:
            sx, sy = to(a["x"], a["y"])
            size = a["size"] * z
            if a["p"] is not None:
                if not (-size < sx < W + size and -size * 0.2 < sy < H + size * 1.2):
                    continue
                j = draw_figure(img, sx, sy, size, a["p"], a["facing"], a["color"], a["alpha"], a["glow"])
                if a["phone"]:
                    hx, hy = j["hand_f"]
                    add_glow(img, hx, hy, size * 0.3, (90, 140, 220))
                    ImageDraw.Draw(img).rectangle([hx - size * 0.012, hy - size * 0.03, hx + size * 0.022, hy + size * 0.01], fill=(170, 210, 255))
                top = j["head_top"][1]
            else:
                top = sy - size * 0.62
            if sp["labels"]:
                spaced_text(img, sx, top - 28 * sp["label_size"], a["label"], max(18, int(size * 0.11 * sp["label_size"])), alpha=a["label_alpha"] * ease(t / 0.8))
        self.particles.draw(img, t)
        img = ImageChops.multiply(img, self.vignette)
        if sp["intro_title"]:
            self.text_block(img, sp["title"], 64, H * 0.2, min(ease((t - 0.3) / 0.5), ease((2.8 - t) / 0.5)))
        if sp["message"]:
            size = sp["message_size"]
            y = {"top": 300, "middle": H * 0.44, "bottom": H * 0.76}[sp["message_pos"]]
            self.text_block(img, sp["message"], size, y, ease((t - (T - 3.4)) / 0.7))
        if sp["watermark"]:
            spaced_text(img, W / 2, H - 150, sp["watermark"], 26, spacing=0.06, alpha=0.45)
        fade = min(ease(t / 0.6), ease((T - t) / 0.6))
        if fade < 0.99:
            img = Image.blend(Image.new("RGB", (W, H)), img, fade)
        return img

    def render(self, out: Path, progress: Optional[Callable[[float], None]] = None, stop: Optional[Callable[[], bool]] = None) -> Path:
        out = Path(out)
        out.parent.mkdir(parents=True, exist_ok=True)
        T, fps = self.spec["duration"], self.fps
        cmd = [FFMPEG_PATH, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-"]
        bgm = BGMManager.get_track_path(self.spec["bgm"])
        if bgm:
            cmd += ["-stream_loop", "-1", "-i", str(bgm)]
        else:
            cmd += ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
        cmd += ["-map", "0:v", "-map", "1:a", "-t", f"{T:.2f}",
                "-af", f"afade=in:d=1,afade=out:st={max(0.0, T - 1.6):.2f}:d=1.6,volume={self.spec['music_volume']:.2f}",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
                "-movflags", "+faststart", str(out)]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            for i in range(self.frames):
                if stop and stop():
                    raise InterruptedError("Render cancelled")
                proc.stdin.write(self.frame(i / fps).tobytes())
                if progress and i % 15 == 0:
                    progress(i / self.frames)
            proc.stdin.close()
            err = proc.stderr.read().decode("utf-8", "replace")
            if proc.wait() != 0:
                raise RuntimeError(f"FFmpeg failed: {err[-400:]}")
        except BaseException:
            proc.kill()
            proc.wait()
            out.unlink(missing_ok=True)
            raise
        out.with_suffix(".json").write_text(json.dumps(self.spec), encoding="utf-8")
        return out


# ==== Previews

_PREVIEW_CACHE: "OrderedDict[str, MetaphorRenderer]" = OrderedDict()
_PREVIEW_LOCK = threading.Lock()


def _jpeg(img: Image.Image, width: int) -> bytes:
    buf = io.BytesIO()
    img.resize((width, width * H // W), Image.LANCZOS).save(buf, "JPEG", quality=84)
    return buf.getvalue()


def _renderer(spec: Dict[str, Any]) -> MetaphorRenderer:
    key = json.dumps(spec, sort_keys=True)
    with _PREVIEW_LOCK:
        r = _PREVIEW_CACHE.get(key)
        if r:
            _PREVIEW_CACHE.move_to_end(key)
            return r
    r = MetaphorRenderer(spec)
    with _PREVIEW_LOCK:
        _PREVIEW_CACHE[key] = r
        while len(_PREVIEW_CACHE) > 4:
            _PREVIEW_CACHE.popitem(last=False)
    return r


def preview_jpeg(spec: Any, t: float, width: int = 540) -> bytes:
    spec = normalize_spec(spec)
    r = _renderer(spec)
    return _jpeg(r.frame(clamp(float(t), 0.0, spec["duration"] - 0.05)), int(clamp(width, 120, 1080)))


@lru_cache(maxsize=64)
def scene_thumb(scene: str, palette: str) -> bytes:
    spec = normalize_spec({"scene": scene, "palette": palette, "message": "", "particles": "none", "duration": 12})
    return _jpeg(MetaphorRenderer(spec).frame(6.5), 216)
