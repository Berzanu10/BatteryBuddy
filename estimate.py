"""
Finer battery percent from voltage, learned from the device's own 5% steps.

Compx mice report their charge in 5% steps plus the cell voltage. A generic
Li-ion table disagrees with the firmware (it read 4.107 V as ~89% while the
mouse said 95%), so the voltage-to-percent curve is learned from the mouse:

  * Each firmware value p is taken to cover (p-5, p]. The estimate never goes
    above p and never a full step below it, so it can't contradict the mouse.
  * The bucket's voltage edges are the voltages seen when the firmware stepped
    down (p+5 -> p is its top, p -> p-5 its bottom). A missing edge is filled in
    with the median width of fully known buckets; at 100% the highest voltage
    seen stands in for the top.
  * With less than MIN_SPAN mV of known range, no estimate: the firmware value
    is shown as is.
  * While charging and for SETTLE seconds after, voltage reads high, so no
    estimate and nothing is learned.

Every change of (percent, voltage, charging) is appended to a CSV next to the
cache, so the estimate can be checked against the firmware's own steps later.
"""

import csv
import json
import os
import statistics
import time
from collections import deque
from typing import Dict, Optional

SETTLE = 10 * 60
MIN_SPAN = 8  # mV
STEP = 5


class VoltageEstimator:
    def __init__(self, folder: str):
        self.curve_path = os.path.join(folder, "voltage_curve.json")
        self.log_path = os.path.join(folder, "voltage_log.csv")
        try:
            with open(self.curve_path, encoding="utf-8") as f:
                self.curves: Dict[str, dict] = json.load(f)
        except (OSError, ValueError):
            self.curves = {}
        self.live: Dict[str, dict] = {}

    def _save(self):
        try:
            os.makedirs(os.path.dirname(self.curve_path), exist_ok=True)
            with open(self.curve_path, "w", encoding="utf-8") as f:
                json.dump(self.curves, f, indent=1)
        except OSError:
            pass

    def _log(self, key, pct, mv, charging, est):
        try:
            new = not os.path.exists(self.log_path)
            with open(self.log_path, "a", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                if new:
                    w.writerow(["time", "device", "firmware_pct", "mv", "charging", "estimate"])
                w.writerow([time.strftime("%Y-%m-%d %H:%M:%S"), key, pct, mv, int(charging),
                            "" if est is None else est])
        except OSError:
            pass

    def update(self, key: str, pct: int, mv: int, charging: bool) -> Optional[int]:
        now = time.time()
        live = self.live.setdefault(key, {"mv": deque(maxlen=5), "pct": None,
                                          "charge_ts": 0.0, "last": None})
        curve = self.curves.setdefault(key, {"edges": {}, "seen": {}})
        if charging:
            live["charge_ts"] = now
            live["mv"].clear()
        live["mv"].append(mv)
        med = int(statistics.median(live["mv"]))
        settled = not charging and now - live["charge_ts"] > SETTLE
        changed = False

        if settled:
            seen = curve["seen"].setdefault(str(pct), [med, med])
            if med < seen[0] or med > seen[1]:
                seen[0], seen[1] = min(seen[0], med), max(seen[1], med)
                changed = True
            if live["pct"] == pct + STEP:  # just stepped down into this bucket
                curve["edges"][str(pct + STEP)] = med  # bottom of the bucket above
                changed = True
        if not charging:
            live["pct"] = pct
        if changed:
            self._save()

        est = self._estimate(curve, pct, med) if settled else None
        if live["last"] != (pct, mv, charging, est):
            live["last"] = (pct, mv, charging, est)
            self._log(key, pct, mv, charging, est)
        return est

    @staticmethod
    def _estimate(curve: dict, pct: int, mv: int) -> Optional[int]:
        edges = {int(k): v for k, v in curve["edges"].items()}
        seen = curve["seen"].get(str(pct))
        # Widths of buckets whose both edges are known stand in for a missing edge:
        # inside a bucket for the first time, the lowest voltage seen is always the
        # current one, which would pin the estimate to the bottom.
        widths = [edges[p + STEP] - edges[p] for p in edges if p + STEP in edges]
        width = statistics.median(widths) if widths else None
        hi = edges.get(pct + STEP, seen[1] if seen and pct >= 100 else None)
        lo = edges.get(pct)
        if lo is None and hi is not None and width:
            lo = hi - width
        if hi is None and lo is not None and width:
            hi = lo + width
        if lo is None or hi is None or hi - lo < MIN_SPAN:
            return None
        frac = min(max((mv - lo) / (hi - lo), 0.0), 1.0)
        return max(pct - STEP + 1, min(pct, round(pct - STEP + STEP * frac)))
