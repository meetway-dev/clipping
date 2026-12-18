import json

import pytest
from fastapi.testclient import TestClient

from core.ai_engine import AIEngineError, MultiModelAIEngine
from core.cloud_providers import BaseCloudProvider, CloudProviderError, CloudProviderRegistry, ProviderSpec
from tests.test_ai_engine import ROLE_ASSIGNMENTS, FakeOllamaClient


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
    engine = MultiModelAIEngine(
        config_path=tmp_path / "ai_engine_config.json",
        client=ollama_client or FakeOllamaClient(),
        cloud_registry=registry,
    )
    engine.update_settings({"model_assignments": dict(ROLE_ASSIGNMENTS)})
    return engine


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


def test_runtime_cloud_failure_tries_next_provider_before_ollama(tmp_path):
    gemini = FakeCloudProvider("gemini", healthy=True, fail_chat=True, quota_error=True)
    groq = FakeCloudProvider("groq", healthy=True)
    ollama = FakeOllamaClient()
    engine = make_routed_engine(tmp_path, ollama_client=ollama, gemini_provider=gemini)
    engine.cloud_registry.register_provider(groq)
    engine.update_settings({
        "cloud_providers": {
            "gemini": {"enabled": True, "api_key": "AIzaSyTestKey123456", "priority": 1},
            "groq": {"enabled": True, "api_key": "gsk_test_123456", "priority": 2},
        }
    })

    res = engine.chat_messages([{"role": "user", "content": "Find hooks"}])
    assert res["source"] == "groq"
    assert len(gemini.chat_calls) == 1
    assert len(groq.chat_calls) == 1
    assert ollama.calls == []


def test_all_cloud_providers_failing_falls_back_to_ollama(tmp_path):
    gemini = FakeCloudProvider("gemini", healthy=True, fail_chat=True)
    groq = FakeCloudProvider("groq", healthy=True, fail_chat=True)
    ollama = FakeOllamaClient()
    engine = make_routed_engine(tmp_path, ollama_client=ollama, gemini_provider=gemini)
    engine.cloud_registry.register_provider(groq)
    engine.update_settings({
        "cloud_providers": {
            "gemini": {"enabled": True, "api_key": "AIzaSyTestKey123456", "priority": 1},
            "groq": {"enabled": True, "api_key": "gsk_test_123456", "priority": 2},
        }
    })

    res = engine.chat_messages([{"role": "user", "content": "Find hooks"}])
    assert res["source"] == "ollama"
    assert "gemini" in res["warning"] and "groq" in res["warning"]
    assert len(ollama.calls) == 1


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


def test_openai_compatible_list_models_filters_free_suffix():
    class _Resp:
        status_code = 200

        def json(self):
            return {"data": [{"id": "a/b:free"}, {"id": "c/d"}, {"id": "e/whisper:free"}, {"id": "a/b:free"}]}

    class _Session:
        def get(self, url, headers=None, timeout=None):
            assert url.endswith("/models")
            return _Resp()

    reg = CloudProviderRegistry(session=_Session())
    assert reg.get("openrouter").list_models("sk-or-test") == ["a/b:free"]
    assert reg.get("groq").list_models("gsk_test") == ["a/b:free", "c/d"]


def test_openai_compatible_health_check_falls_back_when_model_gone():
    class _Resp:
        def __init__(self, code, body=None):
            self.status_code = code
            self.text = "gone"
            self._body = body or {}

        def json(self):
            return self._body

    class _Session:
        def __init__(self):
            self.posted = []

        def get(self, url, headers=None, timeout=None):
            return _Resp(200, {"data": [{"id": "old/model:free"}, {"id": "new/model:free"}]})

        def post(self, url, headers=None, json=None, timeout=None):
            self.posted.append(json["model"])
            return _Resp(404 if json["model"] == "old/model:free" else 200)

    session = _Session()
    reg = CloudProviderRegistry(session=session)
    res = reg.get("openrouter").health_check("sk-or-test", model="old/model:free")
    assert res["ok"] and res["model"] == "new/model:free"
    assert res["auto_selected_model"] == "new/model:free"
    assert session.posted == ["old/model:free", "new/model:free"]


def test_best_model_for_task_prefers_strong_models_for_analysis_and_fast_for_copy():
    from core.ai_engine import best_model_for_task

    openrouter = [
        "google/gemma-4-31b-it:free",
        "google/gemma-4-26b-a4b-it:free",
        "meta-llama/llama-3.3-70b-instruct:free",
        "meta-llama/llama-3.2-3b-instruct:free",
        "qwen/qwen2.5-vl-72b-instruct:free",
        "deepseek/deepseek-r1:free",
    ]
    assert best_model_for_task(openrouter, "analysis") == "meta-llama/llama-3.3-70b-instruct:free"
    assert best_model_for_task(openrouter, "copywriting") == "google/gemma-4-31b-it:free"
    assert best_model_for_task(openrouter, "review", avoid_family="llama") == "google/gemma-4-31b-it:free"
    gemini = ["gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-3.5-pro", "gemini-3.5-flash-preview-tts"]
    assert best_model_for_task(gemini, "analysis") == "gemini-3.5-pro"
    assert best_model_for_task(gemini, "copywriting") == "gemini-3.5-flash-lite"
    real_gemini = [
        "gemini-1.5-pro", "gemini-2.0-flash", "gemini-2.0-flash-lite", "gemini-2.5-pro",
        "gemini-3.5-pro", "gemini-3.5-flash", "gemini-3.5-flash-lite", "gemma-3-27b-it",
        "gemini-2.0-flash-preview-image-generation", "gemini-embedding-001", "gemini-2.0-flash-thinking-exp",
    ]
    assert best_model_for_task(real_gemini, "analysis") == "gemini-3.5-pro"
    assert best_model_for_task(real_gemini, "review", avoid_family="gemini") == "gemma-3-27b-it"
    assert best_model_for_task(real_gemini, "copywriting") == "gemini-3.5-flash-lite"
    assert best_model_for_task(real_gemini, "chat") == "gemini-3.5-flash-lite"
    assert best_model_for_task(["meta-llama/llama-3.1-70b:free", "meta-llama/llama-3.3-70b:free"], "analysis") == "meta-llama/llama-3.3-70b:free"
    assert best_model_for_task(["text-embedding-3"], "analysis") is None
    assert best_model_for_task(gemini, "unknown") is None


class ListingProvider(FakeCloudProvider):
    def __init__(self, models, failing=()):
        super().__init__("openrouter")
        self.models = models
        self.failing = set(failing)

    def list_models(self, api_key, timeout=10.0):
        return list(self.models)

    def chat(self, api_key, messages, system_prompt="", model=None, timeout=90.0, json_mode=False):
        if model in self.failing:
            self.chat_calls.append({"model": model})
            raise CloudProviderError("429 rate limited", provider="openrouter", status_code=429, quota_exhausted=True)
        return super().chat(api_key, messages, system_prompt, model, timeout, json_mode)


def _openrouter_engine(tmp_path, provider):
    engine = make_routed_engine(tmp_path, gemini_provider=provider)
    engine.update_settings({"cloud_providers": {
        "gemini": {"enabled": False},
        "openrouter": {"enabled": True, "api_key": "sk-or-test", "model": "small-8b:free"},
    }})
    return engine


def test_task_routing_picks_per_feature_model_and_falls_back_to_selected(tmp_path):
    provider = ListingProvider(["small-8b:free", "big-70b:free"], failing={"big-70b:free"})
    engine = _openrouter_engine(tmp_path, provider)
    assert engine.task_model("openrouter", "analysis") == "big-70b:free"

    res = engine.generate_text("Hello", task="analysis")
    assert [c["model"] for c in provider.chat_calls] == ["big-70b:free", "small-8b:free"]
    assert res["model"] == "small-8b:free" and res["task"] == "analysis"
    assert engine.task_model("openrouter", "analysis") == "small-8b:free"

    engine.update_settings({"model_routing": "single"})
    assert engine.task_model("openrouter", "analysis") is None
    assert engine.get_status()["cloud_providers"]["openrouter"]["task_models"] == {}
    with pytest.raises(AIEngineError):
        engine.update_settings({"model_routing": "random"})
