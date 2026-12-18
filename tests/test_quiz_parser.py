import json

from core.quiz.parser import parse_quiz_text, validate_quiz, resolve_answer

SAMPLE = """QUIZ TITLE: General Knowledge Challenge
QUESTION 1:
Which planet is known as the Red Planet?
A. Earth
B. Mars
C. Venus
D. Jupiter
CORRECT ANSWER: B
EXPLANATION: Mars appears reddish because of iron oxide on its surface.

QUESTION 2:
Which is the largest ocean on Earth?
A. Atlantic Ocean
B. Indian Ocean
C. Pacific Ocean
D. Arctic Ocean
CORRECT ANSWER: C
EXPLANATION: The Pacific Ocean is the largest and deepest ocean.
"""


def no_llm(prompt):
    raise AssertionError("LLM should not be called")


def test_sample_parses_without_llm():
    quiz = parse_quiz_text(SAMPLE, llm=no_llm)
    assert quiz["title"] == "General Knowledge Challenge"
    assert quiz["language"] == "en"
    assert [q["correctAnswer"] for q in quiz["questions"]] == ["B", "C"]
    assert quiz["questions"][0]["options"][1] == {"id": "B", "text": "Mars"}
    assert quiz["questions"][1]["explanation"].startswith("The Pacific Ocean")
    assert quiz["stats"] == {"answer_skew": "", "total": 2, "valid": 2, "needs_attention": 0, "three_option": 0, "four_option": 2}


def test_three_options_numbered_and_answer_formats():
    text = """1. Capital of France?
a) Paris
b) Rome
c) Madrid
Answer: Paris

2) 2 + 2 = ?
(A) 3 (B) 4 (C) 5
Ans - (b)
Difficulty: Easy

Q3. Fastest land animal?
A: Lion
B: Cheetah *
C: Horse
"""
    quiz = parse_quiz_text(text, llm=no_llm)
    qs = quiz["questions"]
    assert len(qs) == 3
    assert [q["correctAnswer"] for q in qs] == ["A", "B", "B"]
    assert qs[1]["difficulty"] == "easy"
    assert quiz["stats"]["three_option"] == 3


def test_missing_and_invalid_answers_are_flagged_not_invented():
    text = """Q1. Sky colour?
A. Blue
B. Green

Q2. Grass colour?
A. Green
B. Red
Answer: E
"""
    qs = parse_quiz_text(text, llm=no_llm)["questions"]
    assert qs[0]["correctAnswer"] is None and qs[0]["validationStatus"] == "needs_review"
    assert qs[1]["correctAnswer"] is None and "Could not match" in qs[1]["issues"][0]


def test_duplicates_flagged_and_nothing_dropped():
    one = "Q1. Same?\nA. x\nB. y\nAnswer: A\n\n"
    qs = parse_quiz_text(one + one.replace("Q1", "Q2"), llm=no_llm)["questions"]
    assert len(qs) == 2
    assert "Duplicate of q1." in qs[1]["issues"]


def test_long_and_multilingual_text():
    long_q = "Why " + "very " * 80 + "long?"
    text = f"Q1. {long_q}\nA. a\nB. b\nAnswer: A\n\nQ2. ¿Cuál es la capital de España?\nA. Madrid\nB. Sevilla\nRespuesta: A\n"
    qs = parse_quiz_text(text, llm=no_llm)["questions"]
    assert qs[0]["question"] == long_q
    assert qs[1]["question"].startswith("¿Cuál")
    hindi = "प्रश्न\nQ1. भारत की राजधानी क्या है?\nA. दिल्ली\nB. मुंबई\nAnswer: A\n"
    quiz = parse_quiz_text(hindi, llm=no_llm)
    assert quiz["language"] == "hi"
    assert quiz["questions"][0]["options"][0]["text"] == "दिल्ली"


def test_large_quiz_is_fast_and_complete():
    text = "\n".join(f"Q{i}. Question number {i}?\nA. one\nB. two\nC. three\nD. four\nAnswer: {'ABCD'[i % 4]}\n" for i in range(1, 301))
    quiz = parse_quiz_text(text, llm=no_llm)
    assert quiz["stats"]["total"] == 300 and quiz["stats"]["valid"] == 300


def test_llm_fallback_validated_and_cannot_invent_answer():
    text = "Q1. Quelle est la plus grande planète\nJupiter, Mars ou Vénus ?\n"
    calls = []

    def fake_llm(prompt):
        calls.append(prompt)
        if len(calls) == 1:
            return "not json"
        return {"questions": [{"question": "Quelle est la plus grande planète ?", "options": ["Jupiter", "Mars", "Vénus"], "correctAnswer": "A"}]}

    def raising(prompt):
        data = fake_llm(prompt)
        if isinstance(data, str):
            raise ValueError("bad json")
        return data

    quiz = parse_quiz_text(text, llm=raising)
    q = quiz["questions"][0]
    assert len(calls) == 2
    assert "<quiz_block>" in calls[0]
    assert q["options"][0] == {"id": "A", "text": "Jupiter"}
    assert q["correctAnswer"] is None
    assert any("AI suggested" in s for s in q["issues"])


def test_llm_answer_kept_when_stated_in_text():
    text = "Q1. Hauptstadt von Deutschland: Berlin, Hamburg, München. Lösung: Berlin\n"
    llm = lambda p: {"questions": [{"question": "Hauptstadt von Deutschland?", "options": [{"id": "A", "text": "Berlin"}, {"id": "B", "text": "Hamburg"}, {"id": "C", "text": "München"}], "correctAnswer": "A"}]}
    q = parse_quiz_text(text, llm=llm)["questions"][0]
    assert q["correctAnswer"] == "A" and q["parsedBy"] == "llm"


def test_llm_offline_keeps_block_for_review():
    def down(prompt):
        raise RuntimeError("connection refused")
    quiz = parse_quiz_text("Q1. Broken block with no options\n", llm=down)
    assert quiz["questions"][0]["validationStatus"] == "invalid"
    assert quiz["notes"]


def test_reorder_revalidates_ids():
    quiz = parse_quiz_text(SAMPLE, llm=no_llm)
    quiz["questions"].reverse()
    out = validate_quiz(quiz)
    assert [q["id"] for q in out["questions"]] == ["q1", "q2"]
    assert out["questions"][0]["question"].startswith("Which is the largest")
    json.dumps(out)


def test_resolve_answer_variants():
    opts = [{"id": "A", "text": "Earth"}, {"id": "B", "text": "Mars"}]
    assert resolve_answer("b", opts) == "B"
    assert resolve_answer("Option B", opts) == "B"
    assert resolve_answer("B. Mars", opts) == "B"
    assert resolve_answer("mars", opts) == "B"
    assert resolve_answer("Pluto", opts) is None


MARKDOWN_QUIZ = """# 🧠 **Ultimate Science Quiz**

---

### **Question 1:** Which planet is known as the *Red Planet*?
- **A)** Earth
- **B)** Mars ✅
- **C)** Venus
- **D)** Jupiter

> **Answer:** B
> 💡 _Explanation:_ Mars looks red because of **iron oxide**.

***

### Question 2
**What is H<sub>2</sub>O?**
**Options:**
* A. Salt
* B. Water
* C. Sugar
**Correct answer:** `B`

| | |
|---|---|
"""


def test_cleaner_strips_markdown_and_ai_clutter():
    from core.quiz.cleaner import clean_quiz_text
    text, changes = clean_quiz_text(MARKDOWN_QUIZ)
    for junk in ("#", "**", "---", "***", "> ", "`", "<sub>", "|", "💡", "🧠"):
        assert junk not in text, junk
    assert "Question 1: Which planet is known as the Red Planet?" in text
    assert "B) Mars ✅" in text
    assert changes.get("Bold marks (** __)") and changes.get("Heading marks (#)")


def test_markdown_quiz_parses_cleanly():
    quiz = parse_quiz_text(MARKDOWN_QUIZ, llm=no_llm)
    qs = quiz["questions"]
    assert quiz["title"] == "Ultimate Science Quiz"
    assert len(qs) == 2
    assert qs[0]["question"] == "Which planet is known as the Red Planet?"
    assert [o["text"] for o in qs[0]["options"]] == ["Earth", "Mars", "Venus", "Jupiter"]
    assert qs[0]["correctAnswer"] == "B"
    assert qs[0]["explanation"] == "Mars looks red because of iron oxide."
    assert qs[1]["question"] == "What is H2O?"
    assert qs[1]["correctAnswer"] == "B"
    assert quiz["cleanup"]


def test_cleaner_keeps_plain_quiz_and_math_untouched():
    from core.quiz.cleaner import clean_quiz_text
    text, changes = clean_quiz_text("Q1. What is 5 * 3?\nA. 15\nB. 8 *\nAnswer: A\n")
    assert "5 * 3" in text and "B. 8 *" in text
    assert changes == {}


def test_answer_skew_flagged():
    from core.quiz.parser import validate_quiz
    qs = [{"question": f"Q{i}", "options": [{"text": "x"}, {"text": "y"}, {"text": "z"}], "correctAnswer": "B" if i < 4 else "A"} for i in range(6)]
    assert validate_quiz({"questions": qs})["stats"]["answer_skew"] == "B"
    qs[0]["correctAnswer"] = qs[1]["correctAnswer"] = "C"
    assert validate_quiz({"questions": qs})["stats"]["answer_skew"] == ""


def test_intro_outro_and_thumbnail_lines_become_copy():
    text = ("QUIZ TITLE: Space\nINTRO TITLE: Space Quiz\nIntro subtitle: Can you get all 2?\nOUTRO TITLE: Done!\nOUTRO MESSAGE: Comment your score\n"
            "OUTRO CTA: Subscribe\nTHUMBNAIL HEADLINE: Only 1% get 2/2\nThumbnail subtext: Planets\nTHUMBNAIL BADGE: Hard\n\n"
            "QUESTION 1:\nRed planet?\nA. Mars\nB. Venus\nCORRECT ANSWER: A\n\nQUESTION 2:\nBiggest planet?\nA. Jupiter\nB. Earth\nCORRECT ANSWER: A")
    quiz = parse_quiz_text(text, llm=None)
    assert quiz["copy"] == {"intro_title": "Space Quiz", "intro_subtitle": "Can you get all 2?", "outro_title": "Done!",
                            "outro_subtitle": "Comment your score", "outro_cta": "Subscribe", "thumbnail.headline": "Only 1% get 2/2",
                            "thumbnail.subline": "Planets", "thumbnail.badge": "Hard"}
    assert quiz["title"] == "Space" and quiz["stats"]["valid"] == 2
    plain = parse_quiz_text("QUESTION 1:\nWhich intro title is best?\nA. One\nB. Two\nCORRECT ANSWER: A", llm=None)
    assert plain["copy"] == {} and plain["questions"][0]["question"] == "Which intro title is best?"


def test_section_headings_are_not_questions():
    text = """QUIZ 1
1. Which planet is red?
A. Mars
B. Venus
Answer: A

QUIZ 2
What is the largest ocean?
A. Pacific
B. Indian
Answer: A

Round 3: History
Question 3: Who was the first US president?
A. Lincoln
B. Washington
Answer: B

Round 4: Name the smallest planet
A. Mercury
B. Mars
Answer: A
"""
    quiz = parse_quiz_text(text, llm=no_llm)
    assert quiz["title"] == "QUIZ 1"
    assert [q["question"] for q in quiz["questions"]] == [
        "Which planet is red?", "What is the largest ocean?", "Who was the first US president?", "Round 4: Name the smallest planet"]
    assert quiz["stats"]["needs_attention"] == 0
