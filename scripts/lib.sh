# Shared by the scripts next to it. Sourced, not run.
HOME_DIR=${AUTODEPLOY_HOME:-/opt/autodeploy}
ENV_FILE=${AUTODEPLOY_ENV:-$HOME_DIR/platform.env}

say() { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
die() { printf '\033[1;31merror:\033[0m %s\n' "$*" >&2; exit 1; }
value() { sed -n "s/^$1=//p" "$ENV_FILE"; }
compose() { docker compose --project-directory "$(value AUTODEPLOY_SOURCE)" --env-file "$ENV_FILE" "$@"; }
# Ask for a word on the terminal, so that a pasted or piped command cannot answer by accident.
confirm() {
  local answer
  [[ ${ASSUME_YES:-} != 1 ]] || return 0
  read -r -p "$1 Type $2 to continue: " answer < /dev/tty
  [[ $answer == "$2" ]] || die "cancelled"
}
