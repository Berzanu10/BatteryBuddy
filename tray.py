"""Tray icons: one per device, the device glyph on top and its battery % below."""

import winreg
from typing import Optional

from PIL import Image, ImageDraw, ImageFont

SIZE = 64
COLORS = [(15, (248, 113, 113)), (35, (251, 146, 60)), (60, (251, 191, 36)), (101, (74, 222, 128))]
ACCENT = (124, 92, 252)
# Segoe Fluent Icons / MDL2 code points, the icon set Windows uses in the tray.
GLYPHS = {"mouse": "", "keyboard": "", "headset": "",
          "gamepad": "", "peripheral": ""}


def _font(names, size):
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def _icon_font(size):
    return _font(("SegoeIcons.ttf", "segmdl2.ttf"), size)


def _text_font(size):
    return _font(("segoeuib.ttf", "arialbd.ttf"), size)


def _light_taskbar() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return winreg.QueryValueEx(k, "SystemUsesLightTheme")[0] == 1
    except OSError:
        return False


def _level_color(level: int):
    return next(c for limit, c in COLORS if level < limit)


def _centered(draw, text, font, cy, fill):
    box = draw.textbbox((0, 0), text, font=font)
    x = (SIZE - (box[2] - box[0])) / 2 - box[0]
    y = cy - (box[3] - box[1]) / 2 - box[1]
    draw.text((x, y), text, font=font, fill=fill)


def render_device(device_type: str, level: Optional[int], stale: bool = False) -> Image.Image:
    fg = (20, 20, 20) if _light_taskbar() else (245, 245, 245)
    img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    _centered(draw, GLYPHS.get(device_type, GLYPHS["peripheral"]), _icon_font(30), 15, fg)
    if level is None:
        text, color = "–", (150, 150, 160)
    else:
        text = str(level)
        color = (150, 150, 160) if stale else _level_color(level)
    _centered(draw, text, _text_font(34 if len(text) < 3 else 26), 46, color)
    return img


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
