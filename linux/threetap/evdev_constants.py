"""Linux evdev and uinput constants and ioctl helpers."""

import fcntl
import struct

# Event types
EV_SYN = 0x00
EV_KEY = 0x01
EV_ABS = 0x03

# Synchronization events
SYN_REPORT = 0x00
SYN_DROPPED = 0x03

# Keys and buttons
KEY_ENTER = 28
BTN_LEFT = 0x110
BTN_TOOL_FINGER = 0x145
BTN_TOUCH = 0x14A

# Multitouch absolute axes (Protocol B)
ABS_MT_SLOT = 0x2F
ABS_MT_POSITION_X = 0x35
ABS_MT_POSITION_Y = 0x36
ABS_MT_TRACKING_ID = 0x39

# Input device properties
INPUT_PROP_DIRECT = 0x01

# Bus types
BUS_VIRTUAL = 0x06

# struct input_event on 64-bit Linux: timeval (2 x long) + u16 + u16 + s32 = 24 bytes
INPUT_EVENT_FORMAT = "llHHi"
INPUT_EVENT_SIZE = struct.calcsize(INPUT_EVENT_FORMAT)

# struct input_absinfo: 6 x s32 = 24 bytes
ABSINFO_FORMAT = "iiiiii"
ABSINFO_SIZE = struct.calcsize(ABSINFO_FORMAT)

# Linux _IOC macros (consistent across x86_64 and aarch64)
_IOC_NONE = 0
_IOC_WRITE = 1
_IOC_READ = 2


def _ioc(direction: int, ioc_type: int, nr: int, size: int) -> int:
    return (direction << 30) | (size << 16) | (ioc_type << 8) | nr


def _io(ioc_type: str, nr: int) -> int:
    return _ioc(_IOC_NONE, ord(ioc_type), nr, 0)


def _ior(ioc_type: str, nr: int, size: int) -> int:
    return _ioc(_IOC_READ, ord(ioc_type), nr, size)


def _iow(ioc_type: str, nr: int, size: int) -> int:
    return _ioc(_IOC_WRITE, ord(ioc_type), nr, size)


# evdev ioctls
def eviocgabs(axis: int) -> int:
    return _ior("E", 0x40 + axis, ABSINFO_SIZE)


# uinput ioctls
UI_DEV_CREATE = _io("U", 1)
UI_DEV_DESTROY = _io("U", 2)
UI_DEV_SETUP = _iow("U", 3, 92)  # sizeof(struct uinput_setup) == 92
UI_SET_EVBIT = _iow("U", 100, 4)
UI_SET_KEYBIT = _iow("U", 101, 4)


def get_abs_range(fd: int, axis: int) -> tuple[int, int]:
    """Return (minimum, maximum) for an ABS axis via EVIOCGABS."""
    buf = bytearray(ABSINFO_SIZE)
    fcntl.ioctl(fd, eviocgabs(axis), buf)
    _val, minimum, maximum, _fuzz, _flat, _res = struct.unpack(ABSINFO_FORMAT, buf)
    return minimum, maximum
