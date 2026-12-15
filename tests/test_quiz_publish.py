from core.quiz import render as R
from core.quiz.audio import audio_events, narration_lines
from core.quiz.publish import chapters, metadata, metadata_text, quiz_doc, srt
from core.quiz.timeline import build_timeline, normalize_settings

Q = {"question": "Which planet is red?", "options": [{"id": "A", "text": "Mars"}, {"id": "B", "text": "Venus"}], "correctAnswer": "A"}


def quiz(n, title="Space Quiz"):
    return {"title": title, "questions": [dict(Q) for _ in range(n)]}


def test_chapters_start_at_zero_and_merge_short_parts():
    tl = build_timeline(quiz(3), normalize_settings({}))
    ch = chapters(tl)
    assert [c["label"] for c in ch] == ["Question 1", "Question 2", "Question 3"]
    assert ch[0]["start"] == 0 and all(b["start"] - a["start"] >= 10 for a, b in zip(ch, ch[1:]))
    assert chapters(build_timeline(quiz(2), normalize_settings({}))) == []


def test_metadata_title_tags_and_chapters():
    s = normalize_settings({"format": "16:9"})
    meta = metadata(quiz(3), s, build_timeline(quiz(3), s), "Part 2 of 4")
    assert meta["title"] == "Space Quiz (Part 2 of 4) | 3 Questions Quiz"
    assert "0:00 Question 1" in meta["description"] and "#shorts" not in meta["description"]
    assert "space" in meta["tags"]
    assert metadata_text(meta).startswith("TITLE\nSpace Quiz")
    short = normalize_settings({})
    assert "#shorts" in metadata(quiz(3), short, build_timeline(quiz(3), short))["description"]


def test_srt_follows_voice_events():
    s = normalize_settings({"voice": {"enabled": True}, "hook": False})
    q = quiz(1)
    lines = narration_lines(q, s)
    durs = {k: 2.0 for k in lines}
    tl = build_timeline(q, s, durs)
    out = srt(audio_events(tl, s, {k: None for k in lines}), lines, durs)
    blocks = [b for b in out.strip().split("\n\n") if b]
    assert blocks[0].startswith("1\n00:00:00,300 --> ")
    assert any("Which planet is red?" in b or "planet is red?" in b for b in blocks)
    assert srt([], lines, durs) == ""


def test_series_settings_and_grouping(monkeypatch, tmp_path):
    assert normalize_settings({"split": "series", "format": "16:9", "series_size": 1})["series_size"] == 2
    assert normalize_settings({"split": "multiple", "format": "16:9"})["split"] == "single"
    assert normalize_settings({"split": "series", "format": "16:9"})["split"] == "series"
    seen = []

    def fake_run(job):
        seen.append(job)
        return {"output": job["out_path"], "duration": 1.0, "fps": 30, "width": 2, "height": 2, "warnings": [], "metadata": {"title": job.get("part", "")}}
    monkeypatch.setattr(R, "run", fake_run)
    job = {"quiz": quiz(5), "settings": normalize_settings({"split": "series", "series_size": 2}), "out_path": str(tmp_path / "out"),
           "temp_dir": str(tmp_path / "t"), "group": 2}
    res = R.run_split(job)
    assert [len(j["quiz"]["questions"]) for j in seen] == [2, 2, 1]
    assert [j["part"] for j in seen] == ["Part 1 of 3", "Part 2 of 3", "Part 3 of 3"]
    assert seen[1]["settings"]["intro_title"] == "Space Quiz · Part 2" and res["files"][2].endswith("Part 03.mp4")
    assert [m["title"] for m in res["metadata"]] == ["Part 1 of 3", "Part 2 of 3", "Part 3 of 3"]


def test_quiz_doc_lists_every_question_answer_and_skips_empty_fields():
    qz = {"title": "Space Quiz", "questions": [
        {**Q, "explanation": "Iron oxide.", "difficulty": "easy"},
        {"type": "open", "question": "Closest star?", "answer": "The Sun"},
        {"question": "Odd one out", "grid": {"row": 1, "col": 2}},
    ]}
    s = normalize_settings({"channel_name": ""})
    tl = build_timeline(qz, s)
    doc = quiz_doc(qz, s, {"duration": tl["duration"], "metadata": metadata(qz, s, tl)}, "Neon Trivia")
    assert "\r\n" in doc and "Channel:" not in doc and "\r\n\r\n\r\n" not in doc
    for part in ("1. Which planet is red?", "   A) Mars", "Answer: A) Mars", "Why: Iron oxide.", "Answer: The Sun", "Answer: Row 2, Column 3", "Visual style: Neon Trivia"):
        assert part in doc
    assert "QuizVerse" in quiz_doc(qz, normalize_settings({}), {"duration": 30})


def test_each_short_gets_its_own_title_and_questions():
    s = normalize_settings({"split": "multiple", "shorts_size": 2})
    a = {"title": "GK", "questions": [dict(Q), {**Q, "question": "Biggest ocean?"}]}
    b = {"title": "GK", "questions": [{**Q, "question": "Fastest animal?"}]}
    ma, mb = metadata(a, s, build_timeline(a, s)), metadata(b, s, build_timeline(b, s))
    assert ma["title"].startswith("Which planet is red? +1 More") and mb["title"] == "Fastest animal? 🤔"
    assert "Q2: Biggest ocean?" in ma["description"] and "Biggest ocean?" not in mb["description"]
    doc = quiz_doc(b, s, {"duration": 20, "metadata": mb})
    assert "Fastest animal?" in doc and "Answer: A) Mars" in doc
