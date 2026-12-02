"""
Analysis projects with a user-owned codebook (#52, scientific analysis 3/5).

A project names a research question, a corpus (podcasts, optionally episodes and
a period), the unit of analysis and its context, and the language model. Its
codebook follows qualitative content analysis (Mayring, Kuckartz): each
category has a name, a definition, an anchor example and a coding rule, and is
deductive (from theory) or inductive (from the material).

The codebook is an editable draft. Freezing it makes a numbered version that
never changes again; codings (slice 2) always name the version they used.
Every change to a project is kept in its history with the fields before and
after, so an audit can follow who changed what, and any two versions (or the
draft) can be compared category by category.

Projects live in the OpenSearch index yakhack-analysis, one document each.
Saves carry the revision the editor started from: a save based on an older
revision is refused (409) instead of overwriting someone else's change.
Validation and diffs are pure functions; AnalysisProjects adds storage through
an injectable client factory.
"""

from __future__ import annotations

import copy
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Sequence

from logger import logger
from runner.podcast_admin import (
    AdminUnavailableError,
    PodcastConflictError,
    PodcastNotFoundError,
    PodcastValidationError,
    _default_client,
    _is_missing,
)

ANALYSIS_INDEX = "yakhack-analysis"
ANALYSIS_INDEX_BODY = {
    "mappings": {
        "properties": {
            "project_id": {"type": "keyword"},
            "title": {"type": "text"},
            "corpus": {"properties": {"podcasts": {"type": "keyword"}}},
            "created_at": {"type": "date"},
            "updated_at": {"type": "date"},
            # categories, versions and history are read whole, never searched
            "draft": {"type": "object", "enabled": False},
            "versions": {"type": "object", "enabled": False},
            "history": {"type": "object", "enabled": False},
        }
    }
}
PROJECTS_LIMIT = 1000

UNITS = ("segment", "passage", "turn")  # a transcript segment, a run of segments, one speaker's turn
ORIGINS = ("deductive", "inductive")
CATEGORY_FIELDS = ("name", "definition", "anchor_example", "coding_rule", "origin", "examples", "counter_examples")
MAX_EXAMPLES = 50  # per category and kind; the coding prompt uses only the latest few (runner/coding.py)
EXAMPLE_CHARS = 1000
SETTINGS_FIELDS = ("title", "research_question", "corpus", "unit", "context_unit", "model", "citation_style")
MAX_TEXT = {"title": 200, "research_question": 2000, "name": 120, "definition": 4000,
            "anchor_example": 4000, "coding_rule": 4000, "note": 1000, "model": 200}
MAX_CATEGORIES = 200
MAX_CONTEXT_UNIT = 10


class AnalysisValidationError(PodcastValidationError):
    """Invalid project or codebook data (HTTP 400)."""


class AnalysisConflictError(PodcastConflictError):
    """Saved on an outdated revision, or nothing to freeze (HTTP 409)."""


class AnalysisNotFoundError(PodcastNotFoundError):
    """No such project or version (HTTP 404)."""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# --- validation ----------------------------------------------------------------------


def _text(data: Dict[str, Any], field: str, required: bool = False) -> str:
    value = data.get(field)
    value = "" if value is None else str(value).strip()
    if required and not value:
        raise AnalysisValidationError(f"{field} is required.")
    if len(value) > MAX_TEXT.get(field, 4000):
        raise AnalysisValidationError(f"{field} is longer than {MAX_TEXT.get(field, 4000)} characters.")
    return value


def validate_corpus(corpus: Any) -> Dict[str, Any]:
    """Podcasts (at least one), optional episode ids, optional period (ISO dates)."""
    if not isinstance(corpus, dict):
        raise AnalysisValidationError("corpus must name the podcasts to analyse.")
    podcasts = [str(p).strip() for p in corpus.get("podcasts") or [] if str(p).strip()]
    if not podcasts:
        raise AnalysisValidationError("The corpus needs at least one podcast.")
    episodes = [str(e).strip() for e in corpus.get("episode_ids") or [] if str(e).strip()]
    period = {}
    for key in ("from", "to"):
        value = corpus.get(key)
        if value:
            try:
                period[key] = datetime.fromisoformat(str(value)).date().isoformat()
            except ValueError:
                raise AnalysisValidationError(f"corpus.{key} must be a date (YYYY-MM-DD).")
    if period.get("from") and period.get("to") and period["from"] > period["to"]:
        raise AnalysisValidationError("corpus.from is after corpus.to.")
    return {"podcasts": sorted(set(podcasts)), "episode_ids": sorted(set(episodes)),
            "from": period.get("from"), "to": period.get("to")}


def validate_settings(data: Dict[str, Any], *, partial: bool = False) -> Dict[str, Any]:
    """The project settings present in data (all required ones unless partial)."""
    out: Dict[str, Any] = {}
    if not partial or "title" in data:
        out["title"] = _text(data, "title", required=True)
    if not partial or "research_question" in data:
        out["research_question"] = _text(data, "research_question", required=True)
    if not partial or "corpus" in data:
        out["corpus"] = validate_corpus(data.get("corpus"))
    if not partial or "unit" in data:
        unit = str(data.get("unit") or "segment").strip()
        if unit not in UNITS:
            raise AnalysisValidationError(f"unit must be one of {', '.join(UNITS)}.")
        out["unit"] = unit
    if not partial or "context_unit" in data:
        try:
            context = int(data.get("context_unit", 1))
        except (TypeError, ValueError):
            raise AnalysisValidationError("context_unit must be a number of units.")
        if not 0 <= context <= MAX_CONTEXT_UNIT:
            raise AnalysisValidationError(f"context_unit must be between 0 and {MAX_CONTEXT_UNIT}.")
        out["context_unit"] = context
    if not partial or "model" in data:
        out["model"] = _text(data, "model") or None  # None: the configured language model
    if not partial or "citation_style" in data:
        from runner.citations import DEFAULT_STYLE, STYLES

        style = str(data.get("citation_style") or DEFAULT_STYLE).strip()
        if style not in STYLES:
            raise AnalysisValidationError(f"citation_style must be one of {', '.join(STYLES)}.")
        out["citation_style"] = style
    return out


def validate_examples(raw: Any, kind: str) -> List[Dict[str, Any]]:
    """
    Examples (kind "examples") or counter-examples ("counter_examples") of a category,
    from reviewed codings (#53): the words, for a counter-example why it does not fit,
    and where they come from. Kept as given otherwise; the newest last.
    """
    if raw in (None, ""):
        return []
    if not isinstance(raw, list):
        raise AnalysisValidationError(f"{kind} must be a list.")
    if len(raw) > MAX_EXAMPLES:
        raise AnalysisValidationError(f"At most {MAX_EXAMPLES} {kind.replace('_', ' ')} per category.")
    out = []
    for item in raw:
        if not isinstance(item, dict) or not str(item.get("text") or "").strip():
            raise AnalysisValidationError(f"Each of the {kind.replace('_', ' ')} needs its text.")
        entry = {"text": str(item["text"]).strip()[:EXAMPLE_CHARS]}
        if kind == "counter_examples":
            entry["reason"] = str(item.get("reason") or "").strip()[:EXAMPLE_CHARS]
        for key in ("source", "added_by", "added_at"):
            if item.get(key) is not None:
                entry[key] = item[key]
        out.append(entry)
    return out


def validate_categories(categories: Any) -> List[Dict[str, Any]]:
    """
    The draft's categories. Each keeps its id across edits (new ones get one), so a
    rename shows in the history as a changed name, not as one removed and one added.
    """
    if not isinstance(categories, list):
        raise AnalysisValidationError("categories must be a list.")
    if len(categories) > MAX_CATEGORIES:
        raise AnalysisValidationError(f"At most {MAX_CATEGORIES} categories.")
    out, names, ids = [], set(), set()
    for raw in categories:
        if not isinstance(raw, dict):
            raise AnalysisValidationError("Each category must be an object.")
        name = _text(raw, "name", required=True)
        if name.casefold() in names:
            raise AnalysisValidationError(f"Two categories are called {name}.")
        names.add(name.casefold())
        origin = str(raw.get("origin") or "deductive").strip()
        if origin not in ORIGINS:
            raise AnalysisValidationError(f"origin must be one of {', '.join(ORIGINS)}.")
        category_id = str(raw.get("id") or "").strip() or f"c{uuid.uuid4().hex[:10]}"
        if category_id in ids:
            raise AnalysisValidationError(f"Two categories have the id {category_id}.")
        ids.add(category_id)
        out.append({"id": category_id, "name": name, "definition": _text(raw, "definition"),
                    "anchor_example": _text(raw, "anchor_example"), "coding_rule": _text(raw, "coding_rule"),
                    "origin": origin, "examples": validate_examples(raw.get("examples"), "examples"),
                    "counter_examples": validate_examples(raw.get("counter_examples"), "counter_examples")})
    return out


PROMPT_FIELDS = ("coding_guidance", "suggestion_guidance", "language")
PROMPT_CHARS = {"coding_guidance": 2000, "suggestion_guidance": 2000, "language": 40}


def validate_prompt_settings(raw: Any) -> Dict[str, str]:
    """
    The adjustable parts of the project's prompts (#53): guidance the editors add to the
    coding and suggestion prompts (focus, strictness), and the language the AI writes its
    notes and suggestions in (empty: as it likes, usually the transcript's). The evidence
    rules and the answer format are fixed and not part of these settings.
    """
    raw = raw or {}
    if not isinstance(raw, dict):
        raise AnalysisValidationError("prompt settings must be an object.")
    unknown = [k for k in raw if k not in PROMPT_FIELDS]
    if unknown:
        raise AnalysisValidationError(f"Not adjustable: {', '.join(unknown)}. The evidence rules and the answer format are fixed.")
    out = {}
    for key in PROMPT_FIELDS:
        value = str(raw.get(key) or "").strip()
        if len(value) > PROMPT_CHARS[key]:
            raise AnalysisValidationError(f"{key} is longer than {PROMPT_CHARS[key]} characters.")
        out[key] = value
    return out


def freeze_problems(categories: Sequence[Dict[str, Any]]) -> List[str]:
    """Why a draft cannot become a version yet: every category needs a definition."""
    if not categories:
        return ["The codebook has no categories."]
    return [f"{c['name']} has no definition." for c in categories if not c.get("definition")]


# --- diffs ---------------------------------------------------------------------------


def diff_fields(before: Dict[str, Any], after: Dict[str, Any], fields: Sequence[str]) -> List[Dict[str, Any]]:
    """[{field, before, after}] for each field whose value differs."""
    return [{"field": f, "before": before.get(f), "after": after.get(f)}
            for f in fields if before.get(f) != after.get(f)]


def diff_categories(before: Sequence[Dict[str, Any]], after: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Category by category, matched by id: added, removed, or changed with the fields
    before and after. Order changes are not listed.
    """
    old = {c["id"]: c for c in before}
    new = {c["id"]: c for c in after}
    changes = []
    for c in after:
        if c["id"] not in old:
            changes.append({"category_id": c["id"], "name": c["name"], "change": "added",
                            "fields": diff_fields({}, c, CATEGORY_FIELDS)})
        else:
            fields = diff_fields(old[c["id"]], c, CATEGORY_FIELDS)
            if fields:
                changes.append({"category_id": c["id"], "name": c["name"], "change": "changed", "fields": fields})
    for c in before:
        if c["id"] not in new:
            changes.append({"category_id": c["id"], "name": c["name"], "change": "removed",
                            "fields": diff_fields(c, {}, CATEGORY_FIELDS)})
    return changes


def describe_category_changes(changes: Sequence[Dict[str, Any]]) -> str:
    counts = {k: sum(c["change"] == k for c in changes) for k in ("added", "changed", "removed")}
    parts = [f"{n} {k}" for k, n in counts.items() if n]
    return "Codebook draft: " + (", ".join(parts) if parts else "no change") + "."


# --- access --------------------------------------------------------------------------


def project_visible(project: Dict[str, Any], visible_podcasts: Optional[set]) -> bool:
    """A project is visible to whoever may see every podcast of its corpus (None: everything)."""
    from runner.access import is_visible

    return all(is_visible(p, visible_podcasts) for p in project.get("corpus", {}).get("podcasts", []))


def summary_of(project: Dict[str, Any]) -> Dict[str, Any]:
    """What the project list shows."""
    versions = project.get("versions") or []
    return {
        "project_id": project["project_id"], "title": project.get("title"),
        "research_question": project.get("research_question"), "corpus": project.get("corpus"),
        "unit": project.get("unit"), "categories": len(project.get("draft", {}).get("categories", [])),
        "latest_version": versions[-1]["version"] if versions else None,
        "updated_at": project.get("updated_at"), "revision": project.get("revision", 0),
    }


# --- store ---------------------------------------------------------------------------


class AnalysisProjects:
    """
    Create, edit and version analysis projects.

    Args:
        client_factory: returns an OpenSearch client; injectable for tests
        index: the index holding one document per project
    """

    def __init__(self, client_factory: Callable[[], Any] = _default_client, *, index: str = ANALYSIS_INDEX,
                 now: Callable[[], str] = utc_now) -> None:
        self.client_factory = client_factory
        self.index = index
        self.now = now
        self._index_ready = False

    def _client(self) -> Any:
        try:
            client = self.client_factory()
        except Exception as exc:
            logger.error(f" [ANALYSIS] Could not create OpenSearch client: {exc}")
            raise AdminUnavailableError(str(exc)) from exc
        if not self._index_ready:
            try:
                if not client.indices.exists(index=self.index):
                    client.indices.create(index=self.index, body=ANALYSIS_INDEX_BODY)
                self._index_ready = True
            except Exception as exc:
                raise AdminUnavailableError(str(exc)) from exc
        return client

    # reading

    def list_projects(self, visible_podcasts: Optional[set] = None) -> List[Dict[str, Any]]:
        client = self._client()
        try:
            hits = client.search(index=self.index, body={"size": PROJECTS_LIMIT, "query": {"match_all": {}}})
        except Exception as exc:
            if _is_missing(exc):
                return []
            raise AdminUnavailableError(str(exc)) from exc
        projects = [h["_source"] for h in hits.get("hits", {}).get("hits", [])]
        shown = [summary_of(p) for p in projects if project_visible(p, visible_podcasts)]
        return sorted(shown, key=lambda p: p.get("updated_at") or "", reverse=True)

    def get(self, project_id: str, visible_podcasts: Optional[set] = None) -> Dict[str, Any]:
        """The whole project; other teams' projects answer like unknown ones."""
        client = self._client()
        try:
            doc = client.get(index=self.index, id=project_id)["_source"]
        except Exception as exc:
            if _is_missing(exc):
                raise AnalysisNotFoundError(f"No analysis project {project_id}.")
            raise AdminUnavailableError(str(exc)) from exc
        if not project_visible(doc, visible_podcasts):
            raise AnalysisNotFoundError(f"No analysis project {project_id}.")
        return doc

    def version(self, project_id: str, number: int, visible_podcasts: Optional[set] = None) -> Dict[str, Any]:
        for v in self.get(project_id, visible_podcasts).get("versions", []):
            if v["version"] == number:
                return v
        raise AnalysisNotFoundError(f"Project {project_id} has no codebook version {number}.")

    def diff(self, project_id: str, before: str, after: str, visible_podcasts: Optional[set] = None) -> Dict[str, Any]:
        """Compare two codebook states: version numbers or "draft"."""
        project = self.get(project_id, visible_podcasts)

        def state(which: str) -> List[Dict[str, Any]]:
            if which == "draft":
                return project.get("draft", {}).get("categories", [])
            try:
                number = int(which)
            except ValueError:
                raise AnalysisValidationError(f"{which} is neither a version number nor draft.")
            for v in project.get("versions", []):
                if v["version"] == number:
                    return v["categories"]
            raise AnalysisNotFoundError(f"Project {project_id} has no codebook version {number}.")

        return {"before": before, "after": after, "changes": diff_categories(state(before), state(after))}

    # writing

    def _save(self, doc: Dict[str, Any]) -> Dict[str, Any]:
        client = self._client()
        try:
            client.index(index=self.index, id=doc["project_id"], body=doc, refresh=True)
        except Exception as exc:
            raise AdminUnavailableError(str(exc)) from exc
        return doc

    def _edit(self, project_id: str, revision: Optional[int], visible_podcasts: Optional[set]) -> Dict[str, Any]:
        doc = copy.deepcopy(self.get(project_id, visible_podcasts))
        if revision is not None and revision != doc.get("revision", 0):
            raise AnalysisConflictError(
                f"The project changed since you opened it (revision {doc.get('revision', 0)}, yours {revision}). "
                "Reload it and make your change again.")
        return doc

    def _record(self, doc: Dict[str, Any], actor: str, action: str, summary: str,
                changes: List[Dict[str, Any]]) -> None:
        now = self.now()
        doc.setdefault("history", []).append(
            {"at": now, "actor": actor, "action": action, "summary": summary, "changes": changes})
        doc["revision"] = doc.get("revision", 0) + 1
        doc["updated_at"] = now

    def create(self, data: Dict[str, Any], actor: str) -> Dict[str, Any]:
        settings = validate_settings(data)
        categories = validate_categories(data.get("categories") or [])
        now = self.now()
        doc = {"project_id": f"p{uuid.uuid4().hex[:12]}", **settings, "created_at": now, "created_by": actor,
               "draft": {"categories": categories}, "versions": [], "history": [], "revision": 0}
        self._record(doc, actor, "project.create", f"Created the project {settings['title']}.",
                     diff_fields({}, settings, SETTINGS_FIELDS))
        if categories:
            doc["history"][-1]["changes"] += [{"field": "categories", "before": None, "after": diff_categories([], categories)}]
        return self._save(doc)

    def update_settings(self, project_id: str, data: Dict[str, Any], actor: str, revision: Optional[int] = None,
                        visible_podcasts: Optional[set] = None) -> Dict[str, Any]:
        doc = self._edit(project_id, revision, visible_podcasts)
        changes = diff_fields(doc, {**doc, **validate_settings(data, partial=True)}, SETTINGS_FIELDS)
        if not changes:
            return doc
        for change in changes:
            doc[change["field"]] = change["after"]
        self._record(doc, actor, "project.settings",
                     "Changed " + ", ".join(c["field"].replace("_", " ") for c in changes) + ".", changes)
        return self._save(doc)

    def put_draft(self, project_id: str, categories: Any, actor: str, revision: Optional[int] = None,
                  visible_podcasts: Optional[set] = None) -> Dict[str, Any]:
        doc = self._edit(project_id, revision, visible_podcasts)
        new = validate_categories(categories)
        changes = diff_categories(doc.get("draft", {}).get("categories", []), new)
        if not changes and [c["id"] for c in new] == [c["id"] for c in doc["draft"]["categories"]]:
            return doc
        doc["draft"]["categories"] = new
        summary = describe_category_changes(changes) if changes else "Codebook draft: order changed."
        self._record(doc, actor, "codebook.draft", summary, changes)
        return self._save(doc)

    def delete(self, project_id: str, visible_podcasts: Optional[set] = None) -> None:
        """Remove the project document (its codings are removed by the coding store)."""
        self.get(project_id, visible_podcasts)
        client = self._client()
        try:
            client.delete(index=self.index, id=project_id, refresh=True)
        except Exception as exc:
            if not _is_missing(exc):
                raise AdminUnavailableError(str(exc)) from exc

    def add_category(self, project_id: str, category: Dict[str, Any], actor: str, *, action: str, summary: str,
                     revision: Optional[int] = None, visible_podcasts: Optional[set] = None) -> Dict[str, Any]:
        """Append one category to the draft (an accepted suggestion), recorded under its own action."""
        doc = self._edit(project_id, revision, visible_podcasts)
        before = doc.get("draft", {}).get("categories", [])
        new = validate_categories([*before, {k: v for k, v in category.items() if k != "id"}])
        doc["draft"]["categories"] = new
        self._record(doc, actor, action, summary, diff_categories(before, new))
        return self._save(doc)

    def add_example(self, project_id: str, category_id: str, kind: str, example: Dict[str, Any], actor: str,
                    visible_podcasts: Optional[set] = None) -> Dict[str, Any]:
        """
        Put an example or counter-example from a reviewed coding into the draft category
        (#53). The same source unit is taken once per category and kind.
        """
        if kind not in ("examples", "counter_examples"):
            raise AnalysisValidationError("kind must be examples or counter_examples.")
        doc = self._edit(project_id, None, visible_podcasts)
        before = doc.get("draft", {}).get("categories", [])
        category = next((c for c in before if c["id"] == category_id), None)
        if category is None:
            raise AnalysisNotFoundError("The category is no longer in the codebook draft.")
        unit = (example.get("source") or {}).get("unit_id")
        if unit and any((e.get("source") or {}).get("unit_id") == unit for e in category.get(kind, [])):
            raise AnalysisConflictError(f"This unit is already one of {category['name']}'s {kind.replace('_', ' ')}.")
        new = copy.deepcopy(before)
        target = next(c for c in new if c["id"] == category_id)
        target[kind] = [*target.get(kind, []), {**example, "added_by": actor, "added_at": self.now()}]
        new = validate_categories(new)
        doc["draft"]["categories"] = new
        word = "an example" if kind == "examples" else "a counter-example"
        self._record(doc, actor, f"codebook.{kind[:-1]}", f"Added {word} to {category['name']} from a reviewed coding.",
                     diff_categories(before, new))
        return self._save(doc)

    def record_event(self, project_id: str, actor: str, action: str, summary: str,
                     changes: Optional[List[Dict[str, Any]]] = None,
                     visible_podcasts: Optional[set] = None) -> Dict[str, Any]:
        """A history entry without a change to the project itself (e.g. a discarded suggestion)."""
        doc = self._edit(project_id, None, visible_podcasts)
        self._record(doc, actor, action, summary, changes or [])
        return self._save(doc)

    def put_prompt(self, project_id: str, settings: Any, actor: str, revision: Optional[int] = None,
                   visible_podcasts: Optional[set] = None) -> Dict[str, Any]:
        """Set the draft's adjustable prompt parts; they are frozen with the next version."""
        doc = self._edit(project_id, revision, visible_podcasts)
        new = validate_prompt_settings(settings)
        old = validate_prompt_settings(doc.get("draft", {}).get("prompt"))
        changes = diff_fields(old, new, PROMPT_FIELDS)
        if not changes:
            return doc
        doc["draft"]["prompt"] = new
        self._record(doc, actor, "prompt.settings", "Changed the prompt settings: "
                     + ", ".join(c["field"].replace("_", " ") for c in changes) + ".",
                     [{**c, "field": f"prompt.{c['field']}"} for c in changes])
        return self._save(doc)

    def freeze(self, project_id: str, note: str, actor: str, revision: Optional[int] = None,
               visible_podcasts: Optional[set] = None) -> Dict[str, Any]:
        """The draft becomes the next numbered version; it never changes afterwards."""
        doc = self._edit(project_id, revision, visible_podcasts)
        categories = doc.get("draft", {}).get("categories", [])
        problems = freeze_problems(categories)
        if problems:
            raise AnalysisValidationError(" ".join(problems))
        versions = doc.setdefault("versions", [])
        previous = versions[-1]["categories"] if versions else []
        changes = diff_categories(previous, categories)
        prompt = validate_prompt_settings(doc.get("draft", {}).get("prompt"))
        previous_prompt = validate_prompt_settings(versions[-1].get("prompt")) if versions else validate_prompt_settings({})
        changes += [{**c, "field": f"prompt.{c['field']}"} for c in diff_fields(previous_prompt, prompt, PROMPT_FIELDS)]
        if versions and not changes:
            raise AnalysisConflictError(f"The draft is the same as version {versions[-1]['version']}.")
        number = len(versions) + 1
        note = _text({"note": note}, "note")
        versions.append({"version": number, "frozen_at": self.now(), "frozen_by": actor, "note": note,
                         "categories": copy.deepcopy(categories), "prompt": prompt})
        self._record(doc, actor, "codebook.freeze", f"Froze the codebook as version {number}."
                     + (f" {note}" if note else ""), changes)
        return self._save(doc)


_projects: Optional[AnalysisProjects] = None


def get_analysis_projects() -> AnalysisProjects:
    global _projects
    if _projects is None:
        _projects = AnalysisProjects()
    return _projects
