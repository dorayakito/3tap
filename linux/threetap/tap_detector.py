"""Multitouch Protocol B 3-finger tap detector.

Mirrors the tap filtering logic from macOS 3Tap (CMultitouch.m):
- Requires 3 simultaneous contacts without exceeding 3 fingers during the gesture.
- Measures normalized finger displacement on [0, 1] x [0, 1] against max_movement.
- Fires on full lift-off (0 touches) when duration is within [min_duration, max_duration].
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .evdev_constants import (
    ABS_MT_POSITION_X,
    ABS_MT_POSITION_Y,
    ABS_MT_SLOT,
    ABS_MT_TRACKING_ID,
    BTN_TOUCH,
    EV_ABS,
    EV_KEY,
    EV_SYN,
    SYN_DROPPED,
    SYN_REPORT,
)


@dataclass
class SlotState:
    tracking_id: int = -1
    raw_x: int = 0
    raw_y: int = 0
    has_x: bool = False
    has_y: bool = False


class ThreeFingerTapDetector:
    """Pure state machine for Linux MT Protocol B evdev streams."""

    def __init__(
        self,
        min_x: int = 0,
        max_x: int = 1000,
        min_y: int = 0,
        max_y: int = 1000,
        min_duration: float = 0.02,
        max_duration: float = 0.35,
        max_movement: float = 0.06,
    ) -> None:
        self.min_x = min_x
        self.span_x = float(max_x - min_x) if max_x > min_x else 1.0
        self.min_y = min_y
        self.span_y = float(max_y - min_y) if max_y > min_y else 1.0

        self.min_duration = min_duration
        self.max_duration = max_duration
        self.max_movement = max_movement

        self._current_slot: int = 0
        self._slots: dict[int, SlotState] = {}
        self._btn_touch_released: bool = False

        self._is_tracking: bool = False
        self._tap_start_time: float = 0.0
        self._start_positions: dict[int, tuple[float, float]] = {}
        self._drag_detected: bool = False
        self._max_touches_seen: int = 0
        self._contaminated: bool = False

    def reset(self) -> None:
        self._current_slot = 0
        self._slots.clear()
        self._btn_touch_released = False
        self._reset_gesture()

    def _reset_gesture(self) -> None:
        self._is_tracking = False
        self._tap_start_time = 0.0
        self._start_positions.clear()
        self._drag_detected = False
        self._max_touches_seen = 0
        self._contaminated = False

    def _slot(self, slot_id: int) -> SlotState:
        state = self._slots.get(slot_id)
        if state is None:
            state = SlotState()
            self._slots[slot_id] = state
        return state

    def _normalized_pos(self, slot: SlotState) -> tuple[float, float]:
        nx = (slot.raw_x - self.min_x) / self.span_x
        ny = (slot.raw_y - self.min_y) / self.span_y
        return nx, ny

    def process_event(
        self, ev_type: int, code: int, value: int, timestamp: float
    ) -> bool:
        """Feed one input_event. Returns True iff a valid 3-finger tap completed."""
        if ev_type == EV_ABS:
            if code == ABS_MT_SLOT:
                self._current_slot = value
            elif code == ABS_MT_TRACKING_ID:
                slot = self._slot(self._current_slot)
                slot.tracking_id = value
                # Keep raw_x/raw_y & has_x/has_y intact: Linux MT Protocol B
                # omits unchanged axes if a new touch lands at the same coordinate.
            elif code == ABS_MT_POSITION_X:
                slot = self._slot(self._current_slot)
                slot.raw_x = value
                slot.has_x = True
            elif code == ABS_MT_POSITION_Y:
                slot = self._slot(self._current_slot)
                slot.raw_y = value
                slot.has_y = True
            return False

        if ev_type == EV_KEY and code == BTN_TOUCH and value == 0:
            self._btn_touch_released = True
            return False

        if ev_type == EV_SYN:
            if code == SYN_DROPPED:
                self.reset()
                return False
            if code == SYN_REPORT:
                return self._commit_frame(timestamp)

        return False

    def _commit_frame(self, timestamp: float) -> bool:
        if self._btn_touch_released:
            self._btn_touch_released = False
            for slot in self._slots.values():
                slot.tracking_id = -1

        active = [
            (slot_id, slot)
            for slot_id, slot in self._slots.items()
            if slot.tracking_id >= 0
        ]
        num_touches = len(active)

        if num_touches > 3:
            self._max_touches_seen = max(self._max_touches_seen, num_touches)
            self._drag_detected = True
            self._contaminated = True
            return False

        if num_touches == 3:
            if not self._is_tracking and not self._contaminated:
                self._is_tracking = True
                self._tap_start_time = timestamp
                self._drag_detected = False
                self._max_touches_seen = 3
                self._start_positions = {}
                for _slot_id, slot in active:
                    if slot.has_x and slot.has_y:
                        self._start_positions[slot.tracking_id] = self._normalized_pos(slot)
            elif self._is_tracking:
                self._check_movement(active)
            return False

        if 0 < num_touches < 3:
            if self._is_tracking:
                self._check_movement(active)
            return False

        # num_touches == 0 -> all fingers lifted
        fired = False
        if self._is_tracking:
            duration = timestamp - self._tap_start_time
            if (
                not self._drag_detected
                and not self._contaminated
                and self._max_touches_seen == 3
                and self.min_duration <= duration <= self.max_duration
            ):
                fired = True
        self._reset_gesture()
        return fired

    def _check_movement(self, active: list[tuple[int, SlotState]]) -> None:
        for _slot_id, slot in active:
            if not (slot.has_x and slot.has_y):
                continue
            pos = self._normalized_pos(slot)
            start = self._start_positions.get(slot.tracking_id)
            if start is None:
                self._start_positions[slot.tracking_id] = pos
                continue
            dx = pos[0] - start[0]
            dy = pos[1] - start[1]
            if math.hypot(dx, dy) > self.max_movement:
                self._drag_detected = True
                return
