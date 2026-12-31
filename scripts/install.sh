#!/usr/bin/env bash
# Install AutoDeploy on Ubuntu or Debian. Safe to run again: existing settings and data are kept.
#
#   sudo ./scripts/install.sh          asks what to install, then shows a link to the panel
#   sudo ./scripts/install.sh --yes    asks nothing and takes the defaults
#   curl -fsSL https://raw.githubusercontent.com/AstralMortem/AutoDeploy/main/scripts/install.sh | sudo bash
#
# Settings, as variables. They count on the first run; later, edit platform.env and run this again.
#   PROFILE=minimal       the panel only
#   PROFILE=standard      + shared PostgreSQL, Redis and RabbitMQ; monitoring from 4 GB of memory (default)
#   PROFILE=full          + monitoring, whatever the memory
#   For MySQL and MongoDB add their names to COMPOSE_PROFILES in platform.env, and run this again.
#   OBSERVABILITY=true    monitoring on or off: dashboards, metrics, traces, log history, alert rules
#   HTTP_PORT=80  HTTPS_PORT=443  AUTODEPLOY_HOME=/opt/autodeploy
#   AUTODEPLOY_REF=<branch or tag>    only with curl: instead of the newest release
set -euo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]:-/nonexistent}")" 2>/dev/null && pwd || true)
if [[ ! -f $here/lib.sh || ! -f $here/../docker-compose.yml ]]; then
  # Piped from the internet: get the source, and continue with the script in it.
  [[ $EUID -eq 0 ]] || { echo "error: run as root (sudo)" >&2; exit 1; }
  source_dir=${AUTODEPLOY_HOME:-/opt/autodeploy}/source
  if [[ ! -d $source_dir/.git ]]; then
    repo=${AUTODEPLOY_REPO:-https://github.com/AstralMortem/AutoDeploy.git}
    command -v git >/dev/null || { apt-get update -q && apt-get install -yq git ca-certificates; }
    # As newest_release in lib.sh, which is not here yet.
    ref=${AUTODEPLOY_REF:-$(git ls-remote --tags --refs "$repo" | sed 's|.*/||' | grep -xE 'v[0-9]+(\.[0-9]+)*' | sort -rV | head -n 1)} || true
    echo "Downloading AutoDeploy ${ref:=main}"
    git clone -q -c advice.detachedHead=false --branch "$ref" "$repo" "$source_dir"
  fi
  exec bash "$source_dir/scripts/install.sh" "$@"
fi
. "$here/lib.sh"
[[ $# -eq 0 ]] || die "unknown argument $1. See --help"
SOURCE=$(dirname "$here")
if [[ -f $ENV_FILE ]]; then new=0; else new=1; fi
export DEBIAN_FRONTEND=noninteractive

random() { od -An -N"$1" -tx1 /dev/urandom | tr -d ' \n'; }
memory_mb() { awk '/MemTotal/ {print int($2 / 1024)}' /proc/meminfo; }
gb() { awk -v mb="$1" 'BEGIN {printf "%.1f GB", mb / 1024}'; }

check_system() {
  [[ $EUID -eq 0 ]] || die "run as root: sudo $0"
  # shellcheck source=/dev/null
  . /etc/os-release
  case " $ID ${ID_LIKE:-} " in
    *" ubuntu "* | *" debian "*) ;;
    *) command -v docker >/dev/null || die "unsupported system $ID: install Docker yourself, then run this again"
       warn "$ID is not tested; Ubuntu and Debian are" ;;
  esac
  case $(uname -m) in x86_64 | aarch64) ;; *) die "unsupported CPU $(uname -m)" ;; esac
  local memory disk
  memory=$(memory_mb)
  disk=$(df -Pm / | awk 'NR == 2 {print $4}')
  ((memory >= 900)) || die "needs 1 GB of memory, found $memory MB"
  if ((disk < 10000)); then
    ((!new)) || die "needs 10 GB of free disk, found $(gb "$disk")"
    warn "only $(gb "$disk") of disk is free; builds may fail"
  fi
  ok "${PRETTY_NAME:-$ID}, $(gb "$memory") of memory, $(gb "$disk") of free disk"
}

install_docker() {
  command -v curl >/dev/null || { apt-get update -q && apt-get install -yq curl ca-certificates; }
  # A fresh engine has room for about 30 networks; every environment needs one.
  if [[ ! -e /etc/docker/daemon.json ]]; then
    mkdir -p /etc/docker
    echo '{"default-address-pools": [{"base": "10.201.0.0/16", "size": 24}]}' > /etc/docker/daemon.json
  fi
  curl -fsSL https://get.docker.com | sh
}

check_docker() {
  command -v docker >/dev/null || step "Installing Docker" install_docker
  docker info >/dev/null 2>&1 || die "Docker is installed but does not answer. Start it: systemctl start docker"
  docker compose version >/dev/null 2>&1 || die "the Docker Compose plugin is missing: apt-get install docker-compose-plugin"
  docker buildx version >/dev/null 2>&1 || die "the Docker Buildx plugin is missing: apt-get install docker-buildx-plugin"
  ok "Docker $(docker version --format '{{.Server.Version}}')"
  if ((new)) && docker volume inspect autodeploy_platform-db >/dev/null 2>&1; then
    die "found data of an earlier installation but no $ENV_FILE. Restore that file: a new one could not decrypt the data"
  fi
}

# Before anything is written, so that the next run can use another port.
check_ports() {
  docker container inspect ad-traefik >/dev/null 2>&1 && return
  local name port user
  for name in HTTP_PORT HTTPS_PORT; do
    if ((new)); then port=${!name:-}; else port=$(value "$name"); fi
    [[ $port ]] || { [[ $name == HTTP_PORT ]] && port=80 || port=443; }
    user=$(ss -ltnpH "sport = :$port")
    [[ -z $user ]] && continue
    user=$(sed -n 's/.*users:(("\([^"]*\)".*/\1/p;q' <<< "$user")
    die "port $port is used by ${user:-another program}. Stop it, or choose another port: $( ((new)) && echo "sudo $name=8080 $0" || echo "$name in $ENV_FILE")"
  done
  ok "Ports are free"
}

# Monitoring takes about 1.1 GB, so small servers do without it. So do servers that were installed
# without it: an upgrade must not use up their memory.
default_observability() {
  if [[ $PROFILE == full ]] || { ((new)) && [[ $PROFILE == standard ]] && (($(memory_mb) >= 3500)); }; then
    echo true
  else
    echo false
  fi
}

choose() {
  local asked=${PROFILE:-}
  PROFILE=${PROFILE:-standard}
  case $PROFILE in minimal | standard | full) ;; *) die "PROFILE is minimal, standard or full" ;; esac
  case ${OBSERVABILITY:-true} in true | false) ;; *) die "OBSERVABILITY is true or false" ;; esac
  if ((new)) && [[ -z $asked ]] && can_ask; then
    printf '\n%s\n' "${BOLD}What should run on this server?$RESET ${DIM}Enter takes the suggestion; both can be added later.$RESET"
    ask "Shared PostgreSQL, Redis and RabbitMQ for your applications (0.2 GB of memory)?" y || PROFILE=minimal
    if [[ -z ${OBSERVABILITY:-} ]]; then
      local suggestion=n
      (($(memory_mb) < 3500)) || suggestion=y
      if ask "Monitoring: dashboards, metrics, traces, log history (1.1 GB; this server has $(gb "$(memory_mb)"))?" $suggestion; then
        OBSERVABILITY=true
      else
        OBSERVABILITY=false
      fi
    fi
    echo
  fi
  OBSERVABILITY=${OBSERVABILITY:-$(default_observability)}
}

# Add a setting only when it is missing, so an upgrade can introduce new ones and never changes old ones.
setting() { grep -q "^$1=" "$ENV_FILE" || printf '%s=%s\n' "$1" "$2" >> "$ENV_FILE"; }

write_settings() {
  mkdir -p "$HOME_DIR"
  chmod 700 "$HOME_DIR"
  ((!new)) || (umask 077 && echo "# Holds the encryption key. Keep a copy outside this server." > "$ENV_FILE")
  setting AUTODEPLOY_HOME "$HOME_DIR"
  setting AUTODEPLOY_SOURCE "$SOURCE"
  setting HTTP_PORT "${HTTP_PORT:-80}"
  setting HTTPS_PORT "${HTTPS_PORT:-443}"
  setting PLATFORM_DB_PASSWORD "$(random 24)"
  setting SECRET_KEY "$(head -c 32 /dev/urandom | base64 | tr '+/' '-_')"
  setting POSTGRES_PASSWORD "$(random 24)"
  setting REDIS_PASSWORD "$(random 24)"
  setting RABBITMQ_PASSWORD "$(random 24)"
  setting MYSQL_PASSWORD "$(random 24)"
  setting MONGODB_PASSWORD "$(random 24)"
  setting COMPOSE_PROFILES "$([[ $PROFILE == minimal ]] || echo services)"
  setting SETUP_TOKEN "$(random 16)"
  setting OBSERVABILITY "$OBSERVABILITY"
  if ((new)); then ok "Settings and new secrets in $ENV_FILE"; else ok "Settings kept from $ENV_FILE"; fi
}

pull_images() { # <registry folder> <tag>
  local part
  for part in api worker; do
    docker pull "$1/$part:$2"
    docker tag "$1/$part:$2" "autodeploy/$part:local"
    docker image rm "$1/$part:$2" # only this name, or every release would stay on the disk
  done
}

start() {
  local images version
  FAILURE_HINT="Fix the problem above and run this again: finished steps are quick the second time.
Logs of a part: docker logs ad-api (also ad-worker, ad-traefik, ad-platform-db)"
  read -r images version <<< "$(release_images "$SOURCE")"
  if [[ $images ]] && docker manifest inspect "$images/worker:$version" >/dev/null 2>&1; then
    step "Downloading AutoDeploy $version" pull_images "$images" "$version"
  else
    ((!new)) || note "The first build takes some minutes"
    step "Building AutoDeploy" compose build
  fi
  step "Starting AutoDeploy" compose up -d --wait --wait-timeout 180 --remove-orphans
  # shellcheck disable=SC2034 # read in lib.sh
  FAILURE_HINT=
  if [[ $(value OBSERVABILITY) == true ]]; then
    AUTODEPLOY_ENV=$ENV_FILE "$SOURCE/scripts/observability.sh" up ||
      warn "Monitoring did not start. The platform works without it; try again with: sudo $SOURCE/scripts/observability.sh up"
  fi
}

finish() {
  local ip port users
  users=$(docker exec ad-platform-db psql -qAtU autodeploy -c 'SELECT count(*) FROM users' 2>/dev/null || echo 0)
  printf '\n%s\n\n' "$GREEN${BOLD}AutoDeploy is running$RESET"
  if ((users)); then
    echo "  Your panel and its accounts are as they were."
  else
    ip=$(ip -4 route get 1.1.1.1 2>/dev/null | sed -n 's/.* src \([0-9.]*\).*/\1/p') || true
    port=$(value HTTP_PORT)
    [[ $port == 80 ]] && port="" || port=":$port"
    echo "  1. Create the administrator:"
    echo "     $BOLD${BLUE}http://${ip:-<server-ip>}$port/setup?token=$(value SETUP_TOKEN)$RESET"
    echo "     ${DIM}If it does not open, use the server's public address in place of ${ip:-<server-ip>}.$RESET"
    echo "  2. In Settings > Platform, enter your domain and the server's public IP."
    echo "  3. Copy $BOLD$ENV_FILE$RESET to another place."
    echo "     It has the encryption key: without it, stored secrets are lost."
  fi
  [[ $(value OBSERVABILITY) == true ]] ||
    printf '\n  %s\n' "${DIM}Monitoring is off. To add it: OBSERVABILITY=true in $ENV_FILE, then run this again.$RESET"
  echo
}

if ((new)); then title "Install"; else title "Update the installation"; fi
check_system
check_docker
check_ports
choose
write_settings
start
finish
