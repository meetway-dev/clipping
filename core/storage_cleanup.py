import shutil
import time
from pathlib import Path
from typing import Any, Dict, List

from . import config
from .history_manager import HistoryManager

MIN_AGE_SEC = 3600
TEMP_KEEP = {"whisper_cache"}
QUIZ_EXPORTS = "Quiz"


def entry_stats(p: Path):
    files = [f for f in p.rglob("*") if f.is_file()] if p.is_dir() else [p]
    size, newest = 0, 0.0
    for f in files:
        try:
            st = f.stat()
        except OSError:
            continue
        size += st.st_size
        newest = max(newest, st.st_mtime)
    return size, newest


def _children(d: Path) -> List[Path]:
    return list(d.iterdir()) if d.is_dir() else []


def temp_entries() -> List[Path]:
    return [p for p in _children(config.TEMP_DIR) if p.name not in TEMP_KEEP]


def find_orphans() -> List[Path]:
    refs = HistoryManager.storage_refs()
    sources = [Path(s).resolve() for s in refs["sources"]]
    ids = {i[:8] for i in refs["project_ids"] if len(i) >= 8}
    stems = {Path(f).stem for f in refs["filenames"] if Path(f).stem}
    folders = set(refs["folders"])
    quiz = {Path(q).resolve() for q in refs["quiz_paths"]}
    quiz_stems = {q.stem for q in quiz}

    orphans = []
    for p in _children(config.UPLOADS_DIR):
        rp = p.resolve()
        if any(s == rp or rp in s.parents for s in sources) or any(i in p.name for i in ids):
            continue
        orphans.append(p)
    for p in _children(config.OUTPUTS_DIR):
        if p.name == QUIZ_EXPORTS:
            continue
        if p.is_dir() and (p.name in folders or any(s in p.name for s in stems)):
            continue
        if p.is_file() and any(p.stem == s or p.name.startswith(s + "_") for s in stems):
            continue
        orphans.append(p)
    for p in _children(config.OUTPUTS_DIR / QUIZ_EXPORTS):
        if p.resolve() in quiz or p.stem in quiz_stems:
            continue
        orphans.append(p)
    return orphans


def remove_entries(paths: List[Path], min_age_sec: int = MIN_AGE_SEC) -> Dict[str, int]:
    cutoff = time.time() - min_age_sec
    freed, removed, skipped = 0, 0, 0
    for p in paths:
        size, newest = entry_stats(p)
        if newest > cutoff:
            skipped += 1
            continue
        try:
            shutil.rmtree(p) if p.is_dir() else p.unlink()
            freed += size
            removed += 1
        except OSError:
            skipped += 1
    return {"freed_bytes": freed, "removed": removed, "skipped": skipped}


def usage() -> Dict[str, Any]:
    def total(paths):
        return sum(entry_stats(p)[0] for p in paths)

    orphans = find_orphans()
    return {
        "uploads": total(_children(config.UPLOADS_DIR)),
        "outputs": total(_children(config.OUTPUTS_DIR)),
        "temp": total(temp_entries()),
        "unused": total(orphans),
        "unused_count": len(orphans),
    }
