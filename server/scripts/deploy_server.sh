#!/usr/bin/env bash
set -euo pipefail

# Deploy Marui server services on the local macmini host using the existing
# Docker Compose stack and ops/retain_images.py retention workflow.

REPO_DIR="${MARUI_REPO_DIR:-$HOME/Desktop/LLMServer-production}"
SERVER_DIR="${MARUI_SERVER_DIR:-$REPO_DIR/server}"
DEPLOY_BRANCH="${MARUI_DEPLOY_BRANCH:-main}"
HEALTH_TIMEOUT_SEC="${MARUI_HEALTH_TIMEOUT_SEC:-90}"
RETAIN_KEEP="${MARUI_RETAIN_KEEP:-2}"
SKIP_GIT_PULL="${MARUI_SKIP_GIT_PULL:-0}"

# Load optional host-local overrides (e.g. ~/.config/marui-deploy.env)
DEPLOY_ENV_FILE="${MARUI_DEPLOY_ENV:-$HOME/.config/marui-deploy.env}"
if [[ -f "$DEPLOY_ENV_FILE" ]]; then
  # shellcheck disable=SC1090
  source "$DEPLOY_ENV_FILE"
fi
if [[ -n "${MARUI_CI_DOCKER_CONFIG:-}" ]]; then
  export DOCKER_CONFIG="$MARUI_CI_DOCKER_CONFIG" DOCKER_HOST="$MARUI_CI_DOCKER_HOST"
  unset DOCKER_CONTEXT
fi

# Ensure Homebrew / Docker Desktop binaries are on PATH for non-interactive runner shells
export PATH="/opt/homebrew/bin:/usr/local/bin:/Applications/Docker.app/Contents/Resources/bin:$PATH"

log() {
  printf '[deploy-server] %s\n' "$*"
}

die() {
  printf '[deploy-server] ERROR: %s\n' "$*" >&2
  exit 1
}

usage() {
  cat <<'EOF'
Usage: deploy_server.sh [--services "gateway runner-controller"] [--changed-files-file path]

Options:
  --services LIST            Explicit space-separated compose services to build & deploy.
  --changed-files-file PATH  Newline-separated list of repo-relative changed file paths.
  --skip-git-pull            Skip git fetch/pull in MARUI_REPO_DIR.
  --revision SHA            Build the specified commit from the Actions checkout.
  --build-only              Build separate verification images without restarting services.
  -h, --help                 Show this help message.
EOF
}

EXPLICIT_SERVICES=""
CHANGED_FILES_FILE=""
REVISION=""
BUILD_ONLY=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --services)
      EXPLICIT_SERVICES="${2:-}"
      shift 2
      ;;
    --changed-files-file)
      CHANGED_FILES_FILE="${2:-}"
      shift 2
      ;;
    --skip-git-pull)
      SKIP_GIT_PULL="1"
      shift
      ;;
    --revision)
      [[ $# -ge 2 && "$2" =~ ^[0-9a-f]{40}$ ]] || die "--revision requires a full Git SHA."
      REVISION="$2"
      shift 2
      ;;
    --build-only)
      BUILD_ONLY=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      die "Unknown argument: $1"
      ;;
  esac
done

command -v docker >/dev/null 2>&1 || die "docker command not found in PATH"
command -v python3 >/dev/null 2>&1 || die "python3 command not found in PATH"

# shellcheck disable=SC2206
COMPOSE_ARGS=(${MARUI_COMPOSE_FILES:--f compose.yaml -f compose.antigravity.yaml -f compose.fcm.yaml})

compose() {
  docker compose "${COMPOSE_ARGS[@]}" "$@"
}

build_compose() (
  if [[ -z "$SOURCE_SERVER" ]]; then
    compose build "$@"
    exit
  fi

  local override project=""
  override="$(mktemp "${TMPDIR:-/tmp}/marui-compose.XXXXXX")"
  trap 'rm -f "$override"' EXIT
  if [[ "$BUILD_ONLY" == 1 ]]; then
    project="marui-verify-${override##*.}"
    project="$(printf '%s' "$project" | tr '[:upper:]' '[:lower:]')"
    COMPOSE_ARGS+=(-p "$project")
  fi
  # Keep the host's Compose files and runtime mounts. Redirect only build
  # contexts under server/ to the checked-out Git sources.
  compose config --format json | python3 -c '
import json
import sys
from pathlib import Path

operating, source = (Path(path).resolve() for path in sys.argv[1:3])
project = sys.argv[3]
overrides = {}
for name, service in json.load(sys.stdin)["services"].items():
    build = service.get("build")
    if not build:
        continue
    override = {}
    context = Path(build["context"])
    if context.is_absolute():
        try:
            relative = context.resolve().relative_to(operating)
        except ValueError:
            pass
        else:
            checkout_context = source / relative
            if name == "antigravity" and relative == Path("antigravity"):
                # Verification can still be reading the pre-migration operating overlay.
                checkout_context = source
                override["build"] = {"target": "antigravity-worker"}
            if not checkout_context.is_dir():
                sys.exit(f"Build context missing in checkout: {checkout_context}")
            override.setdefault("build", {})["context"] = str(checkout_context)
    if project and service.get("image"):
        override["image"] = f"{project}-{name}"
    if override:
        overrides[name] = override
json.dump({"services": overrides}, sys.stdout)
' "$SERVER_DIR" "$SOURCE_SERVER" "$project" > "$override"
  COMPOSE_ARGS+=(-f "$override")
  compose build "$@"
)

SOURCE_SERVER=""
if [[ -n "$REVISION" || "$BUILD_ONLY" == 1 ]]; then
  SOURCE_SERVER="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
fi
if [[ -n "$REVISION" ]]; then
  [[ "$(git -C "$SOURCE_SERVER" rev-parse HEAD)" == "$REVISION" ]] || die "Actions checkout does not match $REVISION."
fi

if [[ "$BUILD_ONLY" == 1 ]]; then
  log "Using operating Compose configuration for a verification build."
elif [[ -n "$REVISION" ]]; then
  [[ "$(git -C "$REPO_DIR" branch --show-current)" == "$DEPLOY_BRANCH" ]] || die "Operating repository must be on $DEPLOY_BRANCH."
  [[ -z "$(git -C "$REPO_DIR" status --porcelain --untracked-files=no -- server)" ]] || die "Operating repository has tracked changes under server/."
  git -C "$REPO_DIR" fetch --no-tags "$SOURCE_SERVER/.." "$REVISION"
  git -C "$REPO_DIR" merge --ff-only "$REVISION"
  [[ "$(git -C "$REPO_DIR" rev-parse HEAD)" == "$REVISION" ]] || die "Operating repository is already ahead of $REVISION."
elif [[ "$SKIP_GIT_PULL" != "1" ]]; then
  log "Updating repository in $REPO_DIR ($DEPLOY_BRANCH)..."
  git -C "$REPO_DIR" fetch origin "$DEPLOY_BRANCH"
  CURRENT_BRANCH="$(git -C "$REPO_DIR" rev-parse --abbrev-ref HEAD)"
  if [[ "$CURRENT_BRANCH" != "$DEPLOY_BRANCH" ]]; then
    die "Operating repo is on branch '$CURRENT_BRANCH', expected '$DEPLOY_BRANCH'. Aborting to avoid clobbering local work."
  fi
  git -C "$REPO_DIR" pull --ff-only origin "$DEPLOY_BRANCH"
fi
[[ -d "$SERVER_DIR" ]] || die "Server directory not found: $SERVER_DIR"

if [[ -n "$CHANGED_FILES_FILE" && "$CHANGED_FILES_FILE" != /* ]]; then
  CHANGED_FILES_FILE="$PWD/$CHANGED_FILES_FILE"
fi
cd "$SERVER_DIR"
# The local Mac stack retains its default file list. Other hosts can select their
# .env overlays with MARUI_COMPOSE_FILES=auto, or supply an explicit -f list.
if [[ "${MARUI_COMPOSE_FILES:-}" == auto || ( -z "${MARUI_COMPOSE_FILES:-}" && "$(uname -s)" == Linux ) ]]; then
  files="$(docker compose config --environment | sed -n 's/^COMPOSE_FILE=//p')"
  IFS=: read -ra selected <<< "${files:-compose.yaml}"
  COMPOSE_ARGS=()
  for file in "${selected[@]}"; do COMPOSE_ARGS+=(-f "$file"); done
  if [[ -z "$files" && -f compose.override.yaml ]]; then COMPOSE_ARGS+=(-f compose.override.yaml); fi
fi
services="$(compose config --services)"
network_override="$(mktemp "${TMPDIR:-/tmp}/marui-network.XXXXXX")"
trap 'rm -f "$network_override"' EXIT
if [[ -n "$SOURCE_SERVER" ]]; then
  PYTHONPATH="$SOURCE_SERVER" python3 "$SOURCE_SERVER/scripts/network_compose.py" "${COMPOSE_ARGS[@]}" > "$network_override"
else
  python3 -m scripts.network_compose "${COMPOSE_ARGS[@]}" > "$network_override"
fi
COMPOSE_ARGS+=(-f "$network_override")

# Determine which compose services need rebuild/redeploy
BUILD_SERVICES=()
UP_SERVICES=()
RETAIN_SERVICES=()

add_unique() {
  local arr_name="$1"
  local value="$2"
  if ! grep -Fxq "$value" <<< "$services"; then return 0; fi
  local count existing i
  eval "count=\${#${arr_name}[@]}"
  i=0
  while (( i < count )); do
    eval "existing=\"\${${arr_name}[$i]}\""
    if [[ "$existing" == "$value" ]]; then
      return 0
    fi
    i=$((i + 1))
  done
  eval "${arr_name}+=(\"\$value\")"
}

is_retainable_service() {
  case "$1" in
    gateway|runner-controller|codex|claude|antigravity) return 0 ;;
    *) return 1 ;;
  esac
}

if [[ -n "$EXPLICIT_SERVICES" ]]; then
  for svc in $EXPLICIT_SERVICES; do
    add_unique BUILD_SERVICES "$svc"
    add_unique UP_SERVICES "$svc"
    if is_retainable_service "$svc"; then
      add_unique RETAIN_SERVICES "$svc"
    fi
  done
elif [[ -n "$CHANGED_FILES_FILE" && -f "$CHANGED_FILES_FILE" ]]; then
  while IFS= read -r file; do
    [[ -z "$file" ]] && continue
    case "$file" in
      server/MaruiAndroidNative/*)
        # Handled by Android APK workflow
        ;;
      server/antigravity/*|server/compose.antigravity*.yaml)
        add_unique BUILD_SERVICES "antigravity"
        add_unique UP_SERVICES "antigravity"
        add_unique RETAIN_SERVICES "antigravity"
        add_unique BUILD_SERVICES "gateway"
        add_unique UP_SERVICES "gateway"
        add_unique RETAIN_SERVICES "gateway"
        ;;
      server/runtime/key-runner/*|server/ops/Tool.Dockerfile)
        add_unique BUILD_SERVICES "runner-image"
        add_unique BUILD_SERVICES "tool-image"
        add_unique BUILD_SERVICES "runner-controller"
        add_unique UP_SERVICES "runner-image"
        add_unique UP_SERVICES "tool-image"
        add_unique UP_SERVICES "runner-controller"
        add_unique RETAIN_SERVICES "runner-controller"
        ;;
      server/app/backend_lifecycle.py|server/app/network_settings.py|server/app/tool_packages.py|server/app/tool_controller.py|server/app/*runner*)
        add_unique BUILD_SERVICES "runner-controller"
        add_unique UP_SERVICES "runner-controller"
        add_unique RETAIN_SERVICES "runner-controller"
        add_unique BUILD_SERVICES "gateway"
        add_unique UP_SERVICES "gateway"
        add_unique RETAIN_SERVICES "gateway"
        ;;
      server/app/codex_worker.py|server/codex.toml)
        add_unique BUILD_SERVICES "codex"
        add_unique UP_SERVICES "codex"
        add_unique RETAIN_SERVICES "codex"
        add_unique BUILD_SERVICES "gateway"
        add_unique UP_SERVICES "gateway"
        add_unique RETAIN_SERVICES "gateway"
        ;;
      server/app/claude_worker.py|server/app/claude_mcp.py|server/app/claude_models.py)
        add_unique BUILD_SERVICES "claude"
        add_unique UP_SERVICES "claude"
        add_unique RETAIN_SERVICES "claude"
        add_unique BUILD_SERVICES "gateway"
        add_unique UP_SERVICES "gateway"
        add_unique RETAIN_SERVICES "gateway"
        ;;
      server/Dockerfile|server/requirements.txt|server/compose.proxy.yaml|server/.dockerignore)
        for svc in gateway runner-controller codex claude antigravity; do
          add_unique BUILD_SERVICES "$svc"
          add_unique UP_SERVICES "$svc"
          add_unique RETAIN_SERVICES "$svc"
        done
        ;;
      server/app/*|server/docs/guideline/*|server/scripts/*|server/update.md|server/requirements-uploads.txt|server/compose.fcm.yaml|server/compose.yaml|server/compose.example.yaml)
        add_unique BUILD_SERVICES "gateway"
        add_unique UP_SERVICES "gateway"
        add_unique RETAIN_SERVICES "gateway"
        ;;
    esac
  done < "$CHANGED_FILES_FILE"
else
  # Default fallback: deploy gateway
  add_unique BUILD_SERVICES "gateway"
  add_unique UP_SERVICES "gateway"
  add_unique RETAIN_SERVICES "gateway"
fi

if [[ ${#BUILD_SERVICES[@]} -eq 0 ]]; then
  log "No deployable server services affected by changed files. Skipping server deploy."
  exit 0
fi

log "Target build services: ${BUILD_SERVICES[*]}"
if [[ "$BUILD_ONLY" == 1 ]]; then
  build_compose "${BUILD_SERVICES[@]}"
  log "Verification image build completed."
  exit 0
fi
if [[ ${#RETAIN_SERVICES[@]} -gt 0 ]]; then
  log "Target retain services: ${RETAIN_SERVICES[*]}"
else
  log "Target retain services: (none)"
fi

# Step 1: Tag currently running verified images for rollback before building
if [[ ${#RETAIN_SERVICES[@]} -gt 0 ]]; then
  log "Saving current rollback tags via ops/retain_images.py..."
  if ! python3 ops/retain_images.py --save-current "${RETAIN_SERVICES[@]}"; then
    log "WARNING: retain_images.py --save-current failed (service may not be running yet). Continuing with build."
  fi
fi

# Step 2: Build target services
log "Building services: ${BUILD_SERVICES[*]}"
build_compose "${BUILD_SERVICES[@]}"

# Step 3: Recreate/start target services
log "Starting updated services: ${UP_SERVICES[*]}"
HAS_INIT_IMAGE=0
for svc in "${UP_SERVICES[@]}"; do
  if [[ "$svc" == "runner-image" || "$svc" == "tool-image" ]]; then
    HAS_INIT_IMAGE=1
  fi
done

if [[ "$HAS_INIT_IMAGE" == "1" ]]; then
  compose up -d --no-build "${UP_SERVICES[@]}"
else
  compose up -d --no-build --no-deps "${UP_SERVICES[@]}"
fi

# Step 4: Wait for healthchecks on deployed retainable services
wait_for_container() {
  local svc="$1"
  local container="llm-gateway-${svc}-1"
  local deadline=$((SECONDS + HEALTH_TIMEOUT_SEC))
  log "Waiting for $container to become healthy/running (timeout ${HEALTH_TIMEOUT_SEC}s)..."
  while (( SECONDS < deadline )); do
    local status
    status="$(docker inspect --format '{{.State.Running}} {{if .State.Health}}{{.State.Health.Status}}{{else}}running{{end}}' "$container" 2>/dev/null || true)"
    case "$status" in
      "true healthy"|"true running")
        log "$container is ready ($status)."
        return 0
        ;;
      "false "*)
        if [[ "$svc" =~ ^(codex|claude|antigravity)$ ]] &&
          compose exec -T gateway python -m app.backend_lifecycle "$svc"; then
          log "$container is intentionally stopped by key policy."
          return 0
        fi
        ;;
      *" unhealthy")
        log "Current state of $container: $status"
        ;;
    esac
    sleep 3
  done
  docker logs --tail 50 "$container" 2>&1 || true
  die "Timed out waiting for $container to become ready."
}

if [[ ${#RETAIN_SERVICES[@]} -gt 0 ]]; then
  for svc in "${RETAIN_SERVICES[@]}"; do
    wait_for_container "$svc"
  done

  # Extra HTTP /health check inside gateway container when gateway was deployed
  for svc in "${RETAIN_SERVICES[@]}"; do
    if [[ "$svc" == "gateway" ]]; then
      log "Verifying gateway /health endpoint inside container..."
      docker exec llm-gateway-gateway-1 python -c "import urllib.request; r = urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=5); assert r.status == 200"
      log "Gateway /health check passed."
    fi
  done
fi

# Step 5: Prune old versions & trim BuildKit cache only after verification succeeds
if [[ ${#RETAIN_SERVICES[@]} -gt 0 ]]; then
  log "Cleaning up old images via ops/retain_images.py..."
  if ! python3 ops/retain_images.py --apply --keep "$RETAIN_KEEP" "${RETAIN_SERVICES[@]}"; then
    log "WARNING: Image cleanup failed after the deployment passed its health checks."
  fi
fi

log "Server deployment completed successfully."
