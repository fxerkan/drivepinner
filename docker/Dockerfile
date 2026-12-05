# DrivePinner — Docker / Linux edition (linux/arm64, linux/amd64).
#   docker buildx build --platform linux/arm64,linux/amd64 -f docker/Dockerfile -t fxerkan/drivepinner:0.9.1 .
# Runs as root: FUSE mounts that the host and other containers can see (:rshared, allow_other) need it,
# together with /dev/fuse, CAP_SYS_ADMIN and an unconfined AppArmor profile (see docker/compose.yaml).
# No configuration or credentials are part of the image: rclone.conf lives in the /config volume.
FROM debian:trixie-slim

ARG TARGETARCH
ARG RCLONE_VERSION=1.76.0
# SHA256 of the official zips, from https://downloads.rclone.org/v1.76.0/SHA256SUMS
ARG RCLONE_SHA256_amd64=b00f00b3266c3764413afe599d3ec316f6f43b3e0ea8a0bc1d186d2133e46df7
ARG RCLONE_SHA256_arm64=ee169016675e23a69d77240565133ff7dbc9b33d16fa8f7053d4af39f1eaeb78

RUN set -eux; \
    apt-get update; \
    apt-get install -y --no-install-recommends python3 fuse3 ca-certificates tzdata tini curl unzip; \
    case "$TARGETARCH" in amd64) sum=$RCLONE_SHA256_amd64 ;; arm64) sum=$RCLONE_SHA256_arm64 ;; *) echo "unsupported arch $TARGETARCH"; exit 1 ;; esac; \
    cd /tmp; \
    curl -fsSLo rclone.zip "https://downloads.rclone.org/v${RCLONE_VERSION}/rclone-v${RCLONE_VERSION}-linux-${TARGETARCH}.zip"; \
    echo "$sum  rclone.zip" | sha256sum -c -; \
    unzip -q rclone.zip; \
    install -m 0755 "rclone-v${RCLONE_VERSION}-linux-${TARGETARCH}/rclone" /usr/local/bin/rclone; \
    rm -rf /tmp/rclone*; \
    apt-get purge -y curl unzip; apt-get autoremove -y; \
    rm -rf /var/lib/apt/lists/*; \
    rclone version | head -1

WORKDIR /app
COPY VERSION /app/VERSION
COPY assets/logo.svg assets/icon.png /app/assets/
COPY core/ /app/core/
COPY tests/offline_e2e.sh tests/proxy.py /app/tests/
RUN find /app -name __pycache__ -prune -exec rm -rf {} + && chmod +x /app/tests/offline_e2e.sh \
    && printf '#!/bin/sh\nexec python3 /app/core/cli.py "$@"\n' > /usr/local/bin/drivepinner && chmod +x /usr/local/bin/drivepinner

ENV DRIVEPINNER_CONTAINER=1 \
    DRIVEPINNER_CONFIG_DIR=/config/drivepinner \
    DRIVEPINNER_CACHE_DIR=/cache \
    DRIVEPINNER_DRIVES_DIR=/drives \
    RCLONE_CONFIG=/config/rclone/rclone.conf \
    PYTHONDONTWRITEBYTECODE=1 \
    TZ=UTC

VOLUME ["/config", "/cache"]
EXPOSE 5590
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
  CMD python3 -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:5590/api/health',timeout=8)" || exit 1
ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["python3", "-u", "/app/core/supervisor.py"]
