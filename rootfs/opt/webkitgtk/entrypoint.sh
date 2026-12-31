#!/bin/bash
set -euo pipefail

# PID 1 ignores SIGTERM without a handler, and Grid would wait for its stop timeout.
trap 'exit 0' TERM INT

export DISPLAY=:99
screen="${SE_SCREEN_WIDTH:-1920}x${SE_SCREEN_HEIGHT:-1080}x24"

Xvfb "$DISPLAY" -screen 0 "$screen" -nolisten tcp &

for _ in $(seq 1 50); do
  [[ -S /tmp/.X11-unix/X99 ]] && break
  sleep 0.1
done
if [[ ! -S /tmp/.X11-unix/X99 ]]; then
  echo "[webkitgtk] Xvfb did not start" >&2
  exit 1
fi

WebKitWebDriver --host=127.0.0.1 --port="$WEBKIT_DRIVER_PORT" &

python3 -I /opt/webkitgtk/adapter.py &

# Without any of the three processes the browser is unusable, so stop the container instead of leaving it half alive.
wait -n || true
echo "[webkitgtk] a process exited, stopping the container" >&2
exit 1
