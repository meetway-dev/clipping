import difflib
import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Any, Dict, Iterable

from core.config import QUIZ_USED_FILE

_LOCK = threading.Lock()
SIMILAR = 0.85


def _key(text: Any) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", str(text or "").lower()).split())


def _load(path: Path) -> Dict[str, Dict[str, Any]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def record(questions: Iterable[Dict[str, Any]], path: Path = QUIZ_USED_FILE) -> int:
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


def mark(quiz: Dict[str, Any], path: Path = QUIZ_USED_FILE) -> Dict[str, Any]:
    used = _load(path)
    keys = list(used)
    for q in (quiz or {}).get("questions") or []:
        q.pop("usedBefore", None)
        key = _key(q.get("question"))
        if not key or not used:
            continue
        hit = key if key in used else next(iter(difflib.get_close_matches(key, keys, n=1, cutoff=SIMILAR)), None)
        if hit:
            q["usedBefore"] = used[hit]["question"]
    return quiz


def questions(path: Path = QUIZ_USED_FILE, limit: int = 300) -> list:
    used = sorted(_load(path).values(), key=lambda v: v.get("used_at") or 0, reverse=True)
    return [v["question"] for v in used[:limit] if v.get("question")]
