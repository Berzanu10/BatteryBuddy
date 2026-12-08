"""
Battery query for Compx-chip 2.4GHz mice (VID 0x3554, sold under many brands).

The receiver exposes a vendor HID interface (usage page 0xFF02) with a 16-byte
report ID 0x08. Packet: [0x08, cmd, 0 x 14, checksum], checksum = 0x55 - sum.
Command 0x04 asks the mouse for its battery; the reply looks like
  08 04 00 00 00 02 <percent> 01 <mV hi> <mV lo> ...
The mouse only answers while it is awake, so a missing reply means "sleeping".
"""

import time
from typing import Optional

import hid

COMPX_VID = 0x3554
VENDOR_PAGE = 0xFF02
REPORT_ID = 0x08
CMD_BATTERY = 0x04


def _packet(cmd: int) -> list:
    p = [REPORT_ID, cmd] + [0] * 14
    p.append((0x55 - sum(p)) & 0xFF)
    return p


def _has_mouse_protocol(dev) -> bool:
    try:
        desc = dev.get_report_descriptor()
    except Exception:
        return False
    # Look for "Report ID (8)" followed later by an Output item in the descriptor.
    data = bytes(desc)
    return b"\x85\x08" in data and b"\x91" in data[data.index(b"\x85\x08"):]


def find_paths() -> dict:
    paths = {}
    for d in hid.enumerate(COMPX_VID, 0):
        if d["usage_page"] == VENDOR_PAGE:
            paths[d["product_id"]] = d["path"]
    return paths


def read_battery(path: bytes, timeout: float = 1.5) -> Optional[dict]:
    dev = hid.device()
    try:
        dev.open_path(path)
    except Exception:
        return None
    try:
        if not _has_mouse_protocol(dev):
            return None
        dev.set_nonblocking(True)
        while dev.read(64):
            pass
        for _ in range(2):
            dev.write(_packet(CMD_BATTERY))
            end = time.time() + timeout / 2
            while time.time() < end:
                r = dev.read(64)
                if r and len(r) >= 10 and r[0] == REPORT_ID and r[1] == CMD_BATTERY:
                    pct = r[6]
                    if 0 <= pct <= 100:
                        return {"percent": pct, "millivolts": (r[8] << 8) | r[9]}
                time.sleep(0.005)
        return {}
    except Exception:
        return None
    finally:
        dev.close()


def supports_battery(path: bytes) -> bool:
    dev = hid.device()
    try:
        dev.open_path(path)
        return _has_mouse_protocol(dev)
    except Exception:
        return False
    finally:
        dev.close()
