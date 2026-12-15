import math
import re

from core.quiz.audio import narration_lines
from core.quiz.composer import QuizComposer
from core.quiz.mathquiz import generate, spoken
from core.quiz.parser import validate_quiz
from core.quiz.timeline import normalize_settings


def solve(text):
    expr = text.split(" = ?")[0]
    m = re.fullmatch(r"(\d+)x \+ (\d+) = (\d+), x", expr)
    if m:
        a, b, c = map(int, m.groups())
        return (c - b) / a
    m = re.fullmatch(r"(\d+)% of (\d+)", expr)
    if m:
        return int(m[1]) * int(m[2]) / 100
    expr = expr.replace("×", "*").replace("÷", "/").replace("²", "**2")
    expr = re.sub(r"√(\d+)", lambda g: str(math.isqrt(int(g[1]))), expr)
    return eval(expr, {"__builtins__": {}})


def test_answers_are_correct_and_options_distinct():
    for seed in range(15):
        quiz = validate_quiz(generate(60, "ramp", seed=seed))
        assert quiz["stats"]["valid"] == 60
        for q in quiz["questions"]:
            texts = [o["text"] for o in q["options"]]
            assert len(texts) == 3 and len(set(texts)) == 3 and all(int(t) >= 0 for t in texts)
            right = next(o["text"] for o in q["options"] if o["id"] == q["correctAnswer"])
            assert solve(q["question"]) == int(right), q["question"]


def test_ramp_levels_and_fixed_level():
    qs = generate(40, "ramp", seed=1)["questions"]
    assert [q["difficulty"] for q in qs[::10]] == ["easy", "medium", "hard", "expert"]
    assert len({q["question"] for q in qs}) == 40
    assert {q["difficulty"] for q in generate(10, "hard", seed=2)["questions"]} == {"hard"}


def test_math_template_levels_and_row_layout():
    quiz = validate_quiz(generate(8, "ramp", seed=3))
    c = QuizComposer(quiz, {"template": "mt_blitz", "format": "16:9", "voice": {"enabled": False}}, size=(320, 180))
    segs = [s for s in c.timeline["segments"] if s["kind"] == "question"]
    easy = c.render_frame(segs[0]["phases"]["countdown"][0] + 1).getpixel((4, 90))
    hard = c.render_frame(segs[-1]["phases"]["countdown"][0] + 1).getpixel((4, 90))
    assert easy != hard
    cards = c._qdata(0)["layout"]["cards"]
    assert len({round(y) for _, y, _, _ in cards}) == 1
    assert len({round(y) for _, y, _, _ in QuizComposer(quiz, {"template": "game_show", "format": "16:9"}, size=(320, 180))._qdata(0)["layout"]["cards"]}) == 2


def test_spoken_math():
    assert spoken("12 × 6 = ?") == "12 times 6 equals what?"
    assert spoken("3x + 5 = 20, x = ?") == "3x + 5 = 20. What is x?"
    quiz = validate_quiz(generate(1, "easy", seed=4))
    quiz["questions"][0]["question"] = "4 × 7 = ?"
    lines = narration_lines(quiz, normalize_settings({"voice": {"enabled": True}}))
    assert "times" in lines["q0"]


def test_pasted_sums():
    sample = "5 + 7\n9 - 4\n6 x 7\n56 / 8\n38 + 47\n12 x 12\n25% of 80\n3 + 4 x 5\n15²\n(8 + 2) x 7 - 15\nsqrt 144 + 9\n3x + 5 = 20, x = ? | 5"
    quiz = validate_quiz(generate(text=sample, seed=1))
    qs = quiz["questions"]
    assert quiz["stats"]["valid"] == 12 and qs[2]["question"] == "6 × 7 = ?" and qs[-1]["question"] == "3x + 5 = 20, x = ?"
    assert [q["difficulty"] for q in qs[::3]] == ["easy", "medium", "hard", "expert"]
    for q in qs:
        right = next(o["text"] for o in q["options"] if o["id"] == q["correctAnswer"])
        assert solve(q["question"]) == int(right)


def test_pasted_sums_reject_unsafe_and_inexact():
    bad = "__import__('os')\n2 ** 99999\n10 / 0\n7 / 2\nsqrt 50\nhello\n1 + | x"
    assert generate(text=bad)["questions"] == []
    assert generate(text="-3 - 4", seed=2)["questions"][0]["question"] == "-3 - 4 = ?"
