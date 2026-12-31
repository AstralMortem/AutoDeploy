#!/usr/bin/env bash
# Remove AutoDeploy and the applications it runs.
#
#   sudo ./scripts/uninstall.sh                  volumes, platform.env and backups stay
#   sudo ./scripts/uninstall.sh --delete-data    also deletes every volume; platform.env and backups stay
#
# Add --yes to skip the questions.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
. "$here/lib.sh"
delete=0 volumes=()
case ${1:-} in --delete-data) delete=1 volumes=(--volumes) ;; "") ;; *) die "unknown argument $1. See --help" ;; esac
need_settings
title "Uninstall"
applications=$(docker ps -aq --filter label=autodeploy.app_id)
confirm "This stops and removes the platform and all applications ($(wc -w <<< "$applications") containers)." UNINSTALL
((!delete)) || confirm "All databases and volumes will be deleted. This cannot be undone." DELETE-DATA
FAILURE_HINT="Not everything was removed. Fix the problem above and run this again."

remove_managed() {
  docker rm -f buildx_buildkit_ad-builder0 || true
  # Only networks and images that carry our labels and names.
  docker network ls -q --filter label=autodeploy.managed | xargs -r docker network rm
  docker images -q 'autodeploy-app/*' | sort -u | xargs -r docker rmi -f
}
delete_volumes() {
  docker volume rm buildx_buildkit_ad-builder0_state || true
  docker volume ls -q --filter name=^ad-vol- | xargs -r docker volume rm
  # Data of parts that are no longer in the compose file.
  docker volume ls -q --filter label=com.docker.compose.project=autodeploy-observability | xargs -r docker volume rm
}

[[ -z $applications ]] || step "Removing applications" docker rm -f $applications
# Also when it is turned off by now: it may have run before. Another stack is not ours to remove.
AUTODEPLOY_ENV=$ENV_FILE "$here/observability.sh" down "${volumes[@]}" || true
# Profiles have to be named to be removed.
step "Removing the platform" compose --profile services --profile mysql --profile mongodb down --remove-orphans "${volumes[@]}"
step "Removing networks and images of applications" remove_managed
((!delete)) || step "Deleting volumes" delete_volumes
# shellcheck disable=SC2034 # read in lib.sh
FAILURE_HINT=
echo
ok "Removed. Left in place: $(value AUTODEPLOY_HOME) (settings, encryption key, backups)$( ((delete)) || echo ' and all volumes')"
