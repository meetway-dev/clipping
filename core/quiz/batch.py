"""Batch production: many quiz videos from a list of topics, one at a time.

The manager is deliberately decoupled from app.py: every step that touches the
AI engine, the project store or the renderer is an injected callable, so the
batch logic (ordering, failure isolation, cancel, manifest) is unit-testable
with mocks. app.py wires the real implementations:

    deps = {
        "generate": fn(item, spec) -> quiz dict,
        "check":    fn(quiz, item, spec) -> (quiz, notes list)   # AI items only
        "save":     fn(quiz, item, spec) -> project dict {id, title, settings},
        "render":   fn(project, item, is_cancelled, on_stage) -> export dict,
        "metadata": fn(quiz, settings, export, item) -> {title, description, tags, hashtags},
    }

One item failing never stops the batch: its error is recorded in the manifest
and the worker moves on to the next topic.
"""
import json
import os
import re
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

TYPES = ("ai", "math", "wordguess", "oddone")
# Question-count bounds mirror the existing generators.
COUNT_MAX = {"ai": 50, "math": 100, "wordguess": 60, "oddone": 60}
MAX_ITEMS = 20
MAX_BATCHES_KEPT = 20
AI_DIFFICULTIES = ("mixed", "easy", "medium", "hard")
OFFLINE_DIFFICULTIES = ("ramp", "easy", "medium", "hard", "expert")


class BatchCancelled(Exception):
    pass


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(text or "").lower()).strip("-")[:48] or "quiz"


def validate_spec(payload: Any) -> Dict[str, Any]:
    """Normalize a batch request or raise ValueError with a user-facing message."""
    if not isinstance(payload, dict):
        raise ValueError("Batch request must be an object")
    kind = payload.get("type") or "ai"
    if kind not in TYPES:
        raise ValueError(f"type must be one of {', '.join(TYPES)}")
    raw = payload.get("topics", payload.get("items"))
    if isinstance(raw, str):
        raw = raw.splitlines()
    if not isinstance(raw, list):
        raise ValueError("topics must be a list of topics, one per video")
    topics = []
    for entry in raw:
        topic = entry.get("topic") if isinstance(entry, dict) else entry
        if not isinstance(topic, str) or not topic.strip():
            raise ValueError("Every topic must be non-empty text")
        topic = topic.strip()
        if len(topic) > 200:
            raise ValueError("Topics are limited to 200 characters each")
        topics.append(topic)
    if not topics:
        raise ValueError("Add at least one topic, one per line")
    if len(topics) > MAX_ITEMS:
        raise ValueError(f"A batch is limited to {MAX_ITEMS} videos")
    try:
        count = int(payload.get("count") or 10)
    except (TypeError, ValueError):
        raise ValueError("count must be a number")
    if not 1 <= count <= COUNT_MAX[kind]:
        raise ValueError(f"count must be 1 to {COUNT_MAX[kind]} for {kind} quizzes")
    difficulty = payload.get("difficulty") or ("mixed" if kind == "ai" else "ramp")
    allowed = AI_DIFFICULTIES if kind == "ai" else OFFLINE_DIFFICULTIES
    if difficulty not in allowed:
        raise ValueError(f"difficulty must be one of {', '.join(allowed)}")
    try:
        options = int(payload.get("options") or 4)
    except (TypeError, ValueError):
        raise ValueError("options must be a number")
    if not 2 <= options <= 6:
        raise ValueError("options must be 2 to 6")
    language = payload.get("language") or "English"
    if not isinstance(language, str) or len(language) > 30:
        raise ValueError("language must be a short name like English")
    settings = payload.get("settings")
    if settings is not None and not isinstance(settings, dict):
        raise ValueError("settings must be an object")
    return {
        "type": kind, "topics": topics, "count": count, "difficulty": difficulty,
        "options": options, "language": language,
        "fact_check": bool(payload.get("fact_check", True)),
        "settings": settings or {},
    }


def fallback_metadata(quiz: Dict[str, Any], item: Dict[str, Any]) -> Dict[str, Any]:
    """Template title/description when the publish metadata path is unavailable."""
    n = len(quiz.get("questions") or [])
    base = re.sub(r"\s+", " ", str(quiz.get("title") or item.get("topic") or "Quiz")).strip()
    tags = ["quiz", "trivia", "general knowledge"]
    hashtags = ["#shorts", "#quiz", "#trivia"]
    return {
        "title": f"{base} | {n} Question{'s' if n != 1 else ''} Quiz"[:100],
        "description": f"Can you answer all {n} questions? Comment your score below!\n\n{' '.join(hashtags)}",
        "tags": tags, "hashtags": hashtags,
    }


def _hashtags_from(meta: Dict[str, Any]) -> List[str]:
    tags = meta.get("hashtags")
    if isinstance(tags, list) and tags:
        return [str(t) for t in tags]
    found = re.findall(r"#[A-Za-z0-9_]+", str(meta.get("description") or ""))
    return list(dict.fromkeys(found))


class BatchManager:
    def __init__(self, deps: Dict[str, Callable], output_root: Path):
        self.deps = deps
        self.output_root = Path(output_root)
        self._lock = threading.Lock()
        self._batches: Dict[str, Dict[str, Any]] = {}

    # ---- public API -----------------------------------------------------
    def create(self, payload: Any, start: bool = True) -> Dict[str, Any]:
        spec = validate_spec(payload)
        batch_id = uuid.uuid4().hex[:12]
        batch = {
            "id": batch_id, "created_at": time.time(), "status": "queued",
            "type": spec["type"], "count": spec["count"], "difficulty": spec["difficulty"],
            "output_dir": str(self.output_root / batch_id),
            "items": [{
                "index": i, "topic": topic, "type": spec["type"], "status": "queued",
                "stage": "Queued", "error": "", "quiz_id": "", "title": "",
                "question_count": 0, "notes": [], "export": None, "metadata": None,
                "folder": "", "started_at": None, "finished_at": None,
            } for i, topic in enumerate(spec["topics"])],
            "_spec": spec, "_cancel": threading.Event(),
        }
        with self._lock:
            self._batches[batch_id] = batch
            self._prune()
        self._write_manifest(batch)
        if start:
            threading.Thread(target=self._run, args=(batch,), daemon=True).start()
        return self.public(batch)

    def get(self, batch_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            batch = self._batches.get(batch_id)
        return self.public(batch) if batch else None

    def list(self, limit: int = 20) -> List[Dict[str, Any]]:
        with self._lock:
            batches = sorted(self._batches.values(), key=lambda b: b["created_at"], reverse=True)
        return [self.public(b, items=False) for b in batches[:limit]]

    def cancel(self, batch_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            batch = self._batches.get(batch_id)
        if not batch:
            return None
        batch["_cancel"].set()
        return self.public(batch)

    def public(self, batch: Dict[str, Any], items: bool = True) -> Dict[str, Any]:
        counts: Dict[str, int] = {}
        for item in batch["items"]:
            counts[item["status"]] = counts.get(item["status"], 0) + 1
        out = {k: v for k, v in batch.items() if not k.startswith("_")}
        out["counts"] = counts
        out["total"] = len(batch["items"])
        if not items:
            out.pop("items", None)
        return json.loads(json.dumps(out, default=str))

    # ---- worker ---------------------------------------------------------
    def _prune(self):
        # Caller holds the lock. Never drop a batch that is still working.
        done = [b for b in sorted(self._batches.values(), key=lambda b: b["created_at"])
                if b["status"] not in ("queued", "running")]
        while len(self._batches) > MAX_BATCHES_KEPT and done:
            self._batches.pop(done.pop(0)["id"], None)

    def _run(self, batch: Dict[str, Any]):
        spec = batch["_spec"]
        batch["status"] = "running"
        self._write_manifest(batch)
        for item in batch["items"]:
            if batch["_cancel"].is_set():
                self._finish_item(batch, item, "cancelled", "Cancelled")
                continue
            try:
                self._run_item(batch, spec, item)
            except BatchCancelled:
                self._finish_item(batch, item, "cancelled", "Cancelled")
            except Exception as exc:  # one bad topic must not stop the batch
                self._finish_item(batch, item, "failed", "Failed", error=str(exc)[:500])
        batch["status"] = "cancelled" if batch["_cancel"].is_set() else "completed"
        batch["finished_at"] = time.time()
        self._write_manifest(batch)

    def _run_item(self, batch: Dict[str, Any], spec: Dict[str, Any], item: Dict[str, Any]):
        cancel = batch["_cancel"]
        item["started_at"] = time.time()
        self._set_item(batch, item, "generating", "Generating questions")
        quiz = self.deps["generate"](item, spec)
        if not isinstance(quiz, dict) or not quiz.get("questions"):
            raise RuntimeError("No questions were generated for this topic")
        if cancel.is_set():
            raise BatchCancelled()
        if item["type"] == "ai" and spec.get("fact_check") and self.deps.get("check"):
            self._set_item(batch, item, "checking", "Fact-checking and replacing used questions")
            quiz, notes = self.deps["check"](quiz, item, spec)
            item["notes"] = list(notes or [])
            if cancel.is_set():
                raise BatchCancelled()
        item["title"] = str(quiz.get("title") or item["topic"])[:200]
        item["question_count"] = len(quiz["questions"])
        self._set_item(batch, item, "rendering", "Saving quiz project")
        project = self.deps["save"](quiz, item, spec)
        item["quiz_id"] = str(project.get("id") or "")
        settings = project.get("settings") or {}

        def on_stage(stage: str):
            if item["status"] == "rendering":
                item["stage"] = stage
                self._write_manifest(batch)

        export = self.deps["render"](project, item, cancel.is_set, on_stage)
        if cancel.is_set():
            raise BatchCancelled()
        item["export"] = {k: export.get(k) for k in
                          ("path", "thumbnail", "captions", "files", "duration", "warnings")
                          if export.get(k) not in (None, "", [])}
        try:
            meta = self.deps["metadata"](quiz, settings, export, item)
            if not isinstance(meta, dict) or not meta.get("title"):
                raise ValueError("empty metadata")
        except Exception:
            meta = fallback_metadata(quiz, item)
        item["metadata"] = {
            "title": str(meta.get("title") or "")[:200],
            "description": str(meta.get("description") or ""),
            "tags": [str(t) for t in meta.get("tags") or []],
            "hashtags": _hashtags_from(meta),
        }
        self._write_item_folder(batch, item)
        self._finish_item(batch, item, "done", "Done")

    # ---- bookkeeping ----------------------------------------------------
    def _set_item(self, batch, item, status, stage):
        item["status"], item["stage"] = status, stage
        self._write_manifest(batch)

    def _finish_item(self, batch, item, status, stage, error=""):
        item["status"], item["stage"], item["error"] = status, stage, error
        item["finished_at"] = time.time()
        self._write_manifest(batch)

    def _write_item_folder(self, batch: Dict[str, Any], item: Dict[str, Any]):
        folder = Path(batch["output_dir"]) / f"{item['index'] + 1:02d}-{slug(item['topic'])}"
        folder.mkdir(parents=True, exist_ok=True)
        meta, export = item["metadata"] or {}, item["export"] or {}
        lines = [
            "TITLE", meta.get("title", ""), "",
            "DESCRIPTION", meta.get("description", ""), "",
            "TAGS", ", ".join(meta.get("tags") or []), "",
            "HASHTAGS", " ".join(meta.get("hashtags") or []), "",
            "FILES",
            f"Video: {export.get('path', '')}",
        ]
        if export.get("files"):
            lines += [f"Part: {f}" for f in export["files"]]
        if export.get("thumbnail"):
            lines.append(f"Thumbnail: {export['thumbnail']}")
        if export.get("captions"):
            lines.append(f"Captions: {export['captions']}")
        (folder / "metadata.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        item["folder"] = str(folder)

    def _write_manifest(self, batch: Dict[str, Any]):
        try:
            folder = Path(batch["output_dir"])
            folder.mkdir(parents=True, exist_ok=True)
            tmp = folder / f".manifest-{uuid.uuid4().hex[:8]}.tmp"
            tmp.write_text(json.dumps(self.public(batch), ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(tmp, folder / "manifest.json")
        except OSError:
            pass  # manifest is a convenience copy; never fail a batch over it
