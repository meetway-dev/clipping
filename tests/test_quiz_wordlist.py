from core.quiz.composer import QuizComposer
from core.quiz.generator import topic_words
from core.quiz.listtemplates import LIST_SAMPLE, LIST_TEMPLATES, list_templates
from core.quiz.templates import get_template
from core.quiz.wordguess import generate


def test_list_templates_register_and_render_every_phase():
    assert {t["id"] for t in list_templates()} == set(LIST_TEMPLATES)
    quiz = generate(3, "easy", "math", seed=1)
    for tid in LIST_TEMPLATES:
        assert get_template(tid).id == tid
        for fmt, size in (("9:16", (270, 480)), ("16:9", (480, 270))):
            c = QuizComposer(quiz, {"template": tid, "format": fmt, "hook": False, "channel_name": "@me"}, size=size)
            segs = c.timeline["segments"]
            for seg in segs:
                for t in (seg["start"] + 0.05, (seg["start"] + seg["end"]) / 2, seg["end"] - 0.05):
                    assert c.render_frame(t).size == size


def test_board_masks_word_then_fills_list():
    c = QuizComposer(LIST_SAMPLE, {"template": "wl_crimson", "format": "9:16", "hook": False}, size=(270, 480))
    assert c._board_word(LIST_SAMPLE["questions"][0]) == "AN_LE"
    q = [s for s in c.timeline["segments"] if s["kind"] == "question"]
    before = c.render_frame(q[0]["phases"]["countdown"][0] + 0.5)
    after = c.render_frame(q[0]["phases"]["reveal"][0] + 1.0)
    assert before.tobytes() != after.tobytes()
    assert c._board()["n"] == 4


def test_topic_words_cleans_and_dedupes():
    replies = iter([{"title": "Guess the Planets", "words": ["Mars", "mars", "Earth!", "x", "Venus", 5]}, {"words": ["Jupiter"]}])
    out = topic_words("planets", 3, llm=lambda p: next(replies))
    assert out == {"title": "Guess the Planets", "words": ["MARS", "VENUS", "JUPITER"]}
    assert topic_words("space", 1, llm=lambda p: {"words": ["Moon"]})["title"] == "Guess the Space"


def test_current_row_and_tile_word_render_differently():
    tpl = get_template("wl_tiles")
    assert tpl.big_word(None, 300, 60, "AN_LE", False).tobytes() != tpl.big_word(None, 300, 60, "ANGLE", True).tobytes()
    plain = tpl.row(None, 200, 40, 1, "", 30)
    assert plain.tobytes() != tpl.row(None, 200, 40, 1, "", 30, "current").tobytes()
    assert tpl.bar(None, 100, 10, 0.1).getpixel((20, 5)) != tpl.bar(None, 100, 10, 0.9).getpixel((20, 5))


def test_board_applies_timer_style_and_position():
    def frame(**kw):
        c = QuizComposer(LIST_SAMPLE, {"template": "wl_crimson", "format": "9:16", "hook": False, **kw}, size=(270, 480))
        q = next(s for s in c.timeline["segments"] if s["kind"] == "question")
        return c, c.render_frame(q["phases"]["countdown"][0] + 0.5).tobytes()
    _, base = frame()
    c, ring = frame(countdown_style="ring")
    assert ring != base and not c._board()["native"]
    top, _ = frame(timer_position="top")
    assert top._board()["bar"][2] < top._board()["word"][0]
    assert frame(timer_position="bottom")[1] != base


def test_board_reveal_animates_letters_and_keeps_reveal_short():
    def comp(**kw):
        return QuizComposer(LIST_SAMPLE, {"template": "wl_crimson", "format": "9:16", "hook": False, **kw}, size=(270, 480))
    c = comp(stickman={"enabled": True}, show_explanation=True, timing={"reveal": 1})
    q = next(s for s in c.timeline["segments"] if s["kind"] == "question")
    rs, re_ = q["phases"]["reveal"]
    assert q["phases"]["explanation"] is None and abs(re_ - rs - 1.5) < 1e-6
    masked, mid, done = (c._board_reveal(0, tau, 0.5).tobytes() for tau in (-0.1, 0.25, 0.6))
    assert len({masked, mid, done}) == 3
    assert ("reveal", 0, None) not in c._cache
    off = comp(list_reveal="instant")
    q2 = next(s for s in off.timeline["segments"] if s["kind"] == "question")
    assert off._board_reveal(0, 0.0, 0.0).tobytes() == off._board_reveal(0, 0.3, 0.0).tobytes()
    assert q2["phases"]["reveal"][1] - q2["phases"]["reveal"][0] == 3.0


def test_board_captions_follow_narration_and_like_pops():
    quiz = {"title": "Animals", "questions": [{"type": "open", "question": "Guess the animal: C _ M E L", "answer": "CAMEL", "options": []} for _ in range(6)]}
    base = {"template": "wl_crimson", "format": "9:16", "split": "multiple", "shorts_size": 6}
    from core.quiz.audio import narration_lines
    from core.quiz.timeline import normalize_settings
    narr = {k: 0.25 * len(v.split()) for k, v in narration_lines(quiz, normalize_settings(base)).items()}
    c = QuizComposer(quiz, base, narration=narr, size=(270, 480))
    chunks, like = c._captions()
    assert chunks and like is not None and all(len(ch) <= 3 for ch in chunks)
    assert c._board()["cap"][1] > 0
    word = chunks[0][0]
    assert c.render_frame(word[1] + 0.01).tobytes() != QuizComposer(quiz, {**base, "voice": {"captions": False}}, narration=narr, size=(270, 480)).render_frame(word[1] + 0.01).tobytes()
    assert c.render_frame(like + 0.5).tobytes() != c.render_frame(like - 0.05).tobytes()
    assert QuizComposer(quiz, {**base, "voice": {"captions": False}}, narration=narr, size=(270, 480))._captions() == ([], None)


def test_board_timer_hidden_until_countdown():
    for style in ("template", "ring"):
        c = QuizComposer(LIST_SAMPLE, {"template": "wl_crimson", "format": "9:16", "hook": False, "countdown_style": style}, size=(270, 480))
        segs = c.timeline["segments"]
        intro, q = segs[0], next(s for s in segs if s["kind"] == "question")
        bw, bh, by = c._board()["bar"]
        box = (int(135 - bw / 2), int(by), int(135 + bw / 2), int(by + bh))
        idle = c.render_frame(intro["end"] - 0.05).crop(box).tobytes()
        assert c.render_frame(q["phases"]["countdown"][0] - 0.05).crop(box).tobytes() == idle
        assert c.render_frame(q["phases"]["countdown"][0] + 0.5).crop(box).tobytes() != idle
