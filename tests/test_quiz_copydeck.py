import random

from core.quiz.copydeck import EXAMPLE, FIELDS, align_copy, fresh_copy, parse_copy
from core.quiz.timeline import normalize_settings

QUIZ = {"title": "Capitals", "questions": [{"question": f"Q{i}"} for i in range(10)]}


def test_example_fills_every_slot_without_ai():
    out = align_copy(EXAMPLE, llm=lambda p: 1 / 0)
    assert set(out["copy"]) == set(FIELDS) and not out["unmatched"] and not out["ai"]
    assert out["copy"]["hook_sub"] == "The last one is almost impossible." and out["copy"]["thumbnail.badge"] == "Hard mode"


def test_labels_sections_and_loose_keys():
    c = parse_copy("- **Intro title**: Big Test\n## Outro\nMessage = Score below\nCTA: Follow us\nHook: 99% fail\nThumbnail badge - Hard")["copy"]
    assert c == {"intro_title": "Big Test", "outro_subtitle": "Score below", "outro_cta": "Follow us", "hook_text": "99% fail", "thumbnail.badge": "Hard"}


def test_rough_text_goes_to_ai_and_labels_win():
    seen = []

    def llm(prompt):
        seen.append(prompt)
        return {"hook_text": "ONLY 1% WIN", "intro_title": "ignored", "thumbnail": {"badge": "IQ TEST"}, "outro_cta": 5}
    out = align_copy("Intro title: Mine\nonly 1% win this one lol\nput iq test on the cover", llm=llm)
    assert "<notes>" in seen[0] and out["ai"] and not out["unmatched"]
    assert out["copy"] == {"intro_title": "Mine", "hook_text": "ONLY 1% WIN", "thumbnail.badge": "IQ TEST"}
    failed = align_copy("rough words only", llm=lambda p: 1 / 0)
    assert failed["copy"] == {} and failed["unmatched"] == ["rough words only"] and not failed["ai"]


def test_fresh_copy_replaces_only_stock_text_and_varies():
    s = normalize_settings({})
    picks = {tuple(sorted(fresh_copy(QUIZ, s, random.Random(i)).items())) for i in range(12)}
    assert len(picks) > 3
    one = fresh_copy(QUIZ, s, random.Random(1))
    assert set(one) == {"intro_subtitle", "outro_title", "outro_subtitle", "outro_cta"} and "{q}" not in "".join(one.values())
    assert fresh_copy(QUIZ, {**s, "outro_cta": "MY OWN CTA"}, random.Random(1)).get("outro_cta") is None
