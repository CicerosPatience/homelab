---
name: migrate-or-add-service
description: >-
  Use this skill when the user wants to migrate an existing Portainer Docker
  stack into src/<service>/docker-compose.yml or add a new self-hosted service
  (docker-compose.yml and Caddyfile) to this homelab repository.
---

# Migrate or Add Service

Follow this procedure when migrating a stack from Portainer into `src/<service>/` or adding a new service from scratch.

## Steps

### 1. Determine Mode (Migrate vs. New Service)
- Check whether `src/<service>/` already exists (see the unmigrated list in `AGENTS.md` and the `Portainer only` rows in `README.md`).
- **If migrating an existing Portainer stack:**
  - Read `src/<service>/Caddyfile` first to extract the already-assigned host port(s) on `{env.CLUSTER_IP}` and subdomain(s) on `{env.DOMAIN_NAME}`.
- **If adding a new service:**
  - Check `README.md` and `src/` to choose an unused host port on `{env.CLUSTER_IP}` and an unused subdomain on `{env.DOMAIN_NAME}`.

### 2. Write `src/<service>/docker-compose.yml`
Start from [docker-compose.yml.tmpl](./resources/docker-compose.yml.tmpl) (or refactor the user-provided Portainer YAML):
- **Parameterize everything sensitive or host-specific:** Strip hardcoded passwords, tokens, API keys, private LAN IPs, real domains, and absolute host paths. Replace with `${VAR}` placeholders (`${APPDATA_LOCATION}`, `${MEDIA_LOCATION}`, `${DOMAIN_NAME}`, `${TZ}`, `${PUID}`, `${PGID}`, and service-specific secrets).
- **Avoid YAML 1.1 port parsing traps:** Quote any port mapping where the container port is under `60` (e.g., `"2222:22"`).
- **Apply hardening defaults:**
  - Prefer a pinned image tag over `:latest` where practical.
  - Set `container_name` explicitly.
  - Include `security_opt: ["no-new-privileges:true"]` unless the container requires elevated privileges or Docker socket access.
  - Add a `healthcheck` where practical.
  - Set `restart: unless-stopped` or `restart: on-failure:5`.
- **Match proxy ports:** Ensure the host port in `ports:` (or `network_mode: host`) matches the port targeted in `src/<service>/Caddyfile`.

### 3. Create or Verify `src/<service>/Caddyfile`
- **When migrating an existing service:** Leave its working `Caddyfile` unchanged unless the host port changed or the user explicitly asks to update it.
- **When adding a new service (or updating on request):** Use [Caddyfile.tmpl](./resources/Caddyfile.tmpl):
  - Use `<subdomain>.{env.DOMAIN_NAME}` and `reverse_proxy {env.CLUSTER_IP}:<host_port>`.
  - Include `encode gzip`, standard security headers (`Strict-Transport-Security`, `X-Content-Type-Options`, `X-Frame-Options` — skip or relax `X-Frame-Options` to `SAMEORIGIN` if the app requires iframes), and the Cloudflare DNS-01 `tls` block.
  - Format with 4-space indentation and end with a trailing newline.

### 4. Update Repository Registries
- **`README.md`:** Update the **Docker Services** table (flip `Portainer only` to `Migrated` and note any extra non-HTTP ports, or insert a new row in alphabetical order).
- **`AGENTS.md`:** If you migrated one of the unmigrated services listed under `Migration in progress`, remove it from that list.

### 5. Validate Locally
Run the validation script and confirm it exits `0` with no errors:

```bash
python3 scripts/validate.py
```

### 6. Report Portainer & Caddy Env Var Checklist
End your response with a clear checklist (reporting variable **names only** — never echo secret values such as passwords, tokens, or API keys from user-provided Portainer exports):
- **Portainer Stack Environment Variables:** Split into shared variables (already in `.env.example`, e.g., `APPDATA_LOCATION`, `DOMAIN_NAME`, `TZ`) vs. **service-specific secrets/variables** the user must set in the Portainer stack UI before deploying.
- **Caddy LXC Updates:** Note whether `src/<service>/Caddyfile` is new or changed and needs to be synced/reloaded on the Caddy LXC.
