import json
import multiprocessing
import os
import shutil
import signal
import subprocess
import sys
import time
from concurrent.futures import FIRST_EXCEPTION, ProcessPoolExecutor, wait
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.config import BASE_DIR, FFMPEG_PATH
from core.quiz.oddone import clean_grid

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
PREVIEW_SHORT_SIDE = 480
PARTS_PER_WORKER = 3

GPU_ENCODERS = {
    "h264_nvenc": ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", "19", "-b:v", "0"],
    "h264_qsv": ["-c:v", "h264_qsv", "-preset", "faster", "-global_quality", "20"],
    "h264_amf": ["-c:v", "h264_amf", "-quality", "balanced", "-rc", "cqp", "-qp_i", "19", "-qp_p", "21"],
}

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
    if q.get("type") == "open":
        return not (q.get("answer") or "").strip()
    return (not q.get("correctAnswer") or q.get("correctAnswer") not in [o.get("id") for o in q.get("options") or []]
            or len(q.get("options") or []) < 2)


def missing_answers(quiz: Dict[str, Any]) -> List[int]:
    return [i + 1 for i, q in enumerate(quiz.get("questions") or []) if _broken(q)]


def preview_size(w: int, h: int) -> tuple:
    k = PREVIEW_SHORT_SIDE / min(w, h)
    pw, ph = int(w * k), int(h * k)
    return pw - pw % 2, ph - ph % 2


@lru_cache(maxsize=None)
def gpu_encoder(w: int, h: int) -> Optional[str]:
    for name, args in GPU_ENCODERS.items():
        cmd = [FFMPEG_PATH, "-v", "error", "-f", "lavfi", "-i", f"testsrc=duration=0.2:size={w}x{h}:rate=30", *args,
               "-pix_fmt", "yuv420p", "-f", "null", "-"]
        try:
            if subprocess.run(cmd, capture_output=True, timeout=15, creationflags=NO_WINDOW).returncode == 0:
                return name
        except (OSError, subprocess.SubprocessError):
            pass
    return None


def video_codec_args(settings: Dict[str, Any], w: int, h: int, preview: bool) -> tuple:
    if preview:
        return "libx264", ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "28"]
    # GPU encoding frees the CPU for frame drawing (~30% faster at 1080p) at the cost of ~2x larger files
    gpu = gpu_encoder(w, h) if settings.get("encoder", "auto") == "auto" else None
    if gpu:
        return gpu, GPU_ENCODERS[gpu]
    return "libx264", ["-c:v", "libx264", "-preset", "veryfast", "-crf", "19"]


def _init_worker(quiz, settings, assets_dir, narration, size, counter=None):
    from core.quiz.composer import QuizComposer
    _W["c"] = QuizComposer(quiz, settings, Path(assets_dir) if assets_dir else None, narration, size)
    _W["n"] = counter


def _render_part(start: int, count: int, fps: int, cmd: List[str], log: str) -> tuple:
    c, counter = _W["c"], _W["n"]
    with open(log, "wb") as err:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=err, creationflags=NO_WINDOW)
        try:
            for f in range(start, start + count):
                proc.stdin.write(c.render_frame(f / fps).tobytes())
                with counter.get_lock():
                    counter.value += 1
            proc.stdin.close()
            code = proc.wait()
        except OSError:
            if proc.poll() in (None, 0):
                proc.kill()
                raise
            code = proc.returncode
        except BaseException:
            proc.kill()
            raise
    return code, Path(log).read_bytes()[-600:].decode("utf-8", "replace")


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
            warnings.append(f"Narration voice unavailable, rendered without voice: {exc}")
            narration_files, durations = {}, {}
        if not narration_files and not warnings:
            warnings.append("Narration voice unavailable (no voice audio was produced), rendered without voice.")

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
    codec, codec_args = video_codec_args(settings, w, h, preview)
    workers = max(1, min(int(job.get("workers") or 0) or (os.cpu_count() or 2) - 2, 6))
    step = max(fps, -(-frames // (workers * PARTS_PER_WORKER)))
    parts = []
    for i, start in enumerate(range(0, frames, step)):
        path = temp / f"video{i:03d}.ts"
        cmd = [FFMPEG_PATH, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
               *codec_args, "-pix_fmt", "yuv420p", "-f", "mpegts", str(path)]
        parts.append((start, min(step, frames - start), cmd, str(temp / f"video{i:03d}.log"), path))
    counter = multiprocessing.Value("i", 0)
    started = time.time()
    with ProcessPoolExecutor(max_workers=min(workers, len(parts)), initializer=_init_worker,
                             initargs=(quiz, settings, assets_dir, durations, size, counter)) as pool:
        futs = [pool.submit(_render_part, start, n, fps, cmd, log) for start, n, cmd, log, _ in parts]
        pending = futs
        while pending:
            done, pending = wait(pending, timeout=0.5, return_when=FIRST_EXCEPTION)
            failed = next((f.exception() for f in done if f.exception()), None)
            if failed:
                for f in pending:
                    f.cancel()
                raise failed
            written = counter.value
            rate = written / max(1e-6, time.time() - started)
            q = composer.question_at(written / fps)
            emit("progress", stage="Rendering frames", progress=13 + 82 * written / frames,
                 question=(q + 1) if q is not None else (total_q if written / fps > tl["duration"] / 2 else 0),
                 total=total_q, frame=written, frames=frames, eta=round((frames - written) / max(rate, 1e-6), 1))
        results = [f.result() for f in futs]
    code, tail = next(((c, t) for c, t in results if c != 0), (0, ""))
    if code == 0:
        emit("progress", stage="Encoding video", progress=96, question=total_q, total=total_q)
        listing = temp / "video.txt"
        listing.write_text("".join("file '{}'\n".format(p.as_posix().replace("'", "'\\''")) for *_, p in parts), encoding="utf-8")
        cmd = [
            FFMPEG_PATH, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(listing), "-i", str(mix_path),
            "-map", "0:v", "-map", "1:a", "-c:v", "copy",
            "-c:a", "aac", "-b:a", "128k" if preview else "192k", "-ar", "48000",
            "-t", f"{frames / fps:.3f}", "-movflags", "+faststart", str(part),
        ]
        done_proc = subprocess.run(cmd, capture_output=True, creationflags=NO_WINDOW)
        code, tail = done_proc.returncode, done_proc.stderr[-600:].decode("utf-8", "replace")
    if code != 0:
        part.unlink(missing_ok=True)
        if codec != "libx264":
            emit("progress", stage="GPU encoder failed, retrying on CPU", progress=12, question=0, total=total_q)
            retry = run({**job, "settings": {**settings, "encoder": "cpu"}})
            retry["warnings"] = [*warnings, f"{codec} failed, rendered on CPU instead.", *retry["warnings"]]
            return retry
        raise RuntimeError(f"FFmpeg failed: {tail.strip() or code}")
    emit("progress", stage="Finalizing export", progress=99, question=total_q, total=total_q)
    os.replace(part, out_path)
    result = {"output": str(out_path), "duration": tl["duration"], "fps": fps, "width": w, "height": h,
              "frames": frames, "warnings": warnings, "render_seconds": round(time.time() - started, 1), "encoder": codec}
    if not preview:
        from core.quiz import publish
        meta = publish.metadata(quiz, settings, tl, job.get("part") or "")
        from core.quiz.templates import get_template
        brief = publish.quiz_doc(quiz, settings, {"duration": tl["duration"], "metadata": meta}, get_template(settings["template"]).label)
        out_path.with_suffix(".txt").write_text(f"{publish.metadata_text(meta)}\n\n{brief.replace(chr(13), '')}", encoding="utf-8")
        result["metadata"] = meta
        captions = publish.srt(audio.audio_events(tl, settings, narration_files), lines, durations)
        if captions:
            out_path.with_suffix(".srt").write_text(captions, encoding="utf-8")
            result["captions"] = str(out_path.with_suffix(".srt"))
    return result


def run_split(job: Dict[str, Any]) -> Dict[str, Any]:
    questions = job["quiz"].get("questions") or []
    folder = Path(job["out_path"])
    size = max(1, int(job.get("group") or 1))
    label = "Short" if job["settings"].get("split") == "multiple" else "Part"
    groups = [questions[i:i + size] for i in range(0, len(questions), size)]
    results = []
    try:
        for i, qs in enumerate(groups):
            _SPLIT.update(i=i, n=len(groups))
            sub = {**job, "quiz": {**job["quiz"], "questions": qs}, "temp_dir": str(Path(job["temp_dir"]) / f"q{i + 1}"),
                   "out_path": str(folder / (f"{label} {i + 1:02d}.mp4" if size > 1 else f"Q{i + 1:02d}.mp4"))}
            if size > 1:
                if label == "Part":
                    base = job["settings"].get("intro_title") or job["quiz"].get("title") or "Quiz"
                    sub["settings"] = {**job["settings"], "intro_title": f"{base} · {label} {i + 1}"}
                sub["part"] = f"{label} {i + 1} of {len(groups)}"
            results.append(run(sub))
    finally:
        _SPLIT.clear()
    first = results[0]
    return {"output": str(folder), "files": [r["output"] for r in results], "duration": sum(r["duration"] for r in results),
            "fps": first["fps"], "width": first["width"], "height": first["height"],
            "warnings": sorted({w for r in results for w in r["warnings"]}),
            "metadata": [r["metadata"] for r in results if r.get("metadata")], "captions": [r["captions"] for r in results if r.get("captions")]}


def start_process(job_path: Path) -> subprocess.Popen:
    return subprocess.Popen(
        [sys.executable, "-m", "core.quiz.render", str(job_path)], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        cwd=str(BASE_DIR), creationflags=NO_WINDOW, text=True, encoding="utf-8", errors="replace",
        start_new_session=os.name != "nt",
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
        return
    # Render runs in its own session, so signalling the group also stops the
    # frame workers and their FFmpeg children, not just the parent.
    try:
        pgid = os.getpgid(proc.pid)
    except OSError:
        proc.kill()
        return
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(pgid, sig)
        except OSError:
            return
        try:
            proc.wait(timeout=3)
            return
        except subprocess.TimeoutExpired:
            continue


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
