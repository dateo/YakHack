"""Visible, versioned prompt templates: editors adjust guidance and language; the rules stay fixed (#53, slice 4)."""
import asyncio

import pytest

from runner.analysis import AnalysisValidationError, validate_prompt_settings
from runner.coding import coding_prompt, coding_prompt_parts
from runner.suggestions import suggest_prompt
from test_access import api, as_  # noqa: F401 - the signed-in API client fixture and its tokens
from test_analysis import PROJECT as ANALYSIS_PROJECT, TRUST, projects  # noqa: F401 - the projects fixture
from test_coding import CATEGORIES, PROJECT, runner  # noqa: F401 - the coding runner fixture

SETTINGS = {"coding_guidance": "Code strictly: only explicit statements count.", "suggestion_guidance": "Focus on arguments.",
            "language": "Deutsch"}


def test_settings_are_limited_to_the_adjustable_parts():
    assert validate_prompt_settings(None) == {"coding_guidance": "", "suggestion_guidance": "", "language": ""}
    with pytest.raises(AnalysisValidationError, match="Not adjustable: answer_format"):
        validate_prompt_settings({"answer_format": "free text"})
    with pytest.raises(AnalysisValidationError, match="longer than"):
        validate_prompt_settings({"coding_guidance": "x" * 2001})


def test_guidance_comes_before_the_fixed_rules_which_come_last():
    parts = coding_prompt_parts({"research_question": "Why?"}, CATEGORIES, {"speaker": "Ben", "text": "Text."}, {}, SETTINGS)
    kinds = [p["kind"] for p in parts]
    assert kinds[:2] == ["fixed", "guidance"] and kinds[-2:] == ["fixed", "fixed"]
    prompt = coding_prompt({"research_question": "Why?"}, CATEGORIES, {"speaker": "Ben", "text": "Text."}, {}, SETTINGS)
    assert prompt.index("Code strictly") < prompt.index("Rules that always apply")
    assert "written in Deutsch" in prompt and "words copied exactly from the UNIT" in prompt
    plain = coding_prompt({"research_question": "Why?"}, CATEGORIES, {"speaker": "Ben", "text": "Text."}, {})
    assert "Guidance from the project's editors" not in plain and "written in" not in plain
    notes = [{"n": 1, "note": "x"}]
    suggestion = suggest_prompt({"research_question": "Why?"}, CATEGORIES, notes, SETTINGS)
    assert "Focus on arguments." in suggestion and "in Deutsch" in suggestion


def test_settings_are_versioned_with_the_codebook(projects):  # noqa: F811
    pid = projects.create({**ANALYSIS_PROJECT, "categories": [TRUST]}, "anna")["project_id"]
    projects.freeze(pid, "", "anna")
    doc = projects.put_prompt(pid, SETTINGS, "ben")
    entry = doc["history"][-1]
    assert entry["action"] == "prompt.settings" and {c["field"] for c in entry["changes"]} == {
        "prompt.coding_guidance", "prompt.suggestion_guidance", "prompt.language"}
    assert doc["versions"][0]["prompt"]["coding_guidance"] == ""  # frozen stays
    doc = projects.freeze(pid, "stricter", "ben")  # a prompt change alone is a change worth a version
    assert doc["versions"][1]["prompt"] == SETTINGS
    assert projects.put_prompt(pid, SETTINGS, "ben")["revision"] == doc["revision"]  # nothing changed


def test_api_shows_and_saves_prompts_and_runs_record_them(monkeypatch, runner, api):  # noqa: F811
    import api_server
    from runner import analysis
    from runner.analysis import AnalysisProjects
    from test_analysis import FakeOpenSearch, NotFound as ProjectNotFound
    from test_coding import NotFound

    monkeypatch.setattr(analysis, "_is_missing", lambda exc: isinstance(exc, (ProjectNotFound, NotFound)))
    client = FakeOpenSearch()
    store = AnalysisProjects(lambda: client)
    launched = []
    monkeypatch.setattr(api_server, "get_analysis_projects", lambda: store)
    monkeypatch.setattr(api_server, "get_coding_runner", lambda: runner)
    monkeypatch.setattr(api_server, "_launch", launched.append)
    pid = store.create({"title": "E-ID", "research_question": "Why?", "corpus": PROJECT["corpus"],
                        "categories": CATEGORIES}, "anna")["project_id"]

    path = f"/analysis/projects/{pid}/prompt"
    assert api.put(path, headers=as_("news-viewer"), json=SETTINGS).status_code == 403
    assert api.put(path, headers=as_("news-editor"), json={**SETTINGS, "answer_format": "x"}).status_code == 200  # extra ignored
    shown = api.get(f"/analysis/projects/{pid}/prompts", headers=as_("news-viewer")).json()
    assert shown["settings"] == SETTINGS
    kinds = [p["kind"] for p in shown["coding"]["parts"]]
    assert "guidance" in kinds and kinds[-1] == "fixed" and shown["coding"]["prompt_version"] == "coding-4"
    assert "<a sentence of the summary>" in shown["read_only"]["support_check"]["text"]
    assert "Belege jeden Satz" in shown["read_only"]["summary"]["text"]
    assert api.get(f"/analysis/projects/{pid}/prompts", params={"version": "9"}, headers=as_("news-viewer")).status_code == 404

    store.freeze(pid, "", "anna")
    run = api.post(f"/analysis/projects/{pid}/runs", headers=as_("news-editor"), json={"version": 1}).json()
    assert run["prompt_settings"] == SETTINGS and run["prompt_version"] == "coding-4"
    asked = []
    runner.ask = lambda prompt, model: asked.append(prompt) or '{"codes": []}'
    asyncio.run(launched.pop())
    assert all("Code strictly" in p for p in asked) and asked
