# Spike: arm64 Debian trixie with Hangover 11.16 (Wine 11 + Box64/FEX emulator DLLs).
# Only SRIM's 32-bit x86 code is emulated: wowbox64.dll by default, FEX with
# HODLL=libwow64fex.dll.
FROM --platform=linux/arm64 docker.io/library/debian:trixie-slim
ARG DEBIAN_FRONTEND=noninteractive
ARG HANGOVER=11.16
ARG HANGOVER_SHA256=b5493f5903ab3c05f78bf4c03b06ac0005eb26f732437748c1592fefa45e861a
RUN apt-get update && apt-get install -y --no-install-recommends \
      xvfb xauth 7zip cabextract unzip curl ca-certificates \
 && curl -fsSLo /tmp/h.tar https://github.com/AndreRH/hangover/releases/download/hangover-${HANGOVER}/hangover_${HANGOVER}_debian13_trixie_arm64.tar \
 && echo "${HANGOVER_SHA256}  /tmp/h.tar" | sha256sum -c - \
 && mkdir /tmp/h && tar -C /tmp/h -xf /tmp/h.tar \
 && apt-get install -y --no-install-recommends /tmp/h/hangover-wine_*.deb /tmp/h/hangover-wowbox64_*.deb \
      /tmp/h/hangover-libwow64fex_*.deb /tmp/h/hangover-libarm64ecfex_*.deb \
 && rm -rf /tmp/h /tmp/h.tar /var/lib/apt/lists/*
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
