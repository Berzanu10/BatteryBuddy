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

Get-PnpDevice -PresentOnly | Where-Object {
    $_.Status -eq 'OK' -and
    ($_.Class -eq 'Mouse' -or $_.Class -eq 'Keyboard' -or $_.Class -eq 'HIDClass' -or $_.Class -eq 'Bluetooth') -and
    $_.InstanceId -match 'HID\\VID_|BTHLE'
} | ForEach-Object {
    $vid = ''
    $pid = ''
    if ($_.InstanceId -match 'VID_([0-9A-Fa-f]{4})') { $vid = $Matches[1] }
    if ($_.InstanceId -match 'PID_([0-9A-Fa-f]{4})') { $pid = $Matches[1] }

    if ($vid -eq '' -or $pid -eq '') { return }

    $key = "$vid`:$pid`:$($_.Class)"
    if ($seen.ContainsKey($key)) { return }
    $seen[$key] = $true

    $battery = $null

    # Try direct battery property
    try {
        $bp = Get-PnpDeviceProperty -InstanceId $_.InstanceId -KeyName '{104EA319-6EE2-4701-BD47-8DDBF425BBE5} 2' -ErrorAction Stop
        if ($bp.Data -ne $null -and $bp.Type -ne 'Empty') { $battery = [int]$bp.Data }
    } catch {}

    # Try sibling devices with same VID:PID for battery
    if ($battery -eq $null) {
        $siblings = Get-PnpDevice -PresentOnly | Where-Object {
            $_.InstanceId -match "VID_$vid" -and $_.InstanceId -match "PID_$pid" -and $_.Status -eq 'OK'
        }
        foreach ($sib in $siblings) {
            try {
                $bp = Get-PnpDeviceProperty -InstanceId $sib.InstanceId -KeyName '{104EA319-6EE2-4701-BD47-8DDBF425BBE5} 2' -ErrorAction Stop
                if ($bp.Data -ne $null -and $bp.Type -ne 'Empty') {
                    $battery = [int]$bp.Data
                    break
                }
            } catch {}
        }
    }

    $results += @{
        Name = $_.FriendlyName
        Battery = $battery
        Class = $_.Class
        VID = $vid.ToUpper()
        PID = $pid.ToUpper()
    }
}

$results | ConvertTo-Json -Depth 3 -Compress
"""


def scan_devices() -> List[DeviceInfo]:
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", PS_SCRIPT],
            capture_output=True, text=True, timeout=15,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        raw = result.stdout.strip()
        if not raw:
            return []
        data = json.loads(raw)
        if isinstance(data, dict):
            data = [data]
    except (subprocess.TimeoutExpired, json.JSONDecodeError, FileNotFoundError):
        return []

    seen_keys = set()
    devices = []
    for item in data:
        vid = item.get("VID", "")
        pid = item.get("PID", "")
        key = f"{vid}:{pid}"
        if key in seen_keys:
            continue
        seen_keys.add(key)

        raw_name = item.get("Name", "Unknown Device")
        device_class = item.get("Class", "")
        battery = item.get("Battery")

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


if __name__ == "__main__":
    devs = scan_devices()
    for d in devs:
        print(f"{d.name} ({d.device_type}) - Battery: {d.battery_level}%"
              if d.battery_level is not None
              else f"{d.name} ({d.device_type}) - Battery: N/A")
