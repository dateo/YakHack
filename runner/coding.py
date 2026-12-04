"""
AI coding of an analysis project's corpus against a frozen codebook version (#52, slice 2).

A coding run takes one codebook version and codes every unit of the corpus:
- units come from the transcripts as the project defines them: one segment,
  one speaker's turn (consecutive segments of the same speaker), or a passage
  (consecutive segments up to about PASSAGE_WORDS words);
- the coder reads the unit with `context_unit` units before and after, the
  research question and every category (definition, anchor example, coding
  rule), and answers which categories apply (several may), each with the exact
  words of the unit that show it;
- material that fits no category is described in a few words ("residual"),
  which the inductive suggestions (slice 3) build on.

Each unit's result is stored as one document, also when no category applies:
agreement (Cohen's kappa) needs the absences too. A coding names its
category, the codebook version, the quote, speaker, time, model and prompt
version. Runs keep their progress in OpenSearch; a run interrupted by a
restart continues where it stopped, skipping coded units.

Storage: index yakhack-codings, documents with doc_type "run" or "unit".
"""

from __future__ import annotations

import asyncio
import json
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence

from logger import logger
from runner.podcast_admin import AdminUnavailableError, _default_client, _is_missing

CODINGS_INDEX = "yakhack-codings"
CODINGS_INDEX_BODY = {
    "mappings": {
        "properties": {
            "doc_type": {"type": "keyword"},
            "project_id": {"type": "keyword"},
            "run_id": {"type": "keyword"},
            "unit_id": {"type": "keyword"},
            "episode_id": {"type": "keyword"},
            "status": {"type": "keyword"},
            "category_ids": {"type": "keyword"},
            "version": {"type": "integer"},
            "start": {"type": "float"},
            "created_at": {"type": "date"},
            "codes": {"type": "object", "enabled": False},
            "rejected": {"type": "object", "enabled": False},
            "suggestions": {"type": "object", "enabled": False},
            "decisions": {"type": "object", "enabled": False},
            "passages": {"type": "object", "enabled": False},
            "summary_statements": {"type": "object", "enabled": False},
            "counts": {"type": "object", "enabled": False},
            "history": {"type": "object", "enabled": False},
            "sample_id": {"type": "keyword"},
            "coder": {"type": "keyword"},
            "unit_ids": {"type": "keyword"},
        }
    }
}
CODING_PROMPT_VERSION = "coding-4"  # editors' guidance and language (#53); fixed rules last
CODING_MAX_TOKENS = 400
PASSAGE_WORDS = 120
CONTEXT_CHARS = 1200  # per side
UNIT_CHARS = 3000
STOP_AFTER_FAILURES = 3  # the first units all failed: the model is likely unreachable, stop instead of failing every unit
EXAMPLES_IN_PROMPT = 3  # per category and kind, the newest: enough to show the line, small enough for the context
EXAMPLE_PROMPT_CHARS = 300
ACTIVE = ("queued", "running")
PAGE = 500


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# --- units -----------------------------------------------------------------------------


def _unit(episode_id: str, segments: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    first, last = segments[0], segments[-1]
    speakers = list(dict.fromkeys(str(s.get("speaker") or "") for s in segments if s.get("speaker")))
    return {
        "unit_id": f"{episode_id}:{first.get('segment_id', '').rsplit(':', 1)[-1]}",
        "episode_id": episode_id,
        "segment_ids": [s.get("segment_id", "") for s in segments],
        "speaker": ", ".join(speakers),
        "start": float(first.get("start") or 0.0),
        "end": float(last.get("end") or 0.0),
        "text": " ".join(str(s.get("text") or "").strip() for s in segments).strip(),
    }


def build_units(episode_id: str, segments: Sequence[Dict[str, Any]], unit: str) -> List[Dict[str, Any]]:
    """The episode's units of analysis, in transcript order; empty segments are skipped."""
    segments = [s for s in segments if str(s.get("text") or "").strip()]
    groups: List[List[Dict[str, Any]]] = []
    if unit == "segment":
        groups = [[s] for s in segments]
    elif unit == "turn":
        for s in segments:
            if groups and groups[-1][-1].get("speaker") == s.get("speaker"):
                groups[-1].append(s)
            else:
                groups.append([s])
    elif unit == "passage":
        words = 0
        for s in segments:
            if not groups or words >= PASSAGE_WORDS:
                groups.append([])
                words = 0
            groups[-1].append(s)
            words += len(str(s.get("text") or "").split())
    else:
        raise ValueError(f"Unknown unit {unit}.")
    return [_unit(episode_id, g) for g in groups]


def context_of(units: Sequence[Dict[str, Any]], index: int, size: int) -> Dict[str, str]:
    """The text of `size` units before and after, cut to CONTEXT_CHARS per side."""
    before = " ".join(u["text"] for u in units[max(0, index - size):index])
    after = " ".join(u["text"] for u in units[index + 1:index + 1 + size])
    return {"before": before[-CONTEXT_CHARS:], "after": after[:CONTEXT_CHARS]}


def in_period(published_at: Optional[str], corpus: Dict[str, Any]) -> bool:
    """Episodes without a date are kept only when the corpus names no period."""
    start, end = corpus.get("from"), corpus.get("to")
    if not start and not end:
        return True
    if not published_at:
        return False
    day = published_at[:10]
    return (not start or day >= start) and (not end or day <= end)


# --- prompt and answer -------------------------------------------------------------


def _short(text: str) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= EXAMPLE_PROMPT_CHARS else text[:EXAMPLE_PROMPT_CHARS - 1] + "…"


def category_block(c: Dict[str, Any]) -> str:
    """One category for the prompt, with its newest reviewed examples and counter-examples (#53)."""
    lines = [f"[{c['id']}] {c['name']}", f"  Definition: {c.get('definition') or '-'}",
             f"  Anchor example: {c.get('anchor_example') or '-'}", f"  Coding rule: {c.get('coding_rule') or '-'}"]
    for e in (c.get("examples") or [])[-EXAMPLES_IN_PROMPT:]:
        lines.append(f'  Also this category (confirmed by a reviewer): "{_short(e["text"])}"')
    for e in (c.get("counter_examples") or [])[-EXAMPLES_IN_PROMPT:]:
        reason = f" (because: {_short(e['reason'])})" if e.get("reason") else ""
        lines.append(f'  NOT this category (rejected by a reviewer): "{_short(e["text"])}"{reason}')
    return "\n".join(lines)


def coding_prompt_parts(project: Dict[str, Any], categories: Sequence[Dict[str, Any]], unit: Dict[str, Any],
                        context: Dict[str, str], settings: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """
    The coding prompt in parts (#53): "fixed" ones say how to use evidence and answer,
    "guidance" is what the project's editors added, the rest is the project's material.
    The fixed rules come last, so the editors' guidance cannot switch them off.
    """
    settings = settings or {}
    guidance = str(settings.get("coding_guidance") or "").strip()
    language = str(settings.get("language") or "").strip()
    parts = [{"kind": "fixed", "text": "You code a transcript excerpt for a qualitative content analysis."}]
    if guidance:
        parts.append({"kind": "guidance", "key": "coding_guidance",
                      "text": f"Guidance from the project's editors:\n{guidance}"})
    parts += [
        {"kind": "material", "text": f"Research question: {project.get('research_question')}"},
        {"kind": "material", "text": "Codebook:\n" + "\n\n".join(category_block(c) for c in categories)},
        {"kind": "material", "text": f"Context before (not to be coded): {context.get('before') or '-'}"},
        {"kind": "material", "text": f"UNIT TO CODE (speaker: {unit.get('speaker') or 'unknown'}):\n{str(unit.get('text') or '')[:UNIT_CHARS]}"},
        {"kind": "material", "text": f"Context after (not to be coded): {context.get('after') or '-'}"},
        {"kind": "fixed", "text": (
            "Rules that always apply: apply the codebook exactly as written: a category applies only if the UNIT "
            "itself meets its definition and its coding rule; check the coding rule before you apply a category. "
            "Several categories may apply; often none does. Do not invent categories. The context and the anchor "
            "examples only help you understand: never code what is said there, and never quote them.")},
        {"kind": "fixed", "text": (
            "Answer with JSON only:\n"
            '{"codes": [{"category": "<id in brackets>", "quote": "<words copied exactly from the UNIT that show it>", '
            '"confidence": <0 to 1>}], "residual": "<only if the UNIT says something that answers the research '
            'question and fits none of the categories: what, in a few words'
            + (f", written in {language}" if language else "")
            + '. Empty when a category applies or the unit is not relevant. Never a summary of the unit.>"}')},
    ]
    return parts


def coding_prompt(project: Dict[str, Any], categories: Sequence[Dict[str, Any]], unit: Dict[str, Any],
                  context: Dict[str, str], settings: Optional[Dict[str, Any]] = None) -> str:
    return "\n\n".join(p["text"] for p in coding_prompt_parts(project, categories, unit, context, settings))


def _norm(text: str) -> str:
    from runner.statements import _norm as norm

    return norm(text)


def parse_coding(reply: str, categories: Sequence[Dict[str, Any]], unit_text: str) -> Dict[str, Any]:
    """
    Valid codes only: known category ids, each once, with words that are in the unit.
    A code whose quote is not in the unit has no evidence: the model coded the context
    or the anchor example (36 of 61 codes with Gemma 3 4B, 2026-12-02). It is kept
    under "rejected" for transparency but does not count. An unreadable reply counts
    as failed, not as "no category applies".
    """
    known = {c["id"]: c for c in categories}
    by_name = {c["name"].casefold(): c for c in categories}
    match = re.search(r"\{.*\}", reply or "", re.S)
    try:
        data = json.loads(match.group(0)) if match else None
    except ValueError:
        data = None
    if not isinstance(data, dict) or not isinstance(data.get("codes", []), list):
        return {"status": "failed", "codes": [], "rejected": [], "residual": "", "error": "unreadable answer"}
    codes, rejected, seen, unit_norm = [], [], set(), _norm(unit_text)
    for item in data.get("codes") or []:
        if not isinstance(item, dict):
            continue
        key = str(item.get("category") or "").strip().strip("[]")
        category = known.get(key) or by_name.get(key.casefold())
        if category is None or category["id"] in seen:
            continue
        seen.add(category["id"])
        quote = str(item.get("quote") or "").strip()
        try:
            confidence = max(0.0, min(1.0, float(item.get("confidence"))))
        except (TypeError, ValueError):
            confidence = None
        code = {"category_id": category["id"], "category_name": category["name"], "quote": quote,
                "quote_found": bool(quote) and _norm(quote) in unit_norm, "confidence": confidence}
        (codes if code["quote_found"] else rejected).append(code)
    return {"status": "coded", "codes": codes, "rejected": rejected,
            "residual": str(data.get("residual") or "").strip()[:500]}


# --- store and runner --------------------------------------------------------------


class CodingStore:
    """Runs and unit results in OpenSearch; the client factory is injectable for tests."""

    def __init__(self, client_factory: Callable[[], Any] = _default_client, *, index: str = CODINGS_INDEX) -> None:
        self.client_factory = client_factory
        self.index = index
        self._ready = False

    def _client(self) -> Any:
        try:
            client = self.client_factory()
            if not self._ready:
                if not client.indices.exists(index=self.index):
                    client.indices.create(index=self.index, body=CODINGS_INDEX_BODY)
                else:  # an index from before the agreement fields (#52 slice 5): add them as keywords
                    fields = {k: CODINGS_INDEX_BODY["mappings"]["properties"][k] for k in ("sample_id", "coder", "unit_ids")}
                    try:
                        client.indices.put_mapping(index=self.index, body={"properties": fields})
                    except Exception as exc:  # noqa: BLE001 - dynamic mapping still works for new values
                        logger.warning(f" [CODING] keyword mapping for agreement fields not added: {exc}")
                self._ready = True
            return client
        except Exception as exc:
            raise AdminUnavailableError(str(exc)) from exc

    def put(self, doc_id: str, doc: Dict[str, Any]) -> None:
        try:
            self._client().index(index=self.index, id=doc_id, body=doc, refresh=True)
        except AdminUnavailableError:
            raise
        except Exception as exc:
            raise AdminUnavailableError(str(exc)) from exc

    def search(self, filters: List[Dict[str, Any]], *, sort: Optional[List[Any]] = None, size: int = PAGE,
               offset: int = 0) -> Dict[str, Any]:
        body: Dict[str, Any] = {"size": size, "from": offset, "query": {"bool": {"filter": filters}},
                                "track_total_hits": True}
        if sort:
            body["sort"] = sort
        try:
            result = self._client().search(index=self.index, body=body)
        except AdminUnavailableError:
            raise
        except Exception as exc:
            if _is_missing(exc):
                return {"total": 0, "docs": []}
            raise AdminUnavailableError(str(exc)) from exc
        hits = result.get("hits", {})
        total = hits.get("total", 0)
        return {"total": total.get("value", 0) if isinstance(total, dict) else total,
                "docs": [h["_source"] for h in hits.get("hits", [])]}

    def get(self, doc_id: str) -> Optional[Dict[str, Any]]:
        try:
            return self._client().get(index=self.index, id=doc_id)["_source"]
        except AdminUnavailableError:
            raise
        except Exception as exc:
            if _is_missing(exc):
                return None
            raise AdminUnavailableError(str(exc)) from exc

    def delete_project(self, project_id: str) -> int:
        """Remove every run, unit and suggestion of a project; the number of documents removed."""
        try:
            result = self._client().delete_by_query(index=self.index, body={"query": {"term": {"project_id": project_id}}},
                                                    refresh=True)
        except AdminUnavailableError:
            raise
        except Exception as exc:
            if _is_missing(exc):
                return 0
            raise AdminUnavailableError(str(exc)) from exc
        return int(result.get("deleted", 0))

    # samples coded by people (#52 slice 5)

    def samples(self, run_id: str) -> List[Dict[str, Any]]:
        return self.search([{"term": {"doc_type": "sample"}}, {"term": {"run_id": run_id}}],
                           sort=[{"created_at": {"order": "desc"}}], size=100)["docs"]

    def human_codings(self, sample_id: str, coder: Optional[str] = None) -> List[Dict[str, Any]]:
        filters = [{"term": {"doc_type": "human"}}, {"term": {"sample_id": sample_id}}]
        if coder:
            filters.append({"term": {"coder": coder}})
        out, offset = [], 0
        while True:
            page = self.search(filters, size=PAGE, offset=offset)
            out += page["docs"]
            offset += PAGE
            if offset >= page["total"] or not page["docs"]:
                return out

    def reviews(self, run_id: str) -> Dict[str, Dict[str, Any]]:
        """The run's review decisions by unit id (#53)."""
        out, offset = {}, 0
        while True:
            page = self.search([{"term": {"doc_type": "review"}}, {"term": {"run_id": run_id}}], size=PAGE, offset=offset)
            out.update({d["unit_id"]: d for d in page["docs"]})
            offset += PAGE
            if offset >= page["total"] or not page["docs"]:
                return out

    def units_by_id(self, run_id: str, unit_ids: Sequence[str]) -> Dict[str, Dict[str, Any]]:
        wanted = set(unit_ids)
        return {u["unit_id"]: u for u in self.all_units(run_id) if u["unit_id"] in wanted}

    def all_units(self, run_id: str) -> List[Dict[str, Any]]:
        """Every coded unit of a run, in transcript order."""
        out, offset = [], 0
        while True:
            page = self.units(run_id, size=PAGE, offset=offset)
            out += page["docs"]
            offset += PAGE
            if offset >= page["total"] or not page["docs"]:
                return out

    def runs(self, project_id: str) -> List[Dict[str, Any]]:
        found = self.search([{"term": {"doc_type": "run"}}, {"term": {"project_id": project_id}}],
                            sort=[{"created_at": {"order": "desc"}}], size=100)
        return found["docs"]

    def run(self, project_id: str, run_id: str) -> Optional[Dict[str, Any]]:
        return next((r for r in self.runs(project_id) if r["run_id"] == run_id), None)

    def coded_unit_ids(self, run_id: str) -> set:
        done, offset = set(), 0
        while True:
            page = self.search([{"term": {"doc_type": "unit"}}, {"term": {"run_id": run_id}}],
                               size=PAGE, offset=offset)
            done |= {d["unit_id"] for d in page["docs"] if d.get("status") == "coded"}
            offset += PAGE
            if offset >= page["total"] or not page["docs"]:
                return done

    def counts(self, run_id: str) -> Dict[str, int]:
        """Units per category in a run."""
        body = {"size": 0, "query": {"bool": {"filter": [{"term": {"doc_type": "unit"}}, {"term": {"run_id": run_id}}]}},
                "aggs": {"categories": {"terms": {"field": "category_ids", "size": 500}}}}
        try:
            result = self._client().search(index=self.index, body=body)
        except AdminUnavailableError:
            raise
        except Exception as exc:
            if _is_missing(exc):
                return {}
            raise AdminUnavailableError(str(exc)) from exc
        buckets = result.get("aggregations", {}).get("categories", {}).get("buckets", [])
        return {b["key"]: b["doc_count"] for b in buckets}

    def units(self, run_id: str, *, category_id: Optional[str] = None, size: int = 50,
              offset: int = 0) -> Dict[str, Any]:
        filters = [{"term": {"doc_type": "unit"}}, {"term": {"run_id": run_id}}]
        if category_id:
            filters.append({"term": {"category_ids": category_id}})
        return self.search(filters, sort=[{"episode_id": {"order": "asc"}}, {"start": {"order": "asc"}}],
                           size=size, offset=offset)


class CodingRunner:
    """
    Starts runs and codes their units one after another in the background. One run at
    a time per process: coding shares the language model with summaries and chat.
    """

    def __init__(self, store: CodingStore, library: Any, ask: Callable[[str, Optional[str]], str],
                 *, model_name: Callable[[Optional[str]], str], now: Callable[[], str] = utc_now) -> None:
        self.store = store
        self.library = library
        self.ask = ask
        self.model_name = model_name
        self.now = now
        self._lock = asyncio.Lock()
        self._cancelled: set = set()
        self._live: set = set()  # runs queued or running in this process

    # corpus

    def corpus_units(self, project: Dict[str, Any]) -> List[Dict[str, Any]]:
        corpus = project["corpus"]
        wanted = set(corpus.get("episode_ids") or [])
        units: List[Dict[str, Any]] = []
        for podcast in corpus["podcasts"]:
            for episode in self.library.list_episodes(podcast)["episodes"]:
                if wanted and episode["episode_id"] not in wanted:
                    continue
                if not in_period(episode.get("published_at"), corpus):
                    continue
                detail = self.library.get_episode(episode["episode_id"])
                episode_units = build_units(episode["episode_id"], detail.get("segments", []), project["unit"])
                for i, unit in enumerate(episode_units):
                    unit["context"] = context_of(episode_units, i, int(project.get("context_unit", 1)))
                    unit["podcast_name"] = podcast
                    unit["episode_title"] = detail.get("title") or episode.get("title")
                units.extend(episode_units)
        return units

    # runs

    def runs(self, project_id: str) -> List[Dict[str, Any]]:
        """The project's runs, newest first. Runs left active by a restart read as interrupted."""
        runs = self.store.runs(project_id)
        for i, run in enumerate(runs):
            if run["status"] in ACTIVE and run["run_id"] not in self._live:
                runs[i] = {**run, "status": "interrupted"}
                self.store.put(run["run_id"], runs[i])
        return runs

    def start(self, project: Dict[str, Any], version: Dict[str, Any], actor: str) -> Dict[str, Any]:
        active = [r for r in self.runs(project["project_id"]) if r["status"] in ACTIVE]
        if active:
            from runner.analysis import AnalysisConflictError

            raise AnalysisConflictError(f"Run {active[0]['run_id']} of this analysis is still {active[0]['status']}.")
        from runner.provenance import yakhack_version

        run = {
            "doc_type": "run", "run_id": f"r{uuid.uuid4().hex[:12]}", "project_id": project["project_id"],
            "version": version["version"], "status": "queued", "created_at": self.now(), "created_by": actor,
            "started_at": None, "finished_at": None, "total_units": None, "done_units": 0, "failed_units": 0,
            "error": None, "model": self.model_name(project.get("model")), "prompt_version": CODING_PROMPT_VERSION,
            "prompt_settings": version.get("prompt") or {},
            "temperature": 0, "unit": project["unit"], "context_unit": project.get("context_unit", 1),
            "yakhack_version": yakhack_version(),
        }
        self.store.put(run["run_id"], run)
        self._live.add(run["run_id"])
        return run

    def resume(self, project: Dict[str, Any], run: Dict[str, Any]) -> Dict[str, Any]:
        """Continue an interrupted or failed run; units already coded are skipped."""
        from runner.analysis import AnalysisConflictError

        if run["status"] not in ("interrupted", "failed"):
            raise AnalysisConflictError(f"Run {run['run_id']} is {run['status']}; only interrupted or failed runs resume.")
        active = [r for r in self.runs(project["project_id"]) if r["status"] in ACTIVE]
        if active:
            raise AnalysisConflictError(f"Run {active[0]['run_id']} of this analysis is still {active[0]['status']}.")
        run = {**run, "status": "queued", "finished_at": None, "error": None}
        self.store.put(run["run_id"], run)
        self._live.add(run["run_id"])
        return run

    def cancel(self, run: Dict[str, Any]) -> Dict[str, Any]:
        if run["status"] in ACTIVE:
            self._cancelled.add(run["run_id"])
            run = {**run, "status": "cancelled", "finished_at": self.now()}
            self.store.put(run["run_id"], run)
        return run

    async def execute(self, project: Dict[str, Any], version: Dict[str, Any], run: Dict[str, Any]) -> Dict[str, Any]:
        """Code every unit not yet coded in this run. Blocking work runs in a thread."""
        try:
            return await self._execute(project, version, run)
        finally:
            self._live.discard(run["run_id"])

    async def _execute(self, project: Dict[str, Any], version: Dict[str, Any], run: Dict[str, Any]) -> Dict[str, Any]:
        async with self._lock:
            if run["run_id"] in self._cancelled:
                return run
            run = {**run, "status": "running", "started_at": run.get("started_at") or self.now(), "error": None}
            self.store.put(run["run_id"], run)
            try:
                units = await asyncio.to_thread(self.corpus_units, project)
                done = await asyncio.to_thread(self.store.coded_unit_ids, run["run_id"])
                run["total_units"], run["done_units"] = len(units), len(done)
                self.store.put(run["run_id"], run)
                failures_in_a_row, coded_here = 0, 0
                for unit in units:
                    if run["run_id"] in self._cancelled:
                        run.update(status="cancelled", finished_at=self.now())
                        self.store.put(run["run_id"], run)
                        return run
                    if unit["unit_id"] in done:
                        continue
                    result = await asyncio.to_thread(self.code_unit, project, version, run, unit)
                    run["done_units"] += 1
                    run["failed_units"] += result["status"] == "failed"
                    if result["status"] == "failed":
                        failures_in_a_row += 1
                        if failures_in_a_row >= STOP_AFTER_FAILURES and not coded_here:
                            raise RuntimeError(
                                f"The first {failures_in_a_row} units could not be coded, so the run stopped; resume it "
                                f"once the language model answers again. Last error: {result.get('error')}")
                    else:
                        failures_in_a_row, coded_here = 0, coded_here + 1
                    if run["done_units"] % 10 == 0 or run["done_units"] == len(units):
                        self.store.put(run["run_id"], run)
                run.update(status="done", finished_at=self.now())
            except Exception as exc:  # noqa: BLE001 - a run records why it stopped
                logger.error(f" [CODING] Run {run['run_id']} failed: {exc}")
                run.update(status="failed", finished_at=self.now(), error=str(exc)[:500])
            self.store.put(run["run_id"], run)
            return run

    def code_unit(self, project: Dict[str, Any], version: Dict[str, Any], run: Dict[str, Any],
                  unit: Dict[str, Any]) -> Dict[str, Any]:
        prompt = coding_prompt(project, version["categories"], unit, unit.get("context", {}), version.get("prompt"))
        try:
            reply = self.ask(prompt, project.get("model"))
            result = parse_coding(reply, version["categories"], unit["text"])
        except Exception as exc:  # noqa: BLE001 - one unit's failure is recorded, the run goes on
            result = {"status": "failed", "codes": [], "rejected": [], "residual": "", "error": str(exc)[:300]}
        doc = {
            "doc_type": "unit", "run_id": run["run_id"], "project_id": project["project_id"],
            "version": version["version"], "unit_id": unit["unit_id"], "episode_id": unit["episode_id"],
            "podcast_name": unit.get("podcast_name"), "episode_title": unit.get("episode_title"),
            "segment_ids": unit["segment_ids"], "speaker": unit["speaker"], "start": unit["start"],
            "end": unit["end"], "text": unit["text"], "category_ids": [c["category_id"] for c in result["codes"]],
            "created_at": self.now(), "coder": "ai", "model": run["model"], **result,
        }
        self.store.put(f"{run['run_id']}:{unit['unit_id']}", doc)
        return doc


def category_counts(units: Iterable[Dict[str, Any]]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for unit in units:
        for category_id in unit.get("category_ids") or []:
            counts[category_id] = counts.get(category_id, 0) + 1
    return counts
