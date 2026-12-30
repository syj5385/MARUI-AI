ARG IMAGE_PREFIX=
ARG RUNNER_BASE=llm-gateway-key-runner:bounded
FROM ${IMAGE_PREFIX}node:22-bookworm-slim AS node
FROM ${RUNNER_BASE}
USER root
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/npm
RUN ln -sf ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm && node -v && npm -v && python3 -m venv /opt/packages && /opt/packages/bin/python -m pip --version
