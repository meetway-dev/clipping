import json
import logging
import os
import shutil
import time
import uuid
from pathlib import Path
from typing import Any, Callable

log = logging.getLogger(__name__)


def load_json(path: Path, default: Any, valid: Callable[[Any], bool] = lambda data: True) -> Any:
    """Load a JSON store; a corrupt file is preserved aside, never silently reset."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
    except (OSError, ValueError) as exc:
        _preserve_corrupt(path, exc)
        return default
    if not valid(data):
        _preserve_corrupt(path, ValueError("unexpected JSON shape"))
        return default
    return data


def _preserve_corrupt(path: Path, exc: Exception) -> None:
    stamp = time.strftime("%Y%m%d_%H%M%S")
    aside = path.with_name(f"{path.name}.corrupt-{stamp}")
    try:
        os.replace(path, aside)
        log.warning("Corrupt JSON store %s preserved as %s (%s)", path, aside, exc)
    except OSError:
        log.warning("Corrupt JSON store %s could not be preserved (%s)", path, exc)


def save_json(path: Path, data: Any) -> None:
    """Atomically write a JSON store, keeping the previous version as .bak."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp")
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        if path.exists():
            shutil.copy2(path, path.with_name(path.name + ".bak"))
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
