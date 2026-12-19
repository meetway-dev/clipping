from core.quiz.audio import narration_lines
from core.quiz.composer import QuizComposer
from core.quiz.parser import validate_quiz
from core.quiz.render import missing_answers
from core.quiz.timeline import normalize_settings
from core.quiz.wordguess import generate


def test_generate_masks_and_ramps():
    quiz = validate_quiz(generate(20, "ramp", "mixed", seed=1))
    qs = quiz["questions"]
    assert quiz["stats"]["valid"] == 20 and missing_answers(quiz) == []
    assert qs[0]["difficulty"] == "easy" and qs[-1]["difficulty"] == "expert"
    for q in qs:
        shown = q["question"].split(":", 1)[1].split()
        assert len(shown) == len(q["answer"]) and "_" in shown
        assert any(c != "_" for c in shown)
        assert all(s in ("_", a) for s, a in zip(shown, q["answer"]))


def test_custom_words_and_bad_input():
    quiz = generate(5, "easy", "mixed", "apple | fruit\nhello\n123\nx\n")
    assert [q["answer"] for q in quiz["questions"]] == ["APPLE", "HELLO"]
    assert quiz["questions"][0]["question"].startswith("Guess the fruit:")
    assert generate(5, "easy", "mixed", "123\n")["questions"] == []


def test_narration_and_frames():
    quiz = validate_quiz(generate(2, "medium", "fruits", seed=2))
    lines = narration_lines(quiz, normalize_settings({}))
    assert "_" not in lines["q0"] and "blank" not in lines["q0"]
    assert "blank" in narration_lines(quiz, normalize_settings({"voice": {"spell_masked": True}}))["q0"]
    c = QuizComposer(quiz, {"voice": {"enabled": False}}, size=(270, 480))
    seg = next(s for s in c.timeline["segments"] if s["kind"] == "question")
    before = c.render_frame(seg["phases"]["countdown"][0] + 1)
    after = c.render_frame(seg["phases"]["reveal"][0] + 0.8)
    assert before.size == (270, 480) and before.tobytes() != after.tobytes()


def test_puzzle_parses_mask_and_rejects_mismatch():
    from core.quiz.wordguess import puzzle
    p = puzzle({"type": "open", "question": "Guess the greeting: H _ L L O / W _ R L D", "answer": "Hello World"})
    assert p["prompt"] == "Guess the greeting" and p["cells"][5] is None
    assert [c[1] for c in p["cells"] if c][:2] == [False, True]
    assert puzzle({"type": "open", "question": "Guess: A _ X", "answer": "APE"}) is None
    assert puzzle({"type": "open", "question": "Capital of France?", "answer": "Paris"}) is None


def test_word_templates_draw_tiles_only_for_word_pack():
    quiz = validate_quiz(generate(1, "easy", "mixed", "hello world | greeting"))
    word = QuizComposer(quiz, {"template": "wg_neon", "voice": {"enabled": False}}, size=(270, 480))
    data = word._qdata(0)
    assert len(data["word"]) == 10 and len({round(y) for _, y, _, _ in data["word"]}) == 2
    seg = next(s for s in word.timeline["segments"] if s["kind"] == "question")
    assert word.render_frame(seg["phases"]["countdown"][0] + 1).tobytes() != word.render_frame(seg["phases"]["reveal"][0] + 1).tobytes()
    assert "word" not in QuizComposer(quiz, {"template": "game_show", "voice": {"enabled": False}}, size=(270, 480))._qdata(0)


def test_stickman_shows_on_word_puzzles(monkeypatch):
    quiz = validate_quiz(generate(2, "easy", "fruits", seed=2))
    c = QuizComposer(quiz, {"template": "wg_tiles", "format": "9:16", "stickman": {"enabled": True}}, size=(180, 320))
    seg = next(s for s in c.timeline["segments"] if s["kind"] == "question")
    assert seg["stickman"] and len(c._qdata(0)["layout"]["cards"]) == 1
    calls = []
    monkeypatch.setattr(c, "_stickman", lambda *a: calls.append(a))
    c.render_frame(seg["phases"]["reveal"][0] + 0.5)
    assert calls


def test_word_puzzle_narration_hosts_instead_of_spelling():
    from core.quiz.audio import narration_lines
    from core.quiz.timeline import normalize_settings
    quiz = {"title": "Animals", "questions": [{"type": "open", "question": "Guess the animal: C _ M E L", "answer": "CAMEL", "options": []} for _ in range(10)]}
    lines = narration_lines(quiz, normalize_settings({"template": "wl_crimson", "split": "multiple", "shorts_size": 10}))
    assert lines["q1"] == "Second one." and lines["a0"] == "Camel!" and "blank" not in " ".join(lines.values())
    assert "real test" in lines["q0"] and lines["q0"].endswith("First one.")
    assert lines["q9"] == "And are you ready for the very last one? Last one." and "Like the video" in lines["a2"]
    spelled = narration_lines(quiz, normalize_settings({"split": "multiple", "shorts_size": 10, "voice": {"spell_masked": True, "engage": False}}))
    assert "blank" in spelled["q1"] and "real test" not in spelled["q0"] and "Like" not in spelled["a2"]
