"""Touchpad discovery and background evdev listener with hotplug/resume resilience."""

from __future__ import annotations

import glob
import os
import select
import struct
import threading
import time
from dataclasses import dataclass
from typing import Callable

from .evdev_constants import (
    ABS_MT_POSITION_X,
    ABS_MT_POSITION_Y,
    ABS_MT_TRACKING_ID,
    BTN_TOOL_FINGER,
    INPUT_EVENT_FORMAT,
    INPUT_EVENT_SIZE,
    INPUT_PROP_DIRECT,
    get_abs_range,
)
from .tap_detector import ThreeFingerTapDetector

WORD_BITS = struct.calcsize("L") * 8


@dataclass(frozen=True)
class TouchpadInfo:
    path: str
    name: str
    readable: bool


def _parse_capability_bits(hex_line: str) -> set[int]:
    """Parse Linux sysfs hex bitmask (most-significant word first) into set bit indices."""
    bits: set[int] = set()
    words = hex_line.strip().split()
    for idx, word_str in enumerate(reversed(words)):
        val = int(word_str, 16)
        base = idx * WORD_BITS
        while val:
            lsb = val & -val
            bits.add(base + lsb.bit_length() - 1)
            val ^= lsb
    return bits


def _read_sysfs_text(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return fh.read().strip()
    except OSError:
        return ""


def discover_touchpads() -> list[TouchpadInfo]:
    """Find multitouch touchpads via /sys/class/input/event* (works even without root)."""
    found: list[TouchpadInfo] = []
    event_dirs = glob.glob("/sys/class/input/event*")

    def sort_key(p: str) -> int:
        base = os.path.basename(p)
        try:
            return int(base.removeprefix("event"))
        except ValueError:
            return 9999

    for sys_dir in sorted(event_dirs, key=sort_key):
        dev_dir = os.path.join(sys_dir, "device")
        abs_bits = _parse_capability_bits(
            _read_sysfs_text(os.path.join(dev_dir, "capabilities", "abs"))
        )
        key_bits = _parse_capability_bits(
            _read_sysfs_text(os.path.join(dev_dir, "capabilities", "key"))
        )
        prop_bits = _parse_capability_bits(
            _read_sysfs_text(os.path.join(dev_dir, "properties"))
        )

        has_mt = {ABS_MT_POSITION_X, ABS_MT_POSITION_Y, ABS_MT_TRACKING_ID}.issubset(
            abs_bits
        )
        is_touchpad = BTN_TOOL_FINGER in key_bits and INPUT_PROP_DIRECT not in prop_bits
        if not (has_mt and is_touchpad):
            continue

        event_name = os.path.basename(sys_dir)
        dev_path = f"/dev/input/{event_name}"
        if not os.path.exists(dev_path):
            continue

        name = _read_sysfs_text(os.path.join(dev_dir, "name")) or event_name
        readable = os.access(dev_path, os.R_OK)
        found.append(TouchpadInfo(path=dev_path, name=name, readable=readable))

    return found


class TouchListener:
    """Listens to all accessible multitouch touchpads and invokes on_three_finger_tap."""

    def __init__(
        self,
        on_three_finger_tap: Callable[[], None],
        on_status_change: Callable[[], None] | None = None,
        min_duration: float = 0.02,
        max_duration: float = 0.35,
        max_movement: float = 0.06,
    ) -> None:
        self._on_tap = on_three_finger_tap
        self._on_status_change = on_status_change
        self._min_duration = min_duration
        self._max_duration = max_duration
        self._max_movement = max_movement

        self._enabled = True
        self._stop_event = threading.Event()
        self._rescan_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._open_devices: dict[int, tuple[TouchpadInfo, ThreeFingerTapDetector]] = {}
        self._discovered: list[TouchpadInfo] = []

    @property
    def is_enabled(self) -> bool:
        return self._enabled

    @property
    def discovered_touchpads(self) -> list[TouchpadInfo]:
        with self._lock:
            return list(self._discovered)

    @property
    def active_touchpads(self) -> list[TouchpadInfo]:
        with self._lock:
            return [info for info, _det in self._open_devices.values()]

    @property
    def has_readable_touchpad(self) -> bool:
        with self._lock:
            return len(self._open_devices) > 0

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled
        if enabled:
            self._rescan_event.set()
        self._notify_status()

    def toggle(self) -> bool:
        self.set_enabled(not self._enabled)
        return self._enabled

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._rescan_event.set()
        self._thread = threading.Thread(
            target=self._run_loop, name="3tap-touch-listener", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        self._rescan_event.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None
        self._close_all()

    def restart(self) -> None:
        """Force closing and reopening all touchpad devices (e.g. after suspend/wake)."""
        self._rescan_event.set()

    def _notify_status(self) -> None:
        if self._on_status_change is not None:
            try:
                self._on_status_change()
            except Exception:
                pass

    def _close_all(self) -> None:
        with self._lock:
            fds = list(self._open_devices.keys())
            self._open_devices.clear()
        for fd in fds:
            try:
                os.close(fd)
            except OSError:
                pass

    def _open_touchpads(self) -> None:
        self._close_all()
        touchpads = discover_touchpads()
        opened: dict[int, tuple[TouchpadInfo, ThreeFingerTapDetector]] = {}

        for tp in touchpads:
            if not tp.readable:
                continue
            try:
                fd = os.open(tp.path, os.O_RDONLY | os.O_NONBLOCK)
            except OSError:
                continue

            try:
                min_x, max_x = get_abs_range(fd, ABS_MT_POSITION_X)
                min_y, max_y = get_abs_range(fd, ABS_MT_POSITION_Y)
            except OSError:
                min_x, max_x, min_y, max_y = 0, 1000, 0, 1000

            detector = ThreeFingerTapDetector(
                min_x=min_x,
                max_x=max_x,
                min_y=min_y,
                max_y=max_y,
                min_duration=self._min_duration,
                max_duration=self._max_duration,
                max_movement=self._max_movement,
            )
            opened[fd] = (tp, detector)
            print(
                f"[3Tap] Listening on {tp.name} ({tp.path}) "
                f"[X:{min_x}..{max_x}, Y:{min_y}..{max_y}]",
                flush=True,
            )

        with self._lock:
            self._discovered = touchpads
            self._open_devices = opened

        self._notify_status()

    def _run_loop(self) -> None:
        last_scan = 0.0
        while not self._stop_event.is_set():
            now = time.monotonic()
            need_rescan = self._rescan_event.is_set()
            # Periodically re-check if no touchpads are currently open (e.g. before
            # permissions are granted or when waiting for Bluetooth Magic Trackpad).
            if not need_rescan and not self._open_devices and (now - last_scan) >= 2.0:
                need_rescan = True

            if need_rescan:
                self._rescan_event.clear()
                last_scan = now
                self._open_touchpads()

            with self._lock:
                fds = list(self._open_devices.keys())

            if not fds:
                self._stop_event.wait(timeout=0.5)
                continue

            try:
                readable, _, errored = select.select(fds, [], fds, 0.5)
            except (OSError, ValueError):
                self._rescan_event.set()
                continue

            if errored:
                self._rescan_event.set()
                continue

            for fd in readable:
                self._drain_fd(fd)

        self._close_all()

    def _drain_fd(self, fd: int) -> None:
        with self._lock:
            entry = self._open_devices.get(fd)
        if entry is None:
            return
        _info, detector = entry

        while True:
            try:
                data = os.read(fd, INPUT_EVENT_SIZE * 64)
            except BlockingIOError:
                break
            except OSError:
                # Device disconnected (sleep/wake or Bluetooth unplug)
                self._rescan_event.set()
                return

            if not data:
                self._rescan_event.set()
                return

            usable = (len(data) // INPUT_EVENT_SIZE) * INPUT_EVENT_SIZE
            for offset in range(0, usable, INPUT_EVENT_SIZE):
                sec, usec, ev_type, code, value = struct.unpack_from(
                    INPUT_EVENT_FORMAT, data, offset
                )
                ts = sec + usec / 1_000_000.0
                if detector.process_event(ev_type, code, value, ts):
                    if self._enabled:
                        print("[3Tap] 3-finger tap detected!", flush=True)
                        try:
                            self._on_tap()
                        except Exception as exc:
                            print(f"[3Tap] Callback error: {exc}", flush=True)
