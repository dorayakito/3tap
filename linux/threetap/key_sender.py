"""Virtual keyboard via Linux /dev/uinput to emit Enter/Return on Wayland and X11."""

from __future__ import annotations

import fcntl
import os
import struct
import threading
import time

from .evdev_constants import (
    BUS_VIRTUAL,
    EV_KEY,
    EV_SYN,
    INPUT_EVENT_FORMAT,
    KEY_ENTER,
    SYN_REPORT,
    UI_DEV_CREATE,
    UI_DEV_DESTROY,
    UI_DEV_SETUP,
    UI_SET_EVBIT,
    UI_SET_KEYBIT,
)

UINPUT_PATH = "/dev/uinput"
DEVICE_NAME = b"3Tap Virtual Keyboard"


class KeySender:
    """Maintains a persistent uinput virtual keyboard capable of sending KEY_ENTER."""

    def __init__(self, hold_seconds: float = 0.012) -> None:
        self._hold_seconds = hold_seconds
        self._fd: int | None = None
        self._lock = threading.Lock()
        self._last_error: str | None = None

    @staticmethod
    def has_permission() -> bool:
        return os.path.exists(UINPUT_PATH) and os.access(UINPUT_PATH, os.W_OK)

    @property
    def is_ready(self) -> bool:
        return self._fd is not None

    @property
    def last_error(self) -> str | None:
        return self._last_error

    def open(self) -> bool:
        with self._lock:
            if self._fd is not None:
                return True
            try:
                fd = os.open(UINPUT_PATH, os.O_WRONLY | os.O_NONBLOCK)
            except OSError as exc:
                self._last_error = str(exc)
                return False

            try:
                fcntl.ioctl(fd, UI_SET_EVBIT, EV_KEY)
                fcntl.ioctl(fd, UI_SET_KEYBIT, KEY_ENTER)
                # struct uinput_setup { input_id (4*u16); char name[80]; u32 ff_effects_max; }
                setup = struct.pack(
                    "HHHH80sI",
                    BUS_VIRTUAL,
                    0x1234,
                    0x37A9,
                    1,
                    DEVICE_NAME,
                    0,
                )
                fcntl.ioctl(fd, UI_DEV_SETUP, setup)
                fcntl.ioctl(fd, UI_DEV_CREATE)
                self._fd = fd
                self._last_error = None
                return True
            except OSError as exc:
                self._last_error = str(exc)
                try:
                    os.close(fd)
                except OSError:
                    pass
                return False

    def close(self) -> None:
        with self._lock:
            if self._fd is None:
                return
            fd = self._fd
            self._fd = None
            try:
                fcntl.ioctl(fd, UI_DEV_DESTROY)
            except OSError:
                pass
            try:
                os.close(fd)
            except OSError:
                pass

    def reopen(self) -> bool:
        self.close()
        return self.open()

    def _emit(self, fd: int, ev_type: int, code: int, value: int) -> None:
        now = time.time()
        sec = int(now)
        usec = int((now - sec) * 1_000_000)
        packet = struct.pack(INPUT_EVENT_FORMAT, sec, usec, ev_type, code, value)
        os.write(fd, packet)

    def send_enter(self) -> bool:
        """Emit a single KEY_ENTER press and release."""
        with self._lock:
            if self._fd is None:
                # Try lazy open if permissions were granted after startup
                pass
        if self._fd is None and not self.open():
            print(f"[3Tap] Cannot send Enter: {self._last_error}", flush=True)
            return False

        with self._lock:
            if self._fd is None:
                return False
            try:
                self._emit(self._fd, EV_KEY, KEY_ENTER, 1)
                self._emit(self._fd, EV_SYN, SYN_REPORT, 0)
                time.sleep(self._hold_seconds)
                self._emit(self._fd, EV_KEY, KEY_ENTER, 0)
                self._emit(self._fd, EV_SYN, SYN_REPORT, 0)
                return True
            except OSError as exc:
                self._last_error = str(exc)
                print(f"[3Tap] Error sending Enter key: {exc}", flush=True)
                return False
