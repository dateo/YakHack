"""People code a sample; Cohen's kappa per category against the AI (#52, slice 5)."""
import asyncio
import json

import pytest

from runner.agreement import (CsvError, agreement, cohens_kappa, draw_sample, export_csv, import_csv, kappa_interval,
                              krippendorff_alpha, strength)
from test_access import api, as_  # noqa: F401 - the signed-in API client fixture and its tokens
from test_coding import CATEGORIES, PROJECT, runner  # noqa: F401 - the coding runner fixture

T, F = True, False


def test_kappa_with_its_counts():
    k = cohens_kappa([T, T, F, F], [T, F, F, F])
    assert (k["kappa"], k["observed"], k["both"], k["only_a"], k["only_b"], k["neither"]) == (0.5, 0.75, 1, 1, 0, 2)
    assert cohens_kappa([T, F, T, F], [T, F, T, F])["kappa"] == 1.0
    assert cohens_kappa([T, F], [F, T])["kappa"] == -1.0
    nobody = cohens_kappa([F, F, F], [F, F, F])
    assert nobody["kappa"] is None and nobody["observed"] == 1.0  # undefined, not perfect
    assert cohens_kappa([], [])["n"] == 0


def _alpha_by_coincidences(pairs):
    """Krippendorff's alpha the long way: coincidence matrix over all pairable values (nominal)."""
    o = {(x, y): 0.0 for x in (0, 1) for y in (0, 1)}
    for a, b in pairs:
        o[(a, b)] += 1
        o[(b, a)] += 1
    n = sum(o.values())
    n_c = {c: o[(c, 0)] + o[(c, 1)] for c in (0, 1)}
    d_o = (o[(0, 1)] + o[(1, 0)]) / n
    d_e = 2 * n_c[0] * n_c[1] / (n * (n - 1))
    return 1 - d_o / d_e


def test_alpha_matches_its_definition_and_kappa_has_an_interval():
    import random

    rng = random.Random(3)
    for _ in range(20):
        pairs = [(rng.random() < 0.4, rng.random() < 0.4) for _ in range(rng.randint(5, 60))]
        k = cohens_kappa([a for a, _ in pairs], [b for _, b in pairs])
        if k["alpha"] is not None:
            assert abs(k["alpha"] - _alpha_by_coincidences([(int(a), int(b)) for a, b in pairs])) < 1e-3
    assert krippendorff_alpha(1, 1, 0, 2) == 0.533 and krippendorff_alpha(0, 0, 0, 5) is None
    k = cohens_kappa([T] * 12 + [F] * 30 + [T] * 4 + [F] * 4, [T] * 12 + [F] * 30 + [F] * 4 + [T] * 4)
    assert k["kappa_low"] < k["kappa"] < k["kappa_high"] <= 1
    assert cohens_kappa([T] * 10 + [F] * 10, [T] * 10 + [F] * 10)["kappa_high"] == 1.0
    assert kappa_interval(12, 4, 4, 30) == kappa_interval(12, 4, 4, 30)  # fixed seed: the same interval again
    rare = cohens_kappa([T] + [F] * 19, [T] + [F] * 19)  # one unit carries it: most draws undefined
    assert rare["kappa"] == 1.0 and rare["kappa_low"] is None and rare["kappa_high"] is None
    nobody = cohens_kappa([F, F, F], [F, F, F])
    assert (nobody["kappa_low"], nobody["alpha"]) == (None, None)


def test_kappa_words():
    assert [strength(k) for k in (None, -0.1, 0.15, 0.3, 0.5, 0.7, 0.9)] == [
        "not defined", "poor", "slight", "fair", "moderate", "substantial", "almost perfect"]


def test_samples_are_random_reproducible_and_in_order():
    units = [f"ep:{i}" for i in range(100)]
    first = draw_sample(units, 10, seed=7)
    assert first == draw_sample(units, 10, seed=7) and first != draw_sample(units, 10, seed=8)
    assert first == sorted(first, key=units.index) and len(set(first)) == 10
    assert draw_sample(units[:3], 50, seed=1) == units[:3]


UNITS = [{"unit_id": "ep1:1", "episode_title": "Folge 1", "start": 4.0, "speaker": "Ben", "text": "Das Vertrauen; liegt beim Staat."},
         {"unit_id": "ep1:2", "episode_title": "Folge 1", "start": 9.0, "speaker": "Ben", "text": "Nicht bei Konzernen."}]


def test_csv_round_trip_with_spreadsheet_habits():
    text = export_csv(CATEGORIES, UNITS, {"ep1:2": {"c2"}})
    assert text.splitlines()[0] == "unit_id,episode,time,speaker,text,Trust in the state,Distrust of companies"
    assert import_csv(text, CATEGORIES, ["ep1:1", "ep1:2"]) == {"ep1:1": set(), "ep1:2": {"c2"}}
    # saved again by a spreadsheet: semicolons, a byte order mark, "x" and "ja" as marks, a blank line
    edited = ("﻿unit_id;episode;time;speaker;text;Trust in the state;Distrust of companies\n"
              "ep1:1;Folge 1;0:04;Ben;\"Das Vertrauen; liegt beim Staat.\";x;\n\n"
              "ep1:2;Folge 1;0:09;Ben;Nicht bei Konzernen.;;ja\n")
    assert import_csv(edited, CATEGORIES, ["ep1:1", "ep1:2"]) == {"ep1:1": {"c1"}, "ep1:2": {"c2"}}


@pytest.mark.parametrize("bad, message", [
    ("unit_id,Trust in the state\nep9:9,1\n", "not in this sample"),
    ("unit_id,Cost\nep1:1,1\n", "no category of this codebook"),
    ("unit_id,Trust in the state\nep1:1,maybe\n", "neither a mark"),
    ("id,Trust in the state\n", "unit_id column"),
    ("unit_id,Trust in the state\n", "no coded rows"),
])
def test_csv_errors_import_nothing(bad, message):
    with pytest.raises(CsvError, match=message):
        import_csv(bad, CATEGORIES, ["ep1:1", "ep1:2"])


def test_agreement_per_category_person_against_ai_and_people_against_each_other():
    units = ["u1", "u2", "u3", "u4"]
    ai = {"u1": {"c1"}, "u2": {"c1"}, "u3": set(), "u4": set()}
    people = {"anna": {"u1": {"c1"}, "u2": set(), "u3": set(), "u4": set()},
              "ben": {"u1": {"c1"}, "u2": {"c1"}}}  # ben coded half the sample so far
    result = agreement(CATEGORIES, units, ai, people)
    assert result["coded_by"] == {"anna": 4, "ben": 2}
    trust = result["categories"][0]["comparisons"]
    assert [(r["a"], r["b"], r["n"], r["kappa"]) for r in trust] == [
        ("AI", "anna", 4, 0.5), ("AI", "ben", 2, None), ("anna", "ben", 2, 0.0)]
    assert trust[0]["strength"] == "moderate"


# --- API ---------------------------------------------------------------------------


def test_api_sample_blind_coding_csv_and_agreement(monkeypatch, runner, api):  # noqa: F811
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

    pid = projects.create({"title": "E-ID", "research_question": "Why a state e-ID?", "corpus": PROJECT["corpus"],
                           "categories": CATEGORIES}, "anna")["project_id"]
    projects.freeze(pid, "", "anna")
    base = f"/analysis/projects/{pid}/runs"
    run_id = api.post(base, headers=as_("news-editor"), json={"version": 1}).json()["run_id"]
    samples = f"{base}/{run_id}/samples"
    assert api.post(samples, headers=as_("news-editor"), json={"size": 2}).status_code == 409  # run not done
    asyncio.run(launched.pop())

    assert api.post(samples, headers=as_("news-viewer"), json={"size": 2}).status_code == 403
    sample = api.post(samples, headers=as_("news-editor"), json={"size": 10, "seed": 3}).json()
    assert sample["size"] == 3  # the run coded 3 units (one failed); the sample cannot be larger
    path = f"{samples}/{sample['sample_id']}"

    shown = api.get(path, headers=as_("news-viewer")).json()
    assert [c["id"] for c in shown["categories"]] == ["c1", "c2"] and shown["my_codings"] == {}
    assert all("codes" not in u and "category_ids" not in u for u in shown["units"])  # blind
    first, second, third = sample["unit_ids"]
    assert api.put(f"{path}/codings/{first}", headers=as_("news-viewer"), json={"category_ids": []}).status_code == 403
    assert api.put(f"{path}/codings/{first}", headers=as_("news-editor"), json={"category_ids": ["c9"]}).status_code == 400
    assert api.put(f"{path}/codings/nope", headers=as_("news-editor"), json={"category_ids": []}).status_code == 404
    ai = {u["unit_id"]: set(u["category_ids"]) for u in runner.store.all_units(run_id)}
    for unit in sample["unit_ids"]:  # this person agrees with the AI everywhere
        api.put(f"{path}/codings/{unit}", headers=as_("news-editor"), json={"category_ids": sorted(ai[unit])})
    assert len(api.get(path, headers=as_("news-editor")).json()["my_codings"]) == 3

    exported = api.get(f"{path}/export.csv", headers=as_("news-editor"))
    assert exported.headers["content-type"].startswith("text/csv") and "Trust in the state" in exported.text
    filled = exported.text.lstrip("﻿").replace(",1\n", ",\n").replace(",1,", ",,")  # Ben marks nothing
    assert api.post(f"{path}/import", headers=as_("news-viewer"), files={"file": ("s.csv", filled)}).status_code == 403
    imported = api.post(f"{path}/import", headers=as_("news-editor"), files={"file": ("s.csv", filled)},
                        data={"coder": "Ben"})
    assert imported.json() == {"coder": "Ben", "units": 3}

    result = api.get(f"{path}/agreement", headers=as_("news-viewer")).json()
    trust = next(c for c in result["categories"] if c["category_id"] == "c1")["comparisons"]
    by_pair = {(r["a"], r["b"]): r for r in trust}
    person = next(b for a, b in by_pair if a == "AI" and b != "Ben")
    assert by_pair[("AI", person)]["observed"] == 1.0
    assert by_pair[("AI", "Ben")]["only_a"] == 1  # the AI coded trust once, Ben never
    assert "analysis.sample" in [r["action"] for r in api.fakes.audit]
    trust_category = next(c for c in result["categories"] if c["category_id"] == "c1")
    assert trust_category["below_target"] and "Ben" in trust_category["note"]  # Ben marked nothing: flagged
    assert person not in trust_category["note"]  # the other person agreed
    assert result["target"] == 0.7

    # a second run with the same settings: the fake judge is deterministic, so the runs agree fully
    compare = f"/analysis/projects/{pid}/compare"
    second = api.post(base, headers=as_("news-editor"), json={"version": 1}).json()["run_id"]
    assert api.get(compare, params={"a": run_id, "b": second}, headers=as_("news-viewer")).status_code == 409
    asyncio.run(launched.pop())
    same = api.get(compare, params={"a": run_id, "b": second}, headers=as_("news-viewer")).json()
    assert same["settings_changed"] == [] and same["identical"] == 1.0 and same["changed"] == []
    assert api.get(compare, params={"a": run_id, "b": "nope"}, headers=as_("news-viewer")).status_code == 404
    assert api.get(compare, params={"a": run_id, "b": second}, headers=as_("lab-editor")).status_code == 404


# --- #53: low agreement flags and run comparison ------------------------------------

from runner.agreement import compare_runs, flag_low  # noqa: E402


def test_categories_below_the_target_are_flagged():
    result = agreement(CATEGORIES, ["u1", "u2", "u3", "u4"],
                       {"u1": {"c1"}, "u2": {"c1"}, "u3": set(), "u4": set()},
                       {"anna": {"u1": {"c1"}, "u2": set(), "u3": set(), "u4": set()}})
    flagged = flag_low(result)
    trust, distrust = flagged["categories"]
    assert trust["below_target"] and "sharpen the definition" in trust["note"] and "anna" in trust["note"]
    assert not distrust["below_target"]  # nobody applied it: kappa undefined, nothing to judge
    assert flagged["target"] == 0.7


def unit(uid, cats, status="coded"):
    return {"unit_id": uid, "status": status, "category_ids": cats, "episode_id": "ep1", "start": 1.0, "text": uid}


def test_two_runs_side_by_side():
    run_a = {"run_id": "r1", "version": 1, "model": "gemma3:12b", "prompt_version": "coding-2", "unit": "segment",
             "context_unit": 1}
    run_b = {**run_a, "run_id": "r2", "version": 2}
    cats_b = [*CATEGORIES, {"id": "c3", "name": "Cost"}]
    units_a = [unit("u1", ["c1"]), unit("u2", ["c1"]), unit("u3", []), unit("u4", []), unit("u5", [], "failed")]
    units_b = [unit("u1", ["c1"]), unit("u2", ["c1", "c3"]), unit("u3", []), unit("u4", ["c1"]), unit("u6", [])]
    result = compare_runs(run_a, run_b, CATEGORIES, cats_b, units_a, units_b)
    assert result["settings_changed"] == ["version"]
    assert (result["common_units"], result["only_a"], result["only_b"]) == (4, 0, 1)  # u5 failed in run A
    assert result["identical"] == 0.5 and result["changed_total"] == 2
    by_id = {c["category_id"]: c for c in result["categories"]}
    assert by_id["c1"]["kappa"] == 0.5 and by_id["c1"]["below_target"]
    assert by_id["c3"]["in"] == "b" and "kappa" not in by_id["c3"]
    assert [(c["unit_id"], c["a"], c["b"]) for c in result["changed"]] == [
        ("u2", ["Trust in the state"], ["Cost", "Trust in the state"]), ("u4", [], ["Trust in the state"])]
