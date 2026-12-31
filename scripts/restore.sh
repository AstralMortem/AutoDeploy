#!/usr/bin/env bash
# Restore a whole server from a backup directory, on this server or on a new one.
#
#   sudo ./scripts/restore.sh                      list the backups on this server
#   sudo ./scripts/restore.sh /path/to/backup      restore one; add --yes to skip the question
#
# On a new server first copy the backup there, put its platform.env into /opt/autodeploy, and run install.sh.
#
# Replaces the platform database, all application databases and volumes in the backup, and then
# deploys every application again. Redis and RabbitMQ content is not part of a backup.
set -euo pipefail
. "$(dirname "$0")/lib.sh"
need_settings
title "Restore"
if [[ $# -eq 0 ]]; then
  backups=$(find "$(value AUTODEPLOY_HOME)/backups" -mindepth 2 -maxdepth 2 -name platform.dump -printf '%h\n' 2>/dev/null | sort -r) || true
  [[ $backups ]] || die "no backups in $(value AUTODEPLOY_HOME)/backups. Give the directory of one: $0 /path/to/backup"
  echo "Backups on this server, newest first:"
  while read -r backup; do printf '  %s  %s\n' "$backup" "$DIM$(du -sh "$backup" | cut -f1)$RESET"; done <<< "$backups"
  printf '\nTo restore one: sudo %s <directory>\n' "$0"
  exit 0
fi
[[ $# -eq 1 ]] || die "give one backup directory. See --help"
[[ -f $1/platform.dump && -f $1/platform.env ]] || die "$1 is not a backup"
BACKUP=$(cd "$1" && pwd)

check_files() { cd "$BACKUP" && sha256sum --quiet -c SHA256SUMS; }
step "Checking the files of the backup" check_files
key() { sed -n 's/^SECRET_KEY=//p' "$1"; }
# The newest key comes first; keys used before are kept after it.
[[ ,$(key "$ENV_FILE"), == *",$(key "$BACKUP/platform.env"),"* ]] ||
  die "SECRET_KEY differs from the backup's, so its secrets could not be read. Use the platform.env from the backup"
[[ ! -f $BACKUP/roles.sql ]] || docker inspect ad-postgres >/dev/null 2>&1 ||
  die "the backup has databases, but the shared services are not installed. Set COMPOSE_PROFILES=services in $ENV_FILE and run install.sh"
for kind in mysql:sql.gz mongodb:archive.gz; do
  compgen -G "$BACKUP/databases/*.${kind#*:}" >/dev/null || continue
  docker inspect "ad-${kind%:*}" >/dev/null 2>&1 ||
    die "the backup has ${kind%:*} databases, but ${kind%:*} is not installed. Add ${kind%:*} to COMPOSE_PROFILES in $ENV_FILE and run install.sh"
done
confirm "This replaces the data on this server with the backup $(basename "$BACKUP")." RESTORE
FAILURE_HINT="The restore did not finish. Fix the problem above and run it again: it starts over."

stop_all() {
  compose stop api worker
  docker ps -aq --filter label=autodeploy.app_id | xargs -r docker rm -f
  compose up -d --wait platform-db
}
restore_platform() {
  docker exec ad-platform-db psql -qU autodeploy postgres -v ON_ERROR_STOP=1 \
    -c 'DROP DATABASE IF EXISTS autodeploy WITH (FORCE)' -c 'CREATE DATABASE autodeploy'
  docker exec -i ad-platform-db pg_restore -U autodeploy --no-owner --exit-on-error -d autodeploy < "$BACKUP/platform.dump"
}
restore_roles() {
  # Existing users give an error here, which is fine: their passwords are still set.
  docker exec -i ad-postgres psql -qU postgres < "$BACKUP/roles.sql" 2>&1 | grep -v 'already exists' || true
}
restore_database() { # <dump>
  docker exec ad-postgres psql -qU postgres -c "DROP DATABASE IF EXISTS $(basename "$1" .dump) WITH (FORCE)"
  docker exec -i ad-postgres pg_restore -U postgres --exit-on-error --create -d postgres < "$1"
}
restore_mysql() { # <dump>. The users are created again at the end, from the platform's own list.
  local name
  name=$(basename "$1" .sql.gz)
  docker exec -i ad-mysql bash -eo pipefail -c "export MYSQL_PWD=\$MYSQL_ROOT_PASSWORD
    mysql -uroot -e 'DROP DATABASE IF EXISTS $name; CREATE DATABASE $name'; gzip -dc | mysql --binary-mode -uroot $name" < "$1"
}
restore_mongodb() { # <dump>
  docker exec -i ad-mongodb bash -eo pipefail -c "gzip -dc | mongorestore --quiet --archive --drop --stopOnError \
    --config <(printf 'password: \"%s\"' \"\$MONGO_INITDB_ROOT_PASSWORD\") -u root --authenticationDatabase admin \
    --nsInclude '$(basename "$1" .archive.gz).*'" < "$1"
}
restore_volume() { # <archive>
  docker run --rm -i --network none --volume "$(basename "$1" .tar.gz):/data" --entrypoint sh postgres:18-alpine \
    -c 'find /data -mindepth 1 -delete && tar xzf - -C /data' < "$1"
}
start_all() {
  compose run --rm migrate
  compose run --rm worker python -m autodeploy.operations.cli after-restore
  compose up -d --wait
}

step "Stopping the platform and the applications" stop_all
step "Restoring the platform database" restore_platform
if [[ -f $BACKUP/roles.sql ]]; then
  step "Restoring database users" restore_roles
  for dump in "$BACKUP"/databases/*.dump; do
    [[ ! -e $dump ]] || step "Restoring database $(basename "$dump" .dump)" restore_database "$dump"
  done
fi
for dump in "$BACKUP"/databases/*.sql.gz; do
  [[ ! -e $dump ]] || step "Restoring database $(basename "$dump" .sql.gz)" restore_mysql "$dump"
done
for dump in "$BACKUP"/databases/*.archive.gz; do
  [[ ! -e $dump ]] || step "Restoring database $(basename "$dump" .archive.gz)" restore_mongodb "$dump"
done
for archive in "$BACKUP"/volumes/*.tar.gz; do
  [[ ! -e $archive ]] || step "Restoring volume $(basename "$archive" .tar.gz)" restore_volume "$archive"
done
step "Starting the platform" start_all
# shellcheck disable=SC2034 # read in lib.sh
FAILURE_HINT=
echo
ok "Restored. The applications are being deployed again: follow them in the panel"
