"""Monitor systemd-logind PrepareForSleep over DBus for suspend/wake recovery."""

from __future__ import annotations

import threading
from typing import Callable


class SleepMonitor:
    """Listens to org.freedesktop.login1.Manager.PrepareForSleep(False)."""

    def __init__(self, on_wake: Callable[[], None]) -> None:
        self._on_wake = on_wake
        self._thread: threading.Thread | None = None
        self._loop = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._thread = threading.Thread(
            target=self._run, name="3tap-sleep-monitor", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        if self._loop is not None:
            try:
                self._loop.quit()
            except Exception:
                pass
            self._loop = None

    def _run(self) -> None:
        try:
            import dbus
            from dbus.mainloop.glib import DBusGMainLoop
            from gi.repository import GLib
        except Exception as exc:
            print(f"[3Tap] Sleep monitor unavailable (optional): {exc}", flush=True)
            return

        try:
            DBusGMainLoop(set_as_default=True)
            bus = dbus.SystemBus()

            def _on_prepare_for_sleep(going_to_sleep: bool) -> None:
                if not going_to_sleep:
                    print("[3Tap] System woke from sleep; restarting listener", flush=True)
                    try:
                        self._on_wake()
                    except Exception as exc:
                        print(f"[3Tap] Wake callback error: {exc}", flush=True)

            bus.add_signal_receiver(
                _on_prepare_for_sleep,
                signal_name="PrepareForSleep",
                dbus_interface="org.freedesktop.login1.Manager",
                bus_name="org.freedesktop.login1",
                path="/org/freedesktop/login1",
            )
            self._loop = GLib.MainLoop()
            self._loop.run()
        except Exception as exc:
            print(f"[3Tap] Sleep monitor stopped: {exc}", flush=True)
