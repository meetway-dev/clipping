from PIL import Image

from core.image_studio import ImageStudioError
from core.quiz import visuals
from core.quiz.thumbnail import render_thumbnail
from core.quiz.timeline import normalize_settings

QUIZ = {"title": "Animals", "questions": [
    {"question": "Which animal sleeps up to 22 hours a day?", "options": [{"id": "A", "text": "Koala"}, {"id": "B", "text": "Dog"}],
     "correctAnswer": "A"},
    {"question": "What is 7 x 8?", "options": [{"id": "A", "text": "56"}, {"id": "B", "text": "54"}], "correctAnswer": "A"},
    {"question": "Which country uses this flag?", "options": [{"id": "A", "text": "Brazil"}, {"id": "B", "text": "Chile"}], "correctAnswer": "A"},
    {"question": "Odd one out", "grid": {"rows": 2}},
]}


class FakeStudio:
    def __init__(self, fail=()):
        self.fail = set(fail)
        self.calls = []
        self.freed = 0
        self.last_error = ""

    def models(self):
        return ["zimage", "upscaler"]

    def ensure_running(self):
        return True

    def generate(self, task, prompt, size, cancelled=None):
        self.calls.append((task, prompt, size))
        if task in self.fail:
            raise ImageStudioError("boom")
        return Image.new("RGB", size, "green"), "zimage"

    def free(self):
        self.freed += 1


BG_ON = {"ai_visuals": {"background": True}}


def good_llm(prompt):
    return {"background": "A softly blurred eucalyptus forest at dawn. No text or logos anywhere.",
            "thumbnail": "A shocked young man pointing left, placed in the lower half, bright yellow background.",
            "questions": [{"i": 0, "image": True, "prompt": "A sleepy koala curled up in a eucalyptus tree."},
                          {"i": 1, "image": False, "prompt": ""},
                          {"i": 2, "image": True, "prompt": "A waving national flag on a pole."}]}


def test_settings_defaults_and_normalization():
    s = normalize_settings({"ai_visuals": {"questions": 0, "generated": {"background_image": "a.png", "evil": "x"}}})
    assert s["ai_visuals"] == {"background": False, "background_prompt": "", "questions": False, "thumbnail": True,
                               "generated": {"background_image": "a.png"}}
    assert s["thumbnail_image"] == ""


def test_needs_respects_existing_and_removed_images():
    assert not visuals.needs(QUIZ, {})["background"]
    n = visuals.needs(QUIZ, BG_ON)
    assert n["background"] and n["thumbnail"] and n["questions"] == [0, 1, 2]
    quiz = {"questions": [dict(QUIZ["questions"][0], image="mine.png"), dict(QUIZ["questions"][1], visual="skip")]}
    s = {"background_image": "mine.png", "ai_visuals": {"generated": {"thumbnail_image": "old.png"}}}
    n = visuals.needs(quiz, s)
    assert not visuals.any_needed(n)


def test_prompt_filters_block_answer_leaks_and_banned_subjects():
    q = QUIZ["questions"][0]
    assert visuals.safe_question_prompt("A koala in a tree eating leaves.", q) == ""
    assert visuals.safe_question_prompt("A sleepy furry animal hugging a branch. No text.", q) == "A sleepy furry animal hugging a branch."
    assert visuals.safe_question_prompt("A world map with pins.", QUIZ["questions"][2]) == ""
    assert visuals.clean_prompt("A calm blue science lab. There is no text or logo.") == "A calm blue science lab."


def test_plan_uses_llm_and_filters(monkeypatch):
    p = visuals.plan(QUIZ, {}, visuals.needs(QUIZ, {}), llm=good_llm)
    assert p["source"] == "ai"
    assert p["background"] == "A softly blurred eucalyptus forest at dawn."
    assert p["questions"] == {0: "", 1: "", 2: ""}


def test_plan_falls_back_without_llm():
    def broken(prompt):
        raise RuntimeError("offline")
    p = visuals.plan(QUIZ, {"format": "16:9"}, visuals.needs(QUIZ, {}), llm=broken)
    assert p["source"] == "fallback" and "left half" in p["thumbnail"] and p["questions"] == {}


def test_fill_generates_saves_and_marks(tmp_path):
    def llm(prompt):
        data = good_llm(prompt)
        data["questions"][0]["prompt"] = "A sleepy furry grey animal curled up in a eucalyptus tree."
        return data
    studio = FakeStudio()
    released = []
    out = visuals.fill(QUIZ, {"format": "9:16", **BG_ON}, tmp_path, studio=studio, llm=llm, release_llm=lambda: released.append(1))
    s, q, r = out["settings"], out["quiz"]["questions"], out["report"]
    assert released == [1] and studio.freed == 1
    assert [c[0] for c in studio.calls] == ["background", "hero", "question"]
    assert studio.calls[0][2] == (1080, 1920) and studio.calls[1][2] == (1080, 1920)
    assert (tmp_path / s["background_image"]).is_file() and s["ai_visuals"]["generated"]["background_image"] == s["background_image"]
    assert s["thumbnail_image"] and q[0]["visual"] == "ai" and (tmp_path / q[0]["image"]).is_file()
    assert q[1]["visual"] == "skip" and q[2]["visual"] == "skip" and "visual" not in q[3]
    assert r["changed"] and r["errors"] == []
    again = visuals.fill(out["quiz"], s, tmp_path, studio=FakeStudio(), llm=llm)
    assert again["report"]["generated"] == []


def test_fill_reports_errors_and_keeps_going(tmp_path):
    studio = FakeStudio(fail={"background"})
    out = visuals.fill(QUIZ, BG_ON, tmp_path, studio=studio, llm=good_llm)
    assert out["settings"]["background_image"] == "" and out["settings"]["thumbnail_image"]
    assert out["report"]["errors"] and studio.freed == 1


def test_user_background_prompt_wins_and_only_limits_fill(tmp_path):
    s = {"ai_visuals": {"background": True, "background_prompt": "  A misty mountain lake at sunrise.  "}}
    p = visuals.plan(QUIZ, s, visuals.needs(QUIZ, s), llm=good_llm)
    assert p["background"] == "A misty mountain lake at sunrise."
    studio = FakeStudio()
    out = visuals.fill(QUIZ, s, tmp_path, studio=studio, llm=good_llm, only="background")
    assert [c[0] for c in studio.calls] == ["background"] and studio.calls[0][1] == "A misty mountain lake at sunrise."
    assert out["settings"]["background_image"] and not out["settings"]["thumbnail_image"]


def test_background_prompt_tries_a_different_idea():
    seen = []
    def llm(prompt):
        seen.append(prompt)
        return {"background": "A cozy library with warm lamps, softly blurred."}
    r = visuals.background_prompt(QUIZ, {}, avoid="A forest at dawn.", llm=llm)
    assert r == {"prompt": "A cozy library with warm lamps, softly blurred.", "theme": "", "source": "ai"} and "A forest at dawn." in seen[0]
    def broken(prompt):
        raise RuntimeError("offline")
    r = visuals.background_prompt(QUIZ, {}, llm=broken)
    assert r["source"] == "fallback" and "Animals" in r["prompt"]


def test_user_prompt_keeps_custom_words_and_expands_short_ideas():
    assert visuals.user_prompt("An old pirate map on a wooden desk with candles.") == "An old pirate map on a wooden desk with candles."
    assert visuals.user_prompt("Deep space nebula. No text or letters.") .startswith("Deep space nebula, as a detailed photographic background")
    assert visuals.user_prompt("   ") == ""
    s = {"ai_visuals": {"background": True, "background_prompt": "jungle"}}
    p = visuals.plan(QUIZ, s, {"background": True, "thumbnail": False, "questions": []}, llm=lambda _: 1 / 0)
    assert p["source"] == "user" and p["background"].startswith("jungle, as a detailed")


def test_background_idea_reads_every_question_and_returns_theme():
    quiz = {"title": "Quiz", "questions": [{"question": f"Which organ number {i}?"} for i in range(12)]}
    seen = []
    def llm(prompt):
        seen.append(prompt)
        return {"theme": "human body", "background": "A softly lit anatomy lab with glass cabinets."}
    r = visuals.background_prompt(quiz, {}, llm=llm)
    assert r["theme"] == "human body" and "Which organ number 11?" in seen[0]


def test_merge_keeps_server_images_until_client_knows():
    stored = {"settings": normalize_settings({"background_image": "bg.png", "ai_visuals": {"generated": {"background_image": "bg.png"}}}),
              "quiz": {"questions": [dict(QUIZ["questions"][0], image="q.png", visual="ai")]}}
    stale_quiz = {"questions": [dict(QUIZ["questions"][0])]}
    q, s = visuals.merge_ai_visuals(stored, stale_quiz, {"template": "neon"})
    assert s["background_image"] == "bg.png" and s["ai_visuals"]["generated"]["background_image"] == "bg.png"
    assert q["questions"][0]["image"] == "q.png" and q["questions"][0]["visual"] == "ai"
    removed = {"background_image": "", "ai_visuals": {"generated": {"background_image": "bg.png"}}}
    q, s = visuals.merge_ai_visuals(stored, {"questions": [dict(QUIZ["questions"][0], visual="ai")]}, removed)
    assert s["background_image"] == "" and "image" not in q["questions"][0]
    edited = {"questions": [dict(QUIZ["questions"][0], question="Changed?")]}
    q, _ = visuals.merge_ai_visuals(stored, edited, {})
    assert "visual" not in q["questions"][0]


def test_thumbnail_uses_ai_picture(tmp_path):
    Image.new("RGB", (1280, 720), (10, 200, 30)).save(tmp_path / "hero.png")
    quiz = {"title": "Animals", "questions": [QUIZ["questions"][0]]}
    img = render_thumbnail(quiz, {"format": "16:9", "thumbnail_image": "hero.png", "thumbnail": {"headline": "HI"}}, tmp_path)
    assert img.size == (1280, 720)
    assert img.getpixel((1200, 360))[1] > 150


def test_ai_background_keeps_template_contrast(tmp_path):
    from core.quiz.composer import QuizComposer
    Image.new("RGB", (540, 960), (0, 0, 0)).save(tmp_path / "bg.png")
    quiz = {"title": "Animals", "questions": [QUIZ["questions"][0]]}
    base = {"format": "9:16", "template": "notebook", "background_image": "bg.png"}
    upload = QuizComposer(quiz, base, tmp_path, size=(270, 480))._background(0).getpixel((135, 400))
    ai = QuizComposer(quiz, dict(base, ai_visuals={"generated": {"background_image": "bg.png"}}), tmp_path,
                      size=(270, 480))._background(0).getpixel((135, 400))
    assert sum(ai) > sum(upload) + 300


def test_channel_watermark_only_on_default_templates(tmp_path):
    from core.quiz.composer import QuizComposer
    from PIL import ImageChops
    quiz = {"title": "Animals", "questions": [QUIZ["questions"][0]]}

    def marked(tpl):
        a, b = (QuizComposer(quiz, {"format": "9:16", "template": tpl, "channel_name": n}, tmp_path, size=(270, 480))._background(0)
                for n in ("QuizVerse", ""))
        return ImageChops.difference(a, b).getbbox() is not None
    assert marked("notebook")
    assert not marked("mz_moon")


def test_thumbnail_channel_name_only_on_default_templates(tmp_path):
    from PIL import ImageChops
    quiz = {"title": "Animals", "questions": [QUIZ["questions"][0]]}

    def marked(tpl):
        a, b = (render_thumbnail(quiz, {"format": "16:9", "template": tpl, "channel_name": n, "thumbnail": {"headline": "HI"}}, tmp_path)
                for n in ("QuizVerse", ""))
        return ImageChops.difference(a, b).getbbox() is not None
    assert marked("notebook")
    assert not marked("mz_moon")
