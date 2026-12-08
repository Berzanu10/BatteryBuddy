"""
Razer Barracuda X (2022) battery through its 2.4GHz receiver (1532:0552).

Protocol notes: github.com/leag/razer-barracuda (docs/PROTOCOL.md).
Frames are 64-byte output reports on the vendor interface (usage page 0xFF00):
  01 80 <len> 50 41 <family> <seq> <payload...>
Replies arrive as input reports: an ACK (family 01), then a data frame
  01 80 <len> 50 49 <family> <seq> .. .. .. .. <op lo> 00 <param> 01 <len> <value>

The receiver only forwards battery queries after its route is switched to the
headset (E1 01); the route is always switched back (E1 00) afterwards.
"""

import time
from typing import Optional

import hid

VID, PID = 0x1532, 0x0552
VENDOR_PAGE = 0xFF00
CTRL, DATA = 0x0E, 0x08
LINK, ROUTE = 0xE3, 0xE1
BATTERY, CABLE = 0x21, 0x2A

_seq = [0]


def find_path() -> Optional[bytes]:
    for d in hid.enumerate(VID, PID):
        if d["usage_page"] == VENDOR_PAGE:
            return d["path"]
    return None


def _frame(family: int, payload: list) -> list:
    _seq[0] = (_seq[0] + 1) & 0x7F
    body = [0x50, 0x41, family, _seq[0]] + payload
    p = [0x01, 0x80, len(body)] + body
    return p + [0] * (64 - len(p))


def _exchange(dev, family: int, payload: list, key: int, timeout: float = 1.5) -> Optional[int]:
    while dev.read(64):
        pass
    dev.write(_frame(family, payload))
    end = time.time() + timeout
    while time.time() < end:
        r = dev.read(64)
        if r and len(r) > 16 and r[3:5] == [0x50, 0x49] and r[5] == family and r[13] == key:
            return r[16] if family == DATA else r[14]
        time.sleep(0.005)
    return None


def read_battery(path: bytes) -> Optional[dict]:
    """None: device unusable. {}: headset off. Otherwise percent + charging."""
    dev = hid.device()
    try:
        dev.open_path(path)
    except Exception:
        return None
    try:
        dev.set_nonblocking(True)
        if _exchange(dev, CTRL, [1, LINK], LINK) != 1:
            return {}
        try:
            _exchange(dev, CTRL, [2, ROUTE, 0x01], ROUTE, timeout=0.5)
            level = _exchange(dev, DATA, [0x03, BATTERY, 0x00, 0x00], BATTERY, timeout=2.5)
            cable = _exchange(dev, DATA, [0x03, CABLE, 0x00, 0x00], CABLE, timeout=2.0)
        finally:
            _exchange(dev, CTRL, [2, ROUTE, 0x00], ROUTE, timeout=0.5)
        if level is None or level > 100:
            return {}
        return {"percent": level, "millivolts": None, "charging": cable == 1}
    except Exception:
        return None
    finally:
        dev.close()
