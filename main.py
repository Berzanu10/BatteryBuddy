"""
BatteryBuddy - Cute wireless device battery monitor for Windows.
Shows battery levels of connected wireless peripherals in a
beautiful dark-themed UI with system tray support.
"""

import ctypes
import json
import logging
import logging.handlers
import os
import sys
import threading
import zlib

import pystray
import webview
from pystray._util import win32

from taskbar_strip import TaskbarStrip

import tray
from battery import CACHE_PATH, get_all_devices

log = logging.getLogger("batterybuddy")


def setup_logging():
    # pythonw has no console, so errors would vanish without a file.
    os.makedirs(os.path.dirname(CACHE_PATH), exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(
        os.path.join(os.path.dirname(CACHE_PATH), "batterybuddy.log"), maxBytes=256_000, backupCount=1, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(threadName)s %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    threading.excepthook = lambda a: log.error("thread %s died", a.thread.name if a.thread else "?", exc_info=(a.exc_type, a.exc_value, a.exc_traceback))

HTML = r"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="UTF-8">
<style>
* { margin: 0; padding: 0; box-sizing: border-box; }
:root {
  --bg: #0d0d1a; --card: #161628; --card-hover: #1c1c35;
  --border: #2a2a4a; --text: #e8e8f0; --text-dim: #8888aa;
  --accent: #7c5cfc; --accent-glow: rgba(124,92,252,0.3);
  --green: #4ade80; --yellow: #fbbf24; --orange: #fb923c;
  --red: #f87171; --pink: #f472b6;
}
body {
  font-family: 'Segoe UI', system-ui, -apple-system, sans-serif;
  background: var(--bg); color: var(--text);
  min-height: 100vh; overflow-x: hidden;
  user-select: none; -webkit-user-select: none;
}
.app { padding: 20px; max-width: 420px; margin: 0 auto; }
.header {
  display: flex; align-items: center; justify-content: space-between;
  margin-bottom: 24px; padding-bottom: 16px; border-bottom: 1px solid var(--border);
}
.header-left { display: flex; align-items: center; gap: 12px; }
.logo {
  width: 40px; height: 40px;
  background: linear-gradient(135deg, var(--accent), var(--pink));
  border-radius: 12px; display: flex; align-items: center; justify-content: center;
  font-size: 20px; box-shadow: 0 4px 15px var(--accent-glow);
}
.header h1 {
  font-size: 20px; font-weight: 800;
  background: linear-gradient(135deg, var(--text), var(--accent));
  -webkit-background-clip: text; -webkit-text-fill-color: transparent; background-clip: text;
}
.header h1 span { font-weight: 600; opacity: 0.7; }
.refresh-btn {
  width: 36px; height: 36px; border-radius: 10px;
  border: 1px solid var(--border); background: var(--card);
  color: var(--text-dim); cursor: pointer;
  display: flex; align-items: center; justify-content: center;
  transition: all 0.3s; font-size: 16px;
}
.refresh-btn:hover { background: var(--card-hover); color: var(--accent); border-color: var(--accent); }
.refresh-btn.spinning svg { animation: spin 0.8s ease-in-out; }
@keyframes spin { from{transform:rotate(0)} to{transform:rotate(360deg)} }
.devices { display: flex; flex-direction: column; gap: 12px; }
.device-card {
  background: var(--card); border: 1px solid var(--border); border-radius: 16px;
  padding: 18px; transition: all 0.3s cubic-bezier(0.4,0,0.2,1);
  animation: slideIn 0.4s ease-out backwards;
}
.device-card:hover { background: var(--card-hover); transform: translateY(-2px); box-shadow: 0 8px 30px rgba(0,0,0,0.3); }
@keyframes slideIn { from{opacity:0;transform:translateY(16px)} to{opacity:1;transform:translateY(0)} }
.device-top { display: flex; align-items: center; gap: 14px; margin-bottom: 14px; }
.device-icon {
  width: 48px; height: 48px; border-radius: 14px;
  display: flex; align-items: center; justify-content: center; font-size: 24px; flex-shrink: 0;
}
.device-icon.mouse { background: linear-gradient(135deg,#1e1b4b,#312e81); }
.device-icon.keyboard { background: linear-gradient(135deg,#1a2e05,#365314); }
.device-icon.headset { background: linear-gradient(135deg,#2d1b3e,#581c87); }
.device-icon.gamepad { background: linear-gradient(135deg,#1b2838,#1e3a5f); }
.device-icon.peripheral { background: linear-gradient(135deg,#1f1f1f,#333); }
.device-info { flex: 1; min-width: 0; }
.device-name { font-size: 15px; font-weight: 700; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.device-type { font-size: 12px; color: var(--text-dim); font-weight: 600; text-transform: uppercase; letter-spacing: 0.5px; margin-top: 2px; }
.battery-pct { font-size: 28px; font-weight: 800; text-align: right; line-height: 1; flex-shrink: 0; }
.battery-pct .pct-sign { font-size: 14px; font-weight: 600; opacity: 0.6; }
.battery-pct.stale { opacity: 0.55; }
.pill {
  font-size: 11px; font-weight: 700; color: var(--text-dim);
  background: rgba(255,255,255,0.06); border: 1px solid var(--border);
  padding: 5px 10px; border-radius: 999px; white-space: nowrap; flex-shrink: 0;
}
.card-foot { display: flex; justify-content: space-between; margin-top: 8px; font-size: 11px; color: var(--text-dim); font-weight: 600; }
.unsupported { opacity: 0.6; }
.unsupported .battery-bar-container { display: none; }
.unsupported .device-top { margin-bottom: 0; }
.battery-bar-container { position: relative; height: 8px; background: rgba(255,255,255,0.06); border-radius: 4px; overflow: hidden; }
.battery-bar { height: 100%; border-radius: 4px; transition: width 1s cubic-bezier(0.4,0,0.2,1); position: relative; }
.battery-bar::after {
  content:''; position:absolute; top:0; left:0; right:0; bottom:0;
  background: linear-gradient(90deg,transparent 0%,rgba(255,255,255,0.15) 50%,transparent 100%);
  animation: shimmer 2s ease-in-out infinite;
}
@keyframes shimmer { 0%,100%{transform:translateX(-100%)} 50%{transform:translateX(100%)} }
.battery-bar.green { background: linear-gradient(90deg,#22c55e,var(--green)); }
.battery-bar.yellow { background: linear-gradient(90deg,#eab308,var(--yellow)); }
.battery-bar.orange { background: linear-gradient(90deg,#ea580c,var(--orange)); }
.battery-bar.red { background: linear-gradient(90deg,#dc2626,var(--red)); }
.battery-bar.na { background: rgba(255,255,255,0.08); width: 100% !important; }
.battery-bar.na::after { display: none; }
.status-dot { width:8px; height:8px; border-radius:50%; background:var(--green); display:inline-block; margin-right:6px; animation: pulse 2s ease-in-out infinite; }
@keyframes pulse { 0%,100%{opacity:1} 50%{opacity:0.4} }
.empty-state { text-align: center; padding: 60px 20px; animation: fadeIn 0.5s ease-out; }
@keyframes fadeIn { from{opacity:0} to{opacity:1} }
.empty-icon { font-size: 56px; margin-bottom: 16px; opacity: 0.6; }
.empty-state h2 { font-size: 18px; font-weight: 700; margin-bottom: 8px; }
.empty-state p { font-size: 14px; color: var(--text-dim); line-height: 1.6; }
.footer { text-align: center; margin-top: 24px; padding-top: 16px; border-top: 1px solid var(--border); }
.footer p { font-size: 11px; color: var(--text-dim); opacity: 0.6; }
.loading { display:flex; align-items:center; justify-content:center; padding:60px 20px; gap:8px; }
.loading-dot { width:10px; height:10px; border-radius:50%; background:var(--accent); animation: bounce 1.4s ease-in-out infinite; }
.loading-dot:nth-child(2) { animation-delay:0.16s; }
.loading-dot:nth-child(3) { animation-delay:0.32s; }
@keyframes bounce { 0%,80%,100%{transform:scale(0.6);opacity:0.4} 40%{transform:scale(1);opacity:1} }
.connected-badge { display:inline-flex; align-items:center; font-size:11px; color:var(--green); font-weight:600; }
::-webkit-scrollbar { width:6px; }
::-webkit-scrollbar-track { background:transparent; }
::-webkit-scrollbar-thumb { background:var(--border); border-radius:3px; }
.low-battery { border-color: var(--red) !important; box-shadow: 0 0 20px rgba(248,113,113,0.1); }
.device-count { font-size:12px; color:var(--text-dim); font-weight:600; }
</style>
</head>
<body>
<div class="app">
  <div class="header">
    <div class="header-left">
      <div class="logo">&#x1F50B;</div>
      <div>
        <h1>Battery<span>Buddy</span></h1>
        <div class="device-count" id="deviceCount"></div>
      </div>
    </div>
    <button class="refresh-btn" onclick="refreshDevices()" id="refreshBtn" title="Yenile">
      <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <path d="M1 1v5h5"/><path d="M3.5 10a5 5 0 1 0 1-5.5L1 6"/>
      </svg>
    </button>
  </div>
  <div id="content">
    <div class="loading">
      <div class="loading-dot"></div>
      <div class="loading-dot"></div>
      <div class="loading-dot"></div>
    </div>
  </div>
  <div class="footer">
    <p>BatteryBuddy &#x2022; Her 30 saniyede otomatik g&#252;ncellenir</p>
  </div>
</div>
<script>
const ICONS = {mouse:'\u{1F5B1}️', keyboard:'⌨️', headset:'\u{1F3A7}', gamepad:'\u{1F3AE}', peripheral:'\u{1F50C}'};
const TYPE_LABELS = {mouse:'Fare', keyboard:'Klavye', headset:'Kulaklık', gamepad:'Oyun Kolu', peripheral:'Çevre Birimi'};

function getBatteryColor(l) {
  if(l===null||l===undefined) return 'na';
  if(l>60) return 'green'; if(l>35) return 'yellow'; if(l>15) return 'orange'; return 'red';
}
function getBatteryTextColor(l) {
  if(l===null||l===undefined) return 'var(--text-dim)';
  if(l>60) return 'var(--green)'; if(l>35) return 'var(--yellow)'; if(l>15) return 'var(--orange)'; return 'var(--red)';
}
function escapeHtml(t) { const d=document.createElement('div'); d.textContent=t; return d.innerHTML; }
function ago(ts) {
  const s = Math.max(0, Math.round(Date.now()/1000 - ts));
  if (s < 60) return 'az önce';
  if (s < 3600) return Math.round(s/60) + ' dk önce';
  if (s < 86400) return Math.round(s/3600) + ' sa önce';
  return Math.round(s/86400) + ' gün önce';
}

function renderDevices(devices) {
  const content = document.getElementById('content');
  const count = document.getElementById('deviceCount');
  if (!devices || devices.length === 0) {
    count.textContent = '';
    content.innerHTML = '<div class="empty-state"><div class="empty-icon">\u{1F50D}</div><h2>Cihaz Bulunamadı</h2><p>Kablosuz cihazlarınız bağlı olduğunda<br>burada görünecekler.</p></div>';
    return;
  }
  count.textContent = devices.length + ' cihaz bağlı';
  let html = '<div class="devices">';
  devices.forEach((d, i) => {
    const icon = ICONS[d.device_type] || ICONS.peripheral;
    const typeLabel = TYPE_LABELS[d.device_type] || TYPE_LABELS.peripheral;
    const has = d.battery_level !== null;
    const shown = d.estimate != null ? d.estimate : d.battery_level;
    const color = getBatteryColor(shown);
    const textColor = getBatteryTextColor(shown);
    const isLow = has && shown <= 15;

    let right, foot = '';
    if (has) {
      right = '<div class="battery-pct'+(d.status==='sleeping'?' stale':'')+'"><span style="color:'+textColor+'">'
        + (d.approximate?'~':'') + shown+'<span class="pct-sign">%</span></span></div>';
      let left = d.status === 'sleeping' ? '\u{1F4A4} Uykuda · son okuma ' + ago(d.last_seen) : 'Canlı';
      if (d.charging) left = '⚡ Şarj oluyor';
      else if (d.approximate) left += ' · yaklaşık';
      let volts = d.millivolts ? (d.millivolts / 1000).toFixed(2) + ' V' : '';
      if (d.estimate != null) volts = 'cihaz: %' + d.battery_level + ' · ' + volts;
      foot = '<div class="card-foot"><span>'+left+'</span><span>'+volts+'</span></div>';
    } else if (d.status === 'sleeping') {
      right = '<span class="pill">\u{1F4A4} Oynat, uyansın</span>';
    } else if (d.status === 'wired') {
      right = '<span class="pill">Pil bildirmiyor</span>';
    } else {
      right = '<span class="pill">Pil okunamıyor</span>';
    }

    const dim = d.status === 'unsupported' || d.status === 'wired';
    const cls = 'device-card' + (isLow?' low-battery':'') + (dim?' unsupported':'');
    html += '<div class="'+cls+'" style="animation-delay:'+i*0.08+'s">'
      + '<div class="device-top">'
      + '<div class="device-icon '+d.device_type+'">'+icon+'</div>'
      + '<div class="device-info"><div class="device-name" title="'+escapeHtml(d.name)+'">'+escapeHtml(d.name)+'</div>'
      + '<div class="device-type"><span class="connected-badge"><span class="status-dot"></span>'+typeLabel+'</span></div></div>'
      + right + '</div>'
      + '<div class="battery-bar-container"><div class="battery-bar '+color+'" style="width:'+(has?shown:0)+'%"></div></div>'
      + foot + '</div>';
  });
  html += '</div>';
  content.innerHTML = html;
}

async function refreshDevices() {
  const btn = document.getElementById('refreshBtn');
  btn.classList.add('spinning');
  setTimeout(() => btn.classList.remove('spinning'), 800);
  try {
    const devices = await window.pywebview.api.get_devices();
    renderDevices(devices);
  } catch(e) {
    document.getElementById('content').innerHTML =
      '<div class="empty-state"><div class="empty-icon">⚠️</div><h2>Hata</h2><p>'+escapeHtml(String(e))+'</p></div>';
  }
}

window.addEventListener('pywebviewready', () => refreshDevices());
</script>
</body>
</html>"""


REFRESH_SECONDS = 5
APP_ICON_KEY = "app"


class StableIcon(pystray.Icon):
    """pystray icon with a fixed tray ID, so Windows remembers it across restarts."""

    def __init__(self, key: str, *args, **kwargs):
        self._uid = zlib.crc32(key.encode()) & 0x7FFFFFFF
        super().__init__(*args, **kwargs)

    def _message(self, code, flags, **kwargs):
        win32.Shell_NotifyIcon(code, win32.NOTIFYICONDATAW(
            cbSize=ctypes.sizeof(win32.NOTIFYICONDATAW),
            hWnd=self._hwnd, hID=self._uid, uFlags=flags, **kwargs))


class App:
    def __init__(self):
        self.window = None
        self.icon = None
        self.strip = None
        self.started = False
        self.quitting = False
        self.stop = threading.Event()
        self.scan_lock = threading.Lock()
        self.last_devices = []
        self.missing = {}

    def refresh_async(self, *_):
        threading.Thread(target=self.scan, daemon=True).start()

    def scan(self) -> list:
        with self.scan_lock:
            try:
                devices = self.bridge_gaps([d.to_dict() for d in get_all_devices()])
                self.log_changes(devices)
                self.last_devices = devices
            except Exception:
                # Keep showing the last good result instead of blanking the strip.
                log.exception("scan failed")
                devices = self.last_devices
        if self.started and not self.quitting:
            try:
                self.strip.update(devices)
                self.icon.title = ("\n".join(tray.tooltip(d) for d in devices) or "BatteryBuddy")[:127]
            except Exception:
                log.exception("tray update failed")
        return devices

    def bridge_gaps(self, devices: list) -> list:
        """HID enumeration sometimes skips a present device for one scan; keep it
        until it is missing twice in a row so the strip does not flicker."""
        names = {d["name"] for d in devices}
        kept = []
        for d in self.last_devices:
            if d["name"] in names:
                self.missing.pop(d["name"], None)
            elif self.missing.get(d["name"], 0) < 1:
                self.missing[d["name"]] = self.missing.get(d["name"], 0) + 1
                kept.append(d)
            else:
                self.missing.pop(d["name"], None)
        return devices + kept

    def log_changes(self, devices: list):
        state = lambda ds: {d["name"]: (d["status"], d["battery_level"], d["charging"], d["connected"]) for d in ds}
        old, new = state(self.last_devices), state(devices)
        for name in old.keys() | new.keys():
            if old.get(name) != new.get(name):
                log.info("%s: %s -> %s", name, old.get(name), new.get(name))

    def stop_tray(self):
        if self.strip:
            self.strip.stop()
        if self.icon:
            self.icon.stop()

    def loop(self):
        # Nothing may end this loop but quitting: a dead loop means a frozen strip.
        while not self.stop.wait(REFRESH_SECONDS):
            try:
                devices = self.scan()
                self.window.evaluate_js(f"renderDevices({json.dumps(devices)})")
            except Exception:
                log.exception("refresh loop")

    def show(self, *_):
        self.window.show()
        self.window.restore()

    def quit(self, *_):
        self.quitting = True
        self.stop.set()
        self.stop_tray()
        self.window.destroy()

    def on_closing(self):
        if self.quitting:
            return True
        self.window.hide()
        return False

    def start_tray(self):
        if self.started:
            return
        self.strip = TaskbarStrip(self.show, [
            ("Göster", self.show), ("Şimdi yenile", self.refresh_async), None, ("Çıkış", self.quit)])
        self.icon = StableIcon(APP_ICON_KEY, "BatteryBuddy", tray.render_app(), "BatteryBuddy",
                               menu=pystray.Menu(
                                   pystray.MenuItem("Göster", self.show, default=True),
                                   pystray.MenuItem("Şimdi yenile", self.refresh_async),
                                   pystray.Menu.SEPARATOR,
                                   pystray.MenuItem("Çıkış", self.quit)))
        threading.Thread(target=self.icon.run, daemon=True).start()
        self.started = True
        threading.Thread(target=self.scan, daemon=True).start()
        threading.Thread(target=self.loop, daemon=True).start()


class BatteryAPI:
    def __init__(self, app: App):
        self._app = app

    def get_devices(self):
        return self._app.scan()


def already_running() -> bool:
    global _mutex
    _mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "BatteryBuddy.SingleInstance")
    return ctypes.windll.kernel32.GetLastError() == 183  # ERROR_ALREADY_EXISTS


def main():
    if already_running():
        return
    # --tray: start with only the taskbar strip; the window opens from it on click.
    tray_only = "--tray" in sys.argv
    setup_logging()
    log.info("started (tray_only=%s)", tray_only)
    app = App()
    app.window = webview.create_window(
        "BatteryBuddy",
        html=HTML,
        js_api=BatteryAPI(app),
        width=420,
        height=560,
        resizable=True,
        min_size=(350, 400),
        background_color="#0d0d1a",
        text_select=False,
        hidden=tray_only,
    )
    app.window.events.closing += app.on_closing
    webview.start(app.start_tray, debug=False)
    app.stop.set()
    app.stop_tray()


if __name__ == "__main__":
    main()
