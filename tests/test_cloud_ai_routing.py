import json

import pytest
from fastapi.testclient import TestClient

from core.ai_engine import AIEngineError, MultiModelAIEngine
from core.cloud_providers import BaseCloudProvider, CloudProviderError, CloudProviderRegistry, ProviderSpec
from tests.test_ai_engine import FakeOllamaClient


class FakeCloudProvider(BaseCloudProvider):
    def __init__(self, provider_id="gemini", healthy=True, fail_chat=False, quota_error=False):
        super().__init__()
        self.spec = ProviderSpec(
            provider_id=provider_id,
            display_name=f"Fake {provider_id.title()}",
            description="Test cloud provider",
            default_model=f"{provider_id}-2.5-flash",
            recommended_models=[f"{provider_id}-2.5-flash"],
        )
        self.healthy = healthy
        self.fail_chat = fail_chat
        self.quota_error = quota_error
        self.health_calls = 0
        self.chat_calls = []

    def health_check(self, api_key: str, model=None, timeout=10.0):
        self.health_calls += 1
        if not api_key:
            return {"ok": False, "provider": self.spec.provider_id, "model": model or self.spec.default_model, "error": "Missing key"}
        if not self.healthy:
            return {
                "ok": False,
                "provider": self.spec.provider_id,
                "model": model or self.spec.default_model,
                "error": "Quota exceeded" if self.quota_error else "Cloud unreachable",
                "quota_exhausted": self.quota_error,
            }
        return {"ok": True, "provider": self.spec.provider_id, "model": model or self.spec.default_model, "latency_ms": 42.0, "error": None}

    def chat(self, api_key: str, messages, system_prompt="", model=None, timeout=90.0, json_mode=False):
        self.chat_calls.append({"messages": list(messages), "system_prompt": system_prompt, "model": model, "json_mode": json_mode})
        if self.fail_chat:
            raise CloudProviderError(
                "429 Quota exceeded" if self.quota_error else "Upstream failure",
                provider=self.spec.provider_id,
                status_code=429 if self.quota_error else 503,
                quota_exhausted=self.quota_error,
            )
        last_user = messages[-1]["content"]
        if json_mode and "Find up to" in last_user:
            text = json.dumps({
                "clips": [{
                    "start": 0,
                    "end": 20,
                    "title": "GEMINI VIRAL DISCOVERY",
                    "hook": "Here is the surprising opening.",
                    "virality_score": 94,
                    "reason": "Strong hook and complete arc.",
                }]
            })
        elif json_mode and "strict short-form video quality reviewer" in system_prompt:
            text = json.dumps({"ranking": [{"index": 0, "score": 96, "reason": "Top viral clip"}]})
        else:
            text = "Gemini Free API response ready."
        return {
            "text": text,
            "model": model or self.spec.default_model,
            "provider": self.spec.provider_id,
            "metrics": {"prompt_tokens": 10, "response_tokens": 12, "total_tokens": 22},
        }


def make_routed_engine(tmp_path, ollama_client=None, gemini_provider=None):
    registry = CloudProviderRegistry()
    if gemini_provider is not None:
        registry.register_provider(gemini_provider)
    return MultiModelAIEngine(
        config_path=tmp_path / "ai_engine_config.json",
        client=ollama_client or FakeOllamaClient(),
        cloud_registry=registry,
    )


def test_decision_engine_uses_gemini_when_healthy(tmp_path):
    gemini = FakeCloudProvider("gemini", healthy=True)
    ollama = FakeOllamaClient()
    engine = make_routed_engine(tmp_path, ollama_client=ollama, gemini_provider=gemini)
    engine.update_settings({"gemini_api_key": "AIzaSyTestKey123456"})

    decision = engine.decide_backend(refresh=True)
    assert decision["backend"] == "cloud"
    assert decision["provider"] == "gemini"
    assert decision["free_api_working"] is True

    res = engine.generate_text("Hello Gemini")
    assert res["source"] == "gemini"
    assert res["backend"] == "cloud"
    assert res["used_fallback"] is False
    assert ollama.calls == []


def test_decision_engine_redirects_to_offline_ollama_when_free_api_fails(tmp_path):
    gemini = FakeCloudProvider("gemini", healthy=False, quota_error=True)
    ollama = FakeOllamaClient()
    engine = make_routed_engine(tmp_path, ollama_client=ollama, gemini_provider=gemini)
    engine.update_settings({"gemini_api_key": "AIzaSyTestKey123456", "routing_mode": "auto"})

    decision = engine.decide_backend(refresh=True)
    assert decision["backend"] == "offline"
    assert decision["provider"] == "ollama"
    assert decision["free_api_working"] is False

    res = engine.generate_text("Fallback test")
    assert res["source"] == "ollama"
    assert res["backend"] == "offline"
    assert res["used_fallback"] is True
    assert "redirected to offline Ollama" in (res["warning"] or "")
    assert len(ollama.calls) == 1


def test_runtime_cloud_failure_redirects_to_offline_ollama(tmp_path):
    gemini = FakeCloudProvider("gemini", healthy=True, fail_chat=True, quota_error=True)
    ollama = FakeOllamaClient()
    engine = make_routed_engine(tmp_path, ollama_client=ollama, gemini_provider=gemini)
    engine.update_settings({"gemini_api_key": "AIzaSyTestKey123456", "routing_mode": "auto"})

    res = engine.chat_messages([{"role": "user", "content": "Find hooks"}])
    assert res["source"] == "ollama"
    assert res["backend"] == "offline"
    assert res["used_fallback"] is True
    assert "429 Quota exceeded" in (res["warning"] or "")
    assert len(gemini.chat_calls) == 1
    assert len(ollama.calls) == 1


def test_routing_mode_offline_only_and_cloud_only(tmp_path):
    gemini = FakeCloudProvider("gemini", healthy=True, fail_chat=True)
    ollama = FakeOllamaClient()
    engine = make_routed_engine(tmp_path, ollama_client=ollama, gemini_provider=gemini)
    engine.update_settings({"gemini_api_key": "AIzaSyTestKey123456", "routing_mode": "offline_only"})

    res = engine.generate_text("Offline only")
    assert res["source"] == "ollama"
    assert gemini.chat_calls == []

    engine.update_settings({"routing_mode": "cloud_only"})
    with pytest.raises(AIEngineError, match="Upstream failure"):
        engine.generate_text("Cloud only")


def test_select_clip_candidates_uses_gemini_provenance(tmp_path):
    gemini = FakeCloudProvider("gemini", healthy=True)
    ollama = FakeOllamaClient()
    engine = make_routed_engine(tmp_path, ollama_client=ollama, gemini_provider=gemini)
    engine.update_settings({"gemini_api_key": "AIzaSyTestKey123456"})

    sentences = [
        {"start": 0.0, "end": 10.0, "text": "The opening context is clear."},
        {"start": 10.0, "end": 20.0, "text": "The speaker explains the key idea."},
    ]
    result = engine.select_clip_candidates(sentences, 10, 30, 1, "balanced")
    assert result["provenance"]["source"] == "gemini"
    assert result["candidates"][0]["title"] == "GEMINI VIRAL DISCOVERY"
    assert result["candidates"][0]["model_provenance"]["source"] == "gemini"


def test_extensible_future_provider_registration(tmp_path):
    groq = FakeCloudProvider("groq", healthy=True)
    gemini = FakeCloudProvider("gemini", healthy=False)
    engine = make_routed_engine(tmp_path, gemini_provider=gemini)
    engine.cloud_registry.register_provider(groq)
    engine.update_settings({
        "cloud_providers": {
            "gemini": {"enabled": True, "api_key": "bad_key", "priority": 1},
            "groq": {"enabled": True, "api_key": "gsk_test_123456", "priority": 2},
        }
    })

    decision = engine.decide_backend(refresh=True)
    assert decision["backend"] == "cloud"
    assert decision["provider"] == "groq"


def test_api_endpoints_settings_chat_and_youtube_research(monkeypatch, tmp_path):
    import app as app_module
    from core.youtube_downloader import YouTubeDownloader

    gemini = FakeCloudProvider("gemini", healthy=True)
    ollama = FakeOllamaClient()
    engine = make_routed_engine(tmp_path, ollama_client=ollama, gemini_provider=gemini)
    monkeypatch.setattr(app_module.MultiModelAIEngine, "get_instance", classmethod(lambda cls: engine))
    monkeypatch.setattr(
        YouTubeDownloader,
        "get_research_context",
        classmethod(lambda cls, url: {
            "id": "abc123",
            "title": "Podcast Episode",
            "duration": 180,
            "duration_formatted": "03:00",
            "channel": "Creator",
            "description": "Deep discussion.",
            "chapters": [],
            "transcript_segments": [
                {"start": 0.0, "end": 10.0, "text": "Why do most creators fail at hooks?"},
                {"start": 10.0, "end": 22.0, "text": "Because they bury the payoff instead of leading with it."},
            ],
            "url": url,
        }),
    )

    client = TestClient(app_module.app)

    save_res = client.post("/api/ai/save", json={
        "routing_mode": "auto",
        "cloud_providers": {
            "gemini": {"enabled": True, "api_key": "AIzaSySecretTestKey9999", "model": "gemini-2.5-flash"}
        },
    })
    assert save_res.status_code == 200
    saved_body = save_res.json()
    assert saved_body["free_api_working"] is True
    assert saved_body["settings"]["cloud_providers"]["gemini"]["api_key"] == "AIza...9999"

    status_res = client.get("/api/ai")
    assert status_res.status_code == 200
    status_body = status_res.json()
    assert status_body["ready"] is True
    assert status_body["provider"] == "gemini"
    assert status_body["cloud_providers"]["gemini"]["api_key_masked"] == "AIza...9999"

    chat_res = client.post("/api/ai/chat", json={
        "messages": [{"role": "user", "content": "Suggest a viral hook"}],
        "youtube_url": "https://www.youtube.com/watch?v=abc123",
    })
    assert chat_res.status_code == 200
    chat_body = chat_res.json()
    assert chat_body["source"] == "gemini"
    assert chat_body["youtube_context"]["title"] == "Podcast Episode"

    yt_res = client.post("/api/ai/youtube-research", json={
        "youtube_url": "https://www.youtube.com/watch?v=abc123",
        "query": "hooks",
        "min_duration": 10,
        "max_duration": 30,
        "top_k": 2,
    })
    assert yt_res.status_code == 200
    yt_body = yt_res.json()
    assert yt_body["video"]["captions_available"] is True
    assert len(yt_body["clips"]) >= 1
