FROM debian:bookworm-slim

ENV DEBIAN_FRONTEND=noninteractive \
    DISPLAY=:0 \
    RESOLUTION=1920x1080 \
    PORT=6080 \
    HOME=/home/app

RUN apt-get update && apt-get install -y --no-install-recommends \
    tini xvfb openbox x11vnc novnc websockify \
    dbus-x11 \
    python3 python3-yaml \
    curl git ca-certificates fonts-dejavu-core \
    xdg-utils firefox-esr \
    libnss3 libatk1.0-0 libatk-bridge2.0-0 libcups2 \
    libdrm2 libgtk-3-0 libgbm1 libasound2 \
    libxkbcommon0 libxcomposite1 libxdamage1 \
    libxfixes3 libxrandr2 libxss1 libxkbfile1 \
    libsecret-1-0 libx11-xcb1 \
    && rm -rf /var/lib/apt/lists/* \
    && ln -sf /usr/share/novnc/vnc.html /usr/share/novnc/index.html \
    && mkdir -p /tmp/.X11-unix \
    && chmod 1777 /tmp/.X11-unix \
    && useradd -m -s /bin/bash app

ARG ANTIGRAVITY_URL

RUN set -eu; \
    if [ -z "$ANTIGRAVITY_URL" ]; then \
        echo "ERROR: ANTIGRAVITY_URL build argument is missing"; \
        exit 1; \
    fi; \
    curl -fsSL "$ANTIGRAVITY_URL" -o /tmp/antigravity.tar.gz; \
    tar -tzf /tmp/antigravity.tar.gz >/dev/null; \
    mkdir -p /opt/antigravity-ide; \
    tar -xzf /tmp/antigravity.tar.gz -C /opt/antigravity-ide; \
    rm -f /tmp/antigravity.tar.gz; \
    BIN="$(find /opt/antigravity-ide -type f -iname 'Antigravity' -print -quit)"; \
    if [ -z "$BIN" ]; then \
        echo "ERROR: Antigravity executable not found"; \
        find /opt/antigravity-ide -maxdepth 4 -type f; \
        exit 1; \
    fi; \
    chmod +x "$BIN"; \
    ln -sf "$BIN" /usr/local/bin/antigravity; \
    chmod -R a+rX /opt/antigravity-ide; \
    SANDBOX="$(find /opt/antigravity-ide -type f -name 'chrome-sandbox' -print -quit || true)"; \
    if [ -n "$SANDBOX" ]; then \
        chown root:root "$SANDBOX" && chmod 4755 "$SANDBOX"; \
    fi; \
    echo "Installed Antigravity: $BIN"

WORKDIR /opt/deskmini

COPY --chown=app:app . /opt/deskmini
COPY --chown=app:app config/deskmini.docker.yaml /opt/deskmini/config/deskmini.yaml

RUN sed -i 's/\r$//' /opt/deskmini/docker/entrypoint.sh \
    && chmod +x /opt/deskmini/docker/entrypoint.sh \
    && mkdir -p /opt/deskmini/workspace \
    && chown -R app:app /opt/deskmini/workspace /home/app

USER app

EXPOSE 6080

ENTRYPOINT ["tini", "--", "bash", "/opt/deskmini/docker/entrypoint.sh"]
