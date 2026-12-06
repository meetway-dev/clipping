from core.quiz.thumbnail import ai_copy, render_thumbnail
from core.quiz.timeline import normalize_settings

QUIZ = {"title": "World Capitals", "questions": [
    {"question": "Capital of Australia?", "options": [{"id": "A", "text": "Sydney"}, {"id": "B", "text": "Canberra"}], "correctAnswer": "B"}] * 3}


def test_ai_copy_cleans_llm_output_and_falls_back():
    out = ai_copy(QUIZ, llm=lambda p: {"headline": "**can you** beat this?", "subline": "", "badge": "hard mode"})
    assert out == {"headline": "CAN YOU BEAT THIS?", "subline": "WORLD CAPITALS", "badge": "HARD MODE"}
    assert ai_copy(QUIZ, llm=lambda p: 1 / 0)["headline"] == "ONLY 1% GET 3/3"


def test_thumbnail_settings_and_render_sizes():
    s = normalize_settings({"thumbnail": {"enabled": 0, "headline": "x" * 200, "bogus": 1}})
    assert s["thumbnail"] == {"enabled": False, "headline": "x" * 80, "subline": "", "badge": ""}
    for fmt, size in (("9:16", (360, 640)), ("16:9", (360, 202)), ("1:1", (360, 360))):
        assert render_thumbnail(QUIZ, {"format": fmt}, None, 360).size == size
    for fmt, size in (("9:16", (1080, 1920)), ("16:9", (1280, 720)), ("1:1", (1080, 1080))):
        assert render_thumbnail(QUIZ, {"format": fmt, "resolution": 2160}).size == size
