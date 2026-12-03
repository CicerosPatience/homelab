#!/usr/bin/env python3
"""Validate homelab service definitions under src/.

Checks:
  1. Compose YAML & structure (src/*/docker-compose.yml), including YAML 1.1
     sexagesimal integer traps in ports (e.g. unquoted 2222:22 -> 133342).
  2. Cross-service host port collisions across src/*/docker-compose.yml and
     src/*/Caddyfile ({env.CLUSTER_IP}:<port>).
  3. Caddyfile brace balance, duplicate hostnames, {env.DOMAIN_NAME} usage,
     and Cloudflare DNS TLS configuration.
  4. Basic secret and RFC1918 private IP guard across src/.

Legacy Ansible files (inventory.yml, playbooks/, roles/) are intentionally
skipped.
"""

from __future__ import annotations

import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = REPO_ROOT / "src"

OCTET = r"(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)"
RFC1918_RE = re.compile(
    rf"(?<![0-9.])("
    rf"10\.{OCTET}\.{OCTET}\.{OCTET}|"
    rf"192\.168\.{OCTET}\.{OCTET}|"
    rf"172\.(?:1[6-9]|2\d|3[0-1])\.{OCTET}\.{OCTET}"
    rf")(?![0-9.])"
)

CLUSTER_PORT_RE = re.compile(r"\{env\.CLUSTER_IP\}:(\d+)")
CLOUDFLARE_TLS_RE = re.compile(r"\bdns\s+cloudflare\s+\{env\.CLOUDFLARE_API_TOKEN\}")
ENV_ASSIGN_RE = re.compile(r"^\s*(?:-\s*)?([A-Za-z_][A-Za-z0-9_]*)\s*[:=]\s*(.+?)\s*$")
SECRET_KEY_RE = re.compile(r"(?:PASSWORD|PASSWD|TOKEN|SECRET|API_KEY)", re.IGNORECASE)
NON_SECRET_SUFFIX_RE = re.compile(
    r"_(?:FILE|PATH|DIR|URL|ENABLED|TIMEOUT|EXPIRY|EXPIRE|LENGTH|HEADER|NAME)$",
    re.IGNORECASE,
)
NON_SECRET_BOOL_VALUES = {"true", "false"}
PARAM_VALUE_RE = re.compile(r"\$\{[^}]+\}|\{env\.[^}]+\}")
PORT_RANGE_RE = re.compile(r"^(\d+)-(\d+)$")


def rel(path: Path) -> str:
    return path.relative_to(REPO_ROOT).as_posix()


def strip_comment(line: str) -> str:
    """Strip a # comment outside double quotes."""
    in_quotes = False
    escaped = False
    for idx, ch in enumerate(line):
        if escaped:
            escaped = False
            continue
        if ch == "\\" and in_quotes:
            escaped = True
            continue
        if ch == '"':
            in_quotes = not in_quotes
            continue
        if ch == "#" and not in_quotes and (idx == 0 or line[idx - 1].isspace()):
            return line[:idx]
    return line


def parse_compose_port_spec(spec: str) -> list[tuple[int, str]]:
    """Extract (host_port, proto) pairs from a Compose short-syntax port string.

    Returns an empty list when the host port is omitted or parameterized (${VAR}).
    """
    raw = spec.strip()
    if not raw:
        return []

    if "/" in raw:
        port_part, proto = raw.rsplit("/", 1)
        proto = proto.strip().lower() or "tcp"
    else:
        port_part, proto = raw, "tcp"

    # Strip IPv6 bind address prefix like [::1]:8080:80
    if port_part.startswith("["):
        closing = port_part.find("]:")
        if closing != -1:
            port_part = port_part[closing + 2 :]

    parts = port_part.split(":")
    if len(parts) == 2:
        host_part = parts[0].strip()
    elif len(parts) == 3:
        host_part = parts[1].strip()
    else:
        return []

    if not host_part or "$" in host_part:
        return []

    if host_part.isdigit():
        return [(int(host_part), proto)]

    range_match = PORT_RANGE_RE.match(host_part)
    if range_match:
        start, end = int(range_match.group(1)), int(range_match.group(2))
        if start <= end and (end - start) <= 1000:
            return [(p, proto) for p in range(start, end + 1)]

    return []


def validate_compose_files(
    compose_files: list[Path],
    port_claims: dict[tuple[int, str], dict[str, list[str]]],
    errors: list[str],
) -> None:
    for path in compose_files:
        service_dir = path.parent.name
        try:
            data: Any = yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            errors.append(f"{rel(path)}: invalid YAML: {exc}")
            continue

        if not isinstance(data, dict) or not isinstance(data.get("services"), dict) or not data["services"]:
            errors.append(f"{rel(path)}: missing or invalid top-level 'services:' mapping")
            continue

        for svc_name, svc_cfg in data["services"].items():
            if not isinstance(svc_cfg, dict):
                errors.append(f"{rel(path)}: service '{svc_name}' must be a mapping")
                continue

            ports = svc_cfg.get("ports")
            if ports is None:
                continue
            if not isinstance(ports, list):
                errors.append(f"{rel(path)}: service '{svc_name}' 'ports' must be a list")
                continue

            for entry in ports:
                if isinstance(entry, int):
                    errors.append(
                        f"{rel(path)}: service '{svc_name}' has integer port entry {entry!r} "
                        f"(quote port mappings like \"2222:22\" to avoid YAML 1.1 sexagesimal parsing)"
                    )
                    continue

                if isinstance(entry, str):
                    for port, proto in parse_compose_port_spec(entry):
                        port_claims[(port, proto)][service_dir].append(
                            f"{rel(path)} ({svc_name}: {entry})"
                        )
                elif isinstance(entry, dict):
                    published = entry.get("published")
                    proto = str(entry.get("protocol", "tcp")).lower()
                    if isinstance(published, int) and not isinstance(published, bool):
                        port_claims[(published, proto)][service_dir].append(
                            f"{rel(path)} ({svc_name}: published={published})"
                        )
                    elif isinstance(published, str) and published.strip().isdigit():
                        port_claims[(int(published.strip()), proto)][service_dir].append(
                            f"{rel(path)} ({svc_name}: published={published})"
                        )
                else:
                    errors.append(
                        f"{rel(path)}: service '{svc_name}' has unsupported port entry {entry!r}"
                    )


def validate_caddyfiles(
    caddyfiles: list[Path],
    port_claims: dict[tuple[int, str], dict[str, list[str]]],
    errors: list[str],
) -> int:
    seen_hostnames: dict[str, str] = {}
    total_hostnames = 0

    for path in caddyfiles:
        service_dir = path.parent.name
        lines = path.read_text(encoding="utf-8").splitlines()

        depth = 0
        brace_error = False
        site_blocks: list[dict[str, Any]] = []
        current_block: dict[str, Any] | None = None

        for lineno, raw_line in enumerate(lines, start=1):
            clean = strip_comment(raw_line)
            stripped = clean.strip()

            # Collect {env.CLUSTER_IP}:<port> references (proto tcp)
            for match in CLUSTER_PORT_RE.finditer(clean):
                port = int(match.group(1))
                port_claims[(port, "tcp")][service_dir].append(f"{rel(path)}:{lineno}")

            prev_depth = depth
            in_quotes = False
            escaped = False
            for ch in clean:
                if escaped:
                    escaped = False
                    continue
                if ch == "\\" and in_quotes:
                    escaped = True
                    continue
                if ch == '"':
                    in_quotes = not in_quotes
                    continue
                if in_quotes:
                    continue
                if ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth < 0:
                        errors.append(f"{rel(path)}:{lineno}: unbalanced '}}' brace")
                        brace_error = True
                        depth = 0

            if prev_depth == 0 and depth == 1 and stripped.endswith("{"):
                header = stripped[:-1].strip()
                # Skip global options block (empty header) and snippets ((name))
                if header and not header.startswith("("):
                    hostnames = [h for h in re.split(r"[\s,]+", header) if h]
                    current_block = {
                        "start_line": lineno,
                        "hostnames": hostnames,
                        "lines": [clean],
                    }
            elif current_block is not None:
                current_block["lines"].append(clean)
                if depth == 0:
                    site_blocks.append(current_block)
                    current_block = None

        if depth > 0:
            errors.append(f"{rel(path)}: unbalanced '{{' brace (depth {depth} at EOF)")
            brace_error = True

        if not brace_error and not site_blocks:
            errors.append(f"{rel(path)}: no site blocks found")
            continue

        for block in site_blocks:
            start_line = block["start_line"]
            hostnames = block["hostnames"]
            block_text = "\n".join(block["lines"])

            for hostname in hostnames:
                total_hostnames += 1
                if "{env.DOMAIN_NAME}" not in hostname:
                    errors.append(
                        f"{rel(path)}:{start_line}: site hostname '{hostname}' "
                        f"must use '{{env.DOMAIN_NAME}}'"
                    )

                key = hostname.lower()
                location = f"{rel(path)}:{start_line}"
                if key in seen_hostnames:
                    errors.append(
                        f"{location}: duplicate Caddy hostname '{hostname}' "
                        f"(already defined in {seen_hostnames[key]})"
                    )
                else:
                    seen_hostnames[key] = location

            if not CLOUDFLARE_TLS_RE.search(block_text):
                names = ", ".join(hostnames)
                errors.append(
                    f"{rel(path)}:{start_line}: site block '{names}' is missing "
                    f"Cloudflare DNS TLS ('dns cloudflare {{env.CLOUDFLARE_API_TOKEN}}')"
                )

    return total_hostnames


def check_port_collisions(
    port_claims: dict[tuple[int, str], dict[str, list[str]]],
    errors: list[str],
) -> None:
    for (port, proto), services in sorted(port_claims.items()):
        if len(services) > 1:
            details = "; ".join(
                f"{svc} ({', '.join(locs)})" for svc, locs in sorted(services.items())
            )
            errors.append(
                f"Host port collision on {port}/{proto} across services: {details}"
            )


def validate_secrets_and_ips(errors: list[str]) -> int:
    scanned = 0
    for path in sorted(SRC_DIR.rglob("*")):
        if not path.is_file():
            continue
        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue

        scanned += 1
        for lineno, raw_line in enumerate(content.splitlines(), start=1):
            for ip_match in RFC1918_RE.finditer(raw_line):
                errors.append(
                    f"{rel(path)}:{lineno}: hardcoded RFC1918 private IP address '{ip_match.group(1)}'"
                )

            stripped = raw_line.strip()
            if not stripped or stripped.startswith("#"):
                continue

            env_match = ENV_ASSIGN_RE.match(raw_line)
            if not env_match:
                continue

            key, raw_value = env_match.group(1), env_match.group(2)
            if not SECRET_KEY_RE.search(key) or NON_SECRET_SUFFIX_RE.search(key):
                continue

            value = strip_comment(raw_value).strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
                value = value[1:-1].strip()

            if not value or value.lower() in NON_SECRET_BOOL_VALUES:
                continue

            if not PARAM_VALUE_RE.search(value):
                errors.append(
                    f"{rel(path)}:{lineno}: secret-like variable '{key}' has an inline "
                    f"plaintext value (parameterize with '${{...}}' or '{{env....}}')"
                )

    return scanned


def main() -> int:
    if not SRC_DIR.is_dir():
        print(f"ERROR: src directory not found at {SRC_DIR}", file=sys.stderr)
        return 1

    compose_files = sorted(SRC_DIR.glob("*/docker-compose.yml"))
    caddyfiles = sorted(SRC_DIR.glob("*/Caddyfile"))

    errors: list[str] = []
    port_claims: dict[tuple[int, str], dict[str, list[str]]] = defaultdict(
        lambda: defaultdict(list)
    )

    validate_compose_files(compose_files, port_claims, errors)
    total_hostnames = validate_caddyfiles(caddyfiles, port_claims, errors)
    check_port_collisions(port_claims, errors)
    scanned_files = validate_secrets_and_ips(errors)

    print("Homelab validation summary:")
    print(f"  - Compose files checked : {len(compose_files)}")
    print(f"  - Caddyfiles checked    : {len(caddyfiles)} ({total_hostnames} site hostnames)")
    print(f"  - Host ports tracked    : {len(port_claims)}")
    print(f"  - src/ files scanned    : {scanned_files} (secrets & private IPs)")

    if errors:
        print(f"\nFAILED with {len(errors)} error(s):", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print("\nOK: all validation checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
