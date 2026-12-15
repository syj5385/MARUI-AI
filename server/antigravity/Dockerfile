FROM python:3.12-slim-bookworm AS download
ARG TARGETARCH
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates && rm -rf /var/lib/apt/lists/*
RUN set -eu; \
    case "$TARGETARCH" in \
        amd64) asset=linux-x64/cli_linux_x64.tar.gz; hash=00366289579d1e30e65a8b98ffff59ede938f3c2faf0b216701e2c78f0e9b71406026a93fced86aec98746e52f4c509cf7f5a2a96831d0441de1f34da1e20fe4 ;; \
        arm64) asset=linux-arm/cli_linux_arm64.tar.gz; hash=5349ccec3d7bafc36cbdd06237a190717c24df57288cbcc26636fec4b9d2f366ff7337cc1c64c50e028ad251de2a48e1b83baaa0682fba7921e5e3149936186c ;; \
        *) exit 1 ;; \
    esac; \
    curl -fsSL "https://storage.googleapis.com/antigravity-public/antigravity-cli/1.5.24-5270640559783936/$asset" -o /tmp/cli.tar.gz; \
    printf '%s  /tmp/cli.tar.gz\n' "$hash" | sha512sum -c -; \
    tar -xzf /tmp/cli.tar.gz -C /tmp antigravity

FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends git dbus gnome-keyring libsecret-tools && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10447 gateway && useradd --uid 10447 --gid gateway --no-create-home gateway \
    && install -d -m 0700 -o gateway -g gateway /run/agy /run/marui-tools /state/keyring /state/agy /state/agy/.gemini /state/agy/.gemini/antigravity-cli \
    && install -d -m 0555 /workspace
COPY --from=download --chmod=0755 /tmp/antigravity /usr/local/bin/agy
COPY relay.py terminal.py settings.json /opt/agy/
COPY --chmod=0444 docs/antigravity/SKILL.md /workspace/marui-docs/antigravity/SKILL.md
RUN chmod 0555 /workspace/marui-docs /workspace/marui-docs/antigravity
ENV HOME=/state/agy AGY_CLI_DISABLE_AUTO_UPDATE=true PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    DBUS_SESSION_BUS_ADDRESS=unix:path=/tmp/agy-dbus.sock XDG_RUNTIME_DIR=/tmp/agy-runtime
WORKDIR /workspace
USER gateway
CMD ["python", "/opt/agy/relay.py"]
