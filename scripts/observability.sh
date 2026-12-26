#!/usr/bin/env bash
# Start or stop the observability stack (observability/docker-compose.yml).
#
#   sudo ./scripts/observability.sh up [service...]   # default: everything that platform.env turns on
#   sudo ./scripts/observability.sh down              # data is kept; --volumes deletes it
#
# Settings: docs/observability.md. Edit platform.env and run "up" again to apply them.
set -euo pipefail
. "$(dirname "$0")/lib.sh"
[[ -r $ENV_FILE ]] || die "cannot read $ENV_FILE"
STACK=$(value AUTODEPLOY_SOURCE)/observability
PROJECT=autodeploy-observability

# Its containers have fixed names, so only one such stack fits on a server.
owner=$(docker inspect -f '{{index .Config.Labels "com.docker.compose.project"}}' obs-alloy 2>/dev/null || true)
[[ -z $owner || $owner == "$PROJECT" ]] || die "another observability stack ($owner) runs on this server. Stop it first"

stack() { docker compose --project-directory "$STACK" --env-file "$ENV_FILE" "$@"; }

case ${1:-} in
  up)
    shift
    # The containers read these files only when they start. Grafana reloads dashboards by itself.
    CONFIG_HASH=$(cd "$STACK" && find . -type f -not -path './examples/*' -not -path './grafana/dashboards/*' -print0 |
      sort -z | xargs -0 sha256sum | sha256sum | cut -c1-12)
    COMPOSE_PROFILES=$(value COMPOSE_PROFILES)
    [[ ! $(value TELEGRAM_BOT_TOKEN) =~ ^[0-9]+: ]] || COMPOSE_PROFILES+=,telegram
    if [[ $(value GRAFANA) == false ]]; then
      COMPOSE_PROFILES='*' stack rm --stop --force grafana  # its data stays
    else
      COMPOSE_PROFILES+=,grafana
    fi
    export CONFIG_HASH COMPOSE_PROFILES
    stack up -d --wait --wait-timeout 180 "$@" ;;
  down) shift; COMPOSE_PROFILES='*' stack down "$@" ;;
  *) die "usage: $0 up [service...] | down [--volumes]" ;;
esac
