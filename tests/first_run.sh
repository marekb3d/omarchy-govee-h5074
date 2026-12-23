#!/bin/bash
# The panel must notice setup even though its data folder did not exist when
# the bar started. Needs quickshell and sway; usage: first_run.sh <omarchy checkout>
set -euo pipefail
export PLUGIN; PLUGIN=$(realpath "$(dirname "$0")/..")
export QT_QPA_PLATFORM=wayland

# Omarchy's popups are Wayland layer surfaces, so give them a screenless compositor.
WLR_BACKENDS=headless WLR_LIBINPUT_NO_DEVICES=1 WLR_RENDERER=pixman sway -c /dev/null >/tmp/sway.log 2>&1 &
trap 'kill %1' EXIT
for _ in {1..50}; do
  socket=$(find "$XDG_RUNTIME_DIR" -maxdepth 1 -type s -name 'wayland-*' | head -1)
  [[ -n $socket ]] && break
  sleep 0.2
done
[[ -n $socket ]] || { cat /tmp/sway.log; exit 1; }
export WAYLAND_DISPLAY; WAYLAND_DISPLAY=$(basename "$socket")
cp "$PLUGIN/tests/first_run.qml" "$1/shell/first_run.qml"
failed=0
for SETUP_BY in click terminal; do
  export SETUP_BY HOME; HOME=$(mktemp -d)
  output=$(timeout 20 quickshell -p "$1/shell/first_run.qml" --no-color 2>&1 || true)
  echo "== setup by $SETUP_BY"; echo "$output"
  grep -q 'BEFORE ready=false' <<<"$output" && grep -q 'RESULT ready=true busy=\[\]' <<<"$output" || failed=1
done
exit $failed
