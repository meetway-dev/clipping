import json

import pytest

from core.ai_engine import AIEngineError, MultiModelAIEngine
from fastapi.testclient import TestClient


class FakeOllamaClient:
    def __init__(self, names=None, offline=False):
        names = names or [
            "qwen3.5:4b",
            "qwen2.5:7b",
            "llama3.2:latest",
            "nomic-embed-text:latest",
        ]
        self.models = [{"name": name, "size": 1} for name in names]
        self.offline = offline
        self.calls = []
        self.unloaded = []
        self.embedded = []
        self.loaded = []

    def set_base_url(self, _base_url):
        return None

    def list_models(self, **_kwargs):
        if self.offline:
            raise AIEngineError("Ollama is offline.")
        return self.models

    def running_models(self):
        if self.offline:
            raise AIEngineError("Ollama is offline.")
        return []

    def chat(self, model, prompt, system_prompt="", **_kwargs):
        self.calls.append((model, system_prompt, prompt))
        if "strict short-form video quality reviewer" in system_prompt:
            content = json.dumps({"ranking": [{"index": 0, "score": 93, "reason": "Complete arc"}]})
        elif "Find up to" in prompt:
            content = json.dumps({
                "clips": [{
                    "start": 0,
                    "end": 20,
                    "title": "A COMPLETE STORY ARC",
                    "hook": "Here is the surprising opening.",
                    "virality_score": 82,
                    "reason": "It includes context and a conclusion.",
                }]
            })
        else:
            content = "ClipForge AI connection verified."
        return {
            "message": {"content": content},
            "prompt_eval_count": 12,
            "eval_count": 8,
        }

    def embed(self, model, texts, **_kwargs):
        self.embedded.append((model, list(texts)))
        return [[1.0, float(index), 0.0] for index, _ in enumerate(texts)]

    def unload(self, model):
        self.unloaded.append(model)

    def load(self, model, **_kwargs):
        self.loaded.append(model)


class EmptyPrimaryOllamaClient(FakeOllamaClient):
    def chat(self, model, prompt, system_prompt="", **kwargs):
        if model == "qwen3.5:4b":
            self.calls.append((model, system_prompt, prompt))
            return {"message": {"content": ""}}
        return super().chat(model, prompt, system_prompt, **kwargs)


ROLE_ASSIGNMENTS = {
    "primary": "qwen3.5:4b",
    "reviewer": "qwen2.5:7b",
    "fallback": "llama3.2:latest",
    "embedding": "nomic-embed-text:latest",
}


def make_engine(tmp_path, client=None):
    engine = MultiModelAIEngine(
        config_path=tmp_path / "ai_engine_config.json",
        client=client or FakeOllamaClient(),
    )
    engine.update_settings({"model_assignments": dict(ROLE_ASSIGNMENTS)})
    return engine


def test_context_window_grows_with_prompt_size():
    from core.ai_engine import context_window_for

    assert context_window_for([{"content": "short"}]) == 4096
    assert context_window_for([{"content": "x" * 14000}]) == 8192
    assert context_window_for([{"content": "x" * 30000}]) == 16384
    assert context_window_for([{"content": "x" * 200000}]) == 16384


def test_registry_uses_only_exact_installed_model_tags(tmp_path):
    client = FakeOllamaClient(names=["qwen3.5:4b", "nomic-embed-text:latest"])
    engine = make_engine(tmp_path, client)

    status = engine.get_status(refresh=True)

    assert status["available_models"] == ["qwen3.5:4b", "nomic-embed-text:latest"]
    assert status["missing_assignments"]["reviewer"] == "qwen2.5:7b"
    assert status["active_model"] is None


def test_settings_are_persisted_and_loaded(tmp_path):
    client = FakeOllamaClient()
    engine = make_engine(tmp_path, client)
    assignments = {
        "primary": "qwen3.5:4b",
        "reviewer": "qwen2.5:7b",
        "fallback": "llama3.2:latest",
        "embedding": "nomic-embed-text:latest",
    }

    engine.update_settings({
        "base_url": "http://127.0.0.1:11434",
        "processing_mode": "maximum_quality",
        "model_assignments": assignments,
    })
    restored = make_engine(tmp_path, FakeOllamaClient())

    assert restored.get_settings()["processing_mode"] == "maximum_quality"
    assert restored.get_settings()["model_assignments"] == assignments


def test_default_processing_mode_is_maximum_quality(tmp_path):
    engine = make_engine(tmp_path)

    assert engine.get_settings()["processing_mode"] == "maximum_quality"


def test_startup_selects_and_loads_largest_installed_chat_model(tmp_path):
    client = FakeOllamaClient()
    client.models = [
        {"name": "qwen3.5:4b", "size": 4},
        {"name": "qwen2.5:7b", "size": 7},
        {"name": "nomic-embed-text:latest", "size": 100},
    ]
    engine = MultiModelAIEngine(config_path=tmp_path / "ai_engine_config.json", client=client)

    selected = engine.initialize_primary_model()

    assert selected == "qwen2.5:7b"
    assert engine.get_settings()["model_assignments"]["primary"] == selected
    assert client.loaded == [selected]


def test_startup_fails_when_only_embedding_models_are_installed(tmp_path):
    client = FakeOllamaClient(names=["nomic-embed-text:latest"])
    engine = make_engine(tmp_path, client)

    with pytest.raises(AIEngineError, match="No installed chat models"):
        engine.initialize_primary_model()

    assert client.loaded == []


def test_ensure_ollama_running_starts_local_service(monkeypatch, tmp_path):
    client = FakeOllamaClient(offline=True)
    engine = make_engine(tmp_path, client)
    started = []

    class FakeProcess:
        pass

    def fake_popen(args, **_kwargs):
        started.append(args)
        client.offline = False
        return FakeProcess()

    monkeypatch.setattr("core.ai_engine.shutil.which", lambda _name: "ollama.exe")
    monkeypatch.setattr("core.ai_engine.subprocess.Popen", fake_popen)

    engine.ensure_ollama_running(timeout=1)

    assert started == [["ollama.exe", "serve"]]
    assert client.list_models()


def test_ensure_ollama_running_does_not_start_service_for_remote_host(monkeypatch, tmp_path):
    client = FakeOllamaClient(offline=True)
    engine = make_engine(tmp_path, client)
    engine.update_settings({"base_url": "http://ollama.example:11434"})
    monkeypatch.setattr(
        "core.ai_engine.subprocess.Popen",
        lambda *_args, **_kwargs: pytest.fail("Must not start a local service for a remote host"),
    )

    with pytest.raises(AIEngineError, match="Could not connect to Ollama"):
        engine.ensure_ollama_running(timeout=1)


def test_unknown_explicit_model_fails_instead_of_substituting(tmp_path):
    client = FakeOllamaClient()
    engine = make_engine(tmp_path, client)

    with pytest.raises(AIEngineError, match="not installed"):
        engine.generate_text("test prompt", model="not-installed:latest")

    assert client.calls == []


def test_balanced_mode_reviews_candidates_with_assigned_models(tmp_path):
    client = FakeOllamaClient()
    engine = make_engine(tmp_path, client)
    sentences = [
        {"start": 0.0, "end": 10.0, "text": "The opening context is clear."},
        {"start": 10.0, "end": 20.0, "text": "The speaker explains the key idea."},
    ]

    result = engine.select_clip_candidates(sentences, 10, 30, 1, "balanced")

    assert result["candidates"][0]["virality_score"] == 89
    assert result["candidates"][0]["primary_score"] == 82
    assert result["provenance"]["models"] == ["qwen3.5:4b", "qwen2.5:7b"]
    assert [call[0] for call in client.calls] == ["qwen3.5:4b", "qwen2.5:7b"]
    assert client.unloaded == ["qwen3.5:4b"]


def test_fast_mode_uses_primary_only_and_max_quality_embeds(tmp_path):
    sentences = [
        {"start": 0.0, "end": 10.0, "text": "The opening context is clear."},
        {"start": 10.0, "end": 20.0, "text": "The speaker explains the key idea."},
    ]
    fast_client = FakeOllamaClient()
    fast_engine = make_engine(tmp_path / "fast", fast_client)
    fast_result = fast_engine.select_clip_candidates(sentences, 10, 30, 1, "fast")

    assert fast_result["provenance"]["models"] == ["qwen3.5:4b"]
    assert len(fast_client.calls) == 1
    assert fast_client.embedded == []

    quality_client = FakeOllamaClient()
    quality_engine = make_engine(tmp_path / "quality", quality_client)
    quality_result = quality_engine.select_clip_candidates(sentences, 10, 30, 1, "maximum_quality")

    assert quality_result["provenance"]["models"] == [
        "qwen3.5:4b",
        "qwen2.5:7b",
        "nomic-embed-text:latest",
    ]
    assert quality_client.embedded[0][0] == "nomic-embed-text:latest"
    picker_calls = [call[0] for call in quality_client.calls if "Find up to" in call[2]]
    assert picker_calls == ["qwen3.5:4b", "qwen2.5:7b"]


def test_unavailable_primary_uses_only_configured_fallback_with_warning(tmp_path):
    client = FakeOllamaClient()
    engine = make_engine(tmp_path, client)
    assignments = engine.get_settings()["model_assignments"]
    assignments["primary"] = "missing-primary:latest"
    engine.update_settings({"model_assignments": assignments})

    result = engine.generate_text("test prompt")

    assert result["model"] == "llama3.2:latest"
    assert result["used_fallback"] is True
    assert "not installed" in result["warning"]


def test_missing_role_and_fallback_use_primary(tmp_path):
    client = FakeOllamaClient(names=["qwen3.5:9b", "nomic-embed-text:latest"])
    engine = MultiModelAIEngine(config_path=tmp_path / "ai_engine_config.json", client=client)
    engine.update_settings({"model_assignments": {**ROLE_ASSIGNMENTS, "primary": "qwen3.5:9b"}})

    result = engine.generate_text("test prompt", role="reviewer")

    assert result["model"] == "qwen3.5:9b"
    assert result["used_fallback"] is True


def test_empty_primary_response_retries_configured_fallback(tmp_path):
    client = EmptyPrimaryOllamaClient()
    engine = make_engine(tmp_path, client)
    engine._loaded_model = "qwen3.5:4b"

    result = engine.generate_text("test prompt")

    assert result["model"] == "llama3.2:latest"
    assert result["used_fallback"] is True
    assert "qwen3.5:4b" in result["warning"]
    assert [call[0] for call in client.calls] == ["qwen3.5:4b", "llama3.2:latest"]
    assert client.unloaded == ["qwen3.5:4b"]


def test_offline_registry_reports_error_without_inventing_models(tmp_path):
    engine = make_engine(tmp_path, FakeOllamaClient(offline=True))

    status = engine.get_status(refresh=True)

    assert status["connected"] is False
    assert status["available_models"] == []
    assert status["error"] == "Ollama is offline."


def test_ai_settings_and_test_endpoints_use_the_registry(monkeypatch, tmp_path):
    from app import app

    engine = make_engine(tmp_path, FakeOllamaClient())
    monkeypatch.setattr(
        MultiModelAIEngine,
        "get_instance",
        classmethod(lambda _cls: engine),
    )

    with TestClient(app) as client:
        status = client.get("/api/ai")
        models = client.post("/api/ai/models", json={})
        tested = client.post("/api/ai/test", json={"model": "qwen3.5:4b"})
        invalid = client.post("/api/ai/test", json={"model": "not-installed:latest"})

    assert status.status_code == 200
    assert status.json()["models"] == [
        "qwen3.5:4b",
        "qwen2.5:7b",
        "llama3.2:latest",
        "nomic-embed-text:latest",
    ]
    assert models.status_code == 200
    assert tested.status_code == 200
    assert tested.json()["model"] == "qwen3.5:4b"
    assert invalid.status_code == 503


def test_startup_keeps_user_chosen_primary_and_skips_coder_models(tmp_path):
    client = FakeOllamaClient()
    client.models = [
        {"name": "qwen-coder-pro:latest", "size": 9},
        {"name": "qwen2.5:7b", "size": 7},
        {"name": "llama3.2:latest", "size": 3},
    ]
    engine = make_engine(tmp_path, client)
    assert engine.initialize_primary_model() == "qwen2.5:7b"

    engine.update_settings({"model_assignments": {"primary": "llama3.2:latest"}})
    assert engine.initialize_primary_model() == "llama3.2:latest"


def test_startup_repoints_missing_roles_to_primary(tmp_path):
    client = FakeOllamaClient()
    client.models = [{"name": "qwen3.5:9b", "size": 9}, {"name": "nomic-embed-text:latest", "size": 1}]
    engine = make_engine(tmp_path, client)

    assert engine.initialize_primary_model() == "qwen3.5:9b"
    assignments = engine.get_settings()["model_assignments"]
    assert assignments["reviewer"] == assignments["fallback"] == "qwen3.5:9b"
    assert assignments["embedding"] == "nomic-embed-text:latest"


def test_window_scoring_shortlists_strongest_chunks(tmp_path):
    engine = make_engine(tmp_path)
    sentences = [{"start": i * 20.0, "end": i * 20.0 + 20.0, "text": f"Window {i} line."} for i in range(8)]
    engine._chunk_sentences = lambda items: [[item] for item in items]
    picker_starts = []

    def fake_generate_json(prompt, **_kwargs):
        if "Score EVERY window" in prompt:
            return {"windows": [{"id": f"W{i}", "score": {1: 90, 6: 85, 5: 40}.get(i, 10)} for i in range(8)]}, {"model": "m"}
        sid = int(prompt.rsplit("\nS", 1)[1].split(" ", 1)[0])
        picker_starts.append(sid)
        return {"clips": [{"start_id": sid, "end_id": sid, "title": "T", "hook": "A hook line here",
                           "virality_score": 80}]}, {"model": "m"}

    engine.generate_json = fake_generate_json
    result = engine.select_clip_candidates(sentences, 10, 30, 1, "fast")

    assert sorted(picker_starts) == [1, 5, 6]
    assert result["candidates"]


def test_window_scoring_failure_keeps_every_chunk(tmp_path):
    engine = make_engine(tmp_path)
    warnings = []
    chunks = [[{"start": i, "end": i + 1, "text": "x"}] for i in range(6)]

    def failing(*_args, **_kwargs):
        raise AIEngineError("offline")

    engine.generate_json = failing
    kept, scores, _heat = engine._shortlist_chunks(chunks, 1, warnings)
    assert kept == chunks and scores == [None] * 6
    assert any("Window scoring" in w for w in warnings)


def test_most_replayed_window_wins_a_shortlist_slot_and_scores_blend(tmp_path):
    engine = make_engine(tmp_path)
    sentences = [{"start": i * 40.0, "end": i * 40.0 + 40.0, "text": f"Window {i} line."} for i in range(8)]
    engine._chunk_sentences = lambda items: [[item] for item in items]
    heatmap = [{"start": 5.0, "end": 10.0, "value": 1.0}, {"start": 290.0, "end": 295.0, "value": 0.9}]
    prompts = []

    def fake_generate_json(prompt, **_kwargs):
        if "Score EVERY window" in prompt:
            prompts.append(prompt)
            return {"windows": [{"id": f"W{i}", "score": {1: 90, 2: 80, 3: 70}.get(i, 10)} for i in range(8)]}, {"model": "m"}
        sid = int(prompt.rsplit("\nS", 1)[1].split(" ", 1)[0])
        picked.append(sid)
        return {"clips": [{"start_id": sid, "end_id": sid, "title": "T", "hook": "A hook line here",
                           "virality_score": 80 if sid == 1 else 60}]}, {"model": "m"}

    picked = []
    engine.generate_json = fake_generate_json
    result = engine.select_clip_candidates(sentences, 10, 50, 1, "fast", replay_heatmap=heatmap)

    best = result["candidates"][0]
    assert "(audience replay 0.90)" in "".join(prompts)
    assert "W0 [0.0-40.0] Window" in "".join(prompts)
    assert sorted(picked) == [1, 2, 7]
    assert best["start"] == 40.0 and best["virality_score"] == 84 and best["picker_score"] == 80


def test_youtube_heatmap_is_normalized():
    from core.youtube_downloader import YouTubeDownloader

    info = {"heatmap": [{"start_time": 0, "end_time": 5, "value": 1.4}, {"start_time": "x"}]}
    assert YouTubeDownloader._replay_heatmap(info) == [{"start": 0.0, "end": 5.0, "value": 1.0}]
    assert YouTubeDownloader._replay_heatmap({}) == []
