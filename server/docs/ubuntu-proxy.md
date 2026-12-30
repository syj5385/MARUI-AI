# Ubuntu, proxies and backend containers

## Installation

Use the normal setup procedure on macOS or Ubuntu. Leave the optional variables unset on direct networks. No OS selector is required. On Linux, setup detects the local Docker socket group and AppArmor. Keep the existing Codex and Gateway profiles. Use Docker Engine with Compose v2 and BuildKit.

When Docker uses AppArmor, both setup and repair select the Gateway profile from `/usr/sbin/apparmor_parser --version`. On Ubuntu 22.04 with AppArmor 3.0.4, the installer generates a temporary ABI 3.0 profile without the unsupported `userns,` declaration. AppArmor 4.x retains the ABI 4.0 profile. Both paths validate the candidate before replacing the installed Gateway profile. Unknown versions stop installation. Keep the tracked profile unchanged. After changing parser versions, run setup again or use `python3 scripts/gateway_apparmor.py --apply` on a running installation during a maintenance window.

1. Run `./setup.sh` in `server/`. This preserves existing host files. On an existing installation compare `compose.example.yaml` against the local `compose.yaml` and merge the new build args and runner settings if you need mirrors. Preserve local ports, certificates, volumes and service names. The standard Mac installation needs no configuration change.
2. Configure host Docker and BuildKit trust and proxy access before the first build. Pulls and remote Dockerfile ADD requests run outside image build steps. If your administrator provides a Docker Hub pull-through cache, merge its URL into the daemon's `registry-mirrors` list. Coordinate any daemon restart with other workloads. Path-based registries can use `IMAGE_PREFIX` instead. Include the required namespace and trailing slash, for example `mirror.example/dockerhub/library/`. Set `CADDY_IMAGE` to the complete image name including its tag. Keep locally built runner image names unchanged.
3. Set only the necessary values from `.env.example`. Use public endpoints without embedded credentials. Never put a private key, password or token in build arguments or the shared settings. Use host-managed registry credentials and a credential-free internal package mirror. Install the corporate root on Ubuntu and refresh the system bundle before enabling TLS inspection.
4. For TLS inspection, add `compose.proxy.yaml` to the single existing `COMPOSE_FILE` list. Keep any HTTP, FCM and AppArmor overlays. For Antigravity add both its service and proxy overlays. Set `ANTIGRAVITY_OWNER_ID` only for the legacy owner grant. Examples for AppArmor hosts follow.

```dotenv
COMPOSE_FILE=compose.yaml:compose.proxy.yaml:compose.apparmor.yaml
HOST_CA_BUNDLE=/etc/ssl/certs/ca-certificates.crt
```

```dotenv
COMPOSE_FILE=compose.yaml:compose.antigravity.yaml:compose.proxy.yaml:compose.antigravity.proxy.yaml:compose.apparmor.yaml
```

5. Check `docker compose config --services`, then run `docker compose up -d --build --wait` for a new installation. Check `docker compose ps -a`. When no key grants Codex, use `docker compose run --rm --no-deps codex codex login --device-auth` to authenticate against the shared Codex volume. Do not create a dummy key to keep the worker running. Use the documented host-side rollback and retention procedure for upgrades.

## LAN access

The standard HTTPS setup publishes only on loopback. To serve a trusted LAN, set the host's actual interface IPv4 address in `.env`, for example `GATEWAY_HTTP_BIND=192.168.1.10`. The same setting controls the optional direct HTTP port. Prefer HTTPS. Restrict access to trusted clients at the network boundary.

On an existing installation, setup preserves local files. Merge the Caddy environment and port mapping from `compose.example.yaml` into `compose.yaml` and the site addresses and default SNI from `Caddyfile.example` into `Caddyfile`. Preserve any custom certificate paths and access rules. Recreate Caddy with `docker compose up -d --no-deps --force-recreate caddy`. Use the network wrapper if operator overrides are active.

The Docker binding selects the listening interface. Binding to a specific LAN IP does not publish the port on loopback. Caddy separately matches the request host. The template accepts localhost and the selected IP, uses that IP for clients without SNI, and obtains certificates from its internal CA. For a wildcard bind or NAT, set `GATEWAY_HTTPS_HOST` to the concrete IPv4 address clients use. A wildcard bind exposes all host interfaces. Clients must trust the issuing CA and the certificate must cover the requested address. Caddy bypasses forward proxies for `gateway,localhost,127.0.0.1`.

## Network scope

- Set `GATEWAY_HTTP_PROXY` and `GATEWAY_HTTPS_PROXY` for an explicit proxy. Leave both empty for transparent inspection. Keep loopback and internal service names in `GATEWAY_NO_PROXY`. Caddy connects directly to Gateway. Keep the default loopback bind. Check the observed client IP against any custom allowlist before changing it. Incoming Caddy trust is independent of outbound proxy trust.
- Use a complete public PEM bundle readable by the service account. The proxy overlays mount it read-only and use a BuildKit secret for package downloads. The Ubuntu image intentionally copies this public trust bundle into its filesystem. Increment `RUNNER_CA_REVISION` on rotation and rebuild. Existing persistent Ubuntu disks and cached dependency images retain their original trust and APT files. Update those environments separately without erasing user work.
- Use `PYPI_INDEX_URL` with a simple index and `NPM_REGISTRY_URL` with the npm endpoint. `DEBIAN_MIRROR_URL` replaces the Debian archive base, with the security archive at the same base plus `-security`. `UBUNTU_MIRROR_URL` must serve the Ubuntu suites for the target architecture. Provide roots without a trailing slash for APT and assets.
- The topic mirror must serve the pinned E5 tokenizer and `onnx/model_quantized.onnx`. Antigravity must serve the original architecture-specific archives under `linux-x64/` and `linux-arm/`. Checksums remain mandatory. Ensure the builder trusts the model mirror even if containers already trust it.
- Runner proxy endpoints use separate `KEY_RUNNER_HTTP_PROXY`, `KEY_RUNNER_HTTPS_PROXY` and `KEY_RUNNER_NO_PROXY` values. The operator screen can override both proxy URLs for all keys. Existing network grants, approval checks and isolated jobs still apply. Public web research validates every target and redirect locally. Explicit proxies must accept CONNECT to validated public IPs with the original TLS hostname. Internal MCP and local sockets stay direct.

## Operator changes after installation

Open **설정 → 일반 설정 → 프록시 및 패키지 저장소** on the web or Android native app with an operator key. The four optional public addresses are shared by the server. Docker accepts a host and path prefix including the official image namespace. Clear a field to restore its deployment default. The Gateway stores these overrides in its data volume. Never enter credentials. Only a trusted operator should select package and image sources.

After saving, the controller uses the new values for subsequent Ubuntu SSH commands, direct network jobs and approved package builds. Already cached packages, running jobs and the host daemon are unchanged. For image builds and service proxy changes, run the following from the host while the Gateway is running. Review the resulting service list before deploying.

```sh
python3 -m scripts.network_compose -- config --services
python3 -m scripts.network_compose -- up -d --build --wait
```

The wrapper reads the running Gateway's public settings, validates them on the host and generates a temporary Compose override. It does not edit host configuration. Plain Docker Compose reads only the local deployment files. If Gateway is down, use the original host configuration to recover first. The deployment script reads the same overrides for the services being deployed. Linux defaults to local Compose file selection. On macOS keep the existing deployment list or set `MARUI_COMPOSE_FILES=auto` to follow the project environment.

## Worker lifecycle

Issuing, editing or deleting a key reconciles the union of enabled grants, including operator keys and any configured Antigravity owner. The controller targets only existing Codex, Claude and Antigravity service containers in its own Compose project. It never removes their volumes. Finish active conversations before removing the last grant. Other keys keep shared workers running.

Compose may start all installed workers during initial health checks. Gateway requests enabled workers immediately and allows a 40-second startup grace period before periodic stops. Key saves apply immediately. The controller retries on the next synchronization, normally every ten seconds. A saved permission does not guarantee a healthy worker or a logged-in account. Check the key page warning, `docker compose ps -a`, service logs and a real conversation. A missing optional worker requires provisioning its overlay. Gateway-only installations without Runner Controller cannot manage containers.

## Verification

Use Python 3.12 for parity with the images. The project minimum remains Python 3.11. Install the test-only dependencies pytest, pytest-asyncio, httpx and openai in a disposable environment with both requirements files and run `python -m pytest -q` from a clean checkout. Check the standard, HTTP, AppArmor and optional backend Compose combinations separately. Test login, chat, push and approved runner downloads on the target network before production rollout.

## Branch verification record (2026-12-30 KST)

- Docker Desktop built all seven images with blank settings and via the deployment verification path. The proxy overlays built with a public CA bundle and explicit upstream registry addresses. Verified the runner bundle and sshd SetEnv parsing. Five Compose combinations preserved optional services, runner contexts and AppArmor profiles. Caddy returned a verified HTTPS health response.
- Two isolated projects used a controller restricted to the worker endpoint for the live lifecycle tests. Checked the key console and admin API, shared grants, switching among all three workers, last-key removal and Codex sandbox verification after restart. Validated operator overrides through Compose configuration and reset. No production data or login credentials were used.
- Checked web settings at 390 and 1280 pixels, operator and non-operator visibility, save and reload. Android SettingsParityTest and the debug APK build passed. No Android release was signed or deployed.
- The Python 3.12 suite passed 977 tests and identified two Claude fixture PATH failures. The corrected fixtures passed in a 58-test follow-up covering the new settings and key lifecycle, private worker transport, default, custom and empty key instructions, token rotation and existing-session prompts. The complete suite was not rerun after the fix. Local macOS socket tests passed outside the filesystem sandbox. The untracked legacy ledger test is outside this checkout's test suite.
- Reviewed the shared SYSTEM policy, tool development guidance, Ubuntu shell description and bootstrap flow. No changes to user instructions, saved keys or bootstrap documents were needed.
- A corporate TLS proxy, actual internal mirrors, Ubuntu kernel AppArmor enforcement, existing guest disk migration and authenticated model inference remain unverified. No proxy credentials, CA private keys or external notifications were used.
