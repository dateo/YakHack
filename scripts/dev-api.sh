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
#
# FastFlowLM (the AMD NPU, #31): when docker/setup.env names a FastFlowLM server
# (FLM_SERVE_ARGS, written by scripts/setup.py) and it does not answer, it is
# started here and stopped together with the API. One that already runs is used
# as it is. Log: logs/flm.log.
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

flm_pid=""
flm_url="${FLM_URL:-${LLM_BASE_URL:-}}"
if [ -n "${FLM_SERVE_ARGS:-}" ] && [ -n "$flm_url" ] && ! curl -fs -m 3 "$flm_url/models" >/dev/null 2>&1; then
  if ! command -v flm >/dev/null 2>&1; then
    echo "FastFlowLM is configured (docker/setup.env) but the flm program is not installed; the NPU is not used." >&2
  else
    # flm serve would download missing models by itself: show their licenses and ask first
    # shellcheck disable=SC2086
    python3 -m setup_wizard.flm_models $FLM_SERVE_ARGS || exit 1
    mkdir -p logs
    echo "Starting FastFlowLM: flm serve $FLM_SERVE_ARGS (log: logs/flm.log)"
    # shellcheck disable=SC2086  # the arguments are meant to be split
    flm serve $FLM_SERVE_ARGS >> logs/flm.log 2>&1 &
    flm_pid=$!
    for i in $(seq 1 900); do  # up to 30 minutes: loading large models takes time
      curl -fs -m 3 "$flm_url/models" >/dev/null 2>&1 && break
      if ! kill -0 "$flm_pid" 2>/dev/null; then
        echo "FastFlowLM stopped while starting; last lines of logs/flm.log:" >&2
        tail -c 2000 logs/flm.log | tr '\r' '\n' | sed 's/\x1b\[[0-9;?]*[A-Za-z]//g' | grep -v '^\s*$' | tail -10 >&2
        exit 1
      fi
      if [ $((i % 5)) = 0 ]; then
        echo "  FastFlowLM: $(tail -c 400 logs/flm.log | tr '\r' '\n' | sed 's/\x1b\[[0-9;?]*[A-Za-z]//g' | grep -v '^\s*$' | tail -1)"
      fi
      sleep 2
    done
    echo "FastFlowLM answers at $flm_url"
  fi
fi

if [ -z "$flm_pid" ]; then
  exec venv/bin/python api_server.py "$@"
fi
# FastFlowLM was started here: stop it when the API stops (Ctrl-C, or a kill from scripts/e2e.sh)
venv/bin/python api_server.py "$@" &
api_pid=$!
stop() { kill "$api_pid" 2>/dev/null || true; kill "$flm_pid" 2>/dev/null || true; }
trap stop INT TERM
status=0
wait "$api_pid" || status=$?
stop
wait "$flm_pid" 2>/dev/null || true
exit "$status"
