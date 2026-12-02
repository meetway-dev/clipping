import json
import threading

from core.ollama_manager import OllamaManager


def build_manager():
    manager = object.__new__(OllamaManager)
    manager._request_state = threading.local()
    return manager


def test_generated_top_caption_hooks_are_specific_and_validated(monkeypatch):
    manager = build_manager()
    captured = {}
    response_hooks = [
        {"type": "Curiosity", "hook": "Why every millisecond between beats matters"},
        {"type": "Question", "hook": "What happens between each heartbeat"},
        {"type": "Explainer", "hook": "What heart rate variability actually measures"},
        {"type": "Detail", "hook": "Your heartbeats aren't perfectly evenly spaced"},
        {"type": "Mechanism", "hook": "How HRV measures beat to beat changes"},
        {"type": "Duplicate", "hook": "Why every millisecond between beats matters"},
        {"type": "Too long", "hook": "This hook contains far too many words to fit into the top caption area"},
    ]

    def fake_generate(**kwargs):
        captured.update(kwargs)
        return json.dumps(response_hooks)

    monkeypatch.setattr(manager, "generate", fake_generate)

    hooks = manager.generate_viral_hooks(
        "Heart rate variability measures the time between heartbeats in milliseconds.",
        "HRV Explained",
    )

    assert len(hooks) == 5
    assert len({item["hook"].casefold() for item in hooks}) == 5
    assert all(5 <= len(item["hook"].split()) <= 10 for item in hooks)
    assert "Do not invent statistics" in captured["prompt"]
    assert "HRV Explained" in captured["prompt"]


def test_offline_top_caption_hooks_use_the_clip_topic_without_fake_claims(monkeypatch):
    manager = build_manager()
    monkeypatch.setattr(manager, "generate", lambda **_kwargs: None)

    hooks = manager.generate_viral_hooks(
        "Heart rate variability asks how much variation exists between heartbeats.",
        "HRV Explained",
    )

    assert len(hooks) == 10
    assert hooks[0]["hook"] == "Your heart rate doesn't tell the whole story"
    assert all("99%" not in item["hook"] for item in hooks)
    assert all(len(item["hook"]) <= 75 for item in hooks)
