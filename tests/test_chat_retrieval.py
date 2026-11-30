"""
Unit tests for YakHack#5 (question embedding) and YakHack#6 (vector retrieval).

The live-cluster behaviour is covered in test_chat_retrieval_integration.py.
"""
import asyncio

import numpy as np
import pytest

from runner.embedding import EmbeddingService
from runner.opensearch_service import OpenSearchService


class FakeModel:
    """Stand-in encoder returning a fixed-width vector per input."""

    def __init__(self, dim=384):
        self.dim = dim
        self.calls = []

    def get_sentence_embedding_dimension(self):
        return self.dim

    def encode(self, texts, batch_size=16, normalize_embeddings=False):
        self.calls.append({"texts": list(texts), "normalize_embeddings": normalize_embeddings})
        raw = np.tile(np.arange(1.0, self.dim + 1.0, dtype=np.float32), (len(texts), 1))
        if normalize_embeddings:
            raw = raw / np.linalg.norm(raw, axis=1, keepdims=True)
        return raw


def _service(dim=384):
    service = EmbeddingService()
    model = FakeModel(dim)
    service._load_model = lambda: model
    return service, model


# --- YakHack#5: question embedding ----------------------------------------


def test_embed_question_returns_numeric_vector_of_index_dimension():
    """AC: output vector dimension must match the OpenSearch index."""
    service, _ = _service(dim=384)

    vector = asyncio.run(service.embed_question("Was hat Weber gesagt?"))

    assert isinstance(vector, list)
    assert len(vector) == service.dimension() == 384
    assert all(isinstance(component, float) for component in vector)


def test_embed_question_is_unit_length():
    service, _ = _service()

    vector = asyncio.run(service.embed_question("Worum geht es?"))

    assert np.isclose(np.linalg.norm(vector), 1.0, rtol=1e-6)


def test_embed_question_uses_same_normalization_as_segments():
    """A query encoded differently from stored segments is not comparable."""
    service, model = _service()

    asyncio.run(service.embed_question("Frage"))

    assert model.calls[0]["normalize_embeddings"] is True


def test_embed_question_strips_surrounding_whitespace():
    service, model = _service()

    asyncio.run(service.embed_question("  Was wurde gesagt?  "))

    assert model.calls[0]["texts"] == ["Was wurde gesagt?"]


@pytest.mark.parametrize("question", ["", "   ", None])
def test_embed_question_rejects_empty_input(question):
    service, _ = _service()

    with pytest.raises(ValueError, match="must not be empty"):
        asyncio.run(service.embed_question(question))


def test_dimension_reports_encoder_width():
    service, _ = _service(dim=768)

    assert service.dimension() == 768


# --- YakHack#6: vector retrieval -------------------------------------------


def _body(**kwargs):
    return OpenSearchService().build_segment_search_body([0.1, 0.2], **kwargs)


def test_search_body_is_a_knn_query_over_the_embedding_field():
    body = _body(top_n=7)

    knn = body["query"]["knn"]["embedding"]
    assert knn["vector"] == [0.1, 0.2]
    assert knn["k"] == 7
    assert body["size"] == 7


def test_search_body_always_restricts_to_segment_documents():
    """
    Episode-level documents share the index and carry no embedding, so they
    must never be returned as retrieval hits.
    """
    filters = _body()["query"]["knn"]["embedding"]["filter"]["bool"]["filter"]

    assert {"term": {"document_type": "segment"}} in filters


def test_search_body_filters_by_podcast_name():
    filters = _body(podcast_name="BRANDT & WEBER")["query"]["knn"]["embedding"]["filter"]["bool"]["filter"]

    assert {"term": {"podcast_name": "BRANDT & WEBER"}} in filters


def test_search_body_filters_by_episode_title():
    filters = _body(episode_title="Ausgabe 196")["query"]["knn"]["embedding"]["filter"]["bool"]["filter"]

    assert {"term": {"episode_title": "Ausgabe 196"}} in filters


def test_search_body_combines_both_filters():
    filters = _body(podcast_name="Show", episode_title="Ep 1")["query"]["knn"]["embedding"]["filter"]["bool"]["filter"]

    assert len(filters) == 3


def test_search_body_omits_absent_filters():
    filters = _body()["query"]["knn"]["embedding"]["filter"]["bool"]["filter"]

    assert len(filters) == 1


def test_search_body_requests_only_needed_source_fields():
    """Embeddings are large; retrieval must not pull them back."""
    source = _body()["_source"]

    assert "embedding" not in source
    for field in ("speaker", "start", "end", "text_current"):
        assert field in source


class SearchClient:
    def __init__(self, hits):
        self.hits = hits
        self.last_body = None

    def search(self, *, index, body):
        self.last_body = body
        return {"hits": {"hits": self.hits}}


def _hit(segment_id, text, score=1.5, **overrides):
    source = {
        "segment_id": segment_id,
        "episode_id": "ep-1",
        "podcast_name": "BRANDT & WEBER",
        "episode_title": "Ausgabe 196",
        "speaker": "SPEAKER_00",
        "start": 12.5,
        "end": 18.0,
        "text_current": text,
    }
    source.update(overrides)
    return {"_id": segment_id, "_score": score, "_source": source}


def test_search_segments_returns_speaker_timing_and_text():
    """AC: results include speaker, start, end and text."""
    service = OpenSearchService()
    client = SearchClient([_hit("s1", "das ist der Punkt")])
    service.init = lambda: (client, None, "yakhack_index", {})

    results = service.search_segments([0.1, 0.2], top_n=3)

    assert len(results) == 1
    assert results[0]["speaker"] == "SPEAKER_00"
    assert results[0]["start"] == 12.5
    assert results[0]["end"] == 18.0
    assert results[0]["text"] == "das ist der Punkt"
    assert results[0]["score"] == 1.5


def test_search_segments_preserves_ranking_order():
    service = OpenSearchService()
    client = SearchClient([_hit("first", "a", score=2.0), _hit("second", "b", score=1.0)])
    service.init = lambda: (client, None, "yakhack_index", {})

    results = service.search_segments([0.1, 0.2])

    assert [item["segment_id"] for item in results] == ["first", "second"]


def test_search_segments_falls_back_to_original_text():
    service = OpenSearchService()
    hit = _hit("s1", "", text_current="", text_original="ursprünglicher Text")
    client = SearchClient([hit])
    service.init = lambda: (client, None, "yakhack_index", {})

    assert service.search_segments([0.1, 0.2])[0]["text"] == "ursprünglicher Text"


def test_search_segments_returns_empty_list_without_hits():
    service = OpenSearchService()
    service.init = lambda: (SearchClient([]), None, "yakhack_index", {})

    assert service.search_segments([0.1, 0.2]) == []


def test_search_segments_passes_filters_through_to_the_query():
    service = OpenSearchService()
    client = SearchClient([])
    service.init = lambda: (client, None, "yakhack_index", {})

    service.search_segments([0.1, 0.2], top_n=4, podcast_name="Show", episode_title="Ep 1")

    filters = client.last_body["query"]["knn"]["embedding"]["filter"]["bool"]["filter"]
    assert {"term": {"podcast_name": "Show"}} in filters
    assert {"term": {"episode_title": "Ep 1"}} in filters
    assert client.last_body["size"] == 4
