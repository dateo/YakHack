"""Review queue for AI codings: accept, reject with a reason, add a missed category (#53, slice 2)."""
import asyncio

import pytest

from runner.review import ReviewError, final_categories, queue, review_doc, state_of, summary, validate_decisions
from test_access import api, as_  # noqa: F401 - the signed-in API client fixture and its tokens
from test_coding import CATEGORIES, PROJECT, runner  # noqa: F401 - the coding runner fixture

UNIT = {"unit_id": "ep1:1", "run_id": "r1", "project_id": "p1", "episode_id": "ep1", "status": "coded",
        "category_ids": ["c1"], "codes": [{"category_id": "c1", "confidence": 0.9}]}
IDS = ["c1", "c2"]


def test_decisions_must_fit_what_the_ai_coded():
    ok = validate_decisions([{"category_id": "c1", "verdict": "rejected", "reason": "Talks about banks."},
                             {"category_id": "c2", "verdict": "added", "reason": ""}], UNIT, IDS)
    assert [d["verdict"] for d in ok] == ["rejected", "added"]
    for bad, message in [
        ([], "at least one"),
        ([{"category_id": "c9", "verdict": "added"}], "not a category"),
        ([{"category_id": "c2", "verdict": "accepted"}], "only be added"),
        ([{"category_id": "c1", "verdict": "added"}], "accept or reject"),
        ([{"category_id": "c1", "verdict": "rejected"}], "needs a reason"),
        ([{"category_id": "c1", "verdict": "maybe"}], "verdict must be"),
        ([{"category_id": "c1", "verdict": "accepted"}, {"category_id": "c1", "verdict": "accepted"}], "Two decisions"),
    ]:
        with pytest.raises(ReviewError, match=message):
            validate_decisions(bad, UNIT, IDS)


def test_final_categories_and_states():
    corrected = [{"category_id": "c1", "verdict": "rejected", "reason": "r"}, {"category_id": "c2", "verdict": "added", "reason": ""}]
    assert final_categories(UNIT, corrected) == ["c2"]
    assert state_of(None) == "open"
    assert state_of({"decisions": [{"verdict": "accepted"}]}) == "accepted"
    assert state_of({"decisions": [{"verdict": "rejected"}]}) == "rejected"
    assert state_of({"decisions": corrected}) == "corrected"


def test_a_new_decision_keeps_the_old_one_in_the_history():
    first = review_doc(UNIT, [{"category_id": "c1", "verdict": "accepted", "reason": ""}], "anna", "t1")
    second = review_doc(UNIT, [{"category_id": "c1", "verdict": "rejected", "reason": "No."}], "ben", "t2", first)
    assert (second["reviewer"], second["final_category_ids"]) == ("ben", [])
    assert second["history"] == [{"decisions": first["decisions"], "reviewer": "anna", "reviewed_at": "t1",
                                  "final_category_ids": ["c1"]}]


def units():
    return [
        {**UNIT, "unit_id": "u1", "episode_id": "ep1", "category_ids": ["c1"], "codes": [{"category_id": "c1", "confidence": 0.9}]},
        {**UNIT, "unit_id": "u2", "episode_id": "ep1", "category_ids": ["c2"], "codes": [{"category_id": "c2", "confidence": 0.4}]},
        {**UNIT, "unit_id": "u3", "episode_id": "ep2", "category_ids": [], "codes": []},
        {**UNIT, "unit_id": "u4", "episode_id": "ep2", "status": "failed", "category_ids": [], "codes": []},
    ]


def test_queue_filters():
    reviews = {"u1": {"decisions": [{"category_id": "c1", "verdict": "accepted"}], "final_category_ids": ["c1"]}}
    ids = lambda **kw: [u["unit_id"] for u in queue(units(), reviews, **kw)]  # noqa: E731
    assert ids() == ["u1", "u2"]  # coded units with codes; failed and uncoded left out
    assert ids(include_uncoded=True) == ["u1", "u2", "u3"]
    assert ids(category_id="c2") == ["u2"] and ids(episode_id="ep2", include_uncoded=True) == ["u3"]
    assert ids(state="open") == ["u2"] and ids(state="reviewed") == ["u1"] and ids(state="accepted") == ["u1"]
    assert ids(max_confidence=0.95) == ["u2", "u1"]  # least certain first
    with pytest.raises(ReviewError):
        ids(state="later")
    totals = summary(units(), reviews, CATEGORIES)
    assert (totals["coded_units"], totals["reviewed"]) == (2, 1)
    assert totals["categories"][0] == {"category_id": "c1", "name": "Trust in the state", "accepted": 1, "rejected": 0, "added": 0}


# --- API ---------------------------------------------------------------------------


def test_api_review_queue(monkeypatch, runner, api):  # noqa: F811
    import api_server
    from runner import analysis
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
    pid = projects.create({"title": "E-ID", "research_question": "Why?", "corpus": PROJECT["corpus"],
                           "categories": CATEGORIES}, "anna")["project_id"]
    projects.freeze(pid, "", "anna")
    base = f"/analysis/projects/{pid}/runs"
    run_id = api.post(base, headers=as_("news-editor"), json={"version": 1}).json()["run_id"]
    asyncio.run(launched.pop())

    path = f"{base}/{run_id}/review"
    found = api.get(path, headers=as_("news-viewer")).json()
    assert [u["unit_id"] for u in found["units"]] == ["ep1:1", "ep1:2"] and found["total"] == 2
    assert found["summary"]["reviewed"] == 0 and {e["episode_id"] for e in found["episodes"]} == {"ep1"}
    assert api.get(path, params={"state": "later"}, headers=as_("news-viewer")).status_code == 400

    trust = f"{path}/ep1:1"
    decision = {"decisions": [{"category_id": "c1", "verdict": "accepted"}]}
    assert api.put(trust, headers=as_("news-viewer"), json=decision).status_code == 403
    assert api.put(trust, headers=as_("lab-editor"), json=decision).status_code == 404
    assert api.put(f"{path}/ep1:4", headers=as_("news-editor"), json=decision).status_code == 409  # the AI failed there
    assert api.put(f"{path}/nope", headers=as_("news-editor"), json=decision).status_code == 404
    assert api.put(trust, headers=as_("news-editor"), json={"decisions": [{"category_id": "c1", "verdict": "rejected"}]}
                   ).status_code == 400  # no reason
    first = api.put(trust, headers=as_("news-editor"), json=decision).json()
    corrected = api.put(trust, headers=as_("news-editor"), json={"decisions": [
        {"category_id": "c1", "verdict": "rejected", "reason": "Only describes the survey."},
        {"category_id": "c2", "verdict": "added"}]}).json()
    assert corrected["final_category_ids"] == ["c2"] and corrected["history"][0]["decisions"] == first["decisions"]
    assert corrected["reviewer"] and corrected["reviewed_at"]

    after = api.get(path, params={"state": "corrected"}, headers=as_("news-viewer")).json()
    assert [u["unit_id"] for u in after["units"]] == ["ep1:1"] and after["units"][0]["state"] == "corrected"
    assert after["summary"]["reviewed"] == 1
    c1 = next(c for c in after["summary"]["categories"] if c["category_id"] == "c1")
    assert c1["rejected"] == 1
    assert "analysis.review" in [r["action"] for r in api.fakes.audit]

    # learning (#53 slice 3): the rejection becomes a counter-example, the addition an example
    learn = f"{trust}/learn"
    assert api.post(learn, headers=as_("news-viewer"), json={"category_id": "c1", "kind": "counter_example"}).status_code == 403
    assert api.post(learn, headers=as_("news-editor"), json={"category_id": "c1", "kind": "example"}).status_code == 409
    project = api.post(learn, headers=as_("news-editor"), json={"category_id": "c1", "kind": "counter_example"}).json()
    counter = project["draft"]["categories"][0]["counter_examples"][0]
    assert counter["reason"] == "Only describes the survey." and counter["text"] == "Das Vertrauen liegt beim Staat"
    assert counter["source"]["unit_id"] == "ep1:1" and counter["added_by"]
    assert project["history"][-1]["action"] == "codebook.counter_example"
    assert api.post(learn, headers=as_("news-editor"), json={"category_id": "c1", "kind": "counter_example"}).status_code == 409
    project = api.post(learn, headers=as_("news-editor"), json={"category_id": "c2", "kind": "example"}).json()
    assert project["draft"]["categories"][1]["examples"][0]["text"] == "Das Vertrauen liegt beim Staat."  # the unit's words
    assert api.post(f"{path}/ep1:2/learn", headers=as_("news-editor"), json={"category_id": "c2", "kind": "example"}
                    ).status_code == 404  # not reviewed

    # the next version carries them into the coding prompt
    frozen = projects.freeze(pid, "with examples", "anna")
    from runner.coding import coding_prompt

    prompt = coding_prompt({"research_question": "Why?"}, frozen["versions"][-1]["categories"],
                           {"speaker": "Ben", "text": "x"}, {})
    assert 'NOT this category (rejected by a reviewer): "Das Vertrauen liegt beim Staat" (because: Only describes the survey.)' in prompt
    assert 'Also this category (confirmed by a reviewer): "Das Vertrauen liegt beim Staat."' in prompt


def test_only_the_newest_examples_reach_the_prompt():
    from runner.coding import EXAMPLES_IN_PROMPT, category_block

    examples = [{"text": f"example {i}"} for i in range(6)]
    block = category_block({"id": "c1", "name": "Trust", "definition": "d", "examples": examples,
                            "counter_examples": [{"text": "x " * 400, "reason": "too long"}]})
    assert block.count("Also this category") == EXAMPLES_IN_PROMPT and "example 5" in block and "example 2" not in block
    assert "…" in block  # long texts are cut
    assert "Also this category" not in category_block({"id": "c2", "name": "Cost", "definition": "d"})


def test_examples_are_validated():
    from runner.analysis import AnalysisValidationError, validate_categories

    with pytest.raises(AnalysisValidationError, match="needs its text"):
        validate_categories([{"name": "Trust", "examples": [{"text": " "}]}])
    kept = validate_categories([{"name": "Trust", "counter_examples": [{"text": "no", "reason": "why", "extra": 1}]}])
    assert kept[0]["counter_examples"] == [{"text": "no", "reason": "why"}] and kept[0]["examples"] == []
