FROM debian:bookworm-slim

ENV DEBIAN_FRONTEND=noninteractive \
    DISPLAY=:0 \
    RESOLUTION=1920x1080 \
    PORT=6080

# >>> STEP 1: paste the Linux download link of "Antigravity IDE (Standalone)" here.
#     Open https://antigravity.google/download, long-press / right-click the
#     Linux x64 button and copy the link (use ARM64 if your server is ARM).
ARG ANTIGRAVITY_URL="PASTE_LINK_HERE"

# xvfb = virtual screen, openbox = kiosk window manager, x11vnc+novnc = browser streaming,
# firefox-esr = opens the Google sign-in page, lib* = libraries the Electron-based IDE needs
RUN apt-get update && apt-get install -y --no-install-recommends \
      tini xvfb openbox x11vnc novnc websockify \
      python3 python3-yaml \
      curl git ca-certificates fonts-dejavu-core xdg-utils firefox-esr \
      libnss3 libatk1.0-0 libatk-bridge2.0-0 libcups2 libdrm2 libgtk-3-0 libgbm1 \
      libasound2 libxkbcommon0 libxcomposite1 libxdamage1 libxfixes3 libxrandr2 \
      libxss1 libxkbfile1 libsecret-1-0 libx11-xcb1 \
    && rm -rf /var/lib/apt/lists/* \
    && ln -sf /usr/share/novnc/vnc.html /usr/share/novnc/index.html \
    && mkdir -p /tmp/.X11-unix && chmod 1777 /tmp/.X11-unix \
    && useradd -m -s /bin/bash app

# Download and unpack Antigravity IDE, then link its main executable as `antigravity-ide`
RUN case "$ANTIGRAVITY_URL" in http*) ;; *) echo "ERROR: set ANTIGRAVITY_URL in the Dockerfile" >&2; exit 1;; esac \
    && curl -fsSL "$ANTIGRAVITY_URL" -o /tmp/ag.tar.gz \
    && mkdir -p /opt/antigravity-ide \
    && tar -xzf /tmp/ag.tar.gz -C /opt/antigravity-ide --strip-components=1 \
    && rm /tmp/ag.tar.gz \
    && ls -la /opt/antigravity-ide \
    && BIN="$(find /opt/antigravity-ide -maxdepth 1 -type f -perm -u+x ! -name 'chrome*' ! -name '*.so*' ! -name '*.sh' | head -n1)" \
    && test -n "$BIN" \
    && echo "Detected executable: $BIN" \
    && ln -s "$BIN" /usr/local/bin/antigravity-ide

WORKDIR /opt/deskmini
COPY . /opt/deskmini
# Container-specific config; leaves your host config/deskmini.yaml untouched in git
COPY config/deskmini.docker.yaml /opt/deskmini/config/deskmini.yaml

# Strip Windows line endings, make sure ./workspace exists (git does not track empty dirs)
RUN sed -i 's/\r$//' docker/entrypoint.sh \
    && mkdir -p workspace \
    && chown -R app:app /opt/deskmini

USER app
EXPOSE 6080
ENTRYPOINT ["tini", "--", "bash", "/opt/deskmini/docker/entrypoint.sh"]
