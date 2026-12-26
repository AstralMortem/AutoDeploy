#!/usr/bin/env bash
# Back up, fetch the newest version, migrate and restart. Applications keep running.
#
# Settings: AUTODEPLOY_REF=<branch or tag>. A checkout with local changes is not touched.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
. "$here/lib.sh"
[[ $EUID -eq 0 ]] || die "run as root (sudo)"
[[ -r $ENV_FILE ]] || die "AutoDeploy is not installed in $HOME_DIR"

say "Backing up"
"$here/backup.sh"
SOURCE=$(value AUTODEPLOY_SOURCE)
if [[ -d $SOURCE/.git ]]; then
  previous=$(git -C "$SOURCE" rev-parse --short HEAD)
  [[ -z $(git -C "$SOURCE" status --porcelain) ]] || die "$SOURCE has local changes"
  say "Fetching the newest version"
  git -C "$SOURCE" fetch -q --tags origin
  if [[ -n ${AUTODEPLOY_REF:-} ]]; then git -C "$SOURCE" checkout -q "$AUTODEPLOY_REF"; fi
  if git -C "$SOURCE" symbolic-ref -q HEAD >/dev/null; then git -C "$SOURCE" merge -q --ff-only; fi
  say "$previous -> $(git -C "$SOURCE" rev-parse --short HEAD)"
fi
# Migrations only go forward. To go back: check out the old version, then restore the backup above.
exec "$SOURCE/scripts/install.sh"
