FROM node:22-bookworm-slim AS codex
ARG CODEX_VERSION=0.169.1
RUN npm install --global "@openai/codex@${CODEX_VERSION}" && codex --version

FROM python:3.12-slim-bookworm AS topic-encoder
RUN pip install --no-cache-dir --target /opt/topic-packages onnxruntime==1.22.1 tokenizers==0.21.4 numpy==2.2.6
# Versioned public model assets only. No runtime downloads or external inference.
ADD --checksum=sha256:0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39 https://huggingface.co/Xenova/multilingual-e5-small/resolve/761b726dd34fb83930e26aab4e9ac3899aa1fa78/tokenizer.json /opt/topic-model/tokenizer.json
ADD --checksum=sha256:f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193 https://huggingface.co/Xenova/multilingual-e5-small/resolve/761b726dd34fb83930e26aab4e9ac3899aa1fa78/onnx/model_quantized.onnx /opt/topic-model/model_quantized.onnx
RUN chmod 0444 /opt/topic-model/*

FROM python:3.12-slim-bookworm AS base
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
RUN apt-get update && apt-get install -y --no-install-recommends net-tools openssh-client netcat-openbsd && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY codex.toml /etc/gateway/codex.toml
COPY app app
COPY docs/guideline/workspace docs/guideline/workspace
COPY docs/guideline/service docs/guideline/service
COPY scripts scripts
COPY update.md update.md
USER gateway
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--no-proxy-headers", "--no-access-log"]

FROM docker:29-cli AS docker-client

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

FROM node:22-bookworm-slim AS claude-cli
RUN npm install --global @anthropic-ai/claude-code@2.1.354 && claude --version

FROM python:3.12-slim-bookworm AS claude-worker
COPY --from=claude-cli /usr/local/bin/node /usr/local/bin/node
COPY --from=claude-cli /usr/local/lib/node_modules /usr/local/lib/node_modules
COPY --from=claude-cli /usr/local/bin/claude /usr/local/bin/claude
RUN groupadd --gid 10447 gateway && useradd --uid 10447 --gid gateway gateway \
    && install -d -m 0700 -o gateway -g gateway /state/claude /run/marui-claude \
    && install -d -m 0555 /workspace
ENV HOME=/state/claude CLAUDE_CONFIG_DIR=/state/claude/.claude CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1
COPY app/claude_mcp.py /app/claude_mcp.py
COPY --chmod=0755 app/claude_worker.py /app/claude_worker.py
RUN ln -s /app/claude_worker.py /usr/local/bin/marui-claude
WORKDIR /workspace
USER gateway
RUN claude --version
CMD ["python", "-B", "/app/claude_worker.py"]

FROM base AS gateway
USER root
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg libheif-examples util-linux libarchive13 antiword && rm -rf /var/lib/apt/lists/*
COPY requirements-uploads.txt .
RUN pip install --no-cache-dir -r requirements-uploads.txt
COPY --from=topic-encoder /opt/topic-packages /opt/topic-packages
COPY --from=topic-encoder /opt/topic-model /opt/topic-model
ENV TOKENIZERS_PARALLELISM=false
USER gateway
