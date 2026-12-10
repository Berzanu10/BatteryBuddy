"""
Razer Barracuda X (2022) battery through its 2.4GHz receiver (1532:0552).

LISTEN-ONLY: this module never writes to the receiver. Sending it vendor
commands (link checks every 10 s, route switches for battery queries) coincided
with audio/mic dropouts and once left the receiver unable to enumerate until it
was replugged, so all writes were removed.

The receiver pushes input reports on its vendor interface (usage page 0xFF00)
by itself:
  01 80 <len> 50 49 <family> <seq> .. .. .. .. <op lo> 00 <selector> <b14> <b15> <value>

  family 0E, selector E3: link state, b14 = 1 when the headset connects, 0 when it goes off
  family 08, selector 21: battery percent in byte 16, sent when it changes
  family 08, selector 2A: charging cable in byte 16 (1 = connected), sent when it changes

Protocol notes: github.com/leag/razer-barracuda (docs/PROTOCOL.md).

So after the app starts, link is unknown until the headset turns on or off,
and the percent is unknown until it next changes; battery.py fills both gaps
from its disk cache.
"""

import logging
import threading
import time
from typing import Optional

import hid

log = logging.getLogger("batterybuddy.headset")  # child of the app logger, so it reaches the log file

VID, PID = 0x1532, 0x0552
VENDOR_PAGE = 0xFF00
CTRL, DATA = 0x0E, 0x08
LINK = 0xE3
BATTERY, CABLE = 0x21, 0x2A


def find_path() -> Optional[bytes]:
    for d in hid.enumerate(VID, PID):
        if d["usage_page"] == VENDOR_PAGE:
            return d["path"]
    return None


class HeadsetMonitor:
    def __init__(self):
        self._lock = threading.Lock()
        # link: None = unknown (no event since start), 0 = off, 1 = on
        self._state = {"link": None, "percent": None, "charging": None, "ts": None}
        self._receiver = False
        threading.Thread(target=self._run, daemon=True).start()

    def snapshot(self) -> dict:
        with self._lock:
            s = dict(self._state)
        s["receiver"] = self._receiver
        return s

    def _set(self, **kw):
        with self._lock:
            self._state.update(kw)

    def _parse(self, r: list) -> None:
        if len(r) <= 16 or r[0] != 0x01 or r[3:5] != [0x50, 0x49]:
            return
        family, selector = r[5], r[13]
        if family == CTRL and selector == LINK and r[14] in (0, 1):
            log.info("headset link -> %d", r[14])
            self._set(link=r[14])
        elif family == DATA and selector == BATTERY and r[16] <= 100:
            self._set(percent=r[16], ts=time.time(), link=1)
        elif family == DATA and selector == CABLE and r[16] in (0, 1):
            self._set(charging=r[16] == 1, link=1)

    def _run(self) -> None:
        while True:
            path = find_path()
            if not path:
                self._receiver = False
                self._set(link=None)
                time.sleep(5)
                continue
            dev = hid.device()
            try:
                dev.open_path(path)
                dev.set_nonblocking(True)
                self._receiver = True
                while True:
                    r = dev.read(64)
                    if r:
                        self._parse(r)
                    else:
                        time.sleep(0.05)
            except (OSError, ValueError):
                self._receiver = False
                self._set(link=None)
            finally:
                dev.close()
            time.sleep(3)


_monitor: Optional[HeadsetMonitor] = None


def monitor() -> HeadsetMonitor:
    global _monitor
    if _monitor is None:
        _monitor = HeadsetMonitor()
    return _monitor
