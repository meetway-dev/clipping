import json
import time
from pathlib import Path

import pytest

from core.quiz.batch import BatchManager, BatchCancelled, validate_spec


def make_quiz(title="Quiz", n=3):
    return {"title": title, "questions": [
        {"question": f"Q{i}?", "options": [{"id": "A", "text": "x"}, {"id": "B", "text": "y"}],
         "correctAnswer": "A", "explanation": ""} for i in range(n)]}


def make_deps(tmp_path, fail_topics=(), render_delay=0.0, meta_fail=False):
    calls = []

    def generate(item, spec):
        calls.append(("generate", item["topic"]))
        if item["topic"] in fail_topics:
            raise RuntimeError("The AI did not return usable questions. Check the AI engine in Settings and try again.")
        return make_quiz(item["topic"], spec["count"])

    def check(quiz, item, spec):
        calls.append(("check", item["topic"]))
        return quiz, ["Fact-check: 3 agree"]

    def save(quiz, item, spec):
        calls.append(("save", item["topic"]))
        return {"id": f"quiz{item['index']}", "title": quiz["title"], "quiz": quiz, "settings": {"format": "9:16"}}

    def render(project, item, is_cancelled, on_stage):
        calls.append(("render", item["topic"]))
        on_stage("Rendering frames")
        deadline = time.time() + render_delay
        while time.time() < deadline:
            if is_cancelled():
                raise BatchCancelled()
            time.sleep(0.02)
        out = tmp_path / f"video{item['index']}.mp4"
        out.write_bytes(b"fake")
        return {"path": str(out), "thumbnail": str(out.with_suffix(".jpg")), "duration": 42.0, "warnings": []}

    def metadata(quiz, settings, export, item):
        if meta_fail:
            raise RuntimeError("no metadata")
        return {"title": f"{quiz['title']} | Quiz", "description": "Watch!\n\n#shorts #quiz",
                "tags": ["quiz", "trivia"]}

    return {"generate": generate, "check": check, "save": save, "render": render, "metadata": metadata}, calls


def wait_done(manager, batch_id, timeout=10):
    deadline = time.time() + timeout
    while time.time() < deadline:
        batch = manager.get(batch_id)
        if batch["status"] in ("completed", "cancelled"):
            return batch
        time.sleep(0.02)
    raise AssertionError("batch did not finish")


def test_batch_completes_items_in_order(tmp_path):
    deps, calls = make_deps(tmp_path)
    manager = BatchManager(deps, tmp_path / "batches")
    batch = manager.create({"type": "ai", "topics": ["Capitals", "Space", "Cricket"], "count": 3})
    done = wait_done(manager, batch["id"])
    assert done["status"] == "completed"
    assert [i["status"] for i in done["items"]] == ["done"] * 3
    assert [i["topic"] for i in done["items"]] == ["Capitals", "Space", "Cricket"]
    assert done["counts"] == {"done": 3}
    # Sequential: each topic fully finishes before the next starts.
    assert calls == [(step, topic) for topic in ("Capitals", "Space", "Cricket")
                     for step in ("generate", "check", "save", "render")]
    for item in done["items"]:
        assert item["quiz_id"] and item["export"]["path"].endswith(".mp4")
        assert item["metadata"]["hashtags"] == ["#shorts", "#quiz"]
        meta_file = Path(item["folder"]) / "metadata.txt"
        text = meta_file.read_text(encoding="utf-8")
        assert item["metadata"]["title"] in text and item["export"]["path"] in text
    manifest = json.loads((Path(done["output_dir"]) / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "completed" and len(manifest["items"]) == 3


def test_one_failure_does_not_stop_batch(tmp_path):
    deps, _ = make_deps(tmp_path, fail_topics={"No AI here"})
    manager = BatchManager(deps, tmp_path / "batches")
    batch = manager.create({"type": "ai", "topics": ["Good", "No AI here", "Also good"], "count": 2})
    done = wait_done(manager, batch["id"])
    assert done["status"] == "completed"
    assert [i["status"] for i in done["items"]] == ["done", "failed", "done"]
    assert "AI engine" in done["items"][1]["error"]
    assert done["counts"] == {"done": 2, "failed": 1}


def test_offline_types_skip_fact_check(tmp_path):
    deps, calls = make_deps(tmp_path)
    manager = BatchManager(deps, tmp_path / "batches")
    batch = manager.create({"type": "math", "topics": ["Math 1", "Math 2"], "count": 5})
    done = wait_done(manager, batch["id"])
    assert [i["status"] for i in done["items"]] == ["done", "done"]
    assert not any(step == "check" for step, _ in calls)


def test_metadata_failure_falls_back(tmp_path):
    deps, _ = make_deps(tmp_path, meta_fail=True)
    manager = BatchManager(deps, tmp_path / "batches")
    batch = manager.create({"type": "oddone", "topics": ["Odd one out"], "count": 4})
    done = wait_done(manager, batch["id"])
    item = done["items"][0]
    assert item["status"] == "done"
    assert "4 Questions Quiz" in item["metadata"]["title"]
    assert "#shorts" in item["metadata"]["hashtags"]


def test_cancel_stops_batch(tmp_path):
    deps, _ = make_deps(tmp_path, render_delay=5)
    manager = BatchManager(deps, tmp_path / "batches")
    batch = manager.create({"type": "math", "topics": ["A", "B", "C"], "count": 2})
    deadline = time.time() + 5
    while manager.get(batch["id"])["items"][0]["status"] != "rendering" and time.time() < deadline:
        time.sleep(0.02)
    manager.cancel(batch["id"])
    done = wait_done(manager, batch["id"])
    assert done["status"] == "cancelled"
    assert [i["status"] for i in done["items"]] == ["cancelled"] * 3


def test_list_and_get_unknown(tmp_path):
    deps, _ = make_deps(tmp_path)
    manager = BatchManager(deps, tmp_path / "batches")
    batch = manager.create({"type": "math", "topics": ["A"], "count": 1})
    wait_done(manager, batch["id"])
    listed = manager.list()
    assert listed[0]["id"] == batch["id"] and "items" not in listed[0]
    assert manager.get("nope") is None and manager.cancel("nope") is None


@pytest.mark.parametrize("payload,message", [
    ({"type": "bogus", "topics": ["x"]}, "type must be"),
    ({"type": "ai", "topics": []}, "at least one topic"),
    ({"type": "ai", "topics": ["x"] * 21}, "limited to 20"),
    ({"type": "ai", "topics": ["x"], "count": 51}, "count must be 1 to 50"),
    ({"type": "math", "topics": ["x"], "count": 101}, "count must be 1 to 100"),
    ({"type": "wordguess", "topics": ["x"], "count": 61}, "count must be 1 to 60"),
    ({"type": "ai", "topics": ["x"], "difficulty": "ramp"}, "difficulty must be"),
    ({"type": "math", "topics": ["x"], "difficulty": "mixed"}, "difficulty must be"),
    ({"type": "ai", "topics": ["  "]}, "non-empty"),
    ({"type": "ai", "topics": ["x" * 201]}, "200 characters"),
    ({"type": "ai", "topics": ["x"], "options": 9}, "options must be"),
    ("nope", "must be an object"),
])
def test_validate_spec(payload, message):
    with pytest.raises(ValueError, match=message):
        validate_spec(payload)


def test_validate_spec_accepts_textarea_string():
    spec = validate_spec({"type": "ai", "topics": "Capitals\nSpace\n", "count": 10})
    assert spec["topics"] == ["Capitals", "Space"]
    assert spec["fact_check"] is True
