import json
import re
import subprocess
from pathlib import Path

from core.config import FFMPEG_PATH
from core.quiz.render import cleanup, kill_tree, missing_answers, start_process

QUIZ = {"title": "Render test", "questions": [
    {"question": "Which planet is red?", "options": [{"id": "A", "text": "Earth"}, {"id": "B", "text": "Mars"}, {"id": "C", "text": "Venus"}], "correctAnswer": "B", "explanation": "Iron oxide."},
    {"question": "Largest ocean?", "options": [{"id": "A", "text": "Atlantic"}, {"id": "B", "text": "Pacific"}, {"id": "C", "text": "Indian"}, {"id": "D", "text": "Arctic"}], "correctAnswer": "B", "explanation": ""},
]}
FAST = {"format": "1:1", "resolution": 720, "fps": 24, "template": "neon",
        "timing": {"intro": 0.5, "entrance": 0.4, "read": 0.2, "countdown": 3, "reveal": 1, "explanation": 2, "transition": 0.3, "outro": 0.5},
        "audio": {"music": "none", "sfx": True, "tick": True}, "voice": {"enabled": False}}


def _job(tmp_path, settings, quiz=QUIZ):
    job = {"quiz": quiz, "settings": settings, "assets_dir": "", "temp_dir": str(tmp_path / "work"),
           "out_path": str(tmp_path / "out" / "quiz.mp4"), "preview": True, "workers": 2}
    path = tmp_path / "job.json"
    path.write_text(json.dumps(job), encoding="utf-8")
    return job, path


def _events(proc):
    out, err = proc.communicate(timeout=300)
    return [json.loads(l) for l in out.splitlines() if l.startswith("{")], err


def _probe(path):
    info = subprocess.run([FFMPEG_PATH, "-hide_banner", "-i", str(path)], capture_output=True, text=True).stderr
    h, m, s = re.search(r"Duration: (\d+):(\d+):([\d.]+)", info).groups()
    return info, int(h) * 3600 + int(m) * 60 + float(s)


def test_real_render_produces_h264_aac_with_exact_duration(tmp_path):
    job, path = _job(tmp_path, FAST)
    events, err = _events(start_process(path))
    done = [e for e in events if e["event"] == "done"]
    assert done, (events, err)
    progress = [e["progress"] for e in events if e["event"] == "progress"]
    assert progress == sorted(progress) and progress[-1] >= 99
    assert any(e.get("stage") == "Rendering frames" and e.get("question") for e in events)
    info, duration = _probe(job["out_path"])
    assert "Video: h264" in info and "Audio: aac" in info and "480x480" in info
    assert abs(duration - done[0]["duration"]) < 0.15
    assert not Path(job["temp_dir"]).exists()


def test_voice_render_or_graceful_skip(tmp_path):
    settings = dict(FAST, voice={"enabled": True, "read_question": False, "read_explanation": False})
    job, path = _job(tmp_path, settings)
    events, err = _events(start_process(path))
    done = [e for e in events if e["event"] == "done"]
    assert done, (events, err)
    assert Path(job["out_path"]).is_file()


def test_render_refuses_unconfirmed_quiz(tmp_path):
    bad = {"questions": [dict(QUIZ["questions"][0], correctAnswer=None)]}
    assert missing_answers(bad) == [1]
    job, path = _job(tmp_path, FAST, bad)
    events, _ = _events(start_process(path))
    assert events[-1]["event"] == "error" and "correct answer" in events[-1]["message"]
    assert not Path(job["out_path"]).exists()


def test_cancel_kills_render_and_leaves_no_files(tmp_path):
    settings = dict(FAST, timing=dict(FAST["timing"], countdown=30, explanation=10))
    job, path = _job(tmp_path, settings)
    proc = start_process(path)
    for line in proc.stdout:
        if '"Rendering frames"' in line:
            break
    kill_tree(proc)
    proc.wait(timeout=30)
    cleanup(job)
    assert not Path(job["out_path"]).exists()
    assert not Path(job["out_path"]).with_name("quiz.part.mp4").exists()
    assert not Path(job["temp_dir"]).exists()


def test_split_renders_one_video_per_question(tmp_path):
    from core.quiz.timeline import normalize_settings
    assert normalize_settings({"format": "16:9", "split": "multiple"})["split"] == "single"
    job, path = _job(tmp_path, {**FAST, "format": "9:16", "split": "multiple"})
    job.update(split=True, out_path=str(tmp_path / "out" / "quiz"))
    path.write_text(json.dumps(job), encoding="utf-8")
    events, err = _events(start_process(path))
    done = [e for e in events if e["event"] == "done"]
    assert done, err
    files = done[0]["files"]
    assert [Path(f).name for f in files] == ["Q01.mp4", "Q02.mp4"] and all(Path(f).stat().st_size > 1000 for f in files)
    assert max(e["progress"] for e in events if e["event"] == "progress") <= 100


def test_text_overflow_flags_only_long_text():
    from core.quiz.composer import QuizComposer
    long = " ".join(["supercalifragilistic"] * 60)
    quiz = {"questions": [
        {"question": "Short?", "options": [{"id": "A", "text": "yes"}, {"id": "B", "text": "no"}], "correctAnswer": "A"},
        {"question": "Short?", "options": [{"id": "A", "text": "yes"}, {"id": "B", "text": long}], "correctAnswer": "A", "explanation": long * 3},
    ]}
    issues = QuizComposer(quiz, {"format": "9:16"}, size=(270, 480)).text_overflow()
    assert [o["index"] for o in issues] == [1]
    assert "Option B" in issues[0]["parts"] and "Explanation" in issues[0]["parts"]


def test_encoder_choice(monkeypatch):
    from core.quiz import render as R
    from core.quiz.timeline import normalize_settings
    monkeypatch.setattr(R, "gpu_encoder", lambda w, h: "h264_nvenc")
    s = normalize_settings({"encoder": "bogus"})
    assert s["encoder"] == "auto"
    assert R.video_codec_args(s, 2160, 3840, False)[0] == "h264_nvenc"
    assert R.video_codec_args(s, 1080, 1920, False)[0] == "h264_nvenc"
    assert R.video_codec_args(s, 2160, 3840, True)[0] == "libx264"
    assert R.video_codec_args({**s, "encoder": "cpu"}, 2160, 3840, False)[0] == "libx264"


def test_full_blur_is_reused_within_a_question():
    from core.quiz.composer import QuizComposer
    quiz = {"questions": [{"question": "Q?", "options": [{"id": "A", "text": "a"}, {"id": "B", "text": "b"}], "correctAnswer": "A", "explanation": "Because."}]}
    c = QuizComposer(quiz, {"voice": {"enabled": False}}, size=(270, 480))
    ex = c.timeline["segments"][1]["phases"]["explanation"]
    c.render_frame(ex[0] + 1.0)
    first = c._cache["blur"][1]
    c.render_frame(ex[0] + 1.5)
    assert c._cache["blur"][1] is first
