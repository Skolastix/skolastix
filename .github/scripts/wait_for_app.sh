#!/usr/bin/env bash
# Waits until Skolastix answers (backend API through the Vite dev server, as the end-to-end tests
# and the screenshot scripts use it), after ./start_services.sh start, which launches the servers
# without waiting for them. Used by .github/workflows/release.yml.
#   .github/scripts/wait_for_app.sh [timeout in seconds, default 180]
set -euo pipefail
timeout="${1:-180}"
url="http://localhost:${SKOLASTIX_FRONTEND_PORT:-3000}/api/auth/login/local"
for ((elapsed = 0; elapsed < timeout; elapsed += 3)); do
  # An empty login is refused (4xx) once the API is up; 000 or 5xx while it is still starting.
  code="$(curl -s -o /dev/null -w '%{http_code}' -X POST -H 'Content-Type: application/json' --data '{}' "$url" || true)"
  if [[ "$code" =~ ^4[0-9][0-9]$ ]]; then
    echo "Skolastix répond ($code après ${elapsed} s)."
    exit 0
  fi
  sleep 3
done
echo "::error::Skolastix ne répond toujours pas après ${timeout} s (dernier code : $code)." >&2
tail -n 50 logs/*.log >&2 || true
exit 1
