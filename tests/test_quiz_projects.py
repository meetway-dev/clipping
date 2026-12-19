from pathlib import Path
import io
import time

import pytest
from fastapi.testclient import TestClient
from PIL import Image

import app as app_module
import core.history_manager as hm

SAMPLE = "QUIZ TITLE: Space\nQ1. Red planet?\nA. Earth\nB. Mars\nC. Venus\nAnswer: B\nExplanation: Iron oxide.\n\nQ2. Biggest planet?\nA. Jupiter\nB. Mars\nC. Venus\n"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(hm, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(app_module, "QUIZ_DIR", tmp_path / "quiz")
    defaults_load = app_module.quiz_defaults.load
    monkeypatch.setattr(app_module.quiz_defaults, "load", lambda path=tmp_path / "quiz_defaults.json": defaults_load(path))
    monkeypatch.setattr(app_module, "parse_quiz_text", lambda text, progress=None: __import__("core.quiz.parser", fromlist=["x"]).parse_quiz_text(text, llm=None))
    return TestClient(app_module.app)


def _parse(client):
    job = client.post("/api/quiz/parse", json={"text": SAMPLE}).json()
    for _ in range(100):
        state = client.get(f"/api/quiz/jobs/{job['job_id']}").json()
        if state["status"] == "completed":
            return state["result"]
        time.sleep(0.02)
    raise AssertionError(state)


def test_parse_save_reopen_edit_delete(client):
    quiz = _parse(client)
    assert quiz["stats"]["total"] == 2 and quiz["stats"]["needs_attention"] == 1
    saved = client.post("/api/quiz/projects", json={"title": quiz["title"], "raw_input": SAMPLE, "quiz": quiz, "settings": {"template": "neon", "timing": {"countdown": 12}}}).json()
    qid = saved["id"]
    assert saved["settings"]["timing"]["countdown"] == 12
    assert client.get("/api/quiz/projects").json()["projects"][0]["question_count"] == 2

    r = client.post(f"/api/quiz/projects/{qid}/render", json={})
    assert r.status_code == 400 and "2" in r.json()["detail"]

    quiz["questions"][1]["correctAnswer"] = "A"
    quiz["questions"].reverse()
    saved = client.post("/api/quiz/projects", json={"id": qid, "title": "Space v2", "raw_input": SAMPLE, "quiz": quiz, "settings": saved["settings"]}).json()
    reopened = client.get(f"/api/quiz/projects/{qid}").json()
    assert reopened["title"] == "Space v2" and reopened["raw_input"] == SAMPLE
    assert [q["id"] for q in reopened["quiz"]["questions"]] == ["q1", "q2"]
    assert reopened["quiz"]["questions"][0]["question"] == "Biggest planet?"
    assert reopened["quiz"]["stats"]["valid"] == 2

    tl = client.post(f"/api/quiz/projects/{qid}/timeline", json={}).json()
    assert tl["width"] == 1080 and [s["kind"] for s in tl["timeline"]["segments"]] == ["hook", "intro", "question", "question", "outro"]
    frame = client.post(f"/api/quiz/projects/{qid}/frame", json={"t": 5.0, "width": 270})
    assert frame.status_code == 200 and Image.open(io.BytesIO(frame.content)).size == (270, 480)
    early, late = (client.post(f"/api/quiz/projects/{qid}/frame", json={"width": 270, "at": {"question": 1, "frac": f}}).content for f in (0.05, 0.9))
    assert early != late
    assert client.post(f"/api/quiz/projects/{qid}/frame", json={"width": 270, "at": {"question": 0, "frac": "x"}}).status_code == 400

    assert client.delete(f"/api/quiz/projects/{qid}").status_code == 200
    assert client.get(f"/api/quiz/projects/{qid}").status_code == 404


def test_asset_upload_validated(client):
    qid = client.post("/api/quiz/projects", json={"title": "x"}).json()["id"]
    buf = io.BytesIO()
    Image.new("RGB", (40, 20), "red").save(buf, format="PNG")
    ok = client.post(f"/api/quiz/projects/{qid}/assets", files={"file": ("a.png", buf.getvalue(), "image/png")}).json()
    assert client.get(ok["url"]).status_code == 200
    bad = client.post(f"/api/quiz/projects/{qid}/assets", files={"file": ("a.png", b"not image", "image/png")})
    assert bad.status_code == 400
    assert client.post(f"/api/quiz/projects/{qid}/assets", files={"file": ("a.exe", b"x", "application/x")}).status_code == 400
    assert client.get(f"/api/quiz/projects/{qid}/assets/..%2F..%2Fapp.py").status_code == 404
    assert client.get("/api/quiz/projects/../video").status_code == 404


def test_duplicate_copies_quiz_and_assets(client):
    quiz = _parse(client)
    qid = client.post("/api/quiz/projects", json={"title": "Space", "raw_input": SAMPLE, "quiz": quiz, "settings": {"template": "neon"}}).json()["id"]
    buf = io.BytesIO()
    Image.new("RGB", (40, 20), "red").save(buf, format="PNG")
    name = client.post(f"/api/quiz/projects/{qid}/assets", files={"file": ("a.png", buf.getvalue(), "image/png")}).json()["name"]
    dup = client.post(f"/api/quiz/projects/{qid}/duplicate").json()
    assert dup["id"] != qid and dup["title"] == "Space (copy)" and dup["exports"] == []
    assert len(dup["quiz"]["questions"]) == 2 and dup["settings"]["template"] == "neon"
    assert client.get(f"/api/quiz/projects/{dup['id']}/assets/{name}").status_code == 200
    assert client.post("/api/quiz/projects/nope/duplicate").status_code == 404


def test_options_and_thumbnails(client):
    opts = client.get("/api/quiz/options").json()
    assert len(opts["templates"]) == 45 and opts["defaults"]["template"] == "notebook" and opts["defaults"]["timing"]["countdown"] == 8
    r = client.get("/api/quiz/templates/cartoon/thumb")
    assert r.status_code == 200 and Image.open(io.BytesIO(r.content)).size == (270, 480)


def test_clean_route_strips_markdown(client):
    r = client.post("/api/quiz/clean", json={"text": "### **Q1.** Red planet?\n- A) Earth\n- B) Mars ✅\n***\n"}).json()
    assert r["changed"] and "###" not in r["text"] and "**" not in r["text"] and "B) Mars ✅" in r["text"]
    assert client.post("/api/quiz/clean", json={"text": "Q1. Hi?\nA. x\nB. y\n"}).json()["changed"] is False


def test_voice_preview_route(client, monkeypatch):
    import wave
    calls = []

    def fake(voice, rate, path, text):
        calls.append((voice, rate, text))
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(p), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(b"\0\0" * 2400)

    monkeypatch.setattr(app_module, "preview_quiz_voice", fake)
    body = {"voice": "kokoro:am_michael", "rate": 9}
    r = client.post("/api/quiz/voices/preview", json=body)
    assert r.status_code == 200 and r.headers["content-type"] == "audio/wav"
    assert calls == [("kokoro:am_michael", 2.0, app_module.QUIZ_VOICE_SAMPLE)]
    client.post("/api/quiz/voices/preview", json=body)
    assert len(calls) == 1
    assert client.post("/api/quiz/voices/preview", json={"rate": "fast"}).status_code == 400


def test_export_bundle_is_one_zip(client, tmp_path, monkeypatch):
    import zipfile
    monkeypatch.setattr(app_module, "OUTPUTS_DIR", tmp_path / "out")
    monkeypatch.setattr(app_module, "TEMP_DIR", tmp_path / "tmp")
    out = tmp_path / "out" / "quiz"
    out.mkdir(parents=True)
    for name in ("Space.mp4", "Space.jpg", "Space.srt"):
        (out / name).write_bytes(b"x")
    qid = client.post("/api/quiz/projects", json={"title": "Space", "raw_input": SAMPLE, "quiz": _parse(client)}).json()["id"]
    hm.HistoryManager.add_quiz_export(qid, {"path": str(out / "Space.mp4"), "thumbnail": str(out / "Space.jpg"), "captions": str(out / "Space.srt"), "created_at": 1, "duration": 1, "width": 1, "height": 1, "fps": 30})
    r = client.get(f"/api/quiz/projects/{qid}/bundle?i=-1")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    names = sorted(zipfile.ZipFile(io.BytesIO(r.content)).namelist())
    assert names == ["Space/Space.jpg", "Space/Space.mp4", "Space/Space.srt", "Space/Space_youtube_brief.txt"]
    assert not list((tmp_path / "tmp").glob("quiz_bundle_*.zip"))


def test_builtin_template_override_and_reset(client, tmp_path, monkeypatch):
    from core.quiz import creators
    from core.quiz.templates import TEMPLATES, get_template
    monkeypatch.setattr(creators, "OVERRIDES_PATH", tmp_path / "overrides.json")
    monkeypatch.setattr(creators, "_engine", lambda: (_ for _ in ()).throw(RuntimeError("offline")))
    orig = TEMPLATES["neon"].accent
    base = client.get("/api/quiz/templates/neon/spec").json()
    assert base["edited"] is False and base["spec"]["display_font"] == TEMPLATES["neon"].display
    spec = {**base["spec"], "colors": {**base["spec"]["colors"], "accent": "#123456"}, "timing": {"countdown": 9}, "background": {"style": "solid"}}
    out = client.put("/api/quiz/templates/neon/override", json={"spec": spec}).json()
    assert out["edited"] and out["spec"]["colors"]["accent"] == "#123456" and out["spec"]["timing"]["countdown"] == 9
    assert get_template("neon").accent == (0x12, 0x34, 0x56) and TEMPLATES["neon"].accent == orig
    tpl = next(t for t in client.get("/api/quiz/options").json()["templates"] if t["id"] == "neon")
    assert tpl["edited"] and tpl["spec"]["colors"]["accent"] == "#123456"
    assert client.get("/api/quiz/templates/neon/thumb").headers["content-type"] == "image/jpeg"
    assert client.post("/api/quiz/creators/preview", json={"builtin": "neon", "spec": spec}).status_code == 200
    for moment in ("intro", "read", "countdown", "reveal", "explanation", "outro", "bogus"):
        r = client.post("/api/quiz/creators/preview", json={"builtin": "neon", "spec": spec, "moment": moment, "format": "16:9"})
        assert r.status_code == 200 and Image.open(io.BytesIO(r.content)).size == (480, 270)
    r = client.post("/api/quiz/templates/neon/ai/edit", json={"spec": out["spec"], "message": "make it red"}).json()
    assert r["source"] == "heuristic" and r["spec"]["label"]
    assert client.delete("/api/quiz/templates/neon/override").json()["edited"] is False
    assert get_template("neon") is TEMPLATES["neon"]
    assert client.put("/api/quiz/templates/nope/override", json={"spec": {}}).status_code == 404


def test_ai_edit_uses_quality_model_and_retries(monkeypatch):
    from core.quiz import creators
    calls = []

    class Fake:
        def generate_json(self, prompt, **kw):
            calls.append(kw)
            if len(calls) == 1:
                return {"reply": "nothing"}, {}
            return {"reply": "Made the accent red.", "changes": {"colors": {"accent": "#FF0000"}}}, {}
    monkeypatch.setattr(creators, "_engine", lambda: Fake())
    spec = creators.heuristic_spec(1, [])
    out, reply, source = creators.ai_edit(spec, "make the accent red")
    assert source == "ai" and out["colors"]["accent"] == "#FF0000" and out["colors"]["text"] == spec["colors"]["text"]
    assert len(calls) == 2 and all(c["task"] == "quiz" for c in calls)
