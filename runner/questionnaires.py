"""
Questionnaires per podcast (#85, slice 1).

A questionnaire belongs to one podcast and, through it, to the podcast's teams; it
may be limited to some of the podcast's episodes. It has a title, a description
and questions of four kinds: free text, single choice, multiple choice and a 1-5
scale.

Questions stay editable until the first answer arrives (the answers and their counts
per version live in runner/questionnaire_answers.py and are filled into ``answers`` on
every read). After that, changing them archives the answered questions
under their version number and starts the next version, so every answer names the
questions it answered.

Questionnaires live in the OpenSearch index yakhack-questionnaires, one document
each. Saves carry the revision the editor started from; a save based on an older
revision is refused (409). Validation is pure; Questionnaires adds storage through
an injectable client factory, like runner/analysis.py.
"""

from __future__ import annotations

import copy
import uuid
from typing import Any, Callable, Dict, Iterable, List, Optional

from logger import logger
from runner.analysis import utc_now
from runner.podcast_admin import (
    AdminUnavailableError,
    PodcastConflictError,
    PodcastNotFoundError,
    PodcastValidationError,
    _default_client,
    _is_missing,
)

QUESTIONNAIRE_INDEX = "yakhack-questionnaires"
QUESTIONNAIRE_INDEX_BODY = {
    "mappings": {
        "properties": {
            "questionnaire_id": {"type": "keyword"},
            "podcast_name": {"type": "keyword"},
            "episode_ids": {"type": "keyword"},
            "title": {"type": "text"},
            "created_at": {"type": "date"},
            "updated_at": {"type": "date"},
            # read whole, never searched
            "questions": {"type": "object", "enabled": False},
            "versions": {"type": "object", "enabled": False},
            "answers": {"type": "object", "enabled": False},
            "history": {"type": "object", "enabled": False},
        }
    }
}
LIMIT = 1000

KINDS = ("text", "single", "multiple", "scale")
MAX_QUESTIONS = 50
MAX_OPTIONS = 20
MAX_EPISODES = 200
MAX_TEXT = {"title": 200, "description": 4000, "text": 1000, "option": 200, "label": 60}


class QuestionnaireValidationError(PodcastValidationError):
    """Invalid questionnaire data (HTTP 400)."""


class QuestionnaireConflictError(PodcastConflictError):
    """Saved on an outdated revision (HTTP 409)."""


class QuestionnaireNotFoundError(PodcastNotFoundError):
    """No such questionnaire, or one of another team (HTTP 404)."""


def _text(raw: Any, field: str, limit_key: str, *, required: bool = False, where: str = "") -> str:
    value = raw.strip() if isinstance(raw, str) else ("" if raw is None else None)
    if value is None:
        raise QuestionnaireValidationError(f"{where}{field} must be text.")
    if required and not value:
        raise QuestionnaireValidationError(f"{where}{field} is missing.")
    if len(value) > MAX_TEXT[limit_key]:
        raise QuestionnaireValidationError(f"{where}{field} is longer than {MAX_TEXT[limit_key]} characters.")
    return value


def validate_question(raw: Any, number: int) -> Dict[str, Any]:
    """One question; ``question_id`` is kept when given, so answers stay attached across edits."""
    where = f"Question {number}: "
    if not isinstance(raw, dict):
        raise QuestionnaireValidationError(f"{where}must be an object.")
    kind = raw.get("kind")
    if kind not in KINDS:
        raise QuestionnaireValidationError(f"{where}kind must be one of {', '.join(KINDS)}.")
    question: Dict[str, Any] = {
        "question_id": str(raw.get("question_id") or f"q{uuid.uuid4().hex[:8]}"),
        "text": _text(raw.get("text"), "the question", "text", required=True, where=where),
        "kind": kind,
        "required": bool(raw.get("required", False)),
    }
    if len(question["question_id"]) > 40:
        raise QuestionnaireValidationError(f"{where}question_id is too long.")
    if kind in ("single", "multiple"):
        options = raw.get("options")
        if not isinstance(options, list):
            raise QuestionnaireValidationError(f"{where}a choice needs a list of options.")
        cleaned = [_text(o, "an option", "option", required=True, where=where) for o in options]
        if not 2 <= len(cleaned) <= MAX_OPTIONS:
            raise QuestionnaireValidationError(f"{where}a choice needs 2 to {MAX_OPTIONS} options.")
        if len({o.lower() for o in cleaned}) != len(cleaned):
            raise QuestionnaireValidationError(f"{where}two options are the same.")
        question["options"] = cleaned
    if kind == "scale":
        # always 1 to 5; the labels name the ends ("not at all", "very much")
        question["low_label"] = _text(raw.get("low_label"), "low_label", "label", where=where)
        question["high_label"] = _text(raw.get("high_label"), "high_label", "label", where=where)
    return question


def validate_questions(raw: Any) -> List[Dict[str, Any]]:
    if not isinstance(raw, list):
        raise QuestionnaireValidationError("questions must be a list.")
    if len(raw) > MAX_QUESTIONS:
        raise QuestionnaireValidationError(f"A questionnaire has at most {MAX_QUESTIONS} questions.")
    questions = [validate_question(q, i + 1) for i, q in enumerate(raw)]
    ids = [q["question_id"] for q in questions]
    if len(set(ids)) != len(ids):
        raise QuestionnaireValidationError("Two questions have the same question_id.")
    return questions


def validate_episode_ids(raw: Any) -> List[str]:
    if raw is None:
        return []
    if not isinstance(raw, list) or not all(isinstance(e, str) and e.strip() for e in raw):
        raise QuestionnaireValidationError("episode_ids must be a list of recording ids.")
    if len(raw) > MAX_EPISODES:
        raise QuestionnaireValidationError(f"A questionnaire names at most {MAX_EPISODES} recordings.")
    return sorted({e.strip() for e in raw})


def summary_of(doc: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "questionnaire_id": doc["questionnaire_id"], "podcast_name": doc["podcast_name"],
        "episode_ids": doc.get("episode_ids", []), "title": doc.get("title"),
        "description": doc.get("description", ""), "questions": len(doc.get("questions", [])),
        "version": doc.get("version", 1), "answers": sum((doc.get("answers") or {}).values()),
        "results_published": bool(doc.get("results_published")),
        "updated_at": doc.get("updated_at"), "revision": doc.get("revision", 0),
    }


class Questionnaires:
    """Create, edit, version and delete questionnaires."""

    def __init__(self, client_factory: Callable[[], Any] = _default_client, *, index: str = QUESTIONNAIRE_INDEX,
                 now: Callable[[], str] = utc_now,
                 count_answers: Optional[Callable[[Iterable[str]], Dict[str, Dict[str, int]]]] = None) -> None:
        """count_answers: answers per questionnaire and version; without it the stored ``answers`` count."""
        self.client_factory = client_factory
        self.index = index
        self.now = now
        self.count_answers = count_answers
        self._index_ready = False

    def _with_counts(self, docs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        if self.count_answers is not None and docs:
            counts = self.count_answers([d["questionnaire_id"] for d in docs])
            for d in docs:
                d["answers"] = counts.get(d["questionnaire_id"], {})
        return docs

    def _client(self) -> Any:
        try:
            client = self.client_factory()
        except Exception as exc:
            logger.error(f" [QUESTIONNAIRES] Could not create OpenSearch client: {exc}")
            raise AdminUnavailableError(str(exc)) from exc
        if not self._index_ready:
            try:
                if not client.indices.exists(index=self.index):
                    client.indices.create(index=self.index, body=QUESTIONNAIRE_INDEX_BODY)
                self._index_ready = True
            except Exception as exc:
                raise AdminUnavailableError(str(exc)) from exc
        return client

    # reading

    def list(self, podcast_name: Optional[str] = None, visible_podcasts: Optional[set] = None) -> List[Dict[str, Any]]:
        """Summaries, newest change first; only podcasts the person may see."""
        from runner.access import is_visible

        client = self._client()
        query: Dict[str, Any] = {"term": {"podcast_name": podcast_name}} if podcast_name else {"match_all": {}}
        try:
            hits = client.search(index=self.index, body={"size": LIMIT, "query": query})
        except Exception as exc:
            if _is_missing(exc):
                return []
            raise AdminUnavailableError(str(exc)) from exc
        docs = [h["_source"] for h in hits.get("hits", {}).get("hits", [])]
        docs = self._with_counts([d for d in docs if is_visible(d.get("podcast_name"), visible_podcasts)
                                  and (not podcast_name or d.get("podcast_name") == podcast_name)])
        shown = [summary_of(d) for d in docs]
        return sorted(shown, key=lambda d: d.get("updated_at") or "", reverse=True)

    def get(self, questionnaire_id: str, visible_podcasts: Optional[set] = None) -> Dict[str, Any]:
        from runner.access import is_visible

        client = self._client()
        try:
            doc = client.get(index=self.index, id=questionnaire_id)["_source"]
        except Exception as exc:
            if _is_missing(exc):
                raise QuestionnaireNotFoundError(f"No questionnaire {questionnaire_id}.")
            raise AdminUnavailableError(str(exc)) from exc
        if not is_visible(doc.get("podcast_name"), visible_podcasts):
            raise QuestionnaireNotFoundError(f"No questionnaire {questionnaire_id}.")
        return self._with_counts([doc])[0]

    def version(self, questionnaire_id: str, number: int, visible_podcasts: Optional[set] = None) -> List[Dict[str, Any]]:
        """The questions of one version, current or archived."""
        doc = self.get(questionnaire_id, visible_podcasts)
        if number == doc.get("version", 1):
            return doc.get("questions", [])
        for v in doc.get("versions", []):
            if v["version"] == number:
                return v["questions"]
        raise QuestionnaireNotFoundError(f"Questionnaire {questionnaire_id} has no version {number}.")

    # writing

    def _save(self, doc: Dict[str, Any]) -> Dict[str, Any]:
        client = self._client()
        try:
            client.index(index=self.index, id=doc["questionnaire_id"], body=doc, refresh=True)
        except Exception as exc:
            raise AdminUnavailableError(str(exc)) from exc
        return doc

    def _record(self, doc: Dict[str, Any], actor: str, action: str, summary: str) -> None:
        now = self.now()
        doc.setdefault("history", []).append({"at": now, "actor": actor, "action": action, "summary": summary})
        doc["revision"] = doc.get("revision", 0) + 1
        doc["updated_at"] = now

    def create(self, podcast_name: str, data: Dict[str, Any], actor: str) -> Dict[str, Any]:
        """podcast_name and episode_ids are checked against the person's access by the caller."""
        now = self.now()
        doc = {
            "questionnaire_id": f"qn{uuid.uuid4().hex[:12]}",
            "podcast_name": podcast_name,
            "episode_ids": validate_episode_ids(data.get("episode_ids")),
            "title": _text(data.get("title"), "title", "title", required=True),
            "description": _text(data.get("description"), "description", "description"),
            "questions": validate_questions(data.get("questions") or []),
            "version": 1, "versions": [], "answers": {}, "results_published": False,
            "created_at": now, "created_by": actor,
        }
        self._record(doc, actor, "questionnaire.create", f"Created the questionnaire {doc['title']}.")
        return self._save(doc)

    def update(self, questionnaire_id: str, data: Dict[str, Any], actor: str, revision: Optional[int] = None,
               visible_podcasts: Optional[set] = None) -> Dict[str, Any]:
        """
        Change title, description, episodes or questions; fields left out stay. Changed
        questions of an answered version start a new version.
        """
        doc = copy.deepcopy(self.get(questionnaire_id, visible_podcasts))
        if revision is not None and revision != doc.get("revision", 0):
            raise QuestionnaireConflictError(
                f"The questionnaire changed since you opened it (revision {doc.get('revision', 0)}, yours {revision}). "
                "Reload it and make your change again.")
        said = []
        for field in ("title", "description"):
            if field in data and data[field] is not None:
                value = _text(data[field], field, field, required=field == "title")
                if value != doc.get(field):
                    doc[field] = value
                    said.append(field)
        if data.get("results_published") is not None and bool(data["results_published"]) != bool(doc.get("results_published")):
            doc["results_published"] = bool(data["results_published"])
            said.append("published the results to everyone who may see the podcast" if doc["results_published"]
                        else "withdrew the results from viewers")
        if data.get("episode_ids") is not None:
            episodes = validate_episode_ids(data["episode_ids"])
            if episodes != doc.get("episode_ids", []):
                doc["episode_ids"] = episodes
                said.append("episodes")
        if data.get("questions") is not None:
            questions = validate_questions(data["questions"])
            if questions != doc.get("questions", []):
                current = doc.get("version", 1)
                if (doc.get("answers") or {}).get(str(current), 0) > 0:
                    doc.setdefault("versions", []).append(
                        {"version": current, "questions": doc["questions"], "until": self.now()})
                    doc["version"] = current + 1
                    said.append(f"questions (version {current + 1}; version {current} has answers and is kept)")
                else:
                    said.append("questions")
                doc["questions"] = questions
        if not said:
            return doc
        changed = [x for x in said if not x.startswith(("published", "withdrew"))]
        sentence = "; ".join(([f"Changed {', '.join(changed)}"] if changed else [])
                             + [x[0].upper() + x[1:] for x in said if x.startswith(("published", "withdrew"))])
        self._record(doc, actor, "questionnaire.update", sentence + ".")
        return self._save(doc)

    def delete(self, questionnaire_id: str, visible_podcasts: Optional[set] = None) -> None:
        self.get(questionnaire_id, visible_podcasts)
        client = self._client()
        try:
            client.delete(index=self.index, id=questionnaire_id, refresh=True)
        except Exception as exc:
            if _is_missing(exc):
                raise QuestionnaireNotFoundError(f"No questionnaire {questionnaire_id}.")
            raise AdminUnavailableError(str(exc)) from exc


_store: Optional[Questionnaires] = None


def get_questionnaires() -> Questionnaires:
    global _store
    if _store is None:
        from runner.questionnaire_answers import get_questionnaire_answers

        _store = Questionnaires(count_answers=lambda ids: get_questionnaire_answers().counts(ids))
    return _store
