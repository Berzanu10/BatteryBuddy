"""
Razer Barracuda X (2022) battery through its 2.4GHz receiver (1532:0552).

Protocol notes: github.com/leag/razer-barracuda (docs/PROTOCOL.md).
Frames are 64-byte output reports on the vendor interface (usage page 0xFF00):
  01 80 <len> 50 41 <family> <seq> <payload...>
Replies and notifications arrive as input reports:
  01 80 <len> 50 49 <family> <seq> .. .. .. .. <op lo> 00 <selector> <b14> <b15> <value>

  family 0E, selector E3: link check reply, b14 = 1 when the headset is connected
  family 08, selector 21: battery percent in byte 16
  family 08, selector 2A: charging cable in byte 16 (1 = connected)

The receiver pushes battery and cable frames on its own when they change, so a
monitor thread keeps the interface open and listens. A full query needs the
receiver's route switched to the headset (E1 01, always restored with E1 00);
that is done only on start and when the headset (re)connects, never periodically,
because switching the route can briefly interrupt the headset's audio and mic.
The link check (E3) does not touch the route and is polled often.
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
LINK, ROUTE = 0xE3, 0xE1
BATTERY, CABLE = 0x21, 0x2A

LINK_POLL = 10         # seconds between E3 link checks


def find_path() -> Optional[bytes]:
    for d in hid.enumerate(VID, PID):
        if d["usage_page"] == VENDOR_PAGE:
            return d["path"]
    return None


class HeadsetMonitor:
    def __init__(self):
        self._seq = 0
        self._lock = threading.Lock()
        self._state = {"link": None, "percent": None, "charging": None, "ts": None}
        self._want_full = True
        threading.Thread(target=self._run, daemon=True).start()

    def snapshot(self) -> dict:
        with self._lock:
            return dict(self._state)

    # --- monitor thread --------------------------------------------------
    def _set(self, **kw):
        with self._lock:
            self._state.update(kw)

    def _frame(self, family: int, payload: list) -> list:
        self._seq = (self._seq + 1) & 0x7F
        body = [0x50, 0x41, family, self._seq] + payload
        p = [0x01, 0x80, len(body)] + body
        return p + [0] * (64 - len(p))

    def _parse(self, r: list) -> None:
        if len(r) <= 16 or r[0] != 0x01 or r[3:5] != [0x50, 0x49]:
            return
        family, selector = r[5], r[13]
        if family == CTRL and selector == LINK and r[14] in (0, 1):
            was = self._state["link"]
            self._set(link=r[14])
            if r[14] == 1 and was != 1:
                self._want_full = True
        elif family == DATA and selector == BATTERY and r[16] <= 100:
            self._set(percent=r[16], ts=time.time(), link=1)
        elif family == DATA and selector == CABLE and r[16] in (0, 1):
            self._set(charging=r[16] == 1)

    def _pump(self, dev, seconds: float, done=lambda: False) -> None:
        end = time.time() + seconds
        while time.time() < end and not done():
            r = dev.read(64)
            if r:
                self._parse(r)
            else:
                time.sleep(0.01)

    def _send(self, dev, family: int, payload: list) -> None:
        dev.write(self._frame(family, payload))

    def _link_check(self, dev) -> None:
        self._send(dev, CTRL, [1, LINK])
        self._pump(dev, 1.5)

    def _full_query(self, dev) -> None:
        self._link_check(dev)
        self._want_full = False  # this query already covers the connect it may report
        if self._state["link"] != 1:
            return
        before = self._state["ts"]
        log.info("headset: route-switching query (E1 01 .. E1 00)")
        try:
            self._send(dev, CTRL, [2, ROUTE, 0x01])
            self._pump(dev, 0.5)
            self._send(dev, DATA, [0x03, BATTERY, 0x00, 0x00])
            self._pump(dev, 2.5, lambda: self._state["ts"] != before)
            self._send(dev, DATA, [0x03, CABLE, 0x00, 0x00])
            self._pump(dev, 1.5)
        finally:
            self._send(dev, CTRL, [2, ROUTE, 0x00])
            self._pump(dev, 0.3)

    def _run(self) -> None:
        while True:
            path = find_path()
            if not path:
                self._set(link=None)
                time.sleep(5)
                continue
            dev = hid.device()
            try:
                dev.open_path(path)
                dev.set_nonblocking(True)
                last_link = 0.0
                while True:
                    if self._want_full:
                        self._want_full = False
                        self._full_query(dev)
                        last_link = time.time()
                    elif time.time() - last_link > LINK_POLL:
                        self._link_check(dev)
                        last_link = time.time()
                    self._pump(dev, 0.5)
            except (OSError, ValueError):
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
