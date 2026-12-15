"""Unit tests for 3Tap Linux multitouch detector, touchpad discovery, and uinput."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

LINUX_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LINUX_DIR))

from threetap.evdev_constants import (
    ABS_MT_POSITION_X,
    ABS_MT_POSITION_Y,
    ABS_MT_SLOT,
    ABS_MT_TRACKING_ID,
    BTN_TOOL_FINGER,
    BTN_TOUCH,
    EV_ABS,
    EV_KEY,
    EV_SYN,
    INPUT_PROP_DIRECT,
    SYN_DROPPED,
    SYN_REPORT,
)
from threetap.key_sender import KeySender
from threetap.tap_detector import ThreeFingerTapDetector
from threetap.touch_listener import _parse_capability_bits, discover_touchpads


def send_frame(
    det: ThreeFingerTapDetector,
    events: list[tuple[int, int, int]],
    ts: float,
) -> bool:
    for ev_type, code, value in events:
        assert det.process_event(ev_type, code, value, ts) is False
    return det.process_event(EV_SYN, SYN_REPORT, 0, ts)


def finger_down(slot: int, tid: int, x: int, y: int) -> list[tuple[int, int, int]]:
    return [
        (EV_ABS, ABS_MT_SLOT, slot),
        (EV_ABS, ABS_MT_TRACKING_ID, tid),
        (EV_ABS, ABS_MT_POSITION_X, x),
        (EV_ABS, ABS_MT_POSITION_Y, y),
    ]


def finger_move(slot: int, x: int, y: int) -> list[tuple[int, int, int]]:
    return [
        (EV_ABS, ABS_MT_SLOT, slot),
        (EV_ABS, ABS_MT_POSITION_X, x),
        (EV_ABS, ABS_MT_POSITION_Y, y),
    ]


def finger_up(slot: int) -> list[tuple[int, int, int]]:
    return [
        (EV_ABS, ABS_MT_SLOT, slot),
        (EV_ABS, ABS_MT_TRACKING_ID, -1),
    ]


class TestThreeFingerTapDetector(unittest.TestCase):
    def setUp(self) -> None:
        self.det = ThreeFingerTapDetector(
            min_x=0,
            max_x=1000,
            min_y=0,
            max_y=1000,
            min_duration=0.02,
            max_duration=0.35,
            max_movement=0.06,
        )

    def test_valid_three_finger_tap(self) -> None:
        ev = (
            finger_down(0, 1, 200, 500)
            + finger_down(1, 2, 500, 500)
            + finger_down(2, 3, 800, 500)
        )
        self.assertFalse(send_frame(self.det, ev, 1.000))
        self.assertFalse(send_frame(self.det, finger_move(1, 515, 505), 1.050))
        up = finger_up(0) + finger_up(1) + finger_up(2)
        self.assertTrue(send_frame(self.det, up, 1.100))

    def test_staggered_landing_and_liftoff(self) -> None:
        self.assertFalse(send_frame(self.det, finger_down(0, 10, 200, 400), 2.000))
        self.assertFalse(send_frame(self.det, finger_down(1, 11, 400, 400), 2.008))
        self.assertFalse(send_frame(self.det, finger_down(2, 12, 600, 400), 2.015))
        self.assertFalse(send_frame(self.det, finger_up(0), 2.070))
        self.assertFalse(send_frame(self.det, finger_up(1), 2.080))
        self.assertTrue(send_frame(self.det, finger_up(2), 2.090))

    def test_two_finger_tap_ignored(self) -> None:
        ev = finger_down(0, 1, 300, 500) + finger_down(1, 2, 600, 500)
        self.assertFalse(send_frame(self.det, ev, 3.000))
        self.assertFalse(send_frame(self.det, finger_up(0) + finger_up(1), 3.080))

    def test_four_finger_tap_ignored_even_with_staggered_liftoff(self) -> None:
        ev = (
            finger_down(0, 1, 100, 500)
            + finger_down(1, 2, 300, 500)
            + finger_down(2, 3, 500, 500)
            + finger_down(3, 4, 700, 500)
        )
        self.assertFalse(send_frame(self.det, ev, 4.000))
        self.assertFalse(send_frame(self.det, finger_up(3), 4.040))
        self.assertFalse(
            send_frame(self.det, finger_up(0) + finger_up(1) + finger_up(2), 4.080)
        )

    def test_too_short_ignored(self) -> None:
        ev = (
            finger_down(0, 1, 200, 500)
            + finger_down(1, 2, 500, 500)
            + finger_down(2, 3, 800, 500)
        )
        self.assertFalse(send_frame(self.det, ev, 5.000))
        up = finger_up(0) + finger_up(1) + finger_up(2)
        self.assertFalse(send_frame(self.det, up, 5.010))

    def test_too_long_ignored(self) -> None:
        ev = (
            finger_down(0, 1, 200, 500)
            + finger_down(1, 2, 500, 500)
            + finger_down(2, 3, 800, 500)
        )
        self.assertFalse(send_frame(self.det, ev, 6.000))
        up = finger_up(0) + finger_up(1) + finger_up(2)
        self.assertFalse(send_frame(self.det, up, 6.400))

    def test_three_finger_drag_ignored(self) -> None:
        ev = (
            finger_down(0, 1, 200, 500)
            + finger_down(1, 2, 500, 500)
            + finger_down(2, 3, 800, 500)
        )
        self.assertFalse(send_frame(self.det, ev, 7.000))
        self.assertFalse(send_frame(self.det, finger_move(0, 280, 500), 7.050))
        up = finger_up(0) + finger_up(1) + finger_up(2)
        self.assertFalse(send_frame(self.det, up, 7.100))

    def test_protocol_b_omitted_coordinates_on_repeat_tap(self) -> None:
        ev = (
            finger_down(0, 1, 200, 500)
            + finger_down(1, 2, 500, 500)
            + finger_down(2, 3, 800, 500)
        )
        self.assertFalse(send_frame(self.det, ev, 8.000))
        self.assertTrue(
            send_frame(self.det, finger_up(0) + finger_up(1) + finger_up(2), 8.080)
        )
        down2 = [
            (EV_ABS, ABS_MT_SLOT, 0),
            (EV_ABS, ABS_MT_TRACKING_ID, 4),
            (EV_ABS, ABS_MT_SLOT, 1),
            (EV_ABS, ABS_MT_TRACKING_ID, 5),
            (EV_ABS, ABS_MT_SLOT, 2),
            (EV_ABS, ABS_MT_TRACKING_ID, 6),
        ]
        self.assertFalse(send_frame(self.det, down2, 9.000))
        self.assertTrue(
            send_frame(self.det, finger_up(0) + finger_up(1) + finger_up(2), 9.080)
        )

    def test_syn_dropped_recovers_cleanly(self) -> None:
        ev = (
            finger_down(0, 1, 200, 500)
            + finger_down(1, 2, 500, 500)
            + finger_down(2, 3, 800, 500)
        )
        self.assertFalse(send_frame(self.det, ev, 10.000))
        self.assertFalse(self.det.process_event(EV_SYN, SYN_DROPPED, 0, 10.020))
        ev2 = (
            finger_down(0, 4, 200, 500)
            + finger_down(1, 5, 500, 500)
            + finger_down(2, 6, 800, 500)
        )
        self.assertFalse(send_frame(self.det, ev2, 11.000))
        self.assertTrue(
            send_frame(self.det, finger_up(0) + finger_up(1) + finger_up(2), 11.090)
        )

    def test_btn_touch_zero_completes_tap_if_lift_missed(self) -> None:
        ev = (
            finger_down(0, 1, 200, 500)
            + finger_down(1, 2, 500, 500)
            + finger_down(2, 3, 800, 500)
        )
        self.assertFalse(send_frame(self.det, ev, 12.000))
        self.assertTrue(send_frame(self.det, [(EV_KEY, BTN_TOUCH, 0)], 12.080))


class TestCapabilityParsing(unittest.TestCase):
    def test_apple_trackpad_vs_touchbar_bitmasks(self) -> None:
        # Real sysfs bitmasks from Apple SPI Trackpad (64-bit Linux)
        tp_abs = _parse_capability_bits("67f800001000003")
        tp_key = _parse_capability_bits("e520 10000 0 0 0 0")
        tp_prop = _parse_capability_bits("5")
        self.assertTrue(
            {ABS_MT_POSITION_X, ABS_MT_POSITION_Y, ABS_MT_TRACKING_ID}.issubset(tp_abs)
        )
        self.assertIn(BTN_TOOL_FINGER, tp_key)
        self.assertNotIn(INPUT_PROP_DIRECT, tp_prop)

        # Real sysfs bitmasks from MacBook Pro Touch Bar (must be excluded)
        tb_key = _parse_capability_bits("400 0 0 0 0 0")
        tb_prop = _parse_capability_bits("2")
        self.assertNotIn(BTN_TOOL_FINGER, tb_key)
        self.assertIn(INPUT_PROP_DIRECT, tb_prop)


class TestSystemIntegration(unittest.TestCase):
    def test_touchpad_discovery_excludes_touchbar(self) -> None:
        touchpads = discover_touchpads()
        if not touchpads:
            self.skipTest("No physical touchpad hardware present in this environment")
        names = [tp.name for tp in touchpads]
        self.assertFalse(
            any("Touch Bar" in name for name in names),
            f"Touch Bar should be excluded, got: {touchpads}",
        )

    def test_uinput_open_close(self) -> None:
        if not KeySender.has_permission():
            self.skipTest("/dev/uinput not writable in this environment")
        sender = KeySender()
        self.assertTrue(sender.open(), f"Failed to open uinput: {sender.last_error}")
        self.assertTrue(sender.is_ready)
        sender.close()
        self.assertFalse(sender.is_ready)


if __name__ == "__main__":
    unittest.main(verbosity=2)
