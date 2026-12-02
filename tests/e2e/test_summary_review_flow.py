"""
End-to-end: review the statements of an AI summary (#53, slice 5).

Uploads the German test conversation with an AI summary, then rejects one statement
with a reason and corrects or accepts another, and checks that the episode shows the
decisions and keeps the rejected statement. The podcast is deleted afterwards.
Needs the language model, so it runs with YAKHACK_E2E_ANALYSIS=1:

    YAKHACK_E2E_ANALYSIS=1 scripts/e2e.sh -k summary_review
"""

from __future__ import annotations

import json
import os
import uuid

import pytest

from test_upload_roundtrip import API, FIXTURES, client, wait_for_job  # noqa: F401 - the client fixture

REFERENCE = FIXTURES / "conversation-de.json"

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.skipif(not API, reason="set YAKHACK_E2E_API to a running YakHack API to run end-to-end tests"),
    pytest.mark.skipif(os.getenv("YAKHACK_E2E_ANALYSIS") != "1", reason="set YAKHACK_E2E_ANALYSIS=1 (needs the language model)"),
    pytest.mark.skipif(not REFERENCE.exists(), reason="no German test conversation in tests/fixtures/audio"),
]


def test_review_summary_statements(client):  # noqa: F811
    ref = json.loads(REFERENCE.read_text(encoding="utf-8"))
    podcast = f"e2e-statements-{uuid.uuid4().hex[:6]}"
    client.post("/podcasts", json={"podcast_name": podcast, "language": "de",
                                   "description": "End-to-end test; safe to delete.", "default_speakers": []}
                ).raise_for_status()
    try:
        audio = FIXTURES / ref["audio"]
        with open(audio, "rb") as fh:
            resp = client.post(f"/podcasts/{podcast}/episodes", files={"file": (audio.name, fh, "audio/mpeg")},
                               data={"name_speakers": "false", "with_ai_summary": "true"})
        assert resp.status_code == 202, resp.text
        job = wait_for_job(client, resp.json()["job"]["job_id"])
        assert job["status"] == "done", f"processing failed: {job['error']}"
        episode_id = job["episode_id"]
        episode = client.get(f"/episodes/{episode_id}").raise_for_status().json()
        statements = episode.get("summary_statements") or []
        print(f"\nsummary statements: {len(statements)}")
        for s in statements:
            print(f"  {s['status']:12} {s['text'][:90]!r}")
        if not statements:
            pytest.skip("the summary of 35 seconds of random sentences had no statements to review")

        base = f"/episodes/{episode_id}/statements"
        missing_reason = client.put(f"{base}/0/review", json={"verdict": "rejected"})
        assert missing_reason.status_code == 400
        rejected = client.put(f"{base}/0/review", json={"verdict": "rejected", "reason": "e2e: not in the passages"})
        assert rejected.status_code == 200, rejected.text
        if len(statements) > 1:
            corrected = client.put(f"{base}/1/review", json={"verdict": "corrected", "reason": "e2e: see the first passage",
                                                             "segment_indices": [0]})
            assert corrected.status_code == 200, corrected.text

        shown = client.get(f"/episodes/{episode_id}").raise_for_status().json()["summary_statements"]
        assert len(shown) == len(statements), "rejected statements stay in the summary"
        assert shown[0]["review"]["verdict"] == "rejected" and shown[0]["review"]["outdated"] is False
        assert shown[0]["review"]["reviewer"] and shown[0]["review"]["reviewed_at"]
        if len(statements) > 1:
            assert shown[1]["review"]["passages"][0]["segment_index"] == 0
    finally:
        client.delete(f"/podcasts/{podcast}", params={"delete_audio": "true"})
