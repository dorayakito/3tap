"""Native Qt6 (PySide6) System Tray UI for 3Tap on Linux (KDE Plasma / Wayland / X11)."""

from __future__ import annotations

import os
import shutil
import signal
import sys
from pathlib import Path

from PySide6.QtCore import QByteArray, QObject, QProcess, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QCursor, QIcon, QPainter, QPixmap
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from .key_sender import KeySender
from .launch_at_login import is_launch_at_login_enabled, set_launch_at_login
from .sleep_monitor import SleepMonitor
from .touch_listener import TouchListener

INSTANCE_SERVER_NAME = "com.dorayakito.3tap.linux.singleinstance"


def _render_tray_icon(active: bool, warning: bool) -> QIcon:
    """Render a crisp monochrome return-arrow tray icon (with optional status badge)."""
    stroke = "#f0f3f8" if active else "#8a93a2"
    opacity = "1.0" if active else "0.55"
    badge = (
        '<circle cx="52" cy="12" r="9" fill="#f59e0b" stroke="#1e2430" stroke-width="2.5"/>'
        if warning
        else ""
    )
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
      <g opacity="{opacity}">
        <path d="M46 16v17a6 6 0 0 1-6 6H18" fill="none" stroke="{stroke}"
              stroke-width="6.5" stroke-linecap="round" stroke-linejoin="round"/>
        <path d="M27 29l-11 10 11 10" fill="none" stroke="{stroke}"
              stroke-width="6.5" stroke-linecap="round" stroke-linejoin="round"/>
      </g>
      {badge}
    </svg>"""
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    icon = QIcon()
    for size in (22, 32, 48, 64):
        pixmap = QPixmap(size, size)
        pixmap.fill(QColor(0, 0, 0, 0))
        painter = QPainter(pixmap)
        renderer.render(painter)
        painter.end()
        icon.addPixmap(pixmap)
    return icon


class SingleInstanceGuard(QObject):
    """Prevents multiple copies of 3Tap from running simultaneously."""

    def __init__(self, server_name: str = INSTANCE_SERVER_NAME) -> None:
        super().__init__()
        self._server_name = server_name
        self._server: QLocalServer | None = None

    def acquire(self) -> bool:
        probe = QLocalSocket()
        probe.connectToServer(self._server_name)
        if probe.waitForConnected(200):
            probe.disconnectFromServer()
            return False

        QLocalServer.removeServer(self._server_name)
        server = QLocalServer(self)
        if not server.listen(self._server_name):
            return False
        self._server = server
        return True

    def release(self) -> None:
        if self._server is not None:
            self._server.close()
            QLocalServer.removeServer(self._server_name)
            self._server = None


class ThreeTapTrayApp(QObject):
    """System tray controller coordinating TouchListener, KeySender, and SleepMonitor."""

    status_changed = Signal()

    def __init__(
        self,
        app: QApplication,
        exec_command: str,
        icon_path: str,
        setup_script_path: str,
        max_duration: float = 0.35,
        max_movement: float = 0.06,
    ) -> None:
        super().__init__()
        self._app = app
        self._exec_command = exec_command
        self._icon_path = icon_path
        self._setup_script_path = setup_script_path
        self._perm_process: QProcess | None = None

        self._key_sender = KeySender()
        self._key_sender.open()

        self._listener = TouchListener(
            on_three_finger_tap=self._handle_three_finger_tap,
            on_status_change=self.status_changed.emit,
            max_duration=max_duration,
            max_movement=max_movement,
        )
        self._sleep_monitor = SleepMonitor(on_wake=self._handle_wake)

        self.status_changed.connect(self._update_menu_state)

        self._tray = QSystemTrayIcon(self)
        self._menu = QMenu()
        self._build_menu()
        self._tray.setContextMenu(self._menu)
        self._tray.activated.connect(self._on_tray_activated)

        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(2000)
        self._poll_timer.timeout.connect(self._periodic_check)

        # Allow Ctrl+C / SIGTERM to interrupt Qt's event loop cleanly.
        self._signal_timer = QTimer(self)
        self._signal_timer.setInterval(250)
        self._signal_timer.timeout.connect(lambda: None)

    def _build_menu(self) -> None:
        title = QAction("3Tap (Toque de 3 Dedos → Enter)", self._menu)
        title.setEnabled(False)
        self._menu.addAction(title)

        self._menu.addSeparator()

        self._toggle_action = QAction("Ativo (Ouvindo toques)", self._menu)
        self._toggle_action.setCheckable(True)
        self._toggle_action.setChecked(True)
        self._toggle_action.triggered.connect(self._toggle_active)
        self._menu.addAction(self._toggle_action)

        self._device_action = QAction("Trackpad: Verificando...", self._menu)
        self._device_action.setEnabled(False)
        self._menu.addAction(self._device_action)

        self._perm_action = QAction("Permissões: Verificando...", self._menu)
        self._perm_action.triggered.connect(self._configure_permissions)
        self._menu.addAction(self._perm_action)

        self._menu.addSeparator()

        self._autostart_action = QAction("Iniciar com o Sistema", self._menu)
        self._autostart_action.setCheckable(True)
        self._autostart_action.triggered.connect(self._toggle_autostart)
        self._menu.addAction(self._autostart_action)

        self._menu.addSeparator()

        quit_action = QAction("Sair do 3Tap", self._menu)
        quit_action.triggered.connect(self.quit)
        self._menu.addAction(quit_action)

    def start(self) -> None:
        self._listener.start()
        self._sleep_monitor.start()
        self._update_menu_state()
        self._tray.show()
        self._poll_timer.start()
        self._signal_timer.start()
        print("[3Tap] App launched in system tray!", flush=True)

        # Notify once on launch if permissions are missing so user knows what to click.
        QTimer.singleShot(800, self._maybe_notify_permissions)

    def _maybe_notify_permissions(self) -> None:
        if not self._permissions_ok():
            self._tray.showMessage(
                "3Tap — Permissão Necessária",
                "Clique no ícone ↵ na bandeja e escolha 'Configurar Permissões do Trackpad' para ativar.",
                QSystemTrayIcon.MessageIcon.Information,
                6000,
            )

    def _handle_three_finger_tap(self) -> None:
        self._key_sender.send_enter()

    def _handle_wake(self) -> None:
        self._key_sender.reopen()
        self._listener.restart()

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self._menu.popup(QCursor.pos())

    def _toggle_active(self) -> None:
        self._listener.toggle()
        self._update_menu_state()

    def _toggle_autostart(self) -> None:
        desired = not is_launch_at_login_enabled()
        set_launch_at_login(desired, self._exec_command, self._icon_path)
        self._update_menu_state()

    def _permissions_ok(self) -> bool:
        uinput_ok = self._key_sender.is_ready or KeySender.has_permission()
        touchpads = self._listener.discovered_touchpads
        if not touchpads:
            return uinput_ok
        return uinput_ok and any(tp.readable for tp in touchpads)

    def _configure_permissions(self) -> None:
        if self._permissions_ok():
            self._tray.showMessage(
                "3Tap",
                "Permissões já estão configuradas e ativas!",
                QSystemTrayIcon.MessageIcon.Information,
                3000,
            )
            return

        if self._perm_process is not None:
            return

        pkexec = shutil.which("pkexec")
        if not pkexec or not Path(self._setup_script_path).is_file():
            self._tray.showMessage(
                "3Tap",
                f"Execute no terminal: sudo {self._setup_script_path}",
                QSystemTrayIcon.MessageIcon.Warning,
                6000,
            )
            return

        proc = QProcess(self)
        self._perm_process = proc

        def _on_finished(exit_code: int, _exit_status) -> None:
            self._perm_process = None
            if exit_code == 0:
                self._key_sender.reopen()
                self._listener.restart()
                QTimer.singleShot(500, self._update_menu_state)
                self._tray.showMessage(
                    "3Tap Ativado!",
                    "Permissões configuradas. Toque com 3 dedos no trackpad para enviar Enter.",
                    QSystemTrayIcon.MessageIcon.Information,
                    4000,
                )
            else:
                self._update_menu_state()

        proc.finished.connect(_on_finished)
        proc.start(pkexec, [self._setup_script_path])

    def _periodic_check(self) -> None:
        if not self._key_sender.is_ready and KeySender.has_permission():
            self._key_sender.open()
        if self._listener.is_enabled and not self._listener.has_readable_touchpad:
            self._listener.restart()
        self._update_menu_state()

    def _update_menu_state(self) -> None:
        is_active = self._listener.is_enabled
        self._toggle_action.setChecked(is_active)
        self._toggle_action.setText(
            "Ativo (Ouvindo toques)" if is_active else "Pausado"
        )

        discovered = self._listener.discovered_touchpads
        active_tps = self._listener.active_touchpads
        if active_tps:
            names = ", ".join(tp.name for tp in active_tps)
            self._device_action.setText(f"Trackpad: {names}")
        elif discovered:
            names = ", ".join(tp.name for tp in discovered)
            self._device_action.setText(f"Trackpad: {names} (sem leitura)")
        else:
            self._device_action.setText("Trackpad: Nenhum detectado")

        perms_ok = self._permissions_ok()
        if perms_ok:
            self._perm_action.setText("✓ Permissões: Concedidas")
        else:
            self._perm_action.setText("⚠️ Configurar Permissões do Trackpad...")

        self._autostart_action.setChecked(is_launch_at_login_enabled())

        self._tray.setIcon(_render_tray_icon(active=is_active and perms_ok, warning=not perms_ok))
        if not perms_ok:
            tooltip = "3Tap — Permissão do trackpad necessária (clique para configurar)"
        elif is_active:
            tp_label = active_tps[0].name if active_tps else "aguardando trackpad"
            tooltip = f"3Tap — Ativo ({tp_label})"
        else:
            tooltip = "3Tap — Pausado"
        self._tray.setToolTip(tooltip)

    def quit(self) -> None:
        self._poll_timer.stop()
        self._signal_timer.stop()
        self._sleep_monitor.stop()
        self._listener.stop()
        self._key_sender.close()
        self._tray.hide()
        self._app.quit()


def run_tray_app(
    exec_command: str,
    icon_path: str,
    setup_script_path: str,
    max_duration: float = 0.35,
    max_movement: float = 0.06,
) -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("3Tap")
    app.setDesktopFileName("3tap")
    app.setQuitOnLastWindowClosed(False)

    guard = SingleInstanceGuard()
    if not guard.acquire():
        print("[3Tap] Another instance is already running.", flush=True)
        return 0

    controller = ThreeTapTrayApp(
        app=app,
        exec_command=exec_command,
        icon_path=icon_path,
        setup_script_path=setup_script_path,
        max_duration=max_duration,
        max_movement=max_movement,
    )

    def _sig_handler(_signum, _frame) -> None:
        controller.quit()

    signal.signal(signal.SIGINT, _sig_handler)
    signal.signal(signal.SIGTERM, _sig_handler)

    controller.start()
    try:
        return app.exec()
    finally:
        guard.release()
