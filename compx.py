"""
Battery queries for Compx-chip 2.4GHz receivers (VID 0x3554, sold under many brands).

Both protocols live on the receiver's vendor HID interface (usage page 0xFF02).

Mouse receivers use a 16-byte report 0x08, checksum = 0x55 - sum:
  -> 08 04 00.. <sum>          (battery)
  <- 08 04 00 00 00 02 <pct> <charging> <mV hi> <mV lo> ...

Keyboard receivers use a 19-byte report 0x13, checksum = sum:
  -> 13 07 01 00.. <sum>       (presence)   <- 13 07 01 00 01 <online> ...
  -> 13 4A 01 00.. <sum>       (battery)    <- 13 4A 01 00 02 <pct> ...

Devices only answer while awake; no reply means "sleeping".
"""

import ctypes
import time
from typing import Optional

import hid

COMPX_VID = 0x3554
VENDOR_PAGE = 0xFF02
MOUSE, KEYBOARD = "mouse", "keyboard"


def find_paths() -> dict:
    return {d["product_id"]: d["path"]
            for d in hid.enumerate(COMPX_VID, 0) if d["usage_page"] == VENDOR_PAGE}


def _protocol(dev) -> Optional[str]:
    try:
        desc = bytes(dev.get_report_descriptor())
    except Exception:
        return None
    if b"\x85\x08" in desc:
        return MOUSE
    if b"\x85\x13" in desc:
        return KEYBOARD
    return None


def protocol_for(path: bytes) -> Optional[str]:
    dev = hid.device()
    try:
        dev.open_path(path)
        return _protocol(dev)
    except Exception:
        return None
    finally:
        dev.close()


def _any_key_held() -> bool:
    get = ctypes.windll.user32.GetAsyncKeyState
    return any(get(vk) & 0x8000 for vk in range(0x08, 0xFF))


def _request(dev, packet: list, report_id: int, cmd: int, timeout: float) -> Optional[list]:
    while dev.read(64):
        pass
    dev.write(packet)
    end = time.time() + timeout
    while time.time() < end:
        r = dev.read(64)
        if r and len(r) >= 7 and r[0] == report_id and r[1] == cmd:
            return r
        time.sleep(0.005)
    return None


def _mouse_packet(cmd: int) -> list:
    p = [0x08, cmd] + [0] * 14
    return p + [(0x55 - sum(p)) & 0xFF]


def _keyboard_packet(cmd: int) -> list:
    p = [0x13, cmd, 0x01] + [0] * 16
    return p + [sum(p) & 0xFF]


def _read_mouse(dev) -> dict:
    for _ in range(2):
        r = _request(dev, _mouse_packet(0x04), 0x08, 0x04, 0.75)
        if r and len(r) >= 10 and r[6] <= 100:
            # r[7] was 01 while the mouse was on its cable and 00 off it.
            return {"percent": r[6], "millivolts": (r[8] << 8) | r[9], "charging": r[7] == 1}
    return {}


def _read_keyboard(dev) -> dict:
    # A query while a key is down can drop that key's release event.
    if _any_key_held():
        return {"busy": True}
    r = _request(dev, _keyboard_packet(0x07), 0x13, 0x07, 2.5)
    if not r or r[5] != 0x01:
        return {}
    r = _request(dev, _keyboard_packet(0x4A), 0x13, 0x4A, 2.5)
    if r and r[5] <= 100:
        return {"percent": r[5], "millivolts": None}
    return {}


def read_battery(path: bytes) -> Optional[dict]:
    """None: not a supported receiver. {}: no reply. {"busy": True}: skipped."""
    dev = hid.device()
    try:
        dev.open_path(path)
    except Exception:
        return None
    try:
        proto = _protocol(dev)
        if proto is None:
            return None
        dev.set_nonblocking(True)
        return _read_mouse(dev) if proto == MOUSE else _read_keyboard(dev)
    except Exception:
        return None
    finally:
        dev.close()
