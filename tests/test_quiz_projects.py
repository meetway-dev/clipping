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
    assert tl["width"] == 1080 and [s["kind"] for s in tl["timeline"]["segments"]] == ["intro", "question", "question", "outro"]
    frame = client.post(f"/api/quiz/projects/{qid}/frame", json={"t": 5.0, "width": 270})
    assert frame.status_code == 200 and Image.open(io.BytesIO(frame.content)).size == (270, 480)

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


def test_options_and_thumbnails(client):
    opts = client.get("/api/quiz/options").json()
    assert len(opts["templates"]) == 6 and opts["defaults"]["timing"]["countdown"] == 10
    r = client.get("/api/quiz/templates/cartoon/thumb")
    assert r.status_code == 200 and Image.open(io.BytesIO(r.content)).size == (270, 480)
