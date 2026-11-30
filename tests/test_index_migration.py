import asyncio
import importlib.util
import math
from pathlib import Path

from runner.embedding import EmbeddingService
from runner.models import Content, Episode, Metadata, PodcastEntry, TranscriptSegment
from runner.opensearch_service import OpenSearchService


def _load_migration():
    path = Path(__file__).resolve().parents[1] / "migrations" / "001_normalize_embeddings_and_add_filter_fields.py"
    spec = importlib.util.spec_from_file_location("migration_001", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


migration = _load_migration()


def _norm(vector):
    return math.sqrt(sum(component * component for component in vector))


# --- mapping and document shape -------------------------------------------


def test_index_mapping_exposes_filterable_keyword_fields():
    """Retrieval filters on these directly rather than via dynamic mapping."""
    mapping = OpenSearchService().build_index_mapping(384)
    properties = mapping["mappings"]["properties"]

    assert properties["podcast_name"] == {"type": "keyword"}
    assert properties["episode_title"] == {"type": "keyword"}


def test_index_mapping_keeps_knn_vector_configuration():
    mapping = OpenSearchService().build_index_mapping(384)
    embedding = mapping["mappings"]["properties"]["embedding"]

    assert embedding["type"] == "knn_vector"
    assert embedding["dimension"] == 384
    assert embedding["method"]["space_type"] == "innerproduct"


def _episode():
    return Episode(
        episode_id="episode-1",
        podcast=PodcastEntry(podcast_name="BRANDT & WEBER", language="de"),
        metadata=Metadata(title="Ausgabe 196", display_name="fallback name"),
        content=Content(
            segments=[
                TranscriptSegment(text="hallo", start=0.0, end=1.0, speaker="SPEAKER_00"),
            ]
        ),
    )


def test_segment_documents_carry_filter_fields():
    docs = OpenSearchService().build_segment_documents(_episode())

    assert len(docs) == 1
    assert docs[0]["podcast_name"] == "BRANDT & WEBER"
    assert docs[0]["episode_title"] == "Ausgabe 196"


def test_segment_documents_fall_back_to_display_name():
    episode = _episode()
    episode.metadata.title = ""

    docs = OpenSearchService().build_segment_documents(episode)

    assert docs[0]["episode_title"] == "fallback name"


# --- embedding normalization ----------------------------------------------


def test_embed_texts_returns_unit_length_vectors(monkeypatch):
    """
    space_type innerproduct only equals cosine for unit vectors, so the
    encoder must normalize.
    """
    captured = {}

    class FakeModel:
        def encode(self, texts, batch_size=16, normalize_embeddings=False):
            captured["normalize_embeddings"] = normalize_embeddings
            import numpy as np

            raw = np.asarray([[3.0, 4.0]] * len(texts), dtype=np.float32)
            if normalize_embeddings:
                raw = raw / np.linalg.norm(raw, axis=1, keepdims=True)
            return raw

    service = EmbeddingService()
    monkeypatch.setattr(service, "_load_model", lambda: FakeModel())

    vectors = asyncio.run(service.embed_texts(["was wurde gesagt?"]))

    assert captured["normalize_embeddings"] is True
    assert math.isclose(_norm(vectors[0]), 1.0, rel_tol=1e-6)


def test_embed_texts_short_circuits_on_empty_input():
    assert asyncio.run(EmbeddingService().embed_texts([])) == []


# --- migration transform --------------------------------------------------


def test_l2_normalize_scales_to_unit_length():
    assert migration.l2_normalize([3.0, 4.0]) == [0.6, 0.8]


def test_l2_normalize_leaves_zero_vector_untouched():
    assert migration.l2_normalize([0.0, 0.0]) == [0.0, 0.0]


def test_migrate_document_normalizes_and_promotes_fields():
    document = {
        "document_type": "segment",
        "episode_id": "episode-1",
        "embedding": [3.0, 4.0],
        "episode": {
            "podcast": {"podcast_name": "BRANDT & WEBER"},
            "metadata": {"title": "Ausgabe 196"},
        },
    }

    migrated = migration.migrate_document(document)

    assert migrated["podcast_name"] == "BRANDT & WEBER"
    assert migrated["episode_title"] == "Ausgabe 196"
    assert math.isclose(_norm(migrated["embedding"]), 1.0, rel_tol=1e-9)


def test_migrate_document_is_idempotent():
    """Re-running the migration must not corrupt already-migrated documents."""
    document = {
        "embedding": [3.0, 4.0],
        "episode": {
            "podcast": {"podcast_name": "Show"},
            "metadata": {"title": "Ep 1"},
        },
    }

    once = migration.migrate_document(document)
    twice = migration.migrate_document(once)

    assert twice == once


def test_migrate_document_does_not_mutate_source():
    document = {"embedding": [3.0, 4.0], "episode": {}}

    migration.migrate_document(document)

    assert document["embedding"] == [3.0, 4.0]


def test_migrate_document_tolerates_missing_embedding():
    migrated = migration.migrate_document({"episode": {}})

    assert "embedding" not in migrated
    assert migrated["podcast_name"] == ""
    assert migrated["episode_title"] == ""


def test_migrate_document_falls_back_to_display_name():
    document = {"episode": {"metadata": {"display_name": "fallback"}}}

    assert migration.migrate_document(document)["episode_title"] == "fallback"


def test_is_normalized_detects_unmigrated_vectors():
    assert migration.is_normalized([0.6, 0.8]) is True
    assert migration.is_normalized([3.0, 4.0]) is False
    assert migration.is_normalized([]) is True
