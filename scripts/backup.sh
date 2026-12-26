#!/usr/bin/env bash
# Make a backup now. It is written to <home>/backups/<time>. Copy it off this server: it contains
# the encryption key, so store it like a password.
set -euo pipefail
. "$(dirname "$0")/lib.sh"
[[ -r $ENV_FILE ]] || die "cannot read $ENV_FILE"
name=$(docker exec ad-worker python -m autodeploy.operations.cli backup | tail -n 1)
say "Backup: $(value AUTODEPLOY_HOME)/backups/$name"
