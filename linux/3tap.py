#!/usr/bin/env python3
"""3Tap for Linux — 3-finger trackpad tap to Enter/Return."""

from __future__ import annotations

import argparse
import signal
import sys
import threading
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))


def _run_headless(max_duration: float, max_movement: float) -> int:
    from threetap.key_sender import KeySender
    from threetap.sleep_monitor import SleepMonitor
    from threetap.touch_listener import TouchListener

    stop_event = threading.Event()
    key_sender = KeySender()
    if not key_sender.open():
        print(
            f"[3Tap] Warning: could not open /dev/uinput ({key_sender.last_error}). "
            f"Run: sudo {BASE_DIR / 'setup-permissions.sh'}",
            flush=True,
        )

    listener = TouchListener(
        on_three_finger_tap=key_sender.send_enter,
        max_duration=max_duration,
        max_movement=max_movement,
    )
    sleep_monitor = SleepMonitor(
        on_wake=lambda: (key_sender.reopen(), listener.restart())
    )

    def _sig_handler(_signum, _frame) -> None:
        stop_event.set()

    signal.signal(signal.SIGINT, _sig_handler)
    signal.signal(signal.SIGTERM, _sig_handler)

    listener.start()
    sleep_monitor.start()
    print("[3Tap] Running in headless mode. Press Ctrl+C to quit.", flush=True)

    try:
        while not stop_event.is_set():
            stop_event.wait(0.5)
    finally:
        sleep_monitor.stop()
        listener.stop()
        key_sender.close()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="3Tap for Linux: convert 3-finger trackpad taps into Enter/Return."
    )
    parser.add_argument(
        "--no-tray",
        action="store_true",
        help="Run without the system tray icon (headless CLI mode).",
    )
    parser.add_argument(
        "--max-duration",
        type=float,
        default=0.35,
        help="Maximum tap duration in seconds (default: 0.35).",
    )
    parser.add_argument(
        "--max-movement",
        type=float,
        default=0.06,
        help="Maximum normalized finger movement [0..1] (default: 0.06).",
    )
    args = parser.parse_args()

    if args.no_tray:
        return _run_headless(args.max_duration, args.max_movement)

    try:
        from threetap.tray_app import run_tray_app
    except ImportError as exc:
        print(
            f"[3Tap] PySide6 unavailable ({exc}); falling back to headless mode.",
            flush=True,
        )
        return _run_headless(args.max_duration, args.max_movement)

    launcher = Path.home() / ".local" / "bin" / "3tap"
    exec_command = str(launcher) if launcher.exists() else f"{sys.executable} {Path(__file__).resolve()}"
    icon_path = str(BASE_DIR / "assets" / "3tap.svg")
    setup_script = str(BASE_DIR / "setup-permissions.sh")

    return run_tray_app(
        exec_command=exec_command,
        icon_path=icon_path,
        setup_script_path=setup_script,
        max_duration=args.max_duration,
        max_movement=args.max_movement,
    )


if __name__ == "__main__":
    raise SystemExit(main())
