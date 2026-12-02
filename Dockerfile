# pysrim2 + SRIM-2013 under wine, for linux/amd64 and linux/arm64.
#   podman run --rm -v "$PWD:/data:Z" ghcr.io/fsibt/pysrim2:main python /data/run.py
# (Docker 29 also needs --security-opt seccomp=srim/data/seccomp-docker.json; see docs/container.md)
# Build for the platform you want: docker build --platform linux/arm64 .
ARG TARGETARCH

# amd64: Debian's wine with its 32-bit half (SRIM is a 32-bit Windows program).
FROM debian:trixie-slim AS wine-amd64
ARG DEBIAN_FRONTEND=noninteractive
RUN dpkg --add-architecture i386 \
 && apt-get update \
 && apt-get install -y --no-install-recommends \
      wine wine32:i386 7zip cabextract unzip curl ca-certificates tini \
 && rm -rf /var/lib/apt/lists/*

# arm64: Hangover (wine built for arm64) with Box64 as its WoW64 emulator, so only
# SRIM's 32-bit x86 code is emulated. Debian's arm64 wine cannot run 32-bit x86 programs.
# (hangover-wine depends on its ARM64EC FEX package; SRIM, 32-bit code, does not use it.)
FROM debian:trixie-slim AS wine-arm64
ARG DEBIAN_FRONTEND=noninteractive
ARG HANGOVER=11.16
ARG HANGOVER_SHA256=b5493f5903ab3c05f78bf4c03b06ac0005eb26f732437748c1592fefa45e861a
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      7zip cabextract unzip curl ca-certificates tini \
 && curl -fsSLo /tmp/hangover.tar \
      "https://github.com/AndreRH/hangover/releases/download/hangover-${HANGOVER}/hangover_${HANGOVER}_debian13_trixie_arm64.tar" \
 && echo "${HANGOVER_SHA256}  /tmp/hangover.tar" | sha256sum -c - \
 && mkdir /tmp/hangover && tar -C /tmp/hangover -xf /tmp/hangover.tar \
 && apt-get install -y --no-install-recommends \
      /tmp/hangover/hangover-wine_*.deb /tmp/hangover/hangover-wowbox64_*.deb \
      /tmp/hangover/hangover-libarm64ecfex_*.deb \
 && rm -rf /tmp/hangover /tmp/hangover.tar /var/lib/apt/lists/*

FROM wine-${TARGETARCH}

LABEL org.opencontainers.image.source="https://github.com/FSIBT/pysrim2" \
      org.opencontainers.image.licenses="MIT" \
      org.opencontainers.image.description="pysrim2 + SRIM-2013 (SRIM © SRIM.com (James F. Ziegler) — free for non-commercial use only; see /opt/srim/Data/LEGAL.rtf)"

# uv, pinned by version and digest.
COPY --from=ghcr.io/astral-sh/uv:0.13.6@sha256:af22a52f5eafef3d78e551599d405c02df61919d18028f0cea8eda93bc9986d0 /uv /uvx /usr/local/bin/

# /opt itself belongs to srim: the installer stages SRIM in a sibling of
# /opt/srim and renames it into place; /opt/srim, /opt/wine and /opt/pysrim2
# are then created (and owned) by srim.
RUN useradd --create-home --uid 1000 --shell /bin/bash srim \
 && mkdir -p /data \
 && chown srim:srim /opt /data

ENV PYSRIM2_SRIM_DIR=/opt/srim \
    PYSRIM2_WINEPREFIX=/opt/wine \
    PYSRIM2_HOME=/opt/pysrim2 \
    WINEDEBUG=-all \
    UV_PYTHON_INSTALL_DIR=/opt/python \
    UV_LINK_MODE=copy \
    VIRTUAL_ENV=/opt/venv \
    PATH=/opt/venv/bin:$PATH

USER srim

# Python 3.15 and pysrim2 from the build context (plus pytest, so that
# `docker run IMAGE pytest -m srim` works with the tests mounted).
RUN uv venv /opt/venv --python 3.15
RUN --mount=type=bind,source=.,target=/tmp/src,rw \
    uv pip install --exclude-newer "7 days" /tmp/src pytest pytest-mock

# The same code path users run: wine prefix (OCX + VB5 runtimes) and SRIM-2013.
# No X server: the prefix uses wine's null display driver.
RUN pysrim2 install wine srim --yes \
 && test -f /opt/srim/Data/LEGAL.rtf \
 && pysrim2 doctor \
 && (wineserver -k || true) \
 && rm -rf /tmp/wine-* /tmp/.wine-*

WORKDIR /data
# tini as PID 1 reaps the processes wine leaves behind (wineserver, services).
ENTRYPOINT ["tini", "--"]
CMD ["python"]
