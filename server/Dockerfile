ARG IMAGE_PREFIX=
FROM ${IMAGE_PREFIX}node:22-bookworm-slim AS codex
ARG CODEX_VERSION=0.169.1
ARG NPM_REGISTRY_URL
RUN --mount=type=secret,id=host_ca \
    if [ -f /run/secrets/host_ca ]; then export npm_config_cafile=/run/secrets/host_ca; fi; \
    npm install ${NPM_REGISTRY_URL:+--registry "$NPM_REGISTRY_URL"} --global "@openai/codex@${CODEX_VERSION}" && codex --version

FROM ${IMAGE_PREFIX}python:3.12-slim-bookworm AS topic-encoder
ARG PYPI_INDEX_URL
RUN --mount=type=secret,id=host_ca \
    if [ -f /run/secrets/host_ca ]; then export PIP_CERT=/run/secrets/host_ca; fi; \
    pip install ${PYPI_INDEX_URL:+--index-url "$PYPI_INDEX_URL"} --no-cache-dir --target /opt/topic-packages onnxruntime==1.22.1 tokenizers==0.21.4 numpy==2.2.6
ARG TOPIC_MODEL_BASE_URL
ARG MODEL_SOURCE=${TOPIC_MODEL_BASE_URL:-https://huggingface.co/Xenova/multilingual-e5-small/resolve/761b726dd34fb83930e26aab4e9ac3899aa1fa78}
# Versioned public model assets only. No runtime downloads or external inference.
ADD --checksum=sha256:0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39 ${MODEL_SOURCE}/tokenizer.json /opt/topic-model/tokenizer.json
ADD --checksum=sha256:f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193 ${MODEL_SOURCE}/onnx/model_quantized.onnx /opt/topic-model/model_quantized.onnx
RUN chmod 0444 /opt/topic-model/*

FROM ${IMAGE_PREFIX}python:3.12-slim-bookworm AS debian
ARG DEBIAN_MIRROR_URL
RUN if [ -n "$DEBIAN_MIRROR_URL" ]; then sed -Ei "s@http://deb.debian.org/debian@$DEBIAN_MIRROR_URL@g" /etc/apt/sources.list.d/debian.sources; fi;

FROM debian AS base
COPY --from=codex /usr/local/bin/node /usr/local/bin/node
COPY --from=codex /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s /usr/local/lib/node_modules/@openai/codex/bin/codex.js /usr/local/bin/codex \
    && ln -s "$(find /usr/local/lib/node_modules -type f -path '*/codex-resources/bwrap')" /usr/local/bin/marui-bwrap \
    && ln -s "$(find /usr/local/lib/node_modules -type f -path '*/vendor/*/bin/codex')" /usr/local/bin/marui-codex-native \
    && test -x /usr/local/bin/marui-bwrap && test -x /usr/local/bin/marui-codex-native \
    && groupadd --gid 10447 gateway \
    && useradd --uid 10447 --gid gateway --create-home gateway \
    && install -d -m 0700 -o gateway -g gateway /state/gateway /state/codex /state/key-copy /run/marui-tools /run/web-search-keys /run/key-runner \
    && install -d -m 0555 /workspace
ENV HOME=/home/gateway CODEX_HOME=/state/codex DATA_DIR=/state/gateway WORKSPACE_DIR=/workspace \
    PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN --mount=type=secret,id=host_ca set -e; \
    if [ -f /run/secrets/host_ca ]; then echo 'Acquire::https::CaInfo "/run/secrets/host_ca";' > /etc/apt/apt.conf.d/99marui-ca; fi; \
    apt-get update && apt-get install -y --no-install-recommends net-tools openssh-client netcat-openbsd && rm -rf /var/lib/apt/lists/* /etc/apt/apt.conf.d/99marui-ca
COPY requirements.txt .
ARG PYPI_INDEX_URL
RUN --mount=type=secret,id=host_ca \
    if [ -f /run/secrets/host_ca ]; then export PIP_CERT=/run/secrets/host_ca; fi; \
    pip install ${PYPI_INDEX_URL:+--index-url "$PYPI_INDEX_URL"} --no-cache-dir -r requirements.txt
COPY codex.toml /etc/gateway/codex.toml
COPY app app
COPY docs/guideline/workspace docs/guideline/workspace
COPY scripts scripts
COPY update.md update.md
USER gateway
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--no-proxy-headers", "--no-access-log"]

FROM ${IMAGE_PREFIX}docker:29-cli AS docker-client

FROM base AS runner-controller
COPY --from=docker-client /usr/local/bin/docker /usr/local/bin/docker
COPY --from=docker-client /usr/local/libexec/docker/cli-plugins/docker-buildx /usr/local/libexec/docker/cli-plugins/docker-buildx
ENV DOCKER_CONFIG=/tmp/marui-docker
USER root
RUN install -d -m 0700 -o gateway -g gateway /run/key-runner
USER gateway
CMD ["python", "-m", "app.runner_controller", "--root", "/run/key-runner", "--namespace", "gateway"]

FROM base AS codex-worker
USER root
RUN install -d -m 0700 -o gateway -g gateway /run/marui-codex
USER gateway
CMD ["python", "-m", "app.codex_worker"]

FROM ${IMAGE_PREFIX}node:22-bookworm-slim AS claude-cli
ARG NPM_REGISTRY_URL
RUN --mount=type=secret,id=host_ca \
    if [ -f /run/secrets/host_ca ]; then export npm_config_cafile=/run/secrets/host_ca; fi; \
    npm install ${NPM_REGISTRY_URL:+--registry "$NPM_REGISTRY_URL"} --global @anthropic-ai/claude-code@2.1.354 && claude --version

FROM ${IMAGE_PREFIX}python:3.12-slim-bookworm AS claude-worker
COPY --from=claude-cli /usr/local/bin/node /usr/local/bin/node
COPY --from=claude-cli /usr/local/lib/node_modules /usr/local/lib/node_modules
COPY --from=claude-cli /usr/local/bin/claude /usr/local/bin/claude
RUN groupadd --gid 10447 gateway && useradd --uid 10447 --gid gateway gateway \
    && install -d -m 0700 -o gateway -g gateway /state/claude /run/marui-claude \
    && install -d -m 0555 /workspace
ENV HOME=/state/claude CLAUDE_CONFIG_DIR=/state/claude/.claude CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1
COPY app/claude_mcp.py app/claude_models.py /app/
COPY --chmod=0755 app/claude_worker.py /app/claude_worker.py
RUN ln -s /app/claude_worker.py /usr/local/bin/marui-claude
WORKDIR /workspace
USER gateway
RUN claude --version
CMD ["python", "-B", "/app/claude_worker.py"]

FROM debian AS antigravity-cli
ARG TARGETARCH
ARG ANTIGRAVITY_CLI_BASE_URL
RUN --mount=type=secret,id=host_ca set -e; \
    if [ -f /run/secrets/host_ca ]; then echo 'Acquire::https::CaInfo "/run/secrets/host_ca";' > /etc/apt/apt.conf.d/99marui-ca; fi; \
    apt-get update && apt-get install -y --no-install-recommends curl ca-certificates && rm -rf /var/lib/apt/lists/* /etc/apt/apt.conf.d/99marui-ca
RUN --mount=type=secret,id=host_ca set -eu; if [ -f /run/secrets/host_ca ]; then export CURL_CA_BUNDLE=/run/secrets/host_ca; fi; \
    case "$TARGETARCH" in \
        amd64) asset=linux-x64/cli_linux_x64.tar.gz; hash=00366289579d1e30e65a8b98ffff59ede938f3c2faf0b216701e2c78f0e9b71406026a93fced86aec98746e52f4c509cf7f5a2a96831d0441de1f34da1e20fe4 ;; \
        arm64) asset=linux-arm/cli_linux_arm64.tar.gz; hash=5349ccec3d7bafc36cbdd06237a190717c24df57288cbcc26636fec4b9d2f366ff7337cc1c64c50e028ad251de2a48e1b83baaa0682fba7921e5e3149936186c ;; \
        *) exit 1 ;; \
    esac; \
    curl -fsSL "${ANTIGRAVITY_CLI_BASE_URL:-https://storage.googleapis.com/antigravity-public/antigravity-cli/1.5.24-5270640559783936}/$asset" -o /tmp/cli.tar.gz; \
    printf '%s  /tmp/cli.tar.gz\n' "$hash" | sha512sum -c -; \
    tar -xzf /tmp/cli.tar.gz -C /tmp antigravity

FROM debian AS antigravity-worker
RUN --mount=type=secret,id=host_ca set -e; \
    if [ -f /run/secrets/host_ca ]; then echo 'Acquire::https::CaInfo "/run/secrets/host_ca";' > /etc/apt/apt.conf.d/99marui-ca; fi; \
    apt-get update && apt-get install -y --no-install-recommends git dbus gnome-keyring libsecret-tools && rm -rf /var/lib/apt/lists/* /etc/apt/apt.conf.d/99marui-ca \
    && groupadd --gid 10447 gateway && useradd --uid 10447 --gid gateway --no-create-home gateway \
    && install -d -m 0700 -o gateway -g gateway /run/agy /run/marui-tools /state/keyring /state/agy /state/agy/.gemini /state/agy/.gemini/antigravity-cli \
    && install -d -m 0555 /workspace
COPY --from=antigravity-cli --chmod=0755 /tmp/antigravity /usr/local/bin/agy
COPY antigravity/relay.py antigravity/terminal.py antigravity/settings.json /opt/agy/
COPY --chmod=0444 antigravity/docs/antigravity/SKILL.md /workspace/marui-docs/antigravity/SKILL.md
RUN chmod 0555 /workspace/marui-docs /workspace/marui-docs/antigravity
ENV HOME=/state/agy AGY_CLI_DISABLE_AUTO_UPDATE=true PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    DBUS_SESSION_BUS_ADDRESS=unix:path=/tmp/agy-dbus.sock XDG_RUNTIME_DIR=/tmp/agy-runtime
WORKDIR /workspace
USER gateway
CMD ["python", "/opt/agy/relay.py"]

FROM base AS gateway
USER root
RUN --mount=type=secret,id=host_ca set -e; \
    if [ -f /run/secrets/host_ca ]; then echo 'Acquire::https::CaInfo "/run/secrets/host_ca";' > /etc/apt/apt.conf.d/99marui-ca; fi; \
    apt-get update && apt-get install -y --no-install-recommends ffmpeg libheif-examples util-linux libarchive13 antiword && rm -rf /var/lib/apt/lists/* /etc/apt/apt.conf.d/99marui-ca
COPY requirements-uploads.txt .
ARG PYPI_INDEX_URL
RUN --mount=type=secret,id=host_ca \
    if [ -f /run/secrets/host_ca ]; then export PIP_CERT=/run/secrets/host_ca; fi; \
    pip install ${PYPI_INDEX_URL:+--index-url "$PYPI_INDEX_URL"} --no-cache-dir -r requirements-uploads.txt
COPY --from=topic-encoder /opt/topic-packages /opt/topic-packages
COPY --from=topic-encoder /opt/topic-model /opt/topic-model
ENV TOKENIZERS_PARALLELISM=false
USER gateway
