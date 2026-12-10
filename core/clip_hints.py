import re
from typing import Any, Dict, List, Optional

_TS = r"(?<![\d:.])(\d{1,2}:)?(\d{1,2}):(\d{2})(?![\d:])"
_TS_RE = re.compile(_TS)
_VIDEO_TS_RE = re.compile(r"\bV:\s*" + _TS)
_LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_LEAD_RE = re.compile(r"^[\s>*\-•⇒#]*(?:\d{1,3}[.)]\s+)?")


def _seconds(match: re.Match) -> float:
    hours = int(match.group(1)[:-1]) if match.group(1) else 0
    return float(hours * 3600 + int(match.group(2)) * 60 + int(match.group(3)))


def _clean_title(text: str) -> str:
    text = _LINK_RE.sub(r"\1", text)
    text = _TS_RE.sub("", text)
    text = re.sub(r"[\[\]()]|\bA:|\bV:", " ", text)
    text = _LEAD_RE.sub("", text)
    text = " ".join(text.split()).strip(" -–—:;,.")
    return text[:160]


def parse_clip_hints(text: Optional[str]) -> List[Dict[str, Any]]:
    """Reads pasted clip lists or chapter lists. Lines with two times are ranges, one time is a chapter start."""
    hints: List[Dict[str, Any]] = []
    seen = set()
    for raw in str(text or "").splitlines():
        line = _LINK_RE.sub(lambda m: m.group(1), raw)
        video = list(_VIDEO_TS_RE.finditer(line))
        times = [_seconds(m) for m in video] if video else [_seconds(m) for m in _TS_RE.finditer(line)]
        if not times:
            continue
        first = _TS_RE.search(line)
        title = _clean_title(line[:first.start()] if first and first.start() > 3 else line)
        start = times[0]
        end = times[1] if len(times) >= 2 and not video and times[1] > start else None
        key = (start, end)
        if key in seen:
            continue
        seen.add(key)
        hints.append({"start": start, "end": end, "title": title})
    return hints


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
        end = min(end, start + max_seconds, duration or end)
        requests.append({
            "start": start,
            "end": end,
            **({"title": hint["title"]} if hint.get("title") else {}),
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
