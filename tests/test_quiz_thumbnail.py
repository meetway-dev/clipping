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
    assert s["thumbnail"] == {"enabled": False, "headline": "x" * 80, "subline": "", "badge": "", "style": "viral_yellow", "headline_color": ""}
    s = normalize_settings({"thumbnail": {"style": "red_alert", "headline_color": "#0a1f44"}})
    assert (s["thumbnail"]["style"], s["thumbnail"]["headline_color"]) == ("red_alert", "#0A1F44")
    s = normalize_settings({"thumbnail": {"style": "nope", "headline_color": "red; x"}})
    assert (s["thumbnail"]["style"], s["thumbnail"]["headline_color"]) == ("viral_yellow", "")
    for fmt, size in (("9:16", (360, 640)), ("16:9", (360, 202)), ("1:1", (360, 360))):
        assert render_thumbnail(QUIZ, {"format": fmt}, None, 360).size == size
    for fmt, size in (("9:16", (1080, 1920)), ("16:9", (1280, 720)), ("1:1", (1080, 1080))):
        assert render_thumbnail(QUIZ, {"format": fmt, "resolution": 2160}).size == size


def test_every_thumbnail_style_keeps_headline_readable():
    from core.quiz.thumbnail import STYLES
    from core.visual_style import contrast_ratio, DARK, YELLOW
    for name, st in STYLES.items():
        backdrop = st["band"] or DARK
        assert contrast_ratio(st["headline"], backdrop) >= 4.5, name
        assert render_thumbnail(QUIZ, {"format": "9:16", "thumbnail": {"style": name, "headline_color": "#0A1F44"}}, None, 270).size == (270, 480)
    assert contrast_ratio(YELLOW, DARK) >= 10
