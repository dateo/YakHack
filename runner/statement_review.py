"""
Review of summary statements (#53, slice 5): people decide on what the summary claims.

Each statement of an episode's summary (#51) can be

    accepted   it says what its passages say
    corrected  the claim is right, but other passages show it (the reviewer names them)
    rejected   it is wrong or not supported (a reason is required)

with who decided and when. Rejected statements stay in the summary, marked, so the
record stays visible. A new decision replaces the earlier one, which is kept in the
review's history. Each review stores the statement's text: when the summary is
written again, a review whose text no longer matches is shown as outdated instead of
being attached to another sentence.

Storage: OpenSearch index yakhack-statement-reviews, one document per episode and
statement number. Pure functions here; storage in StatementReviews.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional, Sequence

from runner.podcast_admin import AdminUnavailableError, _default_client, _is_missing

REVIEWS_INDEX = "yakhack-statement-reviews"
REVIEWS_INDEX_BODY = {"mappings": {"properties": {
    "episode_id": {"type": "keyword"}, "index": {"type": "integer"}, "verdict": {"type": "keyword"},
    "reviewer": {"type": "keyword"}, "reviewed_at": {"type": "date"},
    "history": {"type": "object", "enabled": False}, "segment_indices": {"type": "integer"},
}}}
VERDICTS = ("accepted", "corrected", "rejected")
MAX_PASSAGES = 10


class StatementReviewError(ValueError):
    pass


def validate(verdict: Any, reason: Any, segment_indices: Any, segment_count: int) -> Dict[str, Any]:
    """A rejection needs a reason; a correction names 1–10 other passages of the episode, and why."""
    verdict = str(verdict or "")
    if verdict not in VERDICTS:
        raise StatementReviewError(f"verdict must be one of {', '.join(VERDICTS)}.")
    reason = str(reason or "").strip()[:1000]
    if verdict in ("rejected", "corrected") and not reason:
        raise StatementReviewError(f"A{' rejection' if verdict == 'rejected' else ' correction'} needs a reason.")
    indices: List[int] = []
    if verdict == "corrected":
        try:
            indices = sorted({int(i) for i in segment_indices or []})
        except (TypeError, ValueError):
            raise StatementReviewError("segment_indices must be passage numbers.")
        if not 1 <= len(indices) <= MAX_PASSAGES:
            raise StatementReviewError(f"A correction names 1 to {MAX_PASSAGES} passages that show the claim.")
        if any(i < 0 or i >= segment_count for i in indices):
            raise StatementReviewError("A passage number is outside this recording's transcript.")
    return {"verdict": verdict, "reason": reason, "segment_indices": indices}


def review_doc(episode_id: str, index: int, statement_text: str, decision: Dict[str, Any], reviewer: str, now: str,
               previous: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    history = list((previous or {}).get("history", []))
    if previous:
        history.append({k: previous.get(k) for k in ("verdict", "reason", "segment_indices", "reviewer", "reviewed_at",
                                                      "statement_text")})
    return {"episode_id": episode_id, "index": index, "statement_text": statement_text, **decision,
            "reviewer": reviewer, "reviewed_at": now, "history": history}


def attach(statements: Sequence[Dict[str, Any]], reviews: Dict[int, Dict[str, Any]],
           segments: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    The statements with their review. A review of an earlier wording is marked outdated.
    A correction carries the passages it names, as the statements' own evidence does.
    """
    out = []
    for i, statement in enumerate(statements):
        review = reviews.get(i)
        if review:
            review = {**review, "outdated": review.get("statement_text") != statement.get("text")}
            if review.get("verdict") == "corrected":
                review["passages"] = [
                    {"segment_index": j, "segment_id": segments[j].get("segment_id"), "start": segments[j].get("start"),
                     "speaker": segments[j].get("speaker"), "text": segments[j].get("text")}
                    for j in review.get("segment_indices", []) if 0 <= j < len(segments)]
        out.append({**statement, "review": review})
    return out


class StatementReviews:
    """Reviews in OpenSearch; the client factory is injectable for tests."""

    def __init__(self, client_factory: Callable[[], Any] = _default_client, *, index: str = REVIEWS_INDEX) -> None:
        self.client_factory = client_factory
        self.index = index
        self._ready = False

    def _client(self) -> Any:
        try:
            client = self.client_factory()
            if not self._ready:
                if not client.indices.exists(index=self.index):
                    client.indices.create(index=self.index, body=REVIEWS_INDEX_BODY)
                self._ready = True
            return client
        except Exception as exc:
            raise AdminUnavailableError(str(exc)) from exc

    def for_episode(self, episode_id: str) -> Dict[int, Dict[str, Any]]:
        try:
            result = self._client().search(index=self.index, body={
                "size": 1000, "query": {"bool": {"filter": [{"term": {"episode_id": episode_id}}]}}})
        except AdminUnavailableError:
            raise
        except Exception as exc:
            if _is_missing(exc):
                return {}
            raise AdminUnavailableError(str(exc)) from exc
        return {h["_source"]["index"]: h["_source"] for h in result.get("hits", {}).get("hits", [])}

    def put(self, doc: Dict[str, Any]) -> None:
        try:
            self._client().index(index=self.index, id=f"{doc['episode_id']}:{doc['index']}", body=doc, refresh=True)
        except AdminUnavailableError:
            raise
        except Exception as exc:
            raise AdminUnavailableError(str(exc)) from exc


_reviews: Optional[StatementReviews] = None


def get_statement_reviews() -> StatementReviews:
    global _reviews
    if _reviews is None:
        _reviews = StatementReviews()
    return _reviews
