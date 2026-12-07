#!/usr/bin/env bash
# Headless "desktop host": no real GUI, no terminal. Everything is reached through the browser.
set -euo pipefail

: "${VNC_PASSWORD:?Set VNC_PASSWORD, e.g. docker run -e VNC_PASSWORD=yourpass ...}"

export DISPLAY="${DISPLAY:-:0}"
RESOLUTION="${RESOLUTION:-1920x1080}"
PORT="${PORT:-6080}"
SOCK="/tmp/.X11-unix/X${DISPLAY#:}"

# 1. Virtual screen
Xvfb "$DISPLAY" -screen 0 "${RESOLUTION}x24" -nolisten tcp &
for _ in $(seq 1 100); do
  [ -S "$SOCK" ] && break
  sleep 0.1
done
[ -S "$SOCK" ] || { echo "[entrypoint] Xvfb failed to start" >&2; exit 1; }

# 2. Kiosk window manager (every normal window opens fullscreen, no title bar)
openbox --config-file /opt/deskmini/docker/openbox-rc.xml &
sleep 0.5

# 3. Screen -> VNC (local only) -> websocket + noVNC web page
umask 077
printf '%s\n' "$VNC_PASSWORD" > /tmp/vncpass
unset VNC_PASSWORD   # keep the secret out of the environment of the app DeskMini launches
x11vnc -display "$DISPLAY" -rfbport 5900 -localhost -forever -shared \
       -passwdfile /tmp/vncpass -noxdamage -quiet &
websockify --web /usr/share/novnc "$PORT" localhost:5900 &

# 4. DeskMini launches, monitors and cleans up the configured app.
#    If DeskMini exits, the container exits and Docker's restart policy brings it back.
cd /opt/deskmini
exec python3 main.py --config config/deskmini.yaml
