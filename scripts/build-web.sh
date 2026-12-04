#!/usr/bin/env bash
# Build the web app (web/dist) when it is missing or older than its sources, so the
# API can serve it (standalone mode, runner/web_ui.py). Installs the packages on
# first use. Without npm it says so and leaves the API to run alone.
#
#   scripts/build-web.sh          # build only when needed
#   scripts/build-web.sh --force  # always build
set -euo pipefail
cd "$(dirname "$0")/../web"

if ! command -v npm >/dev/null 2>&1; then
  echo "npm is not installed: the web app is not built, the API runs alone (install Node.js 22+ for the web app)." >&2
  exit 0
fi
if [ "${1:-}" != "--force" ] && [ -f dist/index.html ] \
   && [ -z "$(find src index.html package.json package-lock.json vite.config.ts -newer dist/index.html -print -quit 2>/dev/null)" ]; then
  echo "Web app is up to date (web/dist)."
  exit 0
fi
if [ ! -d node_modules ] || [ package-lock.json -nt node_modules ]; then
  echo "Installing the web app's packages (npm ci) …"
  npm ci --no-audit --no-fund --loglevel=error
fi
echo "Building the web app (npm run build) …"
npm run build --silent
