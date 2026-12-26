#!/usr/bin/env bash
# Generate a little traffic so the dashboards have data to show.
# Usage: ./load.sh [BASE_URL] [REQUESTS]
#   BASE_URL  default http://localhost:8000
#   REQUESTS  default 200
set -euo pipefail

BASE_URL="${1:-http://localhost:8000}"
REQUESTS="${2:-200}"

echo "sending $REQUESTS requests to $BASE_URL (mix of /, /slow, /error)"
for i in $(seq 1 "$REQUESTS"); do
  case $((RANDOM % 10)) in
    0|1) path="/error" ;;   # ~20% errors
    2|3|4) path="/slow" ;;  # ~30% slow
    *) path="/" ;;          # ~50% fast
  esac
  # -o /dev/null: discard body; -s silent; -w prints status so you see progress.
  code=$(curl -s -o /dev/null -w "%{http_code}" "${BASE_URL}${path}" || echo "000")
  printf "%4d/%d  %-7s -> %s\n" "$i" "$REQUESTS" "$path" "$code"
done
echo "done."
