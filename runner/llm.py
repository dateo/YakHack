"""
Client for any server that speaks the OpenAI Chat Completions protocol.

YakHack does not depend on one LLM vendor. Ollama serves this protocol at
<host>:11434/v1, and so do vLLM, llama.cpp's server, LM Studio and hosted
providers. Which one is used is configuration only:

    LLM_BASE_URL   default: <OLLAMA_ENDPOINT>/v1
    LLM_MODEL      default: mistral
    LLM_API_KEY    optional; local servers ignore it
    LLM_TIMEOUT    seconds, default 120

Only the two endpoints every compatible server implements are used:
POST /chat/completions and GET /models. Server-specific management, such as
pulling Ollama models, stays in setup_ollama.py.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

import httpx

from config import LLM_API_KEY, LLM_BASE_URL, LLM_MODEL, LLM_TIMEOUT

Message = Dict[str, str]


class LLMError(RuntimeError):
    """The language model server could not produce an answer."""


@dataclass(frozen=True)
class LLMSettings:
    base_url: str = LLM_BASE_URL
    model: str = LLM_MODEL
    api_key: Optional[str] = LLM_API_KEY
    timeout: float = LLM_TIMEOUT


class LLMClient:
    def __init__(
        self,
        settings: Optional[LLMSettings] = None,
        transport: Optional[httpx.BaseTransport] = None,
    ) -> None:
        self.settings = settings or LLMSettings()
        headers = {"Content-Type": "application/json"}
        if self.settings.api_key:
            headers["Authorization"] = f"Bearer {self.settings.api_key}"
        self._http = httpx.Client(
            base_url=self.settings.base_url.rstrip("/"),
            headers=headers,
            timeout=self.settings.timeout,
            transport=transport,
        )

    def chat(
        self,
        messages: Sequence[Message],
        *,
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
    ) -> str:
        """
        Send a conversation and return the assistant's reply text.

        Raises:
            LLMError: unreachable server, an error status, or a reply
                without content. The message says which, in plain words.
        """
        payload: Dict[str, Any] = {
            "model": model or self.settings.model,
            "messages": list(messages),
            "stream": False,
        }
        if temperature is not None:
            payload["temperature"] = temperature
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens

        data = self._request("POST", "/chat/completions", json=payload)
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError(
                f"The language model at {self.settings.base_url} returned a reply without text."
            ) from exc
        if not isinstance(content, str) or not content.strip():
            raise LLMError(
                f"The language model at {self.settings.base_url} returned an empty reply."
            )
        return content

    def complete(self, prompt: str, *, model: Optional[str] = None, **kwargs: Any) -> str:
        """Single-prompt convenience over chat()."""
        return self.chat([{"role": "user", "content": prompt}], model=model, **kwargs)

    def list_models(self) -> List[str]:
        """Model ids the server offers."""
        data = self._request("GET", "/models")
        return [item.get("id", "") for item in data.get("data", []) if isinstance(item, dict)]

    def _request(self, method: str, path: str, **kwargs: Any) -> Dict[str, Any]:
        url = f"{self.settings.base_url.rstrip('/')}{path}"
        try:
            response = self._http.request(method, path, **kwargs)
        except httpx.TimeoutException as exc:
            raise LLMError(
                f"The language model at {url} did not answer within {self.settings.timeout:g} s."
            ) from exc
        except httpx.HTTPError as exc:
            raise LLMError(f"The language model at {url} could not be reached: {exc}") from exc

        if response.status_code >= 400:
            detail = _error_detail(response)
            raise LLMError(
                f"The language model at {url} returned {response.status_code}"
                + (f": {detail}" if detail else ".")
            )
        try:
            return response.json()
        except ValueError as exc:
            raise LLMError(f"The language model at {url} returned a reply that is not JSON.") from exc


def _error_detail(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return response.text[:200].strip()
    error = body.get("error") if isinstance(body, dict) else None
    if isinstance(error, dict):
        return str(error.get("message", ""))[:200]
    if isinstance(error, str):
        return error[:200]
    return ""


_default_client: Optional[LLMClient] = None


def get_llm_client() -> LLMClient:
    """Process-wide client built from configuration."""
    global _default_client
    if _default_client is None:
        _default_client = LLMClient()
    return _default_client


def check_llm_connection() -> tuple[bool, str]:
    try:
        models = get_llm_client().list_models()
        return True, f"Language model server reachable ({len(models)} models available)"
    except LLMError as exc:
        return False, str(exc)


__all__ = ["LLMClient", "LLMError", "LLMSettings", "get_llm_client", "check_llm_connection"]
