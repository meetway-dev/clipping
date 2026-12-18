import math

from core.quiz.audio import audio_events, narration_lines
from core.quiz.composer import QuizComposer, compute_layout
from core.quiz.timeline import (
    build_timeline, countdown_fraction, countdown_value, frame_size, normalize_settings, segment_at,
)

QUIZ = {"title": "T", "questions": [
    {"question": "Q one?", "options": [{"id": "A", "text": "a"}, {"id": "B", "text": "b"}, {"id": "C", "text": "c"}], "correctAnswer": "B", "explanation": "Because."},
    {"question": "Q two?", "options": [{"id": "A", "text": "a"}, {"id": "B", "text": "b"}, {"id": "C", "text": "c"}, {"id": "D", "text": "d"}], "correctAnswer": "D", "explanation": ""},
]}


def test_settings_clamped_and_defaults():
    s = normalize_settings({"timing": {"countdown": 99, "reveal": "x"}, "format": "4:3", "fps": 7, "resolution": 999})
    assert s["timing"]["countdown"] == 30 and s["timing"]["reveal"] == 3.0
    assert s["format"] == "9:16" and s["fps"] == 30 and s["resolution"] == 1080
    assert normalize_settings({"timing": {"countdown": 1}})["timing"]["countdown"] == 3
    assert frame_size(normalize_settings({"format": "16:9", "resolution": 720})) == (1280, 720)
    assert frame_size(normalize_settings({"format": "9:16"})) == (1080, 1920)
    assert frame_size(normalize_settings({"format": "1:1", "resolution": 1440})) == (1440, 1440)


def test_scene_order_and_explanation_skip():
    s = normalize_settings({})
    tl = build_timeline(QUIZ, s)
    kinds = [seg["kind"] for seg in tl["segments"]]
    assert kinds == ["hook", "intro", "question", "question", "outro"]
    q1, q2 = tl["segments"][2], tl["segments"][3]
    assert q1["phases"]["explanation"] is not None and q2["phases"]["explanation"] is None
    assert q1["end"] == q2["start"]
    for seg in (q1, q2):
        spans = [v for v in seg["phases"].values() if v]
        assert all(a[1] == b[0] for a, b in zip(spans, spans[1:]))
        assert spans[0][0] == seg["start"] and spans[-1][1] == seg["end"]
    expected = 3.2 + s["timing"]["intro"] + 2 * (1 + 2 + 8 + 3 + 0.7) + 4 + s["timing"]["outro"]
    assert math.isclose(tl["duration"], expected, abs_tol=1e-3)


def test_timer_is_frame_accurate_at_any_fps():
    for fps in (24, 30, 60):
        s = normalize_settings({"fps": fps, "timing": {"countdown": 10}})
        tl = build_timeline(QUIZ, s)
        seg = next(s for s in tl["segments"] if s["kind"] == "question")
        cs, ce = seg["phases"]["countdown"]
        values = {}
        first = math.ceil(cs * fps - 1e-9)
        last = math.ceil(ce * fps - 1e-9)
        for f in range(first, last):
            v = countdown_value(seg, f / fps)
            values[v] = values.get(v, 0) + 1
        assert sorted(values) == list(range(1, 11))
        assert all(abs(n - fps) <= 1 for n in values.values())
        assert countdown_value(seg, ce) is None
        assert countdown_fraction(seg, cs) == 1.0 and countdown_fraction(seg, ce) == 0.0
        assert segment_at(tl, seg["phases"]["reveal"][0])["index"] == 0


def test_narration_extends_scenes_never_cuts():
    s = normalize_settings({"voice": {"enabled": True}})
    tl = build_timeline(QUIZ, s, {"q0": 9.0, "a0": 6.0, "e0": 8.0})
    P = next(s for s in tl["segments"] if s["kind"] == "question")["phases"]
    assert P["countdown"][0] - next(s for s in tl["segments"] if s["kind"] == "question")["start"] >= 9.0 + 0.15
    assert P["reveal"][1] - P["reveal"][0] >= 6.0 + 0.25
    assert P["explanation"][1] - P["explanation"][0] >= 8.0 + 0.2


def test_audio_events_sync_with_timeline():
    s = normalize_settings({"voice": {"enabled": True}, "timing": {"countdown": 5}})
    lines = narration_lines(QUIZ, s)
    assert lines["a0"] == "The answer is B. b." and "e1" not in lines
    tl = build_timeline(QUIZ, s, {k: 1.0 for k in lines})
    events = audio_events(tl, s, {k: None for k in lines})
    seg = next(s for s in tl["segments"] if s["kind"] == "question")
    ticks = [e for e in events if e[1].startswith("sfx:tick") and seg["start"] <= e[0] < seg["end"]]
    assert [round(e[0] - seg["phases"]["countdown"][0], 3) for e in ticks] == [0, 1, 2, 3, 4]
    assert [e[1] for e in ticks] == ["sfx:tick", "sfx:tick", "sfx:tick_urgent", "sfx:tick_urgent", "sfx:tick_urgent"]
    reveal = [e for e in events if e[1] == "sfx:reveal" and seg["start"] <= e[0] < seg["end"]]
    assert reveal[0][0] == seg["phases"]["reveal"][0]
    voice_a = next(e for e in events if e[1] == "voice:a0")
    assert seg["phases"]["reveal"][0] < voice_a[0] < seg["phases"]["reveal"][1]
    s2 = normalize_settings({"audio": {"sfx": False}})
    assert audio_events(build_timeline(QUIZ, s2), s2, {}) == []


def test_layout_fits_frame_for_all_formats():
    for w, h in ((1080, 1920), (1920, 1080), (1080, 1080)):
        for n, pos, safe in ((2, "middle", True), (3, "top", True), (4, "bottom", False), (6, "middle", False)):
            L = compute_layout(w, h, n, n == 3, pos, safe)
            assert len(L["cards"]) == n
            sx0, sy0, sx1, sy1 = L["safe"]
            q, tm = L["question"], L["timer"]
            o_top = min(cy - ch / 2 for _, cy, _, ch in L["cards"])
            o_bot = max(cy + ch / 2 for _, cy, _, ch in L["cards"])
            if pos == "middle":
                assert q[3] <= tm[1] < tm[3] <= o_top + 1
            elif pos == "top":
                assert L["header"][3] <= tm[1] < tm[3] <= q[1]
            else:
                assert q[3] <= o_top and o_bot <= tm[1] + 1
            assert sy0 <= L["header"][1] and L["explanation"][0] <= sx1 - sx0 and L["explanation"][1] <= sy1 - sy0
            for cx, cy, cw, ch in L["cards"]:
                assert sx0 - 1 <= cx - cw / 2 and cx + cw / 2 <= sx1 + 1 and sy0 <= cy - ch / 2 and cy + ch / 2 <= sy1 + 1


def test_three_options_never_split_two_plus_one():
    for w, h in ((1920, 1080), (1080, 1080), (1080, 1920)):
        rows = {round(cy) for _, cy, _, _ in compute_layout(w, h, 3, False)["cards"]}
        assert len(rows) in (1, 3)


def test_composer_frames_and_reveal_state():
    s = {"format": "1:1", "resolution": 720, "template": "knowledge"}
    c = QuizComposer(QUIZ, s, size=(240, 240))
    seg = next(s for s in c.timeline["segments"] if s["kind"] == "question")
    before = c.render_frame(seg["phases"]["reveal"][0] - 0.05)
    after = c.render_frame(seg["phases"]["reveal"][0] + 0.6)
    assert before.size == (240, 240) and before.mode == "RGB"
    assert before.tobytes() != after.tobytes()
    assert c.render_frame(c.duration + 5).size == (240, 240)
    assert c.question_at(seg["start"] + 0.1) == 0


def test_every_template_and_style_renders_deterministically(tmp_path):
    from core.quiz.templates import COUNTDOWN_STYLES, REVEAL_STYLES, TEMPLATES
    styles = list(COUNTDOWN_STYLES)
    for n, tid in enumerate(TEMPLATES):
        st = normalize_settings({"template": tid, "format": "1:1", "resolution": 720, "countdown_style": styles[n % len(styles)],
                                 "reveal_style": REVEAL_STYLES[n % len(REVEAL_STYLES)]})
        c = QuizComposer(QUIZ, st, tmp_path, {}, (240, 240))
        seg = [s for s in c.timeline["segments"] if s["kind"] == "question"][0]
        for t in (seg["phases"]["countdown"][0] + 1, seg["phases"]["reveal"][0] + 0.4):
            a, b = c.render_frame(t), c.render_frame(t)
            assert a.size == (240, 240) and a.tobytes() == b.tobytes()


def test_reveal_styles_render_distinct_and_mix_cycles(tmp_path):
    from core.quiz.templates import REVEAL_STYLES
    frames = {}
    for style in REVEAL_STYLES:
        c = QuizComposer(QUIZ, normalize_settings({"format": "1:1", "resolution": 720, "reveal_style": style, "dim_incorrect": False}), tmp_path, {}, (240, 240))
        seg = [s for s in c.timeline["segments"] if s["kind"] == "question"][0]
        frames[style] = c.render_frame(seg["phases"]["reveal"][0] + 0.15).tobytes()
    assert frames["mix"] == frames[REVEAL_STYLES[0]]
    assert len({frames[s] for s in REVEAL_STYLES if s != "mix"}) >= len(REVEAL_STYLES) - 2


def test_split_swaps_default_copy_but_keeps_custom_text():
    one = normalize_settings({"split": "multiple"})
    assert one["outro_title"] == "DID YOU GET IT RIGHT?" and one["intro_subtitle"] == "Can you get this one right?"
    assert normalize_settings({**one, "split": "single"})["outro_title"] == "HOW MANY DID YOU GET RIGHT?"
    assert normalize_settings({**one, "format": "16:9"})["outro_subtitle"] == "Comment your score below!"
    assert normalize_settings({"split": "multiple", "outro_title": "My own"})["outro_title"] == "My own"


def test_ticks_follow_fractional_countdown():
    s = normalize_settings({"timing": {"countdown": 4.5}})
    tl = build_timeline(QUIZ, s)
    seg = next(s for s in tl["segments"] if s["kind"] == "question")
    cs, ce = seg["phases"]["countdown"]
    ticks = [round(e[0] - cs, 3) for e in audio_events(tl, s, {}) if e[1].startswith("sfx:tick") and seg["start"] <= e[0] < seg["end"]]
    assert ticks == [0, 0.5, 1.5, 2.5, 3.5]


def test_narration_varies_and_follows_voice_language():
    s = normalize_settings({"voice": {"enabled": True, "voice": "kokoro:ef_dora"}})
    lines = narration_lines(QUIZ, s)
    assert lines["q0"].startswith("Pregunta 1.") and lines["a0"].startswith("La respuesta es B")
    en = narration_lines(QUIZ, normalize_settings({"voice": {"enabled": True}}))
    assert en["a0"] == "The answer is B. b." and en["a1"] == "It's D! d."



def test_kid_timer_ships_all_five_faces():
    from core.quiz.templates import _kid_portrait
    faces = [_kid_portrait(i, 69, 100) for i in range(5)]
    assert all(f is not None and f.size == (69, 100) for f in faces)
    assert len({f.tobytes() for f in faces}) == 5
