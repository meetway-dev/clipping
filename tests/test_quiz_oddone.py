from core.quiz.audio import narration_lines
from core.quiz.composer import QuizComposer
from core.quiz.oddone import generate
from core.quiz.parser import validate_quiz
from core.quiz.render import missing_answers
from core.quiz.timeline import normalize_settings


def test_generate_is_valid_and_ramps():
    quiz = validate_quiz(generate(20, "ramp", "mixed", seed=1))
    qs = quiz["questions"]
    assert quiz["stats"]["valid"] == 20
    assert missing_answers(quiz) == []
    assert qs[0]["difficulty"] == "easy" and qs[-1]["difficulty"] == "expert"
    for q in qs:
        g = q["grid"]
        assert g["base"] != g["odd"] and 0 <= g["row"] < g["rows"] and 0 <= g["col"] < g["cols"]


def test_broken_grid_is_invalid():
    quiz = validate_quiz({"questions": [{"question": "Find it", "grid": {"rows": 3, "cols": 3, "base": "8", "odd": "8", "row": 0, "col": 0}}]})
    assert quiz["questions"][0]["validationStatus"] == "invalid"
    assert missing_answers(quiz) == [1]


def test_narration_and_frames():
    quiz = validate_quiz(generate(2, "hard", "numbers", seed=2))
    lines = narration_lines(quiz, normalize_settings({}))
    assert "Row" in lines["a0"]
    c = QuizComposer(quiz, {"voice": {"enabled": False}}, size=(270, 480))
    seg = next(s for s in c.timeline["segments"] if s["kind"] == "question")
    before = c.render_frame(seg["phases"]["countdown"][0] + 1)
    after = c.render_frame(seg["phases"]["reveal"][0] + 0.8)
    assert before.size == (270, 480) and before.tobytes() != after.tobytes()
