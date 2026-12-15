#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RULES_SRC="${SCRIPT_DIR}/70-3tap.rules"
RULES_DST="/etc/udev/rules.d/70-3tap.rules"

if [[ $EUID -ne 0 ]]; then
    echo "Este script precisa de permissoes de administrador (root)." >&2
    exit 1
fi

install -m 0644 "${RULES_SRC}" "${RULES_DST}"
modprobe uinput 2>/dev/null || true
udevadm control --reload-rules
udevadm trigger --subsystem-match=input --action=change
udevadm trigger --name-match=uinput --action=change

echo "[3Tap] Regras udev instaladas e aplicadas com sucesso em ${RULES_DST}."
