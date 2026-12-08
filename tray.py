"""Shared drawing bits: device glyphs, level colors, the app icon and tooltips."""

import winreg
from typing import Optional

from PIL import Image, ImageDraw

SIZE = 64
COLORS = [(15, (248, 113, 113)), (35, (251, 146, 60)), (60, (251, 191, 36)), (101, (74, 222, 128))]
ACCENT = (124, 92, 252)
# Segoe Fluent Icons / MDL2 code points, the icon set Windows uses in the tray.
GLYPHS = {"mouse": "", "keyboard": "", "headset": "",
          "gamepad": "", "peripheral": ""}


def _light_taskbar() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return winreg.QueryValueEx(k, "SystemUsesLightTheme")[0] == 1
    except OSError:
        return False


def _level_color(level: int):
    return next(c for limit, c in COLORS if level < limit)


def render_app() -> Image.Image:
    img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([4, 16, 54, 48], radius=8, fill=ACCENT)
    draw.rounded_rectangle([54, 26, 60, 38], radius=2, fill=ACCENT)
    draw.rounded_rectangle([10, 22, 34, 42], radius=4, fill=(255, 255, 255, 200))
    return img


def tooltip(device: dict) -> str:
    level = device["battery_level"]
    if level is None:
        text = f"{device['name']}: pil bildirmiyor"
    else:
        text = f"{device['name']}: %{level}"
        if device.get("charging"):
            text += " (şarjda)"
        elif device["status"] == "sleeping":
            text += " (son okuma)"
    return text[:127]
