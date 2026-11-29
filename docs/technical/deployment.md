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

## Local development stack

For work on a laptop, `docker/docker-compose.local.yml` runs only what the API needs, bound to localhost: a single-node OpenSearch (security off, plain HTTP), SeaweedFS (master, volume, filer and S3 in one container) and Keycloak (dev mode on :8180 with the `yakhack` realm imported). Ollama is an optional profile.

```
docker compose -f docker/docker-compose.local.yml up -d                  # OpenSearch, SeaweedFS, Keycloak
docker compose -f docker/docker-compose.local.yml --profile llm up -d    # also Ollama
docker exec yakhack-ollama ollama pull mistral                           # once, if you use the profile

set -a; . docker/local.env; set +a       # point the API at the local stack (overrides .env)
venv/bin/python api_server.py            # API on :8000
cd web && npm run dev                    # web app on :5173
```

The local stack starts empty. Add podcasts and process episodes into it; data stays in Docker volumes until `docker compose -f docker/docker-compose.local.yml down -v`. The S3 keys in `docker/local/s3.json` and `docker/local.env` are fixed development values: never use this stack on a shared or reachable host.

Sign in at http://localhost:5173 with one of the realm's test users:

| User | Password | Role | Team |
|---|---|---|---|
| `admin` | `admin-local` | admin | – (sees everything) |
| `editor` | `editor-local` | editor | newsroom |
| `researcher` | `researcher-local` | editor | research |
| `viewer` | `viewer-local` | viewer | newsroom |
| `newcomer` | `newcomer-local` | none (shows "no access yet") | – |

Keycloak's console is at http://localhost:8180/admin (`admin` / `keycloak-local`). Keycloak runs in dev mode with an in-memory database: the realm is imported again on every start, so changes made in the console are lost. To work without Keycloak, set `AUTH_MODE=off` before starting the API; every request then acts as an admin. See `authentication.md`.

If SeaweedFS is not reachable, the API still starts: browsing transcripts and asking questions work, and uploads and audio playback fail until storage is back (Processing shows "Audio storage: Unavailable").
