from core.quiz import explain_style
from core.quiz.composer import QuizComposer
from core.quiz.templates import get_template
from core.quiz.timeline import normalize_settings

Q = {"question": "Which organ pumps blood?", "options": [{"id": "A", "text": "Heart"}, {"id": "B", "text": "Liver"}],
     "correctAnswer": "A", "explanation": "The heart pumps blood through the body."}


def _frame(settings):
    c = QuizComposer({"questions": [Q]}, {"voice": {"enabled": False}, **settings}, size=(270, 480))
    seg = next(s for s in c.timeline["segments"] if "phases" in s)
    return c, c.render_frame(seg["phases"]["explanation"][0] + 1.0)


def test_normalize_clamps_and_defaults():
    base = explain_style.default_style(get_template("notebook"))
    st = explain_style.normalize({"font": "nope", "text_size": 999, "bg_color": "red", "title": "<b>Why</b>", "position": "top"}, base)
    assert st["font"] == base["font"] and st["text_size"] == 90 and st["bg_color"] == base["bg_color"]
    assert st["title"] == "bWhy/b" and st["position"] == "top"
    assert explain_style.normalize({}) == {} and normalize_settings({})["explanation_style"] == {}


def test_save_reset_and_render(tmp_path, monkeypatch):
    monkeypatch.setattr(explain_style, "STORE_PATH", tmp_path / "styles.json")
    _, plain = _frame({"template": "notebook"})
    style = {**explain_style.default_style(get_template("notebook")), "bg_color": "#FF0000", "bg_opacity": 100, "show_answer": False, "position": "bottom"}
    explain_style.save("notebook", style, False, 6)
    assert explain_style.saved("notebook")["duration"] == 6
    c, custom = _frame({"template": "notebook"})
    assert c.expl_style["bg_color"] == "#FF0000" and custom.tobytes() != plain.tobytes()
    assert explain_style.reset("notebook") and explain_style.saved("notebook") is None
    c, again = _frame({"template": "notebook"})
    assert c.expl_style is None and again.tobytes() == plain.tobytes()
    c, _ = _frame({"template": "notebook", "explanation_style": style})
    assert c.expl_style["position"] == "bottom"
