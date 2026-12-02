#!/usr/bin/env bash
# Run YakHack on this machine with one command (standalone mode):
#   1. the services in Docker (OpenSearch, SeaweedFS, Keycloak; Ollama when the
#      settings use it), started if they are not running, and waited for;
#   2. the web app built when its sources changed (scripts/build-web.sh);
#   3. FastFlowLM on the NPU with the models the settings name (docker/setup.env,
#      written by scripts/setup.py), started by scripts/dev-api.sh unless it runs;
#   4. the API, which also serves the web app: http://localhost:8000
#
#   scripts/yakhack.sh                  # sign-in as configured
#   scripts/yakhack.sh AUTH_MODE=off    # no sign-in (local use, tests)
#
# Ctrl-C stops the API and the FastFlowLM it started; the Docker services keep
# running (docker compose -f docker/docker-compose.local.yml stop).
# The end-to-end tests run against it: scripts/e2e.sh uses a YakHack already
# answering on port 8000.
set -euo pipefail
cd "$(dirname "$0")/.."

setting() {  # the value of KEY in the settings files, later files winning (as dev-api.sh loads them)
  local key="$1" value="" file line
  for file in .env docker/local.env docker/setup.env; do
    [ -f "$file" ] || continue
    line="$(grep -E "^${key}=" "$file" | tail -1 || true)"
    [ -n "$line" ] && value="${line#*=}"
  done
  printf '%s' "$value"
}

compose=(docker compose -f docker/docker-compose.local.yml)
[ -f docker/setup.compose.yml ] && compose+=(-f docker/setup.compose.yml)
services=(opensearch seaweedfs keycloak)
if [[ "$(setting LLM_BASE_URL)$(setting SUPPORT_CHECK_URL)$(setting OLLAMA_ENDPOINT)" == *11434* ]]; then
  compose+=(--profile llm)
  services+=(ollama)
fi

if ! command -v docker >/dev/null 2>&1; then
  echo "Docker is not installed; YakHack needs it for OpenSearch and storage. See docs/technical/deployment.md." >&2
  exit 1
fi
echo "1. Services: ${services[*]}"
"${compose[@]}" up -d "${services[@]}"
# YAKHACK_WAIT_FOR="http://localhost:9200" when storage is elsewhere (e.g. a NAS, docker/storage.env)
for url in ${YAKHACK_WAIT_FOR-http://localhost:9200 http://localhost:8333 http://localhost:8888}; do
  for i in $(seq 1 90); do
    curl -s -o /dev/null -m 3 "$url" && break
    if [ "$i" = 90 ]; then echo "$url does not answer after 3 minutes: ${compose[*]} logs" >&2; exit 1; fi
    [ "$i" = 1 ] && echo "   waiting for $url …"
    sleep 2
  done
done

echo "2. Web app"
scripts/build-web.sh

echo "3. API (and FastFlowLM when configured) — open http://localhost:8000 when it is up"
exec scripts/dev-api.sh "$@"
