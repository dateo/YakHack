"""
Saved chat answers (#51): every answer is kept with its checked statements.

The chat checks each sentence of an answer against the passages it cites
(runner/chat_answer.py). Until now the result lived only in the browser. Each
answer is now stored with the question, the scope, the cited passages, the
checked statements, the judge and the provenance, so it can be looked up,
reviewed and cited later like a summary.

Who sees a saved answer (decided 2026-12-04): everyone who may see every
project its passages come from, the asker included, like the project's
summaries. A project someone loses takes its answers along for them. The asker
and the editors of those projects can delete an answer; nothing else expires it.

Storage: OpenSearch index yakhack-chat-answers, one document per answer.
Pure functions here; storage in ChatAnswers.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Sequence

from runner.podcast_admin import AdminUnavailableError, _default_client, _is_missing

logger = logging.getLogger(__name__)

CHAT_ANSWERS_INDEX = "yakhack-chat-answers"
CHAT_ANSWERS_INDEX_BODY = {"mappings": {"properties": {
    "answer_id": {"type": "keyword"}, "owner": {"type": "keyword"}, "asked_by": {"type": "keyword"},
    "asked_at": {"type": "date"},
    "scope": {"type": "keyword"}, "podcast_name": {"type": "keyword"}, "episode_id": {"type": "keyword"},
    "podcasts": {"type": "keyword"}, "question": {"type": "text"}, "answer": {"type": "text"},
    "judge": {"type": "keyword"},
    "sources": {"type": "object", "enabled": False}, "statements": {"type": "object", "enabled": False},
    "provenance": {"type": "object", "enabled": False},
}}}
LIMIT = 200
SOURCE_FIELDS = ("number", "kind", "podcast_name", "episode_id", "episode_title", "segment_id", "speaker",
                 "start", "end", "text", "question", "questionnaire_id", "questionnaire_title")


class ChatAnswerNotFoundError(LookupError):
    pass


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def answer_doc(*, owner: str, asked_by: str = "", question: str, scope: str, answer: str, sources: Sequence[Dict[str, Any]],
               statements: Sequence[Dict[str, Any]], provenance: Optional[Dict[str, Any]] = None, judge: str = "",
               podcast_name: Optional[str] = None, episode_id: Optional[str] = None,
               answer_id: Optional[str] = None, asked_at: Optional[str] = None) -> Dict[str, Any]:
    """The document for one answer. Sources keep what a citation needs, not their embeddings."""
    kept = [{k: s[k] for k in SOURCE_FIELDS if s.get(k) not in (None, "")} for s in sources]
    podcasts = sorted({str(s["podcast_name"]) for s in kept if s.get("podcast_name")})
    return {
        "answer_id": answer_id or uuid.uuid4().hex, "owner": owner, "asked_by": asked_by or owner,
        "asked_at": asked_at or utc_now(),
        "question": question, "scope": scope, "podcast_name": podcast_name or None, "episode_id": episode_id or None,
        "podcasts": podcasts, "answer": answer, "sources": kept, "statements": list(statements),
        "provenance": dict(provenance or {}), "judge": judge or "",
    }


def counts(statements: Sequence[Dict[str, Any]]) -> Dict[str, int]:
    """Statements per check status, for the list of saved answers."""
    found: Dict[str, int] = {}
    for s in statements:
        status = str(s.get("status") or "unchecked")
        found[status] = found.get(status, 0) + 1
    return found


def summary_of(doc: Dict[str, Any], person: Optional[str] = None) -> Dict[str, Any]:
    """What the list shows; mine: asked by this person (their subject)."""
    return {"answer_id": doc["answer_id"], "asked_at": doc.get("asked_at"), "asked_by": doc.get("asked_by"),
            "mine": bool(person) and doc.get("owner") == person, "question": doc.get("question", ""),
            "scope": doc.get("scope"), "podcast_name": doc.get("podcast_name"), "episode_id": doc.get("episode_id"),
            "podcasts": doc.get("podcasts", []), "statements": counts(doc.get("statements") or [])}


def shown(doc: Dict[str, Any], person: str, editor: bool, visible_podcasts: Optional[set]) -> Dict[str, Any]:
    """One saved answer for a reader: without the asker's account id, with whether they may delete it,
    and as the A2UI messages of the chat (surface), so the page draws it like a live answer."""
    out = {k: v for k, v in doc.items() if k != "owner"}
    out["mine"] = doc.get("owner") == person
    out["can_delete"] = deletable(doc, person, editor, visible_podcasts)
    out["surface"] = surface_messages(doc)
    return out


def surface_messages(doc: Dict[str, Any], surface_id: Optional[str] = None) -> List[Dict[str, Any]]:
    """The answer surface of runner/a2ui.py, filled with the saved answer, its passages and checked statements."""
    from runner import a2ui
    from runner.chat_answer import check_summary

    sid = surface_id or f"saved-{doc['answer_id'][:12]}"
    sources = doc.get("sources") or []
    statements = doc.get("statements") or []
    count = len(sources)
    noun = "passage" if count == 1 else "passages"
    step = f"Saved answer · read {count} {noun}" + (f" · {check_summary(statements)}" if statements else "")
    data = {"answer": doc.get("answer", ""), "passages": a2ui.passages_value(sources), "passageCount": count,
            "provenance": doc.get("provenance") or {}, "judge": doc.get("judge") or "", "statements": statements,
            "answerId": doc["answer_id"]}
    messages = a2ui.opening_messages(sid, step)
    messages += [a2ui.update_data(sid, value, f"/{path}") for path, value in data.items()]
    messages.append(a2ui.update_data(sid, a2ui.step(step, a2ui.STEP_DONE), "/step"))
    return messages


def readable(doc: Dict[str, Any], visible_podcasts: Optional[set]) -> bool:
    """Everyone who may see every project the answer quotes (an answer quotes at least one)."""
    from runner.access import is_visible

    podcasts = doc.get("podcasts") or []
    return bool(podcasts) and all(is_visible(p, visible_podcasts) for p in podcasts)


def deletable(doc: Dict[str, Any], person: str, editor: bool, visible_podcasts: Optional[set]) -> bool:
    """The asker, or an editor who sees every project it quotes."""
    return readable(doc, visible_podcasts) and (doc.get("owner") == person or editor)


class ChatAnswers:
    """Save, list, read and delete chat answers."""

    def __init__(self, client_factory: Callable[[], Any] = _default_client, *, index: str = CHAT_ANSWERS_INDEX) -> None:
        self.client_factory = client_factory
        self.index = index
        self._index_ready = False

    def _client(self) -> Any:
        try:
            client = self.client_factory()
        except Exception as exc:
            raise AdminUnavailableError(str(exc)) from exc
        if not self._index_ready:
            try:
                if not client.indices.exists(index=self.index):
                    client.indices.create(index=self.index, body=CHAT_ANSWERS_INDEX_BODY)
                self._index_ready = True
            except Exception as exc:
                raise AdminUnavailableError(str(exc)) from exc
        return client

    def save(self, doc: Dict[str, Any]) -> Dict[str, Any]:
        client = self._client()
        try:
            client.index(index=self.index, id=doc["answer_id"], body=doc, refresh=True)
        except Exception as exc:
            raise AdminUnavailableError(str(exc)) from exc
        return doc

    def list(self, visible_podcasts: Optional[set] = None, podcast_name: Optional[str] = None,
             mine: Optional[str] = None, person: Optional[str] = None) -> List[Dict[str, Any]]:
        """Answers this person may see, newest first; one project's, or only their own (mine = their subject)."""
        client = self._client()
        filters: List[Dict[str, Any]] = []
        if podcast_name:
            filters.append({"term": {"podcasts": podcast_name}})
        if mine:
            filters.append({"term": {"owner": mine}})
        body = {"size": LIMIT, "query": {"bool": {"filter": filters}} if filters else {"match_all": {}},
                "sort": [{"asked_at": "desc"}]}
        try:
            hits = client.search(index=self.index, body=body)
        except Exception as exc:
            if _is_missing(exc):
                return []
            raise AdminUnavailableError(str(exc)) from exc
        docs = [h["_source"] for h in hits.get("hits", {}).get("hits", [])]
        found = [summary_of(d, person or mine) for d in docs if readable(d, visible_podcasts)]
        return sorted(found, key=lambda d: d.get("asked_at") or "", reverse=True)

    def get(self, answer_id: str, visible_podcasts: Optional[set] = None) -> Dict[str, Any]:
        client = self._client()
        try:
            doc = client.get(index=self.index, id=answer_id)["_source"]
        except Exception as exc:
            if _is_missing(exc):
                raise ChatAnswerNotFoundError(f"No saved answer {answer_id}.")
            raise AdminUnavailableError(str(exc)) from exc
        if not readable(doc, visible_podcasts):
            raise ChatAnswerNotFoundError(f"No saved answer {answer_id}.")
        return doc

    def delete(self, answer_id: str, person: str, editor: bool, visible_podcasts: Optional[set] = None) -> None:
        """The asker or an editor of its projects; others who can see it get PermissionError."""
        doc = self.get(answer_id, visible_podcasts)
        if not deletable(doc, person, editor, visible_podcasts):
            raise PermissionError("Only the person who asked, or an editor of its projects, can delete this answer.")
        try:
            self._client().delete(index=self.index, id=answer_id, refresh=True)
        except Exception as exc:
            if _is_missing(exc):
                raise ChatAnswerNotFoundError(f"No saved answer {answer_id}.")
            raise AdminUnavailableError(str(exc)) from exc


def save_quietly(store: Optional["ChatAnswers"], doc: Dict[str, Any]) -> Optional[str]:
    """Save without ever failing the answer itself; the id, or None when it could not be kept."""
    if store is None:
        return None
    try:
        return store.save(doc)["answer_id"]
    except Exception as exc:  # noqa: BLE001 - the reader keeps the answer either way
        logger.warning(f" [CHAT] The answer could not be saved: {exc}")
        return None


__all__ = ["CHAT_ANSWERS_INDEX", "ChatAnswerNotFoundError", "ChatAnswers", "answer_doc", "counts", "deletable", "readable",
           "save_quietly", "shown", "summary_of", "surface_messages"]
