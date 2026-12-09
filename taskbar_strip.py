"""A small strip drawn on the taskbar, left of the tray: device glyph + battery % per device.

Tray icons are 16-24 px squares, too small for a glyph and a number side by side,
so this is a borderless, tool window kept on top of the taskbar.
"""

import ctypes
import threading
import time
import tkinter as tk
from ctypes import wintypes as w

import tray

u = ctypes.windll.user32
GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE, WS_EX_APPWINDOW = 0x80, 0x08000000, 0x40000
HWND_TOPMOST, HWND_NOTOPMOST = -1, -2
GW_HWNDPREV = 3
GWLP_HWNDPARENT = -8
u.SetWindowLongPtrW.restype = ctypes.c_ssize_t
u.SetWindowLongPtrW.argtypes = [w.HWND, ctypes.c_int, ctypes.c_ssize_t]
u.GetWindow.restype = w.HWND
u.GetWindow.argtypes = [w.HWND, ctypes.c_uint]
SWP_NOMOVE, SWP_NOSIZE, SWP_NOACTIVATE = 0x2, 0x1, 0x10
BOLT = ""
GRAY = "#9a9aa5"
CHARGING = "#facc15"
CHARGING_DIM = "#8a7210"
DEVICE_COLORS = {"headset": "#c084fc", "keyboard": "#60a5fa", "mouse": "#f472b6",
                 "gamepad": "#fb923c", "peripheral": "#2dd4bf"}


def _rect(hwnd):
    r = w.RECT()
    u.GetWindowRect(hwnd, ctypes.byref(r))
    return r


def _hex(rgb):
    return "#%02x%02x%02x" % rgb


def _is_above(other, hwnd) -> bool:
    """True if `other` is higher than `hwnd` in the z-order."""
    h = u.GetWindow(hwnd, GW_HWNDPREV)
    while h:
        if h == other:
            return True
        h = u.GetWindow(h, GW_HWNDPREV)
    return False


def _fullscreen_app() -> bool:
    fg = u.GetForegroundWindow()
    if not fg:
        return False
    cls = ctypes.create_unicode_buffer(64)
    u.GetClassNameW(fg, cls, 64)
    if cls.value in ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
        return False
    r = _rect(fg)
    return r.left <= 0 and r.top <= 0 and r.right >= u.GetSystemMetrics(0) and r.bottom >= u.GetSystemMetrics(1)


class TaskbarStrip:
    def __init__(self, on_click, menu_items):
        self.on_click = on_click
        self.menu_items = menu_items  # [(label, callback) or None for separator]
        self._pending = []
        self._shown_view = None
        self.bolts = []
        self._blink = False
        self._stop = False
        threading.Thread(target=self._run, daemon=True).start()

    def update(self, devices: list):
        # Only devices that are connected: answering, asleep behind a plugged-in receiver,
        # or "wired" (a pad that reports no battery, shown as its glyph alone).
        view = [{k: d.get(k) for k in ("name", "device_type", "battery_level", "estimate", "charging")}
                for d in devices if d["status"] != "unsupported" and d.get("connected", True)]
        if view != self._shown_view:
            self._shown_view = view
            self._pending = view

    def stop(self):
        self._stop = True

    # --- tk thread -------------------------------------------------------
    def _run(self):
        self.light = tray._light_taskbar()
        self.fg = "#141414" if self.light else "#f5f5f5"
        key = "#fefefe" if self.light else "#010101"
        self.key = key
        root = self.root = tk.Tk()
        root.withdraw()
        root.overrideredirect(True)
        root.configure(bg=key)
        root.attributes("-transparentcolor", key)
        root.attributes("-topmost", True)
        self.frame = tk.Frame(root, bg=key)
        self.frame.place(relx=0.5, rely=0.5, anchor="center")
        self.menu = tk.Menu(root, tearoff=0)
        for item in self.menu_items:
            if item is None:
                self.menu.add_separator()
            else:
                self.menu.add_command(label=item[0], command=item[1])
        root.update_idletasks()
        self.hwnd = u.GetParent(root.winfo_id()) or root.winfo_id()
        ex = u.GetWindowLongW(self.hwnd, GWL_EXSTYLE)
        u.SetWindowLongW(self.hwnd, GWL_EXSTYLE, (ex | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE) & ~WS_EX_APPWINDOW)
        self.shown = None
        self.owner = None
        self._tick()
        root.mainloop()

    def _bind(self, widget):
        widget.bind("<Button-1>", lambda e: self.on_click())
        widget.bind("<Button-3>", lambda e: self.menu.tk_popup(e.x_root, e.y_root))

    def _rebuild(self, devices, height):
        for child in self.frame.winfo_children():
            child.destroy()
        glyph_font = ("Segoe Fluent Icons", -round(height * 0.40))
        text_font = ("Segoe UI Semibold", -round(height * 0.38))
        bolt_font = ("Segoe Fluent Icons", -round(height * 0.32))
        self.bolts = []
        for d in devices:
            # The voltage estimate when there is one; it stays inside the firmware's 5% step.
            level = d["estimate"] if d.get("estimate") is not None else d["battery_level"]
            color = CHARGING if d.get("charging") else (_hex(tray._level_color(level)) if level is not None else GRAY)
            glyph_color = DEVICE_COLORS.get(d["device_type"], self.fg)
            cell = tk.Frame(self.frame, bg=self.key)
            cell.pack(side="left", padx=(0, round(height * 0.3)))
            parts = [tk.Label(cell, text=tray.GLYPHS.get(d["device_type"], tray.GLYPHS["peripheral"]),
                              font=glyph_font, fg=glyph_color, bg=self.key)]
            if level is not None:
                parts.append(tk.Label(cell, text=f"%{level}", font=text_font, fg=color, bg=self.key))
            if d.get("charging"):
                bolt = tk.Label(cell, text=BOLT, font=bolt_font, fg=CHARGING, bg=self.key)
                parts.append(bolt)
                self.bolts.append(bolt)
            parts[0].pack(side="left", padx=(0, 3))
            for p in parts[1:]:
                p.pack(side="left")
            for widget in [cell, *parts]:
                self._bind(widget)
        self._bind(self.frame)

    def _tick(self):
        if self._stop:
            self.root.destroy()
            return
        try:
            taskbar = u.FindWindowW("Shell_TrayWnd", None)
            notify = u.FindWindowExW(taskbar, None, "TrayNotifyWnd", None) if taskbar else None
            if not taskbar or not notify or _fullscreen_app():
                if self.shown is not False:
                    self.root.withdraw()
                    self.shown = False
            else:
                tb, nt = _rect(taskbar), _rect(notify)
                height = tb.bottom - tb.top
                if self._pending is not None:
                    self._rebuild(self._pending, height)
                    self._pending = None
                self.frame.update_idletasks()
                width = self.frame.winfo_reqwidth() + 8
                self.root.geometry(f"{width}x{height}+{nt.left - width - 4}+{tb.top}")
                if self.shown is not True:
                    self.root.deiconify()
                    self.shown = True
                if self.owner != taskbar:
                    # Clicking the taskbar lifts it over other topmost windows, and while
                    # it has focus Windows will not let us climb back. An owned window is
                    # always kept above its owner, so let the taskbar own the strip.
                    # Re-done when Explorer restarts and the taskbar gets a new handle.
                    u.SetWindowLongPtrW(self.hwnd, GWLP_HWNDPARENT, taskbar)
                    self.owner = taskbar
                if _is_above(taskbar, self.hwnd):
                    flags = SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE
                    u.SetWindowPos(self.hwnd, HWND_NOTOPMOST, 0, 0, 0, 0, flags)
                    u.SetWindowPos(self.hwnd, HWND_TOPMOST, 0, 0, 0, 0, flags)
                self._blink = int(time.time() * 2) % 2 == 0
                for bolt in self.bolts:
                    bolt.configure(fg=CHARGING if self._blink else CHARGING_DIM)
        except Exception:
            pass
        self.root.after(300, self._tick)
