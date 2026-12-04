"""
Live-cluster checks for migration 001.

Skipped unless an OpenSearch cluster is reachable. Run against the local stack:

    docker compose -f docker/docker-compose.yml up -d opensearch-node1 opensearch-node2
    OPENSEARCH_ENDPOINT=localhost venv/bin/python -m pytest tests/test_index_migration_integration.py -v
"""
from __future__ import annotations

import importlib.util
import math
from pathlib import Path

import pytest

SOURCE = "pytest_migration_src"
TARGET = "pytest_migration_tgt"
DIM = 4


def _load_migration():
    path = Path(__file__).resolve().parents[1] / "migrations" / "001_normalize_embeddings_and_add_filter_fields.py"
    spec = importlib.util.spec_from_file_location("migration_001", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _client_or_skip():
    try:
        from runner.opensearch_service import open_search_service

        client = open_search_service._load_client()
        client.cluster.health()
        return client
    except Exception as exc:
        pytest.skip(f"OpenSearch not reachable: {type(exc).__name__}")


def _old_mapping(dim):
    """Mapping as it was before this migration: no top-level filter fields."""
    return {
        "settings": {"index": {"knn": True, "number_of_shards": 1, "number_of_replicas": 0}},
        "mappings": {
            "properties": {
                "document_type": {"type": "keyword"},
                "episode_id": {"type": "keyword"},
                "segment_id": {"type": "keyword"},
                "speaker": {"type": "keyword"},
                "embedding": {
                    "type": "knn_vector",
                    "dimension": dim,
                    "method": {"name": "hnsw", "engine": "faiss", "space_type": "innerproduct"},
                },
                "episode": {"type": "object", "enabled": True},
            }
        },
    }


# Magnitude and direction deliberately disagree:
#   exact-match    cosine 1.000 to the query, dot 0.8
#   long-drifting  cosine 0.371 to the query, dot 2.0
# Unnormalized innerproduct ranks long-drifting first, which is wrong.
SEED = [
    ("exact-match", [0.8, 0.0, 0.0, 0.0], "BRANDT & WEBER", "Ausgabe 196"),
    ("long-drifting", [2.0, 5.0, 0.0, 0.0], "BRANDT & WEBER", "Ausgabe 197"),
    ("other-show", [0.9, 0.0, 0.0, 0.0], "Emily_Interview", "interview-1"),
]
QUERY = [1.0, 0.0, 0.0, 0.0]


@pytest.fixture
def migrated():
    client = _client_or_skip()
    migration = _load_migration()

    for index in (SOURCE, TARGET):
        if client.indices.exists(index=index):
            client.indices.delete(index=index)

    client.indices.create(index=SOURCE, body=_old_mapping(DIM))
    for doc_id, embedding, podcast_name, episode_title in SEED:
        client.index(
            index=SOURCE,
            id=doc_id,
            body={
                "document_type": "segment",
                "episode_id": f"ep-{doc_id}",
                "segment_id": doc_id,
                "speaker": "SPEAKER_00",
                "embedding": embedding,
                "episode": {
                    "podcast": {"podcast_name": podcast_name},
                    "metadata": {"title": episode_title},
                },
            },
            refresh=True,
        )

    migration.reindex(client, SOURCE, TARGET)
    yield client, migration

    for index in (SOURCE, TARGET):
        if client.indices.exists(index=index):
            client.indices.delete(index=index)


def _knn(client, index, vector, size=3, podcast_name=None):
    knn = {"vector": vector, "k": size}
    if podcast_name:
        knn["filter"] = {"term": {"podcast_name": podcast_name}}
    hits = client.search(index=index, body={"size": size, "query": {"knn": {"embedding": knn}}})
    return [hit["_id"] for hit in hits["hits"]["hits"]]


def test_reindex_normalizes_every_stored_vector(migrated):
    client, migration = migrated

    stats = migration.inspect(client, TARGET)

    assert stats["total"] == len(SEED)
    assert stats["already_normalized"] == len(SEED)
    assert stats["needs_normalizing"] == 0


def test_reindex_promotes_filter_fields(migrated):
    client, _ = migrated

    doc = client.get(index=TARGET, id="exact-match")["_source"]

    assert doc["podcast_name"] == "BRANDT & WEBER"
    assert doc["episode_title"] == "Ausgabe 196"
    assert math.isclose(math.sqrt(sum(c * c for c in doc["embedding"])), 1.0, rel_tol=1e-6)


def test_unnormalized_index_ranks_by_magnitude(migrated):
    """Documents the defect the migration exists to fix."""
    client, _ = migrated

    assert _knn(client, SOURCE, QUERY)[0] == "long-drifting"


def test_normalized_index_ranks_by_direction(migrated):
    client, _ = migrated

    ranking = _knn(client, TARGET, QUERY)

    assert ranking[0] in {"exact-match", "other-show"}
    assert ranking[-1] == "long-drifting"


def test_knn_filter_by_podcast_name(migrated):
    """Issue #6's optional filtering, which the old mapping could not support."""
    client, _ = migrated

    ranking = _knn(client, TARGET, QUERY, podcast_name="BRANDT & WEBER")

    assert "other-show" not in ranking
    assert len(ranking) == 2
