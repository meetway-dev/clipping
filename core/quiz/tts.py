import functools
import json
import os
import re
import zlib
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

from core.config import BASE_DIR, KOKORO_DIR

KOKORO_MODEL = KOKORO_DIR / "kokoro-v1.0.int8.onnx"
KOKORO_VOICES = KOKORO_DIR / "voices-v1.0.bin"
KOKORO_DEFAULT = "af_bella"
KOKORO_LANGS = {"a": ("en-us", "American English"), "b": ("en-gb", "British English"), "e": ("es", "Spanish"), "f": ("fr-fr", "French"),
                "h": ("hi", "Hindi"), "i": ("it", "Italian"), "j": ("ja", "Japanese"), "p": ("pt-br", "Portuguese"), "z": ("cmn", "Chinese")}
KOKORO_BLEND = {"af_bella": ("af_heart", 0.2), "af_nicole": ("af_heart", 0.2), "am_michael": ("am_fenrir", 0.2)}
KOKORO_TONE = {"hook": 1.07, "intro": 1.03, "q": 0.96, "a": 1.05, "e": 1.0, "outro": 1.03}


def voice_warning() -> str:
    """Clear reason narration voices are unavailable, or '' when a voice engine exists."""
    if KOKORO_MODEL.exists() and KOKORO_VOICES.exists():
        return ""
    if os.name == "nt":
        try:
            import pyttsx3  # noqa: F401
            return ""
        except ImportError:
            pass
    return ("No narration voice is available: the Kokoro model files "
            f"({KOKORO_MODEL.name}, {KOKORO_VOICES.name}) are missing from {KOKORO_DIR} "
            "and no fallback voice engine was found. Download the Kokoro model into that "
            "folder to enable voice narration.")


def _run(payload: Dict[str, Any], timeout: float) -> Dict[str, Any]:
    proc = subprocess.run(
        [sys.executable, "-m", "core.quiz.tts"], input=json.dumps(payload), capture_output=True, text=True,
        timeout=timeout, cwd=str(BASE_DIR), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    lines = [ln for ln in proc.stdout.splitlines() if ln.startswith("{")]
    if proc.returncode != 0 or not lines:
        detail = (proc.stderr or "TTS failed").strip().splitlines()[-1][:300] if proc.stderr else "TTS failed"
        raise RuntimeError(voice_warning() or detail)
    return json.loads(lines[-1])


def list_voices() -> List[Dict[str, str]]:
    try:
        return _run({"mode": "list"}, 30)["voices"]
    except Exception:
        return []


def synthesize(items: List[Dict[str, str]], voice: str = "", rate: float = 1.0, volume: float = 1.0) -> None:
    if items:
        _run({"mode": "speak", "voice": voice, "rate": rate, "volume": volume, "items": items}, 90 + 15 * len(items))


def preview(voice: str, rate: float, path: str, text: str) -> None:
    item = {"id": "sample", "text": text, "path": path, "pad": 0.3}
    kokoro = _kokoro_cached() if not voice or voice.startswith("kokoro:") else None
    if kokoro is None:
        synthesize([item], voice, rate, 1.0)
        return
    _speak_kokoro(kokoro, {"voice": voice, "rate": rate, "volume": 1.0, "items": [item]})


def warm() -> None:
    try:
        _kokoro_cached()
    except Exception:
        pass


@functools.lru_cache(maxsize=1)
def _kokoro_cached():
    return _kokoro()


def _kokoro():
    if not (KOKORO_MODEL.exists() and KOKORO_VOICES.exists()):
        return None
    try:
        import onnxruntime as rt
        from kokoro_onnx import Kokoro
        from kokoro_onnx.session import resolve_providers
    except ImportError:
        return None
    opts = rt.SessionOptions()
    # all logical cores (E-cores and hyperthreads included) run ~2x slower than 4 threads on hybrid laptop CPUs
    opts.intra_op_num_threads = min(4, os.cpu_count() or 4)
    return Kokoro.from_session(rt.InferenceSession(str(KOKORO_MODEL), opts, providers=resolve_providers()), str(KOKORO_VOICES))


def kokoro_voice_info(vid: str) -> Dict[str, str]:
    lang, region = KOKORO_LANGS.get(vid[:1], ("en-us", "English"))
    gender = "female" if vid[1:2] == "f" else "male"
    label = vid.split("_", 1)[-1].title()
    return {"id": f"kokoro:{vid}", "name": f"{label} · {region} {gender} (natural)", "label": label, "gender": gender, "group": region,
            "languages": [lang], "engine": "kokoro"}


def _speak_kokoro(kokoro, payload: Dict[str, Any]) -> None:
    import wave
    import numpy as np
    vid = (payload.get("voice") or "").removeprefix("kokoro:") or KOKORO_DEFAULT
    if vid not in kokoro.get_voices():
        vid = KOKORO_DEFAULT
    lang = KOKORO_LANGS.get(vid[:1], ("en-us", ""))[0]
    speed = min(2.0, max(0.5, float(payload.get("rate") or 1.0)))
    volume = float(payload.get("volume") if payload.get("volume") is not None else 1.0)
    style = kokoro.get_voice_style(vid)
    partner, share = KOKORO_BLEND.get(vid, ("", 0))
    if partner in kokoro.get_voices():
        style = (1 - share) * style + share * kokoro.get_voice_style(partner)
    for item in payload.get("items") or []:
        jitter = 1 + ((zlib.crc32(item["text"].encode("utf-8")) % 9) - 4) / 200
        pace = min(2.0, max(0.5, speed * KOKORO_TONE.get(re.sub(r"\d+", "", str(item.get("id") or "")), 1.0) * jitter))
        samples, sr = kokoro.create(item["text"], voice=style, speed=pace, lang=lang, sentence_pause=0.34, clause_pause=0.14)
        samples = np.asarray(samples, dtype=np.float32)
        peak = float(np.abs(samples).max()) if len(samples) else 0.0
        samples = samples * (0.89 / peak if peak > 1e-4 else 1.0) * volume
        fade = min(len(samples) // 2, int(sr * 0.01))
        if fade:
            ramp = np.linspace(0, 1, fade, dtype=np.float32)
            samples[:fade] *= ramp
            samples[-fade:] *= ramp[::-1]
        pad = np.zeros(int(sr * float(item.get("pad") or 0)), dtype=np.float32)
        pcm = (np.clip(np.concatenate([pad, samples, pad]), -1, 1) * 32767).astype("<i2")
        Path(item["path"]).parent.mkdir(parents=True, exist_ok=True)
        with wave.open(item["path"], "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(sr)
            w.writeframes(pcm.tobytes())


def _worker() -> None:
    payload = json.loads(sys.stdin.read() or "{}")
    voice = payload.get("voice") or ""
    kokoro = _kokoro() if payload.get("mode") == "list" or not voice or voice.startswith("kokoro:") else None
    if payload.get("mode") != "list" and kokoro is not None:
        _speak_kokoro(kokoro, payload)
        print(json.dumps({"ok": True}))
        return
    import pyttsx3
    engine = pyttsx3.init()
    if payload.get("mode") == "list":
        natural = sorted(kokoro.get_voices(), key=lambda v: (v[:1] not in "ab", v != KOKORO_DEFAULT, v)) if kokoro else []
        voices = [kokoro_voice_info(v) for v in natural]
        voices += [{"id": v.id, "name": f"{v.name} (Windows)", "label": v.name.replace("Microsoft ", "").split(" - ")[0].replace(" Desktop", ""),
                    "gender": "", "group": "Windows voices", "languages": [str(x) for x in (v.languages or [])], "engine": "sapi"} for v in engine.getProperty("voices")]
        print(json.dumps({"voices": voices}))
        return
    if voice.startswith("kokoro:"):
        voice = ""
    if voice:
        engine.setProperty("voice", voice)
    engine.setProperty("rate", int(185 * float(payload.get("rate") or 1.0)))
    engine.setProperty("volume", float(payload.get("volume") if payload.get("volume") is not None else 1.0))
    for item in payload.get("items") or []:
        Path(item["path"]).parent.mkdir(parents=True, exist_ok=True)
        engine.save_to_file(item["text"], item["path"])
    engine.runAndWait()
    print(json.dumps({"ok": True}))


if __name__ == "__main__":
    _worker()
