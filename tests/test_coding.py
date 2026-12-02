"""AI coding of an analysis corpus against a frozen codebook version (#52, slice 2)."""
import asyncio
import copy
import json

import pytest

from runner import coding
from runner.analysis import AnalysisConflictError
from runner.coding import CodingRunner, CodingStore, build_units, context_of, in_period, parse_coding

SEGMENTS = [
    {"segment_id": "ep1:0", "speaker": "Anna", "start": 0.0, "end": 4.0, "text": "Willkommen zur Sendung."},
    {"segment_id": "ep1:1", "speaker": "Ben", "start": 4.0, "end": 9.0, "text": "Das Vertrauen liegt beim Staat."},
    {"segment_id": "ep1:2", "speaker": "Ben", "start": 9.0, "end": 12.0, "text": "Nicht bei Konzernen."},
    {"segment_id": "ep1:3", "speaker": "Anna", "start": 12.0, "end": 15.0, "text": "  "},
    {"segment_id": "ep1:4", "speaker": "Anna", "start": 15.0, "end": 20.0, "text": "Was kostet das?"},
]
CATEGORIES = [
    {"id": "c1", "name": "Trust in the state", "definition": "Trusts the state with identity data.",
     "anchor_example": "Das Vertrauen liegt beim Staat.", "coding_rule": "Explicit only."},
    {"id": "c2", "name": "Distrust of companies", "definition": "Distrusts private providers."},
]


# --- units -------------------------------------------------------------------------


def test_units_by_segment_turn_and_passage(monkeypatch):
    segments = [u["unit_id"] for u in build_units("ep1", SEGMENTS, "segment")]
    assert segments == ["ep1:0", "ep1:1", "ep1:2", "ep1:4"]  # empty segment skipped
    turns = build_units("ep1", SEGMENTS, "turn")
    assert [(t["speaker"], t["text"]) for t in turns] == [
        ("Anna", "Willkommen zur Sendung."), ("Ben", "Das Vertrauen liegt beim Staat. Nicht bei Konzernen."),
        ("Anna", "Was kostet das?")]
    assert turns[1]["segment_ids"] == ["ep1:1", "ep1:2"] and (turns[1]["start"], turns[1]["end"]) == (4.0, 12.0)
    monkeypatch.setattr(coding, "PASSAGE_WORDS", 6)
    passages = build_units("ep1", SEGMENTS, "passage")
    assert [p["segment_ids"] for p in passages] == [["ep1:0", "ep1:1"], ["ep1:2", "ep1:4"]]


def test_context_and_period():
    units = build_units("ep1", SEGMENTS, "segment")
    assert context_of(units, 1, 1) == {"before": "Willkommen zur Sendung.", "after": "Nicht bei Konzernen."}
    assert context_of(units, 0, 0) == {"before": "", "after": ""}
    corpus = {"from": "2019-01-01", "to": "2019-12-31"}
    assert in_period("2019-06-01", corpus) and not in_period("2020-01-01", corpus) and not in_period(None, corpus)
    assert in_period(None, {})


# --- answers -----------------------------------------------------------------------


def test_parse_keeps_known_categories_once_and_checks_quotes():
    reply = 'Sure. {"codes": [{"category": "[c1]", "quote": "Das Vertrauen liegt beim Staat", "confidence": 0.9},' \
            ' {"category": "c1", "quote": "x"}, {"category": "Distrust of companies", "quote": "bei Banken",' \
            ' "confidence": 2}, {"category": "c9"}], "residual": "Kosten"}'
    result = parse_coding(reply, CATEGORIES, "Das Vertrauen liegt beim Staat. Nicht bei Konzernen.")
    assert result["status"] == "coded" and result["residual"] == "Kosten"
    assert [(c["category_id"], c["confidence"]) for c in result["codes"]] == [("c1", 0.9)]
    # "bei Banken" is not in the unit: no evidence, so it does not count, but it stays visible
    assert [(c["category_id"], c["quote_found"], c["confidence"]) for c in result["rejected"]] == [("c2", False, 1.0)]


def test_an_unreadable_answer_is_a_failure_not_an_absence():
    assert parse_coding("I cannot help.", CATEGORIES, "x")["status"] == "failed"
    assert parse_coding('{"codes": []}', CATEGORIES, "x") == {"status": "coded", "codes": [], "rejected": [],
                                                             "residual": ""}


def test_the_prompt_carries_question_codebook_unit_and_context():
    unit = build_units("ep1", SEGMENTS, "segment")[1]
    prompt = coding.coding_prompt({"research_question": "Why a state e-ID?"}, CATEGORIES, unit,
                                  {"before": "Willkommen.", "after": "Nicht bei Konzernen."})
    for part in ("Why a state e-ID?", "[c1] Trust in the state", "Coding rule: Explicit only.",
                 "UNIT TO CODE (speaker: Ben):\nDas Vertrauen liegt beim Staat.", "Context after (not to be coded)"):
        assert part in prompt


# --- runs --------------------------------------------------------------------------


class NotFound(Exception):
    pass


class FakeIndices:
    def __init__(self, client):
        self.client = client

    def exists(self, index):
        return self.client.made

    def create(self, index, body):
        self.client.made = True


class FakeSearch:
    """The term filters, sorts, paging and terms aggregation CodingStore uses."""

    def __init__(self):
        self.docs, self.made = {}, False
        self.indices = FakeIndices(self)

    def index(self, index, id, body, refresh=False):
        self.docs[id] = copy.deepcopy(body)

    def delete_by_query(self, index, body, refresh=False):
        (field, value), = body["query"]["term"].items()
        gone = [k for k, d in self.docs.items() if d.get(field) == value]
        for k in gone:
            del self.docs[k]
        return {"deleted": len(gone)}

    def get(self, index, id):
        if id not in self.docs:
            raise NotFound("not_found")
        return {"_source": copy.deepcopy(self.docs[id])}

    def search(self, index, body):
        def match(doc):
            for f in body["query"]["bool"]["filter"]:
                (field, value), = f["term"].items()
                have = doc.get(field)
                if not (value in have if isinstance(have, list) else have == value):
                    return False
            return True

        found = [d for d in self.docs.values() if match(d)]
        for key in reversed(body.get("sort") or []):
            (field, spec), = key.items()
            found.sort(key=lambda d: d.get(field) or 0, reverse=spec["order"] == "desc")
        if "aggs" in body:
            counts = {}
            for d in found:
                for c in d.get("category_ids") or []:
                    counts[c] = counts.get(c, 0) + 1
            return {"aggregations": {"categories": {"buckets": [{"key": k, "doc_count": v} for k, v in counts.items()]}}}
        start = body.get("from", 0)
        return {"hits": {"total": {"value": len(found)},
                         "hits": [{"_source": d} for d in found[start:start + body["size"]]]}}


class FakeLibrary:
    def list_episodes(self, podcast):
        return {"episodes": [{"episode_id": "ep1", "published_at": "2019-05-01", "title": "Folge 1"},
                             {"episode_id": "ep2", "published_at": "2021-01-01", "title": "Folge 2"}]}

    def get_episode(self, episode_id):
        return {"title": "Folge 1", "segments": SEGMENTS}


PROJECT = {"project_id": "p1", "research_question": "Why a state e-ID?", "unit": "segment", "context_unit": 1,
           "model": None, "corpus": {"podcasts": ["Newsroom Daily"], "episode_ids": [], "from": "2019-01-01",
                                     "to": "2019-12-31"}}
VERSION = {"version": 1, "categories": CATEGORIES}


def judge(prompt, model):
    unit = prompt.split("UNIT TO CODE")[1].split("\n")[1]
    if "Vertrauen" in unit:
        return json.dumps({"codes": [{"category": "c1", "quote": "Das Vertrauen liegt beim Staat", "confidence": 0.9}]})
    if "Konzernen" in unit:
        return json.dumps({"codes": [{"category": "c2", "quote": "Nicht bei Konzernen", "confidence": 0.7}]})
    if "kostet" in unit:
        return "no idea"
    return json.dumps({"codes": [], "residual": ""})


@pytest.fixture
def runner(monkeypatch):
    monkeypatch.setattr(coding, "_is_missing", lambda exc: isinstance(exc, NotFound))
    client = FakeSearch()
    return CodingRunner(CodingStore(lambda: client), FakeLibrary(), judge, model_name=lambda m: m or "gemma3:4b")


def test_a_run_codes_every_unit_and_keeps_absences(runner):
    run = runner.start(PROJECT, VERSION, "anna")
    assert run["status"] == "queued" and run["model"] == "gemma3:4b" and run["prompt_version"] == "coding-4"
    done = asyncio.run(runner.execute(PROJECT, VERSION, run))
    assert (done["status"], done["total_units"], done["done_units"], done["failed_units"]) == ("done", 4, 4, 1)
    units = runner.store.units(run["run_id"])["docs"]
    assert [u["unit_id"] for u in units] == ["ep1:0", "ep1:1", "ep1:2", "ep1:4"]  # ep2 is outside the period
    assert units[0]["category_ids"] == [] and units[0]["status"] == "coded"  # an absence, stored
    trust = units[1]
    assert (trust["codes"][0]["category_name"], trust["speaker"], trust["start"], trust["version"]) == (
        "Trust in the state", "Ben", 4.0, 1)
    assert units[3]["status"] == "failed"
    assert runner.store.counts(run["run_id"]) == {"c1": 1, "c2": 1}
    assert [u["unit_id"] for u in runner.store.units(run["run_id"], category_id="c2")["docs"]] == ["ep1:2"]


def test_one_active_run_per_project_and_restarts_read_as_interrupted(runner):
    run = runner.start(PROJECT, VERSION, "anna")
    with pytest.raises(AnalysisConflictError, match="still queued"):
        runner.start(PROJECT, VERSION, "ben")
    runner._live.clear()  # as after a restart
    assert runner.runs("p1")[0]["status"] == "interrupted"
    resumed = runner.resume(PROJECT, runner.runs("p1")[0])
    assert resumed["status"] == "queued" and asyncio.run(runner.execute(PROJECT, VERSION, resumed))["status"] == "done"
    with pytest.raises(AnalysisConflictError, match="only interrupted or failed"):
        runner.resume(PROJECT, runner.runs("p1")[0])


def test_resuming_skips_units_already_coded(runner):
    asked = []
    runner.ask = lambda prompt, model: asked.append(prompt) or judge(prompt, model)
    run = runner.start(PROJECT, VERSION, "anna")
    units = runner.corpus_units(PROJECT)
    runner.code_unit(PROJECT, VERSION, run, units[0])
    asked.clear()
    asyncio.run(runner.execute(PROJECT, VERSION, run))
    assert len(asked) == 3


def test_a_cancelled_run_stops_and_stays_cancelled(runner):
    run = runner.start(PROJECT, VERSION, "anna")
    cancelled = runner.cancel(run)
    assert cancelled["status"] == "cancelled"
    asyncio.run(runner.execute(PROJECT, VERSION, run))
    assert runner.runs("p1")[0]["status"] == "cancelled" and runner.store.units(run["run_id"])["total"] == 0


# --- API ---------------------------------------------------------------------------

from test_access import api, as_  # noqa: E402,F401 - the signed-in API client fixture and its tokens


def test_api_starts_runs_and_lists_codings(monkeypatch, runner, api):
    import api_server
    from runner.analysis import AnalysisProjects
    from test_analysis import FakeOpenSearch, NotFound as ProjectNotFound

    from runner import analysis

    monkeypatch.setattr(analysis, "_is_missing", lambda exc: isinstance(exc, (ProjectNotFound, NotFound)))
    client = FakeOpenSearch()
    projects = AnalysisProjects(lambda: client)
    launched = []
    monkeypatch.setattr(api_server, "get_analysis_projects", lambda: projects)
    monkeypatch.setattr(api_server, "get_coding_runner", lambda: runner)
    monkeypatch.setattr(api_server, "_launch", launched.append)

    created = projects.create({"title": "E-ID", "research_question": "Why a state e-ID?",
                               "corpus": PROJECT["corpus"], "categories": CATEGORIES}, "anna")
    pid = created["project_id"]
    projects.freeze(pid, "", "anna")
    path = f"/analysis/projects/{pid}/runs"
    assert api.post(path, headers=as_("news-viewer"), json={"version": 1}).status_code == 403
    assert api.post(path, headers=as_("lab-editor"), json={"version": 1}).status_code == 404
    assert api.post(path, headers=as_("news-editor"), json={"version": 2}).status_code == 404
    started = api.post(path, headers=as_("news-editor"), json={"version": 1})
    assert started.status_code == 202
    run_id = started.json()["run_id"]
    assert api.post(path, headers=as_("news-editor"), json={"version": 1}).status_code == 409

    asyncio.run(launched[0])
    run = api.get(f"{path}/{run_id}", headers=as_("news-viewer")).json()
    assert run["status"] == "done" and run["category_counts"] == {"c1": 1, "c2": 1}
    units = api.get(f"{path}/{run_id}/units?category_id=c1", headers=as_("news-viewer")).json()
    assert [u["unit_id"] for u in units["docs"]] == ["ep1:1"] and units["total"] == 1
    assert api.get(f"{path}/{run_id}", headers=as_("lab-editor")).status_code == 404
    assert api.get(f"{path}/nope", headers=as_("news-viewer")).status_code == 404
    assert "analysis.run" in [r["action"] for r in api.fakes.audit]

    # deleting the project removes its runs and codings too
    assert api.delete(f"/analysis/projects/{pid}", headers=as_("lab-editor")).status_code == 404
    deleted = api.delete(f"/analysis/projects/{pid}", headers=as_("news-editor"))
    assert deleted.status_code == 200 and deleted.json()["deleted_coding_documents"] == 5  # the run and its 4 units
    assert api.get(f"/analysis/projects/{pid}", headers=as_("news-viewer")).status_code == 404
    assert runner.store.runs(pid) == []


def test_coding_runs_on_the_judges_server_and_model(monkeypatch):
    import types

    import api_server
    from runner import llm, statements

    calls = []
    judge_client = types.SimpleNamespace(complete=lambda prompt, **kw: calls.append(kw) or "{}")
    monkeypatch.setattr(llm, "get_judge_client", lambda: judge_client)
    monkeypatch.setattr(statements, "judge_model", lambda: "gemma3:12b")
    monkeypatch.setattr(api_server, "_coding_runner", None)
    runner = api_server.get_coding_runner()
    runner.ask("p", None)
    runner.ask("p", "mistral")
    assert [c["model"] for c in calls] == ["gemma3:12b", "mistral"] and calls[0]["temperature"] == 0.0
    assert runner.model_name(None) == "gemma3:12b"


def test_a_run_stops_when_the_model_does_not_answer(runner):
    def down(prompt, model):
        raise RuntimeError("The language model at http://127.0.0.1:52625/v1 could not be reached")

    runner.ask = down
    run = runner.start(PROJECT, VERSION, "anna")
    stopped = asyncio.run(runner.execute(PROJECT, VERSION, run))
    assert stopped["status"] == "failed" and stopped["done_units"] == 3
    assert "could not be reached" in stopped["error"] and "resume it" in stopped["error"]
    runner.ask = judge  # the model is back: resuming codes every unit, the failed ones included
    resumed = asyncio.run(runner.execute(PROJECT, VERSION, runner.resume(PROJECT, runner.runs("p1")[0])))
    assert resumed["status"] == "done" and runner.store.units(run["run_id"])["total"] == 4
