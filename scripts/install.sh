#!/usr/bin/env bash
# Install AutoDeploy on Ubuntu or Debian. Safe to run again: existing settings and data are kept.
#
#   curl -fsSL https://your-domain.com/install.sh | sudo bash
#   sudo ./scripts/install.sh                  # from a checkout
#
# Settings (environment): AUTODEPLOY_HOME=/opt/autodeploy, AUTODEPLOY_REPO=<git url>,
#   PROFILE=minimal|standard|full, OBSERVABILITY_SRC=<checkout of the observability repository>,
#   GRAFANA_DOMAIN=<hostname>, AUTODEPLOY_REF=main, HTTP_PORT=80, HTTPS_PORT=443
set -euo pipefail

HOME_DIR=${AUTODEPLOY_HOME:-/opt/autodeploy}
ENV_FILE=$HOME_DIR/platform.env

say() { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33mwarning:\033[0m %s\n' "$*" >&2; }
die() { printf '\033[1;31merror:\033[0m %s\n' "$*" >&2; exit 1; }
random() { od -An -N"$1" -tx1 /dev/urandom | tr -d ' \n'; }

check_system() {
  [[ $EUID -eq 0 ]] || die "run as root (sudo)"
  # shellcheck source=/dev/null
  . /etc/os-release
  case " $ID ${ID_LIKE:-} " in
    *" ubuntu "* | *" debian "*) ;;
    *) command -v docker >/dev/null || die "unsupported system $ID: install Docker yourself, then run this again"
       warn "$ID is not tested; Ubuntu and Debian are" ;;
  esac
  case $(uname -m) in x86_64 | aarch64) ;; *) die "unsupported CPU $(uname -m)" ;; esac
  local memory disk
  memory=$(awk '/MemTotal/ {print int($2 / 1024)}' /proc/meminfo)
  disk=$(df -Pm / | awk 'NR == 2 {print $4}')
  ((memory >= 900)) || die "needs 1 GB of memory, found ${memory} MB"
  ((disk >= 10000)) || die "needs 10 GB of free disk, found $((disk / 1024)) GB"
}

install_docker() {
  if ! command -v docker >/dev/null; then
    say "Installing Docker Engine"
    command -v curl >/dev/null || { apt-get update -q && apt-get install -yq curl ca-certificates; }
    # A fresh engine has room for about 30 networks; every environment needs one.
    if [[ ! -e /etc/docker/daemon.json ]]; then
      mkdir -p /etc/docker
      echo '{"default-address-pools": [{"base": "10.201.0.0/16", "size": 24}]}' > /etc/docker/daemon.json
    fi
    curl -fsSL https://get.docker.com | sh
  fi
  docker info >/dev/null 2>&1 || die "Docker is installed but not running"
  docker compose version >/dev/null 2>&1 || die "the Docker Compose plugin is missing"
  docker buildx version >/dev/null 2>&1 || die "the Docker Buildx plugin is missing"
}

fetch_source() {
  local here
  here=$(cd "$(dirname "${BASH_SOURCE[0]:-/nonexistent}")/.." 2>/dev/null && pwd || true)
  if [[ -f $here/docker-compose.yml && -f $here/scripts/install.sh ]]; then
    SOURCE=$here
    return
  fi
  SOURCE=$HOME_DIR/source
  [[ -d $SOURCE/.git ]] && return
  [[ -n ${AUTODEPLOY_REPO:-} ]] || die "set AUTODEPLOY_REPO to the git URL of AutoDeploy"
  command -v git >/dev/null || { apt-get update -q && apt-get install -yq git; }
  say "Downloading AutoDeploy"
  git clone -q --branch "${AUTODEPLOY_REF:-main}" "$AUTODEPLOY_REPO" "$SOURCE"
}

# Add a setting only when it is missing, so an upgrade can introduce new ones and never changes old ones.
setting() { grep -q "^$1=" "$ENV_FILE" || printf '%s=%s\n' "$1" "$2" >> "$ENV_FILE"; }

write_settings() {
  mkdir -p "$HOME_DIR"
  chmod 700 "$HOME_DIR"
  if [[ ! -f $ENV_FILE ]]; then
    if docker volume inspect autodeploy_platform-db >/dev/null 2>&1; then
      die "found data of an earlier installation but no $ENV_FILE. Restore that file: a new one could not decrypt the data"
    fi
    say "Generating secrets in $ENV_FILE"
    (umask 077 && echo "# Holds the encryption key. Keep a copy outside this server." > "$ENV_FILE")
  fi
  setting AUTODEPLOY_HOME "$HOME_DIR"
  setting AUTODEPLOY_SOURCE "$SOURCE"
  setting HTTP_PORT "${HTTP_PORT:-80}"
  setting HTTPS_PORT "${HTTPS_PORT:-443}"
  setting PLATFORM_DB_PASSWORD "$(random 24)"
  setting SECRET_KEY "$(head -c 32 /dev/urandom | base64 | tr '+/' '-_')"
  setting POSTGRES_PASSWORD "$(random 24)"
  setting REDIS_PASSWORD "$(random 24)"
  setting RABBITMQ_PASSWORD "$(random 24)"
  # minimal: the platform only. standard: also shared Postgres, Redis and RabbitMQ.
  setting COMPOSE_PROFILES "$([[ ${PROFILE:-standard} == minimal ]] || echo services)"
  setting SETUP_TOKEN "$(random 16)"
  [[ ${PROFILE:-standard} != minimal && -n ${OBSERVABILITY_SRC:-} ]] || return 0
  [[ -f $OBSERVABILITY_SRC/.build/docker-compose.yml ]] || die "OBSERVABILITY_SRC is not a checkout of the observability repository"
  setting OBSERVABILITY true
  setting OBSERVABILITY_SRC "$(cd "$OBSERVABILITY_SRC" && pwd)"
  setting GRAFANA_DOMAIN "${GRAFANA_DOMAIN:-}"
  setting GRAFANA_ROOT_URL "${GRAFANA_DOMAIN:+https://}${GRAFANA_DOMAIN:-http://localhost:3003}"
  setting GRAFANA_ADMIN_PASSWORD "$(random 16)"
  setting GLITCHTIP_DOMAIN "http://localhost:3004"
  setting GLITCHTIP_DB_PASSWORD "$(random 24)"
  setting GLITCHTIP_SECRET_KEY "$(random 32)"
  setting TELEGRAM_BOT_TOKEN unset  # required by the compose file even when the bot does not run
  setting TELEGRAM_WEBHOOK_SECRET "$(random 24)"
}

check_ports() {
  docker container inspect ad-traefik >/dev/null 2>&1 && return
  local port
  for port in $(sed -n 's/^HTTPS\?_PORT=//p' "$ENV_FILE"); do
    [[ -z $(ss -ltnH "sport = :$port") ]] || die "port $port is in use. Stop that service, or change it in $ENV_FILE"
  done
}

start() {
  say "Building and starting the platform"
  compose build --quiet
  compose up -d --wait --wait-timeout 180 --remove-orphans
  if grep -q '^OBSERVABILITY=true' "$ENV_FILE"; then
    say "Starting the observability stack"
    local services=()
    [[ ${PROFILE:-} != full ]] || services=(all)
    AUTODEPLOY_ENV=$ENV_FILE "$SOURCE/scripts/observability.sh" up "${services[@]}" ||
      warn "the observability stack did not start; the platform works without it"
  elif [[ ${PROFILE:-standard} != minimal ]]; then
    warn "no metrics, traces or log history: set OBSERVABILITY_SRC and run this again to add them"
  fi
}

compose() { docker compose --project-directory "$SOURCE" --env-file "$ENV_FILE" "$@"; }

finish() {
  local ip port token
  ip=$(ip -4 route get 1.1.1.1 2>/dev/null | sed -n 's/.* src \([0-9.]*\).*/\1/p')
  port=$(sed -n 's/^HTTP_PORT=//p' "$ENV_FILE")
  token=$(sed -n 's/^SETUP_TOKEN=//p' "$ENV_FILE")
  [[ $port == 80 ]] && port="" || port=":$port"
  say "AutoDeploy is running"
  echo "  Open:  http://${ip:-<server-ip>}$port/setup?token=$token"
  echo "  Back up $ENV_FILE somewhere else: without it, stored secrets cannot be decrypted."
}

check_system
install_docker
fetch_source
write_settings
check_ports
start
finish
