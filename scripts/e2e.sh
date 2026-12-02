#!/usr/bin/env bash
# Run the end-to-end test in one step: start the API against the local stack
# (scripts/dev-api.sh, sign-in off), wait until it answers, run tests/e2e, stop
# the API. Its log goes to logs/e2e-api.log. If YakHack already runs on the port
# (scripts/yakhack.sh AUTH_MODE=off), the tests run against that one instead.
#
#   scripts/e2e.sh                     # with the question check (needs Ollama)
#   YAKHACK_E2E_CHAT=0 scripts/e2e.sh  # transcription and speakers only
#   DIARIZATION_MODEL=pyannote/speaker-diarization-3.1 scripts/e2e.sh
#   FLM_URL=http://127.0.0.1:52625/v1 scripts/e2e.sh   # German on the NPU (FastFlowLM)
#   ASR_ENGINE=whisper scripts/e2e.sh                  # one engine for every podcast
set -euo pipefail
cd "$(dirname "$0")/.."

PORT="${YAKHACK_E2E_PORT:-8000}"
if (exec 3<>"/dev/tcp/127.0.0.1/$PORT") 2>/dev/null; then
  # A YakHack already running (scripts/yakhack.sh): test against it instead of starting one.
  # /auth/config answers at once; /health checks every service and can take longer than a timeout
  if curl -fs -m 15 "http://127.0.0.1:$PORT/auth/config" | grep -q '"mode"'; then
    echo "Testing the YakHack already running on port $PORT (it must run with AUTH_MODE=off, or set YAKHACK_E2E_TOKEN)."
    YAKHACK_E2E_API="http://127.0.0.1:$PORT" YAKHACK_E2E_CHAT="${YAKHACK_E2E_CHAT:-1}" \
      exec venv/bin/python -m pytest -q tests/e2e -s "$@"
  fi
  echo "Port $PORT is in use by something that is not YakHack. Stop it first:"
  echo "  ss -ltnp 'sport = :$PORT'    then    kill <pid>"
  exit 1
fi

# Wait for the local stack (docker/docker-compose.local.yml): an API started while
# SeaweedFS is still booting used to fall back to its filer for good (#35).
# Any HTTP answer counts; S3 answers anonymous requests with 403.
# YAKHACK_E2E_WAIT_FOR="" skips this, e.g. with storage on a NAS.
WAIT_FOR="${YAKHACK_E2E_WAIT_FOR-http://localhost:9200 http://localhost:8333 http://localhost:8888}"
for url in $WAIT_FOR; do
  for i in $(seq 1 60); do
    if curl -s -o /dev/null -m 3 "$url"; then break; fi
    if [ "$i" = 60 ]; then
      echo "$url does not answer after 2 minutes. Start the stack first:"
      echo "  docker compose -f docker/docker-compose.local.yml up -d"
      exit 1
    fi
    [ "$i" = 1 ] && echo "Waiting for $url …"
    sleep 2
  done
done

mkdir -p logs
scripts/dev-api.sh AUTH_MODE=off ${DIARIZATION_MODEL:+DIARIZATION_MODEL=$DIARIZATION_MODEL} \
  ${FLM_URL:+FLM_URL=$FLM_URL} ${ASR_ENGINE:+ASR_ENGINE=$ASR_ENGINE} --port "$PORT" > logs/e2e-api.log 2>&1 &
API_PID=$!
trap 'kill "$API_PID" 2>/dev/null; wait "$API_PID" 2>/dev/null || true' EXIT

echo "Starting the API (log: logs/e2e-api.log) …"
for _ in $(seq 1 90); do
  # Ours must still run: if another YakHack (still starting when the port was checked)
  # took the port, ours stops and /health would answer from the other one.
  if ! kill -0 "$API_PID" 2>/dev/null; then
    if grep -q "address already in use" logs/e2e-api.log; then
      echo "Port $PORT was taken while the test API started, probably by a YakHack that was still starting."
      echo "Wait until it answers (curl http://127.0.0.1:$PORT/auth/config), then run this again: the tests use it."
    else
      echo "The API stopped while starting; last lines of logs/e2e-api.log:"; tail -20 logs/e2e-api.log
    fi
    exit 1
  fi
  if curl -fs "http://127.0.0.1:$PORT/health" >/dev/null 2>&1; then break; fi
  sleep 2
done
sed -n 1p logs/e2e-api.log

YAKHACK_E2E_API="http://127.0.0.1:$PORT" YAKHACK_E2E_CHAT="${YAKHACK_E2E_CHAT:-1}" \
  venv/bin/python -m pytest -q tests/e2e -s "$@"
