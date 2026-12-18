import difflib
import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Any, Dict, Iterable, Optional

from core import config

_LOCK = threading.Lock()
SIMILAR = 0.85
STOP = {"a", "an", "the", "is", "are", "was", "were", "of", "in", "on", "to", "for", "by", "at", "and", "or",
        "which", "what", "who", "whom", "do", "does", "did"}


def _key(text: Any) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", str(text or "").lower()).split())


def _words(key: str) -> set:
    return {w.rstrip("s") for w in key.split() if w not in STOP}


def _load(path: Path) -> Dict[str, Dict[str, Any]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def record(questions: Iterable[Dict[str, Any]], path: Optional[Path] = None) -> int:
    path = path or config.QUIZ_USED_FILE
    with _LOCK:
        used = _load(path)
        added = 0
        for q in questions:
            key = _key(q.get("question"))
            if key and key not in used:
                used[key] = {"question": str(q["question"]).strip()[:500], "used_at": time.time()}
                added += 1
        if added:
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(used, ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(tmp, path)
        return added


def find(text: Any, keys: list) -> Optional[str]:
    key = _key(text)
    if not key or not keys:
        return None
    if key in keys:
        return key
    words = _words(key)
    if len(words) >= 2:
        same = next((k for k in keys if _words(k) == words), None)
        if same:
            return same
    return next((k for k in difflib.get_close_matches(key, keys, n=3, cutoff=SIMILAR) if _words(k) <= _words(key) or _words(key) <= _words(k)), None)


def mark(quiz: Dict[str, Any], path: Optional[Path] = None) -> Dict[str, Any]:
    used = _load(path or config.QUIZ_USED_FILE)
    keys = list(used)
    for q in (quiz or {}).get("questions") or []:
        q.pop("usedBefore", None)
        hit = find(q.get("question"), keys)
        if hit:
            q["usedBefore"] = used[hit]["question"]
    return quiz


def questions(path: Optional[Path] = None, limit: int = 300) -> list:
    used = sorted(_load(path or config.QUIZ_USED_FILE).values(), key=lambda v: v.get("used_at") or 0, reverse=True)
    return [v["question"] for v in used[:limit] if v.get("question")]
