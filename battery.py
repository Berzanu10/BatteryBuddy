"""
Battery level detection for Windows wireless devices.
Uses Windows PnP API via PowerShell to read device battery levels.
"""

import subprocess
import json
import re
from dataclasses import dataclass, asdict
from typing import List, Optional


@dataclass
class DeviceInfo:
    name: str
    device_type: str
    battery_level: Optional[int]
    is_connected: bool
    vendor_id: str
    product_id: str

    def to_dict(self):
        return asdict(self)


VENDOR_NAMES = {
    "046D": "Logitech",
    "1532": "Razer",
    "1038": "SteelSeries",
    "1B1C": "Corsair",
    "0951": "HyperX",
    "28DE": "Valve",
    "054C": "Sony",
    "045E": "Microsoft",
    "2DC8": "8BitDo",
    "3554": "Redragon",
    "1A34": "CHERRY",
}

TYPE_KEYWORDS = {
    "mouse": ["mouse", "fare", "maus", "deathadder", "viper", "basilisk", "g pro", "g502", "g305", "orochi"],
    "keyboard": ["keyboard", "klavye", "tastatur", "huntsman", "blackwidow", "k95", "g915", "ducky"],
    "headset": ["headset", "headphone", "kulakl", "audio", "barracuda", "kraken", "blackshark", "arctis"],
    "gamepad": ["gamepad", "controller", "joystick", "oyun kolu", "xbox", "dualsense"],
}


def classify_device_type(name: str, device_class: str) -> str:
    name_lower = name.lower()
    for dtype, keywords in TYPE_KEYWORDS.items():
        for kw in keywords:
            if kw in name_lower:
                return dtype
    class_lower = device_class.lower()
    if "mouse" in class_lower:
        return "mouse"
    if "keyboard" in class_lower:
        return "keyboard"
    return "peripheral"


def get_friendly_name(name: str, vid: str, pid: str) -> str:
    vendor = VENDOR_NAMES.get(vid.upper(), "")
    generic_names = [
        "hid uyumlu", "hid-compliant", "usb giriş", "usb input",
        "hid uyumlu fare", "hid uyumlu satıcı", "hid klavye",
        "hid keyboard", "hid-compliant mouse",
    ]
    is_generic = any(g in name.lower() for g in generic_names)
    if is_generic and vendor:
        dtype = classify_device_type(name, "")
        type_names = {
            "mouse": "Mouse",
            "keyboard": "Keyboard",
            "headset": "Headset",
            "gamepad": "Gamepad",
            "peripheral": "Device",
        }
        return f"{vendor} {type_names.get(dtype, 'Device')}"
    if vendor and vendor.lower() not in name.lower():
        return f"{vendor} {name}"
    return name


PS_SCRIPT = r"""
$results = @()
$seen = @{}
$allDevs = Get-PnpDevice -PresentOnly | Where-Object {
    $_.Status -eq 'OK' -and
    ($_.Class -eq 'Mouse' -or $_.Class -eq 'Keyboard' -or $_.Class -eq 'HIDClass' -or $_.Class -eq 'Bluetooth') -and
    $_.InstanceId -match 'HID\\VID_|BTHLE'
}
$batteryCache = @{}
foreach ($d in $allDevs) {
    try {
        $bp = Get-PnpDeviceProperty -InstanceId $d.InstanceId -KeyName '{104EA319-6EE2-4701-BD47-8DDBF425BBE5} 2' -ErrorAction Stop
        if ($bp.Data -ne $null -and $bp.Type -ne 'Empty') {
            $devVid = ''; $devPid = ''
            if ($d.InstanceId -match 'VID_([0-9A-Fa-f]{4})') { $devVid = $Matches[1] }
            if ($d.InstanceId -match 'PID_([0-9A-Fa-f]{4})') { $devPid = $Matches[1] }
            $batteryCache["$devVid`:$devPid"] = [int]$bp.Data
        }
    } catch {}
}
foreach ($d in $allDevs) {
    $devVid = ''; $devPid = ''
    if ($d.InstanceId -match 'VID_([0-9A-Fa-f]{4})') { $devVid = $Matches[1] }
    if ($d.InstanceId -match 'PID_([0-9A-Fa-f]{4})') { $devPid = $Matches[1] }
    if ($devVid -eq '' -or $devPid -eq '') { continue }
    $key = "$devVid`:$devPid`:$($d.Class)"
    if ($seen.ContainsKey($key)) { continue }
    $seen[$key] = $true
    $battery = $batteryCache["$devVid`:$devPid"]
    $results += @{
        Name = $d.FriendlyName
        Battery = $battery
        Class = $d.Class
        VID = $devVid.ToUpper()
        PID = $devPid.ToUpper()
    }
}
$results | ConvertTo-Json -Depth 3 -Compress
"""


def scan_devices() -> List[DeviceInfo]:
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "[Console]::OutputEncoding = [Text.Encoding]::UTF8; " + PS_SCRIPT],
            capture_output=True, text=True, timeout=15,
            encoding="utf-8", errors="replace",
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        raw = result.stdout.strip() if result.stdout else ""
        if not raw:
            return []
        data = json.loads(raw)
        if isinstance(data, dict):
            data = [data]
    except (subprocess.TimeoutExpired, json.JSONDecodeError, FileNotFoundError, OSError):
        return []

    grouped: dict[str, list] = {}
    for item in data:
        vid = item.get("VID", "")
        pid = item.get("PID", "")
        key = f"{vid}:{pid}"
        grouped.setdefault(key, []).append(item)

    devices = []
    for key, items in grouped.items():
        typed = [i for i in items if i.get("Class") in ("Mouse", "Keyboard")]
        best = typed[0] if typed else items[0]

        vid = best.get("VID", "")
        pid = best.get("PID", "")
        raw_name = best.get("Name", "Unknown Device")
        device_class = best.get("Class", "")
        battery = best.get("Battery")
        if battery is None:
            for i in items:
                if i.get("Battery") is not None:
                    battery = i["Battery"]
                    break

        friendly = get_friendly_name(raw_name, vid, pid)
        dtype = classify_device_type(raw_name, device_class)

        devices.append(DeviceInfo(
            name=friendly,
            device_type=dtype,
            battery_level=int(battery) if battery is not None else None,
            is_connected=True,
            vendor_id=vid,
            product_id=pid,
        ))

    return devices


def _merge_hid_battery(devices: List[DeviceInfo]) -> List[DeviceInfo]:
    try:
        from razer import scan_razer_devices, RAZER_VID
    except ImportError:
        return devices

    razer_devs = scan_razer_devices()
    razer_map = {}
    for rd in razer_devs:
        key = f"{rd['vendor_id']}:{rd['product_id']}"
        razer_map[key] = rd

    for dev in devices:
        key = f"{dev.vendor_id}:{dev.product_id}"
        if key in razer_map:
            rd = razer_map.pop(key)
            if rd["battery_level"] is not None:
                dev.battery_level = rd["battery_level"]
            if rd["name"] and "Device" not in rd["name"]:
                dev.name = rd["name"]

    for rd in razer_map.values():
        devices.append(DeviceInfo(
            name=rd["name"],
            device_type=rd["device_type"],
            battery_level=rd["battery_level"],
            is_connected=True,
            vendor_id=rd["vendor_id"],
            product_id=rd["product_id"],
        ))

    return devices


def get_all_devices() -> List[DeviceInfo]:
    devices = scan_devices()
    devices = _merge_hid_battery(devices)
    return devices


if __name__ == "__main__":
    devs = get_all_devices()
    for d in devs:
        print(f"{d.name} ({d.device_type}) - Battery: {d.battery_level}%"
              if d.battery_level is not None
              else f"{d.name} ({d.device_type}) - Battery: N/A")
