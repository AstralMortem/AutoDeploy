#!/usr/bin/env bash
# Check these scripts without installing anything: make scripts
set -euo pipefail
cd "$(dirname "$0")"
fail() { echo "FAILED: $*" >&2; exit 1; }
for script in *.sh; do
  bash -n "$script"
  [[ $script == lib.sh || $script == check.sh ]] || ./"$script" --help | grep -q "sudo ./scripts/$script" || fail "$script --help"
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
for profile in $(grep -oP '^ +profiles: \[\K[a-z]+' ../docker-compose.yml | sort -u); do
  grep -q -- "--profile $profile" uninstall.sh || fail "uninstall.sh leaves the profile $profile behind"
done
echo "scripts OK"
