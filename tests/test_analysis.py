"""Analysis projects with a user-owned, versioned codebook and a change history (#52)."""
import pytest

from test_access import api, as_  # noqa: F401 - the signed-in API client fixture and its tokens
from runner.analysis import (
    AnalysisConflictError,
    AnalysisNotFoundError,
    AnalysisProjects,
    AnalysisValidationError,
    diff_categories,
    validate_categories,
    validate_settings,
)


class NotFound(Exception):
    status_code = 404


class FakeIndices:
    def __init__(self, store):
        self.store = store

    def exists(self, index):
        return index in self.store.docs

    def create(self, index, body):
        self.store.docs[index] = {}


class FakeOpenSearch:
    def __init__(self):
        self.docs = {}
        self.indices = FakeIndices(self)

    def search(self, index, body):
        return {"hits": {"hits": [{"_id": k, "_source": v} for k, v in self.docs[index].items()]}}

    def get(self, index, id):
        if id not in self.docs.get(index, {}):
            raise NotFound("not_found")
        return {"_id": id, "_source": self.docs[index][id]}

    def index(self, index, id, body, refresh=False):
        import copy

        self.docs[index][id] = copy.deepcopy(body)

    def delete(self, index, id, refresh=False):
        self.docs[index].pop(id)


@pytest.fixture
def projects(monkeypatch):
    from runner import analysis

    monkeypatch.setattr(analysis, "_is_missing", lambda exc: isinstance(exc, NotFound))
    client = FakeOpenSearch()
    clock = iter(f"2026-12-02T10:{m:02d}:00+00:00" for m in range(60))
    return AnalysisProjects(lambda: client, now=lambda: next(clock))


PROJECT = {
    "title": "E-ID debate", "research_question": "How do speakers argue for a state e-ID?",
    "corpus": {"podcasts": ["Newsroom Daily"], "from": "2019-01-01", "to": "2020-12-31"},
    "unit": "segment", "context_unit": 1,
}
TRUST = {"name": "Trust in the state", "definition": "The speaker trusts state institutions with identity data.",
         "anchor_example": "Das Vertrauen liegt beim Staat.", "coding_rule": "Only explicit statements."}


# --- validation --------------------------------------------------------------------


def test_settings_need_a_question_and_a_corpus():
    with pytest.raises(AnalysisValidationError, match="research_question"):
        validate_settings({**PROJECT, "research_question": " "})
    with pytest.raises(AnalysisValidationError, match="at least one podcast"):
        validate_settings({**PROJECT, "corpus": {"podcasts": []}})
    with pytest.raises(AnalysisValidationError, match="after"):
        validate_settings({**PROJECT, "corpus": {"podcasts": ["A"], "from": "2021-01-01", "to": "2020-01-01"}})
    with pytest.raises(AnalysisValidationError, match="unit"):
        validate_settings({**PROJECT, "unit": "page"})
    assert validate_settings({"unit": "turn"}, partial=True) == {"unit": "turn"}


def test_categories_keep_their_id_and_names_are_unique():
    first = validate_categories([TRUST])
    assert first[0]["id"].startswith("c") and first[0]["origin"] == "deductive"
    assert validate_categories(first)[0]["id"] == first[0]["id"]
    with pytest.raises(AnalysisValidationError, match="Two categories are called"):
        validate_categories([TRUST, {**TRUST, "name": "trust in the state"}])
    with pytest.raises(AnalysisValidationError, match="origin"):
        validate_categories([{**TRUST, "origin": "guess"}])


def test_category_diff_matches_by_id():
    before = validate_categories([TRUST, {"name": "Privacy", "definition": "d"}])
    renamed = [{**before[0], "name": "Trust in state institutions"}, {"name": "Cost", "definition": "c"}]
    changes = diff_categories(before, validate_categories(renamed))
    assert [(c["change"], c["name"]) for c in changes] == [
        ("changed", "Trust in state institutions"), ("added", "Cost"), ("removed", "Privacy")]
    assert changes[0]["fields"] == [{"field": "name", "before": "Trust in the state", "after": "Trust in state institutions"}]


# --- projects ----------------------------------------------------------------------


def test_a_project_is_created_with_its_history(projects):
    doc = projects.create({**PROJECT, "categories": [TRUST]}, actor="anna")
    assert doc["project_id"].startswith("p") and doc["revision"] == 1 and doc["versions"] == []
    entry = doc["history"][0]
    assert (entry["actor"], entry["action"]) == ("anna", "project.create")
    assert {c["field"] for c in entry["changes"]} >= {"title", "research_question", "corpus", "categories"}
    assert projects.get(doc["project_id"])["title"] == "E-ID debate"


def test_settings_changes_record_before_and_after(projects):
    doc = projects.create(PROJECT, actor="anna")
    doc = projects.update_settings(doc["project_id"], {"unit": "turn", "title": "E-ID debate"}, "ben", revision=1)
    entry = doc["history"][-1]
    assert entry["changes"] == [{"field": "unit", "before": "segment", "after": "turn"}]
    assert entry["summary"] == "Changed unit." and doc["revision"] == 2
    unchanged = projects.update_settings(doc["project_id"], {"unit": "turn"}, "ben")
    assert unchanged["revision"] == 2  # nothing changed, nothing recorded


def test_a_save_on_an_old_revision_is_refused(projects):
    doc = projects.create(PROJECT, actor="anna")
    projects.put_draft(doc["project_id"], [TRUST], "anna", revision=1)
    with pytest.raises(AnalysisConflictError, match="changed since you opened it"):
        projects.put_draft(doc["project_id"], [], "ben", revision=1)


def test_draft_versions_and_diffs(projects):
    pid = projects.create(PROJECT, actor="anna")["project_id"]
    with pytest.raises(AnalysisValidationError, match="no categories"):
        projects.freeze(pid, "", "anna")
    doc = projects.put_draft(pid, [{**TRUST, "definition": ""}], "anna")
    with pytest.raises(AnalysisValidationError, match="has no definition"):
        projects.freeze(pid, "", "anna")
    doc = projects.put_draft(pid, [{**doc["draft"]["categories"][0], "definition": TRUST["definition"]}], "anna")
    doc = projects.freeze(pid, "First round", "anna", revision=doc["revision"])
    assert doc["versions"][0]["version"] == 1 and doc["versions"][0]["note"] == "First round"
    assert doc["history"][-1]["summary"] == "Froze the codebook as version 1. First round"
    with pytest.raises(AnalysisConflictError, match="same as version 1"):
        projects.freeze(pid, "", "anna")

    trust = doc["draft"]["categories"][0]
    doc = projects.put_draft(pid, [{**trust, "coding_rule": "Explicit or clearly implied."},
                                   {"name": "Fear of companies", "definition": "Distrust of private providers.",
                                    "origin": "inductive"}], "ben")
    assert doc["history"][-1]["summary"] == "Codebook draft: 1 added, 1 changed."
    assert doc["versions"][0]["categories"][0]["coding_rule"] == "Only explicit statements."  # frozen stays
    doc = projects.freeze(pid, "", "ben")
    diff = projects.diff(pid, "1", "2")
    assert [(c["change"], c["name"]) for c in diff["changes"]] == [
        ("changed", "Trust in the state"), ("added", "Fear of companies")]
    assert projects.diff(pid, "2", "draft")["changes"] == []
    assert projects.version(pid, 2)["frozen_by"] == "ben"
    with pytest.raises(AnalysisNotFoundError):
        projects.version(pid, 3)


def test_other_teams_projects_are_invisible(projects):
    pid = projects.create(PROJECT, actor="anna")["project_id"]
    assert [p["project_id"] for p in projects.list_projects({"Newsroom Daily"})] == [pid]
    assert projects.list_projects({"Lab Notes"}) == []
    with pytest.raises(AnalysisNotFoundError):
        projects.get(pid, {"Lab Notes"})
    with pytest.raises(AnalysisNotFoundError):
        projects.put_draft(pid, [TRUST], "lab", visible_podcasts={"Lab Notes"})


# --- API ---------------------------------------------------------------------------


def test_api_follows_teams_and_roles(monkeypatch, projects, api):
    import api_server

    api_client = api

    monkeypatch.setattr(api_server, "get_analysis_projects", lambda: projects)
    body = {**PROJECT, "categories": [TRUST]}
    assert api_client.post("/analysis/projects", headers=as_("news-viewer"), json=body).status_code == 403
    assert api_client.post("/analysis/projects", headers=as_("lab-editor"), json=body).status_code == 404
    created = api_client.post("/analysis/projects", headers=as_("news-editor"), json=body)
    assert created.status_code == 201
    pid = created.json()["project_id"]

    assert [p["project_id"] for p in api_client.get("/analysis/projects", headers=as_("news-viewer")).json()["projects"]] == [pid]
    assert api_client.get(f"/analysis/projects/{pid}", headers=as_("lab-editor")).status_code == 404
    moved = api_client.patch(f"/analysis/projects/{pid}", headers=as_("news-editor"),
                             json={"corpus": {"podcasts": ["Lab Notes"]}})
    assert moved.status_code == 404  # cannot move a project to another team's podcast

    stale = api_client.put(f"/analysis/projects/{pid}/codebook", headers=as_("news-editor"),
                           json={"revision": 0, "categories": []})
    assert stale.status_code == 409
    frozen = api_client.post(f"/analysis/projects/{pid}/versions", headers=as_("news-editor"), json={"note": "v1"})
    assert frozen.status_code == 201 and frozen.json()["versions"][0]["version"] == 1
    assert api_client.get(f"/analysis/projects/{pid}/diff?before=1", headers=as_("news-viewer")).json()["changes"] == []
    actions = [r["action"] for r in api_client.fakes.audit]
    assert "analysis.create" in actions and "analysis.freeze" in actions
    assert any(r.get("target", {}).get("project_id") == pid for r in api_client.fakes.audit)
