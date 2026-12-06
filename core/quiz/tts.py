import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

from core.config import BASE_DIR


def _run(payload: Dict[str, Any], timeout: float) -> Dict[str, Any]:
    proc = subprocess.run(
        [sys.executable, "-m", "core.quiz.tts"], input=json.dumps(payload), capture_output=True, text=True,
        timeout=timeout, cwd=str(BASE_DIR), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    lines = [ln for ln in proc.stdout.splitlines() if ln.startswith("{")]
    if proc.returncode != 0 or not lines:
        raise RuntimeError((proc.stderr or "TTS failed").strip().splitlines()[-1][:300] if proc.stderr else "TTS failed")
    return json.loads(lines[-1])


def list_voices() -> List[Dict[str, str]]:
    try:
        return _run({"mode": "list"}, 30)["voices"]
    except Exception:
        return []


def synthesize(items: List[Dict[str, str]], voice: str = "", rate: float = 1.0, volume: float = 1.0) -> None:
    if items:
        _run({"mode": "speak", "voice": voice, "rate": rate, "volume": volume, "items": items}, 60 + 8 * len(items))


def _worker() -> None:
    import pyttsx3
    payload = json.loads(sys.stdin.read() or "{}")
    engine = pyttsx3.init()
    if payload.get("mode") == "list":
        voices = [{"id": v.id, "name": v.name, "languages": [str(x) for x in (v.languages or [])]} for v in engine.getProperty("voices")]
        print(json.dumps({"voices": voices}))
        return
    if payload.get("voice"):
        engine.setProperty("voice", payload["voice"])
    engine.setProperty("rate", int(185 * float(payload.get("rate") or 1.0)))
    engine.setProperty("volume", float(payload.get("volume") if payload.get("volume") is not None else 1.0))
    for item in payload.get("items") or []:
        Path(item["path"]).parent.mkdir(parents=True, exist_ok=True)
        engine.save_to_file(item["text"], item["path"])
    engine.runAndWait()
    print(json.dumps({"ok": True}))


if __name__ == "__main__":
    _worker()
