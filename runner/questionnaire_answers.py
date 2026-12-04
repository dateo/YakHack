"""
Answers to questionnaires (#85, slice 2).

Only signed-in YakHack users who may see the questionnaire's podcast answer (decided
2026-12-02). Each person has one answer per questionnaire version, and per episode
when the questionnaire is limited to episodes; answering again replaces it. Every
answer is stored with the version it answered, its time and who answered.

Answers live in the OpenSearch index yakhack-questionnaire-answers. The counts per
version come from there, so the questionnaire knows when its questions are answered
and a change must start a new version (runner/questionnaires.py).
"""

from __future__ import annotations

import hashlib
from typing import Any, Callable, Dict, Iterable, List, Optional

from logger import logger
from runner.analysis import utc_now
from runner.podcast_admin import AdminUnavailableError, _default_client, _is_missing
from runner.questionnaires import QuestionnaireValidationError

ANSWER_INDEX = "yakhack-questionnaire-answers"
ANSWER_INDEX_BODY = {
    "mappings": {
        "properties": {
            "answer_id": {"type": "keyword"},
            "questionnaire_id": {"type": "keyword"},
            "podcast_name": {"type": "keyword"},
            "version": {"type": "integer"},
            "episode_id": {"type": "keyword"},
            "respondent": {"type": "keyword"},
            "answered_at": {"type": "date"},
            "values": {"type": "object", "enabled": False},
        }
    }
}
MAX_ANSWER_TEXT = 4000
MAX_COUNTED = 10000  # questionnaires per counting request
MAX_ANSWERS = 10000  # answers read for results and exports


def validate_values(questions: List[Dict[str, Any]], raw: Any) -> Dict[str, Any]:
    """
    The answers to one version's questions, keyed by question_id. Empty answers are
    left out; a required question must be answered.
    """
    if not isinstance(raw, dict):
        raise QuestionnaireValidationError("values must be an object of question_id to answer.")
    known = {q["question_id"] for q in questions}
    unknown = sorted(set(raw) - known)
    if unknown:
        raise QuestionnaireValidationError(
            f"No question {unknown[0]} in this version of the questionnaire. Reload it and answer again.")
    values: Dict[str, Any] = {}
    for number, q in enumerate(questions, 1):
        value = raw.get(q["question_id"])
        where = f"Question {number} ({q['text'][:60]})"
        kind = q["kind"]
        if kind == "text":
            if value is not None and not isinstance(value, str):
                raise QuestionnaireValidationError(f"{where}: the answer must be text.")
            value = (value or "").strip()
            if len(value) > MAX_ANSWER_TEXT:
                raise QuestionnaireValidationError(f"{where}: the answer is longer than {MAX_ANSWER_TEXT} characters.")
            empty = not value
        elif kind == "single":
            if value is not None and value not in q["options"]:
                raise QuestionnaireValidationError(f"{where}: choose one of the options.")
            empty = value is None
        elif kind == "multiple":
            if value is None:
                value = []
            if not isinstance(value, list) or any(v not in q["options"] for v in value):
                raise QuestionnaireValidationError(f"{where}: choose from the options.")
            value = [o for o in q["options"] if o in value]  # the questionnaire's order, each once
            empty = not value
        else:  # scale
            if value is not None and (isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 5):
                raise QuestionnaireValidationError(f"{where}: choose a number from 1 to 5.")
            empty = value is None
        if empty:
            if q.get("required"):
                raise QuestionnaireValidationError(f"{where} needs an answer.")
            continue
        values[q["question_id"]] = value
    if not values:
        raise QuestionnaireValidationError("The answer is empty.")
    return values


def check_episode(questionnaire: Dict[str, Any], episode_id: Optional[str]) -> Optional[str]:
    """A questionnaire limited to episodes is answered for one of them; others for the whole podcast."""
    allowed = questionnaire.get("episode_ids") or []
    episode_id = (episode_id or "").strip() or None
    if allowed and episode_id not in allowed:
        raise QuestionnaireValidationError("Choose the recording you answer about." if not episode_id
                                           else f"Recording {episode_id} is not one this questionnaire asks about.")
    if not allowed and episode_id:
        raise QuestionnaireValidationError("This questionnaire is about the whole project, not one recording.")
    return episode_id


def answer_id(questionnaire_id: str, version: int, respondent: str, episode_id: Optional[str]) -> str:
    """One answer per person, version and episode: answering again replaces it."""
    key = "\x1f".join([questionnaire_id, str(version), respondent, episode_id or ""])
    return f"a{hashlib.sha256(key.encode()).hexdigest()[:24]}"


class QuestionnaireAnswers:
    """Store, read, withdraw and count answers."""

    def __init__(self, client_factory: Callable[[], Any] = _default_client, *, index: str = ANSWER_INDEX,
                 now: Callable[[], str] = utc_now) -> None:
        self.client_factory = client_factory
        self.index = index
        self.now = now
        self._index_ready = False

    def _client(self) -> Any:
        try:
            client = self.client_factory()
        except Exception as exc:
            logger.error(f" [QUESTIONNAIRES] Could not create OpenSearch client: {exc}")
            raise AdminUnavailableError(str(exc)) from exc
        if not self._index_ready:
            try:
                if not client.indices.exists(index=self.index):
                    client.indices.create(index=self.index, body=ANSWER_INDEX_BODY)
                self._index_ready = True
            except Exception as exc:
                raise AdminUnavailableError(str(exc)) from exc
        return client

    def save(self, questionnaire: Dict[str, Any], respondent: str, episode_id: Optional[str], raw: Any) -> Dict[str, Any]:
        """Validate against the current version and store (or replace) the person's answer."""
        episode_id = check_episode(questionnaire, episode_id)
        version = questionnaire.get("version", 1)
        doc = {
            "answer_id": answer_id(questionnaire["questionnaire_id"], version, respondent, episode_id),
            "questionnaire_id": questionnaire["questionnaire_id"],
            "podcast_name": questionnaire["podcast_name"],
            "version": version,
            "episode_id": episode_id,
            "respondent": respondent,
            "answered_at": self.now(),
            "values": validate_values(questionnaire.get("questions", []), raw),
        }
        client = self._client()
        try:
            client.index(index=self.index, id=doc["answer_id"], body=doc, refresh=True)
        except Exception as exc:
            raise AdminUnavailableError(str(exc)) from exc
        return doc

    def own(self, questionnaire: Dict[str, Any], respondent: str, episode_id: Optional[str]) -> Optional[Dict[str, Any]]:
        """The person's answer to the current version, or None."""
        episode_id = (episode_id or "").strip() or None
        key = answer_id(questionnaire["questionnaire_id"], questionnaire.get("version", 1), respondent, episode_id)
        client = self._client()
        try:
            return client.get(index=self.index, id=key)["_source"]
        except Exception as exc:
            if _is_missing(exc):
                return None
            raise AdminUnavailableError(str(exc)) from exc

    def withdraw(self, questionnaire: Dict[str, Any], respondent: str, episode_id: Optional[str]) -> bool:
        """Delete the person's answer to the current version; False when there was none."""
        if self.own(questionnaire, respondent, episode_id) is None:
            return False
        key = answer_id(questionnaire["questionnaire_id"], questionnaire.get("version", 1), respondent,
                        (episode_id or "").strip() or None)
        client = self._client()
        try:
            client.delete(index=self.index, id=key, refresh=True)
        except Exception as exc:
            if _is_missing(exc):
                return False
            raise AdminUnavailableError(str(exc)) from exc
        return True

    def answers_of(self, questionnaire_id: str, version: int, episode_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """Every answer to one version (optionally one episode), oldest first."""
        filters: List[Dict[str, Any]] = [{"term": {"questionnaire_id": questionnaire_id}}, {"term": {"version": version}}]
        if episode_id:
            filters.append({"term": {"episode_id": episode_id}})
        body = {"size": MAX_ANSWERS, "query": {"bool": {"filter": filters}}, "sort": [{"answered_at": "asc"}]}
        client = self._client()
        try:
            result = client.search(index=self.index, body=body)
        except Exception as exc:
            if _is_missing(exc):
                return []
            raise AdminUnavailableError(str(exc)) from exc
        return [h["_source"] for h in result.get("hits", {}).get("hits", [])]

    def counts(self, questionnaire_ids: Iterable[str]) -> Dict[str, Dict[str, int]]:
        """Answers per questionnaire and version: {"qn…": {"1": 12, "2": 3}}."""
        ids = sorted(set(questionnaire_ids))
        if not ids:
            return {}
        body = {
            "size": 0,
            "query": {"terms": {"questionnaire_id": ids}},
            "aggs": {"q": {"terms": {"field": "questionnaire_id", "size": MAX_COUNTED},
                           "aggs": {"v": {"terms": {"field": "version", "size": 1000}}}}},
        }
        client = self._client()
        try:
            result = client.search(index=self.index, body=body)
        except Exception as exc:
            if _is_missing(exc):
                return {}
            raise AdminUnavailableError(str(exc)) from exc
        return {b["key"]: {str(v["key"]): v["doc_count"] for v in b["v"]["buckets"]}
                for b in result.get("aggregations", {}).get("q", {}).get("buckets", [])}

    def delete_questionnaire(self, questionnaire_id: str) -> int:
        """Remove every answer of a deleted questionnaire; the number removed."""
        client = self._client()
        try:
            result = client.delete_by_query(index=self.index, body={"query": {"term": {"questionnaire_id": questionnaire_id}}},
                                            refresh=True)
        except Exception as exc:
            if _is_missing(exc):
                return 0
            raise AdminUnavailableError(str(exc)) from exc
        return int(result.get("deleted", 0))


_store: Optional[QuestionnaireAnswers] = None


def get_questionnaire_answers() -> QuestionnaireAnswers:
    global _store
    if _store is None:
        _store = QuestionnaireAnswers()
    return _store
