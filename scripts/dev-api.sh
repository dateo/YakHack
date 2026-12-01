#!/usr/bin/env bash
# Start the YakHack API against the local stack (docker/docker-compose.local.yml).
#
#   scripts/dev-api.sh                                           # docker/local.env (+ docker/setup.env, docker/storage.env)
#   scripts/dev-api.sh AUTH_MODE=off                             # overrides as KEY=VALUE arguments
#   scripts/dev-api.sh DIARIZATION_MODEL=pyannote/speaker-diarization-3.1 --port 8001
#
# The files are the only source: .env, then docker/local.env, then
# docker/storage.env, each overriding the one before and anything the shell
# already exported (an old token or endpoint from an earlier `. .env` cannot
# leak in). KEY=VALUE arguments override the files.
set -euo pipefail
cd "$(dirname "$0")/.."

load() {  # export the KEY=VALUE lines of $1
  local file="$1" line
  [ -f "$file" ] || return 0
  while IFS= read -r line || [ -n "$line" ]; do
    line="${line%%#*}"; line="${line%"${line##*[![:space:]]}"}"
    [[ "$line" =~ ^[A-Za-z_][A-Za-z0-9_]*= ]] && export "$line"
  done < "$file"
}

load .env
load docker/local.env
load docker/setup.env     # written by scripts/setup.py (engines, language model)
load docker/storage.env

# leading KEY=VALUE arguments override the files; the rest go to api_server.py
while [ $# -gt 0 ] && [[ "$1" =~ ^[A-Za-z_][A-Za-z0-9_]*= ]]; do
  export "$1"; shift
done

echo "OpenSearch ${OPENSEARCH_ENDPOINT:-?} · storage ${STORAGE_BACKEND:-seaweedfs} ${S3_ENDPOINT:-${SEAWEED_S3_ENDPOINT:-?}} · sign-in ${AUTH_MODE:-oidc}"
exec venv/bin/python api_server.py "$@"
