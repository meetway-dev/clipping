from core.ai_engine import AIEngineError, PANEL_AGENTS
from core.clip_hints import parse_clip_notes
from tests.test_ai_engine import make_engine


MIXED = """Why sleep matters 0:15:12-0:15:48
The morning routine 1:02:30
Find the part where he talks about his first failed business
Topics: money mistakes, discipline, AI tools
"""


def test_mixed_paste_keeps_timestamps_and_collects_brief():
    notes = parse_clip_notes(MIXED)

    assert [h["start"] for h in notes["hints"]] == [912.0, 3750.0]
    assert "first failed business" in notes["brief"]
    assert "money mistakes" in notes["brief"]
    assert "0:15:12" not in notes["brief"]


def test_timestamps_only_paste_has_no_brief():
    assert parse_clip_notes("0:10-0:50\n1:00-1:40")["brief"] == ""
    assert parse_clip_notes("hello")["brief"] == ""


def sentences(n=2):
    return [{"start": i * 20.0, "end": i * 20.0 + 20.0, "text": f"Line {i}."} for i in range(n)]


def test_brief_reaches_the_clip_picker(tmp_path):
    engine = make_engine(tmp_path)
    prompts = []

    def fake_generate_json(prompt, **_kwargs):
        prompts.append(prompt)
        return {"clips": [{"start_id": 0, "end_id": 1, "title": "T", "hook": "A hook line here",
                           "virality_score": 80}]}, {"model": "m"}

    engine.generate_json = fake_generate_json
    engine.select_clip_candidates(sentences(), 10, 50, 1, "fast", brief="His first failed business")

    assert "CREATOR BRIEF" in prompts[0] and "His first failed business" in prompts[0]
    assert prompts[0].index("<brief>") < prompts[0].index("Transcript:")


def panel_engine(tmp_path, panel_ok=True):
    engine = make_engine(tmp_path)
    engine._semantic_dedupe = lambda cands, _s: (cands, None)
    calls = {"panel": 0, "producer": [], "plain": 0}

    def fake_generate_json(prompt, **_kwargs):
        if "Find up to" in prompt:
            return {"clips": [{"start_id": 0, "end_id": 1, "title": "T", "hook": "Old weak hook here",
                               "virality_score": 70}]}, {"model": "picker"}
        if "editorial panel" in prompt and "You are the producer" not in prompt:
            calls["panel"] += 1
            if not panel_ok:
                raise AIEngineError("offline")
            return {"notes": [{"index": 0, "score": 88, "note": "Strong payoff.",
                               "hook": "He lost everything in one week"}]}, {"model": "critic"}
        if "You are the producer" in prompt:
            calls["producer"].append(prompt)
            return {"ranking": [{"index": 0, "score": 90, "reason": "Panel agrees",
                                 "hook": "He lost everything in one week"}]}, {"model": "producer"}
        calls["plain"] += 1
        return {"ranking": [{"index": 0, "score": 60, "reason": "ok"}]}, {"model": "reviewer"}

    engine.generate_json = fake_generate_json
    return engine, calls


def test_panel_debates_then_producer_decides(tmp_path):
    engine, calls = panel_engine(tmp_path)
    result = engine.select_clip_candidates(sentences(), 10, 50, 1, "maximum_quality")
    clip = result["candidates"][0]

    assert calls["panel"] == len(PANEL_AGENTS) and calls["plain"] == 0
    producer = calls["producer"][0]
    assert "Panel discussion:" in producer
    assert all(name in producer for _key, name, _focus in PANEL_AGENTS)
    assert clip["hook"] == "He lost everything in one week"
    assert clip["draft_hook"] == "Old weak hook here"
    assert set(clip["panel"]) == {key for key, _name, _focus in PANEL_AGENTS}
    assert clip["virality_score"] == 82


def test_panel_failure_falls_back_to_single_reviewer(tmp_path):
    engine, calls = panel_engine(tmp_path, panel_ok=False)
    result = engine.select_clip_candidates(sentences(), 10, 50, 1, "maximum_quality")

    assert calls["plain"] == 1 and calls["producer"] == []
    assert result["candidates"][0]["hook"] == "Old weak hook here"
    assert any("skipped" in w for w in result["provenance"]["warnings"])


def test_balanced_mode_skips_the_panel(tmp_path):
    engine, calls = panel_engine(tmp_path)
    engine.select_clip_candidates(sentences(), 10, 50, 1, "balanced")

    assert calls["panel"] == 0 and calls["plain"] == 1
