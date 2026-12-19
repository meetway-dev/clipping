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
        kept.append({"start": start, "label": {"hook": "Intro", "intro": "Intro", "outro": "Results"}.get(seg["kind"]) or f"Question {seg['index'] + 1}"})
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
    short = settings.get("format") == "9:16" and timeline["duration"] <= 180
    first = re.sub(r"\s+", " ", str(((quiz.get("questions") or [{}])[0]).get("question") or "")).strip()
    if short and first and "_" not in first:
        title = f"{first} 🤔" if n == 1 else f"{first} +{n - 1} More | Can You Get {n}/{n}? 🧠"
    if len(title) > 100:
        title = title[:97].rstrip() + "..."
    chaps = chapters(timeline)
    lines = [f"{settings.get('intro_subtitle') or 'Can you answer them all?'} {n} question{'s' if n != 1 else ''}, one countdown each.",
             f"{settings.get('outro_subtitle') or 'Comment your score below!'}"]
    if short:
        lines += [""] + [f"Q{i}: {q.get('question') or ''}" for i, q in enumerate(quiz.get("questions") or [], 1)]
    if chaps:
        lines += ["", "Chapters:"] + [f"{stamp(c['start'])} {c['label']}" for c in chaps]
    tags = _hashtags(base, short)
    lines += ["", " ".join(tags)]
    keywords = [t.lstrip("#") for t in tags if t != "#shorts"] + ["quiz video", "general knowledge"]
    return {"title": title, "description": "\n".join(lines), "tags": list(dict.fromkeys(keywords)), "chapters": chaps}


def metadata_text(meta: Dict[str, Any]) -> str:
    return f"TITLE\n{meta['title']}\n\nDESCRIPTION\n{meta['description']}\n\nTAGS\n{', '.join(meta['tags'])}\n"


def _answer(q: Dict[str, Any]) -> str:
    if q.get("grid"):
        g = q["grid"]
        return f"Row {g['row'] + 1}, Column {g['col'] + 1}"
    if q.get("type") == "open":
        return str(q.get("answer") or "")
    hit = next((o for o in q.get("options") or [] if o.get("id") == q.get("correctAnswer")), None)
    return f"{hit['id']}) {hit.get('text') or ''}" if hit else ""


def quiz_doc(quiz: Dict[str, Any], settings: Dict[str, Any], export: Dict[str, Any], template: str = "") -> str:
    qs = quiz.get("questions") or []
    channel = (settings.get("channel_name") or "").strip()
    fmt = settings.get("format") or "9:16"
    dur = float(export.get("duration") or 0)
    shorts = fmt == "9:16" and dur <= 180
    title = (settings.get("intro_title") or quiz.get("title") or "Quiz").strip()
    levels = [str(q.get("difficulty") or "").lower() for q in qs if q.get("difficulty")]
    mix = ", ".join(f"{levels.count(l)} {l}" for l in dict.fromkeys(levels))
    files = export.get("files") or []
    out = [
        "QUIZ VIDEO BRIEF",
        "Paste this whole document into ChatGPT.",
        "",
        "REQUEST",
        f"I run the YouTube channel {channel}." if channel else "I run a YouTube quiz channel.",
        "Using the quiz details below, write:",
        f"1. 5 catchy, click-worthy title options, each under {60 if shorts else 70} characters.",
        "2. A YouTube description: a 2-line hook, a short summary of what viewers will be tested on, "
        "the chapters exactly as listed below (if any), and a call to action to comment their score and subscribe.",
        "3. 15 relevant hashtags" + (" including #shorts." if shorts else "."),
        "4. 20 comma-separated search tags.",
        "Do not reveal any answers in the titles, the hook, the hashtags or the tags.",
        "",
        "VIDEO DETAILS",
        f"Channel: {channel}" if channel else None,
        f"Quiz title: {title}",
        f"Hook line: {settings.get('intro_subtitle') or ''}",
        f"Format: {fmt} {'vertical (YouTube Shorts)' if shorts else 'vertical' if fmt == '9:16' else 'landscape' if fmt == '16:9' else 'square or portrait'}",
        f"Length: {stamp(dur)}",
        f"Videos: {len(files)} parts" if files else None,
        f"Questions: {len(qs)}",
        f"Difficulty: {mix}" if mix else None,
        f"Seconds to answer each: {float((settings.get('timing') or {}).get('countdown') or 0):g}",
        f"Narrated: {'yes' if (settings.get('voice') or {}).get('enabled') else 'no'}",
        f"Visual style: {template}" if template else None,
        f"Closing call to action: {settings.get('outro_cta') or ''}",
    ]
    out = [line for line in out if line is not None]
    metas = export.get("metadata")
    metas = metas if isinstance(metas, list) else [metas] if metas else []
    for k, m in enumerate(metas):
        if m.get("chapters"):
            out += ["", f"CHAPTERS{f' (PART {k + 1})' if len(metas) > 1 else ''}"] + [f"{stamp(c['start'])} {c['label']}" for c in m["chapters"]]
    out += ["", "QUESTIONS AND ANSWERS"]
    for i, q in enumerate(qs, 1):
        out += ["", f"{i}. {q.get('question') or ''}"]
        if not q.get("grid") and q.get("type") != "open":
            out += [f"   {o.get('id')}) {o.get('text') or ''}" for o in q.get("options") or []]
        out.append(f"   Answer: {_answer(q)}")
        if (q.get("explanation") or "").strip():
            out.append(f"   Why: {q['explanation'].strip()}")
        if q.get("difficulty"):
            out.append(f"   Difficulty: {q['difficulty']}")
    if metas:
        out += ["", "CURRENT AUTO DRAFT (for reference, improve on it)", f"Title: {metas[0]['title']}", f"Tags: {', '.join(metas[0]['tags'])}"]
    return "\r\n".join(out) + "\r\n"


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
