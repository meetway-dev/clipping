from core.ai_engine import MultiModelAIEngine
from core.sentence_aligner import SemanticSentenceAligner
from core.viral_detector import ViralDetector


def words_from(spec):
    return [{"word": w, "start": s, "end": e} for w, s, e in spec]


def test_short_terminal_fragment_merges_into_previous_sentence():
    segments = [{
        "start": 0.0,
        "end": 6.0,
        "text": "",
        "words": words_from([
            ("I", 0.0, 0.2), ("trained", 0.2, 0.5), ("every", 0.5, 0.8), ("single", 0.8, 1.1),
            ("day.", 2.2, 2.5),
            ("So", 2.7, 2.9), ("the", 2.9, 3.0), ("result", 3.0, 3.4), ("was", 3.4, 3.6), ("huge.", 3.6, 4.0),
        ]),
    }]
    sentences = SemanticSentenceAligner.reconstruct_sentences(segments)
    assert sentences[0]["text"] == "I trained every single day."
    assert sentences[1]["text"].startswith("So the result")


def test_candidate_uses_sentence_ids_over_timestamps():
    chunk = [
        {"sid": 10, "start": 0.0, "end": 5.0, "text": "Why?"},
        {"sid": 11, "start": 5.0, "end": 40.0, "text": "Because."},
        {"sid": 12, "start": 40.0, "end": 70.0, "text": "Done."},
    ]
    entry = {"start_id": "S10", "end_id": 12, "start": 3.0, "end": 50.0, "title": "T", "hook": "Hook here now",
             "type": "qa", "question": "Why?"}
    cand = MultiModelAIEngine._validate_candidate(entry, chunk, 60.0, 90.0)
    assert cand["start"] == 0.0 and cand["end"] == 70.0
    assert cand["clip_type"] == "qa" and cand["question"] == "Why?"


def test_prompt_lists_sentence_ids():
    prompt = MultiModelAIEngine._candidate_prompt([{"sid": 7, "start": 1.0, "end": 2.0, "text": "Hello there."}], 30, 60, 2)
    assert "S7 [1.0-2.0] Hello there." in prompt
    assert "start_id" in prompt and "end_id" in prompt


def test_finalize_edges_cut_in_silence_and_drop_overlaps():
    sentences = [
        {"words": words_from([("a", 0.0, 0.4), ("b", 0.5, 0.9)])},
        {"words": words_from([("c", 2.0, 2.4), ("d", 2.5, 3.0)])},
        {"words": words_from([("e", 4.0, 4.4), ("f", 4.5, 5.0)])},
    ]
    clips = [
        {"start": 1.85, "end": 3.25, "virality_score": 90},
        {"start": 1.9, "end": 5.2, "virality_score": 80},
    ]
    out = ViralDetector._finalize_clip_edges(sentences, clips)
    assert len(out) == 1
    assert out[0]["start"] == 1.7 and out[0]["end"] == 3.45
    assert 0.9 < out[0]["start"] < 2.0 and 3.0 < out[0]["end"] < 4.0


def test_short_id_pick_extends_to_minimum_duration():
    chunk = [
        {"sid": 0, "start": 0.0, "end": 10.0, "text": "Why?"},
        {"sid": 1, "start": 10.0, "end": 20.0, "text": "First."},
        {"sid": 2, "start": 20.0, "end": 35.0, "text": "Second."},
        {"sid": 3, "start": 35.0, "end": 50.0, "text": "Third."},
    ]
    entry = {"start_id": 0, "end_id": 1, "title": "T", "hook": "Hook words here"}
    cand = MultiModelAIEngine._validate_candidate(entry, chunk, 30.0, 60.0)
    assert cand["start"] == 0.0 and cand["end"] == 35.0
