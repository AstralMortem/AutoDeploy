#!/usr/bin/env bash
# Start or stop monitoring: the observability stack in observability/docker-compose.yml.
#
#   sudo ./scripts/observability.sh up [service...]    start it, or apply changed settings
#   sudo ./scripts/observability.sh down               stop it; its data is kept
#   sudo ./scripts/observability.sh down --volumes     stop it and delete its data
#
# Settings are in platform.env and explained in docs/observability.md.
set -euo pipefail
. "$(dirname "$0")/lib.sh"
case ${1:-} in up | down) action=$1; shift ;; *) usage; exit 2 ;; esac
need_settings
STACK=$(value AUTODEPLOY_SOURCE)/observability
PROJECT=autodeploy-observability

# Its containers have fixed names, so only one such stack fits on a server.
owner=$(docker inspect -f '{{index .Config.Labels "com.docker.compose.project"}}' obs-alloy 2>/dev/null || true)
[[ -z $owner || $owner == "$PROJECT" ]] || die "another observability stack ($owner) runs on this server. Stop it first"

stack() { docker compose --project-directory "$STACK" --env-file "$ENV_FILE" "$@"; }

if [[ $action == up ]]; then
  # The containers read these files only when they start.
  CONFIG_HASH=$(cd "$STACK" && find . -type f -not -path './examples/*' -print0 | sort -z | xargs -0 sha256sum | sha256sum | cut -c1-12)
  COMPOSE_PROFILES=
  [[ ! $(value TELEGRAM_BOT_TOKEN) =~ ^[0-9]+: ]] || COMPOSE_PROFILES=telegram
  export CONFIG_HASH COMPOSE_PROFILES
  step "Starting monitoring" stack up -d --wait --wait-timeout 180 --remove-orphans "$@"
  # The orphans are what earlier versions ran. Their data stays until somebody deletes it.
  old=$(docker volume ls -q --filter "name=^${PROJECT}_(grafana-data|glitchtip-)" | tr '\n' ' ')
  [[ -z $old ]] || note "Grafana and GlitchTip are no longer part of AutoDeploy. Their data is kept; to delete it: docker volume rm $old"
else
  export COMPOSE_PROFILES='*'
  step "Stopping monitoring" stack down --remove-orphans "$@"
fi
docker network rm "${PROJECT}_glitchtip" >/dev/null 2>&1 || true
