"""
Game controller battery:
  - XInput (Xbox and Xbox-mode controllers): 4 coarse levels from Windows.
  - Sony DualShock 4 / DualSense over USB or Bluetooth: battery nibble in the
    regular input report, so it is read passively without sending anything.
"""

import ctypes
from ctypes import wintypes
from typing import List, Optional

import hid

SONY_VID = 0x054C
DS4_PIDS = {0x05C4: "DualShock 4", 0x09CC: "DualShock 4"}
DUALSENSE_PIDS = {0x0CE6: "DualSense", 0x0DF2: "DualSense Edge"}

XINPUT_LEVEL_PERCENT = {0: 5, 1: 25, 2: 60, 3: 100}
BATTERY_TYPE_WIRED = 1


class _Gamepad(ctypes.Structure):
    _fields_ = [("wButtons", wintypes.WORD), ("bLeftTrigger", ctypes.c_ubyte),
                ("bRightTrigger", ctypes.c_ubyte), ("sThumbLX", ctypes.c_short),
                ("sThumbLY", ctypes.c_short), ("sThumbRX", ctypes.c_short),
                ("sThumbRY", ctypes.c_short)]


class _State(ctypes.Structure):
    _fields_ = [("dwPacketNumber", wintypes.DWORD), ("Gamepad", _Gamepad)]


class _Battery(ctypes.Structure):
    _fields_ = [("BatteryType", ctypes.c_ubyte), ("BatteryLevel", ctypes.c_ubyte)]


def _xinput():
    for dll in ("xinput1_4", "xinput1_3", "xinput9_1_0"):
        try:
            return getattr(ctypes.windll, dll)
        except OSError:
            continue
    return None


def xinput_controllers() -> List[dict]:
    lib = _xinput()
    if lib is None or not hasattr(lib, "XInputGetBatteryInformation"):
        return []
    found = []
    for i in range(4):
        if lib.XInputGetState(i, ctypes.byref(_State())) != 0:
            continue
        info = _Battery()
        lib.XInputGetBatteryInformation(i, 0, ctypes.byref(info))
        wired = info.BatteryType == BATTERY_TYPE_WIRED
        level = None if wired else XINPUT_LEVEL_PERCENT.get(info.BatteryLevel)
        found.append({
            "name": f"Oyun Kolu {i + 1}",
            "battery_level": level,
            "approximate": True,
            "charging": False,
            "wired": wired,
            "key": f"XINPUT:{i}",
        })
    return found


def _decode_sony(pid: int, report: list) -> Optional[dict]:
    if not report:
        return None
    rid = report[0]
    if pid in DS4_PIDS:
        offset = {0x01: 30, 0x11: 32}.get(rid)
        if offset is None or len(report) <= offset:
            return None
        raw = report[offset]
        level, cable = raw & 0x0F, bool(raw & 0x10)
        pct = 100 if level >= 10 else level * 10 + 5
        return {"percent": pct, "charging": cable and level < 11}
    if pid in DUALSENSE_PIDS:
        offset = {0x01: 53, 0x31: 54}.get(rid)
        if offset is None or len(report) <= offset:
            return None
        raw = report[offset]
        level, state = raw & 0x0F, raw >> 4
        pct = 100 if state == 0x2 else min(level * 10 + 5, 100)
        return {"percent": pct, "charging": state == 0x1}
    return None


def sony_battery(path: bytes, pid: int) -> Optional[dict]:
    dev = hid.device()
    try:
        dev.open_path(path)
        for _ in range(5):
            decoded = _decode_sony(pid, dev.read(128, 250))
            if decoded:
                return decoded
    except Exception:
        return None
    finally:
        dev.close()
    return None


def sony_name(pid: int) -> Optional[str]:
    return DS4_PIDS.get(pid) or DUALSENSE_PIDS.get(pid)
