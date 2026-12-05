# Homelab Repository — Agent Instructions

## Overview & Current Architecture

This repository defines Andrew's homelab infrastructure. **`src/` is the active source of truth.**

- **Hypervisor:** Proxmox VE
- **Docker LXC:** Runs **Portainer**, which pulls stack definitions (`docker-compose.yml`) from this repository. Environment variables and secrets are configured in Portainer — never committed to git.
- **Caddy LXC:** Runs **Caddy** on the same Proxmox host as the reverse proxy, using per-service `Caddyfile` definitions from `src/` with Cloudflare DNS-01 TLS.
- **Migration in progress:** Docker stacks were originally created manually in Portainer and are actively being migrated into `src/<service>/docker-compose.yml`. Because of this:
  - Some Docker service folders currently contain **only a `Caddyfile`** (not yet migrated from Portainer): `ollama`, `omnitools`, `portainer`, `searxng`.
  - Other **`Caddyfile`-only** folders proxy external / non-Docker infrastructure: `proxmox`, `proxmox-backup`, `synology`, `technitium_dns`, `wireguard`.
- **Ansible (`inventory.yml`, `host_vars/`, `playbooks/`, `roles/`, `scripts/`):**
  - `zeus` (renamed from `zues`) is actively managed as an EndeavourOS/Arch Linux workstation via `playbooks/zeus.yml` (`system/arch_*` and `apps/*` roles), supporting both local (`-c local`) and remote SSH execution.
  - Windows Ansible roles (`roles/system/windows_*`, `roles/apps/winget`) and `playbooks/hermes.yml` remain in place for `hermes`, though older Windows/Ubuntu items may still be partially stale.

## Repository Layout

```text
src/<service>/
  docker-compose.yml   # Portainer stack definition (for migrated Docker services)
  Caddyfile            # Caddy reverse proxy block for this service
host_vars/             # Host-specific Ansible variables (e.g., zeus.yml)
playbooks/             # Ansible playbooks (zeus.yml, hermes.yml)
roles/                 # Ansible roles (system/arch_*, system/windows_*, apps/*)
scripts/               # Validation and bootstrap scripts (Arch, Ubuntu, Windows)
inventory.yml          # Ansible inventory (linux & windows groups)
requirements.yml       # Ansible Galaxy collections
ansible.cfg            # Ansible configuration
```

## Conventions for `src/` Services

### `docker-compose.yml`
- **No hardcoded secrets or host paths:** Parameterize secrets, credentials, domains, and host paths with `${VAR}` so Portainer injects them at deploy time.
- **Standard shared environment variables:**
  - `${APPDATA_LOCATION}` — persistent application config and database volumes (e.g., `${APPDATA_LOCATION}/<service>/data:...`)
  - `${MEDIA_LOCATION}` — shared media library path (used by media services like `plex`, `audiobookshelf`, `navidrome`, `romm`)
  - `${DOMAIN_NAME}` — base domain name (note: a few existing compose files use `${DOMAIN}`; prefer `${DOMAIN_NAME}` for new/migrated stacks to stay consistent with Caddyfiles)
  - `${TZ}`, `${PUID}`, `${PGID}` — timezone and user/group IDs when supported by the image
- **Hardening & reliability (for new or migrated stacks):**
  - Prefer pinned image versions over `:latest` where reasonable.
  - Set `container_name` explicitly.
  - Include `security_opt: ["no-new-privileges:true"]` unless the container requires elevated privileges.
  - Add a `healthcheck` where practical.
  - Use `restart: unless-stopped` or `restart: on-failure:5`.
- **Port allocation:** All Docker services share `{env.CLUSTER_IP}`. Before choosing a host port in `ports:`, scan `src/*/docker-compose.yml` and `src/*/Caddyfile` to avoid port collisions.

### `Caddyfile`
- **Hostnames:** Always use `<subdomain>.{env.DOMAIN_NAME}` (check existing `src/*/Caddyfile` to avoid subdomain collisions).
- **Upstream targets:**
  - Docker LXC services: `{env.CLUSTER_IP}:<host_port>`
  - External infrastructure: `{env.PROXMOX_IP}`, `{env.PBS_IP}`, `{env.NAS_IP}`, `{env.TECHNITIUM_DNS_IP}`, `{env.WIREGUARD_IP}`
- **TLS & headers:**
  - Always include Cloudflare DNS TLS:
    ```caddyfile
    tls {
        dns cloudflare {env.CLOUDFLARE_API_TOKEN}
    }
    ```
  - Include `encode gzip` and standard security headers (`Strict-Transport-Security`, `X-Content-Type-Options`, `X-Frame-Options`) unless the upstream app breaks with them (e.g., iframe requirements).
- **Formatting:** Use 4-space indentation and end files with a trailing newline.

## Guardrails & Verification

- **Never commit secrets:** Do not commit real API tokens, passwords, private LAN IPs, or personal domain names. Always use `${VAR}` in Compose and `{env.VAR}` in Caddyfiles.
- **Report required env vars:** Whenever you add or update a `docker-compose.yml` or `Caddyfile`, list any new or changed environment variables in your response so they can be added in Portainer or the Caddy LXC.
- **Check for conflicts:** Verify no host port or subdomain collides with existing entries in `src/`.
- **Run validation after `src/` edits:** After any changes to `src/`, run `python3 scripts/validate.py` and ensure it passes before finishing.
- **Conventional Commit PR titles:** PRs are squash-merged into `main`, so every PR title must follow `<type>[optional (<scope>)][optional !]: <description>` (allowed types: `feat`, `fix`, `chore`, `docs`, `refactor`, `ci`, `build`, `perf`, `style`, `test`, `revert`). Use the `src/<service>/` directory name as scope for single-service PRs (or concise areas like `ci`, `scripts`, `docs`, `ansible`, `deps`; omit when spanning unrelated areas), add `!` before `:` for breaking changes requiring manual operator action, use an imperative lowercase description with no trailing period, and keep the title <= 72 characters. Enforced in CI via `.github/workflows/pr-title.yml` (`scripts/validate_pr_title.py`).
- **Do not run live infra changes:** Never execute `ansible-playbook` or remote deployment commands against homelab hosts without explicit user confirmation (and prefer `--syntax-check` / `--check --diff` first when working on Ansible).
