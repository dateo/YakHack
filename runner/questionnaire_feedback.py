"""
Questionnaire answers in the chat (#85, slice 4).

Free-text answers are embedded with the same model and normalisation as transcript
segments (runner/embedding.py) and kept in their own index,
yakhack-questionnaire-feedback: one document per answered free-text question. They
carry the podcast, the episode (when the questionnaire asks about episodes), the
questionnaire and the question, but not who answered: the chat names nobody.

The chat searches them next to the transcript and only in the questionnaires the
person may see results of: reviewers and above every questionnaire of their
podcasts, viewers only those whose results are published (the same rule as
GET /questionnaires/{id}/results). Passages from here are marked as questionnaire
answers, never as something said in an episode.
"""

from __future__ import annotations

import hashlib
from typing import Any, Callable, Dict, List, Optional, Sequence

from logger import logger
from runner.podcast_admin import AdminUnavailableError, _default_client, _is_missing

FEEDBACK_INDEX = "yakhack-questionnaire-feedback"
FEEDBACK_TOP_N = 3  # questionnaire answers per chat question, next to the transcript passages
KIND = "questionnaire_answer"


def index_body(dimension: int) -> Dict[str, Any]:
    return {
        "settings": {"index": {"knn": True, "number_of_shards": 1, "number_of_replicas": 0}},
        "mappings": {
            "properties": {
                "feedback_id": {"type": "keyword"},
                "answer_id": {"type": "keyword"},
                "questionnaire_id": {"type": "keyword"},
                "questionnaire_title": {"type": "keyword"},
                "version": {"type": "integer"},
                "question_id": {"type": "keyword"},
                "question": {"type": "text"},
                "podcast_name": {"type": "keyword"},
                "episode_id": {"type": "keyword"},
                "text": {"type": "text"},
                "answered_at": {"type": "date"},
                # the same space as the transcript segments (runner/opensearch_service.py)
                "embedding": {"type": "knn_vector", "dimension": dimension,
                              "method": {"name": "hnsw", "engine": "faiss", "space_type": "innerproduct"}},
            }
        },
    }


def feedback_docs(questionnaire: Dict[str, Any], answer: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The free-text answers of one answer, one document each, without the respondent."""
    questions = {q["question_id"]: q for q in questionnaire.get("questions", []) if q.get("kind") == "text"}
    docs = []
    for qid, value in (answer.get("values") or {}).items():
        if qid not in questions or not isinstance(value, str) or not value.strip():
            continue
        docs.append({
            "feedback_id": hashlib.sha256(f"{answer['answer_id']}\x1f{qid}".encode()).hexdigest()[:24],
            "answer_id": answer["answer_id"],
            "questionnaire_id": questionnaire["questionnaire_id"],
            "questionnaire_title": questionnaire.get("title", ""),
            "version": answer.get("version"),
            "question_id": qid,
            "question": questions[qid]["text"],
            "podcast_name": questionnaire["podcast_name"],
            "episode_id": answer.get("episode_id"),
            "text": value.strip(),
            "answered_at": answer.get("answered_at"),
        })
    return docs


def search_body(embedding: Sequence[float], questionnaire_ids: Sequence[str], *, top_n: int = FEEDBACK_TOP_N,
                podcast_name: Optional[str] = None, episode_id: Optional[str] = None) -> Dict[str, Any]:
    filters: List[Dict[str, Any]] = [{"terms": {"questionnaire_id": sorted(questionnaire_ids)}}]
    if podcast_name:
        filters.append({"term": {"podcast_name": podcast_name}})
    if episode_id:
        filters.append({"term": {"episode_id": episode_id}})
    return {
        "size": top_n,
        "query": {"knn": {"embedding": {"vector": list(embedding), "k": top_n, "filter": {"bool": {"filter": filters}}}}},
        "_source": {"excludes": ["embedding"]},
    }


def as_passage(hit: Dict[str, Any]) -> Dict[str, Any]:
    """A search hit in the shape of a transcript passage, marked as a questionnaire answer."""
    s = hit.get("_source", {})
    return {
        "kind": KIND,
        "segment_id": f"feedback:{s.get('feedback_id', '')}",
        "podcast_name": s.get("podcast_name", ""),
        "episode_id": s.get("episode_id") or "",
        "episode_title": "",
        "speaker": "",
        "start": 0.0,
        "end": 0.0,
        "text": s.get("text", ""),
        "question": s.get("question", ""),
        "questionnaire_id": s.get("questionnaire_id", ""),
        "questionnaire_title": s.get("questionnaire_title", ""),
        "score": hit.get("_score", 0.0),
    }


def merge(segments: Sequence[Dict[str, Any]], feedback: Sequence[Dict[str, Any]], top_n: int) -> List[Dict[str, Any]]:
    """
    Transcript passages and questionnaire answers, most relevant first, at most top_n.
    Both are scored in the same embedding space (inner product of unit vectors), so their
    scores compare. The best transcript passage always stays, so the transcript is never
    pushed out by feedback alone.
    """
    combined = sorted([*segments, *feedback], key=lambda p: float(p.get("score") or 0.0), reverse=True)[:top_n]
    if segments and not any(p.get("kind") != KIND for p in combined):
        combined = [segments[0], *combined[: top_n - 1]]
    return combined


class QuestionnaireFeedback:
    """Index, remove and search questionnaire answers for the chat."""

    def __init__(self, client_factory: Callable[[], Any] = _default_client, *, index: str = FEEDBACK_INDEX,
                 encode: Optional[Callable[[Sequence[str]], List[List[float]]]] = None,
                 dimension: Optional[Callable[[], int]] = None) -> None:
        self.client_factory = client_factory
        self.index = index
        self._encode = encode
        self._dimension = dimension
        self._index_ready = False

    def encode(self, texts: Sequence[str]) -> List[List[float]]:
        if self._encode is None:
            from runner.embedding import EmbeddingService

            service = EmbeddingService()
            self._encode, self._dimension = service.encode_texts, service.dimension
        return self._encode(texts)

    def _client(self, create: bool = True) -> Any:
        try:
            client = self.client_factory()
        except Exception as exc:
            raise AdminUnavailableError(str(exc)) from exc
        if create and not self._index_ready:
            try:
                if not client.indices.exists(index=self.index):
                    if self._dimension is None:
                        self.encode([])
                    client.indices.create(index=self.index, body=index_body(self._dimension()))
                self._index_ready = True
            except AdminUnavailableError:
                raise
            except Exception as exc:
                raise AdminUnavailableError(str(exc)) from exc
        return client

    def put(self, questionnaire: Dict[str, Any], answer: Dict[str, Any]) -> int:
        """Replace the chat documents of one answer; the number indexed."""
        docs = feedback_docs(questionnaire, answer)
        self.remove(answer_id=answer["answer_id"])
        if not docs:
            return 0
        vectors = self.encode([f"{d['question']}\n{d['text']}" for d in docs])
        client = self._client()
        try:
            for doc, vector in zip(docs, vectors):
                client.index(index=self.index, id=doc["feedback_id"], body={**doc, "embedding": vector}, refresh=True)
        except Exception as exc:
            raise AdminUnavailableError(str(exc)) from exc
        return len(docs)

    def remove(self, *, answer_id: Optional[str] = None, questionnaire_id: Optional[str] = None) -> int:
        """Delete the documents of an answer or of a whole questionnaire."""
        field, value = ("answer_id", answer_id) if answer_id else ("questionnaire_id", questionnaire_id)
        if not value:
            return 0
        client = self._client(create=False)
        try:
            result = client.delete_by_query(index=self.index, body={"query": {"term": {field: value}}}, refresh=True)
        except Exception as exc:
            if _is_missing(exc):
                return 0
            raise AdminUnavailableError(str(exc)) from exc
        return int(result.get("deleted", 0))

    def search(self, embedding: Sequence[float], questionnaire_ids: Sequence[str], *, top_n: int = FEEDBACK_TOP_N,
               podcast_name: Optional[str] = None, episode_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """Questionnaire answers closest to the question, as passages; empty when none may be used."""
        if not questionnaire_ids:
            return []
        client = self._client(create=False)
        body = search_body(embedding, questionnaire_ids, top_n=top_n, podcast_name=podcast_name, episode_id=episode_id)
        try:
            response = client.search(index=self.index, body=body)
        except Exception as exc:
            if _is_missing(exc):
                return []
            logger.warning(f" [CHAT] Questionnaire answers could not be searched: {exc}")
            return []
        return [as_passage(h) for h in response.get("hits", {}).get("hits", [])]


def rebuild(questionnaires: Any, answers: Any, feedback: QuestionnaireFeedback) -> Dict[str, int]:
    """
    Index the free-text answers of every questionnaire again, each with the questions of
    the version it answered. For answers stored before the chat used them (slice 4), and
    after the index was lost. Replaces what is there; safe to run more than once.
    """
    done = {"questionnaires": 0, "answers": 0, "indexed": 0}
    for summary in questionnaires.list():
        questionnaire = questionnaires.get(summary["questionnaire_id"])
        versions = {questionnaire.get("version", 1): questionnaire.get("questions", []),
                    **{v["version"]: v["questions"] for v in questionnaire.get("versions", [])}}
        counted = False
        for number, count in sorted((questionnaire.get("answers") or {}).items()):
            questions = versions.get(int(number))
            if not count or questions is None:
                continue
            as_answered = {**questionnaire, "questions": questions}
            for answer in answers.answers_of(questionnaire["questionnaire_id"], int(number)):
                done["indexed"] += feedback.put(as_answered, answer)
                done["answers"] += 1
                counted = True
        done["questionnaires"] += counted
    logger.info(f" [QUESTIONNAIRES] Chat index rebuilt: {done}")
    return done


_store: Optional[QuestionnaireFeedback] = None


def get_questionnaire_feedback() -> QuestionnaireFeedback:
    global _store
    if _store is None:
        _store = QuestionnaireFeedback()
    return _store
