"""
YakHack with made-up demo data, for the screenshots in docs/user (no Docker needed).

    python scripts/docs_demo/run.py [--port 8010]

Runs the real API and web app (web/dist; build it first with scripts/build-web.sh),
with three stand-ins: an in-memory OpenSearch (fake_opensearch.py), a bag-of-words
embedding instead of all-MiniLM, and a fake language model on 127.0.0.1:<port+1>
(fake_llm.py). Sign-in is off: you act as the local admin. Episodes are stored the
way processing stores them (summary with checked statements included); podcasts,
questionnaires, answers and the analysis project are created through the API.
Audio storage is absent, so playing or uploading audio does not work.

Everything lives in memory and is gone when the process ends. Not for real data.
"""

from __future__ import annotations

import argparse
import os
import site
import sys
import threading
import time
import types
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent


def _paths() -> None:
    for extra in [p for p in os.getenv("DEMO_SITE", "").split(os.pathsep) if p]:
        site.addsitedir(extra)
    venv = ROOT / "venv" / "lib" / f"python{sys.version_info.major}.{sys.version_info.minor}" / "site-packages"
    if venv.is_dir():
        site.addsitedir(str(venv))
    sys.path[:0] = [str(ROOT), str(HERE)]
    try:
        import magic  # noqa: F401
    except ImportError:  # only upload type sniffing needs libmagic
        sys.modules["magic"] = types.ModuleType("magic")


def _environment(port: int) -> None:
    os.environ.update({
        "AUTH_MODE": "off",
        "LLM_BASE_URL": f"http://127.0.0.1:{port + 1}/v1",
        "LLM_MODEL": "demo-model",
        "OLLAMA_ENDPOINT": "http://127.0.0.1:9",  # not the fake model's address, or YakHack waits for Ollama
        "SUPPORT_CHECK_URL": "",
        "SEAWEED_FILER_URL": "http://127.0.0.1:9",  # nothing there: storage reports itself unavailable
        "YAKHACK_SERVE_WEB": "on",
    })


def _stand_ins():
    from fake_opensearch import FakeEmbeddingModel, FakeOpenSearch
    import model_catalog
    from runner.hardware_manager import hardware_manager

    client, model = FakeOpenSearch(), FakeEmbeddingModel()
    hardware_manager.get_or_load("opensearch:client", lambda: client)
    hardware_manager.get_or_load("opensearch:embedding-model", lambda: model)
    hardware_manager.get_or_load(f"embedding:{model_catalog.embedding_model()}", lambda: model)

    from runner.opensearch_service import OpenSearchService

    def batch_index_documents(self, documents):  # opensearchpy's bulk helper needs a real transport
        for document in documents:
            client.index(index=self.index_name, id=document.get("segment_id") or document.get("episode_id"),
                         body=document)
        return len(documents)

    OpenSearchService.batch_index_documents = batch_index_documents

    import seaweed_storage

    seaweed_storage.SeaweedStorage = DemoStorage  # the API builds its storage at startup
    import logging

    logging.getLogger("httpx").setLevel(logging.WARNING)  # keeps the live log on the Processing page readable
    return client


class DemoStorage:
    """Audio storage that holds only the names of the demo episodes' files (no audio)."""

    backend, bucket, filer_url, s3_endpoint, s3_only, s3_available = "demo", "yakhack", "", "in memory", False, True

    def __init__(self, *args, **kwargs) -> None:
        from demo_data import EPISODES

        self.files = {f"{e['podcast']}/{e['file']}" for e in EPISODES}

    def validate_setup(self):
        return {"backend": self.backend, "bucket": self.bucket, "bucket_ok": True, "filer_ok": True, "errors": [],
                "connection_method": "s3", "s3_available": True, "filer_url": "", "s3_endpoint": self.s3_endpoint}

    def _use_s3(self) -> bool:
        return True

    def find_files_recursive(self, *args, **kwargs):
        return [{"name": path.rsplit("/", 1)[-1], "path": path, "size": 0} for path in sorted(self.files)]

    def file_exists(self, path: str) -> bool:
        return path in self.files

    def read_file(self, path: str):
        return None


def _serve(app, host: str, port: int) -> threading.Thread:
    import uvicorn

    server = uvicorn.Server(uvicorn.Config(app, host=host, port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    return thread


def _wait(url: str, seconds: int = 120) -> None:
    import httpx

    for _ in range(seconds * 2):
        try:
            httpx.get(url, timeout=2)
            return
        except httpx.HTTPError:
            time.sleep(0.5)
    raise SystemExit(f"{url} did not answer")


def _episode_result(episode, podcast):
    from runner.models import (Categorize, Content, EpisodeSummary, Metadata, PodcastEntry, Result, Speaker,
                               SpeakerSummary, TranscriptSegment)
    from summarization import summarize_episode_with_statements

    segments = []
    for i, s in enumerate(episode["segments"]):
        end = episode["segments"][i + 1]["start"] if i + 1 < len(episode["segments"]) else s["start"] + 12
        segments.append(TranscriptSegment(start=float(s["start"]), end=float(end), text=s["text"], speaker=s["speaker"],
                                          speaker_name=s["speaker"], text_original=s["text"], text_current=s["text"]))
    speakers = [Speaker(name=sp["name"], description=sp["description"]) for sp in podcast["speakers"] + episode["guests"]]
    entry = PodcastEntry(podcast_name=podcast["podcast_name"], description=podcast["description"],
                         language=podcast["language"], default_speakers=speakers)
    metadata = Metadata(title=episode["title"], display_name=episode["title"], date=episode["date"],
                        duration_seconds=segments[-1].end, file_path=episode["file"], album=podcast["podcast_name"])
    content = Content(segments=segments)
    text, statements = summarize_episode_with_statements(
        {"segments": [asdict(s) for s in segments]}, entry, metadata, True,
        language="deutsch" if podcast["language"] == "de" else "english")
    roles = {sp["name"]: sp["description"] for sp in podcast["speakers"] + episode["guests"]}
    said = {}
    for s in episode["segments"]:
        said.setdefault(s["speaker"], s["text"])
    return Result(
        podcast=entry, episodeMetadata=metadata, content=content,
        summary=EpisodeSummary(episode=text, statements=statements),
        categorize=Categorize(**episode["categorize"]),
        speakers=[SpeakerSummary(id=name, name=name, summary=f"{roles.get(name, '')}: {first}",
                                 role="host" if name in {sp["name"] for sp in podcast["speakers"]} else "guest")
                  for name, first in said.items()],
    )


def seed(base: str) -> None:
    import httpx

    from demo_data import ANALYSIS_PROJECT, CODEBOOK, EPISODES, PODCASTS, QUESTIONNAIRE, QUESTIONNAIRE_ANSWERS
    from opensearch import insert_segment
    from runner.provenance import episode_provenance
    from runner.segment_index import index_result_segments_logged

    api = httpx.Client(base_url=base, timeout=60)

    def call(method: str, path: str, **kwargs):
        response = api.request(method, path, **kwargs)
        if response.status_code >= 400:
            raise SystemExit(f"{method} {path}: {response.status_code} {response.text}")
        return response.json()

    for p in PODCASTS:
        call("POST", "/podcasts", json={"podcast_name": p["podcast_name"], "language": p["language"],
                                        "description": p["description"], "default_speakers": p["speakers"],
                                        "teams": p["teams"]})
    by_name = {p["podcast_name"]: p for p in PODCASTS}
    for episode in EPISODES:
        result = asdict(_episode_result(episode, by_name[episode["podcast"]]))
        result["episode_id"] = episode["episode_id"]
        result["source_file"] = f"{episode['podcast']}/{episode['file']}"
        result["provenance"] = episode_provenance({"segments": result["content"]["segments"]}, summary=True,
                                                  categories=True, speaker_summaries=True)
        insert_segment(result, episode["episode_id"])
        index_result_segments_logged(result, episode["episode_id"])

    import api_server

    # The Processing page's history: the queue's worker "processes" each upload by
    # naming the episode stored above (there is no audio to transcribe here).
    stored = {f"{e['podcast']}/{e['file']}": e["episode_id"] for e in EPISODES}

    async def already_stored(job):
        if job.file_path not in stored:
            raise RuntimeError("The docs demo has no audio storage: uploads are not processed.")
        return stored[job.file_path]

    api_server.job_queue.processors.update({"upload": already_stored, "reprocess": already_stored})
    for episode in EPISODES:
        api_server.job_queue.enqueue("upload", episode["podcast"], f"{episode['podcast']}/{episode['file']}",
                                     display_name=episode["file"])

    q = call("POST", "/questionnaires", json=QUESTIONNAIRE)
    for respondent, values in QUESTIONNAIRE_ANSWERS:  # stored as these people; the API would answer as "local"
        answers = api_server.get_questionnaire_answers()
        raw = {q["questions"][n - 1]["question_id"]: v for n, v in values.items()}
        doc = answers.save(q, respondent, None, raw)
        api_server.get_questionnaire_feedback().put(q, doc)

    project = call("POST", "/analysis/projects", json={
        "title": ANALYSIS_PROJECT["title"], "research_question": ANALYSIS_PROJECT["question"],
        "corpus": {"podcasts": [ANALYSIS_PROJECT["podcast_name"]]}, "categories": CODEBOOK})
    print(f"demo data ready: {len(PODCASTS)} podcasts, {len(EPISODES)} episodes, questionnaire "
          f"{q['questionnaire_id']}, project {project.get('project_id')}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8010)
    args = parser.parse_args()

    _paths()
    _environment(args.port)
    _stand_ins()
    import fake_llm

    _serve(fake_llm.app, "127.0.0.1", args.port + 1)
    _wait(f"http://127.0.0.1:{args.port + 1}/v1/models")

    import api_server

    _serve(api_server.server, args.host, args.port)
    base = f"http://127.0.0.1:{args.port}/api"
    _wait(f"{base}/podcasts")
    seed(base)
    print(f"YakHack demo on http://{args.host}:{args.port} (Ctrl-C ends it)", flush=True)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
