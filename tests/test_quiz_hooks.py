from core.quiz.audio import narration_lines
from core.quiz.composer import QuizComposer
from core.quiz.hooks import HOOKS, LONG_HOOKS, MULTI_HOOKS, ai_hook, hook_mode, hook_sub, hook_text, teaser_index
from core.quiz.publish import chapters
from core.quiz.thumbnail import LAYOUTS, render_thumbnail
from core.quiz.mathquiz import generate as math_quiz
from core.quiz.parser import validate_quiz
from core.quiz.timeline import normalize_settings
from core.quiz.wordguess import generate as word_quiz

MC = validate_quiz({"title": "T", "questions": [{"question": "Largest planet?", "options": [{"id": "A", "text": "Earth"}, {"id": "B", "text": "Jupiter"}],
                                                 "correctAnswer": "B", "explanation": ""}]})


def test_hook_on_by_default_and_toggle():
    assert normalize_settings({})["hook"] is True
    s = normalize_settings({"format": "9:16"})
    assert hook_mode(MC, s) == "short"
    assert hook_text(MC, s) in [h.format(n=round(s["timing"]["countdown"])) for h in HOOKS["quiz"]]
    assert hook_text(MC, normalize_settings({"format": "9:16", "hook": False})) == ""
    assert hook_text(MC, normalize_settings({"hook_text": "  my own   hook "})) == "MY OWN HOOK"


def test_hook_matches_quiz_kind():
    s = normalize_settings({"format": "9:16", "timing": {"countdown": 7}})
    assert hook_text(validate_quiz(math_quiz(1, "easy", seed=1)), s) in [h.format(n=7) for h in HOOKS["math"]]
    assert hook_text(validate_quiz(word_quiz(1, "easy", "fruits", seed=1)), s) in [h.format(n=7) for h in HOOKS["word"]]


def test_hook_is_spoken_first_and_drawn_until_countdown():
    s = {"format": "9:16", "split": "multiple", "template": "notebook", "voice": {"enabled": True}, "timing": {"intro": 0}}
    hook = hook_text(MC, normalize_settings(s))
    assert narration_lines(MC, normalize_settings(s))["q0"].upper().startswith(hook)
    on = QuizComposer(MC, s, size=(180, 320))
    off = QuizComposer(MC, {**s, "hook": False}, size=(180, 320))
    P = next(x for x in on.timeline["segments"] if x["kind"] == "question")["phases"]
    early, late = P["entrance"][0] + 1.0, P["countdown"][0] + 1.5
    assert on.render_frame(early).tobytes() != off.render_frame(early).tobytes()
    assert on.render_frame(late).tobytes() == off.render_frame(late).tobytes()


LONG = validate_quiz({"title": "Space", "questions": [{"question": f"Q{i}?", "options": [{"id": "A", "text": "x"}, {"id": "B", "text": "y"}],
                                                       "correctAnswer": "A", "explanation": "", "difficulty": "hard" if i == 4 else "easy"} for i in range(8)]})


def test_long_hook_segment_narration_and_custom_text():
    s = {"format": "16:9", "template": "game_show", "voice": {"enabled": True}}
    n = normalize_settings(s)
    assert hook_mode(LONG, n) == "long" and hook_mode(LONG, normalize_settings({**s, "split": "multiple", "format": "9:16"})) == "short"
    assert hook_text(LONG, n) in [h.format(q=8, n=0) for h in LONG_HOOKS["quiz"]] and hook_sub(LONG, n)
    assert teaser_index(LONG) == 4
    c = QuizComposer(LONG, s, size=(320, 180))
    segs = c.timeline["segments"]
    assert segs[0]["kind"] == "hook" and segs[1]["kind"] == "intro" and segs[1]["start"] == segs[0]["end"]
    assert c.render_frame(1.5).tobytes() != QuizComposer(LONG, {**s, "hook": False}, size=(320, 180)).render_frame(1.5).tobytes()
    lines = narration_lines(LONG, normalize_settings({**s, "hook_text": "Beat my score", "hook_sub": "I got 7"}))
    assert lines["hook"] == "Beat my score. I got 7." and "Beat" not in lines["q0"]
    assert all(ch["start"] >= 0 for ch in chapters(c.timeline))


def test_ai_hook_uses_llm_and_falls_back():
    n = normalize_settings({"format": "16:9"})
    got = ai_hook(LONG, n, llm=lambda p: {"hook_text": "only *1%* win", "hook_sub": "The end is brutal."})
    assert got == {"hook_text": "ONLY 1% WIN", "hook_sub": "The end is brutal."}
    def boom(p):
        raise RuntimeError("offline")
    assert ai_hook(LONG, n, llm=boom)["hook_text"] == hook_text(LONG, n)


def test_every_thumbnail_layout_renders():
    for fmt in ("16:9", "9:16", "1:1"):
        seen = set()
        for layout in LAYOUTS:
            img = render_thumbnail(LONG, {"format": fmt, "template": "game_show", "thumbnail": {"layout": layout}}, None, 240)
            assert img.width == 240
            seen.add(img.tobytes())
        assert len(seen) == len(LAYOUTS)
    assert normalize_settings({"thumbnail": {"layout": "nope"}})["thumbnail"]["layout"] == "classic"


def test_batch_shorts_group_questions_with_multi_hook():
    q = {**MC["questions"][0]}
    three = {"title": "T", "questions": [q, q, q]}
    s = normalize_settings({"split": "multiple", "shorts_size": 3})
    assert s["shorts_size"] == 3 and s["outro_title"] == "HOW MANY DID YOU GET RIGHT?"
    assert normalize_settings({"split": "multiple", "shorts_size": 99})["shorts_size"] == 10
    assert hook_mode(three, s) == "short"
    assert hook_text(three, s) in [h.format(n=round(s["timing"]["countdown"]), q=3) for h in MULTI_HOOKS["quiz"]]
    s["voice"]["enabled"] = True
    lines = narration_lines(three, s)
    assert "Question 2." in lines["q1"]
    one = normalize_settings({"split": "multiple"})
    one["voice"]["enabled"] = True
    assert "Question" not in narration_lines({"title": "T", "questions": [q]}, one)["q0"]


def test_batch_hooks_follow_selected_size():
    from core.quiz.hooks import batch_count
    q = {**MC["questions"][0]}
    ten = {"title": "T", "questions": [q] * 10}
    for size in (2, 3, 4):
        s = normalize_settings({"split": "multiple", "shorts_size": size})
        assert batch_count(ten, s) == size
        assert hook_text(ten, s) in [h.format(n=round(s["timing"]["countdown"]), q=size) for h in MULTI_HOOKS["quiz"]]
        c = QuizComposer(ten, s, size=(90, 160))
        assert c.batch == size
        assert ai_hook(ten, s, llm=lambda p: {"hook_text": f"CAN YOU GET ALL {size}? 99% FAIL"})["hook_text"] == "CAN YOU GET ALL {q}? 99% FAIL"
        s["hook_text"] = "can you get all {q}?"
        s["voice"]["enabled"] = True
        assert hook_text({"title": "T", "questions": [q, q]}, s) == "CAN YOU GET ALL 2?"
        assert narration_lines({"title": "T", "questions": [q] * size}, s)["q0"].startswith(f"can you get all {size}?")
    s = normalize_settings({"split": "multiple", "shorts_size": 3})
    assert render_thumbnail(ten, {**s, "thumbnail": {"layout": "score"}}, None, 270).size == (270, 480)
    assert batch_count(ten, normalize_settings({})) == 10
