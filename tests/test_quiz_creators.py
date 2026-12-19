import pytest

from core.quiz import creators as C
from core.quiz.composer import QuizComposer
from core.quiz.templates import get_template

QUIZ = {"title": "T", "questions": [{"id": 1, "question": "Which planet is red?", "options": [
    {"id": "A", "text": "Earth"}, {"id": "B", "text": "Mars"}, {"id": "C", "text": "Venus"}], "correct": "B", "explanation": "Iron oxide."}]}


@pytest.fixture(autouse=True)
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(C, "STORE_PATH", tmp_path / "creators.json")


def boom(*a, **k):
    raise RuntimeError("offline")


def test_validate_clamps_garbage():
    bad = {"label": "<b>x</b>" * 20, "display_font": "../../evil.ttf", "countdown": "explode",
           "background": {"style": "plaid", "color1": "red", "color2": "#abc", "pattern_opacity": 9999},
           "motion": {"count": -5, "speed": "nan"}, "colors": {"accent": "#ZZZZZZ", "options": ["#111111", 5, "bad"]},
           "card": {"fill_opacity": 0, "outline_width": 1e9}, "panel": {"text_size": "huge"},
           "timing": {"countdown": 999, "bogus": 3, "read": -1}, "extra": {"x": 1}}
    s = C.validate_spec(bad)
    assert len(s["label"]) <= 40 and "<" not in s["label"]
    assert s["display_font"] == C.DEFAULT_SPEC["display_font"] and s["countdown"] in C.COUNTDOWNS
    assert s["background"]["style"] == "vertical" and s["background"]["color1"] == C.DEFAULT_SPEC["background"]["color1"]
    assert s["background"]["color2"] == "#AABBCC" and s["background"]["pattern_opacity"] == 60
    assert s["motion"]["count"] == 0 and s["motion"]["speed"] == C.DEFAULT_SPEC["motion"]["speed"]
    assert s["colors"]["accent"] == C.DEFAULT_SPEC["colors"]["accent"] and len(s["colors"]["options"]) >= 2
    assert s["card"]["fill_opacity"] == 30 and s["card"]["outline_width"] == 12
    assert s["timing"] == {"countdown": 30.0, "read": 0.0} and "extra" not in s
    assert C.validate_spec(None) == C.validate_spec({}) and C.validate_spec(s) == s


def test_store_crud_and_default_protected():
    with pytest.raises(ValueError):
        C.create_creator("Default")
    with pytest.raises(ValueError):
        C.create_creator("  ")
    a = C.create_creator("Alpha Quiz")
    with pytest.raises(ValueError):
        C.create_creator("alpha quiz")
    t1 = C.save_template(a["id"], C.heuristic_spec(1, []))
    t2 = C.save_template(a["id"], {"label": "Two"})
    assert t1["id"].startswith("cx_") and t2["label"] == "Two"
    up = C.save_template(a["id"], {"label": "Two v2"}, t2["id"])
    assert up["id"] == t2["id"] and C.get_spec(t2["id"])["label"] == "Two v2"
    with pytest.raises(KeyError):
        C.save_template(a["id"], {}, "cx_missing")
    assert [t["id"] for t in C.list_creators()[0]["templates"]] == [t1["id"], t2["id"]]
    C.delete_template(a["id"], t1["id"])
    assert C.get_spec(t1["id"]) is None
    assert C.delete_all_templates(a["id"]) == 1 and C.list_creators()[0]["templates"] == []
    C.delete_creator(a["id"])
    assert C.list_creators() == []
    with pytest.raises(KeyError):
        C.delete_creator(a["id"])


def test_get_template_resolves_and_falls_back():
    a = C.create_creator("Beta")
    t = C.save_template(a["id"], C.heuristic_spec(2, []))
    assert isinstance(get_template(t["id"]), C.SpecTemplate)
    C.delete_creator(a["id"])
    assert get_template(t["id"]).id == "game_show"


def test_separate_keeps_creators_apart():
    s = C.validate_spec({"colors": {"accent": "#FF0000"}})
    out = C.separate(s, ["#FF1100"])
    assert C.hue_gap(C.hue_of(out["colors"]["accent"]), C.hue_of("#FF1100")) >= 40
    assert C.separate(s, ["#0000FF"]) == s
    a, b = C.create_creator("A"), C.create_creator("B")
    C.save_template(a["id"], s)
    assert C.taken_accents(b["id"]) == ["#FF0000"] and C.taken_accents(a["id"]) == []


def test_ai_fallbacks(monkeypatch):
    monkeypatch.setattr(C, "_engine", boom)
    spec, src = C.ai_generate("Gamma", ["#FF0000"], "space vibes", seed=5)
    assert src == "heuristic" and spec == C.validate_spec(spec)
    out, reply, src = C.ai_edit(spec, "make the background blue and the countdown 8 seconds")
    assert src == "heuristic" and out["background"]["color1"] == "#3B82F6" and out["timing"]["countdown"] == 8.0
    same, reply, _ = C.ai_edit(spec, "qwerty")
    assert same == spec and "couldn't" in reply


def test_ai_output_is_validated(monkeypatch):
    class Fake:
        def generate_json(self, *a, **k):
            return {"reply": "Done", "template": {"colors": {"accent": "not-a-color"}, "card": {"shape": "pill", "outline_width": 500}}}, {}
    monkeypatch.setattr(C, "_engine", lambda: Fake())
    base = C.heuristic_spec(9, [])
    out, reply, src = C.ai_edit(base, "pill cards")
    assert src == "ai" and reply == "Done" and out["card"]["shape"] == "pill" and out["card"]["outline_width"] == 12
    assert out["colors"]["accent"] == C.DEFAULT_SPEC["colors"]["accent"] and out["background"] == base["background"]


@pytest.mark.parametrize("seed", range(6))
def test_spec_template_renders(seed):
    c = QuizComposer(QUIZ, {"format": "9:16"}, size=(180, 320))
    c.tpl = C.SpecTemplate(C.heuristic_spec(seed, []))
    seg = c.timeline["segments"][1]
    assert c.render_frame(seg["phases"]["reveal"][0] + 0.5).size == (180, 320)


class ArtStudio:
    def __init__(self):
        self.calls, self.freed = [], 0

    def generate(self, task, prompt, size, cancelled=None):
        from PIL import Image
        self.calls.append((task, prompt, size))
        return Image.new("RGB", size, (250, 20, 20)), "zimage"

    def free(self):
        self.freed += 1


def test_art_is_validated_painted_and_used(tmp_path, monkeypatch):
    monkeypatch.setattr(C, "QUIZ_ART_DIR", tmp_path / "art")
    assert C.validate_spec({"art": {"background": "../../x.png", "strength": 1}})["art"] == {"background": "", "prompt": "", "strength": 15}
    studio, released = ArtStudio(), []
    art = C.generate_art(C.DEFAULT_SPEC, studio=studio, llm=lambda p: {"prompt": "Soft red silk folds under warm studio light."},
                         release_llm=lambda: released.append(1))
    assert art["prompt"].startswith("Soft red silk") and art["planner"] == "ai" and released == [1] and studio.freed == 1
    assert studio.calls[0][0] == "background" and studio.calls[0][2] == C.ART_SIZE
    assert (tmp_path / "art" / art["background"]).is_file()
    plain = C.SpecTemplate(C.DEFAULT_SPEC)
    painted = C.SpecTemplate({**C.DEFAULT_SPEC, "art": {"background": art["background"], "strength": 60}})
    pq = QuizComposer(QUIZ, {"format": "9:16"}, size=(270, 480))
    pq.tpl = painted
    redder = painted.background(pq.ctx).getpixel((135, 240))[0] - plain.background(pq.ctx).getpixel((135, 240))[0]
    assert redder > 100
    assert C.art_prompt(C.DEFAULT_SPEC, llm=boom)[1] == "fallback"


def test_ai_edit_keeps_art(monkeypatch):
    spec = C.validate_spec({**C.DEFAULT_SPEC, "art": {"background": "a" * 32 + ".png", "strength": 40}})
    class E:
        def generate_json(self, *a, **k):
            return {"reply": "ok", "template": {"label": "New", "art": {"background": "", "strength": 90}}}, None
    monkeypatch.setattr(C, "_engine", lambda: E())
    out, _, src = C.ai_edit(spec, "rename")
    assert src == "ai" and out["label"] == "New" and out["art"] == spec["art"]


def test_template_art_skips_quiz_background(tmp_path, monkeypatch):
    from core.quiz import visuals
    monkeypatch.setattr(C, "QUIZ_ART_DIR", tmp_path)
    (tmp_path / ("b" * 32 + ".png")).write_bytes(b"x")
    c = C.create_creator("Art")
    t = C.save_template(c["id"], {**C.DEFAULT_SPEC, "art": {"background": "b" * 32 + ".png"}})
    quiz = {"questions": [{"question": "Q?", "options": [{"id": "A", "text": "x"}], "correctAnswer": "A"}]}
    bg = {"ai_visuals": {"background": True}}
    assert visuals.needs(quiz, {"template": "notebook", **bg})["background"] is True
    assert visuals.needs(quiz, {"template": t["id"], **bg})["background"] is False
