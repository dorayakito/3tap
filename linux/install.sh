#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN_DIR="${HOME}/.local/bin"
APPS_DIR="${HOME}/.local/share/applications"
ICONS_DIR="${HOME}/.local/share/icons/hicolor/scalable/apps"

SKIP_PERMISSIONS=0
for arg in "$@"; do
    case "$arg" in
        --skip-permissions) SKIP_PERMISSIONS=1 ;;
    esac
done

mkdir -p "${BIN_DIR}" "${APPS_DIR}" "${ICONS_DIR}"

chmod +x "${SCRIPT_DIR}/3tap.py" "${SCRIPT_DIR}/setup-permissions.sh"

# Wrapper in ~/.local/bin/3tap
cat > "${BIN_DIR}/3tap" <<EOF
#!/usr/bin/env bash
exec python3 "${SCRIPT_DIR}/3tap.py" "\$@"
EOF
chmod +x "${BIN_DIR}/3tap"

# Icon
cp "${SCRIPT_DIR}/assets/3tap.svg" "${ICONS_DIR}/3tap.svg"

# Application launcher entry
cat > "${APPS_DIR}/3tap.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=3Tap
GenericName=Toque de 3 Dedos para Enter
Comment=Converte toques de tres dedos no trackpad em Enter/Return
Exec=${BIN_DIR}/3tap
Icon=3tap
Terminal=false
Categories=Utility;Accessibility;
StartupNotify=false
EOF

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "${APPS_DIR}" 2>/dev/null || true
fi

echo "[3Tap] Instalado em ${BIN_DIR}/3tap e ${APPS_DIR}/3tap.desktop"

if [[ "${SKIP_PERMISSIONS}" -eq 0 ]]; then
    if command -v pkexec >/dev/null 2>&1 && [[ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]]; then
        echo "[3Tap] Configurando permissoes udev (via pkexec)..."
        pkexec "${SCRIPT_DIR}/setup-permissions.sh"
    else
        echo "[3Tap] Configurando permissoes udev (via sudo)..."
        sudo "${SCRIPT_DIR}/setup-permissions.sh"
    fi
fi
