
FROM debian:bookworm-slim

ENV DEBIAN_FRONTEND=noninteractive \
    DISPLAY=:0 \
    RESOLUTION=1920x1080 \
    PORT=6080

# Official Google Antigravity IDE Linux x64 archive
ARG ANTIGRAVITY_URL="https://edgedl.me.gvt1.com/edgedl/release2/j0qc3/antigravity/stable/2.10.0-5643617398816768/linux-x64/Antigravity%20IDE.tar.gz"

# Desktop, VNC and GUI dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    tini xvfb openbox x11vnc novnc websockify \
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

# Download and install standalone Antigravity IDE
RUN set -eux; \
    curl -fL "$ANTIGRAVITY_URL" -o /tmp/antigravity.tar.gz; \
    mkdir -p /opt/antigravity-ide; \
    tar -xzf /tmp/antigravity.tar.gz -C /opt/antigravity-ide; \
    rm /tmp/antigravity.tar.gz; \
    BIN="$(find /opt/antigravity-ide -type f -name Antigravity -perm /111 | head -n 1)"; \
    test -n "$BIN"; \
    ln -s "$BIN" /usr/local/bin/antigravity; \
    chmod -R a+rX /opt/antigravity-ide

WORKDIR /opt/deskmini

COPY . /opt/deskmini
COPY config/deskmini.docker.yaml /opt/deskmini/config/deskmini.yaml

RUN sed -i 's/\r$//' docker/entrypoint.sh \
    && mkdir -p workspace \
    && chown -R app:app /opt/deskmini

USER app

EXPOSE 6080

ENTRYPOINT ["tini", "--", "bash", "/opt/deskmini/docker/entrypoint.sh"]
