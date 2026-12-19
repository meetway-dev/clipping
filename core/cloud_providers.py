"""
Extensible Cloud / Free-Plan AI Provider Registry for ClipForge.

Designed so Google Gemini (Free Plan) works out-of-the-box via REST API,
and additional free-tier API providers (e.g. Groq, OpenRouter, Mistral,
HuggingFace) can be registered cleanly in the future using the same interface.
"""

from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

import requests

logger = logging.getLogger("ClipForge.CloudProviders")


class CloudProviderError(RuntimeError):
    """Raised when a cloud AI provider request or configuration fails."""

    def __init__(
        self,
        message: str,
        *,
        provider: str = "",
        status_code: Optional[int] = None,
        quota_exhausted: bool = False,
        auth_error: bool = False,
        transient: bool = False,
    ):
        super().__init__(message)
        self.provider = provider
        self.status_code = status_code
        self.quota_exhausted = quota_exhausted
        self.auth_error = auth_error
        self.transient = transient


@dataclass(frozen=True)
class ProviderSpec:
    """Metadata describing a supported or future-ready cloud AI provider."""

    provider_id: str
    display_name: str
    description: str
    default_model: str
    recommended_models: List[str] = field(default_factory=list)
    key_placeholder: str = "Paste API key..."
    docs_url: str = ""
    implemented: bool = True
    free_tier_notes: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "display_name": self.display_name,
            "description": self.description,
            "default_model": self.default_model,
            "recommended_models": list(self.recommended_models),
            "key_placeholder": self.key_placeholder,
            "docs_url": self.docs_url,
            "implemented": self.implemented,
            "free_tier_notes": self.free_tier_notes,
        }


class BaseCloudProvider:
    """Common interface every cloud AI provider must implement."""

    spec: ProviderSpec

    def __init__(self, session: Optional[requests.Session] = None):
        self.session = session or requests.Session()

    def health_check(
        self,
        api_key: str,
        model: Optional[str] = None,
        timeout: float = 10.0,
    ) -> Dict[str, Any]:
        raise NotImplementedError

    def chat(
        self,
        api_key: str,
        messages: Sequence[Dict[str, str]],
        system_prompt: str = "",
        model: Optional[str] = None,
        timeout: float = 90.0,
        json_mode: bool = False,
    ) -> Dict[str, Any]:
        raise NotImplementedError

    def generate_text(
        self,
        api_key: str,
        prompt: str,
        system_prompt: str = "",
        model: Optional[str] = None,
        timeout: float = 90.0,
        json_mode: bool = False,
    ) -> Dict[str, Any]:
        return self.chat(
            api_key=api_key,
            messages=[{"role": "user", "content": prompt}],
            system_prompt=system_prompt,
            model=model,
            timeout=timeout,
            json_mode=json_mode,
        )


class GeminiProvider(BaseCloudProvider):
    """Google Gemini API client using the Generative Language REST v1beta API."""

    BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
    UPLOAD_URL = "https://generativelanguage.googleapis.com/upload/v1beta/files"

    spec = ProviderSpec(
        provider_id="gemini",
        display_name="Google Gemini (Free Plan)",
        description="High-context reasoning for YouTube viral clip research, hooks, and AI chat.",
        default_model="gemini-3.5-flash-lite",
        recommended_models=[
            "gemini-3.5-flash-lite",
            "gemini-4-hydrogen",
            "gemini-4-carbon",
            "gemini-3.8-live",
        ],
        key_placeholder="AIzaSy...",
        docs_url="https://aistudio.google.com/apikey",
        implemented=True,
        free_tier_notes="Free tier via Google AI Studio. Automatically falls back to offline Ollama if quota is hit or offline.",
    )

    @staticmethod
    def _clean_model_name(model: Optional[str]) -> str:
        chosen = (model or GeminiProvider.spec.default_model).strip()
        if chosen.startswith("models/"):
            chosen = chosen[len("models/"):]
        return chosen or GeminiProvider.spec.default_model

    @staticmethod
    def _classify_http_error(status_code: int, body_text: str) -> CloudProviderError:
        detail = body_text.strip()
        try:
            parsed = requests.models.complexjson.loads(body_text) if body_text else {}
            if isinstance(parsed, dict) and isinstance(parsed.get("error"), dict):
                detail = parsed["error"].get("message") or detail
        except Exception:
            pass
        detail = detail[:300] or f"HTTP {status_code}"
        quota_exhausted = status_code == 429 or "quota" in detail.lower() or "rate limit" in detail.lower()
        auth_error = status_code in {401, 403} or "api key" in detail.lower() or "permission" in detail.lower()
        transient = status_code >= 500 or status_code == 429
        return CloudProviderError(
            f"Gemini API error ({status_code}): {detail}",
            provider="gemini",
            status_code=status_code,
            quota_exhausted=quota_exhausted,
            auth_error=auth_error,
            transient=transient,
        )

    def list_models(self, api_key: str, timeout: float = 10.0) -> List[str]:
        """Discover generateContent-capable Gemini models available for this API key."""
        key = (api_key or "").strip()
        if not key:
            return list(self.spec.recommended_models)
        try:
            resp = self.session.get(
                f"{self.BASE_URL}/models",
                params={"key": key, "pageSize": 100},
                timeout=timeout,
            )
            if resp.status_code != 200:
                return []
            data = resp.json()
            names: List[str] = []
            for entry in data.get("models", []) if isinstance(data, dict) else []:
                if not isinstance(entry, dict):
                    continue
                methods = entry.get("supportedGenerationMethods") or []
                if "generateContent" not in methods:
                    continue
                name = self._clean_model_name(entry.get("name"))
                if name and name not in names:
                    names.append(name)
            return names
        except Exception:
            return []

    def health_check(
        self,
        api_key: str,
        model: Optional[str] = None,
        timeout: float = 10.0,
    ) -> Dict[str, Any]:
        key = (api_key or "").strip()
        if not key:
            return {
                "ok": False,
                "provider": self.spec.provider_id,
                "model": self._clean_model_name(model),
                "error": "No Gemini API key configured.",
                "quota_exhausted": False,
                "auth_error": True,
            }

        target_model = self._clean_model_name(model)
        started = time.monotonic()
        try:
            # Lightweight generateContent ping verifies both key validity and free-tier quota.
            url = f"{self.BASE_URL}/models/{target_model}:generateContent"
            resp = self.session.post(
                url,
                params={"key": key},
                json={
                    "contents": [{"role": "user", "parts": [{"text": "Reply with OK"}]}],
                    "generationConfig": {"maxOutputTokens": 8, "temperature": 0.0},
                },
                timeout=timeout,
            )
            latency_ms = round((time.monotonic() - started) * 1000, 1)
            if resp.status_code != 200:
                err = self._classify_http_error(resp.status_code, resp.text)
                if resp.status_code == 404:
                    available = self.list_models(key, timeout=timeout)
                    preferred = [
                        m for m in available
                        if "flash" in m.lower() and "tts" not in m.lower() and "image" not in m.lower()
                    ] or [
                        m for m in available
                        if "tts" not in m.lower() and "image" not in m.lower()
                    ]
                    for alt_model in preferred[:3]:
                        if alt_model == target_model:
                            continue
                        alt_resp = self.session.post(
                            f"{self.BASE_URL}/models/{alt_model}:generateContent",
                            params={"key": key},
                            json={
                                "contents": [{"role": "user", "parts": [{"text": "Reply with OK"}]}],
                                "generationConfig": {"maxOutputTokens": 8, "temperature": 0.0},
                            },
                            timeout=timeout,
                        )
                        if alt_resp.status_code == 200:
                            alt_data = alt_resp.json()
                            if isinstance(alt_data, dict) and alt_data.get("candidates"):
                                return {
                                    "ok": True,
                                    "provider": self.spec.provider_id,
                                    "model": alt_model,
                                    "latency_ms": round((time.monotonic() - started) * 1000, 1),
                                    "error": None,
                                    "quota_exhausted": False,
                                    "auth_error": False,
                                    "available_models": available,
                                    "auto_selected_model": alt_model,
                                }
                else:
                    available = []
                return {
                    "ok": False,
                    "provider": self.spec.provider_id,
                    "model": target_model,
                    "latency_ms": latency_ms,
                    "error": str(err),
                    "quota_exhausted": err.quota_exhausted,
                    "auth_error": err.auth_error,
                    "available_models": available,
                }
            data = resp.json()
            candidates = data.get("candidates") if isinstance(data, dict) else None
            if not candidates:
                return {
                    "ok": False,
                    "provider": self.spec.provider_id,
                    "model": target_model,
                    "latency_ms": latency_ms,
                    "error": "Gemini API returned no candidates during health check.",
                    "quota_exhausted": False,
                    "auth_error": False,
                }
            return {
                "ok": True,
                "provider": self.spec.provider_id,
                "model": target_model,
                "latency_ms": latency_ms,
                "error": None,
                "quota_exhausted": False,
                "auth_error": False,
            }
        except requests.RequestException as exc:
            return {
                "ok": False,
                "provider": self.spec.provider_id,
                "model": target_model,
                "latency_ms": round((time.monotonic() - started) * 1000, 1),
                "error": f"Network error reaching Gemini API: {exc}",
                "quota_exhausted": False,
                "auth_error": False,
            }
        except ValueError as exc:
            return {
                "ok": False,
                "provider": self.spec.provider_id,
                "model": target_model,
                "error": f"Invalid JSON from Gemini API: {exc}",
                "quota_exhausted": False,
                "auth_error": False,
            }

    def chat(
        self,
        api_key: str,
        messages: Sequence[Dict[str, str]],
        system_prompt: str = "",
        model: Optional[str] = None,
        timeout: float = 90.0,
        json_mode: bool = False,
    ) -> Dict[str, Any]:
        key = (api_key or "").strip()
        if not key:
            raise CloudProviderError("Gemini API key is missing.", provider="gemini", auth_error=True)

        target_model = self._clean_model_name(model)
        contents: List[Dict[str, Any]] = []
        for msg in messages:
            if not isinstance(msg, dict):
                continue
            text = str(msg.get("content", "")).strip()
            if not text:
                continue
            role = "model" if str(msg.get("role", "user")).lower() in {"assistant", "model"} else "user"
            contents.append({"role": role, "parts": [{"text": text}]})

        if not contents:
            raise CloudProviderError("Cannot send an empty message list to Gemini.", provider="gemini")

        payload: Dict[str, Any] = {
            "contents": contents,
            "generationConfig": {
                "temperature": 0.2 if json_mode else 0.7,
            },
        }
        if system_prompt and system_prompt.strip():
            payload["systemInstruction"] = {"parts": [{"text": system_prompt.strip()}]}
        if json_mode:
            payload["generationConfig"]["responseMimeType"] = "application/json"

        url = f"{self.BASE_URL}/models/{target_model}:generateContent"
        try:
            resp = self.session.post(
                url,
                params={"key": key},
                json=payload,
                timeout=timeout,
            )
        except requests.RequestException as exc:
            raise CloudProviderError(
                f"Gemini network request failed: {exc}",
                provider="gemini",
                transient=True,
            ) from exc

        return self._reply(resp, target_model)

    def _reply(self, resp: Any, target_model: str) -> Dict[str, Any]:
        if resp.status_code != 200:
            raise self._classify_http_error(resp.status_code, resp.text)

        try:
            body = resp.json()
        except ValueError as exc:
            raise CloudProviderError(f"Gemini returned invalid JSON: {exc}", provider="gemini") from exc

        candidates = body.get("candidates") or []
        if not candidates or not isinstance(candidates, list):
            prompt_fb = body.get("promptFeedback", {})
            block_reason = prompt_fb.get("blockReason") if isinstance(prompt_fb, dict) else None
            raise CloudProviderError(
                f"Gemini returned no candidates{f' ({block_reason})' if block_reason else ''}.",
                provider="gemini",
            )

        parts = ((candidates[0].get("content") or {}).get("parts")) or []
        text_chunks = [str(p.get("text", "")) for p in parts if isinstance(p, dict) and p.get("text")]
        reply_text = "\n".join(text_chunks).strip()
        if not reply_text:
            raise CloudProviderError("Gemini returned an empty response.", provider="gemini")

        usage = body.get("usageMetadata") or {}
        return {
            "text": reply_text,
            "model": target_model,
            "provider": self.spec.provider_id,
            "metrics": {
                "prompt_tokens": usage.get("promptTokenCount"),
                "response_tokens": usage.get("candidatesTokenCount"),
                "total_tokens": usage.get("totalTokenCount"),
            },
        }


    def analyze_video(
        self,
        api_key: str,
        video_path: str,
        prompt: str,
        model: Optional[str] = None,
        timeout: float = 600.0,
    ) -> Dict[str, Any]:
        key = (api_key or "").strip()
        if not key:
            raise CloudProviderError("Gemini API key is missing.", provider="gemini", auth_error=True)
        target_model = self._clean_model_name(model)
        name = None
        try:
            uploaded = self._upload_video(key, video_path, timeout)
            name = uploaded.get("name")
            uploaded = self._wait_until_active(key, uploaded, timeout)
            payload = {
                "contents": [{
                    "role": "user",
                    "parts": [
                        {"file_data": {"mime_type": "video/mp4", "file_uri": uploaded["uri"]}},
                        {"text": prompt},
                    ],
                }],
                "generationConfig": {
                    "temperature": 0.2,
                    "responseMimeType": "application/json",
                    "mediaResolution": "MEDIA_RESOLUTION_LOW",
                },
            }
            resp = self.session.post(
                f"{self.BASE_URL}/models/{target_model}:generateContent",
                params={"key": key},
                json=payload,
                timeout=timeout,
            )
            return self._reply(resp, target_model)
        except requests.RequestException as exc:
            raise CloudProviderError(f"Gemini video request failed: {exc}", provider="gemini", transient=True) from exc
        finally:
            if name:
                try:
                    self.session.delete(f"{self.BASE_URL}/{name}", params={"key": key}, timeout=30)
                except requests.RequestException:
                    pass

    def _upload_video(self, key: str, video_path: str, timeout: float) -> Dict[str, Any]:
        size = os.path.getsize(video_path)
        start = self.session.post(
            self.UPLOAD_URL,
            params={"key": key},
            headers={
                "X-Goog-Upload-Protocol": "resumable",
                "X-Goog-Upload-Command": "start",
                "X-Goog-Upload-Header-Content-Length": str(size),
                "X-Goog-Upload-Header-Content-Type": "video/mp4",
            },
            json={"file": {"display_name": "hookline-vision-proxy"}},
            timeout=60,
        )
        if start.status_code != 200:
            raise self._classify_http_error(start.status_code, start.text)
        upload_url = start.headers.get("x-goog-upload-url") or start.headers.get("X-Goog-Upload-URL")
        if not upload_url:
            raise CloudProviderError("Gemini did not return an upload URL.", provider="gemini")
        with open(video_path, "rb") as handle:
            done = self.session.post(
                upload_url,
                headers={
                    "Content-Length": str(size),
                    "X-Goog-Upload-Offset": "0",
                    "X-Goog-Upload-Command": "upload, finalize",
                },
                data=handle,
                timeout=timeout,
            )
        if done.status_code != 200:
            raise self._classify_http_error(done.status_code, done.text)
        info = (done.json() or {}).get("file") or {}
        if not info.get("name") or not info.get("uri"):
            raise CloudProviderError("Gemini upload returned no file reference.", provider="gemini")
        return info

    def _wait_until_active(self, key: str, info: Dict[str, Any], timeout: float) -> Dict[str, Any]:
        deadline = time.monotonic() + timeout
        while info.get("state") != "ACTIVE":
            if info.get("state") == "FAILED":
                raise CloudProviderError("Gemini could not process the uploaded video.", provider="gemini")
            if time.monotonic() > deadline:
                raise CloudProviderError("Gemini took too long to process the video.", provider="gemini", transient=True)
            time.sleep(3)
            resp = self.session.get(f"{self.BASE_URL}/{info['name']}", params={"key": key}, timeout=30)
            if resp.status_code != 200:
                raise self._classify_http_error(resp.status_code, resp.text)
            info = resp.json() or {}
        return info


class OpenAICompatibleFreeProvider(BaseCloudProvider):
    """
    Reusable template for future OpenAI-compatible free-tier providers
    (Groq, OpenRouter, Mistral, Together, etc.).
    """

    def __init__(
        self,
        spec: ProviderSpec,
        base_url: str,
        session: Optional[requests.Session] = None,
        model_suffix: str = "",
    ):
        super().__init__(session=session)
        self.spec = spec
        self.base_url = base_url.rstrip("/")
        self.model_suffix = model_suffix

    def list_models(self, api_key: str, timeout: float = 10.0) -> List[str]:
        """List chat models from the provider's OpenAI-compatible /models endpoint."""
        key = (api_key or "").strip()
        headers = {"Authorization": f"Bearer {key}"} if key else {}
        try:
            resp = self.session.get(f"{self.base_url}/models", headers=headers, timeout=timeout)
            if resp.status_code != 200:
                return []
            data = resp.json()
        except (requests.RequestException, ValueError):
            return []
        entries = data.get("data", []) if isinstance(data, dict) else []
        names: List[str] = []
        for entry in entries:
            mid = str(entry.get("id", "")).strip() if isinstance(entry, dict) else ""
            if not mid or mid in names:
                continue
            if self.model_suffix and not mid.endswith(self.model_suffix):
                continue
            if any(tag in mid.lower() for tag in ("whisper", "tts", "embed", "guard", "moderation")):
                continue
            names.append(mid)
        return sorted(names)

    def health_check(
        self,
        api_key: str,
        model: Optional[str] = None,
        timeout: float = 10.0,
    ) -> Dict[str, Any]:
        key = (api_key or "").strip()
        target_model = (model or self.spec.default_model).strip()
        if not key:
            return {
                "ok": False,
                "provider": self.spec.provider_id,
                "model": target_model,
                "error": f"No {self.spec.display_name} API key configured.",
                "quota_exhausted": False,
                "auth_error": True,
            }
        started = time.monotonic()

        def ping(model_id: str) -> requests.Response:
            return self.session.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json={
                    "model": model_id,
                    "messages": [{"role": "user", "content": "Reply with OK"}],
                    "max_tokens": 8,
                    "temperature": 0.0,
                },
                timeout=timeout,
            )

        try:
            resp = ping(target_model)
            latency_ms = round((time.monotonic() - started) * 1000, 1)
            if resp.status_code in {400, 404}:
                available = self.list_models(key, timeout=timeout)
                for alt_model in [m for m in available if m != target_model][:3]:
                    if ping(alt_model).status_code == 200:
                        return {
                            "ok": True,
                            "provider": self.spec.provider_id,
                            "model": alt_model,
                            "latency_ms": round((time.monotonic() - started) * 1000, 1),
                            "error": None,
                            "quota_exhausted": False,
                            "auth_error": False,
                            "available_models": available,
                            "auto_selected_model": alt_model,
                        }
            if resp.status_code != 200:
                return {
                    "ok": False,
                    "provider": self.spec.provider_id,
                    "model": target_model,
                    "latency_ms": latency_ms,
                    "error": f"{self.spec.display_name} error ({resp.status_code}): {resp.text[:200]}",
                    "quota_exhausted": resp.status_code == 429,
                    "auth_error": resp.status_code in {401, 403},
                }
            return {
                "ok": True,
                "provider": self.spec.provider_id,
                "model": target_model,
                "latency_ms": latency_ms,
                "error": None,
                "quota_exhausted": False,
                "auth_error": False,
            }
        except requests.RequestException as exc:
            return {
                "ok": False,
                "provider": self.spec.provider_id,
                "model": target_model,
                "latency_ms": round((time.monotonic() - started) * 1000, 1),
                "error": f"Network error reaching {self.spec.display_name}: {exc}",
                "quota_exhausted": False,
                "auth_error": False,
            }

    def chat(
        self,
        api_key: str,
        messages: Sequence[Dict[str, str]],
        system_prompt: str = "",
        model: Optional[str] = None,
        timeout: float = 90.0,
        json_mode: bool = False,
    ) -> Dict[str, Any]:
        key = (api_key or "").strip()
        if not key:
            raise CloudProviderError(
                f"{self.spec.display_name} API key is missing.",
                provider=self.spec.provider_id,
                auth_error=True,
            )
        target_model = (model or self.spec.default_model).strip()
        payload_messages: List[Dict[str, str]] = []
        if system_prompt and system_prompt.strip():
            payload_messages.append({"role": "system", "content": system_prompt.strip()})
        for msg in messages:
            if isinstance(msg, dict) and str(msg.get("content", "")).strip():
                role = "assistant" if str(msg.get("role", "user")).lower() in {"assistant", "model"} else "user"
                payload_messages.append({"role": role, "content": str(msg["content"]).strip()})
        payload: Dict[str, Any] = {
            "model": target_model,
            "messages": payload_messages,
            "temperature": 0.2 if json_mode else 0.7,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        try:
            resp = self.session.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json=payload,
                timeout=timeout,
            )
        except requests.RequestException as exc:
            raise CloudProviderError(
                f"{self.spec.display_name} network request failed: {exc}",
                provider=self.spec.provider_id,
                transient=True,
            ) from exc

        if resp.status_code != 200:
            raise CloudProviderError(
                f"{self.spec.display_name} error ({resp.status_code}): {resp.text[:250]}",
                provider=self.spec.provider_id,
                status_code=resp.status_code,
                quota_exhausted=resp.status_code == 429,
                auth_error=resp.status_code in {401, 403},
                transient=resp.status_code >= 500 or resp.status_code == 429,
            )
        body = resp.json()
        choices = body.get("choices") or []
        content = (((choices[0].get("message") or {}).get("content")) if choices else "") or ""
        if not str(content).strip():
            raise CloudProviderError(f"{self.spec.display_name} returned an empty response.", provider=self.spec.provider_id)
        usage = body.get("usage") or {}
        return {
            "text": str(content).strip(),
            "model": target_model,
            "provider": self.spec.provider_id,
            "metrics": {
                "prompt_tokens": usage.get("prompt_tokens"),
                "response_tokens": usage.get("completion_tokens"),
                "total_tokens": usage.get("total_tokens"),
            },
        }


class CloudProviderRegistry:
    """
    Central registry of cloud free-tier AI providers.
    New providers can be added with `register_provider(...)` without changing engine logic.
    """

    def __init__(self, session: Optional[requests.Session] = None):
        self.session = session or requests.Session()
        self._providers: Dict[str, BaseCloudProvider] = {}
        self._register_defaults()

    def _register_defaults(self) -> None:
        self.register_provider(GeminiProvider(session=self.session))
        # Future-ready free-tier OpenAI-compatible providers (disabled until user adds a key)
        self.register_provider(
            OpenAICompatibleFreeProvider(
                spec=ProviderSpec(
                    provider_id="groq",
                    display_name="Groq (Free Tier)",
                    description="Ultra-fast Llama/Mixtral inference via Groq free tier.",
                    default_model="llama-3.3-70b-versatile",
                    recommended_models=["llama-3.3-70b-versatile", "llama-3.1-8b-instant"],
                    key_placeholder="gsk_...",
                    docs_url="https://console.groq.com/keys",
                    implemented=True,
                    free_tier_notes="Free key, very fast. Generous daily limits.",
                ),
                base_url="https://api.groq.com/openai/v1",
                session=self.session,
            )
        )
        self.register_provider(
            OpenAICompatibleFreeProvider(
                spec=ProviderSpec(
                    provider_id="cerebras",
                    display_name="Cerebras (Free Tier)",
                    description="Very fast Llama and Qwen inference on a free daily quota.",
                    default_model="llama-3.3-70b",
                    recommended_models=["llama-3.3-70b", "qwen-3-32b", "llama3.1-8b"],
                    key_placeholder="csk-...",
                    docs_url="https://cloud.cerebras.ai/",
                    implemented=True,
                    free_tier_notes="Free key, very fast. Daily token limit.",
                ),
                base_url="https://api.cerebras.ai/v1",
                session=self.session,
            )
        )
        self.register_provider(
            OpenAICompatibleFreeProvider(
                spec=ProviderSpec(
                    provider_id="mistral",
                    display_name="Mistral (Free Tier)",
                    description="Mistral models on the free experiment plan.",
                    default_model="mistral-small-latest",
                    recommended_models=["mistral-small-latest", "open-mistral-nemo", "mistral-large-latest"],
                    key_placeholder="Paste Mistral API key...",
                    docs_url="https://console.mistral.ai/api-keys",
                    implemented=True,
                    free_tier_notes="Free experiment plan. Lower rate limits.",
                ),
                base_url="https://api.mistral.ai/v1",
                session=self.session,
            )
        )
        self.register_provider(
            OpenAICompatibleFreeProvider(
                spec=ProviderSpec(
                    provider_id="openrouter",
                    display_name="OpenRouter (Free Models)",
                    description="Access `:free` community models through one unified API key.",
                    default_model="google/gemma-4-31b-it:free",
                    recommended_models=[
                        "google/gemma-4-31b-it:free",
                        "google/gemma-4-26b-a4b-it:free",
                    ],
                    key_placeholder="sk-or-v1-...",
                    docs_url="https://openrouter.ai/keys",
                    implemented=True,
                    free_tier_notes="One key, dozens of free models. Only `:free` models are listed.",
                ),
                base_url="https://openrouter.ai/api/v1",
                session=self.session,
                model_suffix=":free",
            )
        )

    def register_provider(self, provider: BaseCloudProvider) -> None:
        self._providers[provider.spec.provider_id] = provider

    def get(self, provider_id: str) -> Optional[BaseCloudProvider]:
        return self._providers.get(provider_id)

    def list_specs(self) -> List[Dict[str, Any]]:
        return [provider.spec.to_dict() for provider in self._providers.values()]

def mask_api_key(api_key: str) -> str:
    """Return a safe masked representation of an API key for UI display."""
    key = (api_key or "").strip()
    if not key:
        return ""
    if len(key) <= 8:
        return "*" * len(key)
    return f"{key[:4]}...{key[-4:]}"
