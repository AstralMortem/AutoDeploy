#!/usr/bin/env bash
# Upgrade AutoDeploy: back up, fetch the newest version, migrate and restart. Applications keep running.
#
#   sudo ./scripts/upgrade.sh
#   sudo AUTODEPLOY_REF=<branch or tag> ./scripts/upgrade.sh
#
# A checkout of a release goes to the newest release, one of a branch to the end of that branch.
# A checkout with local changes is not touched. To go back: check out the old version, run install.sh,
# then restore.sh with the backup made here.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
. "$here/lib.sh"
[[ $# -eq 0 ]] || die "unknown argument $1. See --help"
[[ $EUID -eq 0 ]] || die "run as root: sudo $0"
need_settings
SOURCE=$(value AUTODEPLOY_SOURCE)
[[ ! -d $SOURCE/.git || -z $(git -C "$SOURCE" status --porcelain) ]] ||
  die "$SOURCE has local changes. See them with: git -C $SOURCE status"

fetch() {
  git -C "$SOURCE" fetch -q --tags origin
  local ref=${AUTODEPLOY_REF:-}
  if [[ -z $ref ]] && ! git -C "$SOURCE" symbolic-ref -q HEAD >/dev/null &&
    git -C "$SOURCE" describe --tags --exact-match --match 'v*' >/dev/null 2>&1; then
    ref=$(git -C "$SOURCE" tag | newest_release)
  fi
  if [[ $ref ]]; then git -C "$SOURCE" checkout -q "$ref"; fi
  if git -C "$SOURCE" symbolic-ref -q HEAD >/dev/null; then git -C "$SOURCE" merge -q --ff-only; fi
}

"$here/backup.sh"
title "Upgrade"
if [[ -d $SOURCE/.git ]]; then
  previous=$(git -C "$SOURCE" rev-parse HEAD)
  step "Fetching the newest version" fetch
  changes=$(git -C "$SOURCE" rev-list --count --no-merges "$previous..HEAD")
  if [[ $previous == "$(git -C "$SOURCE" rev-parse HEAD)" ]]; then
    note "This is already the newest version"
  else
    note "${previous:0:7} -> $(git -C "$SOURCE" rev-parse --short=7 HEAD), $changes changes:"
    git -C "$SOURCE" log --no-merges -n 10 --format='    %s' "$previous..HEAD"
  fi
fi
rm -f "$LOG" # exec skips the clean-up on exit
exec "$SOURCE/scripts/install.sh"
