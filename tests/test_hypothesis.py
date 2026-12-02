"""Hypothesis check: search, judge each passage with evidence, count, summarise both sides (#54, slice 4)."""
import asyncio
import json
import types

from runner.hypothesis import Checker, counts, parse_judgement, parse_queries, pool
from test_access import api, as_  # noqa: F401 - the signed-in API client fixture and its tokens
from test_coding import CATEGORIES, PROJECT, FakeLibrary, runner  # noqa: F401 - the coding runner fixture

STATEMENT = "Die Sprecher vertrauen dem Staat mehr als Unternehmen."
PASSAGES = {
    "s1": {"segment_id": "s1", "episode_id": "ep1", "episode_title": "Folge 1", "speaker": "Ben", "start": 4.0,
           "text": "Das Vertrauen liegt beim Staat und nicht bei Konzernen."},
    "s2": {"segment_id": "s2", "episode_id": "ep1", "episode_title": "Folge 1", "speaker": "Anna", "start": 9.0,
           "text": "Ich traue den Banken mehr als dem Bund."},
    "s3": {"segment_id": "s3", "episode_id": "ep1", "episode_title": "Folge 1", "speaker": "Anna", "start": 12.0,
           "text": "Wer soll die E-ID eigentlich herausgeben?"},
    "s4": {"segment_id": "s4", "episode_id": "ep9", "episode_title": "Folge 9", "speaker": "Ben", "start": 1.0,
           "text": "Anderes Thema, anderes Jahr."},
    "s5": {"segment_id": "s5", "episode_id": "ep1", "episode_title": "Folge 1", "speaker": "Ben", "start": 20.0,
           "text": "Heute regnet es."},
}


def test_queries_are_parsed_and_deduplicated():
    assert parse_queries('Here: {"queries": ["Vertrauen Staat", "vertrauen staat", "Banken", " "]}') == [
        "Vertrauen Staat", "Banken"]
    assert parse_queries("none") == []


def test_pool_takes_each_search_in_turn_only_from_the_corpus():
    a = [PASSAGES["s1"], PASSAGES["s2"], PASSAGES["s4"]]
    b = [PASSAGES["s3"], PASSAGES["s1"]]
    found = pool([a, b], lambda hit: hit["episode_id"] == "ep1", limit=10)
    assert [p["segment_id"] for p in found] == ["s1", "s3", "s2"]  # round robin, s1 once, ep9 outside
    assert len(pool([a, b], lambda hit: True, limit=2)) == 2


def test_a_judgement_needs_words_from_the_passage():
    text = PASSAGES["s1"]["text"]
    assert parse_judgement('{"verdict": "supports", "quote": "Das Vertrauen liegt beim Staat"}', text)["verdict"] == "supports"
    missing = parse_judgement('{"verdict": "supports", "quote": "Der Staat ist besser"}', text)
    assert (missing["verdict"], missing["claimed"]) == ("no_evidence", "supports")
    assert parse_judgement('{"verdict": "irrelevant", "quote": ""}', text)["verdict"] == "irrelevant"
    assert parse_judgement("no idea", text)["verdict"] == "failed"
    assert parse_judgement('{"verdict": "maybe"}', text)["verdict"] == "failed"


def judged(segment_id, verdict, speaker=None):
    return {**PASSAGES[segment_id], "speaker": speaker or PASSAGES[segment_id]["speaker"], "judgement": {"verdict": verdict}}


def test_counts_per_episode_and_speaker():
    result = counts([judged("s1", "supports"), judged("s2", "contradicts"), judged("s3", "neutral"),
                     judged("s5", "irrelevant"), judged("s4", "no_evidence")])
    assert result["total"] == {"supports": 1, "contradicts": 1, "neutral": 1}
    assert result["episodes"] == [{"episode_id": "ep1", "title": "Folge 1", "supports": 1, "contradicts": 1, "neutral": 1}]
    assert {s["speaker"]: (s["supports"], s["contradicts"], s["neutral"]) for s in result["speakers"]} == {
        "Ben": (1, 0, 0), "Anna": (0, 1, 1)}


def fake_ask(prompt, max_tokens):
    if prompt.startswith("You prepare a search"):
        return json.dumps({"queries": ["Vertrauen Staat", "Banken Vertrauen"]})
    if prompt.startswith("You judge whether"):
        if "Das Vertrauen liegt beim Staat" in prompt:
            return json.dumps({"verdict": "supports", "quote": "Das Vertrauen liegt beim Staat", "reason": "r"})
        if "Banken" in prompt:
            return json.dumps({"verdict": "contradicts", "quote": "Ich traue den Banken", "reason": "r"})
        if "herausgeben" in prompt:
            return json.dumps({"verdict": "neutral", "quote": "Wer soll die E-ID", "reason": "r"})
        return json.dumps({"verdict": "irrelevant", "quote": "", "reason": "r"})
    if prompt.startswith("Summarise what the passages"):
        return "Ein Sprecher vertraut dem Staat [1]. Eine Sprecherin vertraut eher Banken [2]."
    return '{"verdict": "supports", "confidence": 0.9}'  # the support check of the summary's sentences


def test_a_whole_check_with_cited_summary():
    searches = {STATEMENT: [PASSAGES["s1"], PASSAGES["s5"]], "Vertrauen Staat": [PASSAGES["s1"], PASSAGES["s3"]],
                "Banken Vertrauen": [PASSAGES["s2"], PASSAGES["s4"]]}
    steps = []
    result = Checker(lambda q: searches.get(q, []), fake_ask, lambda hit: hit["episode_id"] == "ep1",
                     lambda step, done, total: steps.append(step)).run(STATEMENT)
    assert result["queries"] == ["Vertrauen Staat", "Banken Vertrauen"]
    # round robin over the searches: first hits of each, then second hits; s1 once, ep9 outside the corpus
    assert [p["segment_id"] for p in result["passages"]] == ["s1", "s2", "s5", "s3"]
    assert result["counts"]["total"] == {"supports": 1, "contradicts": 1, "neutral": 1}
    assert result["summary"] == "Ein Sprecher vertraut dem Staat. Eine Sprecherin vertraut eher Banken."
    first = result["summary_statements"][0]
    assert first["status"] == "supported" and first["evidence"][0]["segment_id"] == "s1"
    assert result["cited_segment_ids"] == ["s1", "s2", "s3"]  # supports first, then contradicts, then neutral
    assert steps[0] == "searching" and "judging" in steps and steps[-1] == "summarising"


def test_api_runs_a_check(monkeypatch, runner, api):  # noqa: F811
    import api_server
    from runner import analysis, llm, statements
    from runner.analysis import AnalysisProjects
    from test_analysis import FakeOpenSearch, NotFound as ProjectNotFound
    from test_coding import NotFound

    monkeypatch.setattr(analysis, "_is_missing", lambda exc: isinstance(exc, (ProjectNotFound, NotFound)))
    client = FakeOpenSearch()
    projects = AnalysisProjects(lambda: client)
    launched = []

    class Retriever:
        async def retrieve(self, query, scope, top_n, podcast_names):
            assert podcast_names == ["Newsroom Daily"]
            return [PASSAGES["s1"], PASSAGES["s2"], PASSAGES["s4"]]

    monkeypatch.setattr(api_server, "get_analysis_projects", lambda: projects)
    monkeypatch.setattr(api_server, "get_coding_runner", lambda: runner)
    monkeypatch.setattr(api_server, "get_library_service", lambda: FakeLibrary())
    monkeypatch.setattr(api_server, "get_chat_service", lambda: types.SimpleNamespace(retriever=Retriever()))
    monkeypatch.setattr(api_server, "_launch", launched.append)
    monkeypatch.setattr(llm, "get_judge_client", lambda: types.SimpleNamespace(
        complete=lambda prompt, **kw: fake_ask(prompt, kw.get("max_tokens"))))
    monkeypatch.setattr(statements, "judge_model", lambda: "gemma3:12b")
    pid = projects.create({"title": "E-ID", "research_question": "Why?", "corpus": PROJECT["corpus"],
                           "categories": CATEGORIES}, "anna")["project_id"]

    path = f"/analysis/projects/{pid}/hypotheses"
    assert api.post(path, headers=as_("news-viewer"), json={"statement": STATEMENT}).status_code == 403
    assert api.post(path, headers=as_("news-editor"), json={"statement": "kurz"}).status_code == 400
    started = api.post(path, headers=as_("news-editor"), json={"statement": STATEMENT})
    assert started.status_code == 202 and started.json()["status"] == "running"
    hid = started.json()["hypothesis_id"]
    asyncio.run(launched.pop())

    result = api.get(f"{path}/{hid}", headers=as_("news-viewer")).json()
    assert result["status"] == "done" and result["model"] == "gemma3:12b"
    assert {p["segment_id"] for p in result["passages"]} == {"s1", "s2"}  # ep9 is outside the corpus (FakeLibrary: ep1, ep2)
    assert result["counts"]["total"] == {"supports": 1, "contradicts": 1, "neutral": 0}
    assert "[" not in result["summary"] and result["summary_statements"]
    listed = api.get(path, headers=as_("news-viewer")).json()["hypotheses"]
    assert [h["hypothesis_id"] for h in listed] == [hid] and "passages" not in listed[0]
    assert api.get(f"{path}/{hid}", headers=as_("lab-editor")).status_code == 404
    assert api.get(f"{path}/nope", headers=as_("news-viewer")).status_code == 404
    assert "analysis.hypothesis" in [r["action"] for r in api.fakes.audit]


def test_the_summary_prompt_forbids_a_preamble():
    from runner.hypothesis import summary_prompt

    prompt = summary_prompt("s", [{**PASSAGES["s1"], "judgement": {"verdict": "supports"}}])
    assert "no introduction" in prompt and "[1] (supports; Ben, Folge 1)" in prompt
