#!/usr/bin/env bash
# Remove AutoDeploy and the applications it runs.
#
#   sudo ./scripts/uninstall.sh                 # volumes, platform.env and backups stay
#   sudo ./scripts/uninstall.sh --delete-data   # also deletes every volume. Backups and platform.env stay
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
. "$here/lib.sh"
[[ -r $ENV_FILE ]] || die "cannot read $ENV_FILE"
delete=0 volumes=()
case ${1:-} in --delete-data) delete=1 volumes=(--volumes) ;; "") ;; *) die "usage: $0 [--delete-data]" ;; esac
confirm "This stops and removes all applications and the platform." UNINSTALL
((!delete)) || confirm "All databases and volumes will be deleted. This cannot be undone." DELETE-DATA

applications=$(docker ps -aq --filter label=autodeploy.app_id)
[[ -z $applications ]] || docker rm -f $applications >/dev/null
# Also when it is turned off by now: it may have run before. Another stack is not ours to remove.
AUTODEPLOY_ENV=$ENV_FILE "$here/observability.sh" down "${volumes[@]}" || true
docker rm -f buildx_buildkit_ad-builder0 >/dev/null 2>&1 || true
# Profiles have to be named to be removed.
compose --profile services down --remove-orphans "${volumes[@]}"
# Only networks and images that carry our labels and names.
docker network ls -q --filter label=autodeploy.managed | xargs -r docker network rm >/dev/null
docker images -q 'autodeploy-app/*' | sort -u | xargs -r docker rmi -f >/dev/null
if ((delete)); then
  docker volume rm buildx_buildkit_ad-builder0_state >/dev/null 2>&1 || true
  docker volume ls -q --filter name=^ad-vol- | xargs -r docker volume rm >/dev/null
fi
say "Removed. Left in place: $(value AUTODEPLOY_HOME) (settings, encryption key, backups)$( ((delete)) || echo ' and all volumes')"
