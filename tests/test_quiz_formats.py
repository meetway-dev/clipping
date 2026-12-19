from PIL import Image

from core.quiz.audio import narration_lines
from core.quiz.composer import QuizComposer
from core.quiz.oddone import clean_grid, generate
from core.quiz.parser import parse_quiz_text, validate_quiz
from core.quiz.render import missing_answers
from core.quiz.timeline import normalize_settings

OPEN = {"type": "open", "question": "What has keys but can't open locks?", "answer": "A piano"}


def test_parser_reads_true_false_and_open_without_llm():
    text = "1. The Sun is a star.\nAnswer: true\n2. What has keys but can't open locks?\nAnswer: A piano\n"
    quiz = parse_quiz_text(text, llm=lambda p: (_ for _ in ()).throw(AssertionError("LLM must not be called")))
    tf, op = quiz["questions"]
    assert [o["text"] for o in tf["options"]] == ["True", "False"] and tf["correctAnswer"] == "A"
    assert op["type"] == "open" and op["answer"] == "A piano" and op["validationStatus"] == "valid"


def test_open_needs_answer():
    quiz = validate_quiz({"questions": [{**OPEN, "answer": " "}]})
    assert quiz["questions"][0]["validationStatus"] == "invalid" and "Type the answer." in quiz["questions"][0]["issues"]
    assert missing_answers(quiz) == [1]
    assert missing_answers(validate_quiz({"questions": [OPEN]})) == []


def test_open_narration_and_reveal_frames():
    quiz = validate_quiz({"questions": [OPEN]})
    lines = narration_lines(quiz, normalize_settings({}))
    assert lines["a0"] == "The answer is: A piano."
    es = narration_lines(quiz, normalize_settings({"voice": {"voice": "kokoro:ef_dora"}}))
    assert es["a0"] == "La respuesta es: A piano."
    c = QuizComposer(quiz, {"voice": {"enabled": False}}, size=(270, 480))
    P = next(s for s in c.timeline["segments"] if s["kind"] == "question")["phases"]
    assert c.render_frame(P["countdown"][0] + 1).tobytes() != c.render_frame(P["reveal"][0] + 0.8).tobytes()
    assert c._qdata(0)["badge"] is not None


def test_image_reveal_hides_until_reveal(tmp_path):
    Image.linear_gradient("L").resize((400, 300)).convert("RGB").save(tmp_path / "p.png")
    base = {"question": "What?", "image": "p.png", "options": [{"id": "A", "text": "a"}, {"id": "B", "text": "b"}], "correctAnswer": "A"}
    plain = QuizComposer({"questions": [base]}, {"voice": {"enabled": False}}, tmp_path, size=(270, 480))
    for mode in ("zoom", "blur"):
        c = QuizComposer({"questions": [{**base, "imageReveal": mode}]}, {"voice": {"enabled": False}}, tmp_path, size=(270, 480))
        img = c._qdata(0)["image"]
        assert c._image_reveal(img, mode, 0.3).tobytes() != img.tobytes()
        assert c._image_reveal(img, mode, 1.0) is img
        P = next(s for s in c.timeline["segments"] if s["kind"] == "question")["phases"]
        t = P["reveal"][0] + 0.5
        assert c.render_frame(t).tobytes() == plain.render_frame(t).tobytes()


def test_colour_shade_grids():
    quiz = validate_quiz(generate(8, "ramp", "colors", seed=1))
    g = quiz["questions"][0]["grid"]
    assert g["base"].startswith("#") and len(g["odd"]) == 7 and g["base"] != g["odd"]
    assert all(q["validationStatus"] == "valid" for q in quiz["questions"])
    assert clean_grid({**g, "odd": g["base"].lower()}) is None
    assert "odd shade" in narration_lines(quiz, normalize_settings({}))["a0"]
    c = QuizComposer(quiz, {"voice": {"enabled": False}}, size=(270, 480))
    P = next(s for s in c.timeline["segments"] if s["kind"] == "question")["phases"]
    assert c.render_frame(P["countdown"][0] + 1).tobytes() != c.render_frame(P["reveal"][0] + 0.8).tobytes()


def test_narration_reads_symbols_like_speech():
    from core.quiz.audio import humanize
    assert humanize("ONLY 1% GET 40/40! 👇") == "Only 1 percent get 40 out of 40!"
    assert humanize("What is 1/2 of 10?") == "What is one half of 10?"
    assert humanize("Cats vs. dogs & #1 at 25°C for $5") == "Cats versus dogs and number 1 at 25 degrees Celsius for 5 dollars"
    assert humanize("Born on 12/25/2026, NASA said.") == "Born on 12/25/2026, NASA said."
    assert humanize("Solo 10/10", "es") == "Solo 10 de 10"
    quiz = validate_quiz({"title": "QUIZ", "questions": [{"question": "Who scored 10/10?", "options": [{"id": "A", "text": "Me"}, {"id": "B", "text": "You"}], "correctAnswer": "A"}]})
    assert "10 out of 10" in narration_lines(quiz, normalize_settings({"voice": {"enabled": True}}))["q0"]


def test_whiteboard_side_list_layout():
    from core.quiz.composer import compute_layout
    L = compute_layout(1280, 720, 3, True, side_list=True)
    assert len({round(c[0]) for c in L["cards"]}) == 1
    assert L["image"][0] > max(c[0] + c[2] / 2 for c in L["cards"])
    assert compute_layout(720, 1280, 3, True, side_list=True) == compute_layout(720, 1280, 3, True)
    q = {"question": "Which organ pumps blood?", "options": [{"id": "A", "text": "Heart"}, {"id": "B", "text": "Liver"}], "correctAnswer": "A"}
    for size in ((320, 180), (180, 320)):
        c = QuizComposer({"questions": [q]}, {"template": "whiteboard", "voice": {"enabled": False}}, size=size)
        seg = next(s for s in c.timeline["segments"] if "phases" in s)
        c.render_frame(seg["phases"]["reveal"][0] + 0.5)
