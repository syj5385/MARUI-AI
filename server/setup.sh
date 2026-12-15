#!/bin/sh
# Configure a local Docker engine. Never replace existing host settings.
set -eu
cd "$(dirname "$0")"
umask 077
http=0
gateway_only=0
for option in "$@"; do
    case "$option" in
        --http) http=1 ;;
        --gateway-only) gateway_only=1 ;;
        *) echo "Usage: ./setup.sh [--http] [--gateway-only]" >&2; exit 2 ;;
    esac
done
if [ -e .env ] || [ -L .env ]; then
    if grep -q '^COMPOSE_FILE=.*compose[.]http[.]yaml' .env; then
        http=1
    elif [ "$http" = 1 ]; then
        echo "Existing .env preserved. See README.md to switch to direct HTTP." >&2
        exit 1
    fi
fi
docker compose version >/dev/null
docker info >/dev/null
gid=0
apparmor=0
gateway_apparmor=0
if [ "$(uname -s)" = Linux ] && [ -S /var/run/docker.sock ]; then
    gid=$(stat -c '%g' /var/run/docker.sock)
    if docker info --format '{{json .SecurityOptions}}' | grep -q 'name=apparmor'; then
        gateway_apparmor=1
    fi
    if [ "$gateway_only" = 0 ] && [ "$gateway_apparmor" = 1 ]; then
        echo "Installing AppArmor profiles for runner setup helpers only."
        if [ "$(id -u)" = 0 ]; then
            install -m 0644 runtime/marui-runner-mount /etc/apparmor.d/marui-runner-mount
            /usr/sbin/apparmor_parser -r /etc/apparmor.d/marui-runner-mount
        else
            sudo install -m 0644 runtime/marui-runner-mount /etc/apparmor.d/marui-runner-mount
            sudo /usr/sbin/apparmor_parser -r /etc/apparmor.d/marui-runner-mount
        fi
        apparmor=1
    fi
fi
if [ ! -e .env ] && [ ! -L .env ]; then
    sed -e "s/^DOCKER_SOCKET_GID=.*/DOCKER_SOCKET_GID=$gid/" \
        -e "s/^RUNNER_APPARMOR=.*/RUNNER_APPARMOR=$apparmor/" .env.example > .env
    if [ "$http" = 1 ]; then
        printf '\nCOMPOSE_FILE=compose.yaml:compose.http.yaml\nGATEWAY_HTTP_BIND=127.0.0.1\nGATEWAY_HTTP_PORT=8000\n' >> .env
    fi
elif [ "$apparmor" = 1 ] && ! grep -q '^RUNNER_APPARMOR=1$' .env; then
    echo "Existing .env preserved. For runners set RUNNER_APPARMOR=1 and DOCKER_SOCKET_GID=$gid." >&2
fi
for name in compose.yaml Caddyfile; do
    case "$name" in
        compose.yaml) template=compose.example.yaml ;;
        Caddyfile) template=Caddyfile.example ;;
    esac
    if [ ! -e "$name" ] && [ ! -L "$name" ]; then
        cp "$template" "$name"
    fi
done
if [ "$gateway_apparmor" = 1 ]; then
    echo "Installing the Gateway AppArmor profile and Compose overlay."
    python3 scripts/gateway_apparmor.py
fi
docker compose config --quiet
if [ "$http" = 1 ]; then
    echo "Direct HTTP is unencrypted. Check GATEWAY_HTTP_BIND and GATEWAY_HTTP_PORT in .env before starting."
fi
if [ "$gateway_only" = 1 ]; then
    services=gateway
    if [ "$http" = 0 ]; then services="gateway caddy"; fi
    echo "Start with: docker compose up -d --build --wait $services"
else
    echo 'Start with: docker compose up -d --build --wait'
fi
