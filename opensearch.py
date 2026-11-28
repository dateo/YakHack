from __future__ import annotations

from typing import Any, Dict, Optional

from runner.opensearch_service import open_search_service


def validate_and_clean_document(segment_doc: Dict[str, Any]) -> Dict[str, Any]:
    return open_search_service.validate_and_clean_document(segment_doc)


def test_opensearch_connection():
    try:
        client, _, _, _ = open_search_service.init()
        health = client.cluster.health()
        return True, f"OpenSearch connection successful ({health.get('status', 'unknown')})"
    except Exception as exc:
        return False, str(exc)


def init_open_search():
    return open_search_service.init()


def check_episode_exists(episode_id: str, index_name: str = "yakhack_index") -> bool:
    del index_name
    return open_search_service.check_episode_exists(episode_id)


def insert_segment(segment_doc: Dict[str, Any], episode_id: Optional[str] = None):
    return open_search_service.insert_document(segment_doc, episode_id)


def batch_index_segments(documents):
    return open_search_service.batch_index_documents(documents)


def search_segments(
    embedding,
    *,
    top_n: int = 5,
    podcast_name: Optional[str] = None,
    episode_title: Optional[str] = None,
):
    return open_search_service.search_segments(
        embedding,
        top_n=top_n,
        podcast_name=podcast_name,
        episode_title=episode_title,
    )


__all__ = [
    "batch_index_segments",
    "check_episode_exists",
    "init_open_search",
    "insert_segment",
    "search_segments",
    "test_opensearch_connection",
    "validate_and_clean_document",
]
