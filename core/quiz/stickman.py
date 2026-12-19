import io
import math
import random
from functools import lru_cache
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw

from .templates import FONT_FILES, GREEN, clamp, ease_back, ease_out, load_font

YELLOW = (255, 212, 0)
INK = (17, 17, 17)
WHITE = (255, 255, 255)
TONGUE = (255, 107, 129)
BLUSH = (255, 150, 160)

POSES = ("pointing", "presenting", "happy", "celebrating", "thinking", "surprised", "encouraging", "holding",
         "dancing", "laughing", "clapping", "scratching", "tapping", "shrugging")
GESTURES = ("pointing", "presenting")
CELEBRATIONS = ("celebrating", "happy", "encouraging", "dancing", "laughing", "clapping")
THINKS = ("thinking", "scratching", "tapping", "shrugging")
PHRASES = ("THIS ONE!", "THAT'S THE ANSWER!", "YES! THAT'S CORRECT!", "YES! CORRECT!", "BRILLIANT!", "YOU GOT IT!", "WELL DONE!")
PRAISE_MIX = ("YES! THAT'S CORRECT!", "BRILLIANT!", "YOU GOT IT!", "WELL DONE!", "YES! CORRECT!")
WIDE_TIMERS = ("bar", "terminal", "race")
EXPLAIN = ("off", "teacher", "presenter", "hold", "cheer", "thumbs")
EXPLAIN_MODES = {
    "teacher": {"label": "Teacher", "about": "Points at the explanation like a lesson on the board.", "pose": "pointing"},
    "presenter": {"label": "Presenter", "about": "Shows the explanation off with an open hand.", "pose": "presenting"},
    "hold": {"label": "Sign holder", "about": "Lifts the explanation over its head with both hands.", "pose": "holding"},
    "cheer": {"label": "Cheerleader", "about": "Jumps and cheers next to the explanation.", "pose": "celebrating"},
    "thumbs": {"label": "Thumbs up", "about": "Gives a friendly thumbs up beside it.", "pose": "encouraging"},
}
EXPLAIN_SIDES = ("left", "right")
EXPLAIN_BUBBLES = ("none", "HERE'S WHY!", "FUN FACT!", "DID YOU KNOW?", "LISTEN UP!", "NOW YOU KNOW!")
CHARACTERS = {
    "classic": {"label": "Classic", "about": "Cheerful quiz host with a yellow cap.", "hat": "cap", "color": YELLOW,
                "energy": 1.0, "wobble": 0.0, "jitter": 0.0, "faces": {}},
    "funny": {"label": "Funny", "about": "Goofy, bouncy, tongue out, propeller hat.", "hat": "propeller", "color": (255, 92, 120),
              "energy": 1.6, "wobble": 9.0, "jitter": 0.0, "faces": {"smile": "silly", "grin": "silly", "happy": "silly", "cheer": "silly"}},
    "serious": {"label": "Serious", "about": "Calm professor: glasses, tie, barely moves.", "hat": "none", "glasses": "square",
                "tie": (36, 64, 150), "color": (226, 232, 240), "energy": 0.25, "wobble": 0.0, "jitter": 0.0,
                "faces": {"smile": "flat", "grin": "flat", "happy": "smirk", "cheer": "smirk", "wink": "flat"}},
    "overthinker": {"label": "Overthinker", "about": "Nervous, sweating, full of question marks.", "hat": "hair", "sweat": True,
                    "marks": True, "color": (140, 200, 255), "energy": 0.8, "wobble": 0.0, "jitter": 1.6,
                    "faces": {"smile": "nervous", "grin": "nervous", "happy": "nervous", "think": "worry"}},
    "cool": {"label": "Cool", "about": "Laid-back, shades and a backwards cap.", "hat": "back", "glasses": "shades", "color": (40, 40, 48),
             "energy": 0.6, "wobble": 3.0, "jitter": 0.0, "faces": {"smile": "smirk", "grin": "smirk", "surprised": "smirk"}},
    "nerd": {"label": "Nerd", "about": "Round glasses, bow tie, very excited.", "hat": "none", "glasses": "round", "bow": (220, 40, 60),
             "color": (110, 220, 140), "energy": 1.2, "wobble": 0.0, "jitter": 0.0, "faces": {"smile": "grin"}},
}
CHARACTERS.update({
    "doodle": {"label": "Doodle", "about": "Plain line drawing, skeptical hand-on-chin thinker.", "style": "line", "hat": "none",
               "think": "chin_hip", "color": (240, 240, 240), "energy": 0.7, "wobble": 0.0, "jitter": 0.0,
               "faces": {"think": "skeptic", "smile": "smile", "grin": "grin"}},
    "sketch": {"label": "Pencil sketch", "about": "Hand-drawn pencil look, worried and sweating.", "style": "sketch", "hat": "tuft",
               "think": "chin_hip", "sweat": True, "color": (205, 205, 240), "energy": 0.6, "wobble": 0.0, "jitter": 0.0,
               "faces": {"think": "frown"}},
    "chewer": {"label": "Pen chewer", "about": "Chews a pen while working out the answer.", "style": "line", "hat": "tuft",
               "think": "pen", "prop": "pen", "color": (255, 235, 160), "energy": 0.8, "wobble": 0.0, "jitter": 0.0,
               "faces": {"think": "worry"}},
    "office": {"label": "Office thinker", "about": "Tie, black shoes and a big question mark.", "style": "line", "hat": "tuft",
               "think": "chin_hip", "tie": INK, "shoes": INK, "qmark": INK, "color": (230, 230, 230), "energy": 0.5,
               "wobble": 0.0, "jitter": 0.0, "faces": {"think": "flat"}},
    "hmm": {"label": "Hmm sitter", "about": "Sits on a stool going \"Hmm...\" then jumps up.", "style": "line", "hat": "none",
            "think": "sit", "prop": "stool", "hmm": True, "color": (255, 255, 255), "energy": 0.9, "wobble": 0.0, "jitter": 0.0,
            "faces": {}},
    "mannequin": {"label": "3D mannequin", "about": "Smooth grey 3D figure with a red question mark.", "style": "mannequin",
                  "hat": "swoop", "think": "point_up", "qmark": (214, 40, 40), "color": (214, 40, 40), "energy": 0.8,
                  "wobble": 0.0, "jitter": 0.0, "faces": {"think": "frown", "smile": "smile"}},
})
CHARACTERS.update({
    "detective": {"label": "Detective", "about": "Fedora, trench coat, studies clues with a magnifying glass.", "hat": "fedora",
                  "coat": (196, 160, 110), "belt": (120, 90, 55), "think": "magnify", "prop": "magnifier", "color": (196, 160, 110),
                  "energy": 0.7, "wobble": 0.0, "jitter": 0.0, "faces": {"think": "skeptic", "smile": "smirk"}},
    "scientist": {"label": "Mad scientist", "about": "Wild white hair, lab coat, bubbling flask.", "hat": "wild", "glasses": "round",
                  "coat": (250, 250, 250), "think": "flask", "prop": "flask", "color": (120, 230, 90), "energy": 1.3,
                  "wobble": 0.0, "jitter": 0.6, "faces": {"think": "worry"}},
    "ninja": {"label": "Ninja", "about": "Masked in black, headband flutters, flips when right.", "hat": "band", "fill": (38, 38, 46), "head": (38, 38, 46),
              "eyeband": (255, 222, 186), "think": "fold", "flip": True, "color": (220, 30, 50), "energy": 1.1, "wobble": 0.0,
              "jitter": 0.0, "faces": {"think": "skeptic", "smile": "smirk", "grin": "smirk"}},
    "robot": {"label": "Robot", "about": "Boxy metal bot, jerky moves, blinking LEDs.", "style": "robot", "hat": "antenna", "steps": 8,
              "fill": (196, 202, 214), "think": "chin_hip", "color": (60, 230, 255), "energy": 0.9, "wobble": 0.0, "jitter": 0.0, "faces": {}},
    "hero": {"label": "Superhero", "about": "Flowing cape, mask and star; hands on hips.", "hat": "none", "cape": (214, 30, 45),
             "mask": (30, 70, 200), "emblem": (255, 212, 0), "think": "hero", "color": (30, 70, 200), "energy": 1.3, "wobble": 0.0,
             "jitter": 0.0, "faces": {"think": "smirk", "smile": "grin"}},
})
MIX = {"character": tuple(CHARACTERS), "explain": tuple(EXPLAIN_MODES), "gesture": GESTURES, "celebration": CELEBRATIONS, "think_pose": THINKS, "phrase1": ("THIS ONE!", "THAT'S THE ANSWER!"), "phrase2": PRAISE_MIX,
       "explain_side": EXPLAIN_SIDES, "explain_bubble": EXPLAIN_BUBBLES[1:]}
DEFAULTS = {"enabled": False, "character": "mix", "gesture": "mix", "celebration": "mix", "phrase1": "mix",
            "phrase2": "mix", "think": True, "think_pose": "thinking", "sfx": True, "duration": 3.5, "explain": "mix",
            "explain_side": "mix", "explain_bubble": "mix"}
DURATION = (2.0, 8.0)

CANVAS = (124, 140)
ORIGIN = (62, 130)
SHOULDER_Y = -58
BLEND = 0.22


def normalize(raw: Any) -> Dict[str, Any]:
    st = dict(DEFAULTS)
    if isinstance(raw, dict):
        st.update({k: raw[k] for k in DEFAULTS if k in raw})
    for flag in ("enabled", "think", "sfx"):
        st[flag] = bool(st[flag])
    for key, allowed in (("character", CHARACTERS), ("gesture", GESTURES), ("celebration", CELEBRATIONS), ("think_pose", THINKS), ("phrase1", PHRASES), ("phrase2", PHRASES),
                         ("explain", EXPLAIN), ("explain_side", EXPLAIN_SIDES), ("explain_bubble", EXPLAIN_BUBBLES)):
        if st[key] not in allowed and not (key in MIX and st[key] == "mix"):
            st[key] = DEFAULTS[key]
    try:
        d = float(st["duration"])
    except (TypeError, ValueError):
        d = DEFAULTS["duration"]
    st["duration"] = round(clamp(d if math.isfinite(d) else DEFAULTS["duration"], *DURATION), 2)
    return st


def praise(st: Dict[str, Any], index: int) -> str:
    return PRAISE_MIX[index % len(PRAISE_MIX)] if st["phrase2"] == "mix" else st["phrase2"]


def pick(st: Dict[str, Any], index: int) -> Dict[str, Any]:
    return {**st, **{k: pool[index % len(pool)] for k, pool in MIX.items() if st.get(k) == "mix"}}


def thinks(st: Dict[str, Any], countdown_style: str) -> bool:
    return st["think"] and countdown_style not in WIDE_TIMERS


def beats(phases: Dict[str, Any], st: Dict[str, Any], countdown_style: str = "template") -> Dict[str, float]:
    cs = phases["countdown"][0]
    rs, re = phases["reveal"]
    mid = rs + max(1.0, (re - rs) * 0.5)
    think = thinks(st, countdown_style)
    return {"enter": cs if think else rs, "think": think, "surprise": rs, "gesture": rs + 0.35,
            "bubble1": rs + 0.4, "celebrate": mid, "bubble2": mid, "end": re}


def keyframes(b: Dict[str, Any], st: Dict[str, Any]) -> List[Tuple[float, str]]:
    keys = [(b["enter"], st.get("think_pose", "thinking"))] if b["think"] else []
    return keys + [(b["surprise"], "surprised"), (b["gesture"], st["gesture"]), (b["celebrate"], st["celebration"])]


def state_at(t: float, b: Dict[str, Any], st: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if t < b["enter"]:
        return None
    keys = keyframes(b, st)
    k = max(n for n, (at, _) in enumerate(keys) if at <= t) if t >= keys[0][0] else 0
    at, pose = keys[k]
    prev = keys[k - 1] if k else None
    return {"pose": pose, "since": t - at, "prev": prev[1] if prev else None, "prev_since": at - prev[0] if prev else 0.0,
            "blend": ease_out((t - at) / BLEND) if prev else 1.0, "enter": ease_out((t - b["enter"]) / 0.55),
            "walk": t - b["enter"]}


def bubble_at(t: float, b: Dict[str, Any]) -> Optional[Tuple[int, float]]:
    if b["bubble1"] <= t < b["bubble2"]:
        return 1, t - b["bubble1"]
    if b["bubble2"] <= t:
        return 2, t - b["bubble2"]
    return None


def aim(feet: Tuple[float, float], target: Tuple[float, float], u: float, facing: int) -> float:
    dx = (target[0] - feet[0]) * facing / u
    dy = (target[1] - feet[1]) / u - SHOULDER_Y
    return clamp(math.degrees(math.atan2(dy, dx)), -60.0, 115.0)


HIP_ON_HIP = (125.0, 35.0)


def pose_params(name: str, since: float, aim_deg: float = 30.0, character: str = "classic") -> Dict[str, Any]:
    bob = math.sin(since * 4.2)
    p = {"pose": name, "since": since, "lean": 0.0, "jump": 0.0, "tilt": 0.0, "fa": (75.0, 85.0), "ba": (105.0, 95.0), "fl": (82.0, 92.0), "bl": (98.0, 88.0),
         "face": "smile", "hf": "fist", "hb": "fist", "look": (0.4, 0.0)}
    if name == "pointing":
        jab = 6 * math.sin(clamp(since / 0.3) * math.pi)
        p.update(fa=(aim_deg, aim_deg), ba=HIP_ON_HIP, hf="point", face="grin", lean=4 + jab * 0.4, jump=0.8 * bob + 0.8,
                 look=(math.cos(math.radians(aim_deg)), math.sin(math.radians(aim_deg)) * 0.8))
    elif name == "presenting":
        a = aim_deg + 12
        p.update(fa=(a, a - 28), ba=HIP_ON_HIP, hf="palm", face="smile", lean=5, jump=0.6 * bob + 0.6,
                 look=(math.cos(math.radians(a)), math.sin(math.radians(a)) * 0.8))
    elif name == "happy":
        sway = 6 * math.sin(since * 5)
        p.update(fa=(-22 + sway, -68 + sway), ba=(-158 - sway, -112 - sway), hf="thumb", hb="thumb", face="happy",
                 jump=2.5 * abs(math.sin(since * 4.5)), look=(0.2, -0.2))
    elif name == "celebrating":
        hop = abs(math.sin(since * 6.0))
        wave = 14 * math.sin(since * 12)
        p.update(fa=(-8 + wave, -62 + wave), ba=(-172 + wave, -118 + wave), hf="fist", hb="fist", face="cheer",
                 jump=11 * hop, fl=(80 - 18 * hop, 100 + 32 * hop), bl=(96 - 12 * hop, 108 + 34 * hop),
                 tilt=5 * math.sin(since * 6), look=(0.2, -0.3))
    elif name == "thinking":
        p.update(fa=(30.0, -125.0), ba=(100.0, 12.0), hf="fist", hb="fist", face="think", tilt=-8 + 2 * bob,
                 jump=0.6 * bob + 0.6, look=(0.5, -1.0))
    elif name == "surprised":
        jolt = 7 * math.sin(clamp(since / 0.28) * math.pi)
        p.update(fa=(-12.0, -42.0), ba=(-168.0, -138.0), hf="palm", hb="palm", face="surprised", lean=-6, jump=jolt,
                 look=(0.6, 0.0))
    elif name == "encouraging":
        nod = 3 * math.sin(since * 5)
        p.update(fa=(40.0, -88.0 + nod), ba=HIP_ON_HIP, hf="thumb", face="wink", lean=4, jump=0.6 * bob + 0.6,
                 look=(0.1, 0.1))
    elif name == "dancing":
        w = (math.tanh(3 * math.sin(since * 6.5)) / math.tanh(3) + 1) / 2
        mix = lambda a, b: (a[0] + (b[0] - a[0]) * w, a[1] + (b[1] - a[1]) * w)
        p.update(fa=mix((-55.0, -80.0), (35.0, 70.0)), ba=mix((150.0, 110.0), (-125.0, -100.0)), hf="point", hb="point", face="happy",
                 tilt=9 * (2 * w - 1), jump=3 * abs(math.sin(since * 13)), fl=(84 + 10 * (2 * w - 1), 92 + 6 * (2 * w - 1)),
                 bl=(96 + 10 * (2 * w - 1), 88 + 6 * (2 * w - 1)), look=(0.3, -0.2))
    elif name == "laughing":
        shake = math.sin(since * 15)
        p.update(fa=(70.0, 160.0), ba=(110.0, 20.0), hf="fist", hb="fist", face="cheer", lean=-9 + 2.5 * shake, tilt=-5 + 3 * shake,
                 jump=2.2 * abs(shake), look=(0.2, -0.6))
    elif name == "clapping":
        gap = abs(math.sin(since * 9))
        p.update(fa=(38.0 - 14 * gap, -24.0 - 22 * gap), ba=(52.0 + 10 * gap, -12.0 + 26 * gap), hf="palm", hb="palm", face="happy",
                 jump=1.6 * gap, lean=3, look=(0.6, 0.0))
    elif name == "scratching":
        rub = 14 * math.sin(since * 16)
        p.update(fa=(-72.0, -170.0 + rub), ba=HIP_ON_HIP, hf="fist", face="worry", tilt=7 + bob, jump=0.4 * bob + 0.4, look=(0.3, -0.9))
    elif name == "tapping":
        tap = 6 * max(0.0, math.sin(since * 9))
        p.update(fa=(-62.0, -122.0 + tap), ba=HIP_ON_HIP, hf="point", face="think", tilt=-6 + bob, jump=0.5 * bob + 0.5, look=(0.5, -1.0))
    elif name == "shrugging":
        lift = max(0.0, math.sin(since * 3.2))
        p.update(fa=(62.0 - 10 * lift, -18.0 - 14 * lift), ba=(118.0 + 10 * lift, -162.0 + 14 * lift), hf="palm", hb="palm", face="skeptic",
                 jump=2.5 * lift, look=(0.5, -0.1))
    elif name == "holding":
        p.update(fa=(-62.0, -84.0), ba=(-118.0, -96.0), hf="palm", hb="palm", face="smile", tilt=3 * math.sin(since * 3), look=(0.2, -0.5), reach=46.0)
    style = CHARACTERS.get(character, {}).get("think")
    if name == "thinking" and style == "chin_hip":
        p.update(fa=(30.0, -125.0), ba=HIP_ON_HIP, hf="fist", look=(0.5, -0.8))
    elif name == "thinking" and style == "point_up":
        p.update(fa=(-40.0, -86.0 + 3 * bob), ba=HIP_ON_HIP, hf="point", tilt=-4 + bob, look=(0.3, -1.0))
    elif name == "thinking" and style == "pen":
        p.update(fa=(20.0, -100.0), ba=(98.0, 80.0), hf="fist", lean=4, look=(0.7, -0.7))
    elif name == "thinking" and style == "magnify":
        p.update(fa=(-5.0, -40.0 + 4 * bob), ba=HIP_ON_HIP, hf="fist", lean=8, tilt=4, look=(1.0, -0.2))
    elif name == "thinking" and style == "flask":
        p.update(fa=(55.0, -55.0), ba=(30.0, -125.0), hf="fist", tilt=-6 + 2 * bob, look=(0.9, -0.4))
    elif name == "thinking" and style == "hero":
        p.update(fa=HIP_ON_HIP, ba=HIP_ON_HIP, lean=-5, jump=0.4 * bob + 0.4, look=(0.6, -0.2), fl=(74.0, 86.0), bl=(106.0, 94.0))
    elif name == "thinking" and style == "fold":
        p.update(fa=(60.0, -175.0), ba=(70.0, -178.0), lean=-2, look=(0.8, 0.0))
    elif name == "thinking" and style == "sit":
        p.update(fa=(40.0, -128.0), ba=(62.0, 30.0), hf="fist", lean=16, tilt=8 + bob, jump=-16.0, fl=(-4.0, 88.0), bl=(10.0, 96.0),
                 look=(0.6, 0.3), seat=True)
    return p


def walk(p: Dict[str, Any], since: float, amount: float) -> Dict[str, Any]:
    if amount <= 0.001:
        return p
    sw = math.sin(since * 13) * 28 * amount
    q = dict(p)
    q["fl"] = (90 + sw, 95 + max(0.0, sw) * 0.5)
    q["bl"] = (90 - sw, 95 + max(0.0, -sw) * 0.5)
    q["jump"] = p["jump"] + 2.5 * abs(math.sin(since * 13)) * amount
    return q


def _mix_angle(a: float, b: float, k: float) -> float:
    d = (b - a + 180) % 360 - 180
    return a + d * k


def blend(a: Dict[str, Any], b: Dict[str, Any], k: float) -> Dict[str, Any]:
    if k >= 0.999:
        return b
    out = dict(b if k >= 0.5 else a)
    for key in ("lean", "jump", "tilt"):
        out[key] = a[key] + (b[key] - a[key]) * k
    for key in ("fa", "ba", "fl", "bl"):
        out[key] = (_mix_angle(a[key][0], b[key][0], k), _mix_angle(a[key][1], b[key][1], k))
    out["look"] = tuple(a["look"][n] + (b["look"][n] - a["look"][n]) * k for n in range(2))
    return out


def styled(p: Dict[str, Any], character: str, t: float) -> Dict[str, Any]:
    c = CHARACTERS.get(character, CHARACTERS["classic"])
    q = dict(p, char=character, t=t)
    q["jump"] = p["jump"] * c["energy"] if p["jump"] >= 0 else p["jump"]
    q["tilt"] = p["tilt"] * min(1.0, c["energy"]) + c["wobble"] * math.sin(t * 7)
    q["lean"] = p["lean"] * min(1.0, c["energy"] + 0.3) + c["jitter"] * math.sin(t * 43)
    q["face"] = c["faces"].get(p["face"], p["face"])
    if c.get("flip") and p.get("pose") == "celebrating":
        k = clamp(p.get("since", 0.0) / 0.7)
        q["spin"] = 360 * ease_out(k) if k < 1 else 0.0
        q["jump"] = q["jump"] + 14 * math.sin(k * math.pi)
    return q


def params_at(state: Dict[str, Any], aim_deg: float, character: str = "classic") -> Dict[str, Any]:
    steps = CHARACTERS.get(character, {}).get("steps")
    if steps:
        q = lambda v: math.floor(v * steps) / steps
        state = dict(state, since=q(state["since"]), prev_since=q(state["prev_since"]), walk=q(state["walk"]),
                     blend=1.0 if state["blend"] > 0.5 else 0.0, enter=round(state["enter"] * 4) / 4)
    cur = pose_params(state["pose"], state["since"], aim_deg, character)
    if state["prev"] and state["blend"] < 0.999:
        cur = blend(pose_params(state["prev"], state["prev_since"], aim_deg, character), cur, state["blend"])
    return styled(walk(cur, state["walk"], 1 - state["enter"]), character, state["walk"])


def _pt(origin, x, y):
    return (origin[0] + x, origin[1] + y)


def _polar(p, length, deg):
    r = math.radians(deg)
    return (p[0] + math.cos(r) * length, p[1] + math.sin(r) * length)


def _limb(d: ImageDraw.ImageDraw, pts, width: float, outline: float, fill=WHITE, ink=INK):
    for color, w in ((ink, width + 2 * outline), (fill, width)):
        d.line(pts, fill=color, width=max(1, int(round(w))), joint="curve")
        for x, y in pts:
            r = w / 2
            d.ellipse((x - r, y - r, x + r, y + r), fill=color)


def _hand(d, at, deg, kind, u, facing, fill=WHITE, ink=INK, scale=1.0):
    ow = 2.0 * u * scale
    r = 4.4 * u * scale
    if kind == "point":
        tip = _polar(at, 9.5 * u, deg)
        _limb(d, [at, tip], 3.2 * u * scale, ow * 0.8, fill, ink)
    elif kind == "thumb":
        tip = (at[0], at[1] - 8.5 * u)
        _limb(d, [at, tip], 3.4 * u * scale, ow * 0.8, fill, ink)
    elif kind == "palm":
        side = deg - 90 * facing
        _limb(d, [at, _polar(at, 6.5 * u, side)], 3.0 * u * scale, ow * 0.8, fill, ink)
        for spread in (-14, 0, 14):
            _limb(d, [at, _polar(at, 8 * u, deg + spread)], 2.8 * u * scale, ow * 0.7, fill, ink)
    d.ellipse((at[0] - r - ow, at[1] - r - ow, at[0] + r + ow, at[1] + r + ow), fill=ink)
    d.ellipse((at[0] - r, at[1] - r, at[0] + r, at[1] + r), fill=fill)


def _eye(d, c, w, h, u, look, kind):
    x, y = c
    lw = max(1, int(1.7 * u))
    if kind == "half":
        d.ellipse((x - w - lw, y - h * 0.5 - lw, x + w + lw, y + h + lw), fill=INK)
        d.chord((x - w, y - h * 0.5, x + w, y + h), 0, 180, fill=WHITE)
        d.ellipse((x - w * 0.5, y, x + w * 0.5, y + h * 0.9), fill=INK)
        return
    if kind == "closed":
        d.arc((x - w, y - h * 0.6, x + w, y + h * 0.9), 200, 340, fill=INK, width=max(1, int(2.2 * u)))
        return
    d.ellipse((x - w - lw, y - h - lw, x + w + lw, y + h + lw), fill=INK)
    d.ellipse((x - w, y - h, x + w, y + h), fill=WHITE)
    pr = w * (0.42 if kind == "wide" else 0.62)
    px, py = x + look[0] * (w - pr) * 0.8, y + look[1] * (h - pr) * 0.8
    d.ellipse((px - pr, py - pr, px + pr, py + pr), fill=INK)
    hr = pr * 0.38
    d.ellipse((px - pr * 0.45 - hr, py - pr * 0.45 - hr, px - pr * 0.45 + hr, py - pr * 0.45 + hr), fill=WHITE)


def _face(d, head, r, u, p, facing):
    face = p["face"]
    fx = head[0] + 3.5 * u * facing
    ey = head[1] + 1.2 * u
    gap = 6.2 * u
    ew, eh = 4.6 * u, 5.8 * u
    if face == "surprised":
        ew, eh = 5.4 * u, 6.8 * u
    kinds = {"happy": ("closed", "closed"), "cheer": ("closed", "closed"), "wink": ("open", "closed"),
             "surprised": ("wide", "wide"), "silly": ("wide", "open"), "nervous": ("wide", "wide"), "worry": ("wide", "wide"),
             "flat": ("half", "half")}.get(face, ("open", "open"))
    near, far = (fx + gap / 2, fx - gap / 2) if facing > 0 else (fx - gap / 2, fx + gap / 2)
    look = (p["look"][0] * facing, p["look"][1])
    style = CHARACTERS.get(p.get("char"), {}).get("style", "toon")
    for ex, kind in ((far, kinds[0]), (near, kinds[1])):
        if style == "toon" or kind == "closed":
            _eye(d, (ex, ey), ew, eh, u, look, kind)
        else:
            k = 1.15 if kind == "wide" else 1.0
            cx, cy = ex + look[0] * ew * 0.25, ey + look[1] * eh * 0.2
            d.ellipse((cx - ew * 0.42 * k, cy - eh * 0.62 * k, cx + ew * 0.42 * k, cy + eh * 0.62 * k), fill=_ink(style))
    bw = max(1, int(1.9 * u))
    if face in ("nervous", "worry"):
        for k, ex in enumerate((far, near)):
            tip = 1 if k == 0 else -1
            d.line((ex - ew * 0.9, ey - eh - 2.5 * u - tip * 1.5 * u, ex + ew * 0.9, ey - eh - 2.5 * u + tip * 1.5 * u), fill=INK, width=bw)
    if face in ("surprised", "think"):
        lift = 4.5 * u if face == "surprised" else 2.5 * u
        for k, ex in enumerate((far, near)):
            raise_ = lift + (2.2 * u if face == "think" and k == 1 else 0)
            d.line((ex - ew * 0.9, ey - eh - raise_, ex + ew * 0.9, ey - eh - raise_ - 0.8 * u), fill=INK, width=bw)
    my = head[1] + 9.6 * u
    if face == "skeptic":
        d.line((far - ew, ey - eh - 4.5 * u, far + ew, ey - eh - 5.5 * u), fill=INK, width=bw)
        d.line((near - ew * facing, ey - eh - 4.5 * u, near + ew * facing, ey - eh - 1.5 * u), fill=INK, width=bw)
    if face in ("happy", "cheer", "wink", "smile", "grin") and style == "toon":
        for cx in (far - 2.5 * u * facing, near + 2.5 * u * facing):
            d.ellipse((cx - 2.6 * u, my - 3.6 * u, cx + 2.6 * u, my - 1.0 * u), fill=BLUSH + (150,))
    if face == "silly":
        mw, mh = 6.5 * u, 5.5 * u
        d.chord((fx - mw, my - mh, fx + mw, my + mh), 0, 180, fill=INK)
        d.ellipse((fx - 2.8 * u + 2 * u * facing, my + 1.5 * u, fx + 2.8 * u + 2 * u * facing, my + 8.5 * u), fill=TONGUE, outline=INK, width=bw)
    elif face == "frown":
        d.arc((fx - 4.5 * u, my - 0.5 * u, fx + 4.5 * u, my + 6 * u), 200, 340, fill=INK, width=max(1, int(2.0 * u)))
    elif face == "skeptic":
        d.line((fx - 3.5 * u, my + 1.2 * u, fx + 4 * u, my - 0.4 * u), fill=INK, width=max(1, int(2.0 * u)))
    elif face == "flat":
        d.line((fx - 4 * u, my, fx + 4 * u, my), fill=INK, width=max(1, int(2.2 * u)))
    elif face == "smirk":
        d.line((fx - 4 * u * facing, my + 0.6 * u, fx + 4.5 * u * facing, my - 1.8 * u), fill=INK, width=max(1, int(2.2 * u)))
    elif face in ("nervous", "worry"):
        pts = [(fx - 5 * u + k * 2.5 * u, my + (1.2 if k % 2 else -0.6) * u) for k in range(5)]
        d.line(pts, fill=INK, width=bw, joint="curve")
    elif face in ("happy", "cheer"):
        mw, mh = (6.5 * u, 6.0 * u) if face == "cheer" else (5.5 * u, 4.5 * u)
        box = (fx - mw, my - mh, fx + mw, my + mh)
        d.chord(box, 0, 180, fill=INK)
        d.chord((fx - mw * 0.55, my + mh * 0.1, fx + mw * 0.55, my + mh * 0.95), 180, 360, fill=TONGUE)
    elif face == "surprised":
        d.ellipse((fx - 2.6 * u, my - 2.2 * u, fx + 2.6 * u, my + 3.4 * u), fill=INK)
    elif face == "think":
        pts = [(fx - 4 * u + k * 2 * u, my + (1.0 if k % 2 else -0.4) * u) for k in range(5)]
        d.line(pts, fill=INK, width=bw, joint="curve")
    else:
        mw = 6.0 * u if face == "grin" else 4.6 * u
        d.arc((fx - mw, my - 5 * u, fx + mw, my + 2.4 * u), 15, 165, fill=INK, width=max(1, int(2.2 * u)))
    glasses = CHARACTERS.get(p.get("char"), {}).get("glasses")
    if glasses:
        gw, gh = ew * 1.12, eh * (0.9 if glasses == "shades" else 1.05)
        lens = []
        for ex in (far, near):
            ex += (ex - fx) * 0.45
            box = (ex - gw, ey - gh, ex + gw, ey + gh)
            lens.append(box)
            if glasses == "round":
                d.ellipse(box, fill=WHITE, outline=INK, width=bw)
            else:
                d.rounded_rectangle(box, radius=gh * (0.6 if glasses == "shades" else 0.3), fill=INK if glasses == "shades" else WHITE,
                                    outline=INK, width=bw)
            if glasses != "shades":
                pr = gw * (0.3 if face in ("flat", "smirk") else 0.42)
                px, py = ex + look[0] * gw * 0.35, ey + look[1] * gh * 0.3
                d.ellipse((px - pr, py - pr, px + pr, py + pr), fill=INK)
        a, b = sorted(lens)
        d.line((a[2], ey - gh * 0.3, b[0], ey - gh * 0.3), fill=INK, width=bw)
        if glasses == "shades":
            for box in lens:
                d.line((box[0] + gw * 0.5, box[1] + gh * 0.5, box[0] + gw * 0.9, box[1] + gh * 0.25), fill=(255, 255, 255, 170), width=bw)


def _hat(d, head, r, u, facing, c, t):
    kind = c["hat"]
    ow = max(1, int(2.0 * u))
    if kind in ("cap", "propeller"):
        _cap(d, head, r, u, facing, c["color"])
    elif kind == "back":
        _cap(d, head, r, u, -facing, c["color"])
    elif kind == "fedora":
        hc, band = c.get("hat_color", (92, 74, 56)), (40, 30, 24)
        brim_y = head[1] - r * 0.55
        d.ellipse((head[0] - r * 1.45, brim_y - 3 * u, head[0] + r * 1.45, brim_y + 3 * u), fill=hc, outline=INK, width=ow)
        d.rounded_rectangle((head[0] - r * 0.85, brim_y - r * 0.95, head[0] + r * 0.85, brim_y + 0.5 * u), radius=4 * u, fill=hc, outline=INK, width=ow)
        d.rectangle((head[0] - r * 0.85 + ow, brim_y - 4.5 * u, head[0] + r * 0.85 - ow, brim_y - 1.2 * u), fill=band)
    elif kind == "wild":
        for n in range(9):
            a = math.radians(-200 + n * 27)
            base = (head[0] + math.cos(a) * r * 0.9, head[1] + math.sin(a) * r * 0.9)
            ln = (7 + 2.5 * math.sin(n * 1.7 + t * 6)) * u
            tip = (base[0] + math.cos(a) * ln, base[1] + math.sin(a) * ln)
            _limb(d, [base, tip], 3.2 * u, 1.6 * u, (245, 245, 245))
    elif kind == "band":
        y = head[1] - r * 0.42
        d.rectangle((head[0] - r * 0.98, y - 2.6 * u, head[0] + r * 0.98, y + 2.6 * u), fill=c["color"], outline=INK, width=max(1, ow // 2))
        bx = head[0] - r * 0.95 * facing
        for n, dy in enumerate((-1.2, 1.6)):
            wave = math.sin(t * 9 + n * 1.3) * 3 * u
            d.line((bx, y, bx - facing * 7 * u, y + dy * u + wave, bx - facing * 14 * u, y + dy * 2 * u - wave), fill=c["color"],
                   width=max(1, int(2.6 * u)), joint="curve")
    elif kind == "antenna":
        top = head[1] - r * 1.05
        d.line((head[0], top, head[0], top - 8 * u), fill=INK, width=ow)
        blink = (255, 60, 60) if int(t * 2.5) % 2 == 0 else (120, 30, 30)
        d.ellipse((head[0] - 2.8 * u, top - 11 * u, head[0] + 2.8 * u, top - 5.4 * u), fill=blink, outline=INK, width=max(1, ow // 2))
    elif kind == "tuft":
        top = head[1] - r
        for n, (dx, h, bend) in enumerate(((-0.15, 6.5, -3), (0.05, 8.0, 1), (0.25, 6.0, 4))):
            x = head[0] + dx * r * facing
            sway = math.sin(t * 5 + n) * 0.8 * u
            d.line((x, top + 0.8 * u, x + (bend * u + sway) * facing * 0.5, top - h * 0.5 * u, x + (bend * u + sway) * facing, top - h * u),
                   fill=INK, width=max(1, int(1.6 * u)), joint="curve")
    elif kind == "swoop":
        brown, dark = (139, 94, 52), (96, 62, 32)
        cx = head[0] - r * 0.12 * facing
        d.chord((cx - r * 1.02, head[1] - r * 1.08, cx + r * 1.02, head[1] + r * 0.1), 190, 350, fill=brown, outline=dark)
        tip = (head[0] + r * 0.85 * facing, head[1] - r * 0.75)
        d.polygon([(head[0] - r * 0.2 * facing, head[1] - r * 1.08), tip, (head[0] + r * 0.25 * facing, head[1] - r * 0.62)], fill=brown, outline=dark)
    elif kind == "hair":
        top = head[1] - r * 0.92
        for n in range(-3, 4):
            x = head[0] + n * r * 0.24
            d.line((x, top + abs(n) * 1.3 * u, x + n * 1.6 * u + 1.8 * u * math.sin(t * 9 + n), top - 6.5 * u + abs(n) * 1.5 * u), fill=INK, width=ow)
    if kind == "propeller":
        top = head[1] - r - 3.8 * u
        d.line((head[0], top + 2.5 * u, head[0], top - 2.5 * u), fill=INK, width=ow)
        span = 9 * u * abs(math.cos(t * 14)) + 1.5 * u
        for color, dx in (((255, 92, 120), -1), ((70, 160, 255), 1)):
            d.ellipse((head[0] + min(0, dx * span), top - 4.2 * u, head[0] + max(0, dx * span), top - 1.4 * u), fill=color, outline=INK, width=max(1, ow // 2))


def _extras(d, head, r, neck, u, facing, c, p):
    ow = max(1, int(1.8 * u))
    if c.get("tie"):
        x, y = neck
        d.polygon([(x - 2.4 * u, y + 0.5 * u), (x + 2.4 * u, y + 0.5 * u), (x + 3 * u, y + 13 * u), (x, y + 16 * u), (x - 3 * u, y + 13 * u)],
                  fill=c["tie"], outline=INK)
    if c.get("bow"):
        x, y = neck[0], neck[1] + 1.5 * u
        for s in (-1, 1):
            d.polygon([(x, y), (x + s * 7.5 * u, y - 4.5 * u), (x + s * 7.5 * u, y + 4.5 * u)], fill=c["bow"], outline=INK)
        d.ellipse((x - 1.8 * u, y - 1.8 * u, x + 1.8 * u, y + 1.8 * u), fill=c["bow"], outline=INK)
    if c.get("sweat"):
        x = head[0] - facing * r * 0.95
        y = head[1] - r * 0.35 + (p["t"] * 9 % 7) * u
        d.polygon([(x, y - 4.5 * u), (x - 2.6 * u, y + 0.6 * u), (x + 2.6 * u, y + 0.6 * u)], fill=(120, 190, 255))
        d.ellipse((x - 2.7 * u, y - 1.6 * u, x + 2.7 * u, y + 3.6 * u), fill=(120, 190, 255), outline=INK, width=max(1, ow // 2))
    if c.get("qmark") and p.get("pose") in THINKS:
        font = load_font(FONT_FILES["poppins_black"], max(8, int(22 * u)))
        bob = math.sin(p["t"] * 4) * 1.5 * u
        d.text((head[0] + facing * r * 0.15, head[1] - r - 15 * u + bob), "?", font=font, fill=c["qmark"], anchor="mm")
    if c.get("hmm") and p.get("pose") in THINKS:
        font = load_font(FONT_FILES["poppins_black"], max(8, int(9 * u)))
        dots = "." * (1 + int(p["t"] * 3) % 3)
        d.text((head[0] + facing * r * 0.5, head[1] - r - 7 * u), "Hmm" + dots, font=font, fill=INK, anchor="mm")
    if c.get("marks") and p["face"] in ("worry", "nervous", "surprised"):
        font = load_font(FONT_FILES["poppins_black"], max(8, int(11 * u)))
        for n, (dx, dy) in enumerate(((0.9, -1.25), (1.45, -0.75))):
            bob = math.sin(p["t"] * 6 + n * 2) * 1.5 * u
            d.text((head[0] + facing * dx * r, head[1] + dy * r + bob), "?", font=font, fill=INK, anchor="mm", stroke_width=max(1, int(0.8 * u)),
                   stroke_fill=WHITE)


def _ink(style: str):
    return (70, 70, 80) if style == "mannequin" else INK


def _cap(d, head, r, u, facing, color=YELLOW):
    ow = max(1, int(2.0 * u))
    top = head[1] - r - 1.2 * u
    edge = head[1] - r * 0.42
    dome = (head[0] - r * 1.04, top, head[0] + r * 1.04, 2 * edge - top)
    d.pieslice((dome[0] - ow, dome[1] - ow, dome[2] + ow, dome[3] + ow), 180, 360, fill=INK)
    d.pieslice(dome, 180, 360, fill=color)
    by = (dome[1] + dome[3]) / 2
    bx0, bx1 = (head[0] + r * 0.3, head[0] + r * 1.5) if facing > 0 else (head[0] - r * 1.5, head[0] - r * 0.3)
    d.rounded_rectangle((bx0 - ow, by - 1.4 * u - ow, bx1 + ow, by + 2.4 * u + ow), radius=2.6 * u, fill=INK)
    d.rounded_rectangle((bx0, by - 1.4 * u, bx1, by + 2.4 * u), radius=2.0 * u, fill=color)
    d.ellipse((head[0] - 2 * u, top - 2.6 * u, head[0] + 2 * u, top + 1.2 * u), fill=INK)


def _shoe(d, foot, u, facing, color=YELLOW):
    ow = 1.8 * u
    x0, x1 = (foot[0] - 3 * u, foot[0] + 7 * u) if facing > 0 else (foot[0] - 7 * u, foot[0] + 3 * u)
    d.ellipse((x0 - ow, foot[1] - 3.2 * u - ow, x1 + ow, foot[1] + 2.4 * u + ow), fill=INK)
    d.ellipse((x0, foot[1] - 3.2 * u, x1, foot[1] + 2.4 * u), fill=color)


def draw(p: Dict[str, Any], height: float, facing: int = 1, k: int = 2) -> Image.Image:
    u0 = height / 100.0
    u = u0 * k
    c = CHARACTERS.get(p.get("char"), CHARACTERS["classic"])
    W, H = int(CANVAS[0] * u), int(CANVAS[1] * u)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img, "RGBA")
    o = (ORIGIN[0] * u, ORIGIN[1] * u)

    def X(x, y):
        return _pt(o, x * u * facing, y * u)

    def mirror(deg):
        return deg if facing > 0 else 180 - deg

    lift = p["jump"]
    shadow = 1 - clamp(lift / 18) * 0.5
    d.ellipse((o[0] - 22 * u * shadow, o[1] - 2.5 * u, o[0] + 22 * u * shadow, o[1] + 3.5 * u), fill=(0, 0, 0, int(70 * shadow)))
    base_img = img
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img, "RGBA")
    hip = X(0, -34 - lift)
    lean = math.radians(p["lean"])
    neck = X(math.sin(lean) * 26, -34 - lift - math.cos(lean) * 26)
    shoulder = X(math.sin(lean) * 22, -34 - lift - math.cos(lean) * 22)
    tilt = math.radians(p["lean"] + p["tilt"])
    hr = 16.5 * u
    head = (neck[0] + math.sin(tilt) * (hr + 1.5 * u) * facing, neck[1] - math.cos(tilt) * (hr + 1.5 * u))
    lw, ow = 5.6 * u, 2.1 * u
    style = c.get("style", "toon")
    ink = _ink(style)
    fill = c.get("fill") or ((236, 237, 242) if style == "mannequin" else WHITE)
    t = p.get("t", 0.0)
    rng = random.Random(int(p.get("t", 0.0) * 6))

    def limb(pts, scale=1.0):
        if style in ("line", "sketch"):
            width = max(1, int(round((2.4 if style == "line" else 1.9) * u * scale)))
            passes = 1 if style == "line" else 2
            for n in range(passes):
                j = [(x + rng.uniform(-0.7, 0.7) * u * (n + 0.4), y + rng.uniform(-0.7, 0.7) * u * (n + 0.4)) for x, y in pts] if style == "sketch" else pts
                d.line(j, fill=ink if n == 0 else (90, 90, 96), width=width, joint="curve")
        else:
            _limb(d, pts, lw * scale, ow * (0.7 if style == "mannequin" else 1.0), fill, ink)

    def hand(at, deg, kind):
        if style in ("line", "sketch"):
            r = 2.8 * u
            if kind == "point":
                limb([at, _polar(at, 8 * u, deg)], 0.9)
            elif kind == "thumb":
                limb([at, (at[0], at[1] - 7 * u)], 0.9)
            d.ellipse((at[0] - r, at[1] - r, at[0] + r, at[1] + r), fill=WHITE, outline=ink, width=max(1, int(1.8 * u)))
        else:
            _hand(d, at, deg, kind, u, facing, fill, ink, 0.85 if style == "mannequin" else 1.0)

    def shoe(foot):
        if style in ("line", "sketch"):
            x0, x1 = (foot[0] - 4 * u, foot[0] + 6 * u) if facing > 0 else (foot[0] - 6 * u, foot[0] + 4 * u)
            dark = c.get("shoes")
            d.ellipse((x0, foot[1] - 2.6 * u, x1, foot[1] + 1.8 * u), fill=dark or WHITE, outline=ink, width=max(1, int(1.6 * u)))
        else:
            _shoe(d, foot, u, facing, c["color"] if style == "toon" else (200, 200, 208))

    def chain(base, angles, lengths):
        a = _polar(base, lengths[0] * u, mirror(angles[0]))
        return [base, a, _polar(a, lengths[1] * u, mirror(angles[1]))]

    back_leg = chain(hip, p["bl"], (17, 17))
    front_leg = chain(hip, p["fl"], (17, 17))
    arm = (15, 14) if style == "toon" else (17, 17)
    if p.get("reach"):
        arm = tuple(n * p["reach"] / sum(arm) for n in arm)
    back_arm = chain(shoulder, p["ba"], arm)
    front_arm = chain(shoulder, p["fa"], arm)
    if c.get("cape"):
        flow = math.sin(t * 6) * 3 * u
        back = -facing
        hem_y = hip[1] + 18 * u
        hem = [(hip[0] + back * (n * 7.5 - 3) * u + flow * (n / 3), hem_y + math.sin(t * 8 + n) * 2 * u - n * 2.5 * u) for n in range(4)]
        d.polygon([(shoulder[0] + 5 * u, shoulder[1] - 1 * u)] + sorted(hem, key=lambda q: -q[0]) + [(shoulder[0] - 5 * u, shoulder[1] - 1 * u)],
                  fill=c["cape"], outline=INK)
    if p.get("seat") and c.get("prop") == "stool":
        sw = 3.4 * u
        seat_y = o[1] - 15.5 * u
        sx0, sx1 = sorted((hip[0] - 11 * u * facing, hip[0] + 7 * u * facing))
        for lx in (sx0 + 2 * u, sx1 - 2 * u):
            d.line((lx, seat_y, lx + (lx - (sx0 + sx1) / 2) * 0.25, o[1]), fill=ink, width=max(1, int(2.2 * u)))
        d.rounded_rectangle((sx0 - 1 * u, seat_y - sw / 2, sx1 + 1 * u, seat_y + sw / 2), radius=sw / 2, fill=WHITE, outline=ink,
                            width=max(1, int(2 * u)))
    limb(back_arm)
    hand(back_arm[2], mirror(p["ba"][1]), p["hb"])
    limb(back_leg)
    shoe(back_leg[2])
    limb(front_leg)
    shoe(front_leg[2])
    limb([hip, neck], 1.15)
    if c.get("coat"):
        cw0, cw1 = 7 * u, 11 * u
        coat = [(neck[0] - cw0, neck[1] + 2 * u), (neck[0] + cw0, neck[1] + 2 * u), (hip[0] + cw1, hip[1] + 9 * u), (hip[0] - cw1, hip[1] + 9 * u)]
        d.polygon(coat, fill=c["coat"], outline=INK)
        d.line((neck[0], neck[1] + 2 * u, neck[0], hip[1] + 9 * u), fill=INK, width=max(1, int(1.4 * u)))
        for sgn in (-1, 1):
            d.line((neck[0] + sgn * cw0, neck[1] + 2 * u, neck[0] + sgn * 2 * u, neck[1] + 10 * u), fill=INK, width=max(1, int(1.6 * u)))
        if c.get("belt"):
            by = hip[1] - 2 * u
            d.rectangle((hip[0] - cw1 * 0.86, by - 1.5 * u, hip[0] + cw1 * 0.86, by + 1.5 * u), fill=c["belt"], outline=INK)
    if c.get("emblem"):
        ex, ey2 = (neck[0] * 0.6 + hip[0] * 0.4), (neck[1] * 0.62 + hip[1] * 0.38)
        star = [(ex + math.cos(math.radians(-90 + n * 36)) * (5.5 if n % 2 == 0 else 2.3) * u,
                 ey2 + math.sin(math.radians(-90 + n * 36)) * (5.5 if n % 2 == 0 else 2.3) * u) for n in range(10)]
        d.polygon(star, fill=c["emblem"], outline=INK)
    _extras(d, head, hr, neck, u, facing, {k: v for k, v in c.items() if k in ("tie", "bow")}, dict(p, t=p.get("t", 0.0)))
    robot = style == "robot"
    if robot:
        hw = hr * 0.95
        d.rounded_rectangle((head[0] - hw - ow, head[1] - hw - ow, head[0] + hw + ow, head[1] + hw + ow), radius=5 * u, fill=INK)
        d.rounded_rectangle((head[0] - hw, head[1] - hw, head[0] + hw, head[1] + hw), radius=4 * u, fill=fill)
        fx = head[0] + 3 * u * facing
        blink = 0.15 if (t % 2.6) < 0.12 else 1.0
        for dx in (-5.5, 5.5):
            ex = fx + dx * u
            eh2 = 3.2 * u * blink
            d.rounded_rectangle((ex - 3.2 * u, head[1] - 1.5 * u - eh2, ex + 3.2 * u, head[1] - 1.5 * u + eh2), radius=1.5 * u, fill=(60, 230, 255),
                                outline=INK, width=max(1, int(1.2 * u)))
        happy = p["face"] in ("cheer", "happy", "grin", "smile", "wink")
        for n in range(5):
            gx = fx - 6 * u + n * 3 * u
            h2 = (2.5 + (1.5 if happy and n in (1, 2, 3) else 0)) * u
            d.line((gx, head[1] + 8 * u - h2 / 2, gx, head[1] + 8 * u + h2 / 2), fill=INK, width=max(1, int(1.6 * u)))
        for sgn in (-1, 1):
            d.rounded_rectangle((head[0] + sgn * hw - 2 * u, head[1] - 3 * u, head[0] + sgn * hw + 2 * u, head[1] + 3 * u), radius=1 * u,
                                fill=(150, 156, 168), outline=INK)
    elif style == "mannequin":
        for n in range(8, -1, -1):
            k2 = n / 8
            g = int(150 + 100 * (1 - k2))
            rr = hr * (0.55 + 0.45 * k2)
            cx, cy = head[0] + (1 - k2) * hr * 0.25 * facing, head[1] - (1 - k2) * hr * 0.3
            d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), fill=(g, g, g + 6))
        d.ellipse((head[0] - hr, head[1] - hr, head[0] + hr, head[1] + hr), outline=(150, 150, 160), width=max(1, int(1.6 * u)))
    elif style in ("line", "sketch"):
        d.ellipse((head[0] - hr, head[1] - hr, head[0] + hr, head[1] + hr), fill=WHITE)
        if style == "sketch":
            d.chord((head[0] - hr, head[1] - hr, head[0] + hr, head[1] + hr), 100, 260, fill=(196, 196, 238))
            d.ellipse((head[0] - hr * 0.78 + 3 * u, head[1] - hr * 0.95, head[0] + hr * 1.0, head[1] + hr * 0.95), fill=WHITE)
        for n in range(1 if style == "line" else 2):
            jx, jy = (rng.uniform(-0.8, 0.8) * u, rng.uniform(-0.8, 0.8) * u) if style == "sketch" else (0, 0)
            d.ellipse((head[0] - hr + jx, head[1] - hr + jy, head[0] + hr + jx, head[1] + hr + jy), outline=ink if n == 0 else (90, 90, 96),
                      width=max(1, int((2.4 if style == "line" else 1.9) * u)))
    else:
        d.ellipse((head[0] - hr - ow, head[1] - hr - ow, head[0] + hr + ow, head[1] + hr + ow), fill=INK)
        d.ellipse((head[0] - hr, head[1] - hr, head[0] + hr, head[1] + hr), fill=c.get("head", WHITE))
    if c.get("eyeband"):
        y0, y1 = head[1] - 4.5 * u, head[1] + 6 * u
        band = []
        for n in range(13):
            y = y0 + (y1 - y0) * n / 12
            band.append((head[0] + math.sqrt(max(0.0, hr ** 2 - (y - head[1]) ** 2)) - ow * 0.2, y))
        band += [(2 * head[0] - x, y) for x, y in reversed(band)]
        d.polygon(band, fill=c["eyeband"])
    if c.get("mask"):
        fx, ey = head[0] + 3.5 * u * facing, head[1] + 1.2 * u
        d.rounded_rectangle((fx - 13.5 * u, ey - 7 * u, fx + 13.5 * u, ey + 6 * u), radius=6 * u, fill=c["mask"], outline=INK, width=max(1, int(1.4 * u)))
    if not robot:
        _face(d, head, hr, u, p, facing)
    _hat(d, head, hr, u, facing, c, p.get("t", 0.0))
    _extras(d, head, hr, neck, u, facing, {k: v for k, v in c.items() if k in ("sweat", "marks", "qmark", "hmm")}, dict(p, t=p.get("t", 0.0)))
    limb(front_arm)
    if p.get("pose") == "thinking" and c.get("prop") == "pen":
        mouth = (head[0] + 3.5 * u * facing, head[1] + 9.6 * u)
        hx, hy = front_arm[2]
        tip = (hx + (hx - mouth[0]) * 0.45, hy + (hy - mouth[1]) * 0.45 + 2 * u)
        d.line((mouth, tip), fill=ink, width=max(1, int(3.2 * u)))
        d.line((mouth, tip), fill=(250, 250, 250), width=max(1, int(1.6 * u)))
        d.polygon([tip, (tip[0] + 3.5 * u * facing, tip[1] + 2.2 * u), (tip[0] + 0.5 * u * facing, tip[1] + 2.6 * u)], fill=ink)
    hand(front_arm[2], mirror(p["fa"][1]), p["hf"])
    hx, hy = front_arm[2]
    if p.get("pose") == "thinking" and c.get("prop") == "magnifier":
        lc = (hx + 7 * u * facing, hy - 9 * u)
        lr = 7.5 * u
        d.line(((hx, hy), lc), fill=(92, 60, 30), width=max(1, int(3 * u)))
        d.ellipse((lc[0] - lr, lc[1] - lr, lc[0] + lr, lc[1] + lr), fill=(200, 235, 255, 150), outline=INK, width=max(1, int(2.4 * u)))
        d.arc((lc[0] - lr * 0.6, lc[1] - lr * 0.6, lc[0] + lr * 0.6, lc[1] + lr * 0.6), 200, 260, fill=WHITE, width=max(1, int(1.6 * u)))
    if p.get("pose") == "thinking" and c.get("prop") == "flask":
        top = hy - 3 * u
        body = [(hx - 1.8 * u, top - 4 * u), (hx + 1.8 * u, top - 4 * u), (hx + 1.8 * u, top + 1 * u), (hx + 6.5 * u, top + 9 * u),
                (hx - 6.5 * u, top + 9 * u), (hx - 1.8 * u, top + 1 * u)]
        d.polygon(body, fill=(255, 255, 255, 200), outline=INK)
        d.polygon([(hx - 3.6 * u, top + 4 * u), (hx + 3.6 * u, top + 4 * u), (hx + 6 * u, top + 8.4 * u), (hx - 6 * u, top + 8.4 * u)], fill=(120, 230, 90))
        for n in range(3):
            ph = (t * 1.6 + n / 3) % 1
            by = top - 4 * u - ph * 12 * u
            bx = hx + math.sin(ph * 9 + n) * 2 * u
            br = (1.2 + ph * 1.6) * u
            d.ellipse((bx - br, by - br, bx + br, by + br), outline=(80, 200, 70), width=max(1, int(1.2 * u)))
    if p.get("spin"):
        img = img.rotate(-p["spin"] * facing, resample=Image.BICUBIC, center=(hip[0], hip[1] - 6 * u))
    base_img.alpha_composite(img)
    img = base_img
    return img.resize((W // k, H // k), Image.LANCZOS) if k > 1 else img


def anchor(height: float) -> Tuple[float, float]:
    u = height / 100.0
    return ORIGIN[0] * u, ORIGIN[1] * u


def bubble(text: str, height: float, kind: int, facing: int, max_w: float, k: int = 2, character: str = "classic", side: bool = False) -> Image.Image:
    color = CHARACTERS.get(character, CHARACTERS["classic"])["color"]
    fill, ink = (color, INK if sum(color) > 380 else WHITE) if kind == 1 else (GREEN, WHITE)
    size = height * k
    font = load_font(FONT_FILES["poppins_black"], max(8, int(size * 0.42)))
    tw = font.getbbox(text)[2]
    limit = max_w * k - size * 0.9
    if tw > limit:
        font = load_font(FONT_FILES["poppins_black"], max(8, int(size * 0.42 * limit / tw)))
        tw = font.getbbox(text)[2]
    ow = max(2, int(size * 0.07))
    pad = size * 0.45
    bw, bh = int(tw + pad * 2), int(size)
    tail = size * 0.38
    if side:
        return _side_bubble(text, font, fill, ink, bw, bh, ow, tail * 1.3, facing, k)
    W, H = bw + ow * 2, int(bh + tail + ow * 2)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img, "RGBA")
    box = (ow, ow, ow + bw, ow + bh)
    tx = ow + bw * (0.22 if facing > 0 else 0.78)
    tri = [(tx - tail * 0.55, ow + bh - ow), (tx + tail * 0.55, ow + bh - ow), (tx - tail * 0.6 * facing, ow + bh + tail)]
    d.rounded_rectangle((box[0] - ow, box[1] - ow, box[2] + ow, box[3] + ow), radius=bh * 0.5 + ow, fill=INK)
    d.polygon([(x, y + ow * 0.9) if n == 2 else (x, y) for n, (x, y) in enumerate(tri)], fill=INK)
    d.line(tri[:2], fill=INK, width=ow)
    d.rounded_rectangle(box, radius=bh * 0.5, fill=fill)
    inner = [(tri[0][0] + ow, tri[0][1] - ow), (tri[1][0] - ow, tri[1][1] - ow), (tri[2][0], tri[2][1] - ow * 1.6)]
    d.polygon(inner, fill=fill)
    d.text((ow + bw / 2, ow + bh / 2), text, font=font, fill=ink, anchor="mm")
    return img.resize((W // k, H // k), Image.LANCZOS)


def _side_bubble(text, font, fill, ink, bw, bh, ow, tail, facing, k) -> Image.Image:
    W, H = int(bw + ow * 2 + tail), int(bh + ow * 2 + tail * 0.5)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img, "RGBA")
    x0 = ow if facing > 0 else ow + tail
    box = (x0, ow, x0 + bw, ow + bh)
    ex, cy = (box[2] - bh * 0.25, ow + bh * 0.62) if facing > 0 else (box[0] + bh * 0.25, ow + bh * 0.62)
    tip = (ex + facing * (tail + bh * 0.25), cy + tail * 0.5)
    tri = [(ex, cy - bh * 0.22), (ex, cy + bh * 0.22), tip]
    d.rounded_rectangle((box[0] - ow, box[1] - ow, box[2] + ow, box[3] + ow), radius=bh * 0.5 + ow, fill=INK)
    d.polygon(tri[:2] + [(tip[0] + facing * ow * 0.9, tip[1] + ow * 0.4)], fill=INK)
    d.rounded_rectangle(box, radius=bh * 0.5, fill=fill)
    d.polygon([(ex, tri[0][1] + ow), (ex, tri[1][1] - ow), (tip[0] - facing * ow * 1.6, tip[1] - ow * 0.6)], fill=fill)
    d.text(((box[0] + box[2]) / 2, ow + bh / 2), text, font=font, fill=ink, anchor="mm")
    return img.resize((W // k, H // k), Image.LANCZOS)


def pop(since: float) -> Tuple[float, float]:
    return clamp(since / 0.15), 0.35 + 0.65 * ease_back(since / 0.32)


@lru_cache(maxsize=64)
def preview(character: str, gesture: str, celebration: str, phrase1: str, phrase2: str, still: bool = False, think_pose: str = "thinking") -> bytes:
    st = pick(normalize({"enabled": True, "character": character, "gesture": gesture, "celebration": celebration,
                         "phrase1": phrase1, "phrase2": phrase2, "think_pose": think_pose}), 0)
    b = beats({"countdown": (0.0, 1.8), "reveal": (1.8, 5.6)}, st)
    W, H, size = 320, 240, 150.0
    feet = (92.0, 222.0)
    ax, ay = anchor(size)
    fps = 12
    times = [b["gesture"] + 0.5] if still else [n / fps for n in range(int(b["end"] * fps) + fps // 2)]
    frames = []
    for t in times:
        img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        state = state_at(min(t, b["end"] - 0.01), b, st)
        if state is not None:
            fig = draw(params_at(state, 25.0, st["character"]), size, 1)
            img.alpha_composite(fig, (int(feet[0] - ax), int(feet[1] - ay)))
        hit = bubble_at(t, b)
        if hit:
            kind, since = hit
            bub = bubble(st["phrase1"] if kind == 1 else praise(st, 0), 40, kind, 1, W - 150, character=st["character"])
            a, sc = (1.0, 1.0) if still else pop(since)
            bw, bh = max(1, int(bub.width * sc)), max(1, int(bub.height * sc))
            bub = bub.resize((bw, bh), Image.LANCZOS)
            if a < 1:
                bub.putalpha(bub.getchannel("A").point(lambda v: int(v * a)))
            img.alpha_composite(bub, (int(min(W - bw, 150 - bw * 0.15)), int(max(0, 34 - bh / 2))))
        frames.append(img)
    buf = io.BytesIO()
    if still:
        frames[0].save(buf, format="WEBP", quality=90)
    else:
        frames[0].save(buf, format="WEBP", save_all=True, append_images=frames[1:], duration=int(1000 / fps), loop=0, quality=80)
    return buf.getvalue()


def explain_place(mode: str, side: str, panel: Tuple[float, float, float, float], H: float, beside: bool, col: float = 0.0) -> Dict[str, Any]:
    x0, y0, x1, y1 = panel
    if mode == "hold":
        return {"x": (x0 + x1) / 2, "feet": y1 + 1.0 * H, "facing": 1, "aim": 30.0, "spot": "hold", "tail": 1, "side": False}
    facing = 1 if side == "left" else -1
    if beside:
        half = max(H, col) / 2
        x, feet = (x0 - half if facing > 0 else x1 + half), y1
        a = aim((x, feet), ((x0 + x1) / 2, (y0 + y1) / 2), H / 100, facing)
    else:
        x, feet = (x0 + 0.45 * H if facing > 0 else x1 - 0.45 * H), y1 + 1.08 * H
        a = -38.0 if mode == "teacher" else -20.0
    return {"x": x, "feet": feet, "facing": facing, "aim": a, "spot": "above" if beside else "side", "tail": facing, "side": beside}


def explain_figure(mode: str, character: str, since: float, place: Dict[str, Any], H: float, enter: float = 1.0) -> Image.Image:
    state = {"pose": EXPLAIN_MODES[mode]["pose"], "since": since, "prev": None, "prev_since": 0.0, "blend": 1.0,
             "enter": enter, "walk": since}
    params = params_at(state, place["aim"], character)
    if mode == "teacher":
        params["reach"] = 40.0
    return draw(params, H, place["facing"])


def bubble_spot(place: Dict[str, Any], x: float, H: float, size: Tuple[int, int]) -> Tuple[float, float]:
    bw, bh = size
    if place["spot"] == "hold":
        return x + 0.42 * H + bw / 2, place["feet"] - 0.82 * H
    if place["spot"] == "side":
        return x + place["facing"] * (0.42 * H + bw / 2), place["feet"] - 0.8 * H
    return x, place["feet"] - 1.02 * H - bh / 2


@lru_cache(maxsize=128)
def explain_preview(character: str, mode: str, side: str, text: str) -> bytes:
    W, Hc, H = 320, 240, 118.0
    img = Image.new("RGBA", (W, Hc), (0, 0, 0, 0))
    if mode in EXPLAIN_MODES:
        hold = mode == "hold"
        pw, ph = (210, 92) if hold else (176, 104)
        if hold:
            px0, py0 = (W - pw) / 2, 16
        else:
            px0 = (W - pw - H) / 2 + (H if side == "left" else 0)
            py0 = 96
        panel = (px0, py0, px0 + pw, py0 + ph)
        place = explain_place(mode, side, panel, H, not hold)
        fig = explain_figure(mode, character, 0.9, place, H)
        ax, ay = anchor(H)
        spot = (int(place["x"] - ax), int(place["feet"] - ay))
        if hold:
            img.alpha_composite(fig, spot)
        d = ImageDraw.Draw(img, "RGBA")
        d.rounded_rectangle(panel, radius=12, fill=(255, 255, 255, 245), outline=(37, 99, 235), width=3)
        d.text((px0 + pw / 2, py0 + 10), "WHY?", font=load_font(FONT_FILES["poppins_black"], 15), fill=(37, 99, 235), anchor="mt")
        for n, frac in enumerate((0.78, 0.66, 0.5)):
            ly = py0 + 38 + n * 16
            d.rounded_rectangle((px0 + pw * (1 - frac) / 2, ly, px0 + pw * (1 + frac) / 2, ly + 8), radius=4, fill=(148, 163, 184))
        if not hold:
            img.alpha_composite(fig, spot)
        if text != "none":
            bub = bubble(text, 30, 1, place["tail"], 170, character=character, side=place["side"])
            bx, by = bubble_spot(place, place["x"], H, bub.size)
            bx = min(W - bub.width / 2, max(bub.width / 2, bx))
            by = max(bub.height / 2, by)
            img.alpha_composite(bub, (int(bx - bub.width / 2), int(by - bub.height / 2)))
    buf = io.BytesIO()
    img.save(buf, format="WEBP", quality=90)
    return buf.getvalue()
