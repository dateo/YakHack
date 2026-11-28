"""
Live-cluster checks for YakHack#6 vector retrieval.

Skipped unless an OpenSearch cluster is reachable:

    docker compose -f docker/docker-compose.yml up -d opensearch-node1 opensearch-node2
    OPENSEARCH_ENDPOINT=localhost venv/bin/python -m pytest tests/test_chat_retrieval_integration.py -v
"""
from __future__ import annotations

import math

import pytest

from runner.opensearch_service import OpenSearchService

INDEX = "pytest_chat_retrieval"
DIM = 4


def _unit(vector):
    norm = math.sqrt(sum(component * component for component in vector))
    return [component / norm for component in vector]


# Two podcasts, two episodes each. Directions chosen so the expected winner is
# unambiguous for the query below.
SEGMENTS = [
    ("lanz-a", "LANZ & PRECHT", "Ausgabe 196", "SPEAKER_00", 0.0, 5.0, "über Verlustangst", [1.0, 0.0, 0.0, 0.0]),
    ("lanz-b", "LANZ & PRECHT", "Ausgabe 196", "SPEAKER_01", 5.0, 9.0, "über Populisten", [0.0, 1.0, 0.0, 0.0]),
    ("lanz-c", "LANZ & PRECHT", "Ausgabe 197", "SPEAKER_00", 0.0, 4.0, "andere Ausgabe", [0.0, 0.0, 1.0, 0.0]),
    ("emily-a", "Emily_Interview", "interview-1", "SPEAKER_00", 0.0, 6.0, "anderes Format", [1.0, 0.0, 0.0, 0.0]),
]
QUERY = [1.0, 0.0, 0.0, 0.0]


@pytest.fixture
def service():
    svc = OpenSearchService(index_name=INDEX)
    try:
        client = svc._load_client()
        client.cluster.health()
    except Exception as exc:
        pytest.skip(f"OpenSearch not reachable: {type(exc).__name__}")

    if client.indices.exists(index=INDEX):
        client.indices.delete(index=INDEX)
    client.indices.create(index=INDEX, body=svc.build_index_mapping(DIM))

    for seg_id, podcast, title, speaker, start, end, text, embedding in SEGMENTS:
        client.index(
            index=INDEX,
            id=seg_id,
            body={
                "document_type": "segment",
                "episode_id": f"ep-{title}",
                "segment_id": seg_id,
                "podcast_name": podcast,
                "episode_title": title,
                "speaker": speaker,
                "start": start,
                "end": end,
                "text_current": text,
                "embedding": _unit(embedding),
            },
            refresh=True,
        )

    # An episode-level document like the one main.py indexes: no document_type,
    # no embedding. Retrieval must never surface it.
    client.index(
        index=INDEX,
        id="episode-level-doc",
        body={"episode_id": "ep-Ausgabe 196", "podcast": {"podcast_name": "LANZ & PRECHT"}},
        refresh=True,
    )

    # init() would rebuild the mapping from the real model's dimension, so pin
    # the 4-dim test index in place.
    svc.init = lambda: (client, None, INDEX, {})
    yield svc

    if client.indices.exists(index=INDEX):
        client.indices.delete(index=INDEX)


def test_retrieves_semantically_closest_segment_first(service):
    results = service.search_segments(QUERY, top_n=4)

    assert results
    assert results[0]["segment_id"] in {"lanz-a", "emily-a"}


def test_results_carry_speaker_timing_and_text(service):
    top = service.search_segments(QUERY, top_n=1)[0]

    assert top["speaker"]
    assert top["end"] > top["start"]
    assert top["text"]


def test_respects_top_n(service):
    assert len(service.search_segments(QUERY, top_n=2)) == 2


def test_episode_level_documents_never_appear(service):
    results = service.search_segments(QUERY, top_n=10)

    assert all(item["segment_id"] != "" for item in results)
    assert "episode-level-doc" not in {item["segment_id"] for item in results}


def test_filters_by_podcast_name(service):
    results = service.search_segments(QUERY, top_n=10, podcast_name="LANZ & PRECHT")

    assert results
    assert {item["podcast_name"] for item in results} == {"LANZ & PRECHT"}


def test_filters_by_episode_title(service):
    results = service.search_segments(QUERY, top_n=10, episode_title="Ausgabe 196")

    assert results
    assert {item["episode_title"] for item in results} == {"Ausgabe 196"}


def test_filters_combine(service):
    results = service.search_segments(
        QUERY, top_n=10, podcast_name="LANZ & PRECHT", episode_title="Ausgabe 197"
    )

    assert [item["segment_id"] for item in results] == ["lanz-c"]


def test_unmatched_filter_returns_nothing(service):
    assert service.search_segments(QUERY, top_n=10, podcast_name="Does Not Exist") == []


def test_filters_by_episode_id(service):
    """episode_id is the stable key the /chat contract uses for episode scope."""
    results = service.search_segments(QUERY, top_n=10, episode_id="ep-Ausgabe 197")

    assert [item["segment_id"] for item in results] == ["lanz-c"]


def test_episode_id_and_podcast_name_combine(service):
    results = service.search_segments(
        QUERY, top_n=10, podcast_name="LANZ & PRECHT", episode_id="ep-Ausgabe 196"
    )

    assert {item["segment_id"] for item in results} == {"lanz-a", "lanz-b"}


def test_mismatched_episode_id_and_podcast_name_returns_nothing(service):
    results = service.search_segments(
        QUERY, top_n=10, podcast_name="Emily_Interview", episode_id="ep-Ausgabe 196"
    )

    assert results == []
