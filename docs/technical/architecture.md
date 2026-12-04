# Architecture

## System Overview

YakHack is composed of six core parts:

- Frontend: a standalone React app, served by the API (`runner/web_ui.py`); it replaced OpenSearch Dashboards
- Backend based on FastAPI
- Runner for asynchronous processing
- Audio storage: SeaweedFS, or any S3-compatible server (see [storage.md](storage.md))
- OpenSearch for transcripts, vector search and everything people add (see [search-and-indexing.md](search-and-indexing.md))
- Keycloak for sign-in, roles and teams (see [authentication.md](authentication.md))

The UI and API messages say project, recording and analysis. Routes and fields keep their older names: `/podcasts`, `podcast_name`, `/episodes`, `episode_id`, `/analysis/projects`.

## Component Layout

```mermaid
flowchart LR
    User --> Frontend
    User --> Keycloak
    Frontend --> Backend
    Backend --> Keycloak
    Backend --> OpenSearch
    Backend --> Storage[Audio storage: SeaweedFS or S3]
    Backend --> Queue[Job queue in memory]
    Queue --> Runner
    Runner --> Storage
    Runner --> ASR[Speech recognition: WhisperX, Parakeet or Whisper on the NPU]
    Runner --> LLM[Language model server: FastFlowLM, Ollama or OpenAI-compatible]
    Runner --> OpenSearch
    Backend --> LLM
```

Uploads and re-runs go through the API's in-memory job queue (`runner/jobs.py`), which runs the Runner code in the API process, one job at a time. The web app signs in at Keycloak; the API checks its tokens. Chat, summaries and coding call the language model server.

## Backend Responsibilities

- Expose API endpoints for processing, health checks, and status
- Coordinate Runner jobs
- Answer chat questions from the indexed segments, check each sentence of the answer, and save the answer (`CHAT_SAVE`, default on)
- Store statement reviews, analyses, codings and questionnaires
- Provide structured output for the UI
- Integrate with OpenSearch and the audio storage

## Runner Responsibilities

Processing runs `main.process` for uploads and `process_file_force` in `api_server.py` for re-runs (see [processing-pipeline.md](processing-pipeline.md)):

- Read the audio from storage and extract its metadata
- Transcribe with the project's speech recognition engine, and separate speakers (diarization)
- Name speakers from the regular speakers' voice samples; mark everyone else as a guest
- Categorise the recording and write the summary; each summary statement is checked against its passages
- Record provenance: model, prompt version and settings of each result
- Store the episode document, embed the segments and index the segment documents in OpenSearch
- Trigger asynchronous notifications (planned, not wired; see [notifications.md](notifications.md))

The shared UI schema is not generated: only `runner/pipeline.py` writes it, and neither the API nor `main.py` uses that pipeline (see [runner-schema.md](runner-schema.md)).

## Main API routes

Roles as declared with `require()` in `api_server.py`. A higher role includes the lower ones. "service" means the endpoint also accepts the service token. Analysis routes are in [analysis-projects.md](analysis-projects.md), questionnaire routes in [questionnaires.md](questionnaires.md).

| Method | Path | Role |
|---|---|---|
| GET | `/podcasts`, `/podcasts/{name}/episodes` | viewer |
| POST | `/podcasts` | editor (201) |
| PATCH | `/podcasts/{name}` | editor |
| PUT | `/podcasts/{name}/asr-engine` | editor |
| PUT | `/podcasts/{name}/teams` | admin |
| DELETE | `/podcasts/{name}` | admin |
| POST | `/podcasts/{name}/episodes` | editor (202, queued) |
| GET | `/episodes/{id}` | viewer |
| PUT | `/episodes/{id}/statements/{n}/review` | reviewer |
| POST | `/episodes/{id}/reprocess` | editor (202, queued) |
| DELETE | `/episodes/{id}` | editor |
| GET | `/jobs` | editor |
| POST | `/chat`, `/chat/stream` | viewer |
| GET | `/chat/answers`, `/chat/answers/{id}` | viewer; only answers whose quoted projects the person may all see |
| DELETE | `/chat/answers/{id}` | viewer; only the asker, or an editor who sees every quoted project |
| GET | `/health` | public |
| GET | `/health/opensearch`, `/health/ollama`, `/health/llm`, `/health/seaweedfs`, `/hardware`, `/status` | editor or service |
| GET | `/audit` | admin |
| GET, PATCH, POST | `/speakers`, `/speakers/{id}`, `/speakers/merge`, `/speakers/{id}/reprocess`, `/speakers/episodes/{id}/…` | admin |
| GET | `/logs`, `/logs/stream`, `/logs/download`, `/config` | admin |
| POST, GET | `/process/*` (incl. `/process/file`), `/scan*` (incl. `/scan/preview`) | admin or service |
| GET, POST | `/debug/metadata/{path}`, `/debug/process/{path}` | admin |
| GET | `/auth/config`, `/auth/me` | public, signed in |

## Design Constraints

- Keep authentication for users and Runner separate
- Preserve original transcript text
- Keep processing idempotent where possible
- Prefer asynchronous and non-blocking flows
- Preserve backward compatibility for current API usage
