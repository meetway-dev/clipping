import json
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.config import BASE_DIR, FFMPEG_PATH
from core.quiz.oddone import clean_grid

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
PREVIEW_SHORT_SIDE = 480
CHUNK = 6

_W: Dict[str, Any] = {}
_SPLIT: Dict[str, Any] = {}


def emit(event: str, **data: Any) -> None:
    if _SPLIT and event == "progress":
        i, n = _SPLIT["i"], _SPLIT["n"]
        data.update(progress=(i + data.get("progress", 0) / 100) * 100 / n, question=i + 1, total=n,
                    stage=f"Video {i + 1} of {n}: {data.get('stage', '')}")
    print(json.dumps({"event": event, **data}), flush=True)


def _broken(q: Dict[str, Any]) -> bool:
    if not (q.get("question") or "").strip():
        return True
    if "grid" in q:
        return clean_grid(q["grid"]) is None
    return (not q.get("correctAnswer") or q.get("correctAnswer") not in [o.get("id") for o in q.get("options") or []]
            or len(q.get("options") or []) < 2)


def missing_answers(quiz: Dict[str, Any]) -> List[int]:
    return [i + 1 for i, q in enumerate(quiz.get("questions") or []) if _broken(q)]


def preview_size(w: int, h: int) -> tuple:
    k = PREVIEW_SHORT_SIDE / min(w, h)
    pw, ph = int(w * k), int(h * k)
    return pw - pw % 2, ph - ph % 2


def _init_worker(quiz, settings, assets_dir, narration, size):
    from core.quiz.composer import QuizComposer
    _W["c"] = QuizComposer(quiz, settings, Path(assets_dir) if assets_dir else None, narration, size)


def _render_chunk(start: int, count: int, fps: int) -> bytes:
    c = _W["c"]
    return b"".join(c.render_frame(f / fps).tobytes() for f in range(start, start + count))


def run(job: Dict[str, Any]) -> Dict[str, Any]:
    from core.bgm_manager import BGMManager
    from core.quiz import audio, tts
    from core.quiz.composer import QuizComposer
    from core.quiz.timeline import frame_size, normalize_settings

    quiz = job["quiz"]
    settings = normalize_settings(job["settings"])
    assets_dir = job.get("assets_dir") or ""
    temp = Path(job["temp_dir"])
    out_path = Path(job["out_path"])
    preview = bool(job.get("preview"))
    warnings: List[str] = []
    temp.mkdir(parents=True, exist_ok=True)

    bad = missing_answers(quiz)
    if bad:
        raise ValueError(f"Questions {', '.join(map(str, bad[:10]))} need a question, 2+ options and a correct answer.")
    total_q = len(quiz.get("questions") or [])
    if not total_q:
        raise ValueError("The quiz has no questions.")

    emit("progress", stage="Preparing quiz", progress=1, question=0, total=total_q)
    narration_files: Dict[str, Path] = {}
    durations: Dict[str, float] = {}
    lines = audio.narration_lines(quiz, settings)
    if lines:
        emit("progress", stage="Generating narration", progress=2, question=0, total=total_q, detail=f"{len(lines)} voice lines")
        items = [{"id": k, "text": v, "path": str(temp / "voice" / f"{k}.wav")} for k, v in lines.items()]
        try:
            for i in range(0, len(items), 40):
                tts.synthesize(items[i:i + 40], settings["voice"]["voice"], settings["voice"]["rate"], 1.0)
                emit("progress", stage="Generating narration", progress=2 + 8 * min(1, (i + 40) / len(items)), question=0, total=total_q)
            for it in items:
                p = Path(it["path"])
                if p.is_file() and p.stat().st_size > 100:
                    narration_files[it["id"]] = p
                    durations[it["id"]] = audio.wav_duration(p)
        except Exception as exc:
            warnings.append(f"Voice skipped: {exc}")
            narration_files, durations = {}, {}

    full_w, full_h = frame_size(settings)
    size = preview_size(full_w, full_h) if preview else (full_w, full_h)
    composer = QuizComposer(quiz, settings, Path(assets_dir) if assets_dir else None, durations, size)
    tl = composer.timeline
    fps = tl["fps"]
    frames = tl["frames"]

    emit("progress", stage="Mixing audio", progress=11, question=0, total=total_q)
    music = None
    if settings["audio"]["music"] not in ("", "none"):
        music = BGMManager.get_track_path(settings["audio"]["music"])
        if music is None:
            warnings.append("Music track not found, rendered without music.")
    mix_path = temp / "mix.wav"
    audio.mix(tl, settings, narration_files, mix_path, music)

    part = out_path.with_name(out_path.stem + ".part.mp4")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    w, h = size
    cmd = [
        FFMPEG_PATH, "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
        "-i", str(mix_path),
        "-map", "0:v", "-map", "1:a",
        "-c:v", "libx264", "-preset", "ultrafast" if preview else "veryfast", "-crf", "28" if preview else "19",
        "-pix_fmt", "yuv420p", "-r", str(fps),
        "-c:a", "aac", "-b:a", "128k" if preview else "192k", "-ar", "48000",
        "-t", f"{frames / fps:.3f}", "-movflags", "+faststart", str(part),
    ]
    err_log = open(temp / "ffmpeg.log", "wb")
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=err_log, creationflags=NO_WINDOW)
    workers = max(1, min(int(job.get("workers") or 0) or (os.cpu_count() or 2) - 2, 6))
    started = time.time()
    try:
        with ProcessPoolExecutor(max_workers=workers, initializer=_init_worker,
                                 initargs=(quiz, settings, assets_dir, durations, size)) as pool:
            pending = []
            next_frame = 0
            written = 0
            last_emit = 0.0
            while written < frames:
                while next_frame < frames and len(pending) < workers * 3:
                    n = min(CHUNK, frames - next_frame)
                    pending.append((next_frame, n, pool.submit(_render_chunk, next_frame, n, fps)))
                    next_frame += n
                start, n, fut = pending.pop(0)
                proc.stdin.write(fut.result())
                written += n
                now = time.time()
                if now - last_emit > 0.5 or written >= frames:
                    last_emit = now
                    rate = written / max(1e-6, now - started)
                    q = composer.question_at(written / fps)
                    emit("progress", stage="Rendering frames", progress=13 + 82 * written / frames,
                         question=(q + 1) if q is not None else (total_q if written / fps > tl["duration"] / 2 else 0),
                         total=total_q, frame=written, frames=frames, eta=round((frames - written) / max(rate, 1e-6), 1))
        emit("progress", stage="Encoding video", progress=96, question=total_q, total=total_q)
        proc.stdin.close()
        code = proc.wait()
    except BaseException:
        proc.kill()
        raise
    finally:
        err_log.close()
    if code != 0:
        tail = (temp / "ffmpeg.log").read_bytes()[-600:].decode("utf-8", "replace")
        part.unlink(missing_ok=True)
        raise RuntimeError(f"FFmpeg failed: {tail.strip() or code}")
    emit("progress", stage="Finalizing export", progress=99, question=total_q, total=total_q)
    os.replace(part, out_path)
    return {"output": str(out_path), "duration": tl["duration"], "fps": fps, "width": w, "height": h,
            "frames": frames, "warnings": warnings, "render_seconds": round(time.time() - started, 1)}


def run_split(job: Dict[str, Any]) -> Dict[str, Any]:
    questions = job["quiz"].get("questions") or []
    folder = Path(job["out_path"])
    results = []
    try:
        for i, q in enumerate(questions):
            _SPLIT.update(i=i, n=len(questions))
            results.append(run({**job, "quiz": {**job["quiz"], "questions": [q]},
                                "out_path": str(folder / f"Q{i + 1:02d}.mp4"), "temp_dir": str(Path(job["temp_dir"]) / f"q{i + 1}")}))
    finally:
        _SPLIT.clear()
    first = results[0]
    return {"output": str(folder), "files": [r["output"] for r in results], "duration": sum(r["duration"] for r in results),
            "fps": first["fps"], "width": first["width"], "height": first["height"],
            "warnings": sorted({w for r in results for w in r["warnings"]})}


def start_process(job_path: Path) -> subprocess.Popen:
    return subprocess.Popen(
        [sys.executable, "-m", "core.quiz.render", str(job_path)], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        cwd=str(BASE_DIR), creationflags=NO_WINDOW, text=True, encoding="utf-8", errors="replace",
    )


def cleanup(job: Dict[str, Any]) -> None:
    shutil.rmtree(job["temp_dir"], ignore_errors=True)
    out = Path(job["out_path"])
    for part in (out.glob("*.part.mp4") if job.get("split") else [out.with_name(out.stem + ".part.mp4")]):
        part.unlink(missing_ok=True)


def kill_tree(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, creationflags=NO_WINDOW)
    else:
        proc.kill()


def main(job_path: str) -> int:
    job = json.loads(Path(job_path).read_text(encoding="utf-8"))
    temp = Path(job["temp_dir"])
    try:
        result = run_split(job) if job.get("split") else run(job)
        emit("done", **result)
        return 0
    except Exception as exc:
        emit("error", message=str(exc)[:800])
        return 1
    finally:
        shutil.rmtree(temp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
