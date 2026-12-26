#!/usr/bin/env bash
# Check the stack's configuration with the same images that run it. Starts nothing.
set -euo pipefail
cd "$(dirname "$0")"
export GRAFANA_ADMIN_PASSWORD=x
config=$(COMPOSE_PROFILES='*' docker compose config --format json)
image() { python3 -c 'import json, sys; print(json.load(sys.stdin)["services"][sys.argv[1]]["image"])' "$1" <<< "$config"; }
run() { # <service, also the name of its directory> <argument...>; ENTRYPOINT replaces the image's
  local service=$1
  shift
  docker run --rm --network none -v "$PWD/$service:/etc/$service:ro" ${ENTRYPOINT:+--entrypoint "$ENTRYPOINT"} \
    "$(image "$service")" "$@"
}

python3 -B telegram-bot/test_bot.py
find grafana -name '*.json' -print0 | xargs -0 -n1 python3 -m json.tool > /dev/null
run loki -config.file=/etc/loki/loki.yaml -verify-config
run tempo -config.file=/etc/tempo/tempo.yaml -config.verify=true
ENTRYPOINT=promtool run prometheus check config /etc/prometheus/prometheus.yml
run alloy fmt --test /etc/alloy/config.alloy
run alloy validate /etc/alloy/config.alloy
echo "observability OK"
