from core.ai_engine import MultiModelAIEngine
from core.viral_detector import ViralDetector


def make_question_answer_sentences():
    sentence_data = [
        (0.0, 5.0, "Why do creators burn out so quickly?", False),
        (5.0, 30.0, "They focus on short-term metrics instead of sustainable work.", False),
        (30.0, 55.0, "I used to work fourteen hours every day and ignored my health.", False),
        (55.0, 80.0, "Then my relationships suffered and my content became worse.", False),
        (80.0, 105.0, "I changed my schedule and protected time for creative focus.", False),
        (105.0, 124.0, "That is why this boundary changed everything for me.", True),
    ]
    return [
        {
            "start": start,
            "end": end,
            "text": text,
            "is_conclusion": is_conclusion,
            "is_hanging_end": False,
            "is_dependent_start": False,
            "is_hook": text.endswith("?"),
            "word_count": len(text.split()),
        }
        for start, end, text, is_conclusion in sentence_data
    ]


def test_question_clip_keeps_conclusion_and_uses_grace_seconds():
    sentences = make_question_answer_sentences()
    detector = ViralDetector()

    clips = detector._detect_viral_highlights(sentences, 60.0, 120.0, 1)

    assert len(clips) == 1
    clip = clips[0]
    assert clip["hook"] == sentences[0]["text"]
    assert clip["full_transcript"].endswith(sentences[-1]["text"])
    assert 120.0 < clip["duration"] <= 130.0


def test_ai_question_snap_extends_to_conclusion_within_grace_seconds():
    sentences = make_question_answer_sentences()
    detector = ViralDetector()
    candidate = {
        "start": 0.0,
        "end": 70.0,
        "title": "COMPLETE ANSWER",
        "hook": sentences[0]["text"],
        "virality_score": 90,
    }

    clips = detector._snap_llm_clips(sentences, [candidate], 60.0, 120.0)

    assert len(clips) == 1
    assert clips[0]["full_transcript"].endswith(sentences[-1]["text"])
    assert clips[0]["duration"] <= 130.0


def test_ai_candidate_validation_allows_only_ten_second_grace():
    chunk = [{"start": 0.0}, {"end": 200.0}]
    candidate = {"start": 0.0, "end": 129.0, "title": "Topic", "hook": "Opening"}

    assert MultiModelAIEngine._validate_candidate(candidate, chunk, 60.0, 120.0)
    candidate["end"] = 130.01
    assert MultiModelAIEngine._validate_candidate(candidate, chunk, 60.0, 120.0) is None
