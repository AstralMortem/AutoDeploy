# Shared by the scripts next to it. Sourced, not run. Handles --help and --yes for all of them.
HOME_DIR=${AUTODEPLOY_HOME:-/opt/autodeploy}
ENV_FILE=${AUTODEPLOY_ENV:-$HOME_DIR/platform.env}
# Output of the running step. Kept only when something fails.
LOG=$(mktemp -t autodeploy.XXXXXX)
SPINNER=
FAILURE_HINT=

# --- what the terminal can do ---

if [[ -t 1 && ${TERM:-dumb} != dumb ]]; then LIVE=1; else LIVE=; fi
if [[ $LIVE && -z ${NO_COLOR:-} ]]; then
  BOLD=$'\e[1m' DIM=$'\e[2m' RED=$'\e[31m' GREEN=$'\e[32m' YELLOW=$'\e[33m' BLUE=$'\e[36m' RESET=$'\e[0m'
else
  BOLD='' DIM='' RED='' GREEN='' YELLOW='' BLUE='' RESET=''
fi

title() { printf '\n%s%s\n\n' "$BOLD${BLUE}AutoDeploy$RESET" " $DIM·$RESET $BOLD$*$RESET"; }
ok() { printf '%s %s\n' "$GREEN✓$RESET" "$*"; }
note() { printf '%s %s\n' "$BLUE•$RESET" "$*"; }
warn() { printf '%s %s\n' "$YELLOW!$RESET" "$*" >&2; }
die() { printf '%s %s\n' "$RED✗$RESET" "$*" >&2; exit 1; }
usage() { awk 'NR > 1 { if (!/^#/) exit; sub(/^# ?/, ""); print }' "$0"; }

# --- steps ---

took() { if (($1 >= 60)); then printf '%dm %ds' $(($1 / 60)) $(($1 % 60)); else printf '%ds' "$1"; fi; }

# Shows the time and the newest line of the log. Stops by itself when the script is gone.
spin() { # <text>
  local frames=(⠋ ⠙ ⠹ ⠸ ⠼ ⠴ ⠦ ⠧ ⠇ ⠏) i=0 start=$SECONDS width head last
  width=$(stty size < /dev/tty 2>/dev/null | cut -d' ' -f2) || true
  ((${width:-0} >= 20)) || width=80
  while kill -0 $$ 2>/dev/null; do
    head="$1 $(took $((SECONDS - start)))"
    last=$(tail -c 500 "$LOG" | tr '\r' '\n' | sed 's/\x1b\[[0-9;?]*[A-Za-z]//g' | grep -v '^ *$' | tail -n 1 | tr -d '[:cntrl:]') || true
    last=${last:0:$((width > ${#head} + 6 ? width - ${#head} - 6 : 0))}
    printf '\r\e[K%s %s  %s' "$BLUE${frames[i++ % 10]}$RESET" "$head" "$DIM$last$RESET"
    sleep 0.2
  done
}

stop_spinner() {
  [[ $SPINNER ]] || return 0
  kill "$SPINNER" 2>/dev/null || true
  wait "$SPINNER" 2>/dev/null || true
  SPINNER=
  printf '\r\e[K\e[?25h'
}

# Run a command with its output in the log; when it fails, show the end of that output and stop.
# Call it as a plain statement: bash ignores errors inside functions called with ||, && or if.
step() { # <text> <command...>
  local text=$1 start=$SECONDS status
  shift
  : > "$LOG"
  if [[ $LIVE ]]; then
    printf '\e[?25l'
    spin "$text" &
    SPINNER=$!
  else
    printf '  %s ...\n' "$text"
  fi
  set +e
  (set -e; "$@") >> "$LOG" 2>&1
  status=$?
  set -e
  stop_spinner
  if ((status)); then
    printf '%s %s\n\n' "$RED✗$RESET" "$text failed after $(took $((SECONDS - start)))" >&2
    tail -n 20 "$LOG" | sed 's/^/    /' >&2
    printf '\n  Everything it printed: %s\n' "$LOG" >&2
    LOG=
    exit "$status"
  fi
  ok "$text $DIM$(took $((SECONDS - start)))$RESET"
}

on_exit() {
  local status=$?
  stop_spinner
  [[ -z $LOG ]] || rm -f "$LOG"
  if ((status)) && [[ $FAILURE_HINT ]]; then printf '\n%s\n' "$FAILURE_HINT" >&2; fi
}
trap on_exit EXIT
trap 'exit 130' INT # so that on_exit sees Ctrl-C as a failure

# --- questions: always asked on the terminal, so that a pasted or piped command cannot answer by accident ---

can_ask() { [[ ${ASSUME_YES:-} != 1 && -t 1 ]] && { : < /dev/tty; } 2>/dev/null; }

ask() { # <question> <default: y or n>
  local answer hint='y/N'
  [[ $2 != y ]] || hint='Y/n'
  while true; do
    read -r -p "$BLUE?$RESET $1 ${DIM}[$hint]$RESET " answer < /dev/tty || die "cancelled"
    case ${answer:-$2} in [Yy] | [Yy]es) return 0 ;; [Nn] | [Nn]o) return 1 ;; esac
  done
}

confirm() { # <what happens> <word to type>
  local answer
  [[ ${ASSUME_YES:-} != 1 ]] || return 0
  { : < /dev/tty; } 2>/dev/null || die "there is no terminal to confirm this on. Add --yes if you are sure"
  warn "$1"
  read -r -p "  Type $BOLD$2$RESET to continue: " answer < /dev/tty || die "cancelled"
  [[ $answer == "$2" ]] || die "cancelled, nothing was changed"
}

# --- the installation ---

need_settings() { [[ -r $ENV_FILE ]] || die "cannot read $ENV_FILE. Is AutoDeploy installed, and did you use sudo?"; }
value() { sed -n "s/^$1=//p" "$ENV_FILE"; }
compose() { docker compose --project-directory "$(value AUTODEPLOY_SOURCE)" --env-file "$ENV_FILE" "$@"; }

# The newest of the version tags on standard input. v1.2.0-rc1 and the like are not offered.
newest_release() { sed 's|.*/||' | grep -xE 'v[0-9]+(\.[0-9]+)*' | sort -rV | head -n 1; }

# <registry folder> <tag> when the checkout is exactly a release of a GitHub repository, else nothing.
release_images() { # <checkout>
  local tag name
  tag=$(git -C "$1" describe --tags --exact-match --match 'v*' 2>/dev/null) || return 0
  [[ -z $(git -C "$1" status --porcelain) ]] || return 0
  # Of the repository it came from: a fork may use the same version for something else.
  name=$(git -C "$1" config remote.origin.url 2>/dev/null | sed -nE 's#^(https://|git@)github\.com[:/](.+)$#\2#p' | sed 's/\.git$//')
  [[ -z $name ]] || echo "ghcr.io/${name,,} $tag"
}

# These change the arguments of the script itself, which has not read them yet.
for argument; do
  shift
  case $argument in
    -h | --help) usage; exit 0 ;;
    -y | --yes) export ASSUME_YES=1 ;;
    *) set -- "$@" "$argument" ;;
  esac
done
