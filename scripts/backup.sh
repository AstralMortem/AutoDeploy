#!/usr/bin/env bash
# Make a backup now: databases, volumes and settings. It is written to <home>/backups/<time>.
#
#   sudo ./scripts/backup.sh
#
# It contains the encryption key, so store it like a password. With a bucket in Settings > Backups it is copied there.
set -euo pipefail
. "$(dirname "$0")/lib.sh"
[[ $# -eq 0 ]] || die "unknown argument $1. See --help"
need_settings
title "Back up"
[[ $(docker inspect -f '{{.State.Running}}' ad-worker 2>/dev/null) == true ]] || die "the worker is not running, and it makes the backups. Look at: docker logs ad-worker"
step "Backing up databases, volumes and settings" docker exec ad-worker python -m autodeploy.operations.cli backup
backup=$(value AUTODEPLOY_HOME)/backups/$(grep -E '^[0-9]{8}-[0-9]{6}' "$LOG" | tail -n 1)
size=$(du -sh "$backup" 2>/dev/null | cut -f1) || true
note "$BOLD$backup$RESET${size:+ ($size)}"
note "It contains the encryption key: store it like a password, also off this server (Settings > Backups)"
