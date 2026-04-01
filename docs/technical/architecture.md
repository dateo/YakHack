# Architecture

## System Overview

YakHack is composed of five core parts:

- Frontend based on React and OpenSearch Dashboards
- Backend based on FastAPI
- Runner for asynchronous processing
- SeaweedFS for file storage
- OpenSearch for structured and vector search

## Component Layout

```mermaid
flowchart LR
    User --> Frontend
    Frontend --> Backend
    Backend --> OpenSearch
    Backend --> SeaweedFS
    SeaweedFS --> Runner
    Runner --> OpenSearch
    Runner --> Ollama
    Runner --> WhisperX
```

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
- Trigger asynchronous notifications

## Design Constraints

- Keep authentication for users and Runner separate
- Preserve original transcript text
- Keep processing idempotent where possible
- Prefer asynchronous and non-blocking flows
- Preserve backward compatibility for current API usage
