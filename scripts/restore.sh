#!/usr/bin/env bash
# Restore a whole server from a backup directory, on this server or on a new one:
#
#   1. On a new server, copy the backup there and put its platform.env into /opt/autodeploy.
#   2. sudo ./scripts/install.sh
#   3. sudo ./scripts/restore.sh /path/to/backup
#
# Replaces the platform database, all application databases and volumes in the backup, and then
# deploys every application again. Redis and RabbitMQ content is not part of a backup.
set -euo pipefail
. "$(dirname "$0")/lib.sh"
BACKUP=$(cd "${1:?usage: $0 <backup directory>}" && pwd)
[[ -r $ENV_FILE ]] || die "run install.sh first"
[[ -f $BACKUP/platform.dump && -f $BACKUP/platform.env ]] || die "$BACKUP is not a backup"

say "Checking the files"
(cd "$BACKUP" && sha256sum --quiet -c SHA256SUMS) || die "the backup is damaged"
key() { sed -n 's/^SECRET_KEY=//p' "$1"; }
# The newest key comes first; keys used before are kept after it.
[[ ,$(key "$ENV_FILE"), == *",$(key "$BACKUP/platform.env"),"* ]] ||
  die "SECRET_KEY differs from the backup's, so its secrets could not be read. Use the platform.env from the backup"
trap 'printf "The restore did not finish. Fix the problem above and run it again: it starts over.\n" >&2' ERR
confirm "This replaces the data on this server with the backup $(basename "$BACKUP")." RESTORE

say "Stopping the platform and the applications"
compose stop api worker
docker ps -aq --filter label=autodeploy.app_id | xargs -r docker rm -f >/dev/null
compose up -d --wait platform-db

say "Restoring the platform database"
docker exec ad-platform-db psql -qU autodeploy postgres -v ON_ERROR_STOP=1 \
  -c 'DROP DATABASE IF EXISTS autodeploy WITH (FORCE)' -c 'CREATE DATABASE autodeploy'
docker exec -i ad-platform-db pg_restore -U autodeploy --no-owner --exit-on-error -d autodeploy < "$BACKUP/platform.dump"

if [[ -f $BACKUP/roles.sql ]]; then
  docker inspect ad-postgres >/dev/null 2>&1 || die "the backup has databases, but the shared services are not installed (COMPOSE_PROFILES=services)"
  say "Restoring application databases"
  # Existing users give an error here, which is fine: their passwords are still set.
  docker exec -i ad-postgres psql -qU postgres < "$BACKUP/roles.sql" 2>&1 | grep -v 'already exists' || true
  for dump in "$BACKUP"/databases/*.dump; do
    name=$(basename "$dump" .dump)
    docker exec ad-postgres psql -qU postgres -c "DROP DATABASE IF EXISTS $name WITH (FORCE)" 2>/dev/null
    docker exec -i ad-postgres pg_restore -U postgres --exit-on-error --create -d postgres < "$dump"
  done
fi

for archive in "$BACKUP"/volumes/*.tar.gz; do
  [[ -e $archive ]] || continue
  volume=$(basename "$archive" .tar.gz)
  say "Restoring $volume"
  docker run --rm -i --network none --volume "$volume:/data" --entrypoint sh postgres:18-alpine \
    -c 'find /data -mindepth 1 -delete && tar xzf - -C /data' < "$archive"
done

say "Starting the platform; applications are deployed again"
compose run --rm migrate
compose run --rm worker python -m autodeploy.operations.cli after-restore
compose up -d --wait
say "Done. Follow the deployments in the panel"
