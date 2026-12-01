"""
Segment documents for a processed episode.

The processing paths (main.py and the /process endpoints in api_server.py)
store one episode document per episode: the whole Result, id = episode_id.
Chat retrieval and the library read segment documents instead: one per
transcript segment, with its own embedding and top-level podcast_name,
episode_id and episode_title, in the shape OpenSearchService.build_segment_documents
writes for runner/pipeline.py. This module turns a Result into those documents,
so every processing path writes both, and migration 002 backfills them for
episodes processed before.

Segment ids are "<episode_id>:<index>" and used as document ids, so indexing
an episode again replaces its segments instead of duplicating them.
"""

from __future__ import annotations

import os

from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Sequence

from logger import logger

Embedder = Callable[[Sequence[str]], List[List[float]]]


def _text(segment: Dict[str, Any]) -> str:
    return " ".join(str(segment.get("text_current") or segment.get("text") or segment.get("text_original") or "").split())


def _speaker(segment: Dict[str, Any]) -> str:
    return str(segment.get("speaker_name") or segment.get("speaker") or "")


def episode_block(result: Dict[str, Any], episode_id: str) -> Dict[str, Any]:
    """The `episode` object each segment carries, as Episode.to_ui_document() builds it."""
    return {
        "episode_id": episode_id,
        "status": "done",
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "podcast": result.get("podcast") or {},
        "metadata": result.get("episodeMetadata") or result.get("metadata") or {},
        "categorize": result.get("categorize"),
        "speakers": result.get("speakers") or [],
        "provenance": result.get("provenance"),
    }


def word_certainty(segment: Dict[str, Any], threshold: Optional[float] = None) -> Dict[str, Any]:
    """
    The lowest word score of a segment and its words below the threshold (#50).

    Scores come from WhisperX's alignment (also used after Whisper on the NPU):
    how well a word fits the audio, a proxy for how sure the transcript is.
    Parakeet gives none: then min_word_score is None, i.e. unknown, not certain.
    """
    if threshold is None:
        threshold = float(os.getenv("TRANSCRIPT_UNCERTAIN_SCORE") or 0.5)
    scored = [w for w in segment.get("words") or [] if isinstance(w.get("score"), (int, float))]
    uncertain = [
        {"word": str(w.get("word", "")).strip(), "start": w.get("start"), "end": w.get("end"), "score": round(float(w["score"]), 3)}
        for w in scored if float(w["score"]) < threshold and str(w.get("word", "")).strip()
    ]
    return {
        "min_word_score": round(min(float(w["score"]) for w in scored), 3) if scored else None,
        "uncertain_words": uncertain,
    }


def segment_documents_from_result(
    result: Dict[str, Any],
    episode_id: str,
    embeddings: Optional[Sequence[Sequence[float]]] = None,
) -> List[Dict[str, Any]]:
    """
    Build segment documents from a processed episode (a Result as a dict).

    Args:
        result: asdict(Result), or an episode document read back from OpenSearch
        episode_id: the episode's stable id
        embeddings: one vector per non-empty segment, in order; None leaves
            the embedding out (the document is then not found by questions)

    Returns:
        One document per segment that has text.
    """
    podcast = result.get("podcast") or {}
    metadata = result.get("episodeMetadata") or result.get("metadata") or {}
    content = result.get("content") or {}
    segments = content.get("segments") or []
    podcast_name = str(podcast.get("podcast_name") or "")
    episode_title = str(metadata.get("title") or metadata.get("display_name") or "")
    block = episode_block(result, episode_id)
    summary = result.get("summary") or {}

    docs: List[Dict[str, Any]] = []
    for index, segment in enumerate(segments):
        text = _text(segment)
        if not text:
            continue
        doc: Dict[str, Any] = {
            "document_type": "segment",
            "episode_id": episode_id,
            "segment_id": f"{episode_id}:{index}",
            "podcast_name": podcast_name,
            "episode_title": episode_title,
            "text_current": text,
            "text_original": str(segment.get("text_original") or segment.get("text") or text),
            "updated": bool(segment.get("updated", False)),
            "updated_by": str(segment.get("updated_by") or ""),
            "updated_at": segment.get("updated_at") or None,
            "start": float(segment.get("start") or 0.0),
            "end": float(segment.get("end") or 0.0),
            "speaker": _speaker(segment),
            "episode": block,
            "summary": summary,
            **word_certainty(segment),
        }
        docs.append(doc)

    if embeddings is not None:
        if len(embeddings) != len(docs):
            raise ValueError(f"expected {len(docs)} embeddings, got {len(embeddings)}")
        for doc, vector in zip(docs, embeddings):
            doc["embedding"] = list(vector)
    return docs


def index_result_segments(
    result: Dict[str, Any],
    episode_id: str,
    *,
    embed: Optional[Embedder] = None,
    index: Optional[Callable[[Sequence[Dict[str, Any]]], int]] = None,
    prune: Optional[Callable[[str, Sequence[str]], int]] = None,
) -> int:
    """
    Embed and index the segments of a processed episode. Returns the count indexed.

    Segment ids are "<episode_id>:<n>", so processing an episode again
    overwrites its segments in place; prune then removes the ones the new
    transcript no longer has, so a shorter transcript leaves no stale passages.

    embed, index and prune default to the shared EmbeddingService and
    OpenSearchService; tests pass fakes.
    """
    if embed is None:
        from runner.embedding import EmbeddingService

        embed = EmbeddingService().encode_texts
    if index is None:
        from runner.opensearch_service import open_search_service

        index = open_search_service.batch_index_documents
        if prune is None:
            prune = open_search_service.delete_stale_segments

    unembedded = segment_documents_from_result(result, episode_id)
    if not unembedded:
        return 0
    vectors = embed([doc["text_current"] for doc in unembedded])
    docs = segment_documents_from_result(result, episode_id, vectors)
    count = index(docs)
    if prune is not None:
        removed = prune(episode_id, [doc["segment_id"] for doc in docs])
        if removed:
            logger.info(f" [OPENSEARCH] Removed {removed} segments the new transcript of {episode_id} no longer has")
    return count


def index_result_segments_logged(result: Dict[str, Any], episode_id: str) -> int:
    """
    index_result_segments for the processing paths: a failure is logged, not
    raised, because the episode document is already stored. The episode then
    shows in the old views but not in questions or the library until
    migration 002 is run.
    """
    try:
        count = index_result_segments(result, episode_id)
        logger.info(f" [OPENSEARCH] Indexed {count} segments for questions and the library")
        return count
    except Exception as exc:  # noqa: BLE001 - processing must not fail after the episode is stored
        logger.error(
            f" [OPENSEARCH] Segments of episode {episode_id} could not be indexed: {exc}. "
            "The episode is stored; run migrations/002_backfill_segment_documents.py to add its segments."
        )
        return 0


__all__ = [
    "episode_block",
    "index_result_segments",
    "index_result_segments_logged",
    "segment_documents_from_result",
]
