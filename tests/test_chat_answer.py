"""Unit tests for YakHack#8 (answer generation) and the /chat flow (YakHack#9)."""
import asyncio

import pytest

from runner.chat_answer import NO_PASSAGES_ANSWER, ChatAnswerError, ChatAnswerer, ChatService
from runner.chat_retrieval import ChatScopeError, resolve_scope
from runner.llm import LLMError


class FakeLLM:
    def __init__(self, reply="Precht hält das für überschätzt [1].", error=None):
        self.reply, self.error, self.calls = reply, error, []

    def chat(self, messages, **kwargs):
        self.calls.append({"messages": messages, **kwargs})
        if self.error:
            raise self.error
        return self.reply


class FakeRetriever:
    def __init__(self, segments):
        self.segments, self.calls = segments, []

    async def retrieve(self, question, scope, *, podcast_name=None, episode_id=None, top_n=5):
        resolve_scope(scope, podcast_name=podcast_name, episode_id=episode_id)
        self.calls.append({"question": question, "scope": scope, "podcast_name": podcast_name,
                           "episode_id": episode_id, "top_n": top_n})
        return self.segments


SEGMENTS = [
    {"segment_id": "s1", "episode_id": "ep-1", "podcast_name": "Lanz & Precht", "episode_title": "Folge 42",
     "speaker": "Precht", "start": 754.4, "end": 782.0, "text": "Ich halte das für überschätzt.", "score": 0.91},
    {"segment_id": "s2", "episode_id": "ep-1", "podcast_name": "Lanz & Precht", "episode_title": "Folge 42",
     "speaker": "Lanz", "start": 790.0, "end": 801.5, "text": "Warum?", "score": 0.72},
]


# --- YakHack#8: answer generation ----------------------------------------


def test_answer_sends_question_with_context_and_returns_reply():
    llm = FakeLLM()

    result = ChatAnswerer(llm).answer("Was hält Precht von KI?", SEGMENTS)

    assert result.answer == "Precht hält das für überschätzt [1]."
    assert [s["segment_id"] for s in result.sources] == ["s1", "s2"]
    prompt = llm.calls[0]["messages"][1]["content"]
    assert "[1] Lanz & Precht · Folge 42 · Precht · 12:34–13:02" in prompt
    assert prompt.endswith("Question: Was hält Precht von KI?")
    assert llm.calls[0]["temperature"] == 0.2


def test_model_failure_is_reported_as_chat_answer_error():
    """AC: handle errors gracefully if the model fails."""
    llm = FakeLLM(error=LLMError("The language model at http://ollama:11434/v1/chat/completions returned 404: model 'mistral' not found"))

    with pytest.raises(ChatAnswerError, match="model 'mistral' not found"):
        ChatAnswerer(llm).answer("Frage?", SEGMENTS)


def test_no_passages_answers_without_calling_the_model():
    llm = FakeLLM()

    result = ChatAnswerer(llm).answer("Frage?", [])

    assert result.answer == NO_PASSAGES_ANSWER
    assert result.sources == []
    assert llm.calls == []


def test_empty_question_is_rejected():
    with pytest.raises(ValueError):
        ChatAnswerer(FakeLLM()).answer("   ", SEGMENTS)


# --- YakHack#9: the /chat flow -------------------------------------------


def test_ask_returns_answer_and_numbered_context_with_speaker_timestamp_text():
    """AC: response {answer, context: [{speaker, timestamp, text}]}."""
    retriever = FakeRetriever(SEGMENTS)
    service = ChatService(retriever=retriever, answerer=ChatAnswerer(FakeLLM()))

    response = asyncio.run(service.ask("Was hält Precht von KI?", "podcast", podcast_name="Lanz & Precht", top_n=4))

    assert response["answer"] == "Precht hält das für überschätzt [1]."
    first = response["context"][0]
    assert {k: first[k] for k in ("number", "speaker", "timestamp", "text")} == {
        "number": 1, "speaker": "Precht", "timestamp": 754.4, "text": "Ich halte das für überschätzt.",
    }
    assert first["episode_id"] == "ep-1" and first["end"] == 782.0
    assert retriever.calls[0] == {"question": "Was hält Precht von KI?", "scope": "podcast",
                                  "podcast_name": "Lanz & Precht", "episode_id": None, "top_n": 4}


def test_ask_propagates_scope_errors_before_calling_the_model():
    llm = FakeLLM()
    service = ChatService(retriever=FakeRetriever(SEGMENTS), answerer=ChatAnswerer(llm))

    with pytest.raises(ChatScopeError, match="episode scope requires episode_id"):
        asyncio.run(service.ask("Frage?", "episode", podcast_name="Lanz & Precht"))
    assert llm.calls == []


def test_ask_rejects_empty_question_before_retrieval():
    retriever = FakeRetriever(SEGMENTS)
    service = ChatService(retriever=retriever, answerer=ChatAnswerer(FakeLLM()))

    with pytest.raises(ValueError):
        asyncio.run(service.ask("", "global"))
    assert retriever.calls == []
