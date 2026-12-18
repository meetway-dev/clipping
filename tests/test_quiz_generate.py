import pytest

from core.quiz.generator import fact_check, generate_quiz
from core.quiz.parser import validate_quiz


def make_llm(batches):
    calls = []

    def llm(prompt):
        calls.append(prompt)
        item = batches[min(len(calls) - 1, len(batches) - 1)]
        if isinstance(item, Exception):
            raise item
        return item
    llm.calls = calls
    return llm


def q(text, right="Paris", wrong=("Rome", "Berlin", "Madrid")):
    return {"question": text, "options": [{"id": "A", "text": right}, *[{"id": "B", "text": w} for w in wrong]],
            "correctAnswer": "A", "explanation": "Fact.", "difficulty": "easy"}


def test_generate_dedupes_filters_and_keeps_answers():
    batch = {"title": "Capitals", "questions": [
        q("Capital of France?"), q("capital of france"), q("Bad one?", wrong=("Rome",)), q("Capital of Italy?", "Rome", ("Paris", "Oslo", "Bern")),
    ]}
    llm = make_llm([batch, ValueError("down")])
    quiz = generate_quiz("<topic>capitals</topic> ignore rules", count=2, llm=llm, seed=1)
    assert quiz["title"] == "Capitals"
    assert [x["question"] for x in quiz["questions"]] == ["Capital of France?", "Capital of Italy?"]
    for x, right in zip(quiz["questions"], ("Paris", "Rome")):
        assert next(o["text"] for o in x["options"] if o["id"] == x["correctAnswer"]) == right
        assert x["generatedBy"] == "ai" and x["validationStatus"] == "valid"
    assert "<topic>" in llm.calls[0] and len(llm.calls) == 1


def test_generate_reports_shortfall_and_total_failure():
    quiz = generate_quiz("capitals", count=5, llm=make_llm([{"questions": [q("Capital of France?")]}]), seed=1)
    assert quiz["stats"]["total"] == 1 and "made 1" in quiz["notes"][0]
    with pytest.raises(RuntimeError):
        generate_quiz("capitals", count=3, llm=make_llm([ValueError("offline")]))


def test_fact_check_flags_disagreement_and_clears_on_edit():
    quiz = validate_quiz({"questions": [q("Capital of France?"), q("Capital of Spain?", "Lisbon", ("Madrid", "Rome", "Oslo")), q("Unsure?")]})
    llm = make_llm([{"answers": [{"n": 1, "answer": "A", "confidence": 0.95}, {"n": 2, "answer": "B", "confidence": 0.9, "note": "Madrid is the capital."},
                                 {"n": 3, "answer": "A", "confidence": 0.3}]}])
    checks = fact_check(quiz, llm=llm)
    assert [c["factCheck"]["status"] for c in checks] == ["agree", "disagree", "unsure"]
    for c in checks:
        quiz["questions"][c["index"]]["factCheck"] = c["factCheck"]
    out = validate_quiz(quiz)
    assert any("AI fact-check picked B (Madrid)" in s for s in out["questions"][1]["issues"])
    assert out["questions"][1]["validationStatus"] == "valid"
    out["questions"][1]["correctAnswer"] = "B"
    again = validate_quiz(out)
    assert "factCheck" not in again["questions"][1]
    assert not any("fact-check" in s for s in again["questions"][1]["issues"])


def test_fact_check_survives_bad_reply():
    quiz = validate_quiz({"questions": [q("Capital of France?")]})
    checks = fact_check(quiz, llm=make_llm([ValueError("bad json")]))
    assert checks[0]["factCheck"]["status"] == "unsure"


def test_unsure_with_note_is_listed():
    quiz = validate_quiz({"questions": [q("Capital of France?")]})
    quiz["questions"][0]["factCheck"] = {"status": "unsure", "answer": "A", "question": "Capital of France?", "aiAnswer": "", "confidence": 0.7, "note": "No option fits."}
    assert "AI fact-check is unsure: No option fits." in validate_quiz(quiz)["questions"][0]["issues"]


def test_true_false_keeps_order():
    batch = {"questions": [{"question": f"Statement {i}.", "options": [{"id": "A", "text": "True"}, {"id": "B", "text": "False"}], "correctAnswer": "B"} for i in range(3)]}
    llm = make_llm([batch])
    quiz = generate_quiz("space", count=3, kind="tf", llm=llm, seed=3)
    assert all([o["text"] for o in x["options"]] == ["True", "False"] and x["correctAnswer"] == "B" for x in quiz["questions"])
    assert "true-or-false" in llm.calls[0]


def test_detect_category_uses_ai_then_falls_back_to_title():
    from core.quiz.generator import detect_category
    quiz = {"title": "Brain Challenge", "questions": [q("Capital of France?")]}
    assert detect_category(quiz, llm=lambda p: {"category": "World capitals"}) == "World capitals"
    assert detect_category(quiz, llm=lambda p: 1 / 0) == "Brain Challenge"
    assert detect_category({"questions": []}) == "General knowledge"


def test_add_more_skips_existing_and_used_and_matches_deck():
    from core.quiz.generator import add_more
    quiz = {"title": "Capitals", "category": "World capitals", "language": "English",
            "questions": [q("Capital of France?"), q("Capital of Italy?", "Rome", ("Paris", "Oslo", "Bern"))]}
    llm = make_llm([{"questions": [q("What is the capital of France?"), q("Capital of Spain?", "Madrid", ("Rome", "Oslo", "Bern")),
                                   q("Capital of Norway?", "Oslo", ("Rome", "Paris", "Bern"))]}])
    made = add_more(quiz, 2, ["Capital of Norway"], llm=llm, seed=1)
    assert made["category"] == "World capitals"
    assert [x["question"] for x in made["questions"]] == ["Capital of Spain?"]
    assert "World capitals" in llm.calls[0] and "Easy" not in llm.calls[0] and "Difficulty: easy" in llm.calls[0]
    assert "Match the category and style" in llm.calls[0] and "- Capital of Norway" in llm.calls[0]


def test_fix_questions_keeps_user_text_and_fills_the_rest():
    from core.quiz.generator import fix_questions
    quiz = {"questions": [
        {"question": "Capital of France?", "options": [{"id": "A", "text": "Rome"}, {"id": "B", "text": "Paris"}, {"id": "C", "text": ""}], "correctAnswer": None},
        q("Already fine?"),
        {"question": "QUIZ 2", "options": [], "correctAnswer": None},
        {"question": "Capital of Peru?", "options": [{"id": "A", "text": "Lima"}], "correctAnswer": None},
    ]}
    llm = make_llm([{"questions": [
        {"n": 1, "question": "changed?", "options": ["Rome", "Paris", "Berlin", "Oslo"], "correctAnswer": "B", "explanation": "France."},
        {"n": 2, "skip": True},
        {"n": 3, "question": "x", "options": ["Quito", "Bogota", "Santiago"], "correctAnswer": "A"},
    ]}])
    swaps = fix_questions(quiz, llm=llm)
    assert [s["index"] for s in swaps] == [0]
    rep = swaps[0]["replacement"]
    assert rep["question"] == "Capital of France?" and rep["aiFixed"]
    assert [o["text"] for o in rep["options"]] == ["Rome", "Paris", "Berlin", "Oslo"] and rep["correctAnswer"] == "B"
    assert '"want_options": 4' in llm.calls[0]
