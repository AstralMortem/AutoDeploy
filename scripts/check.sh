#!/usr/bin/env bash
# Check these scripts without installing anything: make scripts
set -euo pipefail
cd "$(dirname "$0")"
fail() { echo "FAILED: $*" >&2; exit 1; }
for script in *.sh; do
  bash -n "$script"
  [[ $script == lib.sh || $script == check.sh ]] || [[ $(./"$script" --help) == *"sudo ./scripts/$script"* ]] || fail "$script --help"
done

run() { bash -c 'set -euo pipefail; . ./lib.sh; '"$1" test "${@:2}" 2>&1; }
[[ $(run 'step Good echo hidden; echo went on') == *"✓ Good 0s"*"went on" ]] || fail "a step that works"
# An error in the middle of a function counts, stops the script and shows its output.
output=$(run 'FAILURE_HINT=hint; f() { echo reason; false; echo no; }; step Bad f; echo went on') && fail "a failing step must stop the script"
[[ $output == *"Bad failed"*reason*hint* && $output != *"went on"* && $output != *"    no"* ]] || fail "a failing step: $output"
rm -f "$(sed -n 's/.*Everything it printed: //p' <<< "$output")"
[[ $(run 'echo "$ASSUME_YES,$*"' down --yes --volumes) == 1,down\ --volumes ]] || fail "--yes among other arguments"
[[ $(run 'took 9; echo; took 75') == $'9s\n1m 15s' ]] || fail "durations"
if output=$(setsid bash -c '. ./lib.sh; confirm Sure? YES; echo went on' 2>&1 < /dev/null); then fail "a question without a terminal: $output"; fi
[[ $(printf '%s\n' v1.9.0 v1.10.0 v1.10.1-rc1 v2-beta x | run newest_release) == v1.10.0 ]] || fail "the newest release"
checkout=$(mktemp -d)
trap 'rm -rf "$checkout"' EXIT
at() { git -C "$checkout" -c user.name=t -c user.email=t@t -c commit.gpgsign=false -c tag.gpgsign=false "$@"; }
images() { run 'release_images "$1"' "$checkout"; }
at init -q
at remote add origin git@github.com:Some/Fork.git
at commit -q --allow-empty -m one
[[ -z $(images) ]] || fail "images without a release"
at tag v1.0.0
[[ $(images) == "ghcr.io/some/fork v1.0.0" ]] || fail "images of a release: $(images)"
at remote set-url origin https://gitlab.com/some/fork.git
[[ -z $(images) ]] || fail "images of a repository elsewhere"
at remote set-url origin https://github.com/Some/Fork
touch "$checkout/changed"
[[ -z $(images) ]] || fail "images although the checkout was changed"
for profile in $(grep -oP '^ +profiles: \[\K[a-z]+' ../docker-compose.yml | sort -u); do
  grep -q -- "--profile $profile" uninstall.sh || fail "uninstall.sh leaves the profile $profile behind"
done
echo "scripts OK"
