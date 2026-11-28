"""
Backfill segment documents for episodes processed before segments were indexed.

Until now the processing paths stored one episode document per episode (the
whole Result, id = episode_id, no document_type). Questions (/chat) and the
library (/podcasts, /episodes) read segment documents: one per transcript
segment, with an embedding and top-level podcast_name, episode_id and
episode_title. New episodes get both (runner/segment_index.py); this migration
adds the segments for every episode document that has none yet.

It writes into the same index, next to the episode documents, and never
changes or deletes them. Segment ids are "<episode_id>:<index>", so running it
twice replaces rather than duplicates. Embeddings are computed with the same
model and normalisation as new episodes (all-MiniLM-L6-v2, unit length).

Usage:
    # report what would be added, write nothing
    venv/bin/python migrations/002_backfill_segment_documents.py

    # add the segments
    venv/bin/python migrations/002_backfill_segment_documents.py --apply

    # also rebuild episodes that already have segments (after a model change)
    venv/bin/python migrations/002_backfill_segment_documents.py --apply --all
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import Any, Dict, Iterator, List, Optional, Set

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DEFAULT_INDEX = "yakhack_index"

EPISODE_QUERY = {
    "query": {
        "bool": {
            "must_not": [{"term": {"document_type": "segment"}}],
            "filter": [{"exists": {"field": "content"}}],
        }
    }
}


def scan_episode_documents(client: Any, index: str, page_size: int = 50) -> Iterator[Dict[str, Any]]:
    from opensearchpy.helpers import scan

    for hit in scan(client, index=index, query=EPISODE_QUERY, size=page_size):
        yield hit


def episodes_with_segments(client: Any, index: str) -> Set[str]:
    """Episode ids that already have at least one segment document."""
    found: Set[str] = set()
    after: Optional[Dict[str, Any]] = None
    while True:
        composite: Dict[str, Any] = {"size": 1000, "sources": [{"episode_id": {"terms": {"field": "episode_id"}}}]}
        if after:
            composite["after"] = after
        resp = client.search(
            index=index,
            body={"size": 0, "query": {"term": {"document_type": "segment"}}, "aggs": {"eps": {"composite": composite}}},
        )
        agg = resp.get("aggregations", {}).get("eps", {})
        buckets = agg.get("buckets", [])
        found.update(b["key"]["episode_id"] for b in buckets)
        after = agg.get("after_key")
        if not buckets or not after:
            return found


def check_mapping(client: Any, index: str) -> List[str]:
    """Problems with the index mapping that would make the segments unusable."""
    mapping = client.indices.get_mapping(index=index)
    props = mapping.get(index, {}).get("mappings", {}).get("properties", {})
    problems = []
    if (props.get("embedding") or {}).get("type") != "knn_vector":
        problems.append("field 'embedding' is not a knn_vector, so questions could not search the segments")
    for field in ("document_type", "episode_id", "podcast_name"):
        if field in props and props[field].get("type") != "keyword":
            problems.append(f"field '{field}' is {props[field].get('type')}, not keyword, so filters would not match")
    return problems


def episode_id_of(hit: Dict[str, Any]) -> str:
    source = hit.get("_source", {})
    return str(source.get("episode_id") or hit.get("_id") or "")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--index", default=DEFAULT_INDEX)
    parser.add_argument("--apply", action="store_true", help="write the segment documents")
    parser.add_argument("--all", action="store_true", help="also rebuild episodes that already have segments")
    args = parser.parse_args()

    from config import OPENSEARCH_ENDPOINT
    from runner.opensearch_service import open_search_service
    from runner.segment_index import segment_documents_from_result

    client = open_search_service._load_client()
    try:
        if not client.indices.exists(index=args.index):
            print(f"index {args.index} does not exist - nothing to backfill")
            return 0
    except Exception as exc:
        print(f"could not reach OpenSearch at {OPENSEARCH_ENDPOINT}")
        print(f"  {type(exc).__name__}: {exc}")
        print("\ncheck OPENSEARCH_ENDPOINT in .env and that the cluster is reachable.")
        return 1

    problems = check_mapping(client, args.index)
    if problems:
        print(f"the mapping of {args.index} is not ready for segment documents:")
        for p in problems:
            print(f"  - {p}")
        print("\nrun migrations/001_normalize_embeddings_and_add_filter_fields.py --reindex first,")
        print("switch to the new index, then run this migration with --index <new index>.")
        return 1

    done = set() if args.all else episodes_with_segments(client, args.index)
    todo: List[Dict[str, Any]] = []
    skipped = 0
    for hit in scan_episode_documents(client, args.index):
        if episode_id_of(hit) in done:
            skipped += 1
        else:
            todo.append(hit)

    segment_total = sum(
        len(segment_documents_from_result(h.get("_source", {}), episode_id_of(h))) for h in todo
    )
    print(f"index: {args.index}")
    print(f"  episodes needing segments   {len(todo)}")
    print(f"  episodes already done       {skipped}")
    print(f"  segments to add             {segment_total}")

    if not args.apply:
        print("\ndry run - nothing written. re-run with --apply to add the segments.")
        return 0

    from runner.embedding import EmbeddingService

    embed = EmbeddingService().encode_texts
    written = 0
    for number, hit in enumerate(todo, start=1):
        source, episode_id = hit.get("_source", {}), episode_id_of(hit)
        plain = segment_documents_from_result(source, episode_id)
        if not plain:
            continue
        docs = segment_documents_from_result(source, episode_id, embed([d["text_current"] for d in plain]))
        written += open_search_service.batch_index_documents(docs)
        print(f"  [{number}/{len(todo)}] {episode_id}: {len(docs)} segments")

    print(f"\nadded {written} segment documents to {args.index}")
    print("questions and the library now include these episodes.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
