# Architecture

## System Overview

YakHack is composed of five core parts:

- Frontend: a standalone React app, served by the API (`runner/web_ui.py`); it replaced OpenSearch Dashboards
- Backend based on FastAPI
- Runner for asynchronous processing
- SeaweedFS for file storage
- OpenSearch for structured and vector search

## Component Layout

```mermaid
flowchart LR
    User --> Frontend
    User --> Keycloak
    Frontend --> Backend
    Backend --> Keycloak
    Backend --> OpenSearch
    Backend --> SeaweedFS
    Backend --> Queue[Job queue in memory]
    Queue --> Runner
    Runner --> SeaweedFS
    Runner --> WhisperX
    Runner --> LLM[Language model server: FastFlowLM, Ollama or OpenAI-compatible]
    Runner --> OpenSearch
    Backend --> LLM
```

Uploads and re-runs go through the API's in-memory job queue (`runner/jobs.py`), which runs the Runner code in the API process, one job at a time. The web app signs in at Keycloak; the API checks its tokens. Chat, summaries and coding call the language model server.

## Backend Responsibilities

- Expose API endpoints for processing, health checks, and status
- Coordinate Runner jobs
- Manage transcript updates
- Provide structured output for the UI
- Integrate with OpenSearch and SeaweedFS

## Runner Responsibilities

- Preprocess uploaded audio
- Generate transcripts
- Merge and normalize segments
- Generate embeddings
- Index segment documents in OpenSearch
- Generate the shared UI schema
- Trigger asynchronous notifications (planned, not wired; see [notifications.md](notifications.md))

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
| GET | `/health` | public |
| GET | `/health/opensearch`, `/health/ollama`, `/health/llm`, `/health/seaweedfs`, `/hardware`, `/status` | editor or service |
| GET | `/audit` | admin |
| GET, PATCH, POST | `/speakers`, `/speakers/{id}`, `/speakers/merge`, `/speakers/{id}/reprocess`, `/speakers/episodes/{id}/…` | admin |
| GET | `/logs`, `/logs/stream`, `/logs/download`, `/config` | admin |
| POST, GET | `/process/*`, `/scan*` | admin or service |
| GET | `/auth/config`, `/auth/me` | public, signed in |

## Design Constraints

- Keep authentication for users and Runner separate
- Preserve original transcript text
- Keep processing idempotent where possible
- Prefer asynchronous and non-blocking flows
- Preserve backward compatibility for current API usage
