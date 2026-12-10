from core.quiz import used


def test_record_then_mark_flags_exact_and_similar(tmp_path):
    path = tmp_path / "used.json"
    assert used.record([{"question": "What is the capital of France?"}, {"question": ""}], path) == 1
    assert used.record([{"question": "what is the capital of france"}], path) == 0
    quiz = {"questions": [
        {"question": "What is the capital of France ?"},
        {"question": "What is the capital city of France?"},
        {"question": "How many legs does a spider have?", "usedBefore": "stale"},
    ]}
    out = used.mark(quiz, path)["questions"]
    assert out[0]["usedBefore"] == "What is the capital of France?"
    assert out[1]["usedBefore"] == "What is the capital of France?"
    assert "usedBefore" not in out[2]


def test_mark_without_history_file(tmp_path):
    quiz = {"questions": [{"question": "Anything?"}]}
    assert "usedBefore" not in used.mark(quiz, tmp_path / "missing.json")["questions"][0]
