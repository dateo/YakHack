"""
End-to-end: a questionnaire for a podcast (#85, slices 1 to 3).

Creates a podcast, a questionnaire with a scale, a choice and a free-text question,
edits it, answers it twice (the second answer replaces the first), changes the answered
questions (a new version), reads the results and the CSV, publishes the results, checks
the list and the refusals, and deletes both. Needs no language model
and no upload:

    scripts/e2e.sh -k questionnaire
"""

from __future__ import annotations

import os
import uuid

import pytest

from test_upload_roundtrip import API, client  # noqa: F401 - the client fixture

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.skipif(not API, reason="set YAKHACK_E2E_API to a running YakHack API to run end-to-end tests"),
]

QUESTIONS = [
    {"text": "Wie gefällt dir die Folge?", "kind": "scale", "low_label": "gar nicht", "high_label": "sehr", "required": True},
    {"text": "Welche Themen willst du hören?", "kind": "multiple", "options": ["Datenschutz", "Sicherheit"]},
    {"text": "Was fehlt dir?", "kind": "text"},
]


def test_questionnaire_lifecycle(client):  # noqa: F811
    podcast = f"e2e-questionnaire-{uuid.uuid4().hex[:6]}"
    client.post("/podcasts", json={"podcast_name": podcast, "language": "de",
                                   "description": "End-to-end test; safe to delete.", "default_speakers": []}
                ).raise_for_status()
    qid = None
    try:
        bad = client.post("/questionnaires", json={"podcast_name": podcast, "title": "x", "questions": [{"kind": "essay"}]})
        assert bad.status_code == 400, bad.text
        unknown = client.post("/questionnaires", json={"podcast_name": podcast, "title": "x", "episode_ids": ["nope"]})
        assert unknown.status_code == 400, unknown.text

        created = client.post("/questionnaires", json={"podcast_name": podcast, "title": "Feedback", "questions": QUESTIONS})
        assert created.status_code == 201, created.text
        doc = created.json()
        qid = doc["questionnaire_id"]
        assert [q["kind"] for q in doc["questions"]] == ["scale", "multiple", "text"] and doc["version"] == 1

        listed = client.get("/questionnaires", params={"podcast": podcast}).raise_for_status().json()["questionnaires"]
        assert [(q["questionnaire_id"], q["questions"], q["answers"]) for q in listed] == [(qid, 3, 0)]

        edited = client.put(f"/questionnaires/{qid}", json={"revision": doc["revision"], "title": "Hörerumfrage",
                                                            "questions": doc["questions"][:2]})
        assert edited.status_code == 200, edited.text
        assert edited.json()["version"] == 1 and len(edited.json()["questions"]) == 2  # no answers yet: changed in place
        stale = client.put(f"/questionnaires/{qid}", json={"revision": doc["revision"], "title": "Alt"})
        assert stale.status_code == 409
        print(f"\nquestionnaire {qid}: {[h['summary'] for h in edited.json()['history']]}")

        # answering (slice 2): one answer per person and version; answering again replaces it
        current = edited.json()
        answer = f"/questionnaires/{qid}/answer"
        empty = client.put(answer, json={"revision": current["revision"], "values": {}})
        if empty.status_code in (404, 405) and "questionnaire" not in empty.text.lower():
            pytest.fail("The running YakHack has no answer routes: restart it on this branch (scripts/yakhack.sh).")
        assert empty.status_code == 400, empty.text
        first = client.put(answer, json={"revision": current["revision"], "values": {current["questions"][0]["question_id"]: 4}})
        assert first.status_code == 200, first.text
        second = client.put(answer, json={"revision": current["revision"], "values": {
            current["questions"][0]["question_id"]: 5, current["questions"][1]["question_id"]: ["Sicherheit"]}})
        assert second.status_code == 200 and second.json()["version"] == 1
        assert client.get(f"/questionnaires/{qid}").json()["answers"] == {"1": 1}

        # results (slice 3): counts per question, the answers as CSV
        res = client.get(f"/questionnaires/{qid}/results")
        assert res.status_code == 200, res.text
        assert res.json()["answers"] == 1 and res.json()["questions"][0]["mean"] == 5
        exported = client.get(f"/questionnaires/{qid}/answers.csv", params={"delimiter": "semicolon"})
        assert exported.status_code == 200 and exported.text.count("\n") == 2, exported.text
        published = client.put(f"/questionnaires/{qid}", json={"revision": current["revision"], "results_published": True})
        assert published.status_code == 200 and published.json()["results_published"] is True
        current = published.json()

        # answered questions start a new version when changed
        renewed = client.put(f"/questionnaires/{qid}", json={"revision": current["revision"], "questions": current["questions"][:1]})
        assert renewed.status_code == 200 and renewed.json()["version"] == 2, renewed.text
        assert client.get(answer).json()["answer"] is None  # version 2 is not answered yet
        print(f"versions: {[v['version'] for v in renewed.json()['versions']]} + current {renewed.json()['version']}")

        removed = client.delete(f"/questionnaires/{qid}")
        assert removed.status_code == 200 and removed.json()["deleted_answers"] == 1
        qid = None
        assert client.get("/questionnaires", params={"podcast": podcast}).json()["questionnaires"] == []
    finally:
        if qid:
            client.delete(f"/questionnaires/{qid}")
        client.delete(f"/podcasts/{podcast}")


@pytest.mark.skipif(os.getenv("YAKHACK_E2E_CHAT") != "1", reason="set YAKHACK_E2E_CHAT=1 (needs the language model)")
def test_chat_finds_a_questionnaire_answer(client):  # noqa: F811
    """Slice 4: a free-text answer is found by Ask in the podcast's scope and marked as a questionnaire answer."""
    podcast = f"e2e-feedback-{uuid.uuid4().hex[:6]}"
    client.post("/podcasts", json={"podcast_name": podcast, "language": "de",
                                   "description": "End-to-end test; safe to delete.", "default_speakers": []}
                ).raise_for_status()
    qid = None
    try:
        q = client.post("/questionnaires", json={"podcast_name": podcast, "title": "Hörerumfrage", "questions": [
            {"question_id": "wish", "text": "Welche Gäste wünschst du dir?", "kind": "text"}]}).raise_for_status().json()
        qid = q["questionnaire_id"]
        client.put(f"/questionnaires/{qid}/answer", json={
            "revision": q["revision"], "values": {"wish": "Mehr Gäste aus der Feuerwehr und dem Rettungsdienst."}}
        ).raise_for_status()
        reply = client.post("/chat", json={"question": "Welche Gäste wünschen sich die Hörer?", "scope": "podcast",
                                           "podcast_name": podcast})
        assert reply.status_code == 200, reply.text
        body = reply.json()
        print(f"\nanswer: {body['answer'][:200]!r}")
        kinds = [c.get("kind") for c in body["context"]]
        assert "questionnaire_answer" in kinds, body["context"]
        found = body["context"][kinds.index("questionnaire_answer")]
        assert "Feuerwehr" in found["text"] and found["question"] == "Welche Gäste wünschst du dir?"
        if f"[{found['number']}]" in body["answer"]:  # cited: the note says it is a questionnaire answer
            assert "Fragebogen" in body["answer"] or "questionnaire answer" in body["answer"], body["answer"]
    finally:
        if qid:
            client.delete(f"/questionnaires/{qid}")
        client.delete(f"/podcasts/{podcast}")
