FROM debian:bookworm-slim

ENV DEBIAN_FRONTEND=noninteractive \
    DISPLAY=:0 \
    RESOLUTION=1920x1080 \
    PORT=6080

# xvfb      = virtual screen (the "OS" has no real GUI or terminal)
# openbox   = tiny window manager, configured to force every app fullscreen
# x11vnc + websockify + novnc = stream that screen to a browser
# firefox-esr = demo app; add your own apps here (apt-get install ...)
RUN apt-get update && apt-get install -y --no-install-recommends \
      tini xvfb openbox x11vnc novnc websockify \
      python3 python3-yaml \
      firefox-esr fonts-dejavu-core ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && ln -sf /usr/share/novnc/vnc.html /usr/share/novnc/index.html \
    && mkdir -p /tmp/.X11-unix && chmod 1777 /tmp/.X11-unix \
    && useradd -m -s /bin/bash app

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
