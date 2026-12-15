"""XDG autostart manager (~/.config/autostart/3tap.desktop)."""

from __future__ import annotations

import os
from pathlib import Path

AUTOSTART_FILENAME = "3tap.desktop"


def autostart_path() -> Path:
    xdg_config = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg_config) if xdg_config else Path.home() / ".config"
    return base / "autostart" / AUTOSTART_FILENAME


def is_launch_at_login_enabled() -> bool:
    return autostart_path().is_file()


def set_launch_at_login(enabled: bool, exec_command: str, icon_path: str) -> bool:
    path = autostart_path()
    if not enabled:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            return False
        return True

    content = f"""[Desktop Entry]
Type=Application
Name=3Tap
GenericName=3-Finger Tap to Enter
Comment=Converte toques de tres dedos no trackpad em Enter/Return
Exec={exec_command}
Icon={icon_path}
Terminal=false
Categories=Utility;Accessibility;
X-KDE-autostart-phase=2
StartupNotify=false
"""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return True
    except OSError:
        return False
