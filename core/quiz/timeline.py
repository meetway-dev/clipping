import copy
import math
import re
from typing import Any, Dict, List, Optional

from . import explain_style, stickman
from .hooks import hook_mode

FORMATS = {"9:16": (9, 16), "16:9": (16, 9), "1:1": (1, 1)}
RESOLUTIONS = (720, 1080, 1440, 2160)
FPS_CHOICES = (24, 25, 30, 60)
TIMER_POSITIONS = ("middle", "top", "bottom")
LIST_REVEALS = ("flip", "pop", "drop", "fade", "type", "instant")
LIST_REVEAL_SPEEDS = {"fast": 0.5, "normal": 0.8, "slow": 1.2}
ENCODERS = ("auto", "cpu")
THUMBNAIL_STYLES = ("viral_yellow", "dark_cinematic", "yellow_black", "red_alert", "premium", "blue_burst", "money_green", "comic_pop", "notebook",
                    "neon_night", "sunset_pop", "ice_blue", "fire_orange", "purple_hype", "brain_pink", "mint_fresh", "gold_luxury",
                    "split_duel", "retro_arcade", "chalkboard", "clean_white", "black_red", "electric_lime", "ocean_teal", "candy_pop", "cyber_cyan")
THUMBNAIL_LAYOUTS = ("classic", "frame", "big_question", "score", "versus", "levels", "percent", "list", "circled", "timer",
                     "headline", "count", "true_false", "reveal", "iq")
THUMBNAIL_EFFECTS = ("shadow", "3d", "glow", "flat")
THUMBNAIL_FONTS = ("", "anton", "bangers", "luckiest", "lilita", "poppins_black", "archivo")
THUMBNAIL_OUTLINES = ("thin", "bold", "heavy")
THUMBNAIL_COLORS = ("headline_color", "accent_color", "subline_color", "badge_color")

DEFAULT_SETTINGS: Dict[str, Any] = {
    "format": "9:16",
    "split": "single",
    "split_intro": False,
    "split_outro": False,
    "hook": True,
    "hook_text": "",
    "hook_sub": "",
    "series_size": 10,
    "shorts_size": 1,
    "resolution": 1080,
    "fps": 30,
    "template": "notebook",
    "countdown_style": "template",
    "reveal_style": "glow",
    "transition_style": "slide",
    "dim_incorrect": True,
    "show_explanation": True,
    "timer_position": "middle",
    "list_reveal": "flip",
    "list_reveal_speed": "fast",
    "list_dashes": True,
    "safe_area": True,
    "blur_explanation": True,
    "explanation_style": {},
    "encoder": "auto",
    "timing": {
        "intro": 3.0,
        "entrance": 1.0,
        "read": 2.0,
        "countdown": 8.0,
        "reveal": 3.0,
        "explanation": 4.0,
        "transition": 0.7,
        "outro": 5.0,
    },
    "voice": {
        "enabled": True,
        "voice": "",
        "rate": 1.0,
        "volume": 1.0,
        "read_question": True,
        "read_answer": True,
        "read_explanation": True,
        "spell_masked": False,
        "engage": True,
        "captions": True,
    },
    "audio": {
        "music": "none",
        "music_volume": 0.18,
        "sfx": True,
        "tick": True,
        "sfx_volume": 0.6,
    },
    "thumbnail": {
        "enabled": True,
        "headline": "",
        "subline": "",
        "badge": "",
        "style": "viral_yellow",
        "layout": "classic",
        "headline_color": "",
        "accent_color": "",
        "subline_color": "",
        "badge_color": "",
        "font": "",
        "text_size": 1.0,
        "outline": "bold",
        "effect": "shadow",
        "uppercase": True,
    },
    "ai_visuals": {
        "background": False,
        "background_prompt": "",
        "questions": True,
        "thumbnail": True,
        "generated": {},
    },
    "stickman": dict(stickman.DEFAULTS),
    "background_image": "",
    "thumbnail_image": "",
    "logo": "",
    "channel_name": "QuizVerse",
    "intro_title": "",
    "intro_subtitle": "Can you answer them all?",
    "outro_title": "HOW MANY DID YOU GET RIGHT?",
    "outro_subtitle": "Comment your score below!",
    "outro_cta": "SUBSCRIBE FOR MORE QUIZZES",
}

SPLIT_COPY = {
    "intro_subtitle": ("Can you answer them all?", "Can you get this one right?"),
    "outro_title": ("HOW MANY DID YOU GET RIGHT?", "DID YOU GET IT RIGHT?"),
    "outro_subtitle": ("Comment your score below!", "Comment your answer below!"),
}

TIMING_LIMITS = {
    "intro": (0.0, 15.0),
    "entrance": (0.3, 3.0),
    "read": (0.0, 15.0),
    "countdown": (3.0, 30.0),
    "reveal": (1.0, 10.0),
    "explanation": (2.0, 15.0),
    "transition": (0.3, 2.0),
    "outro": (0.0, 20.0),
}


def _num(value: Any, default: float, lo: float, hi: float) -> float:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return default
    if math.isnan(v):
        return default
    return max(lo, min(hi, v))


def normalize_settings(raw: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    raw = raw if isinstance(raw, dict) else {}
    s = copy.deepcopy(DEFAULT_SETTINGS)
    for key, value in raw.items():
        if key in s and not isinstance(s[key], dict):
            s[key] = value
    for group in ("timing", "voice", "audio", "thumbnail", "ai_visuals"):
        if isinstance(raw.get(group), dict):
            s[group].update({k: v for k, v in raw[group].items() if k in s[group]})
    for flag in ("background", "questions", "thumbnail"):
        s["ai_visuals"][flag] = bool(s["ai_visuals"][flag])
    s["stickman"] = stickman.normalize(raw.get("stickman"))
    s["explanation_style"] = explain_style.normalize(raw.get("explanation_style"))
    s["ai_visuals"]["background_prompt"] = re.sub(r"\s+", " ", str(s["ai_visuals"]["background_prompt"] or "")).strip()[:600]
    gen = s["ai_visuals"]["generated"]
    s["ai_visuals"]["generated"] = {k: str(gen[k] or "")[:300] for k in ("background_image", "thumbnail_image")
                                    if isinstance(gen, dict) and k in gen}
    if s["format"] not in FORMATS:
        s["format"] = "9:16"
    if s["split"] not in ("multiple", "series") or (s["split"] == "multiple" and s["format"] != "9:16"):
        s["split"] = "single"
    s["series_size"] = int(round(_num(s["series_size"], 10, 2, 100)))
    s["shorts_size"] = int(round(_num(s["shorts_size"], 1, 1, 10)))
    s["resolution"] = int(s["resolution"]) if str(s["resolution"]).isdigit() and int(s["resolution"]) in RESOLUTIONS else 1080
    s["fps"] = int(s["fps"]) if str(s["fps"]).isdigit() and int(s["fps"]) in FPS_CHOICES else 30
    for k, (lo, hi) in TIMING_LIMITS.items():
        s["timing"][k] = round(_num(s["timing"][k], DEFAULT_SETTINGS["timing"][k], lo, hi), 3)
    for flag in ("spell_masked", "engage", "captions"):
        s["voice"][flag] = bool(s["voice"][flag])
    s["voice"]["rate"] = _num(s["voice"]["rate"], 1.0, 0.5, 2.0)
    s["voice"]["volume"] = _num(s["voice"]["volume"], 1.0, 0.0, 1.0)
    s["audio"]["music_volume"] = _num(s["audio"]["music_volume"], 0.18, 0.0, 1.0)
    s["audio"]["sfx_volume"] = _num(s["audio"]["sfx_volume"], 0.6, 0.0, 1.0)
    for flag in ("dim_incorrect", "show_explanation", "safe_area", "blur_explanation", "split_intro", "split_outro", "hook", "list_dashes"):
        s[flag] = bool(s[flag])
    if s["encoder"] not in ENCODERS:
        s["encoder"] = "auto"
    if s["timer_position"] not in TIMER_POSITIONS:
        s["timer_position"] = "middle"
    if s["list_reveal"] not in LIST_REVEALS:
        s["list_reveal"] = "flip"
    if s["list_reveal_speed"] not in LIST_REVEAL_SPEEDS:
        s["list_reveal_speed"] = "fast"
    s["thumbnail"]["enabled"] = bool(s["thumbnail"]["enabled"])
    for k in ("headline", "subline", "badge"):
        s["thumbnail"][k] = str(s["thumbnail"][k] or "")[:80]
    if s["thumbnail"]["style"] not in THUMBNAIL_STYLES:
        s["thumbnail"]["style"] = "viral_yellow"
    if s["thumbnail"]["layout"] not in THUMBNAIL_LAYOUTS:
        s["thumbnail"]["layout"] = "classic"
    for k in THUMBNAIL_COLORS:
        hc = str(s["thumbnail"][k] or "").strip()
        s["thumbnail"][k] = hc.upper() if re.fullmatch(r"#[0-9A-Fa-f]{6}", hc) else ""
    if s["thumbnail"]["font"] not in THUMBNAIL_FONTS:
        s["thumbnail"]["font"] = ""
    if s["thumbnail"]["outline"] not in THUMBNAIL_OUTLINES:
        s["thumbnail"]["outline"] = "bold"
    if s["thumbnail"]["effect"] not in THUMBNAIL_EFFECTS:
        s["thumbnail"]["effect"] = "shadow"
    s["thumbnail"]["text_size"] = round(_num(s["thumbnail"]["text_size"], 1.0, 0.85, 1.25), 2)
    s["thumbnail"]["uppercase"] = bool(s["thumbnail"]["uppercase"])
    for text_key in ("hook_text", "hook_sub"):
        s[text_key] = re.sub(r"\s+", " ", str(s[text_key] or "")).strip()[:80]
    for text_key in ("intro_title", "intro_subtitle", "outro_title", "outro_subtitle", "outro_cta", "background_image", "thumbnail_image", "logo", "template", "channel_name"):
        s[text_key] = str(s[text_key] or "")[:300]
    one = s["split"] == "multiple" and s["shorts_size"] == 1
    for key, pair in SPLIT_COPY.items():
        if s[key] == pair[not one]:
            s[key] = pair[one]
    return s


def frame_size(settings: Dict[str, Any]) -> tuple:
    rw, rh = FORMATS[settings["format"]]
    short = settings["resolution"]
    if rw <= rh:
        w, h = short, round(short * rh / rw)
    else:
        w, h = round(short * rw / rh), short
    return w - w % 2, h - h % 2


def list_reveal_time(settings: Dict[str, Any]) -> float:
    return 0.0 if settings.get("list_reveal") == "instant" else LIST_REVEAL_SPEEDS.get(settings.get("list_reveal_speed"), 0.5)


def build_timeline(quiz: Dict[str, Any], settings: Dict[str, Any], narration: Optional[Dict[str, float]] = None) -> Dict[str, Any]:
    narration = narration or {}
    tm = settings["timing"]
    st = stickman.normalize(settings.get("stickman"))
    segments: List[Dict[str, Any]] = []
    t = 0.0
    if hook_mode(quiz, settings) == "long":
        t = round(max(3.2, narration.get("hook", 0) + 0.6), 4)
        segments.append({"kind": "hook", "start": 0.0, "end": t})
    if tm["intro"] > 0:
        intro = max(tm["intro"], narration.get("intro", 0) + 0.4)
        segments.append({"kind": "intro", "start": t, "end": round(t + intro, 4)})
        t = round(t + intro, 4)
    questions = quiz.get("questions") or []
    board = str(settings.get("template") or "").startswith("wl_")
    for i, q in enumerate(questions):
        start = t
        entrance = tm["entrance"]
        read = max(tm["read"], narration.get(f"q{i}", 0) + 0.3 - entrance)
        countdown = tm["countdown"]
        mascot = st["enabled"] and not board and not q.get("grid") and bool(q.get("options") or q.get("type") == "open")
        reveal = max(tm["reveal"], narration.get(f"a{i}", 0) + 0.4, st["duration"] if mascot else 0.0)
        if board:
            reveal = max(narration.get(f"a{i}", 0) + 0.4, list_reveal_time(settings) + tm["reveal"])
        has_expl = bool(not board and settings["show_explanation"] and (q.get("explanation") or "").strip())
        explanation = max(tm["explanation"], narration.get(f"e{i}", 0) + 0.4) if has_expl else 0.0
        transition = tm["transition"]
        phases = {}
        for name, dur in (("entrance", entrance), ("read", read), ("countdown", countdown), ("reveal", reveal), ("explanation", explanation), ("transition", transition)):
            phases[name] = [round(t, 4), round(t + dur, 4)] if dur > 0 else None
            t += dur
        segments.append({"kind": "question", "index": i, "start": round(start, 4), "end": round(t, 4), "phases": phases})
        if st["enabled"]:
            segments[-1]["stickman"] = mascot
    if tm["outro"] > 0:
        outro = max(tm["outro"], narration.get("outro", 0) + 0.8)
        segments.append({"kind": "outro", "start": round(t, 4), "end": round(t + outro, 4)})
        t += outro
    fps = settings["fps"]
    return {"duration": round(t, 4), "fps": fps, "frames": int(math.ceil(t * fps - 1e-9)), "segments": segments}


def segment_at(timeline: Dict[str, Any], t: float) -> Optional[Dict[str, Any]]:
    segs = timeline["segments"]
    for seg in segs:
        if seg["start"] <= t < seg["end"]:
            return seg
    return segs[-1] if segs else None


def countdown_value(seg: Dict[str, Any], t: float) -> Optional[int]:
    span = seg["phases"]["countdown"]
    if not span or not (span[0] <= t < span[1]):
        return None
    return int(math.ceil(span[1] - t - 1e-9))


def countdown_fraction(seg: Dict[str, Any], t: float) -> float:
    span = seg["phases"]["countdown"]
    if t < span[0]:
        return 1.0
    if t >= span[1]:
        return 0.0
    return 1.0 - (t - span[0]) / (span[1] - span[0])
