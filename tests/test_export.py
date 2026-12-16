"""CSV exports with citations for a thesis (#54, slice 1)."""
import asyncio
import csv
import io

import pytest

from runner.citations import cite, clock
from runner.export import coding_rows, codings_csv, statement_rows
from test_access import api, as_  # noqa: F401 - the signed-in API client fixture and its tokens
from test_coding import CATEGORIES, PROJECT, FakeLibrary, runner  # noqa: F401 - the coding runner fixture

EPISODE = {"podcast_name": "Netzpolitik Podcast", "title": "Schweiz: Netzpolitik zwischen Bodensee und Matterhorn",
           "published_at": "2019-12-28"}


def test_citations_in_both_styles():
    assert cite("apa", EPISODE, 754) == {
        "in_text": "(Netzpolitik Podcast, 2019, 12:34)",
        "reference": "Netzpolitik Podcast. (2019, December 28). Schweiz: Netzpolitik zwischen Bodensee und Matterhorn "
                     "[Audio recording]."}
    assert cite("de", EPISODE, 3725) == {
        "in_text": "(Netzpolitik Podcast 2019, Min. 1:02:05)",
        "reference": "Netzpolitik Podcast (28.12.2019): Schweiz: Netzpolitik zwischen Bodensee und Matterhorn. Audioaufnahme."}
    undated = {**EPISODE, "published_at": None}
    assert cite("apa", undated, 0)["in_text"] == "(Netzpolitik Podcast, n.d., 0:00)"
    assert cite("de", undated, 0)["reference"].startswith("Netzpolitik Podcast (o. J.)")
    assert cite("mla", EPISODE, 1)["in_text"] == "(Netzpolitik Podcast, 2019, 0:01)"  # unknown: the default
    assert clock(12.9) == "0:12"


UNIT = {"unit_id": "ep1:1", "episode_id": "ep1", "status": "coded", "start": 4.0, "speaker": "Ben",
        "text": "Das Vertrauen liegt beim Staat.", "category_ids": ["c1"],
        "codes": [{"category_id": "c1", "category_name": "Trust in the state", "quote": "Das Vertrauen", "confidence": 0.9}]}
RUN = {"run_id": "r1", "version": 1, "model": "gemma3:12b", "prompt_version": "coding-4", "temperature": 0}


def test_coding_rows_carry_review_and_citation():
    review = {"decisions": [{"category_id": "c1", "verdict": "rejected", "reason": "Only the survey."},
                            {"category_id": "c2", "verdict": "added", "reason": "Banks."}],
              "reviewer": "anna", "reviewed_at": "2026-12-02T10:00:00Z"}
    rows = coding_rows({"title": "E-ID", "citation_style": "de"}, RUN, CATEGORIES,
                       [UNIT, {**UNIT, "unit_id": "ep1:2", "status": "failed"}], {"ep1:1": review},
                       {"ep1": {**EPISODE, "podcast_name": "Netzpolitik Podcast"}})
    assert [(r["category"], r["origin"], r["review"], r["counts_after_review"]) for r in rows] == [
        ("Trust in the state", "ai", "rejected", "no"), ("Distrust of companies", "reviewer", "added", "yes")]
    first = rows[0]
    assert (first["quote"], first["time"], first["speaker"], first["codebook_version"], first["model"]) == (
        "Das Vertrauen", "0:04", "Ben", 1, "gemma3:12b")
    assert first["citation"] == "(Netzpolitik Podcast 2019, Min. 0:04)" and first["review_reason"] == "Only the survey."
    assert (first["confidence_band"], first["temperature"], rows[1]["confidence_band"]) == ("high", 0, "")
    open_rows = coding_rows({"title": "E-ID"}, RUN, CATEGORIES, [UNIT], {}, {})
    assert open_rows[0]["review"] == "open" and open_rows[0]["citation"].endswith("n.d., 0:04)")


def test_rows_say_whether_the_quote_is_still_in_the_transcript():
    def current(text):
        segments = [{"segment_id": "ep1:7", "start": 5.0, "end": 8.0, "text": text}]
        return coding_rows({"title": "E-ID"}, RUN, CATEGORIES, [UNIT], {}, {}, {"ep1": segments})[0]["quote_current"]

    assert (current("Ja. Das Vertrauen liegt beim Staat."), current("Das Vertrauen liegt beim Start.")) == ("yes", "no")
    assert coding_rows({"title": "E-ID"}, RUN, CATEGORIES, [UNIT], {}, {})[0]["quote_current"] == ""  # not looked up
    episode = {**EPISODE, "summary_statements": [
        {"text": "A.", "status": "supported", "evidence": [{"start": 1, "quote": "a"}, {"start": 2, "quote": "b", "changed": True}]},
        {"text": "B.", "status": "supported", "evidence": [{"start": 1, "quote": "a"}]},
        {"text": "C.", "status": "uncited", "evidence": []}]}
    assert [r["quotes_current"] for r in statement_rows([episode], "apa")] == ["no", "yes", ""]


def test_csv_opens_in_a_spreadsheet():
    text = codings_csv({"title": "E-ID"}, RUN, CATEGORIES, [UNIT], {}, {"ep1": EPISODE}, delimiter=";")
    assert text.startswith("﻿project;run_id;")
    rows = list(csv.DictReader(io.StringIO(text.lstrip("﻿")), delimiter=";"))
    assert rows[0]["quote"] == "Das Vertrauen" and rows[0]["confidence"] == "0.9"


def test_statement_rows():
    episode = {**EPISODE, "episode_id": "ep1", "summary_statements": [
        {"text": "Die Mehrheit will eine staatliche E-ID.", "status": "supported", "support": {"confidence": 0.9},
         "evidence": [{"start": 431, "quote": "87 % wollen eine E-ID vom Staat."}],
         "review": {"verdict": "rejected", "reason": "Übertrieben.", "reviewer": "anna", "reviewed_at": "t", "outdated": False}},
        {"text": "Ohne Quelle.", "status": "uncited", "evidence": []}]}
    rows = statement_rows([episode], "apa")
    assert (rows[0]["passages"], rows[0]["review"], rows[0]["review_outdated"], rows[0]["citation"]) == (
        "7:11", "rejected", "no", "(Netzpolitik Podcast, 2019, 7:11)")
    assert (rows[1]["review"], rows[1]["citation"], rows[1]["number"]) == ("open", "", 2)


def test_statement_rows_show_how_sure_the_check_is():
    episode = {**EPISODE, "episode_id": "ep1",
               "provenance": {"support_check": {"model": "gemma3:4b", "prompt_version": "support-4"}},
               "summary_statements": [
                   {"text": "Sie nennen es \"Vertrauen\".", "status": "quote_failed", "support": {"confidence": 0.65},
                    "quote_check": {"status": "failed", "missing": ["Vertrauen"]}, "invented_citations": [532],
                    "evidence": [{"start": 4, "quote": "a"}, {"start": 70, "quote": "b", "snapped": True}]},
                   {"text": "Ungeprüft.", "status": "uncited", "evidence": []}]}
    first, second = statement_rows([episode], "apa")
    assert (first["check_band"], first["quote_check"], first["invented_citations"], first["found_nearby"],
            first["judge_model"], first["judge_prompt_version"], first["passages"]) == (
        "medium", "failed", "[532]", "1:10", "gemma3:4b", "support-4", "0:04 | 1:10")
    assert (second["check_band"], second["judge_model"], second["found_nearby"]) == ("", None, "")
    from runner.export import band
    assert [band(x) for x in (0.8, 0.79, 0.6, 0.59, None)] == ["high", "medium", "medium", "low", ""]


def test_api_exports(monkeypatch, runner, api):  # noqa: F811
    import api_server
    from runner import analysis, statement_review
    from runner.analysis import AnalysisProjects
    from test_analysis import FakeOpenSearch, NotFound as ProjectNotFound
    from test_coding import NotFound

    monkeypatch.setattr(analysis, "_is_missing", lambda exc: isinstance(exc, (ProjectNotFound, NotFound)))
    client = FakeOpenSearch()
    projects = AnalysisProjects(lambda: client)
    launched = []
    library = FakeLibrary()
    library.get_episode = lambda episode_id: {"episode_id": episode_id, "title": "Folge 1", "published_at": "2019-05-01",
                                              "segments": [], "summary_statements": [
                                                  {"text": "Eine Aussage.", "status": "supported",
                                                   "evidence": [{"start": 4.0, "quote": "Das Vertrauen"}]}]}
    monkeypatch.setattr(api_server, "get_analysis_projects", lambda: projects)
    monkeypatch.setattr(api_server, "get_coding_runner", lambda: runner)
    monkeypatch.setattr(api_server, "get_library_service", lambda: library)
    monkeypatch.setattr(api_server, "_launch", launched.append)
    monkeypatch.setattr(statement_review, "get_statement_reviews",
                        lambda: type("R", (), {"for_episode": staticmethod(lambda e: {})})())
    with pytest.raises(analysis.AnalysisValidationError, match="citation_style"):
        analysis.validate_settings({"title": "x", "research_question": "y", "corpus": {"podcasts": ["a"]},
                                    "citation_style": "mla"})
    pid = projects.create({"title": "E-ID", "research_question": "Why?", "corpus": PROJECT["corpus"],
                           "categories": CATEGORIES, "citation_style": "de"}, "anna")["project_id"]
    projects.freeze(pid, "", "anna")
    run_id = api.post(f"/analysis/projects/{pid}/runs", headers=as_("news-editor"), json={"version": 1}).json()["run_id"]
    asyncio.run(launched.pop())

    exported = api.get(f"/analysis/projects/{pid}/runs/{run_id}/export.csv", params={"delimiter": "semicolon"},
                       headers=as_("news-viewer"))
    assert exported.status_code == 200 and exported.headers["content-type"].startswith("text/csv")
    rows = list(csv.DictReader(io.StringIO(exported.text.lstrip("﻿")), delimiter=";"))
    assert {r["category"] for r in rows} == {"Trust in the state", "Distrust of companies"}
    assert rows[0]["citation"].startswith("(Newsroom Daily 2019, Min.")  # the project's German style
    assert api.get(f"/analysis/projects/{pid}/runs/{run_id}/export.csv", params={"delimiter": "tab"},
                   headers=as_("news-viewer")).status_code == 400
    assert api.get(f"/analysis/projects/{pid}/runs/{run_id}/export.csv", headers=as_("lab-editor")).status_code == 404

    statements = api.get(f"/analysis/projects/{pid}/statements.csv", headers=as_("news-viewer"))
    rows = list(csv.DictReader(io.StringIO(statements.text.lstrip("﻿"))))
    assert [r["statement"] for r in rows] == ["Eine Aussage."]  # ep2 lies outside the corpus period
    assert rows[0]["review"] == "open" and rows[0]["citation"] == "(Newsroom Daily 2019, Min. 0:04)"
