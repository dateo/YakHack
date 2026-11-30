#!/usr/bin/env bash
# Run the end-to-end test in one step: start the API against the local stack
# (scripts/dev-api.sh, sign-in off), wait until it answers, run tests/e2e, stop
# the API. Its log goes to logs/e2e-api.log.
#
#   scripts/e2e.sh                     # with the question check (needs Ollama)
#   YAKHACK_E2E_CHAT=0 scripts/e2e.sh  # transcription and speakers only
#   DIARIZATION_MODEL=pyannote/speaker-diarization-3.1 scripts/e2e.sh
set -euo pipefail
cd "$(dirname "$0")/.."

PORT="${YAKHACK_E2E_PORT:-8000}"
if (exec 3<>"/dev/tcp/127.0.0.1/$PORT") 2>/dev/null; then
  echo "Port $PORT is already in use, probably by another YakHack API. Stop it first:"
  echo "  ss -ltnp 'sport = :$PORT'    then    kill <pid>"
  exit 1
fi

mkdir -p logs
scripts/dev-api.sh AUTH_MODE=off ${DIARIZATION_MODEL:+DIARIZATION_MODEL=$DIARIZATION_MODEL} --port "$PORT" > logs/e2e-api.log 2>&1 &
API_PID=$!
trap 'kill "$API_PID" 2>/dev/null; wait "$API_PID" 2>/dev/null || true' EXIT

echo "Starting the API (log: logs/e2e-api.log) …"
for _ in $(seq 1 90); do
  if curl -fs "http://127.0.0.1:$PORT/health" >/dev/null 2>&1; then break; fi
  if ! kill -0 "$API_PID" 2>/dev/null; then
    echo "The API stopped while starting; last lines of logs/e2e-api.log:"; tail -20 logs/e2e-api.log; exit 1
  fi
  sleep 2
done
sed -n 1p logs/e2e-api.log

YAKHACK_E2E_API="http://127.0.0.1:$PORT" YAKHACK_E2E_CHAT="${YAKHACK_E2E_CHAT:-1}" \
  venv/bin/python -m pytest -q tests/e2e -s "$@"
