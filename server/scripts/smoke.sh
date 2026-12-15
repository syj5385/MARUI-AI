#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
url=https://localhost:5447
ca=../../Container/_shared/certs/caddy-root-ca.crt
curl --silent --show-error --fail --cacert "$ca" "$url/health"
printf '\n'
if [ -n "${GATEWAY_KEY:-}" ]; then
    curl --silent --show-error --fail --cacert "$ca" -H "Authorization: Bearer $GATEWAY_KEY" "$url/v1/capabilities"
    printf '\n'
fi
