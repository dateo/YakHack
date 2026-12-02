"""Inductive category suggestions from a coding run's residual notes (#52, slice 3)."""
import asyncio
import json

import pytest

from runner import suggestions
from runner.suggestions import anchor_text, batches, parse_proposals, residual_notes, suggest
from test_access import api, as_  # noqa: F401 - the signed-in API client fixture and its tokens
from test_coding import CATEGORIES, PROJECT, runner  # noqa: F401 - the coding runner fixture

UNITS = [
    {"unit_id": "ep1:0", "status": "coded", "residual": "", "text": "Willkommen."},
    {"unit_id": "ep1:1", "status": "coded", "residual": "E-ID als Login für E-Commerce", "start": 4.0,
     "text": "Beim Bund gibt es die Ansicht, es sei ein Login, man könne damit E-Commerce betreiben."},
    {"unit_id": "ep1:2", "status": "coded", "residual": "E-ID für politische Teilhabe statt Login", "start": 9.0,
     "text": "Unsere Position ist, wir wollen, dass die E-ID genutzt wird zur politischen Teilhabe."},
    {"unit_id": "ep1:3", "status": "failed", "residual": "ignored", "text": "?"},
    {"unit_id": "ep1:4", "status": "coded", "residual": "Introduction to a topic", "start": 20.0, "text": "Genau."},
]
PROPOSAL = {"categories": [
    {"name": "Purpose of the e-ID", "definition": "What the e-ID is for: login and commerce or political participation.",
     "coding_rule": "Statements about intended uses.", "notes": [1, 2, 9], "anchor": 2},
    {"name": "Filler", "definition": "Introductions.", "notes": [3]},
    {"name": "Trust in the state", "definition": "Duplicate of an existing one.", "notes": [1, 2]},
]}


def test_notes_and_batches():
    notes = residual_notes(UNITS)
    assert [(n["n"], n["unit"]["unit_id"]) for n in notes] == [(1, "ep1:1"), (2, "ep1:2"), (3, "ep1:4")]
    assert [len(b) for b in batches(notes, limit=90)] == [2, 1]


def test_proposals_keep_only_real_note_numbers():
    found = parse_proposals(json.dumps(PROPOSAL), {1, 2, 3})
    assert found[0]["notes"] == [1, 2] and found[0]["anchor"] == 2
    assert parse_proposals(json.dumps({"categories": [{"name": "x", "definition": "d", "notes": [5], "anchor": 9}]}),
                           {1})[0] == {"name": "x", "definition": "d", "coding_rule": "", "notes": [], "anchor": None}
    assert parse_proposals("no json", {1}) == []


def test_anchor_examples_are_the_units_own_words():
    long = {"text": "Erster Satz ist recht lang und erzählt einiges. " * 10}
    assert anchor_text(long).endswith("einiges.") and len(anchor_text(long)) <= 300


def test_suggestions_need_support_and_must_be_new():
    asked = []
    found = suggest({"research_question": "Why a state e-ID?"}, CATEGORIES, UNITS,
                    lambda prompt: asked.append(prompt) or json.dumps(PROPOSAL))
    assert [s["name"] for s in found] == ["Purpose of the e-ID"]  # filler has one note, the other exists
    s = found[0]
    assert s["origin"] == "inductive" and s["status"] == "open"
    assert s["anchor_example"] == UNITS[2]["text"] and s["anchor_unit_id"] == "ep1:2"
    assert [u["unit_id"] for u in s["units"]] == ["ep1:1", "ep1:2"]
    assert "Why a state e-ID?" in asked[0] and "- Trust in the state:" in asked[0] and "3. Introduction" in asked[0]


def test_several_batches_are_merged(monkeypatch):
    monkeypatch.setattr(suggestions, "BATCH_CHARS", 90)
    prompts = []

    def ask(prompt):
        prompts.append(prompt)
        if prompt.startswith("These category proposals"):
            return json.dumps({"categories": [{"name": "Purpose of the e-ID", "definition": "d", "notes": [1, 2, 3]}]})
        if "1. E-ID" in prompt:
            return json.dumps({"categories": [{"name": "Login", "definition": "d", "notes": [1, 2]}]})
        return json.dumps({"categories": [{"name": "Other", "definition": "d", "notes": [3]}]})

    found = suggest({"research_question": "q"}, [], UNITS, ask)
    assert len(prompts) == 3 and [s["name"] for s in found] == ["Purpose of the e-ID"]
    assert len(found[0]["units"]) == 3


# --- API ---------------------------------------------------------------------------


def test_api_suggests_accepts_discards_and_recodes(monkeypatch, runner, api):  # noqa: F811
    import api_server
    from runner import analysis, coding, llm, statements
    from runner.analysis import AnalysisProjects
    from test_analysis import FakeOpenSearch, NotFound as ProjectNotFound
    from test_coding import NotFound

    monkeypatch.setattr(analysis, "_is_missing", lambda exc: isinstance(exc, (ProjectNotFound, NotFound)))
    client = FakeOpenSearch()
    projects = AnalysisProjects(lambda: client)
    launched = []
    monkeypatch.setattr(api_server, "get_analysis_projects", lambda: projects)
    monkeypatch.setattr(api_server, "get_coding_runner", lambda: runner)
    monkeypatch.setattr(api_server, "_launch", launched.append)
    proposal = {"categories": [{"name": "Cost", "definition": "Costs of the e-ID.", "notes": [1, 2], "anchor": 1},
                               {"name": "Other", "definition": "Something else.", "notes": [1, 2]}]}
    monkeypatch.setattr(llm, "get_judge_client", lambda: type("J", (), {
        "complete": staticmethod(lambda prompt, **kw: json.dumps(proposal))})())
    monkeypatch.setattr(statements, "judge_model", lambda: "gemma3:12b")
    # the coding judge leaves a residual on two units
    runner.ask = lambda prompt, model: json.dumps({"codes": [], "residual": "Kosten der E-ID"})

    pid = projects.create({"title": "E-ID", "research_question": "Why a state e-ID?", "corpus": PROJECT["corpus"],
                           "categories": CATEGORIES}, "anna")["project_id"]
    projects.freeze(pid, "", "anna")
    base = f"/analysis/projects/{pid}/runs"
    run_id = api.post(base, headers=as_("news-editor"), json={"version": 1}).json()["run_id"]
    path = f"{base}/{run_id}/suggestions"
    assert api.post(path, headers=as_("news-editor")).status_code == 409  # run not finished
    asyncio.run(launched.pop())

    assert api.post(path, headers=as_("news-viewer")).status_code == 403
    assert api.post(path, headers=as_("news-editor")).json()["status"] == "generating"
    asyncio.run(launched.pop())
    found = api.get(path, headers=as_("news-viewer")).json()
    assert found["status"] == "done" and [s["name"] for s in found["suggestions"]] == ["Cost", "Other"]
    cost, other = found["suggestions"]

    accepted = api.post(f"{path}/{cost['suggestion_id']}/accept", headers=as_("news-editor"),
                        json={"definition": "Costs of the e-ID for citizens."})
    assert accepted.status_code == 200
    draft = accepted.json()["draft"]["categories"]
    assert (draft[-1]["name"], draft[-1]["origin"], draft[-1]["definition"]) == (
        "Cost", "inductive", "Costs of the e-ID for citizens.")
    assert draft[-1]["anchor_example"] == cost["anchor_example"]
    assert accepted.json()["history"][-1]["action"] == "suggestion.accept"
    assert api.post(f"{path}/{cost['suggestion_id']}/accept", headers=as_("news-editor"), json={}).status_code == 409

    discarded = api.post(f"{path}/{other['suggestion_id']}/discard", headers=as_("news-editor"),
                         json={"reason": "Too vague."})
    assert [s["status"] for s in discarded.json()["suggestions"]] == ["accepted", "discarded"]
    history = projects.get(pid)["history"]
    assert history[-1]["action"] == "suggestion.discard" and "Too vague." in history[-1]["summary"]

    frozen = api.post(f"/analysis/projects/{pid}/versions", headers=as_("news-editor"),
                      json={"note": "with Cost", "start_run": True})
    assert frozen.status_code == 201
    assert frozen.json()["started_run"]["version"] == 2 and len(launched) == 1
    actions = [r["action"] for r in api.fakes.audit]
    assert {"analysis.suggest", "analysis.suggestion_accept", "analysis.suggestion_discard"} <= set(actions)


def test_a_fragment_is_no_anchor_example():
    units = [{"unit_id": "a", "status": "coded", "residual": "supporters", "text": "Wir hatten auch einige"},
             {"unit_id": "b", "status": "coded", "residual": "supporters in parliament",
              "text": "Unterstützer, das sind Parlamentarier, die haben unser Anliegen unterstützt."}]
    reply = json.dumps({"categories": [{"name": "Support", "definition": "d", "notes": [1, 2], "anchor": 1}]})
    found = suggest({"research_question": "q"}, [], units, lambda prompt: reply)
    assert found[0]["anchor_unit_id"] == "b"
