"""
End-to-end: an analysis project through its whole life against a real API (#52).

Uploads the German test conversation into its own podcast, then:
create a project → codebook draft with two categories → freeze version 1 and
code the corpus → wait for the run → ask for category suggestions → accept one
(or, if none came, add a category by hand) and discard another → freeze version 2
and recode → check the units, the diff between the versions and the history.
At the end the project (with its codings) and the podcast are deleted, also when
a check failed.

Needs the language model (coding uses the judge's model and server, see
docs/technical/analysis-projects.md), so it runs only with YAKHACK_E2E_ANALYSIS=1:

    YAKHACK_E2E_ANALYSIS=1 scripts/e2e.sh -k analysis

The checks are about the machinery, not the model's judgement: runs finish, every
unit is stored, codes carry words from their unit, decisions land in the history.
Each step prints what it saw, for reading.
"""

from __future__ import annotations

import json
import os
import time
import uuid
from pathlib import Path

import httpx
import pytest

from test_upload_roundtrip import API, FIXTURES, client, wait_for_job  # noqa: F401 - the client fixture

ANALYSIS = os.getenv("YAKHACK_E2E_ANALYSIS") == "1"
RUN_TIMEOUT = int(os.getenv("YAKHACK_E2E_RUN_TIMEOUT", "1200"))
REFERENCE = FIXTURES / "conversation-de.json"

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.skipif(not API, reason="set YAKHACK_E2E_API to a running YakHack API to run end-to-end tests"),
    pytest.mark.skipif(not ANALYSIS, reason="set YAKHACK_E2E_ANALYSIS=1 (needs the language model)"),
    pytest.mark.skipif(not REFERENCE.exists(), reason="no German test conversation in tests/fixtures/audio"),
]

QUESTION = "Worüber sprechen die Personen, und welche Fragen stellen sie?"
CATEGORIES = [
    {"name": "Frage", "origin": "deductive",
     "definition": "Der Sprecher stellt eine Frage an jemanden.",
     "coding_rule": "Nur echte Fragen, erkennbar an Satzbau oder Fragezeichen; keine Aussagen über Fragen.",
     "anchor_example": "Kannst du das morgen erledigen?"},
    {"name": "Ärger über Technik", "origin": "deductive",
     "definition": "Der Sprecher äußert Unmut über Computer, Software oder Geräte.",
     "coding_rule": "Ausdrücklicher Ärger oder Ablehnung; neutrale Erwähnung von Technik zählt nicht.",
     "anchor_example": "Dieses Programm stürzt ständig ab."},
]
EXTRA = {"name": "Alltag", "origin": "inductive", "definition": "Alltägliche Handlungen oder Verabredungen.",
         "coding_rule": "Konkrete Alltagssituationen, keine allgemeinen Aussagen.", "anchor_example": ""}


def wait_for_run(client: httpx.Client, base: str, run_id: str) -> dict:
    deadline = time.monotonic() + RUN_TIMEOUT
    while time.monotonic() < deadline:
        run = client.get(f"{base}/runs/{run_id}").raise_for_status().json()
        if run["status"] not in ("queued", "running"):
            return run
        time.sleep(3)
    pytest.fail(f"coding run {run_id} did not finish within {RUN_TIMEOUT} s")


def wait_for_suggestions(client: httpx.Client, base: str, run_id: str) -> dict:
    deadline = time.monotonic() + RUN_TIMEOUT
    while time.monotonic() < deadline:
        found = client.get(f"{base}/runs/{run_id}/suggestions").raise_for_status().json()
        if found["status"] != "generating":
            return found
        time.sleep(3)
    pytest.fail(f"suggestions for {run_id} did not finish within {RUN_TIMEOUT} s")


def check_units(client: httpx.Client, base: str, run: dict) -> list:
    units = client.get(f"{base}/runs/{run['run_id']}/units", params={"size": 500}).raise_for_status().json()
    docs = units["docs"]
    assert units["total"] == run["total_units"] == len(docs), "every unit is stored, coded or not"
    assert run["failed_units"] <= len(docs) // 2, f"{run['failed_units']} of {len(docs)} units failed"
    for unit in docs:
        assert unit["version"] == run["version"] and unit["model"] == run["model"]
        for code in unit["codes"]:
            assert code["quote_found"], f"a counted code without words from its unit: {code}"
        print(f"  {unit['start']:6.1f} {unit['speaker'] or '?':10} {[c['category_name'] for c in unit['codes']]} "
              f"{unit['text'][:70]!r}" + (f" residual: {unit['residual']!r}" if unit.get("residual") else ""))
    return docs


def test_analysis_project_end_to_end(client):  # noqa: F811
    ref = json.loads(REFERENCE.read_text(encoding="utf-8"))
    podcast = f"e2e-analysis-{uuid.uuid4().hex[:6]}"
    client.post("/podcasts", json={"podcast_name": podcast, "language": "de",
                                   "description": "End-to-end test; safe to delete.", "default_speakers": []}
                ).raise_for_status()
    project_id = None
    try:
        audio: Path = FIXTURES / ref["audio"]
        with open(audio, "rb") as fh:
            resp = client.post(f"/podcasts/{podcast}/episodes", files={"file": (audio.name, fh, "audio/mpeg")},
                               data={"name_speakers": "false", "with_ai_summary": "false"})
        assert resp.status_code == 202, resp.text
        job = wait_for_job(client, resp.json()["job"]["job_id"])
        assert job["status"] == "done", f"processing failed: {job['error']}"

        # project and codebook
        created = client.post("/analysis/projects", json={
            "title": "E2E analysis", "research_question": QUESTION, "corpus": {"podcasts": [podcast]},
            "unit": "segment", "context_unit": 1}).raise_for_status().json()
        project_id = created["project_id"]
        base = f"/analysis/projects/{project_id}"
        stale = client.put(f"{base}/codebook", json={"revision": created["revision"] - 1, "categories": CATEGORIES})
        assert stale.status_code == 409, "a save on an old revision must be refused"
        project = client.put(f"{base}/codebook", json={"revision": created["revision"], "categories": CATEGORIES}
                             ).raise_for_status().json()
        frozen = client.post(f"{base}/versions", json={"revision": project["revision"], "note": "first round",
                                                       "start_run": True})
        assert frozen.status_code == 201, frozen.text
        project = frozen.json()
        run1 = wait_for_run(client, base, project["started_run"]["run_id"])
        print(f"\nrun 1: {run1['status']}, {run1['total_units']} units, {run1['failed_units']} failed, "
              f"model {run1['model']}, counts {run1.get('category_counts')}")
        assert run1["status"] == "done", run1.get("error")
        assert run1["total_units"] >= 3
        check_units(client, base, run1)

        # inductive suggestions
        started = client.post(f"{base}/runs/{run1['run_id']}/suggestions")
        assert started.status_code == 202, started.text
        found = wait_for_suggestions(client, base, run1["run_id"])
        assert found["status"] == "done", found.get("error")
        names = [s["name"] for s in found["suggestions"]]
        print(f"suggestions: {names}")
        project = client.get(base).raise_for_status().json()
        if found["suggestions"]:
            first = found["suggestions"][0]
            project = client.post(f"{base}/runs/{run1['run_id']}/suggestions/{first['suggestion_id']}/accept",
                                  json={"revision": project["revision"]}).raise_for_status().json()
            assert project["draft"]["categories"][-1]["origin"] == "inductive"
            if len(found["suggestions"]) > 1:
                second = found["suggestions"][1]
                client.post(f"{base}/runs/{run1['run_id']}/suggestions/{second['suggestion_id']}/discard",
                            json={"reason": "e2e"}).raise_for_status()
            project = client.get(base).raise_for_status().json()
        else:  # nothing suggested on 35 seconds of material: add one by hand to test the recoding
            project = client.put(f"{base}/codebook", json={"revision": project["revision"],
                                                           "categories": [*project["draft"]["categories"], EXTRA]}
                                 ).raise_for_status().json()

        # prompt settings (#53): guidance and language go into version 2
        project = client.put(f"{base}/prompt", json={
            "revision": project["revision"], "coding_guidance": "Nur eindeutige Fälle kodieren.",
            "suggestion_guidance": "", "language": "Deutsch"}).raise_for_status().json()
        shown = client.get(f"{base}/prompts").raise_for_status().json()
        assert any(part["kind"] == "guidance" for part in shown["coding"]["parts"])
        assert shown["coding"]["parts"][-1]["kind"] == "fixed"

        # version 2 and recoding
        frozen = client.post(f"{base}/versions", json={"revision": project["revision"], "note": "with a new category",
                                                       "start_run": True})
        assert frozen.status_code == 201, frozen.text
        project = frozen.json()
        run2 = wait_for_run(client, base, project["started_run"]["run_id"])
        print(f"run 2: {run2['status']}, counts {run2.get('category_counts')}")
        assert run2["status"] == "done" and run2["version"] == 2
        assert run2["prompt_settings"]["language"] == "Deutsch"
        check_units(client, base, run2)

        diff = client.get(f"{base}/diff", params={"before": "1", "after": "2"}).raise_for_status().json()
        assert [c["change"] for c in diff["changes"]] == ["added"]
        actions = [h["action"] for h in project["history"]]
        print(f"history: {actions}")
        assert actions[:3] == ["project.create", "codebook.draft", "codebook.freeze"]
        assert actions[-1] == "codebook.freeze"
        assert ("suggestion.accept" in actions) or ("codebook.draft" in actions[3:])

        # stability (#53): the same version coded again, compared with run 2; and run 1 against run 2
        rerun = client.post(f"{base}/runs", json={"version": 2})
        assert rerun.status_code == 202, rerun.text
        run3 = wait_for_run(client, base, rerun.json()["run_id"])
        assert run3["status"] == "done", run3.get("error")
        same = client.get(f"{base}/compare", params={"a": run2["run_id"], "b": run3["run_id"]}).raise_for_status().json()
        print(f"stability (same settings): {same['identical']} of units identical; " + "; ".join(
            f"{c['name']} kappa {c.get('kappa')}" for c in same["categories"]))
        assert same["settings_changed"] == [] and same["common_units"] > 0
        versions = client.get(f"{base}/compare", params={"a": run1["run_id"], "b": run2["run_id"]}).raise_for_status().json()
        assert versions["settings_changed"] == ["version"]
        assert any(c["in"] == "b" for c in versions["categories"]), "the category added in version 2"

        # review queue (#53): accept or reject the AI's codes, add a missed category
        queue = client.get(f"{base}/runs/{run2['run_id']}/review", params={"include_uncoded": "true", "size": 200}
                           ).raise_for_status().json()
        assert queue["total"] >= 1 and queue["summary"]["reviewed"] == 0
        decided = 0
        for item in queue["units"]:
            if item["codes"]:
                code = item["codes"][0]["category_id"]
                verdict = {"category_id": code, "verdict": "rejected", "reason": "e2e"} if decided % 2 else \
                    {"category_id": code, "verdict": "accepted"}
            else:
                missing = next(c["id"] for c in queue["categories"])
                verdict = {"category_id": missing, "verdict": "added", "reason": "e2e"}
            review = client.put(f"{base}/runs/{run2['run_id']}/review/{item['unit_id']}", json={"decisions": [verdict]})
            assert review.status_code == 200, review.text
            decided += 1
            if decided == 3:
                break
        after = client.get(f"{base}/runs/{run2['run_id']}/review", params={"state": "reviewed", "include_uncoded": "true"}
                           ).raise_for_status().json()
        print(f"review: {after['total']} units decided; " + "; ".join(
            f"{c['name']} {c['accepted']}/{c['rejected']}/{c['added']}" for c in after["summary"]["categories"]))
        assert after["total"] == decided
        # learning (#53): the first decision becomes an example or counter-example in the draft
        first = after["units"][0]
        decision = first["review"]["decisions"][0]
        kind = "counter_example" if decision["verdict"] == "rejected" else "example"
        learned = client.post(f"{base}/runs/{run2['run_id']}/review/{first['unit_id']}/learn",
                              json={"category_id": decision["category_id"], "kind": kind})
        assert learned.status_code == 200, learned.text
        assert learned.json()["history"][-1]["action"] == f"codebook.{kind}"

        # CSV export of the codings (#54), with review states and citations
        exported = client.get(f"{base}/runs/{run2['run_id']}/export.csv", params={"delimiter": "semicolon"})
        assert exported.status_code == 200, exported.text
        lines = exported.text.lstrip("\ufeff").splitlines()
        assert lines[0].startswith("project;run_id;codebook_version")
        print(f"export: {len(lines) - 1} coding rows; first: {lines[1][:160] if len(lines) > 1 else '-'}")
        statements = client.get(f"{base}/statements.csv")
        assert statements.status_code == 200 and statements.text.lstrip("\ufeff").startswith("podcast,episode_id")

        packed = client.get(f"{base}/runs/{run2['run_id']}/export.qdpx")
        assert packed.status_code == 200, packed.text
        import io
        import zipfile

        qde = zipfile.ZipFile(io.BytesIO(packed.content)).read("project.qde").decode("utf-8")
        try:
            import xmlschema
        except ImportError:
            xmlschema = None
        if xmlschema:
            schema = Path(__file__).resolve().parent.parent / "fixtures" / "refi_qda" / "Project-mrt2019.xsd"
            xmlschema.XMLSchema(str(schema)).validate(qde)
        print(f"qdpx: {len(packed.content)} bytes, {qde.count('<PlainTextSelection ')} coded selections, "
              f"{'valid against the REFI-QDA schema' if xmlschema else 'schema not checked (pip install xmlschema)'}")

        appendix = client.get(f"{base}/appendix.md", params={"lang": "de"})
        assert appendix.status_code == 200 and appendix.text.startswith("# Methodenanhang")
        print("appendix: " + " / ".join(line for line in appendix.text.splitlines() if line.startswith("| Stabilität")
                                         or line.startswith("| Übereinstimmung")))

        # hypothesis check (#54): search, judge with evidence, count, summarise both sides
        started = client.post(f"{base}/hypotheses", json={"statement": "Die Sprecher stellen in dem Gespräch vor allem Fragen."})
        assert started.status_code == 202, started.text
        hid = started.json()["hypothesis_id"]
        deadline = time.monotonic() + RUN_TIMEOUT
        while True:
            check = client.get(f"{base}/hypotheses/{hid}").raise_for_status().json()
            if check["status"] != "running" or time.monotonic() > deadline:
                break
            time.sleep(3)
        assert check["status"] == "done", check.get("error")
        print(f"hypothesis: {len(check['passages'])} passages, {check['counts']['total']}, queries {check['queries']}")
        print(f"  summary: {check['summary'][:200]!r}")
        for passage in check["passages"]:
            judgement = passage["judgement"]
            assert judgement["verdict"] in ("supports", "contradicts", "neutral", "irrelevant", "no_evidence", "failed")
            if judgement["verdict"] in ("supports", "contradicts", "neutral"):
                assert judgement["quote"], "a counted judgement has its words from the passage"

        # people code a sample: one in the web app's way, one by CSV; then kappa per category
        sample = client.post(f"{base}/runs/{run2['run_id']}/samples", json={"size": 5, "seed": 1})
        assert sample.status_code == 201, sample.text
        sample = sample.json()
        spath = f"{base}/runs/{run2['run_id']}/samples/{sample['sample_id']}"
        shown = client.get(spath).raise_for_status().json()
        assert len(shown["units"]) == sample["size"] and all("codes" not in u for u in shown["units"])
        first_category = shown["categories"][0]["id"]
        for i, unit in enumerate(shown["units"]):
            client.put(f"{spath}/codings/{unit['unit_id']}",
                       json={"category_ids": [first_category] if i % 2 == 0 else []}).raise_for_status()
        csv_text = client.get(f"{spath}/export.csv").raise_for_status().text
        imported = client.post(f"{spath}/import", files={"file": ("sample.csv", csv_text.encode("utf-8"))},
                               data={"coder": "e2e-second"}).raise_for_status().json()
        assert imported == {"coder": "e2e-second", "units": sample["size"]}
        result = client.get(f"{spath}/agreement").raise_for_status().json()
        print(f"agreement: coded by {result['coded_by']}")
        for category in result["categories"]:
            print("  " + category["name"] + ": " + "; ".join(
                f"{r['a']}–{r['b']} kappa {r['kappa']} ({r['both']}/{r['only_a']}/{r['only_b']}/{r['neither']})"
                for r in category["comparisons"]))
        assert len(result["coded_by"]) == 2 and set(result["coded_by"].values()) == {sample["size"]}
        between_people = [r for c in result["categories"] for r in c["comparisons"] if r["a"] != "AI"]
        assert all(r["observed"] == 1.0 for r in between_people), "the CSV round trip must keep the codings"
    finally:
        if project_id:
            client.delete(f"/analysis/projects/{project_id}")
        client.delete(f"/podcasts/{podcast}", params={"delete_audio": "true"})
