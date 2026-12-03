# Homelab

Infrastructure-as-code repository for Andrew's homelab. **`src/` is the active source of truth.**

## Architecture Overview

- **Hypervisor:** Proxmox VE
- **Docker LXC (`{env.CLUSTER_IP}`):** Runs **Portainer**, which pulls `docker-compose.yml` stacks from `src/` and injects environment variables and secrets at deploy time (never committed to git).
- **Caddy LXC:** Runs **Caddy** on the same Proxmox host as the reverse proxy, using per-service `Caddyfile` blocks from `src/` with Cloudflare DNS-01 TLS.
- **External Infrastructure:** Proxmox VE, Proxmox Backup Server, Synology NAS, Technitium DNS, and WireGuard Dashboard are proxied through Caddy using dedicated host IP environment variables.

## Service Registry

### Docker Services (`{env.CLUSTER_IP}`)

| Service | Subdomain(s) | Host Port(s) (`CLUSTER_IP`) | Status |
| :--- | :--- | :--- | :--- |
| [`actual_budget`](src/actual_budget/) | `budget` | `8304` (`${EXPOSE_PORT}`) | Migrated |
| [`adventurelog`](src/adventurelog/) | `adventurelog` | `9866` (`${FRONTEND_EXPOSED_PORT}`), `8669` (`${BACKEND_EXPOSED_PORT}`) | Migrated |
| [`audiobookshelf`](src/audiobookshelf/) | `audiobookshelf` | `13378` (`${EXPOSE_PORT}`) | Migrated |
| [`authentik`](src/authentik/) | `auth` | `7080` (`${EXPOSE_PORT}`) | Migrated |
| [`devtools`](src/devtools/) | `devtools` | `5020` | Portainer only |
| [`feishin`](src/feishin/) | `music` | `47079` | Migrated |
| [`forgejo`](src/forgejo/) | `forge` | `3053` (HTTP), `2222` (SSH) | Migrated |
| [`home_assistant`](src/home_assistant/) | `homeassistant` | `8123` (`network_mode: host`) | Migrated |
| [`immich`](src/immich/) | `photos` | `2283` | Portainer only |
| [`karakeep`](src/karakeep/) | `karakeep` | `3022` | Portainer only |
| [`mealie`](src/mealie/) | `mealie` | `9925` | Portainer only |
| [`memos`](src/memos/) | `memos` | `5230` | Migrated |
| [`navidrome`](src/navidrome/) | `navidrome` | `26856` | Migrated |
| [`ntfy`](src/ntfy/) | `ntfy` | `3017` | Migrated |
| [`ollama`](src/ollama/) | `ollama`, `api.ollama` | `8271`, `11434` | Portainer only |
| [`omnitools`](src/omnitools/) | `omnitools` | `5021` | Portainer only |
| [`paperless`](src/paperless/) | `paperless` | `13068` | Migrated |
| [`plex`](src/plex/) | `plex` | `32400` (`network_mode: host`) | Migrated |
| [`portainer`](src/portainer/) | `portainer`, `whoami.portainer` | `9443`, `2001` | Portainer only |
| [`romm`](src/romm/) | `romm` | `7456` | Migrated |
| [`rustdesk`](src/rustdesk/) | `rustdesk` | `21115–21119` (TCP), `21116` (UDP) | Migrated |
| [`searxng`](src/searxng/) | `search` | `5147` | Portainer only |
| [`syncthing`](src/syncthing/) | `sync` | `8384` (`network_mode: host`) | Migrated |
| [`uptime-kuma`](src/uptime-kuma/) | `uptimekuma`, `status` | `3001` | Migrated |
| [`vaultwarden`](src/vaultwarden/) | `vaultwarden` | `4258` | Migrated |

### External Infrastructure

| Service | Subdomain | Target |
| :--- | :--- | :--- |
| [`proxmox`](src/proxmox/) | `proxmox` | `{env.PROXMOX_IP}:8006` |
| [`proxmox-backup`](src/proxmox-backup/) | `pbs` | `{env.PBS_IP}:8007` |
| [`synology`](src/synology/) | `dsm` | `{env.NAS_IP}:5001` |
| [`technitium_dns`](src/technitium_dns/) | `dns` | `{env.TECHNITIUM_DNS_IP}:5380` |
| [`wireguard`](src/wireguard/) | `vpndash` | `{env.WIREGUARD_IP}:10086` |

## Repository Layout

```text
src/<service>/
  docker-compose.yml   # Portainer stack definition (migrated Docker services)
  Caddyfile            # Caddy reverse proxy block for this service
scripts/
  validate.py          # Local validation for src/ (YAML, ports, Caddyfiles, secrets)
  validate_pr_title.py # Conventional Commit PR title validator
  *.sh / *.ps1         # Bootstrap scripts
playbooks/             # Legacy Ansible playbooks (may be stale)
roles/                 # Legacy Ansible roles (may be stale)
inventory.yml          # Legacy Ansible inventory (may be stale)
AGENTS.md              # Repository conventions and guardrails for AI agents
```

See [`.env.example`](.env.example) for the shared environment variables used by Caddy and Portainer.

## Validation

Run the local validation suite before opening a PR (also enforced via GitHub Actions in [`.github/workflows/validate.yml`](.github/workflows/validate.yml)):

```bash
python3 scripts/validate.py
```
