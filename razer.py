"""
Razer HID protocol for battery level reading.
Works with wireless Razer mice/keyboards connected via USB dongle.
Protocol reverse-engineered from the OpenRazer project.
"""

from typing import Optional

RAZER_VID = 0x1532

WIRELESS_RECEIVER_PIDS = {
    0x0083, 0x0084, 0x0090, 0x0091,  # older receivers
}

WIRELESS_MOUSE_PIDS = {
    0x007A, 0x007B, 0x007C, 0x007D,  # Mamba/Viper family
    0x008A, 0x008B, 0x008C, 0x008F,  # DeathAdder family
    0x0092, 0x0093, 0x0094, 0x0095,  # Naga family
    0x00A5, 0x00A6, 0x00B6, 0x00B9,  # Basilisk family
    0x00AA, 0x00AB, 0x0088, 0x0089,  # Orochi family
    0x0552, 0x0553, 0x0554, 0x0555,  # newer wireless mice
    0x009A, 0x009C, 0x00AF, 0x00B3,  # misc wireless
}

WIRELESS_KEYBOARD_PIDS = {
    0x0237, 0x0239, 0x023A, 0x023B,  # BlackWidow
    0x0266, 0x0269, 0x026A, 0x026B,  # Huntsman
    0x024E, 0x0256, 0x0258,          # DeathStalker
}

ALL_KNOWN_WIRELESS = WIRELESS_MOUSE_PIDS | WIRELESS_KEYBOARD_PIDS | WIRELESS_RECEIVER_PIDS


def _crc(buf: bytes) -> int:
    crc = 0
    for i in range(2, 88):
        crc ^= buf[i]
    return crc


def _build_battery_request(transaction_id: int = 0x1F) -> bytes:
    msg = bytearray(90)
    msg[0] = 0x00
    msg[1] = 0x00
    msg[2] = transaction_id
    msg[5] = 0x00
    msg[6] = 0x02
    msg[7] = 0x07
    msg[8] = 0x80
    msg[89] = _crc(bytes(msg))
    return bytes(msg)


def _build_charging_request(transaction_id: int = 0x1F) -> bytes:
    msg = bytearray(90)
    msg[0] = 0x00
    msg[1] = 0x00
    msg[2] = transaction_id
    msg[5] = 0x00
    msg[6] = 0x02
    msg[7] = 0x07
    msg[8] = 0x84
    msg[89] = _crc(bytes(msg))
    return bytes(msg)


def _try_read_battery(device, transaction_id: int) -> Optional[int]:
    request = _build_battery_request(transaction_id)
    try:
        device.send_feature_report(list(request))
    except Exception:
        return None

    import time
    time.sleep(0.08)

    try:
        response = device.get_feature_report(0x00, 90)
    except Exception:
        return None

    if len(response) < 10:
        return None

    if response[7] == 0x07 and response[8] == 0x80:
        raw = response[9]
        if 0 < raw <= 255:
            return min(int((raw / 255.0) * 100), 100)

    return None


def _find_razer_hid_path(pid: int) -> Optional[str]:
    try:
        import hid
    except ImportError:
        return None

    devices = hid.enumerate(RAZER_VID, pid)
    vendor_iface = None
    for d in devices:
        if d.get("usage_page", 0) == 0x0001 and d.get("usage", 0) == 0x0000:
            return d["path"]
        if d.get("usage_page", 0) >= 0xFF00:
            vendor_iface = d["path"]
        if d.get("interface_number") in (0, 2) and vendor_iface is None:
            vendor_iface = d["path"]

    return vendor_iface


def get_razer_battery(pid: int) -> Optional[int]:
    try:
        import hid
    except ImportError:
        return None

    path = _find_razer_hid_path(pid)
    if not path:
        return None

    try:
        device = hid.device()
        device.open_path(path)
    except Exception:
        return None

    try:
        for tid in (0x1F, 0x3F, 0x00):
            level = _try_read_battery(device, tid)
            if level is not None:
                return level
    finally:
        try:
            device.close()
        except Exception:
            pass

    return None


def scan_razer_devices() -> list[dict]:
    try:
        import hid
    except ImportError:
        return []

    results = []
    seen_pids = set()

    for dev_info in hid.enumerate(RAZER_VID, 0):
        pid = dev_info.get("product_id", 0)
        if pid in seen_pids:
            continue
        if pid not in ALL_KNOWN_WIRELESS:
            continue
        seen_pids.add(pid)

        battery = get_razer_battery(pid)
        product = dev_info.get("product_string", "")
        if not product:
            product = "Razer Device"

        device_type = "mouse"
        if pid in WIRELESS_KEYBOARD_PIDS:
            device_type = "keyboard"
        elif pid in WIRELESS_RECEIVER_PIDS:
            device_type = "peripheral"

        results.append({
            "name": product,
            "device_type": device_type,
            "battery_level": battery,
            "vendor_id": f"{RAZER_VID:04X}",
            "product_id": f"{pid:04X}",
        })

    return results


if __name__ == "__main__":
    devices = scan_razer_devices()
    if not devices:
        print("No Razer wireless devices found (is hidapi installed?)")
    for d in devices:
        bl = d["battery_level"]
        print(f"{d['name']} - Battery: {bl}%" if bl is not None else f"{d['name']} - Battery: N/A")
