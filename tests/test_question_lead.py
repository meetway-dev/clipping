from core.viral_detector import ViralDetector


def _sent(text, start, end):
    tokens = text.split()
    step = (end - start) / len(tokens)
    words = [
        {"word": t, "start": round(start + i * step, 2), "end": round(start + (i + 1) * step, 2)}
        for i, t in enumerate(tokens)
    ]
    return {"text": text, "start": start, "end": end, "words": words}


def _clip(start, end):
    return {"start": start, "end": end, "duration": end - start, "full_transcript": "Answer.", "virality_score": 90}


def test_answer_clip_starts_at_host_question():
    sentences = [
        _sent("Thanks for being here today.", 0.0, 2.0),
        _sent("What made you quit your job?", 2.5, 5.0),
        _sent("Honestly I was burned out after ten years.", 5.5, 9.0),
        _sent("So I took a leap and started my company.", 9.2, 30.0),
    ]
    out = ViralDetector._lead_with_question(sentences, [_clip(5.4, 30.2)], max_seconds=60)
    assert out[0]["start"] == 2.35
    assert out[0]["lead_question"] == "What made you quit your job?"
    assert out[0]["full_transcript"].startswith("What made you quit")


def test_long_rambling_question_is_trimmed_to_its_core():
    question = _sent(
        "So yeah we were talking before the show about your trip and the weather and all that, "
        "but what actually made you quit your job?",
        2.0, 16.0,
    )
    sentences = [_sent("Welcome back.", 0.0, 1.5), question, _sent("I was burned out completely.", 16.5, 40.0)]
    out = ViralDetector._lead_with_question(sentences, [_clip(16.4, 40.2)], max_seconds=60)
    assert 9.0 < out[0]["start"] < 16.0
    assert out[0]["lead_question"].lower().startswith("what actually made you quit")


def test_short_why_keeps_its_setup_sentence():
    sentences = [
        _sent("You left Google after ten years.", 1.0, 3.5),
        _sent("Why?", 3.7, 4.2),
        _sent("Because the work stopped being fun for me.", 4.8, 30.0),
    ]
    out = ViralDetector._lead_with_question(sentences, [_clip(4.7, 30.2)], max_seconds=60)
    assert out[0]["start"] == 0.85
    assert out[0]["lead_question"].startswith("You left Google")


def test_monologue_clip_is_unchanged():
    sentences = [
        _sent("I started this channel in my garage.", 0.0, 3.0),
        _sent("Nobody watched for two whole years.", 3.2, 6.0),
        _sent("Then one video changed everything for me.", 6.2, 30.0),
    ]
    clip = _clip(3.1, 30.2)
    assert ViralDetector._lead_with_question(sentences, [clip], max_seconds=60) == [clip]


def test_clip_already_on_question_or_far_question_is_unchanged():
    sentences = [
        _sent("What made you quit?", 0.0, 2.0),
        _sent("I was burned out after ten long years.", 10.0, 35.0),
    ]
    far = _clip(9.9, 35.2)
    on_q = _clip(0.0, 35.2)
    assert ViralDetector._lead_with_question(sentences, [far, on_q], max_seconds=60) == [far, on_q]


def test_extension_respects_max_duration():
    sentences = [
        _sent("What made you quit your job?", 0.0, 3.0),
        _sent("I was burned out after ten long years.", 3.5, 70.0),
    ]
    clip = _clip(3.4, 70.2)
    assert ViralDetector._lead_with_question(sentences, [clip], max_seconds=60) == [clip]
