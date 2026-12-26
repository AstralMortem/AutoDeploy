#!/usr/bin/env bash
# Start or stop the observability stack, from a checkout of the observability repository.
#
#   sudo ./scripts/observability.sh up [service...]   # default: grafana, alloy, node-exporter + dependencies
#   sudo ./scripts/observability.sh up all            # also GlitchTip and the Telegram bot
#   sudo ./scripts/observability.sh down              # data is kept
#
# Settings: AUTODEPLOY_ENV=/opt/autodeploy/platform.env. That file names the checkout in OBSERVABILITY_SRC.
set -euo pipefail

ENV_FILE=${AUTODEPLOY_ENV:-/opt/autodeploy/platform.env}
PROJECT=autodeploy-observability
die() { printf '\033[1;31merror:\033[0m %s\n' "$*" >&2; exit 1; }
value() { sed -n "s/^$1=//p" "$ENV_FILE"; }

[[ -r $ENV_FILE ]] || die "cannot read $ENV_FILE"
REPO=$(value OBSERVABILITY_SRC)
OURS=$(value AUTODEPLOY_SOURCE)/observability/docker-compose.override.yml
[[ -f $REPO/.build/docker-compose.yml ]] || die "OBSERVABILITY_SRC in $ENV_FILE is not a checkout of the observability repository"

# Its containers have fixed names, so only one such stack fits on a server.
owner=$(docker inspect -f '{{index .Config.Labels "com.docker.compose.project"}}' obs-alloy 2>/dev/null || true)
[[ -z $owner || $owner == "$PROJECT" ]] || die "another observability stack ($owner) runs on this server. Stop it first"

compose() {
  docker compose --project-name "$PROJECT" --project-directory "$REPO" --env-file "$ENV_FILE" \
    -f "$REPO/.build/docker-compose.yml" -f "$OURS" "$@"
}

case ${1:-} in
  up)
    shift
    [[ $# -gt 0 ]] || set -- grafana alloy node-exporter
    [[ $1 != all ]] || set --
    compose up -d --wait --wait-timeout 180 "$@" ;;
  down) shift; compose down "$@" ;;
  *) die "usage: $0 up [service...|all] | down [--volumes]" ;;
esac
