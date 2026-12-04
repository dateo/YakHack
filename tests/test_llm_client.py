"""Unit tests for the OpenAI-compatible LLM client (runner/llm.py)."""
import json

import httpx
import pytest

from runner.llm import LLMClient, LLMError, LLMSettings


def _client(handler, **settings):
    base = {"base_url": "http://llm.test/v1", "model": "mistral", "api_key": None, "timeout": 5}
    base.update(settings)
    return LLMClient(LLMSettings(**base), transport=httpx.MockTransport(handler))


def _reply(content):
    return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": content}}]})


def test_chat_posts_openai_chat_completions_and_returns_text():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        seen["auth"] = request.headers.get("authorization")
        return _reply("Eine Antwort.")

    text = _client(handler).chat([{"role": "user", "content": "Frage?"}], temperature=0.2, max_tokens=50)

    assert text == "Eine Antwort."
    assert seen["url"] == "http://llm.test/v1/chat/completions"
    assert seen["body"] == {
        "model": "mistral",
        "messages": [{"role": "user", "content": "Frage?"}],
        "stream": False,
        "temperature": 0.2,
        "max_tokens": 50,
    }
    assert seen["auth"] is None


def test_api_key_is_sent_as_bearer_token_when_configured():
    seen = {}

    def handler(request):
        seen["auth"] = request.headers.get("authorization")
        return _reply("ok")

    _client(handler, api_key="sk-test").complete("hi")

    assert seen["auth"] == "Bearer sk-test"


def test_model_argument_overrides_configured_model():
    seen = {}

    def handler(request):
        seen["model"] = json.loads(request.content)["model"]
        return _reply("ok")

    _client(handler).complete("hi", model="llama3.1:8b")

    assert seen["model"] == "llama3.1:8b"


def test_error_status_raises_llm_error_with_server_message():
    def handler(request):
        return httpx.Response(404, json={"error": {"message": "model 'mistral' not found"}})

    with pytest.raises(LLMError, match=r"returned 404: model 'mistral' not found"):
        _client(handler).complete("hi")


def test_unreachable_server_raises_llm_error():
    def handler(request):
        raise httpx.ConnectError("connection refused", request=request)

    with pytest.raises(LLMError, match="could not be reached"):
        _client(handler).complete("hi")


def test_timeout_raises_llm_error_naming_the_limit():
    def handler(request):
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(LLMError, match="did not answer within 5 s"):
        _client(handler).complete("hi")


@pytest.mark.parametrize("body", [{"choices": []}, {"choices": [{"message": {"content": "  "}}]}, {}])
def test_reply_without_text_raises_llm_error(body):
    with pytest.raises(LLMError):
        _client(lambda request: httpx.Response(200, json=body)).complete("hi")


def test_list_models_reads_openai_models_endpoint():
    def handler(request):
        assert str(request.url) == "http://llm.test/v1/models"
        return httpx.Response(200, json={"object": "list", "data": [{"id": "mistral:latest"}, {"id": "llama3.1"}]})

    assert _client(handler).list_models() == ["mistral:latest", "llama3.1"]
