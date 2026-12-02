# Spike: amd64, pure WoW64 wine (Arch's wine is built without i386 Unix libs),
# the same mode the arm64 route needs, at native speed.
FROM --platform=linux/amd64 docker.io/library/archlinux:latest
RUN pacman -Syu --noconfirm --needed wine xorg-server-xvfb xorg-xauth 7zip cabextract unzip curl which \
 && pacman -Scc --noconfirm
COPY --from=ghcr.io/astral-sh/uv:0.13.6 /uv /usr/local/bin/
RUN useradd --create-home --uid 1000 srim && mkdir -p /data && chown srim:srim /opt /data
ENV PYSRIM2_SRIM_DIR=/opt/srim PYSRIM2_WINEPREFIX=/opt/wine PYSRIM2_HOME=/opt/pysrim2 \
    WINEDEBUG=-all UV_PYTHON_INSTALL_DIR=/opt/python UV_LINK_MODE=copy \
    VIRTUAL_ENV=/opt/venv PATH=/opt/venv/bin:$PATH
USER srim
RUN uv venv /opt/venv --python 3.13
RUN --mount=type=bind,source=.,target=/tmp/src,rw uv pip install /tmp/src
RUN pysrim2 install wine srim --yes && pysrim2 doctor && (wineserver -k || true)
WORKDIR /data
