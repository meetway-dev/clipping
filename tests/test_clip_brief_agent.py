from core.ai_engine import AIEngineError
from core.clip_brief_agent import ClipBriefAgent
import core.clip_brief_agent as clip_brief_agent_module


def test_clip_brief_agent_returns_validated_transcript_grounded_content(monkeypatch):
    captured = {}

    class FakeEngine:
        def generate_json(self, prompt, **kwargs):
            captured["prompt"] = prompt
            captured["kwargs"] = kwargs
            return {
                "summary": "The speaker explains how sleep supports brain health.",
                "key_points": ["Deep sleep supports waste clearance.", "The clip links sleep to brain health."],
            }, {"source": "ollama", "model": "test-model", "warning": None}

    monkeypatch.setattr(
        clip_brief_agent_module.MultiModelAIEngine,
        "get_instance",
        classmethod(lambda cls: FakeEngine()),
    )

    brief = ClipBriefAgent().create_brief(
        transcript="Deep sleep supports brain health and clears waste.",
        topic="Sleep and brain health",
    )

    assert brief["summary"].startswith("The speaker explains")
    assert brief["key_points"] == [
        "Deep sleep supports waste clearance.",
        "The clip links sleep to brain health.",
    ]
    assert "Deep sleep supports brain health" in captured["prompt"]
    assert captured["kwargs"]["role"] == "primary"


def test_clip_brief_agent_falls_back_to_transcript_when_ai_is_unavailable(monkeypatch):
    class FakeEngine:
        def generate_json(self, *_args, **_kwargs):
            raise AIEngineError("AI is offline")

    monkeypatch.setattr(
        clip_brief_agent_module.MultiModelAIEngine,
        "get_instance",
        classmethod(lambda cls: FakeEngine()),
    )

    brief = ClipBriefAgent().create_brief(
        transcript="First point is discussed. Second point follows. The speaker closes with a final lesson."
    )

    assert brief["source"] == "transcript_fallback"
    assert brief["summary"] == "First point is discussed. Second point follows. The speaker closes with a final lesson."
    assert brief["key_points"] == [
        "First point is discussed.",
        "Second point follows.",
        "The speaker closes with a final lesson.",
    ]
    assert brief["warning"] == "AI is offline"
