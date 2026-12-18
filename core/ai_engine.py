import ctypes
import json
import logging
import math
import os
import re
import shutil
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple
from urllib.parse import urlparse

import requests

from .cloud_providers import CloudProviderError, CloudProviderRegistry, mask_api_key
from .config import STORAGE_DIR

logger = logging.getLogger("ClipForge.AIEngine")

DEFAULT_ASSIGNMENTS = {
    "primary": "qwen3.5:9b",
    "reviewer": "qwen3.5:9b",
    "fallback": "qwen3.5:9b",
    "embedding": "nomic-embed-text:latest",
}
PROCESSING_MODES = {"fast", "balanced", "maximum_quality"}
ROUTING_MODES = {"auto", "cloud_only", "offline_only"}
MODEL_ROUTING_MODES = {"per_task", "single"}
LOCAL_MIN_TIMEOUT = 240.0
CLOUD_MODEL_LIST_TTL = 900.0
CHUNK_WORKERS = 3
SCORE_BATCH_CHUNKS = 4
REPLAY_HOT = 0.5
REPLAY_SKIP_SECONDS = 30.0
VISUAL_HOT = 0.7
PANEL_AGENTS = (
    ("hook", "Hook Analyst",
     "Judge ONLY the opening: would the first 2 seconds and the hook line stop a cold viewer scrolling? "
     "Suggest a sharper hook when you have one."),
    ("story", "Story Editor",
     "Judge whether the clip stands alone: a clear setup, a complete payoff, no references to earlier parts of "
     "the video, and a clean ending."),
    ("audience", "Audience Strategist",
     "Judge shareability on TikTok, Reels and Shorts: emotion, surprise, usefulness, controversy, relatability, "
     "and what would make people comment, save or share."),
)

# Once-per-video heavy reasoning gets the strongest model; high-volume per-clip copy and chat get a fast, quota-friendly one.
TASK_PROFILES = {
    "analysis": "quality",
    "review": "quality",
    "quiz": "quality",
    "copywriting": "fast",
    "chat": "fast",
}

_SKIP_TOKENS = {
    "vl", "vision", "coder", "embed", "embedding", "audio", "image", "tts", "guard", "ocr",
    "math", "live", "omni", "realtime", "transcribe", "aqa", "moderation",
}
_REASONING_TOKENS = {"r1", "thinking", "reasoner", "reasoning", "qwq"}
_FRONTIER_TOKENS = {"deepseek", "kimi", "glm", "grok", "gpt", "claude", "command"}


def _model_tokens(name: str) -> set:
    return {t for t in re.split(r"[/:_\-.\s]+", name.lower()) if t}


def _model_size(name: str) -> Tuple[Optional[float], Optional[float]]:
    low = name.lower()
    moe = re.search(r"(\d+)x(\d+(?:\.\d+)?)b(?![a-z])", low)
    total: Optional[float] = float(moe.group(1)) * float(moe.group(2)) if moe else None
    active: Optional[float] = None
    for prefix, value in re.findall(r"(?<![a-z0-9.])([ae])?(\d+(?:\.\d+)?)b(?![a-z0-9])", low):
        if prefix:
            active = float(value)
        else:
            total = max(total or 0.0, float(value))
    return total, active or total


def model_family(name: str) -> str:
    tail = name.lower().split("/")[-1]
    match = re.match(r"[a-z]+", tail)
    return match.group(0) if match else tail


def model_version(name: str) -> float:
    match = re.match(r"[a-z]+-?(\d+(?:\.\d+)?)(?![\d.]*b)", name.lower().split("/")[-1])
    return float(match.group(1)) if match else 0.0


def score_model_for_task(name: str, profile: str) -> Optional[float]:
    tokens = _model_tokens(name)
    if tokens & _SKIP_TOKENS:
        return None
    has = lambda *words: any(word in tokens for word in words)
    total, active = _model_size(name)
    reasoning = bool(tokens & _REASONING_TOKENS)
    if profile == "quality":
        score = 10 * math.log2(total + 1) if total else 45.0
        if not total and tokens & _FRONTIER_TOKENS:
            score += 20
        score += 20 * has("pro", "large", "max", "ultra") + 12 * has("flash", "medium", "maverick", "versatile")
        score -= 12 * has("lite", "mini", "nano", "tiny", "small", "instant", "air")
        score -= 15 if reasoning else 0
    else:
        score = 60 - 6 * abs(math.log2(active / 32)) if active else 45.0
        score -= 15 if total and total < 12 else 0
        score += 18 * has("flash", "turbo") + 10 * has("lite", "mini")
        score -= 20 * has("pro", "large", "ultra", "max") + (40 if reasoning else 0)
    score -= 6 * has("preview", "exp", "experimental", "beta")
    return score


def best_model_for_task(
    models: Sequence[str],
    task: str,
    preferred: str = "",
    avoid_family: Optional[str] = None,
) -> Optional[str]:
    profile = TASK_PROFILES.get(task)
    if not profile:
        return None
    best: Optional[Tuple[float, float, str]] = None
    for name in dict.fromkeys(m for m in models if m):
        score = score_model_for_task(name, profile)
        if score is None:
            continue
        score += 3 if name == preferred else 0
        score -= 25 if avoid_family and model_family(name) == avoid_family else 0
        key = (round(score, 1), model_version(name), name)
        if best is None or key[:2] > best[:2]:
            best = key
    return best[2] if best else None


def context_window_for(messages: Sequence[Dict[str, str]], reply_tokens: int = 1024) -> int:
    needed = sum(len(str(m.get("content", ""))) for m in messages) // 3 + reply_tokens
    for size in (4096, 8192, 16384):
        if needed <= size:
            return size
    return 16384


class AIEngineError(RuntimeError):
    """An Ollama request or AI-engine configuration failed."""


class OllamaClient:
    """Small Ollama HTTP client. All production inference goes through AIEngine."""

    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()

    def set_base_url(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")

    def _request(self, method: str, endpoint: str, timeout: float, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        try:
            response = self.session.request(
                method,
                f"{self.base_url}{endpoint}",
                json=payload,
                timeout=timeout,
            )
            response.raise_for_status()
            body = response.json()
            if not isinstance(body, dict):
                raise AIEngineError(f"Ollama returned an invalid response from {endpoint}.")
            return body
        except AIEngineError:
            raise
        except requests.RequestException as exc:
            raise AIEngineError(f"Ollama request to {endpoint} failed: {exc}") from exc
        except ValueError as exc:
            raise AIEngineError(f"Ollama returned invalid JSON from {endpoint}.") from exc

    def list_models(self, timeout: float = 5.0) -> List[Dict[str, Any]]:
        body = self._request("GET", "/api/tags", timeout)
        models = body.get("models", [])
        if not isinstance(models, list):
            raise AIEngineError("Ollama /api/tags returned an invalid models list.")
        return [model for model in models if isinstance(model, dict) and model.get("name")]

    def running_models(self, timeout: float = 5.0) -> List[Dict[str, Any]]:
        body = self._request("GET", "/api/ps", timeout)
        models = body.get("models", [])
        if not isinstance(models, list):
            raise AIEngineError("Ollama /api/ps returned an invalid models list.")
        return [model for model in models if isinstance(model, dict)]

    def load(self, model: str, timeout: float = 300.0) -> None:
        self._request(
            "POST",
            "/api/generate",
            timeout,
            {"model": model, "prompt": "", "stream": False, "keep_alive": "-1"},
        )

    def chat_history(
        self,
        model: str,
        messages: Sequence[Dict[str, str]],
        system_prompt: str = "",
        timeout: float = 120.0,
        keep_alive: str = "45s",
        json_mode: bool = False,
    ) -> Dict[str, Any]:
        formatted = []
        if system_prompt:
            formatted.append({"role": "system", "content": system_prompt})
        for msg in messages:
            if not isinstance(msg, dict):
                continue
            content = str(msg.get("content", "")).strip()
            if not content:
                continue
            role = "assistant" if str(msg.get("role", "user")).lower() in {"assistant", "model"} else "user"
            formatted.append({"role": role, "content": content})
        payload: Dict[str, Any] = {
            "model": model,
            "messages": formatted,
            "stream": False,
            "keep_alive": keep_alive,
            "options": {"num_ctx": context_window_for(formatted)},
            "think": False,
        }
        if json_mode:
            payload["format"] = "json"
        return self._request("POST", "/api/chat", timeout, payload)

    def chat(
        self,
        model: str,
        prompt: str,
        system_prompt: str = "",
        timeout: float = 120.0,
        keep_alive: str = "45s",
        json_mode: bool = False,
    ) -> Dict[str, Any]:
        return self.chat_history(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            system_prompt=system_prompt,
            timeout=timeout,
            keep_alive=keep_alive,
            json_mode=json_mode,
        )

    def embed(self, model: str, texts: Sequence[str], timeout: float = 90.0) -> List[List[float]]:
        body = self._request(
            "POST",
            "/api/embed",
            timeout,
            {"model": model, "input": list(texts), "keep_alive": "45s"},
        )
        embeddings = body.get("embeddings")
        if not isinstance(embeddings, list) or len(embeddings) != len(texts):
            raise AIEngineError("Ollama /api/embed returned an incomplete embedding batch.")
        vectors: List[List[float]] = []
        for vector in embeddings:
            if not isinstance(vector, list) or not vector:
                raise AIEngineError("Ollama /api/embed returned an invalid vector.")
            try:
                vectors.append([float(value) for value in vector])
            except (TypeError, ValueError) as exc:
                raise AIEngineError("Ollama /api/embed returned non-numeric vector values.") from exc
        return vectors

    def unload(self, model: str, timeout: float = 30.0) -> None:
        self._request(
            "POST",
            "/api/generate",
            timeout,
            {"model": model, "prompt": "", "stream": False, "keep_alive": 0},
        )


class MultiModelAIEngine:
    """Hardware-conscious model registry, inference scheduler, and clip-analysis orchestrator."""

    _instance: Optional["MultiModelAIEngine"] = None
    _instance_lock = threading.Lock()

    def __init__(
        self,
        config_path: Optional[Path] = None,
        client: Optional[OllamaClient] = None,
        cloud_registry: Optional[CloudProviderRegistry] = None,
    ):
        self.config_path = config_path or STORAGE_DIR / "ai_engine_config.json"
        self._settings_lock = threading.RLock()
        self._inference_lock = threading.Lock()
        self._last_discovery_at = 0.0
        self._installed_models: List[Dict[str, Any]] = []
        self._running_models: List[Dict[str, Any]] = []
        self._last_discovery_error: Optional[str] = None
        self._loaded_model: Optional[str] = None
        self._ollama_process: Optional[Any] = None
        self.cloud_registry = cloud_registry or CloudProviderRegistry()
        self._cloud_health_cache: Dict[str, Dict[str, Any]] = {}
        self._cloud_cooldown_until: Dict[str, float] = {}
        self._cloud_model_lists: Dict[str, Tuple[float, List[str]]] = {}
        self._model_cooldown_until: Dict[Tuple[str, str], float] = {}
        self._settings = self._load_settings()
        self.client = client or OllamaClient(self._settings["base_url"])
        self.client.set_base_url(self._settings["base_url"])

    @classmethod
    def get_instance(cls) -> "MultiModelAIEngine":
        with cls._instance_lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    def _default_cloud_providers(self) -> Dict[str, Dict[str, Any]]:
        providers: Dict[str, Dict[str, Any]] = {}
        for idx, spec in enumerate(self.cloud_registry.list_specs(), start=1):
            pid = spec["provider_id"]
            env_key = os.environ.get("GEMINI_API_KEY", "") if pid == "gemini" else ""
            providers[pid] = {
                "enabled": pid == "gemini",
                "api_key": env_key.strip(),
                "model": spec["default_model"],
                "priority": 1 if pid == "gemini" else idx + 1,
            }
        return providers

    def _defaults(self) -> Dict[str, Any]:
        return {
            "base_url": os.environ.get("CLIPFORGE_OLLAMA_URL", "http://127.0.0.1:11434"),
            "processing_mode": "maximum_quality",
            "routing_mode": "auto",
            "model_routing": "per_task",
            "video_analysis": True,
            "model_assignments": dict(DEFAULT_ASSIGNMENTS),
            "cloud_providers": self._default_cloud_providers(),
        }

    def _load_settings(self) -> Dict[str, Any]:
        settings = self._defaults()
        if not self.config_path.exists():
            return settings
        try:
            stored = json.loads(self.config_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise AIEngineError(f"Could not read AI settings at {self.config_path}: {exc}") from exc
        if not isinstance(stored, dict):
            raise AIEngineError(f"AI settings at {self.config_path} must contain a JSON object.")
        settings.update({
            key: value for key, value in stored.items()
            if key not in {"model_assignments", "cloud_providers"}
        })
        assignments = stored.get("model_assignments", {})
        if isinstance(assignments, dict):
            settings["model_assignments"].update(
                {key: value for key, value in assignments.items() if key in DEFAULT_ASSIGNMENTS}
            )
        stored_cloud = stored.get("cloud_providers", {})
        if isinstance(stored_cloud, dict):
            for pid, cfg in stored_cloud.items():
                if not isinstance(cfg, dict):
                    continue
                base = settings["cloud_providers"].get(pid, {
                    "enabled": False,
                    "api_key": "",
                    "model": "",
                    "priority": 99,
                })
                base.update({
                    k: v for k, v in cfg.items()
                    if k in {"enabled", "api_key", "model", "priority"}
                })
                settings["cloud_providers"][pid] = base
        self._validate_settings(settings)
        return settings

    @staticmethod
    def _validate_settings(settings: Dict[str, Any]) -> None:
        parsed_url = urlparse(str(settings.get("base_url", "")))
        if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
            raise AIEngineError("Ollama host must be a valid HTTP or HTTPS URL.")
        if settings.get("processing_mode") not in PROCESSING_MODES:
            raise AIEngineError("Processing mode must be fast, balanced, or maximum_quality.")
        if settings.get("routing_mode", "auto") not in ROUTING_MODES:
            raise AIEngineError("Routing mode must be auto, cloud_only, or offline_only.")
        if settings.get("model_routing", "per_task") not in MODEL_ROUTING_MODES:
            raise AIEngineError("Model routing must be per_task or single.")
        assignments = settings.get("model_assignments")
        if not isinstance(assignments, dict):
            raise AIEngineError("Model assignments must be a JSON object.")
        for role in DEFAULT_ASSIGNMENTS:
            model = assignments.get(role)
            if not isinstance(model, str) or not model.strip():
                raise AIEngineError(f"An installed model must be assigned to the {role} role.")
        cloud_providers = settings.get("cloud_providers", {})
        if not isinstance(cloud_providers, dict):
            raise AIEngineError("Cloud providers configuration must be a JSON object.")

    def get_settings(self, redact_keys: bool = False) -> Dict[str, Any]:
        with self._settings_lock:
            data = json.loads(json.dumps(self._settings))
            if redact_keys:
                for pid, cfg in data.get("cloud_providers", {}).items():
                    raw = str(cfg.get("api_key", "") or "").strip()
                    cfg["has_api_key"] = bool(raw)
                    cfg["api_key_masked"] = mask_api_key(raw)
                    cfg["api_key"] = mask_api_key(raw)
            return data

    def update_settings(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        with self._settings_lock:
            updated = self.get_settings()
            host = payload.get("base_url", payload.get("host"))
            if host is not None:
                updated["base_url"] = str(host).strip().rstrip("/")
            mode = payload.get("processing_mode", payload.get("mode"))
            if mode is not None:
                updated["processing_mode"] = str(mode).strip().lower()
            routing_mode = payload.get("routing_mode")
            if routing_mode is not None:
                updated["routing_mode"] = str(routing_mode).strip().lower()
            model_routing = payload.get("model_routing")
            if model_routing is not None:
                updated["model_routing"] = str(model_routing).strip().lower()
            if payload.get("video_analysis") is not None:
                updated["video_analysis"] = bool(payload.get("video_analysis"))
            assignments = dict(updated["model_assignments"])
            supplied = payload.get("model_assignments")
            if isinstance(supplied, dict):
                assignments.update(supplied)
            if payload.get("model") is not None:
                assignments["primary"] = payload["model"]
            updated["model_assignments"] = assignments

            supplied_cloud = payload.get("cloud_providers")
            if isinstance(supplied_cloud, dict):
                cloud_cfg = dict(updated.get("cloud_providers", {}))
                for pid, entry in supplied_cloud.items():
                    if not isinstance(entry, dict):
                        continue
                    existing = dict(cloud_cfg.get(pid, {
                        "enabled": pid == "gemini",
                        "api_key": "",
                        "model": (self.cloud_registry.get(pid).spec.default_model if self.cloud_registry.get(pid) else ""),
                        "priority": 1 if pid == "gemini" else 10,
                    }))
                    if "enabled" in entry:
                        existing["enabled"] = bool(entry["enabled"])
                    if "model" in entry and entry["model"] is not None:
                        existing["model"] = str(entry["model"]).strip()
                    if "priority" in entry and entry["priority"] is not None:
                        try:
                            existing["priority"] = int(entry["priority"])
                        except (TypeError, ValueError):
                            pass
                    if entry.get("clear_api_key"):
                        existing["api_key"] = ""
                    elif "api_key" in entry and entry["api_key"] is not None:
                        incoming_key = str(entry["api_key"]).strip()
                        current_masked = mask_api_key(existing.get("api_key", ""))
                        if incoming_key and incoming_key != current_masked:
                            existing["api_key"] = incoming_key
                    cloud_cfg[pid] = existing
                updated["cloud_providers"] = cloud_cfg

            # Shorthand support for saving Gemini key directly
            if "gemini_api_key" in payload and payload["gemini_api_key"] is not None:
                incoming_gemini = str(payload["gemini_api_key"]).strip()
                gem_cfg = dict(updated["cloud_providers"].get("gemini", {
                    "enabled": True,
                    "api_key": "",
                    "model": "gemini-3.5-flash-lite",
                    "priority": 1,
                }))
                if incoming_gemini and incoming_gemini != mask_api_key(gem_cfg.get("api_key", "")):
                    gem_cfg["api_key"] = incoming_gemini
                if incoming_gemini and "enabled" not in (supplied_cloud or {}).get("gemini", {}):
                    gem_cfg["enabled"] = True
                updated["cloud_providers"]["gemini"] = gem_cfg

            self._validate_settings(updated)

            try:
                self.config_path.parent.mkdir(parents=True, exist_ok=True)
                temporary_path = self.config_path.with_suffix(self.config_path.suffix + ".tmp")
                temporary_path.write_text(json.dumps(updated, indent=2), encoding="utf-8")
                os.replace(temporary_path, self.config_path)
            except OSError as exc:
                raise AIEngineError(f"Could not persist AI settings: {exc}") from exc

            self._settings = updated
            self.client.set_base_url(updated["base_url"])
            self._last_discovery_at = 0.0
            if supplied_cloud is not None or "gemini_api_key" in payload or routing_mode is not None:
                self._cloud_health_cache.clear()
                self._cloud_cooldown_until.clear()
                self._cloud_model_lists.clear()
                self._model_cooldown_until.clear()
            return self.get_settings()

    def discover_models(self, force: bool = False) -> List[Dict[str, Any]]:
        if not force and time.monotonic() - self._last_discovery_at < 5.0 and self._installed_models:
            return list(self._installed_models)
        try:
            self._installed_models = self.client.list_models()
            self._running_models = self.client.running_models()
            self._last_discovery_error = None
            self._last_discovery_at = time.monotonic()
            return list(self._installed_models)
        except AIEngineError as exc:
            self._installed_models = []
            self._running_models = []
            self._last_discovery_error = str(exc)
            self._last_discovery_at = time.monotonic()
            raise

    def check_cloud_provider(
        self,
        provider_id: str,
        force: bool = False,
        api_key_override: Optional[str] = None,
        model_override: Optional[str] = None,
    ) -> Dict[str, Any]:
        provider = self.cloud_registry.get(provider_id)
        if not provider:
            return {
                "ok": False,
                "provider": provider_id,
                "model": model_override or "",
                "error": f"Unknown cloud provider: {provider_id}",
                "quota_exhausted": False,
                "auth_error": False,
            }
        cfg = self.get_settings().get("cloud_providers", {}).get(provider_id, {})
        api_key = (api_key_override if api_key_override is not None else cfg.get("api_key", "")).strip()
        model = (model_override if model_override is not None else cfg.get("model") or provider.spec.default_model).strip()

        if not api_key:
            result = {
                "ok": False,
                "provider": provider_id,
                "model": model,
                "error": f"No {provider.spec.display_name} API key configured.",
                "quota_exhausted": False,
                "auth_error": True,
                "checked_at": time.monotonic(),
            }
            if api_key_override is None:
                self._cloud_health_cache[provider_id] = result
            return result

        if not force and api_key_override is None and model_override is None:
            cached = self._cloud_health_cache.get(provider_id)
            if cached:
                ttl = 60.0 if cached.get("ok") else 30.0
                if time.monotonic() - cached.get("checked_at", 0.0) < ttl:
                    return dict(cached)

        result = provider.health_check(api_key=api_key, model=model, timeout=8.0)
        result["checked_at"] = time.monotonic()
        if api_key_override is None and model_override is None:
            self._cloud_health_cache[provider_id] = dict(result)
            if result.get("ok"):
                self._cloud_cooldown_until.pop(provider_id, None)
        return result

    def decide_backend(self, refresh: bool = False) -> Dict[str, Any]:
        """
        Free-API vs Offline-Models Decision Engine.
        Checks configured free-tier cloud APIs in priority order; if healthy,
        routes inference to the free API. Otherwise redirects to offline Ollama models.
        """
        settings = self.get_settings()
        routing_mode = settings.get("routing_mode", "auto")
        cloud_cfg = settings.get("cloud_providers", {})
        cloud_checks: Dict[str, Dict[str, Any]] = {}

        if routing_mode == "offline_only":
            return {
                "routing_mode": routing_mode,
                "backend": "offline",
                "provider": "ollama",
                "model": settings["model_assignments"]["primary"],
                "free_api_working": False,
                "reason": "Routing mode is set to Offline Only (Ollama).",
                "cloud_checks": cloud_checks,
            }

        ordered = sorted(
            cloud_cfg.items(),
            key=lambda item: (int(item[1].get("priority", 99)), item[0]),
        )
        now = time.monotonic()
        failure_reasons: List[str] = []

        for pid, cfg in ordered:
            if not cfg.get("enabled"):
                continue
            api_key = str(cfg.get("api_key", "") or "").strip()
            if not api_key:
                continue
            if not refresh and now < self._cloud_cooldown_until.get(pid, 0.0):
                cached = self._cloud_health_cache.get(pid, {})
                reason = cached.get("error") or f"{pid} is in cooldown after a recent error"
                cloud_checks[pid] = {
                    "ok": False,
                    "provider": pid,
                    "model": cfg.get("model", ""),
                    "error": reason,
                    "in_cooldown": True,
                }
                failure_reasons.append(f"{pid}: {reason}")
                continue
            check = self.check_cloud_provider(pid, force=refresh)
            cloud_checks[pid] = check
            if check.get("ok"):
                return {
                    "routing_mode": routing_mode,
                    "backend": "cloud",
                    "provider": pid,
                    "model": check.get("model") or cfg.get("model"),
                    "free_api_working": True,
                    "reason": f"Free API ({pid}) is active and verified.",
                    "cloud_checks": cloud_checks,
                }
            failure_reasons.append(f"{pid}: {check.get('error') or 'unavailable'}")

        if routing_mode == "cloud_only":
            return {
                "routing_mode": routing_mode,
                "backend": "cloud",
                "provider": None,
                "model": None,
                "free_api_working": False,
                "reason": "; ".join(failure_reasons) or "No Free API key is configured or working (Cloud Only mode).",
                "cloud_checks": cloud_checks,
            }

        reason_detail = "; ".join(failure_reasons) if failure_reasons else "no Free API key configured"
        return {
            "routing_mode": routing_mode,
            "backend": "offline",
            "provider": "ollama",
            "model": settings["model_assignments"]["primary"],
            "free_api_working": False,
            "reason": f"Free API unavailable ({reason_detail}); redirected to offline Ollama models.",
            "cloud_checks": cloud_checks,
        }

    def get_status(self, refresh: bool = False) -> Dict[str, Any]:
        settings = self.get_settings()
        try:
            models = self.discover_models(force=refresh)
            connected = True
            error = None
        except AIEngineError as exc:
            models = []
            connected = False
            error = str(exc)
        installed_names = [model["name"] for model in models]
        assignments = settings["model_assignments"]
        missing = {
            role: model for role, model in assignments.items()
            if model not in installed_names
        }
        running_names = [model.get("name") for model in self._running_models if model.get("name")]
        decision = self.decide_backend(refresh=refresh)

        cloud_providers_status: Dict[str, Any] = {}
        for spec in self.cloud_registry.list_specs():
            pid = spec["provider_id"]
            cfg = settings.get("cloud_providers", {}).get(pid, {})
            raw_key = str(cfg.get("api_key", "") or "").strip()
            health = decision["cloud_checks"].get(pid) or self._cloud_health_cache.get(pid) or {
                "ok": False,
                "provider": pid,
                "model": cfg.get("model") or spec["default_model"],
                "error": "No API key configured." if not raw_key else "Not yet verified.",
            }
            cloud_providers_status[pid] = {
                **spec,
                "enabled": bool(cfg.get("enabled", pid == "gemini")),
                "has_api_key": bool(raw_key),
                "api_key_masked": mask_api_key(raw_key),
                "model": cfg.get("model") or spec["default_model"],
                "priority": int(cfg.get("priority", 10)),
                "health": health,
                "task_models": (
                    self.task_model_plan(pid)
                    if raw_key and cfg.get("enabled") and settings.get("model_routing", "per_task") == "per_task"
                    else {}
                ),
            }

        return {
            "connected": connected,
            "url": settings["base_url"],
            "processing_mode": settings["processing_mode"],
            "routing_mode": settings.get("routing_mode", "auto"),
            "model_routing": settings.get("model_routing", "per_task"),
            "video_analysis": bool(settings.get("video_analysis", True)),
            "model_assignments": assignments,
            "configured_primary": assignments["primary"],
            "models": models,
            "available_models": installed_names,
            "running_models": list(self._running_models),
            "missing_assignments": missing,
            "active_model": assignments["primary"] if assignments["primary"] in running_names else None,
            "configured_primary_available": assignments["primary"] in installed_names,
            "error": error,
            "hardware": self.hardware_info(),
            "decision": decision,
            "cloud_providers": cloud_providers_status,
            "provider_catalog": self.cloud_registry.list_specs(),
            "free_api_working": bool(decision.get("free_api_working")),
        }

    def ensure_ollama_running(self, timeout: float = 45.0) -> None:
        """Start the local Ollama service if needed and wait until its API responds."""
        try:
            self.client.list_models(timeout=2.0)
            return
        except AIEngineError as exc:
            initial_error = exc
            host = urlparse(self.get_settings()["base_url"]).hostname
            if host not in {"127.0.0.1", "localhost", "::1"}:
                raise AIEngineError(
                    f"Could not connect to Ollama at {self.get_settings()['base_url']}: {initial_error}"
                ) from initial_error

        executable = shutil.which("ollama")
        if not executable:
            raise AIEngineError(
                "Ollama is not running and the 'ollama' executable was not found on PATH. "
                "Start Ollama or add its installation folder to PATH."
            ) from initial_error

        options: Dict[str, Any] = {
            "stdin": subprocess.DEVNULL,
            "stdout": subprocess.DEVNULL,
            "stderr": subprocess.DEVNULL,
        }
        if os.name == "nt":
            options["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            process = subprocess.Popen([executable, "serve"], **options)
        except OSError as exc:
            raise AIEngineError(f"Could not start the Ollama service: {exc}") from exc

        self._ollama_process = process
        deadline = time.monotonic() + timeout
        last_error = initial_error
        while time.monotonic() < deadline:
            try:
                self.client.list_models(timeout=2.0)
                return
            except AIEngineError as exc:
                last_error = exc
                time.sleep(0.5)

        raise AIEngineError(
            f"Ollama did not become available at {self.get_settings()['base_url']} "
            f"within {timeout:g} seconds after starting it: {last_error}"
        ) from last_error

    def initialize_primary_model(self) -> str:
        """Select and load the largest installed chat model for startup use."""
        models = self.discover_models(force=True)
        candidates = [
            model for model in models
            if "embed" not in str(model.get("name", "")).casefold()
            and isinstance(model.get("size"), (int, float))
            and model["size"] > 0
        ]
        if not candidates:
            raise AIEngineError("No installed chat models with size information are available for automatic selection.")

        assignments = self.get_settings()["model_assignments"]
        configured = assignments.get("primary")
        user_chosen = configured != DEFAULT_ASSIGNMENTS["primary"] and any(
            model["name"] == configured for model in candidates
        )
        primary = configured if user_chosen else max(
            candidates,
            key=lambda model: (
                "coder" not in str(model["name"]).casefold(),
                model["size"],
                model["name"] == assignments["primary"],
            ),
        )["name"]
        installed = {model.get("name") for model in models}
        stale = [role for role in ("reviewer", "fallback") if assignments.get(role) not in installed]
        if primary != assignments["primary"] or stale:
            assignments["primary"] = primary
            assignments.update({role: primary for role in stale})
            self.update_settings({"model_assignments": assignments})

        with self._inference_lock:
            if self._loaded_model != primary:
                self.client.load(primary)
                self._loaded_model = primary
        return primary

    def _resolve_model(self, role: str, requested_model: Optional[str]) -> Tuple[str, bool, Optional[str]]:
        try:
            installed = [model["name"] for model in self.discover_models()]
        except AIEngineError:
            raise
        if requested_model:
            if requested_model not in installed:
                raise AIEngineError(f"Requested model '{requested_model}' is not installed. Use Find Models to refresh.")
            return requested_model, False, None

        assignments = self.get_settings()["model_assignments"]
        model = assignments.get(role)
        if model in installed:
            return model, False, None

        fallback = assignments.get("fallback")
        if role != "fallback" and fallback in installed:
            return fallback, True, f"Assigned {role} model '{model}' is not installed; using configured fallback '{fallback}'."
        primary = assignments.get("primary")
        if role != "primary" and primary in installed:
            return primary, True, f"Assigned {role} model '{model}' is not installed; using primary '{primary}'."
        raise AIEngineError(
            f"Assigned {role} model '{model}' is not installed, and the configured fallback is unavailable."
        )

    def release_gpu(self) -> List[str]:
        with self._inference_lock:
            try:
                running = self.client.running_models(timeout=3.0)
            except AIEngineError:
                running = []
            freed = []
            for item in running:
                name = item.get("name") or item.get("model")
                if not name:
                    continue
                try:
                    self.client.unload(name)
                    freed.append(name)
                except AIEngineError:
                    pass
            self._loaded_model = None
            return freed

    def _switch_model(self, model: str) -> None:
        if self._loaded_model and self._loaded_model != model:
            self.client.unload(self._loaded_model)
            self._loaded_model = None

    @staticmethod
    def _read_chat_content(body: Dict[str, Any], model: str) -> str:
        message = body.get("message", {})
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str) or not content.strip():
            raise AIEngineError(f"Model '{model}' returned an empty chat response.")
        return content.strip()

    def _record_cloud_failure(self, provider_id: str, exc: CloudProviderError) -> None:
        cooldown = 300.0 if exc.quota_exhausted else 60.0
        self._cloud_cooldown_until[provider_id] = time.monotonic() + cooldown
        self._cloud_health_cache[provider_id] = {
            "ok": False,
            "provider": provider_id,
            "model": self.get_settings().get("cloud_providers", {}).get(provider_id, {}).get("model", ""),
            "error": str(exc),
            "quota_exhausted": exc.quota_exhausted,
            "auth_error": exc.auth_error,
            "checked_at": time.monotonic(),
        }

    def _cloud_models(self, provider_id: str, api_key: str) -> List[str]:
        cached = self._cloud_model_lists.get(provider_id)
        if cached and time.monotonic() - cached[0] < CLOUD_MODEL_LIST_TTL:
            return cached[1]
        provider = self.cloud_registry.get(provider_id)
        lister = getattr(provider, "list_models", None)
        try:
            models = list(lister(api_key, timeout=8.0)) if lister and api_key else []
        except Exception as exc:
            logger.warning("Could not list %s models: %s", provider_id, exc)
            models = []
        self._cloud_model_lists[provider_id] = (time.monotonic(), models)
        return models

    def task_model(self, provider_id: str, task: Optional[str]) -> Optional[str]:
        settings = self.get_settings()
        if settings.get("model_routing", "per_task") != "per_task" or task not in TASK_PROFILES:
            return None
        provider = self.cloud_registry.get(provider_id)
        if not provider:
            return None
        cfg = settings.get("cloud_providers", {}).get(provider_id, {})
        base = str(cfg.get("model") or provider.spec.default_model).strip()
        now = time.monotonic()
        candidates = [
            name for name in [base, *self._cloud_models(provider_id, str(cfg.get("api_key", "") or "").strip())]
            if now >= self._model_cooldown_until.get((provider_id, name), 0.0)
        ]
        avoid = model_family(self.task_model(provider_id, "analysis") or base) if task == "review" else None
        return best_model_for_task(candidates, task, preferred=base, avoid_family=avoid) or base

    def task_model_plan(self, provider_id: str) -> Dict[str, Optional[str]]:
        return {task: self.task_model(provider_id, task) for task in TASK_PROFILES}

    def _run_cloud_chat(
        self,
        provider_id: str,
        messages: Sequence[Dict[str, str]],
        system_prompt: str = "",
        model: Optional[str] = None,
        timeout: float = 90.0,
        json_mode: bool = False,
        task: Optional[str] = None,
    ) -> Dict[str, Any]:
        provider = self.cloud_registry.get(provider_id)
        if not provider:
            raise CloudProviderError(f"Unknown cloud provider '{provider_id}'.", provider=provider_id)
        cfg = self.get_settings().get("cloud_providers", {}).get(provider_id, {})
        api_key = str(cfg.get("api_key", "") or "").strip()
        target_model = (model or cfg.get("model") or provider.spec.default_model).strip()
        chat = lambda name: provider.chat(
            api_key=api_key,
            messages=messages,
            system_prompt=system_prompt,
            model=name,
            timeout=timeout,
            json_mode=json_mode,
        )
        routed = self.task_model(provider_id, task) if task else None
        if routed and routed != target_model:
            try:
                return chat(routed)
            except CloudProviderError as exc:
                if exc.auth_error:
                    raise
                cooldown = 1800.0 if exc.quota_exhausted else 300.0
                self._model_cooldown_until[(provider_id, routed)] = time.monotonic() + cooldown
                logger.warning("%s model %s failed for %s (%s); retrying with %s.", provider_id, routed, task, exc, target_model)
        return chat(target_model)

    def _invoke_ollama_chat(
        self,
        model: str,
        messages: Sequence[Dict[str, str]],
        system_prompt: str = "",
        timeout: float = 120.0,
        json_mode: bool = False,
    ) -> Dict[str, Any]:
        timeout = max(timeout, LOCAL_MIN_TIMEOUT)
        if hasattr(self.client, "chat_history") and len(messages) > 1:
            return self.client.chat_history(
                model,
                messages,
                system_prompt=system_prompt,
                timeout=timeout,
                json_mode=json_mode,
            )
        if len(messages) == 1:
            prompt_text = str(messages[0].get("content", ""))
        else:
            prompt_text = "\n".join(
                f"{str(m.get('role', 'user')).upper()}: {str(m.get('content', '')).strip()}"
                for m in messages
                if isinstance(m, dict) and str(m.get("content", "")).strip()
            )
        return self.client.chat(
            model,
            prompt_text,
            system_prompt=system_prompt,
            timeout=timeout,
            json_mode=json_mode,
        )

    def chat_messages(
        self,
        messages: Sequence[Dict[str, str]],
        system_prompt: str = "",
        role: str = "primary",
        model: Optional[str] = None,
        provider: Optional[str] = None,
        timeout: float = 90.0,
        json_mode: bool = False,
        allow_fallback: bool = True,
        allow_cloud: bool = True,
        task: Optional[str] = None,
    ) -> Dict[str, Any]:
        if not messages or not any(isinstance(m, dict) and str(m.get("content", "")).strip() for m in messages):
            raise AIEngineError("Cannot run an empty AI chat.")
        if role not in DEFAULT_ASSIGNMENTS:
            raise AIEngineError(f"Unknown model role: {role}.")

        settings = self.get_settings()
        routing_mode = settings.get("routing_mode", "auto")
        started = time.monotonic()
        cloud_warning: Optional[str] = None
        used_fallback = False

        # Explicit cloud provider test or direct provider selection
        if provider and provider != "ollama":
            try:
                cloud_res = self._run_cloud_chat(
                    provider_id=provider,
                    messages=messages,
                    system_prompt=system_prompt,
                    model=model,
                    timeout=timeout,
                    json_mode=json_mode,
                    task=None if model else task,
                )
                return {
                    "text": cloud_res["text"],
                    "model": cloud_res["model"],
                    "role": role,
                    "task": task,
                    "source": provider,
                    "provider": provider,
                    "backend": "cloud",
                    "used_fallback": False,
                    "warning": None,
                    "routing_reason": f"Using Free API ({provider}).",
                    "elapsed_seconds": round(time.monotonic() - started, 2),
                    "metrics": cloud_res.get("metrics", {}),
                }
            except CloudProviderError as exc:
                self._record_cloud_failure(provider, exc)
                if routing_mode == "cloud_only" or not allow_fallback:
                    raise AIEngineError(str(exc)) from exc
                cloud_warning = f"Free API ({provider}) failed ({exc}); redirected to offline Ollama models."
                used_fallback = True
        elif allow_cloud and provider != "ollama" and not model:
            decision = self.decide_backend()
            cloud_failures: List[str] = []
            while decision["backend"] == "cloud" and decision.get("provider"):
                pid = decision["provider"]
                try:
                    cloud_res = self._run_cloud_chat(
                        provider_id=pid,
                        messages=messages,
                        system_prompt=system_prompt,
                        model=decision.get("model"),
                        timeout=timeout,
                        json_mode=json_mode,
                        task=task,
                    )
                    return {
                        "text": cloud_res["text"],
                        "model": cloud_res["model"],
                        "role": role,
                        "task": task,
                        "source": pid,
                        "provider": pid,
                        "backend": "cloud",
                        "used_fallback": False,
                        "warning": None,
                        "routing_reason": decision.get("reason"),
                        "elapsed_seconds": round(time.monotonic() - started, 2),
                        "metrics": cloud_res.get("metrics", {}),
                    }
                except CloudProviderError as exc:
                    self._record_cloud_failure(pid, exc)
                    if not allow_fallback:
                        raise AIEngineError(str(exc)) from exc
                    cloud_failures.append(f"{pid}: {exc}")
                    decision = self.decide_backend()
            if cloud_failures:
                if routing_mode == "cloud_only":
                    raise AIEngineError("; ".join(cloud_failures))
                cloud_warning = f"Free API failed ({'; '.join(cloud_failures)}); redirected to offline Ollama models."
                used_fallback = True
            elif decision["backend"] == "cloud":
                raise AIEngineError(decision.get("reason") or "No Free API provider is available.")
            elif decision.get("cloud_checks"):
                cloud_warning = decision.get("reason")
                used_fallback = True

        # Offline Ollama path (direct or redirected from Free API)
        selected, model_fallback, model_warning = self._resolve_model(role, model if provider in {None, "ollama"} else None)
        used_fallback = used_fallback or model_fallback
        combined_warning = " ".join(w for w in [cloud_warning, model_warning] if w) or None
        primary_model = selected
        with self._inference_lock:
            try:
                self._switch_model(selected)
                body = self._invoke_ollama_chat(
                    selected,
                    messages,
                    system_prompt=system_prompt,
                    timeout=timeout,
                    json_mode=json_mode,
                )
                content = self._read_chat_content(body, selected)
                self._loaded_model = selected
            except AIEngineError as primary_error:
                fallback = settings["model_assignments"]["fallback"]
                if not allow_fallback or model or role == "fallback" or fallback == selected:
                    raise
                installed = [item["name"] for item in self.discover_models(force=True)]
                if fallback not in installed:
                    raise AIEngineError(
                        f"Model '{selected}' failed ({primary_error}); configured fallback '{fallback}' is not installed."
                    ) from primary_error
                self._switch_model(fallback)
                selected = fallback
                fallback_msg = f"Model '{primary_model}' failed; retried with configured fallback '{fallback}'."
                combined_warning = " ".join(w for w in [cloud_warning, fallback_msg] if w)
                try:
                    body = self._invoke_ollama_chat(
                        selected,
                        messages,
                        system_prompt=system_prompt,
                        timeout=timeout,
                        json_mode=json_mode,
                    )
                    content = self._read_chat_content(body, selected)
                    self._loaded_model = selected
                    used_fallback = True
                except AIEngineError as fallback_error:
                    raise AIEngineError(
                        f"Primary model '{primary_model}' failed ({primary_error}); fallback '{fallback}' failed ({fallback_error})."
                    ) from fallback_error

        return {
            "text": content,
            "model": selected,
            "role": role,
            "task": task,
            "source": "ollama",
            "provider": "ollama",
            "backend": "offline",
            "used_fallback": used_fallback,
            "warning": combined_warning,
            "routing_reason": combined_warning or "Using local offline Ollama models.",
            "elapsed_seconds": round(time.monotonic() - started, 2),
            "metrics": {
                "prompt_tokens": body.get("prompt_eval_count"),
                "response_tokens": body.get("eval_count"),
            },
        }

    def generate_text(
        self,
        prompt: str,
        system_prompt: str = "",
        role: str = "primary",
        model: Optional[str] = None,
        timeout: float = 120.0,
        json_mode: bool = False,
        allow_fallback: bool = True,
        allow_cloud: bool = True,
        provider: Optional[str] = None,
        task: Optional[str] = None,
    ) -> Dict[str, Any]:
        if not isinstance(prompt, str) or not prompt.strip():
            raise AIEngineError("Cannot run an empty AI prompt.")
        return self.chat_messages(
            messages=[{"role": "user", "content": prompt}],
            system_prompt=system_prompt,
            role=role,
            model=model,
            provider=provider,
            timeout=timeout,
            json_mode=json_mode,
            allow_fallback=allow_fallback,
            allow_cloud=allow_cloud,
            task=task,
        )

    @staticmethod
    def parse_json_response(text: str) -> Any:
        cleaned = text.strip()
        if cleaned.startswith("```"):
            lines = cleaned.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            cleaned = "\n".join(lines).strip()
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError as exc:
            raise AIEngineError(f"Model returned invalid JSON: {exc}") from exc

    def generate_json(self, prompt: str, **kwargs: Any) -> Tuple[Any, Dict[str, Any]]:
        result = self.generate_text(prompt, json_mode=True, **kwargs)
        return self.parse_json_response(result["text"]), result

    def video_analysis_available(self) -> bool:
        settings = self.get_settings()
        cfg = settings.get("cloud_providers", {}).get("gemini", {})
        return (
            bool(settings.get("video_analysis", True))
            and settings.get("routing_mode", "auto") != "offline_only"
            and bool(cfg.get("enabled"))
            and bool(str(cfg.get("api_key", "") or "").strip())
            and self.cloud_registry.get("gemini") is not None
            and time.monotonic() >= self._cloud_cooldown_until.get("gemini", 0.0)
        )

    def analyze_video_json(self, video_path: str, prompt: str, timeout: float = 900.0) -> Tuple[Any, Dict[str, Any]]:
        if not self.video_analysis_available():
            raise AIEngineError("Gemini video analysis is turned off or unavailable.")
        cfg = self.get_settings().get("cloud_providers", {}).get("gemini", {})
        provider = self.cloud_registry.get("gemini")
        model = self.task_model("gemini", "analysis") or str(cfg.get("model") or provider.spec.default_model)
        try:
            result = provider.analyze_video(
                api_key=str(cfg.get("api_key", "") or "").strip(),
                video_path=str(video_path),
                prompt=prompt,
                model=model,
                timeout=timeout,
            )
        except CloudProviderError as exc:
            self._record_cloud_failure("gemini", exc)
            raise AIEngineError(str(exc)) from exc
        return self.parse_json_response(result["text"]), result

    def embed_texts(self, texts: Sequence[str], timeout: float = 90.0) -> Tuple[List[List[float]], str]:
        if not texts:
            return [], ""
        try:
            installed = [model["name"] for model in self.discover_models()]
        except AIEngineError:
            raise
        model = self.get_settings()["model_assignments"]["embedding"]
        if model not in installed:
            raise AIEngineError(f"Assigned embedding model '{model}' is not installed.")
        with self._inference_lock:
            self._switch_model(model)
            vectors = self.client.embed(model, texts, timeout=timeout)
            self._loaded_model = model
        return vectors, model

    def select_clip_candidates(
        self,
        sentences: List[Dict[str, Any]],
        min_seconds: float,
        max_seconds: float,
        top_k: int,
        processing_mode: Optional[str] = None,
        progress_cb: Optional[Callable[[str, float], None]] = None,
        replay_heatmap: Optional[List[Dict[str, Any]]] = None,
        visual_moments: Optional[List[Dict[str, Any]]] = None,
        brief: str = "",
    ) -> Dict[str, Any]:
        mode = processing_mode or self.get_settings()["processing_mode"]
        if mode not in PROCESSING_MODES:
            raise AIEngineError(f"Unsupported AI processing mode: {mode}.")
        sentences = [dict(item, sid=pos) for pos, item in enumerate(sentences)]
        chunks = self._chunk_sentences(sentences)
        candidates: List[Dict[str, Any]] = []
        used_models: List[str] = []
        used_sources: List[str] = []
        warnings: List[str] = []
        heat = [self._chunk_signals(chunk, replay_heatmap, visual_moments) for chunk in chunks]
        chunks, window_scores, heat = self._shortlist_chunks(
            chunks, top_k, warnings, heat=heat, progress_cb=progress_cb, brief=brief
        )

        pickers = [("primary", True)] + ([("reviewer", False)] if mode == "maximum_quality" else [])
        for picker_role, picker_cloud in pickers:
            def run_chunk(chunk, picker_role=picker_role, picker_cloud=picker_cloud):
                prompt = self._candidate_prompt(chunk, min_seconds, max_seconds, min(3, max(1, top_k)), brief=brief)
                try:
                    return self.generate_json(
                        prompt,
                        system_prompt="You identify self-contained podcast clips and return only valid JSON.",
                        role=picker_role,
                        allow_cloud=picker_cloud,
                        task="analysis",
                        timeout=180.0,
                    ), None
                except AIEngineError as exc:
                    return None, exc

            # Cloud chunks run concurrently; local Ollama calls still queue on _inference_lock.
            pool = ThreadPoolExecutor(max_workers=CHUNK_WORKERS)
            outcomes = pool.map(run_chunk, chunks)
            for index, chunk in enumerate(chunks):
                if progress_cb:
                    progress_cb(
                        f"Analyzing transcript chunk {index + 1}/{len(chunks)} with the {picker_role} model...",
                        33.0 + 5.0 * (index + 1) / max(1, len(chunks)),
                    )
                outcome, exc = next(outcomes)
                if exc is not None:
                    pool.shutdown(wait=False, cancel_futures=True)
                    if picker_role == "primary":
                        raise exc
                    warnings.append(f"Second-opinion clip picker skipped: {exc}")
                    break
                parsed, result = outcome
                used_models.append(result["model"])
                used_sources.append(result.get("source", "ollama"))
                if result.get("warning"):
                    warnings.append(result["warning"])
                if progress_cb:
                    status = result.get("warning") or f"Chunk {index + 1} completed with {result['model']} ({result.get('source', 'ollama')})."
                    progress_cb(status, 33.0 + 5.0 * (index + 1) / max(1, len(chunks)))
                entries = parsed.get("clips", []) if isinstance(parsed, dict) else parsed
                if not isinstance(entries, list):
                    warnings.append(f"{picker_role.title()} model returned no clip list for transcript chunk {index + 1}.")
                    continue
                for entry in entries:
                    candidate = self._validate_candidate(entry, chunk, min_seconds, max_seconds)
                    if candidate:
                        candidate["selection_model"] = result["model"]
                        signal = heat[index]
                        if window_scores[index] is not None:
                            window_value = max(window_scores[index], 100.0 * self._hot_signal(signal))
                            candidate["picker_score"] = candidate["virality_score"]
                            candidate["window_score"] = int(round(window_value))
                            candidate["virality_score"] = int(round(
                                0.6 * candidate["virality_score"] + 0.4 * window_value
                            ))
                        if signal.get("replay") is not None:
                            candidate["audience_replay"] = round(signal["replay"], 2)
                        if signal.get("visual") is not None:
                            candidate["visual_score"] = int(round(signal["visual"] * 100))
                            candidate["visual_reason"] = signal.get("visual_reason", "")
                        candidates.append(candidate)
            pool.shutdown(wait=False)

        primary_source = used_sources[0] if used_sources else "ollama"
        candidates = self._dedupe_by_overlap(candidates)
        if not candidates:
            return {
                "candidates": [],
                "provenance": {
                    "source": primary_source,
                    "sources": list(dict.fromkeys(used_sources)),
                    "processing_mode": mode,
                    "models": list(dict.fromkeys(used_models)),
                    "warnings": warnings,
                },
            }

        if mode in {"balanced", "maximum_quality"}:
            if progress_cb:
                progress_cb(
                    f"Reviewing {len(candidates)} candidates with the assigned reviewer model...",
                    38.5,
                )
            candidates, reviewer_models, review_warning = self._review_candidates(
                candidates, sentences, top_k, mode, progress_cb=progress_cb, brief=brief
            )
            used_models.extend(reviewer_models)
            if review_warning:
                warnings.append(review_warning)

        if mode == "maximum_quality":
            if progress_cb:
                progress_cb("Embedding candidate context with the assigned semantic model...", 39.5)
            try:
                candidates, embedding_model = self._semantic_dedupe(candidates, sentences)
                if embedding_model:
                    used_models.append(embedding_model)
                    if progress_cb:
                        progress_cb(f"Semantic duplicate check completed with {embedding_model}.", 40.0)
            except AIEngineError as exc:
                warnings.append(f"Semantic duplicate check unavailable: {exc}")
                if progress_cb:
                    progress_cb(f"Semantic deduplication skipped: {exc}", 40.0)

        candidates.sort(key=lambda item: item.get("virality_score", 0), reverse=True)
        candidates = candidates[:top_k]
        for candidate in candidates:
            candidate["model_provenance"] = {
                "source": primary_source,
                "sources": list(dict.fromkeys(used_sources)),
                "processing_mode": mode,
                "models": list(dict.fromkeys(used_models)),
                "warnings": warnings,
            }
        return {
            "candidates": candidates,
            "provenance": {
                "source": primary_source,
                "sources": list(dict.fromkeys(used_sources)),
                "processing_mode": mode,
                "models": list(dict.fromkeys(used_models)),
                "warnings": warnings,
            },
        }

    def _shortlist_chunks(
        self,
        chunks: List[List[Dict[str, Any]]],
        top_k: int,
        warnings: List[str],
        heat: Optional[List[Dict[str, Any]]] = None,
        progress_cb: Optional[Callable[[str, float], None]] = None,
        brief: str = "",
    ) -> Tuple[List[List[Dict[str, Any]]], List[Optional[float]], List[Dict[str, Any]]]:
        heat = heat or [{} for _ in chunks]
        unscored: List[Optional[float]] = [None] * len(chunks)
        keep = max(3, -(-top_k // 2) + 2)
        if len(chunks) <= keep:
            return chunks, unscored, heat
        if progress_cb:
            progress_cb(f"Scoring {len(chunks)} transcript windows to find the strongest moments...", 33.0)
        offsets = list(range(0, len(chunks), SCORE_BATCH_CHUNKS))

        def run_batch(offset):
            prompt = self._score_prompt(
                chunks[offset:offset + SCORE_BATCH_CHUNKS], offset, heat[offset:offset + SCORE_BATCH_CHUNKS], brief=brief
            )
            try:
                return self.generate_json(
                    prompt,
                    system_prompt="You rank podcast transcript windows for short-form potential and return only valid JSON.",
                    role="primary",
                    allow_cloud=True,
                    task="analysis",
                    timeout=120.0,
                )[0], None
            except AIEngineError as exc:
                return None, exc

        scores: Dict[int, float] = {}
        with ThreadPoolExecutor(max_workers=CHUNK_WORKERS) as pool:
            for parsed, exc in pool.map(run_batch, offsets):
                if exc is not None:
                    warnings.append(f"Window scoring batch skipped: {exc}")
                    continue
                entries = parsed.get("windows", []) if isinstance(parsed, dict) else parsed
                for item in entries if isinstance(entries, list) else []:
                    if not isinstance(item, dict):
                        continue
                    index = self._sentence_id(item.get("id"))
                    try:
                        score = float(item.get("score"))
                    except (TypeError, ValueError):
                        continue
                    if index is not None and 0 <= index < len(chunks):
                        scores[index] = score
        if not scores:
            warnings.append("Window scoring returned nothing; every transcript window was analyzed.")
            return chunks, unscored, heat
        ranked = sorted(range(len(chunks)), key=lambda i: -scores.get(i, 50.0))
        picked = ranked[:keep]
        hot = sorted(
            (i for i in ranked[keep:] if self._hot_signal(heat[i])),
            key=lambda i: -self._hot_signal(heat[i]),
        )[:max(1, keep // 3)]
        for i in hot:
            cold = [j for j in picked if not self._hot_signal(heat[j])]
            if not cold:
                break
            picked.remove(cold[-1])
            picked.append(i)
        picked.sort()
        return [chunks[i] for i in picked], [scores.get(i) for i in picked], [heat[i] for i in picked]

    @staticmethod
    def _hot_signal(signal: Dict[str, Any]) -> float:
        replay = signal.get("replay") or 0.0
        visual = signal.get("visual") or 0.0
        return max(replay if replay >= REPLAY_HOT else 0.0, visual if visual >= VISUAL_HOT else 0.0)

    @classmethod
    def _chunk_signals(
        cls,
        chunk: List[Dict[str, Any]],
        heatmap: Optional[List[Dict[str, Any]]],
        visual_moments: Optional[List[Dict[str, Any]]],
    ) -> Dict[str, Any]:
        signal: Dict[str, Any] = {}
        # The opening seconds replay highest on most videos only because every viewer starts there.
        replay = cls._chunk_peak(chunk, heatmap, REPLAY_SKIP_SECONDS)
        if replay:
            signal["replay"] = float(replay["value"])
        visual = cls._chunk_peak(chunk, visual_moments, 0.0)
        if visual:
            signal["visual"] = float(visual["value"])
            signal["visual_reason"] = str(visual.get("reason", "") or "").strip()[:160]
        return signal

    @staticmethod
    def _chunk_peak(
        chunk: List[Dict[str, Any]],
        points: Optional[List[Dict[str, Any]]],
        skip_seconds: float,
    ) -> Optional[Dict[str, Any]]:
        if not points or not chunk:
            return None
        start = float(chunk[0].get("start", 0))
        end = float(chunk[-1].get("end", 0))
        best = None
        for point in points:
            try:
                mid = (float(point["start"]) + float(point["end"])) / 2.0
                value = float(point["value"])
            except (KeyError, TypeError, ValueError):
                continue
            if mid >= skip_seconds and start <= mid <= end and (best is None or value > float(best["value"])):
                best = point
        return best

    @staticmethod
    def _score_prompt(
        chunks: List[List[Dict[str, Any]]],
        offset: int,
        heat: Optional[List[Dict[str, Any]]] = None,
        brief: str = "",
    ) -> str:
        blocks = []
        for pos, chunk in enumerate(chunks):
            text = " ".join(str(item.get("text", "")).strip() for item in chunk)
            signal = heat[pos] if heat and pos < len(heat) else {}
            tags = []
            if signal.get("replay") is not None:
                tags.append(f"audience replay {signal['replay']:.2f}")
            if signal.get("visual") is not None:
                reason = f": {signal['visual_reason']}" if signal.get("visual_reason") else ""
                tags.append(f"on-camera moment {signal['visual']:.2f}{reason}")
            tag = f" ({'; '.join(tags)})" if tags else ""
            blocks.append(
                f"W{offset + pos} [{float(chunk[0].get('start', 0)):.1f}-{float(chunk[-1].get('end', 0)):.1f}]{tag} {text}"
            )
        return (
            "You are a senior short-form video strategist. Score EVERY window below by how well its best moment "
            "would work as a standalone TikTok, Reel or Short.\n"
            "Rules:\n"
            "1. score is an integer 0 to 100. Use the whole range; most windows of a normal video are not clippable.\n"
            "2. The main test: would the first 2 seconds of its best moment stop a cold viewer who has seen nothing else? "
            "Windows that only work with earlier context score low.\n"
            "3. Reward strong hooks, conflict, surprise, emotion, novelty, big numbers and a clear payoff.\n"
            "4. Put intros, outros, sponsor reads, housekeeping and rambling transitions under 30.\n"
            "5. audience replay (0 to 1) shows how often real YouTube viewers rewatched that stretch. A high value is "
            "strong evidence the moment lands, so weigh it up, but the window must still work for a cold viewer.\n"
            "6. on-camera moment (0 to 1) comes from a model that watched and heard the video: reactions, laughter, "
            "gestures, demonstrations or reveals the transcript cannot show. Weigh it up the same way.\n"
            "7. Return exactly one entry per window, using its id.\n"
            'Return JSON only: {"windows":[{"id":"W0","score":72,"reason":"Very short reason"}]}\n\n'
            + MultiModelAIEngine._brief_block(brief, "Score each window on how well it delivers the brief AND works as a standalone short.")
            + "Windows:\n" + "\n".join(blocks)
        )

    @staticmethod
    def _brief_block(brief: str, instruction: str) -> str:
        brief = str(brief or "").strip()
        if not brief:
            return ""
        return (
            "CREATOR BRIEF (the creator's own notes: topics, questions, an outline or a doc about this video). "
            f"{instruction}\n<brief>\n{brief}\n</brief>\n\n"
        )

    @staticmethod
    def _chunk_sentences(sentences: List[Dict[str, Any]], max_chars: int = 3000) -> List[List[Dict[str, Any]]]:
        chunks: List[List[Dict[str, Any]]] = []
        current: List[Dict[str, Any]] = []
        char_count = 0
        for sentence in sentences:
            text = str(sentence.get("text", "")).strip()
            if not text:
                continue
            line_size = len(text) + 32
            if current and char_count + line_size > max_chars:
                chunks.append(current)
                overlap = current[-2:] if len(current) > 2 else current[-1:]
                current = list(overlap)
                char_count = sum(len(str(item.get("text", ""))) + 32 for item in current)
            current.append(sentence)
            char_count += line_size
        if current:
            chunks.append(current)
        return chunks

    @staticmethod
    def _candidate_prompt(
        sentences: List[Dict[str, Any]],
        min_seconds: float,
        max_seconds: float,
        count: int,
        brief: str = "",
    ) -> str:
        lines = []
        for pos, item in enumerate(sentences):
            sid = item.get("sid", pos)
            lines.append(
                f"S{sid} [{float(item.get('start', 0)):.1f}-{float(item.get('end', 0)):.1f}] {item.get('text', '').strip()}"
            )
        return (
            f"You are a viral short-form editor. Find up to {count} distinct clips for TikTok, Reels and Shorts in this "
            f"podcast transcript. Each clip should last {min_seconds:.0f} to {max_seconds:.0f} seconds "
            f"(up to {max_seconds + 10.0:.0f} seconds only to finish the answer).\n"
            "Rules:\n"
            "1. Pick clips by sentence id. start_id is the first sentence, end_id is the last sentence (inclusive).\n"
            "2. Best clips are a question and its full answer, a surprising claim with its proof, or a short story with its payoff.\n"
            "3. start_id must make sense with no context: prefer the question itself or a bold opening line. In an interview or podcast, when the clip "
            "is a guest's answer, start_id is the host's question that prompted it (its core sentence, not the small talk before it), "
            "never the first sentence of the answer. Never start on "
            "a sentence that begins with and, but, so, because, that, which, or refers back with it/this/that.\n"
            "4. end_id must be the sentence that lands the answer or punchline. Never end mid-explanation or on a new question.\n"
            "5. Clips must not overlap each other.\n"
            "6. hook: a scroll-stopping caption of 4 to 10 words written by you for the top of the video, grounded in what is said. "
            "No emojis, no hashtags, no quotes. Use the strongest fitting pattern: open question (Why does everyone get "
            "this wrong?), hot take (Stop doing this. Seriously.), number shock (97% of people miss this.), story loop "
            "(This one email almost ruined me.) or POV (POV: you finally understand it.). Name the concrete thing that "
            "happens in THIS clip: the number, claim, name or action. A hook that could fit any clip of this video is "
            "wrong; if nothing concrete can be named, quote the clip's strongest line. Write it in the transcript's language.\n"
            "7. question: the question the clip answers, in under 12 words.\n"
            "8. 2-second test: the start_id sentence must stop a cold viewer from scrolling. If it would not, "
            "move start_id or skip the clip.\n"
            "9. If the opening needs earlier context, move start_id earlier. Never cut the payoff to make room.\n"
            "10. Every clip must land a different point. Never return two clips with the same story, claim or joke.\n"
            "11. Skip intros, outros, sponsor reads and housekeeping unless they are the hook.\n"
            "Return JSON only:\n"
            '{"clips":[{"start_id":12,"end_id":19,"type":"qa","question":"Why do creators burn out?",'
            '"hook":"He worked 14 hours a day until this happened","title":"Clear descriptive title of 8-14 words",'
            '"virality_score":92,"reason":"Complete question and answer with a strong payoff"}]}\n'
            "type is one of qa, story, insight, hot_take.\n\n"
            + MultiModelAIEngine._brief_block(brief, "Prefer clips that deliver what the brief asks for; a clip that "
                                              "matches the brief beats a generic viral moment. Every rule above still applies.")
            + "Transcript:\n" + "\n".join(lines)
        )

    @staticmethod
    def _validate_candidate(
        entry: Any,
        chunk: List[Dict[str, Any]],
        min_seconds: float,
        max_seconds: float,
    ) -> Optional[Dict[str, Any]]:
        if not isinstance(entry, dict):
            return None
        start = end = None
        by_id = {}
        for pos, item in enumerate(chunk):
            by_id[MultiModelAIEngine._sentence_id(item.get("sid", pos))] = item
        first = by_id.get(MultiModelAIEngine._sentence_id(entry.get("start_id")))
        last = by_id.get(MultiModelAIEngine._sentence_id(entry.get("end_id")))
        if first is not None and last is not None and "start" in first and "end" in last:
            start = float(first.get("start", 0))
            end = float(last.get("end", 0))
            last_pos = next((pos for pos, item in enumerate(chunk) if item is last), len(chunk) - 1)
            for item in chunk[last_pos + 1:]:
                if end - start >= min_seconds:
                    break
                next_end = float(item.get("end", end))
                if next_end - start > max_seconds + 10.0:
                    break
                end = next_end
        if start is None or end is None or end <= start:
            try:
                start = float(entry.get("start"))
                end = float(entry.get("end"))
            except (TypeError, ValueError):
                return None
        chunk_start = float(chunk[0].get("start", 0))
        chunk_end = float(chunk[-1].get("end", 0))
        duration = end - start
        if start < chunk_start - 0.25 or end > chunk_end + 0.25:
            return None
        if duration < min_seconds or duration > max_seconds + 10.0:
            return None
        title = str(entry.get("title", "")).strip()
        hook = str(entry.get("hook", "")).strip()
        if not title or not hook:
            return None
        try:
            score = max(0, min(100, int(float(entry.get("virality_score", entry.get("score", 50))))))
        except (TypeError, ValueError):
            score = 50
        return {
            "start": round(start, 2),
            "end": round(end, 2),
            "duration": round(duration, 2),
            "title": title,
            "hook": hook,
            "virality_score": score,
            "reason": str(entry.get("reason", "Selected by the assigned AI model.")),
            "clip_type": str(entry.get("type", "") or "").strip().lower()[:20],
            "question": str(entry.get("question", "") or "").strip()[:140],
        }

    @staticmethod
    def _sentence_id(value: Any) -> Optional[int]:
        if value is None:
            return None
        match = re.search(r"\d+", str(value))
        return int(match.group(0)) if match else None

    @staticmethod
    def _dedupe_by_overlap(candidates: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        kept: List[Dict[str, Any]] = []
        for candidate in sorted(candidates, key=lambda item: item["virality_score"], reverse=True):
            duplicate = False
            for existing in kept:
                overlap = max(
                    0.0,
                    min(candidate["end"], existing["end"]) - max(candidate["start"], existing["start"]),
                )
                ratio = overlap / max(1.0, min(candidate["duration"], existing["duration"]))
                if ratio >= 0.55:
                    duplicate = True
                    break
            if not duplicate:
                kept.append(candidate)
        return kept

    def _panel_discussion(
        self,
        candidates_text: List[str],
        count: int,
        brief: str,
    ) -> Tuple[Dict[int, Dict[str, Any]], List[str], List[str]]:
        def ask(agent):
            key, name, focus = agent
            prompt = (
                f"You are the {name} on a short-form video editorial panel. {focus} Score every one of the {count} "
                "clips 0 to 100 from your angle only and give one blunt sentence each. Use the whole range. Return JSON only: "
                '{"notes":[{"index":0,"score":80,"note":"One blunt sentence","hook":"Optional sharper hook"}]}\n\n'
                + self._brief_block(brief, "Judge each clip against the brief too.")
                + "Clips:\n" + "\n".join(candidates_text)
            )
            try:
                parsed, result = self.generate_json(
                    prompt,
                    system_prompt=f"You are a {name} for viral short-form video. Return only valid JSON.",
                    role="reviewer",
                    task="review",
                    timeout=120.0,
                )
                return key, name, parsed, result, None
            except AIEngineError as exc:
                return key, name, None, None, exc

        panel: Dict[int, Dict[str, Any]] = {}
        models: List[str] = []
        warnings: List[str] = []
        with ThreadPoolExecutor(max_workers=CHUNK_WORKERS) as pool:
            for key, name, parsed, result, exc in pool.map(ask, PANEL_AGENTS):
                if exc is not None:
                    warnings.append(f"{name} skipped: {exc}")
                    continue
                models.append(result["model"])
                notes = parsed.get("notes", []) if isinstance(parsed, dict) else parsed
                for item in notes if isinstance(notes, list) else []:
                    if not isinstance(item, dict):
                        continue
                    try:
                        index = int(item.get("index"))
                        score = max(0, min(100, int(float(item.get("score")))))
                    except (TypeError, ValueError):
                        continue
                    if not 0 <= index < count:
                        continue
                    entry = {"score": score, "note": str(item.get("note", "") or "").strip()[:200]}
                    hook = " ".join(str(item.get("hook") or "").split())
                    if hook:
                        entry["hook"] = hook[:120]
                    panel.setdefault(index, {})[key] = entry
        return panel, list(dict.fromkeys(models)), warnings

    @staticmethod
    def _panel_text(panel: Dict[int, Dict[str, Any]]) -> str:
        names = {key: name for key, name, _ in PANEL_AGENTS}
        lines = []
        for index in sorted(panel):
            views = []
            for key, entry in panel[index].items():
                hook = f" (suggests hook: {entry['hook']})" if entry.get("hook") else ""
                views.append(f"{names.get(key, key)} {entry['score']}: {entry['note']}{hook}")
            lines.append(f"Clip {index}: " + " | ".join(views))
        return "\n".join(lines)

    def _review_candidates(
        self,
        candidates: List[Dict[str, Any]],
        sentences: List[Dict[str, Any]],
        top_k: int,
        mode: str,
        progress_cb: Optional[Callable[[str, float], None]] = None,
        brief: str = "",
    ) -> Tuple[List[Dict[str, Any]], List[str], Optional[str]]:
        shortlist_size = max(top_k * (4 if mode == "maximum_quality" else 2), 8 if mode == "maximum_quality" else 5)
        shortlist = candidates[: min(len(candidates), shortlist_size)]
        reviewed: List[Dict[str, Any]] = []
        models_used: List[str] = []
        warnings: List[str] = []
        batch_size = 8
        batches = [shortlist[index:index + batch_size] for index in range(0, len(shortlist), batch_size)]

        for batch_index, batch in enumerate(batches):
            candidates_text = []
            for index, candidate in enumerate(batch):
                context = " ".join(
                    item.get("text", "")
                    for item in sentences
                    if float(item.get("end", 0)) > candidate["start"]
                    and float(item.get("start", 0)) < candidate["end"]
                )
                candidates_text.append(
                    f"{index}: {candidate['title']} | {candidate['start']:.1f}-{candidate['end']:.1f}s | "
                    f"Hook: {candidate['hook']} | Draft reason: {candidate['reason']} | Transcript: {context[:3000]}"
                )
            panel: Dict[int, Dict[str, Any]] = {}
            if mode == "maximum_quality":
                if progress_cb:
                    names = ", ".join(agent[1] for agent in PANEL_AGENTS)
                    progress_cb(f"Editorial panel ({names}) is debating batch {batch_index + 1}/{len(batches)}...", 38.8)
                panel, panel_models, panel_warnings = self._panel_discussion(candidates_text, len(batch), brief)
                models_used.extend(panel_models)
                warnings.extend(panel_warnings)
            if panel:
                prompt = (
                    "You are the producer of a short-form channel. Your editorial panel argued about the clips below. "
                    "Weigh their arguments, settle the disagreements, and give the final ranking. A clip that fails the "
                    "Story Editor (needs earlier context or has no payoff) cannot rank high whatever its hook. If a "
                    "clearly stronger hook (4 to 10 words, grounded in what is said) came out of the discussion, return "
                    "it as hook; otherwise leave hook out. Do not change timestamps or invent information. Return JSON only: "
                    '{"ranking":[{"index":0,"score":90,"reason":"Short reason","hook":"Optional sharper hook"}]}\n\n'
                    + self._brief_block(brief, "Clips that deliver the brief should rank higher.")
                    + "Clips:\n" + "\n".join(candidates_text)
                    + "\n\nPanel discussion:\n" + self._panel_text(panel)
                )
            else:
                prompt = (
                    f"Review candidate clips for completeness, context, factual support, and distinctiveness. "
                    f"Mode: {mode}. Rank each of the {len(batch)} candidates from strongest to weakest. "
                    "Do not change timestamps or invent information. Return JSON only: "
                    '{"ranking":[{"index":0,"score":90,"reason":"Short reason"}]}\n\n'
                    + "\n".join(candidates_text)
                )
            try:
                parsed, result = self.generate_json(
                    prompt,
                    system_prompt="You are a strict short-form video quality reviewer.",
                    role="reviewer",
                    task="review",
                    timeout=120.0,
                )
                models_used.append(result["model"])
                if result.get("warning"):
                    warnings.append(result["warning"])
                ranking = parsed.get("ranking", []) if isinstance(parsed, dict) else []
                if not isinstance(ranking, list):
                    raise AIEngineError("Reviewer returned an invalid ranking list.")
                for item in ranking:
                    if not isinstance(item, dict):
                        continue
                    try:
                        index = int(item.get("index"))
                        if index < 0 or index >= len(batch):
                            continue
                        candidate = batch[index]
                        reviewed_candidate = dict(candidate)
                        review_score = max(0, min(100, float(item.get("score", candidate["virality_score"]))))
                        reviewed_candidate["primary_score"] = candidate["virality_score"]
                        reviewed_candidate["virality_score"] = int(
                            round(0.4 * candidate["virality_score"] + 0.6 * review_score)
                        )
                        reviewed_candidate["review_reason"] = str(item.get("reason", "")).strip()
                        reviewed_candidate["review_model"] = result["model"]
                        if index in panel:
                            reviewed_candidate["panel"] = panel[index]
                            hook = " ".join(str(item.get("hook") or "").split())
                            if 3 <= len(hook.split()) <= 16 and hook != candidate["hook"]:
                                reviewed_candidate["draft_hook"] = candidate["hook"]
                                reviewed_candidate["hook"] = hook
                        reviewed.append(reviewed_candidate)
                    except (IndexError, TypeError, ValueError):
                        continue
                if progress_cb:
                    progress_cb(
                        f"Review batch {batch_index + 1}/{len(batches)} completed with {result['model']}.",
                        39.0,
                    )
            except AIEngineError as exc:
                warnings.append(f"Reviewer batch {batch_index + 1} failed: {exc}")

        if not reviewed:
            warnings.insert(0, "Reviewer stage failed; primary model ranking retained.")
            return shortlist, [], " ".join(warnings)

        # Candidates omitted from a partial reviewer response keep their primary-model scores.
        reviewed_indices = {
            (item["start"], item["end"]) for item in reviewed
        }
        reviewed.extend(
            candidate for candidate in shortlist
            if (candidate["start"], candidate["end"]) not in reviewed_indices
        )
        reviewed.sort(key=lambda item: item["virality_score"], reverse=True)
        return reviewed, list(dict.fromkeys(models_used)), (" ".join(warnings) if warnings else None)

    def _semantic_dedupe(
        self,
        candidates: List[Dict[str, Any]],
        sentences: List[Dict[str, Any]],
    ) -> Tuple[List[Dict[str, Any]], Optional[str]]:
        texts = []
        for candidate in candidates:
            context = " ".join(
                item.get("text", "")
                for item in sentences
                if float(item.get("end", 0)) > candidate["start"]
                and float(item.get("start", 0)) < candidate["end"]
            )
            texts.append(f"{candidate['title']}. {candidate['hook']}. {context[:500]}")
        vectors, model = self.embed_texts(texts)
        kept: List[Dict[str, Any]] = []
        kept_vectors: List[List[float]] = []
        for candidate, vector in zip(candidates, vectors):
            if any(self._cosine_similarity(vector, previous) >= 0.91 for previous in kept_vectors):
                continue
            kept.append(candidate)
            kept_vectors.append(vector)
        return kept, model

    @staticmethod
    def _cosine_similarity(left: Sequence[float], right: Sequence[float]) -> float:
        if len(left) != len(right):
            return 0.0
        left_norm = math.sqrt(sum(value * value for value in left))
        right_norm = math.sqrt(sum(value * value for value in right))
        if not left_norm or not right_norm:
            return 0.0
        return sum(a * b for a, b in zip(left, right)) / (left_norm * right_norm)

    @staticmethod
    def hardware_info() -> Dict[str, Any]:
        info: Dict[str, Any] = {
            "cpu_count": os.cpu_count(),
            "ram_total_gb": None,
            "ram_available_gb": None,
            "gpu_name": None,
            "gpu_vram_total_mb": None,
            "gpu_vram_free_mb": None,
        }
        try:
            if os.name == "nt":
                class MemoryStatus(ctypes.Structure):
                    _fields_ = [
                        ("dwLength", ctypes.c_ulong),
                        ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong),
                        ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong),
                        ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong),
                        ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                    ]
                memory = MemoryStatus()
                memory.dwLength = ctypes.sizeof(MemoryStatus)
                if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)):
                    info["ram_total_gb"] = round(memory.ullTotalPhys / (1024 ** 3), 1)
                    info["ram_available_gb"] = round(memory.ullAvailPhys / (1024 ** 3), 1)
            else:
                page_size = os.sysconf("SC_PAGE_SIZE")
                total_pages = os.sysconf("SC_PHYS_PAGES")
                available_pages = os.sysconf("SC_AVPHYS_PAGES")
                info["ram_total_gb"] = round(page_size * total_pages / (1024 ** 3), 1)
                info["ram_available_gb"] = round(page_size * available_pages / (1024 ** 3), 1)
        except (AttributeError, OSError, ValueError):
            logger.debug("System RAM telemetry is unavailable.")

        executable = shutil.which("nvidia-smi")
        if executable:
            try:
                result = subprocess.run(
                    [
                        executable,
                        "--query-gpu=name,memory.total,memory.free",
                        "--format=csv,noheader,nounits",
                    ],
                    capture_output=True,
                    text=True,
                    timeout=3.0,
                    check=True,
                )
                first_line = result.stdout.strip().splitlines()[0]
                name, total, free = [part.strip() for part in first_line.split(",", 2)]
                info.update({
                    "gpu_name": name,
                    "gpu_vram_total_mb": int(total),
                    "gpu_vram_free_mb": int(free),
                })
            except (OSError, subprocess.SubprocessError, IndexError, ValueError) as exc:
                logger.debug("GPU telemetry unavailable: %s", exc)
        return info
