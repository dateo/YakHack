from __future__ import annotations

import os

from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from config import (
    HUGGING_FACE_TOKEN,
    OPENSEARCH_HOST,
    OPENSEARCH_INITIAL_ADMIN_PASSWORD,
    OPENSEARCH_PORT_NUMBER,
    OPENSEARCH_USE_SSL,
    OPENSEARCH_USER,
)
from runner.hardware_manager import hardware_manager
from runner.models import Episode, TranscriptSegment, dataclass_to_dict


def pool_size() -> int:
    """OPENSEARCH_POOL_SIZE: connections the client keeps open (default 16)."""
    try:
        return max(1, int(os.getenv("OPENSEARCH_POOL_SIZE", "16")))
    except ValueError:
        return 16


class OpenSearchService:
    def __init__(self, index_name: str = "yakhack_index") -> None:
        self.index_name = index_name

    def _load_client(self):  # type: ignore[no-untyped-def]
        from opensearchpy import OpenSearch

        return hardware_manager.get_or_load(
            "opensearch:client",
            lambda: OpenSearch(
                hosts=[{"host": OPENSEARCH_HOST, "port": OPENSEARCH_PORT_NUMBER}],
                http_compress=True,
                use_ssl=OPENSEARCH_USE_SSL,
                verify_certs=False,
                http_auth=(OPENSEARCH_USER, OPENSEARCH_INITIAL_ADMIN_PASSWORD),
                # urllib3's default is one connection per host: with requests and background work
                # (coding runs, exports) in parallel threads, every extra connection was discarded
                # ("Connection pool is full ... Connection pool size: 1").
                pool_maxsize=pool_size(),
            ),
        )

    def _load_model(self):  # type: ignore[no-untyped-def]
        from sentence_transformers import SentenceTransformer

        if HUGGING_FACE_TOKEN:
            return hardware_manager.get_or_load(
                "opensearch:embedding-model",
                lambda: SentenceTransformer("all-MiniLM-L6-v2", token=HUGGING_FACE_TOKEN),
            )
        return hardware_manager.get_or_load(
            "opensearch:embedding-model",
            lambda: SentenceTransformer("all-MiniLM-L6-v2"),
        )

    def init(self) -> Tuple[Any, Any, str, Dict[str, Any]]:
        client = self._load_client()
        model = self._load_model()
        index_body = self.build_index_mapping(model.get_sentence_embedding_dimension())
        if not client.indices.exists(index=self.index_name):
            client.indices.create(index=self.index_name, body=index_body)
        return client, model, self.index_name, index_body

    def build_index_mapping(self, embedding_dim: int) -> Dict[str, Any]:
        return {
            "settings": {
                "index": {
                    "knn": True,
                    "number_of_shards": 1,
                    "number_of_replicas": 0,
                    "refresh_interval": "30s",
                }
            },
            "mappings": {
                "properties": {
                    "document_type": {"type": "keyword"},
                    "episode_id": {"type": "keyword"},
                    "segment_id": {"type": "keyword"},
                    # Promoted out of the nested episode block so retrieval can
                    # filter on them directly instead of relying on dynamic
                    # mapping of episode.podcast.podcast_name.
                    "podcast_name": {"type": "keyword"},
                    "episode_title": {"type": "keyword"},
                    "text_current": {"type": "text"},
                    "text_original": {"type": "text"},
                    "updated": {"type": "boolean"},
                    "updated_by": {"type": "keyword"},
                    "updated_at": {"type": "date"},
                    "start": {"type": "float"},
                    "end": {"type": "float"},
                    "speaker": {"type": "keyword"},
                    "embedding": {
                        "type": "knn_vector",
                        "dimension": embedding_dim,
                        "method": {
                            "name": "hnsw",
                            "engine": "faiss",
                            "space_type": "innerproduct",
                        },
                    },
                    "episode": {"type": "object", "enabled": True},
                    "summary": {"type": "object", "enabled": True},
                }
            },
        }

    def validate_and_clean_document(self, segment_doc: Dict[str, Any]) -> Dict[str, Any]:
        cleaned = dataclass_to_dict(segment_doc)
        episode_metadata = cleaned.get("episodeMetadata", {})
        if "date" in episode_metadata:
            cleaned["episodeMetadata"]["date"] = self._normalize_date(episode_metadata.get("date"))
        return cleaned

    def _normalize_date(self, date_value: Any) -> str:
        text = str(date_value or "").strip()
        if not text:
            return datetime.utcnow().strftime("%Y-%m-%d")
        for fmt in (
            "%Y-%m-%d",
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%d %H:%M:%S",
            "%Y/%m/%d",
            "%d.%m.%Y",
            "%Y-%m",
            "%Y",
        ):
            try:
                return datetime.strptime(text, fmt).strftime("%Y-%m-%d")
            except ValueError:
                continue
        return datetime.utcnow().strftime("%Y-%m-%d")

    def _is_missing_document_error(self, exc: Exception) -> bool:
        status_code = getattr(exc, "status_code", None)
        if status_code == 404:
            return True

        status = getattr(exc, "status", None)
        if status == 404:
            return True

        message = str(exc).lower()
        return "not_found" in message or '"found":false' in message or "404" in message

    def check_episode_exists(self, episode_id: str) -> bool:
        client, _, index_name, _ = self.init()
        try:
            return bool(client.exists(index=index_name, id=episode_id))
        except Exception as exc:
            if self._is_missing_document_error(exc):
                return False
        try:
            client.get(index=index_name, id=episode_id)
            return True
        except Exception as exc:
            if self._is_missing_document_error(exc):
                return False
            raise

    def insert_document(self, document: Dict[str, Any], document_id: Optional[str] = None) -> Dict[str, Any]:
        client, _, index_name, _ = self.init()
        cleaned = self.validate_and_clean_document(document)
        if document_id:
            return client.index(index=index_name, id=document_id, body=cleaned)
        return client.index(index=index_name, body=cleaned)

    @staticmethod
    def build_stale_segments_query(episode_id: str, keep_segment_ids: Sequence[str]) -> Dict[str, Any]:
        """Segments of an episode that are not among keep_segment_ids (left over from an earlier, longer transcript)."""
        return {
            "query": {
                "bool": {
                    "filter": [{"term": {"document_type": "segment"}}, {"term": {"episode_id": episode_id}}],
                    "must_not": [{"terms": {"segment_id": list(keep_segment_ids)}}],
                }
            }
        }

    def delete_stale_segments(self, episode_id: str, keep_segment_ids: Sequence[str]) -> int:
        """Delete the episode's segments that the new transcript no longer has. Returns how many."""
        client, _, index_name, _ = self.init()
        response = client.delete_by_query(
            index=index_name,
            body=self.build_stale_segments_query(episode_id, keep_segment_ids),
            refresh=True,
            conflicts="proceed",
        )
        return int(response.get("deleted", 0))

    def build_segment_documents(self, episode: Episode) -> List[Dict[str, Any]]:
        docs: List[Dict[str, Any]] = []
        episode_block = episode.to_ui_document()["episode"]
        podcast_name = episode.podcast.podcast_name if episode.podcast else ""
        episode_title = (episode.metadata.title or episode.metadata.display_name) if episode.metadata else ""
        for index, segment in enumerate(episode.content.segments):
            segment_id = segment.segment_id or f"{episode.episode_id}:{index}"
            segment.segment_id = segment_id
            docs.append(
                {
                    "document_type": "segment",
                    "episode_id": episode.episode_id,
                    "segment_id": segment_id,
                    "podcast_name": podcast_name,
                    "episode_title": episode_title,
                    "text_current": segment.active_text(),
                    "text_original": segment.text_original,
                    "updated": segment.updated,
                    "updated_by": segment.updated_by,
                    "updated_at": segment.updated_at or None,
                    "start": segment.start,
                    "end": segment.end,
                    "speaker": segment.speaker,
                    "embedding": segment.embedding,
                    "episode": episode_block,
                    "summary": dataclass_to_dict(episode.summary),
                }
            )
        return docs

    def build_segment_search_body(
        self,
        embedding: Sequence[float],
        *,
        top_n: int = 5,
        podcast_name: Optional[str] = None,
        episode_id: Optional[str] = None,
        episode_title: Optional[str] = None,
        podcast_names: Optional[Sequence[str]] = None,
    ) -> Dict[str, Any]:
        """
        Build the k-NN request body for transcript segment retrieval.

        document_type is always constrained so episode-level documents, which
        carry no embedding, cannot appear among the results. Filters are passed
        inside the knn clause so OpenSearch pre-filters rather than discarding
        matches after the fact, which would silently return fewer than top_n.
        """
        filters: List[Dict[str, Any]] = [{"term": {"document_type": "segment"}}]
        if podcast_name:
            filters.append({"term": {"podcast_name": podcast_name}})
        if episode_id:
            filters.append({"term": {"episode_id": episode_id}})
        if episode_title:
            filters.append({"term": {"episode_title": episode_title}})
        if podcast_names is not None:
            filters.append({"terms": {"podcast_name": sorted(podcast_names)}})

        knn: Dict[str, Any] = {"vector": list(embedding), "k": top_n}
        knn["filter"] = {"bool": {"filter": filters}}

        return {
            "size": top_n,
            "query": {"knn": {"embedding": knn}},
            "_source": [
                "segment_id",
                "episode_id",
                "podcast_name",
                "episode_title",
                "speaker",
                "start",
                "end",
                "text_current",
                "text_original",
            ],
        }

    def search_segments(
        self,
        embedding: Sequence[float],
        *,
        top_n: int = 5,
        podcast_name: Optional[str] = None,
        episode_id: Optional[str] = None,
        episode_title: Optional[str] = None,
        podcast_names: Optional[Sequence[str]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Find transcript segments semantically closest to an embedded question.

        Args:
            embedding: question vector, from EmbeddingService.embed_question
            top_n: maximum segments to return
            podcast_name: restrict to one podcast
            episode_id: restrict to one episode by stable id
            episode_title: restrict to one episode by title
            podcast_names: restrict to these podcasts (the ones the person may see)

        Returns:
            Segments ordered most relevant first, each with speaker, start,
            end and text alongside its identifiers and relevance score.
        """
        client, _, index_name, _ = self.init()
        body = self.build_segment_search_body(
            embedding,
            top_n=top_n,
            podcast_name=podcast_name,
            episode_id=episode_id,
            episode_title=episode_title,
            podcast_names=podcast_names,
        )
        response = client.search(index=index_name, body=body)
        return [self._segment_hit_to_result(hit) for hit in response.get("hits", {}).get("hits", [])]

    def _segment_hit_to_result(self, hit: Dict[str, Any]) -> Dict[str, Any]:
        source = hit.get("_source", {})
        return {
            "segment_id": source.get("segment_id", ""),
            "episode_id": source.get("episode_id", ""),
            "podcast_name": source.get("podcast_name", ""),
            "episode_title": source.get("episode_title", ""),
            "speaker": source.get("speaker", ""),
            "start": source.get("start", 0.0),
            "end": source.get("end", 0.0),
            "text": source.get("text_current") or source.get("text_original") or "",
            "score": hit.get("_score", 0.0),
        }

    def batch_index_documents(self, documents: Sequence[Dict[str, Any]]) -> int:
        if not documents:
            return 0

        client, _, index_name, _ = self.init()
        from opensearchpy.helpers import bulk

        actions = [
            {
                "_index": index_name,
                "_id": document.get("segment_id") or document.get("episode_id"),
                "_source": document,
            }
            for document in documents
        ]
        bulk(client, actions, refresh=False)
        return len(actions)


open_search_service = OpenSearchService()
