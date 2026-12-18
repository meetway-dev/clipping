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


def test_replace_used_swaps_only_used_questions_with_fresh_ones(tmp_path):
    from core.quiz.generator import replace_used
    from core.quiz.used import questions
    path = tmp_path / "used.json"
    used.record([{"question": "Which planet is red?"}, {"question": "Largest ocean?"}], path)
    assert set(questions(path)) == {"Which planet is red?", "Largest ocean?"}
    opts = [{"id": "A", "text": "Mars"}, {"id": "B", "text": "Venus"}, {"id": "C", "text": "Earth"}]
    quiz = {"questions": [{"question": "Which planet is red?", "options": opts, "correctAnswer": "A", "usedBefore": "x"},
                          {"question": "Fresh one?", "options": opts, "correctAnswer": "A"},
                          {"question": "Largest ocean?", "options": opts, "correctAnswer": "B", "usedBefore": "x", "difficulty": "hard"}]}
    prompts = []

    def llm(prompt):
        prompts.append(prompt)
        return {"questions": [
            {"n": 1, "question": "Which planet has rings?", "options": ["Saturn", "Mars", "Venus"], "correctAnswer": "A"},
            {"n": 2, "question": "Largest ocean?", "options": ["Pacific", "Indian", "Arctic"], "correctAnswer": "A"},
        ]}

    swaps = replace_used(quiz, questions(path), llm=llm, seed=1)
    assert [s["index"] for s in swaps] == [0]
    new = swaps[0]["replacement"]
    assert new["question"] == "Which planet has rings?" and len(new["options"]) == 3
    assert next(o["text"] for o in new["options"] if o["id"] == new["correctAnswer"]) == "Saturn"
    assert "Largest ocean?" in prompts[0] and "Fresh one?" not in prompts[0].split("Avoid list")[0]
    assert [s["index"] for s in replace_used(quiz, [], llm=llm, only={2})] == [2]
    assert [s["index"] for s in replace_used(quiz, [], llm=llm, only={1})] == [1]
    dup = lambda p: {"questions": [{"n": 1, "question": "Fresh one?", "options": ["a", "b", "c"], "correctAnswer": "A"}]}
    assert replace_used(quiz, [], llm=dup, only={0}) == []
    assert replace_used(quiz, [], llm=lambda p: 1 / 0) == []
    near = lambda p: {"questions": [{"n": 1, "question": "What planet is red", "options": ["a", "b", "c"], "correctAnswer": "A"}]}
    assert replace_used(quiz, questions(path), llm=near, only={0}) == []


def test_replace_used_retries_rejects_and_sends_quiz_category():
    from core.quiz.generator import replace_used
    opts = [{"id": "A", "text": "Paris"}, {"id": "B", "text": "Rome"}, {"id": "C", "text": "Oslo"}]
    quiz = {"title": "World capitals", "questions": [
        {"question": "Capital of France?", "options": opts, "correctAnswer": "A", "usedBefore": "x"},
        {"question": "Capital of Italy?", "options": opts, "correctAnswer": "B"}]}
    replies = iter(["Capital of Italy?", "Capital of Norway?"])
    prompts = []

    def llm(prompt):
        prompts.append(prompt)
        return {"questions": [{"n": 1, "question": next(replies), "options": ["Oslo", "Bern", "Rome"], "correctAnswer": "A"}]}

    swaps = replace_used(quiz, [], llm=llm, seed=1)
    assert [s["replacement"]["question"] for s in swaps] == ["Capital of Norway?"]
    assert "World capitals" in prompts[0] and "Capital of Italy?" in prompts[0].split("match its category")[1]
    assert "- Capital of Italy?" in prompts[1].split("The quiz")[0]


def test_one_changed_word_is_a_different_question(tmp_path):
    path = tmp_path / "used.json"
    used.record([{"question": "Which planet is known as the Red Planet?"}, {"question": "Which is the largest ocean on Earth?"}], path)
    quiz = {"questions": [{"question": "Which planet is known as the Blue Planet?"}, {"question": "Which is the smallest ocean on Earth?"},
                          {"question": "What planet is known as the red planet"}, {"question": "Which is the largest oceans on Earth"}]}
    flags = [bool(q.get("usedBefore")) for q in used.mark(quiz, path)["questions"]]
    assert flags == [False, False, True, True]


def test_default_history_file_follows_config(tmp_path, monkeypatch):
    from core import config
    monkeypatch.setattr(config, "QUIZ_USED_FILE", tmp_path / "h.json")
    used.record([{"question": "Only here?"}])
    assert (tmp_path / "h.json").exists() and used.questions() == ["Only here?"]
