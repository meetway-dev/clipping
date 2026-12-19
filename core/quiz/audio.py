import math
import re
import subprocess
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from core.config import FFMPEG_PATH
from core.quiz import stickman
from core.quiz.oddone import grid_answer
from core.quiz.wordguess import spoken
from core.quiz.mathquiz import spoken as math_spoken
from core.quiz.hooks import fill_count, hook_mode, hook_sub, hook_text, teaser_index

SR = 32000


def _env(n: int, attack: float, decay: float) -> np.ndarray:
    t = np.arange(n) / SR
    return np.minimum(1.0, t / max(attack, 1e-4)) * np.exp(-t / decay)


def _tone(freq: float, dur: float, decay: float, harmonics=(1.0, 0.3)) -> np.ndarray:
    n = int(SR * dur)
    t = np.arange(n) / SR
    sig = sum(a * np.sin(2 * np.pi * freq * (i + 1) * t) for i, a in enumerate(harmonics))
    return (sig * _env(n, 0.004, decay)).astype(np.float32)


def sfx_bank() -> Dict[str, np.ndarray]:
    rnd = np.random.default_rng(7)
    reveal = np.zeros(int(SR * 0.9), dtype=np.float32)
    for k, f in enumerate((523.25, 659.25, 783.99, 1046.5)):
        note = _tone(f, 0.6, 0.25, (1.0, 0.35, 0.1))
        start = int(SR * 0.07 * k)
        reveal[start:start + len(note)] += note * 0.5
    n = int(SR * 0.4)
    noise = rnd.standard_normal(n).astype(np.float32)
    smooth = np.convolve(noise, np.ones(24) / 24, mode="same")
    whoosh = (smooth * np.sin(np.linspace(0, np.pi, n)) ** 2 * 2.2).astype(np.float32)
    intro = sum(_tone(f, 1.6, 0.7, (1.0, 0.2)) for f in (261.63, 329.63, 392.0)) * 0.3
    n = int(SR * 0.16)
    t = np.arange(n) / SR
    pop = (np.sin(2 * np.pi * (380 * t + 2600 * t * t)) * _env(n, 0.002, 0.045)).astype(np.float32) * 0.8
    return {
        "tick": _tone(1300, 0.06, 0.012, (1.0, 0.2)) * 0.6,
        "tick_urgent": _tone(1900, 0.09, 0.02, (1.0, 0.4)) * 0.8,
        "reveal": reveal,
        "whoosh": whoosh,
        "intro": intro.astype(np.float32),
        "pop": pop,
    }


def decode(path: Path, pitch: float = 1.0) -> np.ndarray:
    shift = ["-af", f"aresample={SR},asetrate={round(SR * pitch)},aresample={SR},atempo={1 / pitch:.5f}"] if abs(pitch - 1) > 1e-3 else []
    proc = subprocess.run(
        [FFMPEG_PATH, "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(SR), *shift, "-f", "f32le", "-"],
        capture_output=True, timeout=300, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Could not decode audio {Path(path).name}")
    return np.frombuffer(proc.stdout, dtype=np.float32).copy()


def wav_duration(path: Path) -> float:
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / float(w.getframerate())


PHRASES = {
    "en": ("Question {n}.", ("The answer is {id}. {text}.", "It's {id}! {text}.", "Correct answer: {id}. {text}.",
                             "Did you get it? It's {id}. {text}.", "And the answer is... {id}. {text}.",
                             "Time's up! It's {id}... {text}!", "Okay, did you say {id}? Yes! {text}.")),
    "es": ("Pregunta {n}.", ("La respuesta es {id}. {text}.", "¡Es la {id}! {text}.", "Respuesta correcta: {id}. {text}.",
                             "¿Acertaste? Es la {id}. {text}.")),
    "fr": ("Question {n}.", ("La réponse est {id}. {text}.", "C'est la {id} ! {text}.", "Bonne réponse : {id}. {text}.",
                             "Vous avez trouvé ? C'est la {id}. {text}.")),
    "it": ("Domanda {n}.", ("La risposta è {id}. {text}.", "È la {id}! {text}.", "Risposta corretta: {id}. {text}.",
                            "Indovinato? È la {id}. {text}.")),
    "pt": ("Pergunta {n}.", ("A resposta é {id}. {text}.", "É a {id}! {text}.", "Resposta certa: {id}. {text}.",
                             "Acertou? É a {id}. {text}.")),
    "hi": ("प्रश्न {n}.", ("सही जवाब है {id}. {text}.", "जवाब है {id}! {text}.", "सही उत्तर: {id}. {text}.")),
}


OPEN_REVEAL = {"en": "The answer is: {text}.", "es": "La respuesta es: {text}.", "fr": "La réponse est : {text}.",
               "it": "La risposta è: {text}.", "pt": "A resposta é: {text}.", "hi": "सही जवाब है: {text}."}


SPOKEN = {
    "en": {"of": "{a} out of {b}", "pct": " percent", "and": " and ", "num": "number ", "deg": " degrees", "money": "{n} dollars"},
    "es": {"of": "{a} de {b}", "pct": " por ciento", "and": " y ", "num": "número ", "deg": " grados", "money": "{n} dólares"},
    "fr": {"of": "{a} sur {b}", "pct": " pour cent", "and": " et ", "num": "numéro ", "deg": " degrés", "money": "{n} dollars"},
    "it": {"of": "{a} su {b}", "pct": " per cento", "and": " e ", "num": "numero ", "deg": " gradi", "money": "{n} dollari"},
    "pt": {"of": "{a} de {b}", "pct": " por cento", "and": " e ", "num": "número ", "deg": " graus", "money": "{n} dólares"},
    "hi": {"of": "{b} में से {a}", "pct": " प्रतिशत", "and": " और ", "num": "नंबर ", "deg": " डिग्री", "money": "{n} डॉलर"},
}
EN_FRACTIONS = {(1, 2): "one half", (1, 3): "one third", (2, 3): "two thirds", (1, 4): "one quarter", (3, 4): "three quarters"}
EN_WORDS = ((r"\bvs\.?(?=\s)", "versus"), (r"\be\.g\.", "for example"), (r"\bi\.e\.", "that is"), (r"\betc\.", "et cetera"),
            (r"\bapprox\.", "about"), (r"\bno\.\s*(?=\d)", "number "))
EMOJI_RE = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D\u2B50\u2B06\u2B07\u2934\u2935\u25B6\u23E9-\u23FA]")


def _ratio(m: "re.Match", lang: str) -> str:
    a, b = int(m.group(1)), int(m.group(2))
    if lang == "en" and (a, b) in EN_FRACTIONS:
        return EN_FRACTIONS[(a, b)]
    return SPOKEN[lang]["of"].format(a=a, b=b)


def _calm(sentence: str) -> str:
    letters = [c for c in sentence if c.isalpha()]
    if len(sentence.split()) < 2 or not letters or sum(c.isupper() for c in letters) / len(letters) < 0.7:
        return sentence
    low = sentence.lower()
    i = next((k for k, c in enumerate(low) if c.isalpha()), 0)
    return re.sub(r"\bi\b", "I", low[:i] + low[i:i + 1].upper() + low[i + 1:])


def humanize(text: str, lang: str = "en") -> str:
    w = SPOKEN.get(lang, SPOKEN["en"])
    lang = lang if lang in SPOKEN else "en"
    t = "".join(_calm(part) for part in re.split(r"(?<=[.!?])(\s+)", EMOJI_RE.sub("", str(text or ""))))
    t = re.sub(r"(?<![\d/])(\d+)\s*/\s*(\d+)(?![\d/])", lambda m: _ratio(m, lang), t)
    t = re.sub(r"(\d)\s*%", lambda m: m.group(1) + w["pct"], t)
    t = re.sub(r"\$\s?(\d[\d,]*(?:\.\d+)?)", lambda m: w["money"].format(n=m.group(1)), t)
    t = re.sub(r"\s*°\s*([CF])\b", lambda m: w["deg"] + (" Celsius" if m.group(1) == "C" else " Fahrenheit"), t)
    t = t.replace("°", w["deg"])
    t = re.sub(r"#\s?(?=\d)", w["num"], t)
    t = re.sub(r"\s*&\s*", w["and"], t)
    if lang == "en":
        for pat, rep in EN_WORDS:
            t = re.sub(pat, rep, t, flags=re.IGNORECASE)
    return re.sub(r"\s+([,.!?])", r"\1", re.sub(r"\s{2,}", " ", t)).strip()


def _sentences(*parts: Any) -> str:
    out = [str(p).strip() for p in parts if str(p or "").strip()]
    return " ".join(p if p[-1] in ".!?" else f"{p}." for p in out)


ORDINALS = ("First", "Second", "Third", "Fourth", "Fifth", "Sixth", "Seventh", "Eighth", "Ninth", "Tenth",
            "Eleventh", "Twelfth", "Thirteenth", "Fourteenth", "Fifteenth", "Sixteenth", "Seventeenth", "Eighteenth", "Nineteenth", "Twentieth")
VOICE_PITCH = {"hook": 1.045, "a": 1.03, "outro": 1.02, "q": 0.99}


def _is_puzzle(q: Dict[str, Any]) -> bool:
    return q.get("type") == "open" and "_" in str(q.get("question") or "")


def _cue(i: int, n: int, en: bool, ask: str, puzzle: bool, engage: bool) -> str:
    last = en and n > 1 and i == n - 1
    if puzzle and en:
        base = "Last one." if last else f"{ORDINALS[i]} one." if i < len(ORDINALS) else f"Number {i + 1}."
    else:
        base = ask.format(n=i + 1)
    return f"And are you ready for the very last one? {base}" if last and engage and n >= 4 else base


def narration_language(voice: str) -> str:
    vid = str(voice or "")
    if not vid.startswith("kokoro:"):
        return "en"
    return {"e": "es", "f": "fr", "i": "it", "p": "pt", "h": "hi"}.get(vid[7:8], "en")


def narration_lines(quiz: Dict[str, Any], settings: Dict[str, Any]) -> Dict[str, str]:
    v = settings["voice"]
    lines: Dict[str, str] = {}
    if not v["enabled"]:
        return lines
    ask, reveals = PHRASES[narration_language(v["voice"])]
    en = narration_language(v["voice"]) == "en"
    qs = quiz.get("questions") or []
    n, engage = len(qs), bool(v.get("engage", True))
    solo = settings["split"] == "multiple" and settings.get("shorts_size", 1) == 1
    if settings["timing"]["intro"] > 0:
        lines["intro"] = _sentences(settings["intro_title"] or quiz.get("title"), settings["intro_subtitle"])
    for i, q in enumerate(qs):
        puzzle = _is_puzzle(q)
        if v["read_question"]:
            said = "" if puzzle and not v.get("spell_masked") else (math_spoken if q.get("kind") == "math" else spoken)(q.get("question", ""))
            lines[f"q{i}"] = f"{'' if solo else _cue(i, n, en, ask, puzzle, engage)} {said}".strip()
        ans = next((o for o in q.get("options") or [] if o["id"] == q.get("correctAnswer")), None)
        if v["read_answer"] and ans:
            lines[f"a{i}"] = reveals[i % len(reveals)].format(id=ans["id"], text=ans["text"])
        elif v["read_answer"] and puzzle and (q.get("answer") or "").strip():
            lines[f"a{i}"] = f"{q['answer'].strip().rstrip('.').title()}!"
        elif v["read_answer"] and q.get("type") == "open" and (q.get("answer") or "").strip():
            lines[f"a{i}"] = OPEN_REVEAL[narration_language(v["voice"])].format(text=q["answer"].strip().rstrip("."))
        elif v["read_answer"] and q.get("grid"):
            odd = "odd shade" if str(q["grid"]["odd"]).startswith("#") else q["grid"]["odd"]
            lines[f"a{i}"] = f"There it is! The {odd}, at {grid_answer(q['grid'])}."
        if en and engage and n >= 6 and i == 2 and f"a{i}" in lines:
            lines[f"a{i}"] += " Like the video if you got the first three right!"
        if v["read_explanation"] and settings["show_explanation"] and (q.get("explanation") or "").strip():
            lines[f"e{i}"] = q["explanation"]
    hook, mode = hook_text(quiz, settings), hook_mode(quiz, settings)
    if hook and (narration_language(v["voice"]) == "en" or settings.get("hook_text")):
        said = fill_count(settings.get("hook_text") or "", quiz, settings) or hook.capitalize()
        if mode == "long":
            lines["hook"] = _sentences(said, hook_sub(quiz, settings))
        else:
            tease = f" Number {teaser_index(quiz) + 1} is the real test." if en and engage and n >= 4 else ""
            lines["q0"] = f"{_sentences(said)}{tease} {lines.get('q0', '')}".strip()
    if settings["timing"]["outro"] > 0:
        lines["outro"] = _sentences(settings["outro_title"], settings["outro_subtitle"], settings["outro_cta"])
    lang = narration_language(v["voice"])
    return {k: h for k, h in ((k, humanize(t, lang)) for k, t in lines.items()) if h}


def audio_events(timeline: Dict[str, Any], settings: Dict[str, Any], narration: Dict[str, Path]) -> List[Tuple[float, str, float]]:
    a = settings["audio"]
    sfx_gain = a["sfx_volume"] if a["sfx"] else 0.0
    events: List[Tuple[float, str, float]] = []
    for seg in timeline["segments"]:
        if seg["kind"] == "hook":
            events.append((seg["start"], "sfx:whoosh", sfx_gain))
            if "hook" in narration:
                events.append((seg["start"] + 0.2, "voice:hook", 1.0))
        elif seg["kind"] == "intro":
            events.append((seg["start"], "sfx:intro", sfx_gain))
            if "intro" in narration:
                events.append((seg["start"] + 0.3, "voice:intro", 1.0))
        elif seg["kind"] == "outro":
            events.append((seg["start"], "sfx:reveal", sfx_gain * 0.7))
            if "outro" in narration:
                events.append((seg["start"] + 0.3, "voice:outro", 1.0))
        else:
            i = seg["index"]
            P = seg["phases"]
            events.append((seg["start"], "sfx:whoosh", sfx_gain * 0.6))
            if f"q{i}" in narration:
                events.append((seg["start"] + 0.15, f"voice:q{i}", 1.0))
            cs, ce = P["countdown"]
            if a["tick"]:
                n = int(math.ceil(ce - cs - 1e-9))
                for remaining in range(n, 0, -1):
                    at = cs if remaining == n else round(ce - remaining, 4)
                    events.append((at, "sfx:tick_urgent" if remaining <= 3 else "sfx:tick", sfx_gain))
            events.append((P["reveal"][0], "sfx:reveal", sfx_gain))
            st = settings.get("stickman") or {}
            if seg.get("stickman") and st.get("sfx"):
                b = stickman.beats(P, stickman.normalize(st), settings.get("countdown_style", "template"))
                events.append((b["enter"], "sfx:whoosh", sfx_gain * 0.35))
                events.append((b["bubble1"], "sfx:pop", sfx_gain * 0.9))
                events.append((b["bubble2"], "sfx:pop", sfx_gain * 0.9))
            if f"a{i}" in narration:
                events.append((P["reveal"][0] + 0.25, f"voice:a{i}", 1.0))
            if P["explanation"] and f"e{i}" in narration:
                events.append((P["explanation"][0] + 0.2, f"voice:e{i}", 1.0))
    return [e for e in events if e[2] > 0]


def mix(timeline: Dict[str, Any], settings: Dict[str, Any], narration: Dict[str, Path], out_wav: Path,
        music_path: Optional[Path] = None) -> Dict[str, Any]:
    total = int(np.ceil(timeline["duration"] * SR)) + 1
    track = np.zeros(total, dtype=np.float32)
    voice_mask = np.zeros(total, dtype=np.float32)
    bank = sfx_bank()
    voice_cache: Dict[str, np.ndarray] = {}
    vol = settings["voice"]["volume"]
    for start, name, gain in audio_events(timeline, settings, narration):
        kind, key = name.split(":", 1)
        if kind == "voice":
            if key not in voice_cache:
                voice_cache[key] = decode(narration[key], VOICE_PITCH.get(re.sub(r"\d+", "", key), 1.0))
            clip = voice_cache[key] * vol
        else:
            clip = bank[key] * gain
        s0 = int(round(start * SR))
        if s0 >= total:
            continue
        clip = clip[: total - s0]
        track[s0:s0 + len(clip)] += clip
        if kind == "voice":
            voice_mask[s0:s0 + len(clip)] = 1.0
    if music_path is not None and settings["audio"]["music_volume"] > 0:
        music = decode(music_path)
        if len(music):
            reps = int(np.ceil(total / len(music)))
            music = np.tile(music, reps)[:total] * settings["audio"]["music_volume"]
            duck = np.convolve(voice_mask, np.ones(int(SR * 0.25)) / int(SR * 0.25), mode="same")
            music *= 1 - 0.6 * np.clip(duck, 0, 1)
            fade_in = min(total, SR)
            music[:fade_in] *= np.linspace(0, 1, fade_in)
            fade_out = min(total, SR * 2)
            music[-fade_out:] *= np.linspace(1, 0, fade_out)
            track += music
    peak = float(np.max(np.abs(track))) if total else 0.0
    if peak > 0.98:
        track *= 0.98 / peak
    pcm = (np.clip(track, -1, 1) * 32767).astype(np.int16)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    return {"samples": total, "peak": peak}
