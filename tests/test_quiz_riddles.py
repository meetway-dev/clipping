from core.quiz import creators as C
from core.quiz.composer import QuizComposer
from core.quiz.riddles import RIDDLES, pack_templates
from core.quiz.templates import TEMPLATES, get_template, list_templates
from core.quiz.timeline import normalize_settings

QUIZ = {"title": "R", "questions": [
    {"question": "I have keys but open no locks. I have space but no room. What am I?",
     "options": [{"id": "A", "text": "A piano"}, {"id": "B", "text": "A keyboard"}, {"id": "C", "text": "A map"}],
     "correctAnswer": "B", "explanation": "Keys, a space bar and an Enter key."},
    {"question": "What has hands but can't clap?", "options": [{"id": "A", "text": "A clock"}, {"id": "B", "text": "A tree"},
     {"id": "C", "text": "A glove"}, {"id": "D", "text": "A map"}], "correctAnswer": "A", "explanation": ""},
]}


def test_pack_is_twelve_templates_and_retired_ids_redirect():
    assert len(pack_templates()) == 12 and all(t.startswith("mz_") for t in RIDDLES)
    assert get_template("mz_candle").id == "mz_noir" and "mz_candle" not in {t["id"] for t in pack_templates()}
    assert not set(RIDDLES) & set(TEMPLATES) and not set(RIDDLES) & {t["id"] for t in list_templates()}
    assert all(get_template(tid) is RIDDLES[tid] for tid in RIDDLES)
    assert get_template("mz_missing").id == "game_show"


def test_every_riddle_template_renders_all_formats(tmp_path):
    for n, tid in enumerate(RIDDLES):
        fmt = ("9:16", "16:9", "1:1")[n % 3]
        c = QuizComposer(QUIZ, normalize_settings({"template": tid, "format": fmt, "resolution": 720}), tmp_path, {}, (240, 240))
        segs = c.timeline["segments"]
        q = [s for s in segs if s["kind"] == "question"]
        times = [segs[0]["start"] + 0.5, q[0]["phases"]["countdown"][0] + 1, q[0]["phases"]["reveal"][0] + 0.5,
                 q[0]["phases"]["explanation"][0] + 0.5, q[1]["phases"]["reveal"][0] + 0.5, c.duration - 0.5]
        for t in times:
            a, b = c.render_frame(t), c.render_frame(t)
            assert a.size == (240, 240) and a.tobytes() == b.tobytes()


def test_pack_listed_only_under_maaz(tmp_path, monkeypatch):
    monkeypatch.setattr(C, "STORE_PATH", tmp_path / "creators.json")
    other = C.create_creator("Alpha")
    maaz = C.create_creator("maaz")
    own = C.save_template(maaz["id"], {"label": "Mine"})
    listed = {c["id"]: c["templates"] for c in C.list_creators()}
    assert listed[other["id"]] == []
    ids = [t["id"] for t in listed[maaz["id"]]]
    assert ids == [t["id"] for t in pack_templates()] + [own["id"]]
    assert all(t["builtin"] for t in listed[maaz["id"]][:10])
    assert C.delete_all_templates(maaz["id"]) == 1
