"""Unit tests for runner/segment_index.py: segment documents from processed episodes."""
import pytest

from runner.segment_index import index_result_segments, segment_documents_from_result


def _result():
    return {
        "episode_id": "ep-42",
        "podcast": {"podcast_name": "Lanz & Precht", "language": "de"},
        "episodeMetadata": {"title": "Folge 42", "date": "2026-11-21", "duration_seconds": 3725.0},
        "content": {
            "segments": [
                {"start": 0.0, "end": 14.0, "text": " Willkommen  zur Folge. ", "speaker": "SPEAKER_00", "speaker_name": "Markus Lanz"},
                {"start": 14.0, "end": 15.0, "text": "   ", "speaker": "SPEAKER_01"},
                {"start": 15.0, "end": 52.0, "text": "alt", "text_current": "Ich halte das für überschätzt.",
                 "text_original": "alt", "updated": True, "updated_by": "editor", "speaker": "Richard David Precht"},
            ]
        },
        "summary": {"episode": "Eine Folge über KI."},
        "categorize": {"genre": "Politik", "topics": ["KI"]},
        "speakers": [{"id": "p1", "name": "Markus Lanz", "summary": "", "role": "regular"}],
    }


def test_builds_one_segment_document_per_segment_with_text():
    docs = segment_documents_from_result(_result(), "ep-42")

    assert [d["segment_id"] for d in docs] == ["ep-42:0", "ep-42:2"]
    first, second = docs
    assert first["document_type"] == "segment"
    assert first["podcast_name"] == "Lanz & Precht"
    assert first["episode_title"] == "Folge 42"
    assert first["text_current"] == "Willkommen zur Folge."
    assert first["speaker"] == "Markus Lanz"
    assert (first["start"], first["end"]) == (0.0, 14.0)
    assert "embedding" not in first


def test_edited_text_wins_and_the_original_is_kept():
    second = segment_documents_from_result(_result(), "ep-42")[1]

    assert second["text_current"] == "Ich halte das für überschätzt."
    assert second["text_original"] == "alt"
    assert second["updated"] is True and second["updated_by"] == "editor"
    assert second["speaker"] == "Richard David Precht"


def test_segments_carry_the_episode_block_the_library_reads():
    doc = segment_documents_from_result(_result(), "ep-42")[0]

    assert doc["episode"]["episode_id"] == "ep-42"
    assert doc["episode"]["metadata"]["date"] == "2026-11-21"
    assert doc["episode"]["podcast"]["podcast_name"] == "Lanz & Precht"
    assert doc["episode"]["speakers"][0]["role"] == "regular"
    assert doc["episode"]["categorize"]["genre"] == "Politik"
    assert doc["summary"] == {"episode": "Eine Folge über KI."}


def test_embeddings_are_attached_in_order_and_counts_must_match():
    docs = segment_documents_from_result(_result(), "ep-42", [[1.0, 0.0], [0.0, 1.0]])
    assert [d["embedding"] for d in docs] == [[1.0, 0.0], [0.0, 1.0]]

    with pytest.raises(ValueError):
        segment_documents_from_result(_result(), "ep-42", [[1.0, 0.0]])


def test_index_result_segments_embeds_texts_and_indexes_documents():
    seen = {}

    def embed(texts):
        seen["texts"] = list(texts)
        return [[0.6, 0.8] for _ in texts]

    def index(docs):
        seen["docs"] = list(docs)
        return len(docs)

    count = index_result_segments(_result(), "ep-42", embed=embed, index=index)

    assert count == 2
    assert seen["texts"] == ["Willkommen zur Folge.", "Ich halte das für überschätzt."]
    assert all(d["embedding"] == [0.6, 0.8] for d in seen["docs"])


def test_episode_without_segments_indexes_nothing():
    result = _result()
    result["content"] = {"segments": []}

    assert index_result_segments(result, "ep-42", embed=lambda t: [], index=lambda d: len(d)) == 0


def test_processing_again_removes_segments_the_new_transcript_no_longer_has():
    pruned, indexed = [], []
    index_result_segments(
        _result(), "ep-42",
        embed=lambda texts: [[0.0] for _ in texts],
        index=lambda docs: indexed.extend(d["segment_id"] for d in docs) or len(docs),
        prune=lambda episode_id, keep: pruned.append((episode_id, list(keep))) or 3,
    )
    assert pruned == [("ep-42", indexed)] and indexed


def test_stale_segment_query_keeps_only_the_new_ids_of_that_episode():
    from runner.opensearch_service import OpenSearchService

    body = OpenSearchService.build_stale_segments_query("ep-42", ["ep-42:0", "ep-42:1"])
    assert body["query"]["bool"]["filter"] == [{"term": {"document_type": "segment"}}, {"term": {"episode_id": "ep-42"}}]
    assert body["query"]["bool"]["must_not"] == [{"terms": {"segment_id": ["ep-42:0", "ep-42:1"]}}]
