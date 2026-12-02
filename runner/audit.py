"""
Access log (YakHack#12): who did what, when, and whether it was allowed.

One ASGI middleware records, after the API has answered:
- every change (POST, PUT, PATCH, DELETE), with its outcome;
- every refusal (401 not signed in or invalid token, 403 missing role or team);
- every question (POST /chat, /chat/stream), without the question's text.

Reads (GET) that succeed are not recorded: they would drown the changes.
The person comes from the sign-in check (runner.auth stores the Principal on
the request); services and AUTH_MODE=off are recorded as such.

Records go to the OpenSearch index yakhack-audit in the background, so a
slow or unavailable index never delays or fails a request; a failed write is
logged. Admins read the log through GET /audit (the Access log page).
Sign-ins themselves happen at Keycloak, which keeps its own login events
(enabled in the realm; Keycloak console → Events).
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

logger = logging.getLogger(__name__)

AUDIT_INDEX = "yakhack-audit"
AUDIT_INDEX_BODY = {
    "mappings": {
        "properties": {
            "timestamp": {"type": "date"},
            "actor": {
                "properties": {
                    "kind": {"type": "keyword"},
                    "subject": {"type": "keyword"},
                    "username": {"type": "keyword"},
                    "name": {"type": "keyword"},
                    "role": {"type": "keyword"},
                }
            },
            "action": {"type": "keyword"},
            "summary": {"type": "text"},
            "outcome": {"type": "keyword"},
            "status": {"type": "integer"},
            "method": {"type": "keyword"},
            "route": {"type": "keyword"},
            "target": {"properties": {"podcast": {"type": "keyword"}, "episode_id": {"type": "keyword"},
                                      "project_id": {"type": "keyword"}}},
            "ip": {"type": "keyword"},
        }
    }
}

# (method, route template) -> (action id, words)
ACTIONS: Dict[tuple, tuple] = {
    ("POST", "/podcasts"): ("podcast.create", "Created a podcast"),
    ("DELETE", "/podcasts/{podcast_name:path}"): ("podcast.delete", "Deleted a podcast"),
    ("PUT", "/podcasts/{podcast_name:path}/teams"): ("podcast.teams", "Changed the teams of a podcast"),
    ("POST", "/podcasts/{podcast_name:path}/episodes"): ("episode.upload", "Uploaded an episode"),
    ("DELETE", "/episodes/{episode_id}"): ("episode.delete", "Deleted an episode"),
    ("POST", "/episodes/{episode_id}/reprocess"): ("episode.reprocess", "Re-ran an episode"),
    ("POST", "/analysis/projects"): ("analysis.create", "Created an analysis project"),
    ("POST", "/questionnaires"): ("questionnaire.create", "Created a questionnaire"),
    ("PUT", "/questionnaires/{questionnaire_id}"): ("questionnaire.update", "Changed a questionnaire"),
    ("POST", "/questionnaires/feedback/rebuild"): ("questionnaire.feedback_rebuild", "Rebuilt the chat index of questionnaire answers"),
    ("DELETE", "/questionnaires/{questionnaire_id}"): ("questionnaire.delete", "Deleted a questionnaire"),
    ("PUT", "/questionnaires/{questionnaire_id}/answer"): ("questionnaire.answer", "Answered a questionnaire"),
    ("DELETE", "/questionnaires/{questionnaire_id}/answer"): ("questionnaire.withdraw", "Withdrew a questionnaire answer"),
    ("PATCH", "/analysis/projects/{project_id}"): ("analysis.settings", "Changed an analysis project"),
    ("DELETE", "/analysis/projects/{project_id}"): ("analysis.delete", "Deleted an analysis project"),
    ("PUT", "/analysis/projects/{project_id}/codebook"): ("analysis.codebook", "Edited a codebook draft"),
    ("POST", "/analysis/projects/{project_id}/versions"): ("analysis.freeze", "Froze a codebook version"),
    ("POST", "/analysis/projects/{project_id}/runs"): ("analysis.run", "Started an AI coding run"),
    ("POST", "/analysis/projects/{project_id}/runs/{run_id}/cancel"): ("analysis.run_cancel", "Cancelled an AI coding run"),
    ("POST", "/analysis/projects/{project_id}/runs/{run_id}/resume"): ("analysis.run_resume", "Resumed an AI coding run"),
    ("POST", "/analysis/projects/{project_id}/runs/{run_id}/suggestions"): ("analysis.suggest", "Asked for category suggestions"),
    ("POST", "/analysis/projects/{project_id}/runs/{run_id}/suggestions/{suggestion_id}/accept"): (
        "analysis.suggestion_accept", "Accepted a suggested category"),
    ("POST", "/analysis/projects/{project_id}/runs/{run_id}/suggestions/{suggestion_id}/discard"): (
        "analysis.suggestion_discard", "Discarded a suggested category"),
    ("POST", "/analysis/projects/{project_id}/runs/{run_id}/samples"): ("analysis.sample", "Drew a sample for people to code"),
    ("POST", "/analysis/projects/{project_id}/runs/{run_id}/samples/{sample_id}/import"): (
        "analysis.sample_import", "Imported codings of a sample"),
    ("PUT", "/analysis/projects/{project_id}/runs/{run_id}/review/{unit_id}"): ("analysis.review", "Reviewed an AI coding"),
    ("POST", "/analysis/projects/{project_id}/runs/{run_id}/review/{unit_id}/learn"): (
        "analysis.learn", "Turned a reviewed coding into an example"),
    ("PUT", "/analysis/projects/{project_id}/prompt"): ("analysis.prompt", "Changed a project's prompt settings"),
    ("PUT", "/episodes/{episode_id}/statements/{index}/review"): ("statement.review", "Reviewed a summary statement"),
    ("POST", "/analysis/projects/{project_id}/hypotheses"): ("analysis.hypothesis", "Checked a hypothesis against a corpus"),
    ("POST", "/chat"): ("chat.ask", "Asked a question"),
    ("POST", "/chat/stream"): ("chat.ask", "Asked a question"),
}

QUESTION_ROUTES = {"/chat", "/chat/stream"}
CHANGE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def describe(method: str, route: Optional[str]) -> tuple:
    """Action id and words for a request; unknown routes keep their method and path."""
    if (method, route) in ACTIONS:
        return ACTIONS[(method, route)]
    if route and (route.startswith("/scan") or route.startswith("/process") or route.startswith("/debug/process")):
        return ("processing.start", "Started processing")
    if route and route.startswith("/speakers"):
        return ("speakers.change", "Changed speaker profiles")
    return (f"{method.lower()} {route or '?'}", f"{method} {route or 'an unknown address'}")


def outcome_for(status: int) -> str:
    if status in (401, 403):
        return "denied"
    if status < 400:
        return "allowed"
    return "failed"


def should_record(method: str, route: Optional[str], status: int) -> bool:
    if status in (401, 403):
        return True
    if route in QUESTION_ROUTES:
        return True
    return method in CHANGE_METHODS and route is not None


def actor_of(principal: Any) -> Dict[str, Any]:
    if principal is None:
        return {"kind": "anonymous", "subject": "", "username": "", "name": "Not signed in", "role": None}
    return {
        "kind": principal.kind,
        "subject": principal.subject,
        "username": principal.username,
        "name": principal.name,
        "role": principal.role,
    }


def build_record(scope: Dict[str, Any], status: int, now: Optional[datetime] = None) -> Optional[Dict[str, Any]]:
    """The audit record for a finished HTTP request, or None when it is not recorded."""
    method = scope.get("method", "")
    route_obj = scope.get("route")
    route = getattr(route_obj, "path", None)
    if not should_record(method, route, status):
        return None
    action, summary = describe(method, route)
    params = scope.get("path_params") or {}
    target = {k: v for k, v in (("podcast", params.get("podcast_name")), ("episode_id", params.get("episode_id")),
                                ("project_id", params.get("project_id"))) if v}
    client = scope.get("client") or ("", 0)
    return {
        "timestamp": (now or datetime.now(timezone.utc)).isoformat(),
        "actor": actor_of((scope.get("state") or {}).get("principal")),
        "action": action,
        "summary": summary,
        "outcome": outcome_for(status),
        "status": status,
        "method": method,
        "route": route or scope.get("path", ""),
        "target": target,
        "ip": client[0] if client else "",
    }


class AuditMiddleware:
    """Records requests after the response has started; never changes the response."""

    def __init__(self, app: Callable, sink: Optional[Callable[[Dict[str, Any]], None]] = None, background: bool = True):
        self.app = app
        self._sink = sink
        self.background = background  # tests write synchronously

    @property
    def sink(self) -> Callable[[Dict[str, Any]], None]:
        return self._sink or get_audit_log().write

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        status_holder: Dict[str, int] = {}

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                status_holder["status"] = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            status = status_holder.get("status", 500)
            try:
                record = build_record(scope, status)
                if record is not None:
                    self._dispatch(record)
            except Exception as exc:  # noqa: BLE001 - auditing must never break a request
                logger.error(f" [AUDIT] Could not build an audit record: {exc}")

    def _dispatch(self, record: Dict[str, Any]) -> None:
        sink = self.sink
        if not self.background:
            sink(record)
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            sink(record)
            return
        loop.run_in_executor(None, sink, record)


class AuditLog:
    """Writes and reads yakhack-audit."""

    def __init__(self, client_factory: Optional[Callable[[], Any]] = None, index: str = AUDIT_INDEX):
        self._client_factory = client_factory
        self.index = index
        self._ready = False

    def _client(self) -> Any:
        if self._client_factory is not None:
            return self._client_factory()
        from runner.opensearch_service import open_search_service

        client, _, _, _ = open_search_service.init()
        return client

    def _ensure_index(self, client: Any) -> None:
        if self._ready:
            return
        try:
            if not client.indices.exists(index=self.index):
                client.indices.create(index=self.index, body=AUDIT_INDEX_BODY)
        except Exception as exc:
            if "resource_already_exists" not in str(exc):
                raise
        self._ready = True

    def write(self, record: Dict[str, Any]) -> None:
        try:
            client = self._client()
            self._ensure_index(client)
            client.index(index=self.index, body=record)
        except Exception as exc:  # noqa: BLE001 - logged; the request already succeeded or failed on its own
            logger.error(f" [AUDIT] Could not store an audit record ({record.get('action')}, {record.get('outcome')}): {exc}")

    @staticmethod
    def build_query(
        *, person: Optional[str] = None, outcome: Optional[str] = None, action: Optional[str] = None,
        size: int = 50, before: Optional[str] = None,
    ) -> Dict[str, Any]:
        filters: List[Dict[str, Any]] = []
        if person:
            filters.append({"bool": {"should": [
                {"term": {"actor.username": person}},
                {"term": {"actor.name": person}},
                {"term": {"actor.subject": person}},
            ], "minimum_should_match": 1}})
        if outcome:
            filters.append({"term": {"outcome": outcome}})
        if action:
            filters.append({"term": {"action": action}})
        if before:
            filters.append({"range": {"timestamp": {"lt": before}}})
        return {
            "size": size,
            "sort": [{"timestamp": {"order": "desc"}}],
            "query": {"bool": {"filter": filters}} if filters else {"match_all": {}},
        }

    def search(self, **kwargs: Any) -> Dict[str, Any]:
        """Newest first. `before` (the last timestamp of a page) continues the list."""
        size = int(kwargs.get("size") or 50)
        client = self._client()
        try:
            response = client.search(index=self.index, body=self.build_query(**kwargs))
        except Exception as exc:
            if "index_not_found" in str(exc) or getattr(exc, "status_code", None) == 404:
                return {"events": [], "next_before": None}
            raise
        events = [hit.get("_source", {}) for hit in response.get("hits", {}).get("hits", [])]
        return {"events": events, "next_before": events[-1]["timestamp"] if len(events) == size else None}


_audit_log: Optional[AuditLog] = None


def get_audit_log() -> AuditLog:
    global _audit_log
    if _audit_log is None:
        _audit_log = AuditLog()
    return _audit_log


__all__ = ["AUDIT_INDEX", "AuditLog", "AuditMiddleware", "build_record", "describe", "get_audit_log"]
