#!/bin/bash
# The panel must notice setup even though its data folder did not exist when
# the bar started. Needs quickshell; usage: first_run.sh <omarchy checkout>
set -euo pipefail
export PLUGIN; PLUGIN=$(realpath "$(dirname "$0")/..")
export QT_QPA_PLATFORM=offscreen
cp "$PLUGIN/tests/first_run.qml" "$1/shell/first_run.qml"
failed=0
for SETUP_BY in click terminal; do
  export SETUP_BY HOME; HOME=$(mktemp -d)
  output=$(timeout 60 quickshell -p "$1/shell/first_run.qml" --no-color 2>&1 || true)
  echo "== setup by $SETUP_BY"; echo "$output"
  grep -q 'BEFORE ready=false' <<<"$output" && grep -q 'RESULT ready=true busy=\[\]' <<<"$output" || failed=1
done
exit $failed
