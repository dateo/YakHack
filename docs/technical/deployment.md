# Deployment

## Runtime Services

YakHack depends on:

- FastAPI backend
- SeaweedFS master
- SeaweedFS volume
- SeaweedFS filer
- OpenSearch
- Ollama

## Container Guidance

- Pin storage-related container versions
- Persist master, volume, and filer data directories
- Use health checks for dependent services
- Wait for service readiness before starting dependent processes

## Startup Requirements

At startup the system should verify:

- OpenSearch connectivity
- SeaweedFS accessibility
- Ollama availability
- required Ollama models
- environment configuration

## Failure Policy

The application should fail early for hard dependencies that are required for processing or storage integrity.

Soft failures may be reported through degraded health endpoints when the system can still operate in a limited mode.
