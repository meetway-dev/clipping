from core.quiz.thumbnail import ai_copy, render_thumbnail
from core.quiz.timeline import normalize_settings

QUIZ = {"title": "World Capitals", "questions": [
    {"question": "Capital of Australia?", "options": [{"id": "A", "text": "Sydney"}, {"id": "B", "text": "Canberra"}], "correctAnswer": "B"}] * 3}


def test_ai_copy_cleans_llm_output_and_falls_back():
    out = ai_copy(QUIZ, llm=lambda p: {"headline": "**can you** beat this?", "subline": "", "badge": "hard mode"})
    assert out == {"headline": "CAN YOU BEAT THIS?", "subline": "WORLD CAPITALS", "badge": "HARD MODE"}
    from core.quiz.thumbnail import HEADLINES
    assert ai_copy(QUIZ, llm=lambda p: 1 / 0)["headline"] in [h.format(n=3) for h in HEADLINES]


def test_thumbnail_settings_and_render_sizes():
    s = normalize_settings({"thumbnail": {"enabled": 0, "headline": "x" * 200, "bogus": 1}})
    assert s["thumbnail"] == {"enabled": False, "headline": "x" * 80, "subline": "", "badge": "", "style": "viral_yellow", "layout": "classic", "headline_color": "",
                              "accent_color": "", "subline_color": "", "badge_color": "", "font": "", "text_size": 1.0, "outline": "bold", "effect": "shadow", "uppercase": True}
    s = normalize_settings({"thumbnail": {"font": "comic_sans", "outline": "huge", "text_size": 9, "badge_color": "#00ff00", "uppercase": 0}})
    assert (s["thumbnail"]["font"], s["thumbnail"]["outline"], s["thumbnail"]["text_size"]) == ("", "bold", 1.25)
    assert (s["thumbnail"]["badge_color"], s["thumbnail"]["uppercase"]) == ("#00FF00", False)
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


def test_twenty_styles_match_settings_and_text_options_apply():
    from core.quiz.thumbnail import STYLES, style_for
    from core.quiz.timeline import THUMBNAIL_STYLES
    assert list(STYLES) == list(THUMBNAIL_STYLES) and len(STYLES) == 26
    st = style_for({"style": "chalkboard", "font": "bangers", "badge_color": "#FFFFFF", "accent_color": "#101010", "outline": "heavy", "text_size": 1.2, "effect": "3d"})
    assert st["font"] == "bangers" and st["badge"][0] == (255, 255, 255) and st["badge"][1] != (255, 255, 255)
    assert st["accent"] == STYLES["chalkboard"]["accent"] and st["stroke"] == 0.11 and st["scale"] == 1.2 and st["effect"] == "3d"
    from core.quiz.thumbnail import LAYOUTS
    from core.quiz.timeline import THUMBNAIL_LAYOUTS
    assert list(LAYOUTS) == list(THUMBNAIL_LAYOUTS) and len(LAYOUTS) == 15
    for layout in LAYOUTS:
        for fmt in ("9:16", "16:9", "1:1"):
            assert render_thumbnail(QUIZ, {"format": fmt, "thumbnail": {"layout": layout, "style": "split_duel", "uppercase": False, "effect": "glow"}}, None, 240).width == 240
    assert normalize_settings({"thumbnail": {"effect": "bogus"}})["thumbnail"]["effect"] == "shadow"
