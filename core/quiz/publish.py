import re
from typing import Any, Dict, List

MIN_CHAPTER = 10.0
STOPWORDS = {"the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "with", "quiz", "challenge", "test", "trivia", "your", "you", "can"}


def stamp(t: float) -> str:
    t = int(t)
    h, m, s = t // 3600, t % 3600 // 60, t % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def chapters(timeline: Dict[str, Any]) -> List[Dict[str, Any]]:
    segs = timeline["segments"]
    kept: List[Dict[str, Any]] = []
    carry = None
    for i, seg in enumerate(segs):
        start = seg["start"] if carry is None else carry
        short = seg["end"] - start < MIN_CHAPTER
        if short and i < len(segs) - 1:
            carry = start
            continue
        carry = None
        if short and kept:
            continue
        kept.append({"start": start, "label": {"intro": "Intro", "outro": "Results"}.get(seg["kind"]) or f"Question {seg['index'] + 1}"})
    if kept:
        kept[0]["start"] = 0.0
    return kept if len(kept) >= 3 else []


def _hashtags(title: str, short: bool) -> List[str]:
    words = [w for w in re.findall(r"[A-Za-z0-9]+", title) if w.lower() not in STOPWORDS and len(w) > 2]
    tags = ["#quiz", "#trivia"] + [f"#{w.lower()}" for w in words[:3]]
    if short:
        tags.insert(0, "#shorts")
    return list(dict.fromkeys(tags))


def metadata(quiz: Dict[str, Any], settings: Dict[str, Any], timeline: Dict[str, Any], part: str = "") -> Dict[str, Any]:
    n = len(quiz.get("questions") or [])
    base = (settings.get("thumbnail") or {}).get("headline") or settings.get("intro_title") or quiz.get("title") or "Quiz"
    base = re.sub(r"\s+", " ", str(base)).strip()
    title = f"{base}{f' ({part})' if part else ''} | {n} Question{'s' if n != 1 else ''} Quiz"
    if len(title) > 100:
        title = title[:97].rstrip() + "..."
    short = settings.get("format") == "9:16" and timeline["duration"] <= 180
    chaps = chapters(timeline)
    lines = [f"{settings.get('intro_subtitle') or 'Can you answer them all?'} {n} question{'s' if n != 1 else ''}, one countdown each.",
             f"{settings.get('outro_subtitle') or 'Comment your score below!'}"]
    if chaps:
        lines += ["", "Chapters:"] + [f"{stamp(c['start'])} {c['label']}" for c in chaps]
    tags = _hashtags(base, short)
    lines += ["", " ".join(tags)]
    keywords = [t.lstrip("#") for t in tags if t != "#shorts"] + ["quiz video", "general knowledge"]
    return {"title": title, "description": "\n".join(lines), "tags": list(dict.fromkeys(keywords)), "chapters": chaps}


def metadata_text(meta: Dict[str, Any]) -> str:
    return f"TITLE\n{meta['title']}\n\nDESCRIPTION\n{meta['description']}\n\nTAGS\n{', '.join(meta['tags'])}\n"


def _srt_time(t: float) -> str:
    ms = int(round(max(0.0, t) * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def srt(events: List[tuple], lines: Dict[str, str], durations: Dict[str, float], words_per_cue: int = 8) -> str:
    cues = []
    for at, name, _ in sorted(e for e in events if e[1].startswith("voice:")):
        key = name.split(":", 1)[1]
        text, dur = lines.get(key, "").strip(), durations.get(key, 0.0)
        words = text.split()
        if not words or dur <= 0:
            continue
        chunks = [words[i:i + words_per_cue] for i in range(0, len(words), words_per_cue)]
        step = dur / len(words)
        t = at
        for chunk in chunks:
            end = t + step * len(chunk)
            cues.append((t, end, " ".join(chunk)))
            t = end
    return "".join(f"{i}\n{_srt_time(a)} --> {_srt_time(b)}\n{text}\n\n" for i, (a, b, text) in enumerate(cues, 1))
