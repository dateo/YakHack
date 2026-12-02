"""
End-to-end: upload a test conversation and check what YakHack makes of it.

Runs against a real API with its services (the local Docker stack is enough):

    set -a; . docker/local.env; set +a
    venv/bin/python api_server.py &
    YAKHACK_E2E_API=http://localhost:8000 venv/bin/python -m pytest -q tests/e2e -s

The API must run with AUTH_MODE=off, or YAKHACK_E2E_TOKEN must hold an
access token of an admin (the test deletes its podcast at the end).

Skipped unless YAKHACK_E2E_API is set and a reference conversation exists in
tests/fixtures/audio/ (build them with scripts/build_test_conversations.py).

For each conversation it creates a podcast named "e2e-<lang>-<random>", uploads
the audio, waits for the job, then checks:
  - transcript word error rate <= YAKHACK_E2E_MAX_WER (default 0.10)
  - number of speakers within YAKHACK_E2E_SPEAKER_TOLERANCE (default 1) of the reference
  - a question taken from one reference sentence returns that passage among its sources
    (only when YAKHACK_E2E_CHAT=1, since it needs the language model)
Afterwards the whole test podcast is deleted, audio files included, also
when a check failed.
"""

from __future__ import annotations

import json
import os
import time
import uuid
from pathlib import Path

import httpx
import pytest

from runner.evaluation import distinct_speakers, overlap_seconds, word_error_rate

API = os.getenv("YAKHACK_E2E_API")
FIXTURES = Path(__file__).resolve().parent.parent / "fixtures" / "audio"
REFERENCES = sorted(FIXTURES.glob("conversation-*.json"))
# Baseline 2026-11-30 (large-v2, CPU int8, whisperx 3.8.6, pyannote community-1):
# de 7.8 %, en 5.6 % word error rate; 2 of 3 speakers found in both (#19).
MAX_WER = float(os.getenv("YAKHACK_E2E_MAX_WER", "0.10"))
SPEAKER_TOLERANCE = int(os.getenv("YAKHACK_E2E_SPEAKER_TOLERANCE", "1"))
JOB_TIMEOUT = int(os.getenv("YAKHACK_E2E_JOB_TIMEOUT", "1800"))
ASK = os.getenv("YAKHACK_E2E_CHAT") == "1"
# The API checks sign-ins: pass an admin's access token (the test deletes its podcast), or run
# the API with AUTH_MODE=off for this test.
TOKEN = os.getenv("YAKHACK_E2E_TOKEN")

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.skipif(not API, reason="set YAKHACK_E2E_API to a running YakHack API to run end-to-end tests"),
    pytest.mark.skipif(not REFERENCES, reason="no test conversations; build them with scripts/build_test_conversations.py"),
]


@pytest.fixture(scope="module")
def client():
    headers = {"Authorization": f"Bearer {TOKEN}"} if TOKEN else {}
    with httpx.Client(base_url=API, timeout=120, headers=headers) as c:
        # The API may still be starting (it waits for Ollama): wait for it, then
        # say plainly what is wrong instead of a stack trace.
        deadline = time.monotonic() + int(os.getenv("YAKHACK_E2E_WAIT", "180"))
        while True:
            try:
                # /auth/config answers at once; /health checks every service and lists storage, which
                # on a long-running YakHack with many files can take longer than this timeout
                c.get("/auth/config", timeout=10).raise_for_status()
                break
            except httpx.HTTPError as exc:
                if time.monotonic() > deadline:
                    pytest.fail(f"The YakHack API at {API} is not reachable ({exc}). Start it first: "
                                "set -a; . docker/local.env; set +a; AUTH_MODE=off venv/bin/python api_server.py",
                                pytrace=False)
                print(f"waiting for the API at {API} …")
                time.sleep(5)
        auth = c.get("/auth/me")
        if auth.status_code in (401, 403):
            pytest.fail(f"The API at {API} needs sign-in: start it with AUTH_MODE=off for this test, or set "
                        "YAKHACK_E2E_TOKEN to an admin's access token.", pytrace=False)
        if auth.is_success and auth.json().get("role") != "admin":
            pytest.fail("YAKHACK_E2E_TOKEN must belong to an admin: the test deletes its podcast at the end.", pytrace=False)
        # The test creates and deletes podcasts: never against a shared OpenSearch by accident
        # (an API started without docker/local.env uses the endpoint from .env).
        config = c.get("/config")
        if config.is_success:
            endpoint = str(config.json().get("opensearch", {}).get("endpoint") or "")
            host = endpoint.split("://")[-1].split("/")[0].split(":")[0]
            if host not in ("localhost", "127.0.0.1", "opensearch") and os.getenv("YAKHACK_E2E_ALLOW_REMOTE") != "1":
                pytest.fail(f"The API writes to OpenSearch at {endpoint}, not the local stack. Restart it after "
                            "'set -a; . docker/local.env; set +a', or set YAKHACK_E2E_ALLOW_REMOTE=1 if that "
                            "OpenSearch is meant for tests.", pytrace=False)
        yield c


def wait_for_job(client: httpx.Client, job_id: str) -> dict:
    deadline = time.monotonic() + JOB_TIMEOUT
    while time.monotonic() < deadline:
        jobs = client.get("/jobs").raise_for_status().json()["jobs"]
        job = next((j for j in jobs if j["job_id"] == job_id), None)
        assert job is not None, f"job {job_id} disappeared from the queue"
        if job["status"] in ("done", "failed"):
            return job
        time.sleep(5)
    pytest.fail(f"job {job_id} did not finish within {JOB_TIMEOUT} s")


@pytest.mark.parametrize("ref_path", REFERENCES, ids=[p.stem for p in REFERENCES])
def test_upload_transcribe_and_ask(client, ref_path):
    ref = json.loads(ref_path.read_text(encoding="utf-8"))
    audio = FIXTURES / ref["audio"]
    assert audio.exists(), f"{audio.name} is missing next to {ref_path.name}"

    podcast = f"e2e-{ref['language']}-{uuid.uuid4().hex[:6]}"
    client.post("/podcasts", json={"podcast_name": podcast, "language": ref["language"],
                                   "description": "End-to-end test; safe to delete.", "default_speakers": []}).raise_for_status()
    try:
        check_conversation(client, podcast, ref, audio)
    finally:
        client.delete(f"/podcasts/{podcast}", params={"delete_audio": "true"})


def check_conversation(client: httpx.Client, podcast: str, ref: dict, audio: Path) -> None:
    with open(audio, "rb") as fh:
        resp = client.post(f"/podcasts/{podcast}/episodes",
                           files={"file": (audio.name, fh, "audio/mpeg")},
                           # naming off: speakers must still be separated (#33)
                           data={"name_speakers": "false", "with_ai_summary": "false"})
    assert resp.status_code == 202, resp.text
    job = wait_for_job(client, resp.json()["job"]["job_id"])
    assert job["status"] == "done", f"processing failed: {job['error']}"
    episode_id = job["episode_id"]
    assert episode_id, "job finished without an episode id"

    episode = client.get(f"/episodes/{episode_id}").raise_for_status().json()
    segments = episode["segments"]

    reference_text = " ".join(s["text"] for s in ref["segments"])
    hypothesis = " ".join(s["text"] for s in segments)
    wer = word_error_rate(reference_text, hypothesis)
    print(f"\n{ref['name']}: {wer}")
    assert wer.wer <= MAX_WER, f"{ref['name']}: {wer}"

    found, expected = distinct_speakers(segments), len(ref["speakers"])
    print(f"{ref['name']}: {found} speakers found, {expected} in the reference")
    assert abs(found - expected) <= SPEAKER_TOLERANCE

    if ASK:
        target = max(ref["segments"], key=lambda s: len(s["text"]))
        answer = client.post("/chat", json={"question": target["text"], "scope": "episode",
                                            "podcast_name": podcast, "episode_id": episode_id}).raise_for_status().json()
        hits = [c for c in answer["context"] if overlap_seconds(c["start"], c["end"], target["start"] - 2, target["end"] + 2) > 0]
        assert hits, f"no cited passage near {target['start']}–{target['end']} s for: {target['text']}"
