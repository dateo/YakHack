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
import json
import os
import re
from typing import Any, AsyncIterator, Dict, List, Optional, Sequence

import httpx

from config import LLM_API_KEY, LLM_BASE_URL, LLM_MODEL, LLM_TIMEOUT

Message = Dict[str, str]


THINK_BLOCK = re.compile(r"^\s*<think>.*?(</think>\s*|$)", re.DOTALL)


def strip_thinking(text: str) -> str:
    """
    Drop a leading <think>...</think> block. Reasoning models (Qwen3, DeepSeek-R1)
    may put their thoughts into the reply text, depending on the server; they
    don't belong in summaries or answers.
    """
    return THINK_BLOCK.sub("", text, count=1)


class _ThinkFilter:
    """The same for a stream: holds pieces back while a leading <think> block is open."""

    def __init__(self) -> None:
        self.buffer = ""
        self.decided = False

    def feed(self, piece: str) -> str:
        if self.decided:
            return piece
        self.buffer += piece
        stripped = self.buffer.lstrip()
        if not stripped:
            return ""
        if not stripped.startswith("<think>"):
            if "<think>".startswith(stripped):
                return ""  # could still become "<think>"
            self.decided = True
            out, self.buffer = self.buffer, ""
            return out
        end = stripped.find("</think>")
        if end < 0:
            return ""
        self.decided = True
        out = stripped[end + len("</think>"):].lstrip()
        self.buffer = ""
        return out

    def flush(self) -> str:
        """Text held back when the stream ended (an unfinished block is dropped)."""
        if self.decided or self.buffer.lstrip().startswith("<think>"):
            return ""
        return self.buffer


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
        async_transport: Optional[httpx.AsyncBaseTransport] = None,
    ) -> None:
        self.settings = settings or LLMSettings()
        self._async_transport = async_transport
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
        if isinstance(content, str):
            content = strip_thinking(content)
        if not isinstance(content, str) or not content.strip():
            raise LLMError(
                f"The language model at {self.settings.base_url} returned an empty reply."
            )
        return content

    async def chat_stream(
        self,
        messages: Sequence[Message],
        *,
        model: Optional[str] = None,
        temperature: Optional[float] = None,
    ) -> AsyncIterator[str]:
        """
        Stream the assistant's reply as text pieces (OpenAI "stream": true, SSE).

        Raises:
            LLMError: unreachable server, an error status, or a broken stream.
        """
        payload: Dict[str, Any] = {"model": model or self.settings.model, "messages": list(messages), "stream": True}
        if temperature is not None:
            payload["temperature"] = temperature
        url = f"{self.settings.base_url.rstrip('/')}/chat/completions"
        thinking = _ThinkFilter()
        headers = {"Content-Type": "application/json", "Accept": "text/event-stream"}
        if self.settings.api_key:
            headers["Authorization"] = f"Bearer {self.settings.api_key}"
        try:
            async with httpx.AsyncClient(timeout=self.settings.timeout, transport=self._async_transport) as http:
                async with http.stream("POST", url, json=payload, headers=headers) as response:
                    if response.status_code >= 400:
                        body = await response.aread()
                        detail = _error_detail(httpx.Response(response.status_code, content=body))
                        raise LLMError(f"The language model at {url} returned {response.status_code}" + (f": {detail}" if detail else "."))
                    async for line in response.aiter_lines():
                        line = line.strip()
                        if not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if data == "[DONE]":
                            break
                        try:
                            chunk = json.loads(data)
                        except ValueError as exc:
                            raise LLMError(f"The language model at {url} sent a stream that is not JSON.") from exc
                        if isinstance(chunk, dict) and chunk.get("error"):
                            raise LLMError(f"The language model at {url} reported: {_error_detail(httpx.Response(500, json=chunk)) or chunk['error']}")
                        for choice in chunk.get("choices") or []:
                            piece = thinking.feed((choice.get("delta") or {}).get("content") or "")
                            if piece:
                                yield piece
                    rest = thinking.flush()
                    if rest:
                        yield rest
        except httpx.TimeoutException as exc:
            raise LLMError(f"The language model at {url} did not answer within {self.settings.timeout:g} s.") from exc
        except httpx.HTTPError as exc:
            raise LLMError(f"The language model at {url} could not be reached: {exc}") from exc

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


_judge_client: Optional["LLMClient"] = None


def judge_base_url() -> str:
    """Where the support check (#51) runs: SUPPORT_CHECK_URL, else the configured language model server."""
    return (os.getenv("SUPPORT_CHECK_URL") or "").strip() or LLM_BASE_URL


def get_judge_client() -> "LLMClient":
    """
    The client for the support check. Usually the summary's server; SUPPORT_CHECK_URL
    names another, e.g. Ollama with a larger judge while summaries run on the NPU.
    """
    global _judge_client
    url = judge_base_url()
    if url == LLM_BASE_URL:
        return get_llm_client()
    if _judge_client is None or _judge_client.settings.base_url != url:
        # the summary server's API key is not sent to another server
        _judge_client = LLMClient(LLMSettings(base_url=url, api_key=os.getenv("SUPPORT_CHECK_API_KEY") or None))
    return _judge_client


def check_llm_connection() -> tuple[bool, str]:
    try:
        models = get_llm_client().list_models()
        return True, f"Language model server reachable ({len(models)} models available)"
    except LLMError as exc:
        return False, str(exc)


__all__ = ["LLMClient", "LLMError", "LLMSettings", "get_llm_client", "get_judge_client", "judge_base_url",
           "check_llm_connection"]
