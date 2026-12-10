"""
Wireless device discovery and battery reading for Windows.

Devices are discovered through hidapi. Battery comes from:
  - vendor protocols we know (Compx 2.4GHz mice, see compx.py)
  - Windows' DEVPKEY_Device_BatteryLevel (mostly Bluetooth LE devices)
Readings are cached on disk so a sleeping mouse still shows its last value.
"""

import json
import os
import re
import subprocess
import threading
import time
from dataclasses import asdict, dataclass
from typing import Dict, List, Optional

import hid

import compx
import gamepads
import razer_headset
from estimate import VoltageEstimator

CACHE_PATH = os.path.join(
    os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "BatteryBuddy", "cache.json"
)
_estimator = VoltageEstimator(os.path.dirname(CACHE_PATH))

WIRELESS_HINTS = ("2.4", "wireless", "receiver", "dongle", "hyperspeed",
                  "lightspeed", "slipstream", "bluetooth")
HEADSET_HINTS = ("headset", "headphone", "barracuda", "kraken", "blackshark",
                 "arctis", "cloud", "audio", "nari")
GENERIC_NAMES = ("wireless receiver", "usb receiver", "receiver", "2.4g", "dongle")
TYPE_TR = {"mouse": "Fare", "keyboard": "Klavye", "headset": "Kulaklık",
           "gamepad": "Oyun Kolu", "peripheral": "Cihaz"}

_lock = threading.Lock()


@dataclass
class DeviceInfo:
    name: str
    device_type: str
    battery_level: Optional[int]
    status: str  # "ok" | "sleeping" | "unsupported" | "wired"
    millivolts: Optional[int]
    last_seen: Optional[float]
    vendor_id: str
    product_id: str
    approximate: bool = False
    charging: bool = False
    connected: bool = True  # still worth showing on the taskbar strip
    estimate: Optional[int] = None  # finer percent from voltage, within the firmware's 5% step

    def to_dict(self):
        return asdict(self)


def _load_cache() -> Dict[str, dict]:
    try:
        with open(CACHE_PATH, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save_cache(cache: Dict[str, dict]) -> None:
    try:
        os.makedirs(os.path.dirname(CACHE_PATH), exist_ok=True)
        with open(CACHE_PATH, "w", encoding="utf-8") as f:
            json.dump(cache, f)
    except OSError:
        pass


def _classify(name: str, usages: set, iface0_usages: set) -> str:
    lower = name.lower()
    if any(h in lower for h in HEADSET_HINTS):
        return "headset"
    for pool in (iface0_usages, usages):
        if (0x01, 0x02) in pool:
            return "mouse"
        if (0x01, 0x06) in pool:
            return "keyboard"
        if (0x01, 0x04) in pool or (0x01, 0x05) in pool:
            return "gamepad"
    return "peripheral"


def _clean_name(raw: str, dtype: str) -> str:
    name = re.sub(r"[_ ]?2\.4G$", "", raw.strip(), flags=re.IGNORECASE).strip()
    if not name or name.lower() in GENERIC_NAMES or name.lower().startswith("2.4g"):
        return f"Kablosuz {TYPE_TR[dtype]}"
    return name


def _hid_devices() -> List[dict]:
    grouped: Dict[tuple, dict] = {}
    for d in hid.enumerate():
        key = (d["vendor_id"], d["product_id"])
        g = grouped.setdefault(key, {"name": "", "usages": set(), "iface0": set(),
                                     "xinput": False, "pad_path": None})
        if d["product_string"] and not g["name"]:
            g["name"] = d["product_string"]
        usage = (d["usage_page"], d["usage"])
        g["usages"].add(usage)
        if d["interface_number"] in (0, -1):
            g["iface0"].add(usage)
        if b"IG_" in d["path"].upper():
            g["xinput"] = True
        if usage in ((0x01, 0x04), (0x01, 0x05)):
            g["pad_path"] = d["path"]

    compx_paths = compx.find_paths()
    result = []
    for (vid, pid), g in grouped.items():
        name = g["name"]
        if g["xinput"] or "update" in name.lower():
            continue
        if not any(page < 0xFF00 for page, _ in g["usages"]):
            continue
        is_compx = vid == compx.COMPX_VID
        is_pad = g["pad_path"] is not None
        if not (is_compx or is_pad or any(h in name.lower() for h in WIRELESS_HINTS)):
            continue
        dtype = _classify(name, g["usages"], g["iface0"])
        sony = gamepads.sony_name(pid) if vid == gamepads.SONY_VID else None
        result.append({
            "vid": vid, "pid": pid, "type": dtype,
            "name": sony or _clean_name(name, dtype),
            "compx_path": compx_paths.get(pid) if is_compx else None,
            "sony_path": g["pad_path"] if sony else None,
            "razer_path": razer_headset.find_path()
                          if (vid, pid) == (razer_headset.VID, razer_headset.PID) else None,
        })
    return result


PNP_SCRIPT = r"""
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$out = @()
Get-PnpDevice -PresentOnly -Class Bluetooth,HIDClass,AudioEndpoint -ErrorAction SilentlyContinue |
  Where-Object { $_.Status -eq 'OK' } | ForEach-Object {
    $p = Get-PnpDeviceProperty -InstanceId $_.InstanceId -KeyName '{104EA319-6EE2-4701-BD47-8DDBF425BBE5} 2' -ErrorAction SilentlyContinue
    if ($p -and $p.Type -ne 'Empty' -and $p.Data -ne $null) {
      $out += @{ Name = $_.FriendlyName; Battery = [int]$p.Data }
    }
  }
$out | ConvertTo-Json -Compress
"""


def _pnp_battery_devices() -> List[dict]:
    try:
        r = subprocess.run(
            ["powershell", "-NoProfile", "-Command", PNP_SCRIPT],
            capture_output=True, encoding="utf-8", errors="replace", timeout=20,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        data = json.loads(r.stdout.strip() or "[]")
    except (subprocess.TimeoutExpired, ValueError, OSError):
        return []
    return [data] if isinstance(data, dict) else data


PNP_INTERVAL = 120
_pnp_state = {"result": [], "ts": 0.0, "running": False}


def _refresh_pnp() -> None:
    result = _pnp_battery_devices()
    _pnp_state.update(result=result, ts=time.time(), running=False)


def _pnp_cached() -> List[dict]:
    if not _pnp_state["running"] and time.time() - _pnp_state["ts"] > PNP_INTERVAL:
        _pnp_state["running"] = True
        threading.Thread(target=_refresh_pnp, daemon=True).start()
    return _pnp_state["result"]


def _headset(key: str, cache: Dict[str, dict]):
    """The headset monitor only listens, so it knows link and percent only after the receiver
    reports a change. Until then the last values saved in the disk cache stand in."""
    s = razer_headset.monitor().snapshot()
    prev = cache.get(key, {})
    new = dict(prev)
    if s["percent"] is not None:
        new.update(percent=s["percent"], millivolts=None, ts=s["ts"])
    if s["charging"] is not None:
        new["charging"] = bool(s["charging"])
    if s["link"] is not None:
        new["link"] = s["link"]
    if "percent" in new and new != prev:
        cache[key] = new
    cached = cache.get(key)
    link = s["link"] if s["link"] is not None else (cached or {}).get("link")
    status = "ok" if link == 1 and cached else "sleeping"
    if not cached:
        return status, None, None, False
    return status, cached["percent"], cached["ts"], status == "ok" and cached.get("charging", False)


def get_all_devices() -> List[DeviceInfo]:
    with _lock:
        cache = _load_cache()
        devices = []

        for d in _hid_devices():
            key = f"{d['vid']:04X}:{d['pid']:04X}"
            level = mv = seen = est = None
            status = "unsupported"

            reading = compx.read_battery(d["compx_path"]) if d["compx_path"] else None
            if reading is not None:
                cached = cache.get(key)
                if "percent" in reading:
                    est = None
                    if reading.get("millivolts"):
                        est = _estimator.update(key, reading["percent"], reading["millivolts"],
                                                reading.get("charging", False))
                    cache[key] = {**reading, "estimate": est, "ts": time.time()}
                    status = "ok"
                elif reading.get("busy") and cached:
                    status = "ok"
                else:
                    status = "sleeping"
                cached = cache.get(key)
                charging = False
                if cached:
                    level, mv, seen = cached["percent"], cached["millivolts"], cached["ts"]
                    est = cached.get("estimate")
                    charging = status == "ok" and cached.get("charging", False)
            else:
                charging = False

            # A Compx mouse stops answering after about a minute idle. Asleep it draws
            # almost nothing, so its last reading stays valid; keep it while the
            # receiver is plugged in and a reading exists.
            connected = status == "ok" or seen is not None

            if d["razer_path"]:
                status, level, seen, charging = _headset(key, cache)
                connected = status == "ok"  # the receiver reports the link outright

            if d["sony_path"]:
                sony = gamepads.sony_battery(d["sony_path"], d["pid"])
                if sony:
                    level, charging, seen, status = sony["percent"], sony["charging"], time.time(), "ok"
                    connected = True

            devices.append(DeviceInfo(
                name=d["name"], device_type=d["type"], battery_level=level,
                status=status, millivolts=mv, last_seen=seen,
                vendor_id=f"{d['vid']:04X}", product_id=f"{d['pid']:04X}",
                charging=charging, connected=connected, estimate=est,
            ))

        for pad in gamepads.xinput_controllers():
            devices.append(DeviceInfo(
                name=pad["name"], device_type="gamepad", battery_level=pad["battery_level"],
                status="wired" if pad["wired"] else "ok", millivolts=None,
                last_seen=time.time(), vendor_id="", product_id="",
                approximate=True,
            ))

        for p in _pnp_cached():
            name = p.get("Name") or "Bluetooth Cihaz"
            devices.append(DeviceInfo(
                name=name, device_type=_classify(name, set(), set()),
                battery_level=p.get("Battery"), status="ok", millivolts=None,
                last_seen=time.time(), vendor_id="", product_id="",
            ))

        _save_cache(cache)

    order = {"ok": 0, "sleeping": 1, "wired": 2, "unsupported": 3}
    devices.sort(key=lambda x: (order[x.status], x.name))
    return devices


if __name__ == "__main__":
    for d in get_all_devices():
        extra = f" {d.millivolts} mV" if d.millivolts else ""
        print(f"{d.name} ({d.device_type}) [{d.status}] battery={d.battery_level}{extra}")
