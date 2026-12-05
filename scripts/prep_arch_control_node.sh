#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if command -v yay >/dev/null 2>&1; then
    yay -S --needed ansible ansible-lint
else
    sudo pacman -S --needed ansible ansible-lint
fi

ansible-galaxy collection install -r "${REPO_ROOT}/requirements.yml"
