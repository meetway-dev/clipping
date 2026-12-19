import re
from difflib import SequenceMatcher
from typing import Any, Dict, List, Optional

_TS = r"(?<![\d:.])(\d{1,2}:)?(\d{1,2}):(\d{2})(?:[.,](\d{1,3}))?(?![\d:])"
_TS_RE = re.compile(_TS)
_VIDEO_TS_RE = re.compile(r"\bV:\s*" + _TS)
_LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_LEAD_RE = re.compile(r"^[\s>*\-•⇒#]*(?:\d{1,3}[.)]\s+)?")
_ROW_NUM_RE = re.compile(r"^\s*(?:#\s*)?(\d{1,3})[.)]?\s*$")
_ROW_LEAD_RE = re.compile(r"^\s*[>*\-•⇒#|]*\s*(\d{1,3})[.)|]\s*")
_SECTION_RE = re.compile(r"^\s*(?:#{1,6}\s*)?(?:(?:section|part)\s+)?\d{1,2}[.):]\s+(\S.{1,118})$", re.I)
_TIME_ONLY_RE = re.compile(r"^[\s\[(|]*" + _TS + r"[\s\])|]*$")
_HEADER_RE = re.compile(
    r"^(?:#|no\.?|row|clip|(?:exact\s+)?(?:start|end)(?:\s+time)?|timestamps?|times?|title|description|"
    r"hook|tiktok hook|opening(?: point)?(?:\s.*hook)?|cue)$", re.I)
_CUE_RE = re.compile(r"[\"“”]([^\"“”]{3,})[\"“”]")
_CUE_LABEL_RE = re.compile(r"^\s*(?:question|opening(?: line| point)?|cue|quote|starts?(?: with| at)?|line)\s*:\s*", re.I)
_HOOK_SPLIT_RE = re.compile(r"\s+[—–-]{1,2}\s+|\s*[—–]\s*")
BRIEF_MAX_CHARS = 6000
_BROKEN_TS_RE = re.compile(r"\b\d{1,2}[:.]\d(?!\d)|\b\d{1,2}:\d{3,}|\b\d{1,2}:[6-9]\d\b")


def _seconds(match: re.Match) -> float:
    hours = int(match.group(1)[:-1]) if match.group(1) else 0
    ms = float("0." + match.group(4)) if match.group(4) else 0.0
    return float(hours * 3600 + int(match.group(2)) * 60 + int(match.group(3))) + ms


def _clean_title(text: str) -> str:
    text = _LINK_RE.sub(r"\1", text)
    text = re.sub(r"(?<=\d)\s+to\s+(?=\d)", " ", text)
    text = _TS_RE.sub("", text)
    text = re.sub(r"[\[\]()]|\bA:|\bV:|→|->|=>", " ", text)
    text = _LEAD_RE.sub("", text)
    text = " ".join(text.split()).strip(" -–—:;,.|")
    return text[:160]


def _describe(text: str) -> Dict[str, str]:
    """Splits 'Question: "cue" — Hook title' into the spoken cue and the on-screen title."""
    cue_match = _CUE_RE.search(text)
    if not cue_match:
        return {"title": _clean_title(text)}
    cue = " ".join(cue_match.group(1).split()).strip(" .…")
    after = text[cue_match.end():]
    before = _CUE_LABEL_RE.sub("", text[:cue_match.start()])
    title = _HOOK_SPLIT_RE.split(after.strip(), maxsplit=1)
    title = title[-1] if len(title) > 1 or not before.strip(" -–—:") else before
    return {"title": _clean_title(title) or _clean_title(before), "cue": cue}


def parse_clip_notes(text: Optional[str]) -> Dict[str, Any]:
    """Reads pasted clip lists, chapter lists, and tables pasted one cell per line.

    Returns hints in paste order (row number, start, end, title, cue, section), the section labels, and
    a warning for each line that looked like clip data but could not be used."""
    hints: List[Dict[str, Any]] = []
    sections: List[str] = []
    warnings: List[str] = []
    free: List[str] = []
    seen = set()
    section = ""
    row_num: Optional[int] = None
    pending: Optional[Dict[str, Any]] = None

    def finish(row: Optional[Dict[str, Any]]) -> None:
        if not row:
            return
        start, end = row["start"], row.get("end")
        label = f"Row {row['row']}" if row.get("row") is not None else f"Line '{row['line'][:60]}'"
        if end is not None and end <= start:
            warnings.append(f"{label}: end {end:g}s is not after start {start:g}s, skipped.")
            return
        if (start, end) in seen:
            warnings.append(f"{label}: duplicate of an earlier clip, skipped.")
            return
        seen.add((start, end))
        hint = {"start": start, "end": end, "title": row.get("title") or ""}
        for key in ("row", "cue", "section"):
            if row.get(key) not in (None, ""):
                hint[key] = row[key]
        hints.append(hint)

    for raw in str(text or "").splitlines():
        line = _LINK_RE.sub(lambda m: m.group(1), raw).strip()
        if not line or _HEADER_RE.match(line):
            continue
        num = _ROW_NUM_RE.match(line)
        if num:
            finish(pending)
            pending, row_num = None, int(num.group(1))
            continue
        if _TIME_ONLY_RE.match(line):
            seconds = _seconds(_TS_RE.search(line))
            if pending and pending.get("end") is None and "title" not in pending:
                pending["end"] = seconds
            else:
                finish(pending)
                pending = {"start": seconds, "end": None, "row": row_num, "section": section, "line": line}
                row_num = None
            continue
        video = list(_VIDEO_TS_RE.finditer(line))
        found = video or list(_TS_RE.finditer(line))
        if found:
            finish(pending)
            pending = None
            times = [_seconds(m) for m in found]
            start = times[0]
            end = times[1] if len(times) >= 2 and not video else None
            lead = _ROW_LEAD_RE.match(line)
            first = _TS_RE.search(line)
            row = {"start": start, "end": end, "row": int(lead.group(1)) if lead else row_num, "section": section,
                   "line": line, **_describe(line[:first.start()] if first.start() > 3 else line)}
            row_num = None
            if row["title"] or row.get("cue"):
                finish(row)
            else:
                row.pop("title", None)
                pending = row
            continue
        heading = _SECTION_RE.match(line)
        awaiting = pending is not None and pending.get("end") is not None and "title" not in pending
        if heading and not _CUE_RE.search(line) and not awaiting:
            finish(pending)
            pending, row_num = None, None
            section = _clean_title(heading.group(1))
            if section and section not in sections:
                sections.append(section)
                free.append(section)
            continue
        if pending is not None and "title" not in pending:
            pending.update(_describe(line))
            finish(pending)
            pending = None
            continue
        if _BROKEN_TS_RE.search(line):
            warnings.append(f"Could not read a time in: '{line[:80]}'")
        elif row_num is not None:
            warnings.append(f"Row {row_num} has no start time, skipped.")
            row_num = None
        else:
            free.append(line)
    finish(pending)
    if row_num is not None:
        warnings.append(f"Row {row_num} has no start time, skipped.")
    brief = "\n".join(free)
    return {"hints": hints, "sections": sections, "warnings": warnings,
            "brief": brief[:BRIEF_MAX_CHARS] if len(brief.split()) >= 2 else ""}


def parse_clip_hints(text: Optional[str]) -> List[Dict[str, Any]]:
    """Reads pasted clip lists or chapter lists. Lines with two times are ranges, one time is a chapter start."""
    return parse_clip_notes(text)["hints"]


def _tokens(text: str) -> List[str]:
    return re.findall(r"[a-z0-9']+", str(text).lower())


def snap_hints_to_cues(hints: List[Dict[str, Any]], segments: List[Dict[str, Any]], window: float = 20.0) -> List[Dict[str, Any]]:
    """Moves each start to where its quoted opening cue is actually spoken, if found within `window` seconds."""
    spoken = []
    for seg in segments or []:
        words = [w for w in (seg.get("words") or []) if "start" in w]
        if words:
            spoken += [(float(w["start"]), t) for w in words for t in _tokens(w.get("word") or w.get("text") or "")]
        else:
            spoken += [(float(seg.get("start", 0.0)), t) for t in _tokens(seg.get("text", ""))]
    out = []
    for hint in hints:
        cue = _tokens(hint.get("cue") or "")[:8]
        if not cue or not spoken:
            out.append(hint)
            continue
        start = float(hint["start"])
        best, best_at = 0.0, None
        for i, (at, _) in enumerate(spoken):
            if abs(at - start) > window:
                continue
            ratio = SequenceMatcher(None, cue, [t for _, t in spoken[i:i + len(cue)]]).ratio()
            if ratio > best + 1e-9 or (abs(ratio - best) < 1e-9 and best_at is not None and abs(at - start) < abs(best_at - start)):
                best, best_at = ratio, at
        end = hint.get("end")
        if best >= 0.6 and best_at is not None and (end is None or best_at < float(end) - 1.0):
            hint = {**hint, "start": round(best_at, 2), "cue_matched": True}
        out.append(hint)
    return out


def hint_requests(
    hints: List[Dict[str, Any]],
    duration: float,
    min_seconds: float,
    max_seconds: float,
) -> List[Dict[str, Any]]:
    """Turns hints into clip windows long enough to hold a complete thought."""
    chapter_starts = sorted(h["start"] for h in hints if h.get("end") is None)
    requests = []
    for hint in hints:
        start = float(hint["start"])
        if duration and start >= duration:
            continue
        if hint.get("end") is not None:
            end = max(float(hint["end"]), start + min_seconds)
            origin = "notes_range"
        else:
            later = [s for s in chapter_starts if s > start]
            limit = later[0] if later else start + max_seconds
            end = min(limit, start + (min_seconds + max_seconds) / 2.0)
            end = max(end, start + min_seconds)
            origin = "notes_chapter"
        end = min(end, start + max_seconds if origin == "notes_chapter" else end, duration or end)
        requests.append({
            "start": start,
            "end": end,
            **({"title": hint["title"]} if hint.get("title") else {}),
            **({"top_caption": hint["title"]} if hint.get("title") and hint.get("cue") else {}),
            **({"cue": hint["cue"]} if hint.get("cue") else {}),
            **({"series_id": hint["section"]} if hint.get("section") else {}),
            **({"row": hint["row"]} if hint.get("row") is not None else {}),
            "virality_score": 90 if origin == "notes_range" else 84,
            "reason": "From your pasted notes.",
            "origin": origin,
        })
    return requests


def merge_scan_clips(
    note_clips: List[Dict[str, Any]],
    ai_clips: List[Dict[str, Any]],
    max_overlap_ratio: float = 0.35,
) -> List[Dict[str, Any]]:
    """Keeps every note clip, boosts ones the AI also picked, and adds the AI clips that are new."""
    def overlap(a, b):
        shared = max(0.0, min(a["end"], b["end"]) - max(a["start"], b["start"]))
        return shared / max(1.0, min(a["end"] - a["start"], b["end"] - b["start"]))

    merged = []
    for clip in note_clips:
        match = next((ai for ai in ai_clips if overlap(clip, ai) > max_overlap_ratio), None)
        if match:
            clip = {
                **clip,
                "hook": match.get("hook") or clip.get("hook"),
                "virality_score": min(99, max(int(clip.get("virality_score", 0)), int(match.get("virality_score", 0))) + 3),
                "origin": "both",
            }
        merged.append(clip)
    for clip in ai_clips:
        if not any(overlap(clip, kept) > max_overlap_ratio for kept in merged):
            merged.append({**clip, "origin": clip.get("origin") or "ai"})
    merged.sort(key=lambda c: (c.get("origin") == "auto", -float(c.get("virality_score", 0) or 0)))
    return merged
