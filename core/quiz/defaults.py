import json
import os
import threading
from pathlib import Path
from typing import Any, Dict

from core.config import QUIZ_DEFAULTS_FILE

from .timeline import normalize_settings

_LOCK = threading.Lock()
PER_QUIZ = ("background_image", "thumbnail_image", "logo", "intro_title")


def _strip(s: Dict[str, Any]) -> Dict[str, Any]:
    for key in PER_QUIZ:
        s[key] = ""
    s["ai_visuals"]["generated"] = {}
    s["explanation_style"] = {}
    s["ai_visuals"]["background_prompt"] = ""
    for key in ("headline", "subline", "badge"):
        s["thumbnail"][key] = ""
    return s


def load(path: Path = QUIZ_DEFAULTS_FILE) -> Dict[str, Any]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = None
    return _strip(normalize_settings(raw if isinstance(raw, dict) else {}))


def is_custom(path: Path = QUIZ_DEFAULTS_FILE) -> bool:
    return path.is_file()


def save(raw: Any, path: Path = QUIZ_DEFAULTS_FILE) -> Dict[str, Any]:
    s = _strip(normalize_settings(raw if isinstance(raw, dict) else {}))
    with _LOCK:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, path)
    return s


def reset(path: Path = QUIZ_DEFAULTS_FILE) -> Dict[str, Any]:
    with _LOCK:
        path.unlink(missing_ok=True)
    return load(path)
