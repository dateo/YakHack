"""
Tests for the /chat scope contract: explicit scope + podcast_name / episode_id.
"""
import asyncio

import pytest

from runner.chat_retrieval import (
    SCOPE_EPISODE,
    SCOPE_GLOBAL,
    SCOPE_PODCAST,
    ChatRetriever,
    ChatScopeError,
    RetrievalFilters,
    resolve_scope,
)


# --- scope validation ------------------------------------------------------


def test_global_scope_applies_no_filters():
    assert resolve_scope(SCOPE_GLOBAL) == RetrievalFilters()


def test_global_scope_ignores_supplied_identifiers():
    """Global means all podcasts; stray fields must not narrow it silently."""
    filters = resolve_scope(SCOPE_GLOBAL, podcast_name="Show", episode_id="abc")

    assert filters == RetrievalFilters()


def test_podcast_scope_filters_by_podcast_name():
    filters = resolve_scope(SCOPE_PODCAST, podcast_name="BRANDT & WEBER")

    assert filters == RetrievalFilters(podcast_name="BRANDT & WEBER")


def test_podcast_scope_requires_podcast_name():
    """
    The whole point of an explicit scope: a client that omits podcast_name
    gets an error rather than an accidental search across every podcast.
    """
    with pytest.raises(ChatScopeError, match="podcast scope requires podcast_name"):
        resolve_scope(SCOPE_PODCAST)


def test_episode_scope_filters_by_episode_id():
    filters = resolve_scope(SCOPE_EPISODE, episode_id="a1b2c3")

    assert filters.episode_id == "a1b2c3"


def test_episode_scope_narrows_further_with_podcast_name():
    filters = resolve_scope(SCOPE_EPISODE, podcast_name="Show", episode_id="a1b2c3")

    assert filters == RetrievalFilters(podcast_name="Show", episode_id="a1b2c3")


def test_episode_scope_requires_episode_id():
    with pytest.raises(ChatScopeError, match="episode scope requires episode_id"):
        resolve_scope(SCOPE_EPISODE, podcast_name="Show")


@pytest.mark.parametrize("scope", ["", None, "  ", "EPISODES", "everything", "podcastId"])
def test_unknown_scope_is_rejected(scope):
    with pytest.raises(ChatScopeError, match="scope must be one of"):
        resolve_scope(scope)


@pytest.mark.parametrize("scope", ["EPISODE", " Episode ", "Global", "PODCAST"])
def test_scope_is_case_and_whitespace_insensitive(scope):
    resolve_scope(scope, podcast_name="Show", episode_id="abc")


def test_blank_identifiers_are_treated_as_absent():
    with pytest.raises(ChatScopeError):
        resolve_scope(SCOPE_PODCAST, podcast_name="   ")


def test_identifiers_are_stripped():
    filters = resolve_scope(SCOPE_PODCAST, podcast_name="  Show  ")

    assert filters.podcast_name == "Show"


# --- retriever wiring ------------------------------------------------------


class StubEmbedding:
    def __init__(self):
        self.questions = []

    async def embed_question(self, question):
        if not (question or "").strip():
            raise ValueError("question must not be empty")
        self.questions.append(question)
        return [0.1, 0.2, 0.3]


class StubIndex:
    def __init__(self, results=None):
        self.results = results if results is not None else []
        self.calls = []

    def search_segments(self, embedding, *, top_n=5, podcast_name=None, episode_id=None):
        self.calls.append(
            {
                "embedding": embedding,
                "top_n": top_n,
                "podcast_name": podcast_name,
                "episode_id": episode_id,
            }
        )
        return self.results


def _retriever(results=None):
    embedding = StubEmbedding()
    index = StubIndex(results)
    return ChatRetriever(embedding_service=embedding, index_service=index), embedding, index


def test_retrieve_embeds_question_then_searches():
    retriever, embedding, index = _retriever([{"segment_id": "s1"}])

    results = asyncio.run(retriever.retrieve("Was wurde gesagt?", SCOPE_GLOBAL))

    assert embedding.questions == ["Was wurde gesagt?"]
    assert index.calls[0]["embedding"] == [0.1, 0.2, 0.3]
    assert results == [{"segment_id": "s1"}]


def test_retrieve_passes_episode_scope_filters():
    retriever, _, index = _retriever()

    asyncio.run(
        retriever.retrieve("Frage", SCOPE_EPISODE, podcast_name="Show", episode_id="abc", top_n=3)
    )

    assert index.calls[0]["podcast_name"] == "Show"
    assert index.calls[0]["episode_id"] == "abc"
    assert index.calls[0]["top_n"] == 3


def test_retrieve_sends_no_filters_for_global_scope():
    retriever, _, index = _retriever()

    asyncio.run(retriever.retrieve("Frage", SCOPE_GLOBAL))

    assert index.calls[0]["podcast_name"] is None
    assert index.calls[0]["episode_id"] is None


def test_retrieve_validates_scope_before_embedding():
    """Scope errors must not cost a model inference."""
    retriever, embedding, index = _retriever()

    with pytest.raises(ChatScopeError):
        asyncio.run(retriever.retrieve("Frage", SCOPE_PODCAST))

    assert embedding.questions == []
    assert index.calls == []


def test_retrieve_rejects_empty_question():
    retriever, _, index = _retriever()

    with pytest.raises(ValueError, match="must not be empty"):
        asyncio.run(retriever.retrieve("   ", SCOPE_GLOBAL))

    assert index.calls == []
