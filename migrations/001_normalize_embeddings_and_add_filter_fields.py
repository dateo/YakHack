"""
Migrate yakhack_index for filterable chat retrieval.

Two changes, applied in one reindex so existing data is only rewritten once:

1. Promote podcast_name and episode_title to top-level keyword fields.
   They previously existed only inside the nested `episode` object, so
   filtering relied on dynamic mapping of episode.podcast.podcast_name.

2. L2-normalize every stored embedding.
   The knn_vector field uses space_type "innerproduct", which equals cosine
   similarity only for unit-length vectors. Stored vectors were written
   unnormalized, so ranking was skewed by vector magnitude.

Normalizing a stored vector is exact - dividing by its L2 norm gives the same
result as re-encoding with normalize_embeddings=True - so no model inference
is needed and the migration is a pure data transform.

The source index is never modified or deleted. Documents are written to a new
index which you verify and then swap in.

Usage:
    # report what would change, touch nothing
    venv/bin/python migrations/001_normalize_embeddings_and_add_filter_fields.py

    # write the migrated index
    venv/bin/python migrations/001_normalize_embeddings_and_add_filter_fields.py --reindex

    # non-default names
    ... --source yakhack_index --target yakhack_index_v2
"""

from __future__ import annotations

import argparse
import math
import os
import sys
from typing import Any, Dict, Iterator, List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DEFAULT_SOURCE = "yakhack_index"
DEFAULT_TARGET = "yakhack_index_v2"


def l2_normalize(vector: List[float]) -> List[float]:
    """
    Scale a vector to unit length. A zero vector is returned unchanged.
    """
    norm = math.sqrt(sum(component * component for component in vector))
    if norm == 0.0:
        return list(vector)
    return [component / norm for component in vector]


def is_normalized(vector: List[float], tolerance: float = 1e-3) -> bool:
    if not vector:
        return True
    norm = math.sqrt(sum(component * component for component in vector))
    return abs(norm - 1.0) <= tolerance


def extract_filter_fields(document: Dict[str, Any]) -> Tuple[str, str]:
    """
    Read podcast_name and episode_title from wherever the document has them.

    Prefers existing top-level values so re-running the migration is safe,
    then falls back to the nested episode block written by older versions.
    """
    episode = document.get("episode") or {}
    podcast = episode.get("podcast") or {}
    metadata = episode.get("metadata") or {}

    podcast_name = document.get("podcast_name") or podcast.get("podcast_name") or ""
    episode_title = (
        document.get("episode_title")
        or metadata.get("title")
        or metadata.get("display_name")
        or ""
    )
    return podcast_name, episode_title


def migrate_document(document: Dict[str, Any]) -> Dict[str, Any]:
    """
    Return the document as it should exist in the migrated index.

    Idempotent: running it on an already-migrated document is a no-op.
    """
    migrated = dict(document)
    podcast_name, episode_title = extract_filter_fields(document)
    migrated["podcast_name"] = podcast_name
    migrated["episode_title"] = episode_title

    embedding = document.get("embedding")
    if isinstance(embedding, list) and embedding:
        migrated["embedding"] = l2_normalize(embedding)

    return migrated


def _scan_documents(client: Any, index: str, page_size: int = 500) -> Iterator[Dict[str, Any]]:
    from opensearchpy.helpers import scan

    for hit in scan(client, index=index, query={"query": {"match_all": {}}}, size=page_size):
        yield hit


def _embedding_dimension(client: Any, index: str) -> Optional[int]:
    """Read the vector width from the source mapping, avoiding a model load."""
    mapping = client.indices.get_mapping(index=index)
    properties = (
        mapping.get(index, {})
        .get("mappings", {})
        .get("properties", {})
    )
    return (properties.get("embedding") or {}).get("dimension")


def inspect(client: Any, source: str) -> Dict[str, Any]:
    total = 0
    already_normalized = 0
    missing_embedding = 0
    missing_podcast_name = 0
    missing_episode_title = 0

    for hit in _scan_documents(client, source):
        document = hit.get("_source", {})
        total += 1

        embedding = document.get("embedding")
        if not isinstance(embedding, list) or not embedding:
            missing_embedding += 1
        elif is_normalized(embedding):
            already_normalized += 1

        podcast_name, episode_title = extract_filter_fields(document)
        if not podcast_name:
            missing_podcast_name += 1
        if not episode_title:
            missing_episode_title += 1

    return {
        "total": total,
        "already_normalized": already_normalized,
        "needs_normalizing": total - already_normalized - missing_embedding,
        "missing_embedding": missing_embedding,
        "unresolvable_podcast_name": missing_podcast_name,
        "unresolvable_episode_title": missing_episode_title,
    }


def reindex(client: Any, source: str, target: str, batch_size: int = 500) -> int:
    from opensearchpy.helpers import bulk

    from runner.opensearch_service import open_search_service

    dimension = _embedding_dimension(client, source)
    if dimension is None:
        raise RuntimeError(f"Could not read embedding dimension from {source} mapping")

    if client.indices.exists(index=target):
        raise RuntimeError(f"Target index {target} already exists; delete it or pass --target")

    client.indices.create(index=target, body=open_search_service.build_index_mapping(dimension))
    print(f"created {target} (embedding dimension {dimension})")

    def actions() -> Iterator[Dict[str, Any]]:
        for hit in _scan_documents(client, source, batch_size):
            yield {
                "_index": target,
                "_id": hit.get("_id"),
                "_source": migrate_document(hit.get("_source", {})),
            }

    written, _ = bulk(client, actions(), chunk_size=batch_size)
    client.indices.refresh(index=target)
    return written


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default=DEFAULT_SOURCE)
    parser.add_argument("--target", default=DEFAULT_TARGET)
    parser.add_argument("--reindex", action="store_true", help="write the migrated index")
    parser.add_argument("--batch-size", type=int, default=500)
    args = parser.parse_args()

    from config import OPENSEARCH_ENDPOINT
    from runner.opensearch_service import open_search_service

    client = open_search_service._load_client()

    try:
        source_exists = client.indices.exists(index=args.source)
    except Exception as exc:
        print(f"could not reach OpenSearch at {OPENSEARCH_ENDPOINT}")
        print(f"  {type(exc).__name__}: {exc}")
        print("\ncheck OPENSEARCH_ENDPOINT in .env and that the cluster is reachable.")
        return 1

    if not source_exists:
        print(f"source index {args.source} does not exist - nothing to migrate")
        return 0

    stats = inspect(client, args.source)
    print(f"\nsource index: {args.source}")
    for key, value in stats.items():
        print(f"  {key:<28}{value}")

    if not args.reindex:
        print("\ndry run - nothing written. re-run with --reindex to migrate.")
        return 0

    written = reindex(client, args.source, args.target, args.batch_size)
    print(f"\nwrote {written} documents to {args.target}")
    print("\nnext steps:")
    print(f"  1. verify: compare doc counts and spot-check a few documents in {args.target}")
    print(f"  2. switch OpenSearchService(index_name=...) to {args.target}, or alias it")
    print(f"  3. delete {args.source} only once you are satisfied")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
