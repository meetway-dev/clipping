import pytest
from PIL import ImageChops

from core.quiz import stickman as sm
from core.quiz.audio import audio_events
from core.quiz.composer import QuizComposer
from core.quiz.timeline import build_timeline, normalize_settings


def quiz(correct="B", grid=False):
    q = {"question": "Which country is famous for inventing paper?", "correctAnswer": correct, "explanation": "Ancient China.",
         "options": [{"id": k, "text": t} for k, t in zip("ABCD", ("Egypt", "China", "Greece", "India"))]}
    qs = [q]
    if grid:
        qs.append({"question": "Odd one out", "grid": {"rows": 2, "cols": 2, "row": 0, "col": 1, "base": "8", "odd": "B"}})
    return {"title": "Test", "questions": qs}


def on(**extra):
    return {"enabled": True, **extra}


def test_settings_default_off_and_validated():
    assert normalize_settings({})["stickman"]["enabled"] is False
    st = sm.normalize({"enabled": 1, "gesture": "dab", "phrase1": "<b>hi</b>", "phrase2": "mix", "duration": 99})
    assert st["enabled"] is True and st["gesture"] == "mix" and st["phrase1"] == "mix"
    assert st["phrase2"] == "mix" and st["duration"] == sm.DURATION[1]
    assert sm.normalize({"duration": "nan"})["duration"] == sm.DEFAULTS["duration"]
    assert {sm.praise(st, i) for i in range(5)} == set(sm.PRAISE_MIX)
    picks = [sm.pick(sm.normalize({}), i) for i in range(4)]
    assert all(p[k] != q[k] for p, q in zip(picks, picks[1:]) for k in sm.MIX if sm.DEFAULTS[k] == "mix")
    assert sm.pick(sm.normalize({"gesture": "presenting", "character": "robot"}), 3)["character"] == "robot"
    assert sm.normalize({"character": "evil"})["character"] == "mix"


@pytest.mark.parametrize("facing", [1, -1])
def test_every_pose_draws_the_same_character(facing):
    sizes = set()
    for name in sm.POSES:
        img = sm.draw(sm.pose_params(name, 0.4, 40), 200, facing)
        sizes.add(img.size)
        assert img.mode == "RGBA" and img.getbbox() is not None
        assert img.getpixel((0, 0))[3] == 0
    assert len(sizes) == 1


def test_aim_follows_the_answer_and_mirrors():
    feet, u = (100, 500), 2.0
    below = sm.aim(feet, (400, 700), u, 1)
    above = sm.aim(feet, (400, 300), u, 1)
    assert below > 0 > above
    assert sm.aim((900, 500), (600, 700), u, -1) == pytest.approx(below)
    assert sm.aim(feet, (100, 5000), u, 1) <= 115


def test_sequence_states_and_bubbles():
    P = build_timeline(quiz(), normalize_settings({"stickman": on()}))["segments"][1]["phases"]
    st = sm.pick(sm.normalize(on()), 0)
    b = sm.beats(P, st)
    cs, rs = P["countdown"][0], P["reveal"][0]
    assert sm.state_at(cs - 0.1, b, st) is None
    assert sm.state_at(cs + 1, b, st)["pose"] == "thinking"
    assert sm.state_at(rs + 0.1, b, st)["pose"] == "surprised"
    assert sm.state_at(rs + 0.5, b, st)["pose"] == "pointing"
    assert sm.state_at(b["celebrate"] + 0.1, b, st)["pose"] == "celebrating"
    assert sm.bubble_at(rs + 0.2, b) is None and sm.bubble_at(rs + 0.5, b)[0] == 1 and sm.bubble_at(b["bubble2"] + 0.1, b)[0] == 2
    no_think = sm.beats(P, sm.normalize(on(think=False)))
    assert no_think["enter"] == rs
    assert not sm.beats(P, st, "bar")["think"]


def test_timeline_flags_and_duration():
    off = build_timeline(quiz(grid=True), normalize_settings({}))
    assert all("stickman" not in s for s in off["segments"])
    tl = build_timeline(quiz(grid=True), normalize_settings({"stickman": on(duration=6)}))
    qsegs = [s for s in tl["segments"] if s["kind"] == "question"]
    assert qsegs[0]["stickman"] is True and qsegs[1]["stickman"] is False
    r = qsegs[0]["phases"]["reveal"]
    assert r[1] - r[0] == pytest.approx(6)


@pytest.mark.parametrize("fmt", ["9:16", "16:9", "1:1"])
@pytest.mark.parametrize("correct", ["A", "B", "C", "D"])
def test_frames_show_stickman_beside_the_answer(fmt, correct):
    base = {"format": fmt, "resolution": 720, "template": "game_show"}
    with_sm = QuizComposer(quiz(correct), dict(base, stickman=on(think=False)))
    plain = QuizComposer(quiz(correct), base)
    P = with_sm.timeline["segments"][1]["phases"]
    cs, rs = P["countdown"][0], P["reveal"][0]
    assert ImageChops.difference(with_sm.render_frame(cs + 1), plain.render_frame(cs + 1)).getbbox() is None
    frame = with_sm.render_frame(rs + 0.6)
    diff = ImageChops.difference(frame, plain.render_frame(rs + 0.6)).convert("L").point(lambda v: 255 if v > 40 else 0)
    L = with_sm._qdata(0)["layout"]
    fx0, fy0, fx1, fy1 = L["timer"]
    w = frame.width
    left = "ABCD".index(correct) % 2 == 0
    zone = (int(fx0), int(fy0), int(fx0 + (fx1 - fx0) * 0.3), int(fy1)) if left else (int(fx1 - (fx1 - fx0) * 0.3), int(fy0), int(fx1), int(fy1))
    assert diff.crop(zone).getbbox() is not None
    other = (int(w - zone[2]), zone[1], int(w - zone[0]), zone[3])
    assert diff.crop(other).getbbox() is None


def test_stickman_leaves_when_explanation_shows():
    base = {"format": "9:16", "resolution": 720, "template": "game_show"}
    c = QuizComposer(quiz(), dict(base, stickman=on()))
    P = c.timeline["segments"][1]["phases"]
    assert P["explanation"]
    st = sm.normalize(on())
    b = sm.beats(P, st)
    assert sm.state_at(P["explanation"][0] + 1, b, st) is not None
    c.render_frame(P["explanation"][0] + 1)


def test_audio_pops_only_when_enabled():
    def pops(st):
        s = normalize_settings({"stickman": st})
        tl = build_timeline(quiz(), s)
        return [e for e in audio_events(tl, s, {}) if e[1] == "sfx:pop"]
    assert len(pops(on())) == 2
    assert pops(on(sfx=False)) == [] and pops({}) == []


def test_characters_validate_and_look_different():
    assert sm.normalize({})["character"] == "mix" and sm.normalize({"character": "evil"})["character"] == "mix"
    base = sm.pose_params("pointing", 0.4, 30)
    looks = {name: sm.draw(sm.styled(base, name, 0.4), 200, 1).tobytes() for name in sm.CHARACTERS}
    assert len(set(looks.values())) == len(sm.CHARACTERS)
    assert sm.styled(base, "serious", 0.4)["jump"] < sm.styled(base, "funny", 0.4)["jump"]


def test_character_preview_is_animated_webp():
    from PIL import Image
    import io
    still = Image.open(io.BytesIO(sm.preview("overthinker", "pointing", "celebrating", "THIS ONE!", "mix", True)))
    anim = Image.open(io.BytesIO(sm.preview("overthinker", "pointing", "celebrating", "THIS ONE!", "mix")))
    assert still.format == anim.format == "WEBP" and getattr(still, "n_frames", 1) == 1 and anim.n_frames > 30


def test_video_frame_uses_the_character():
    base = {"format": "9:16", "resolution": 720, "template": "game_show"}
    a = QuizComposer(quiz(), dict(base, stickman=on(think=False)))
    b = QuizComposer(quiz(), dict(base, stickman=on(think=False, character="cool")))
    t = a.timeline["segments"][1]["phases"]["reveal"][0] + 0.6
    assert ImageChops.difference(a.render_frame(t), b.render_frame(t)).getbbox() is not None


@pytest.mark.parametrize("name", ["doodle", "sketch", "chewer", "office", "hmm", "mannequin", "detective", "scientist", "ninja", "robot", "hero"])
def test_new_styles_draw_every_pose(name):
    assert name in sm.CHARACTERS
    for pose in sm.POSES:
        img = sm.draw(sm.styled(sm.pose_params(pose, 0.4, 30, name), name, 0.4), 200, -1)
        assert img.getbbox() is not None and img.getpixel((0, 0))[3] == 0


def test_hmm_sitter_sits_only_while_thinking():
    assert sm.pose_params("thinking", 0.3, 30, "hmm").get("seat") is True
    assert not sm.pose_params("pointing", 0.3, 30, "hmm").get("seat")
    assert sm.styled(sm.pose_params("thinking", 0.3, 30, "hmm"), "hmm", 0.3)["jump"] < 0


def test_ninja_flips_and_robot_moves_in_steps():
    flip = sm.styled(sm.pose_params("celebrating", 0.35, 30, "ninja"), "ninja", 0.35)
    assert 0 < flip["spin"] < 360 and sm.styled(sm.pose_params("celebrating", 1.0, 30, "ninja"), "ninja", 1.0)["spin"] == 0
    P = build_timeline(quiz(), normalize_settings({"stickman": on()}))["segments"][1]["phases"]
    st = sm.normalize(on(character="robot"))
    b = sm.beats(P, st)
    t = b["celebrate"] + 0.3
    assert sm.params_at(sm.state_at(t, b, st), 30, "robot") == sm.params_at(sm.state_at(t + 0.05, b, st), 30, "robot")


@pytest.mark.parametrize("mode", list(sm.EXPLAIN_MODES))
@pytest.mark.parametrize("fmt", ["9:16", "16:9"])
def test_explainer_stickman_is_opt_in(mode, fmt):
    assert normalize_settings({})["stickman"]["explain"] == "mix"
    st = sm.normalize({"explain": "dance", "explain_side": "up", "explain_bubble": "<b>"})
    assert (st["explain"], st["explain_side"], st["explain_bubble"]) == ("mix", "mix", sm.DEFAULTS["explain_bubble"])
    base = {"format": fmt, "resolution": 720, "template": "game_show", "stickman": {"explain": "off"}}
    plain = QuizComposer(quiz(), base)
    shown = QuizComposer(quiz(), dict(base, stickman={"explain": mode, "explain_side": "right"}))
    ex = plain.timeline["segments"][1]["phases"]["explanation"]
    stack = shown._qdata(0)["stack"]
    assert stack["fig"] == mode
    assert stack["beside"] == (fmt == "16:9" and mode != "hold")
    assert ImageChops.difference(plain.render_frame(ex[0] + 1), shown.render_frame(ex[0] + 1)).getbbox() is not None
    assert sm.explain_preview("classic", mode, "right", "FUN FACT!")[:4] == b"RIFF"


def test_ai_question_picture_waits_for_the_explanation(tmp_path):
    from PIL import Image
    Image.new("RGB", (400, 300), (200, 30, 30)).save(tmp_path / "pic.png")
    q = quiz()
    q["questions"][0].update(image="pic.png", visual="ai")
    c = QuizComposer(q, {"format": "9:16", "resolution": 720}, assets_dir=tmp_path)
    data = c._qdata(0)
    assert data["layout"]["image"] is None and "image" not in data
    assert data["stack"]["pic"] is not None
    q["questions"][0]["visual"] = "user"
    assert "image" in QuizComposer(q, {"format": "9:16", "resolution": 720}, assets_dir=tmp_path)._qdata(0)


def test_think_pose_is_validated_and_used_during_countdown():
    assert sm.normalize({})["think_pose"] == "thinking" and sm.normalize({"think_pose": "dab"})["think_pose"] == "thinking"
    st = sm.normalize({"enabled": True, "think_pose": "scratching", "celebration": "dancing"})
    b = sm.beats({"countdown": (0.0, 3.0), "reveal": (3.0, 7.0)}, st)
    assert sm.state_at(1.0, b, st)["pose"] == "scratching" and sm.state_at(6.5, b, st)["pose"] == "dancing"
    assert {sm.pick(sm.normalize({"think_pose": "mix"}), i)["think_pose"] for i in range(4)} == set(sm.THINKS)


@pytest.mark.parametrize("pose", ["dancing", "laughing", "clapping", "scratching", "tapping", "shrugging"])
def test_new_poses_move(pose):
    a = sm.draw(sm.styled(sm.pose_params(pose, 0.1, 25.0, "classic"), "classic", 0.1), 150, 1)
    b = sm.draw(sm.styled(sm.pose_params(pose, 0.35, 25.0, "classic"), "classic", 0.35), 150, 1)
    assert ImageChops.difference(a, b).getbbox() is not None
