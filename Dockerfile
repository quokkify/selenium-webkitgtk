FROM debian:trixie-slim@sha256:faa19aad47c2bab02ff384beff2e98af8a452d6a089015a639b502e123d48979

# WebKitGTK stays unpinned: trixie-security keeps only the latest build, so a pinned version stops installing.
# The weekly build picks up new versions, see docs/build.md.
# DejaVu backs the generic families: without it WebKitGTK gives serif, sans-serif and system-ui text zero height,
# and links become not interactable.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        fonts-dejavu-core \
        fonts-liberation \
        libpython3-stdlib \
        python3-minimal \
        webkitgtk-webdriver \
        xvfb \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --home-dir /opt/profile --uid 1200 webkit \
    && install -d -m 1777 /tmp/.X11-unix

COPY rootfs/opt/webkitgtk/ /opt/webkitgtk/
COPY --chown=webkit:webkit rootfs/opt/profile/ /opt/profile/

USER webkit
RUN mkdir /opt/profile/Downloads

ENV WEBKIT_DRIVER_PORT=4445
EXPOSE 4444
ENTRYPOINT ["/opt/webkitgtk/entrypoint.sh"]
