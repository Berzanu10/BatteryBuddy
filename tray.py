"""System tray icon that shows the lowest battery level as a number."""

from typing import List, Optional

from PIL import Image, ImageDraw, ImageFont

SIZE = 64
COLORS = [(15, (248, 113, 113)), (35, (251, 146, 60)), (60, (251, 191, 36)), (101, (74, 222, 128))]
ACCENT = (124, 92, 252)


def _font(size: int):
    for name in ("segoeuib.ttf", "arialbd.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def _color(level: int):
    return next(c for limit, c in COLORS if level < limit)


def render_icon(level: Optional[int]) -> Image.Image:
    img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    if level is None:
        draw.rounded_rectangle([4, 16, 54, 48], radius=8, fill=ACCENT)
        draw.rounded_rectangle([54, 26, 60, 38], radius=2, fill=ACCENT)
        draw.rounded_rectangle([10, 22, 34, 42], radius=4, fill=(255, 255, 255, 200))
        return img
    draw.rounded_rectangle([0, 0, SIZE - 1, SIZE - 1], radius=14, fill=_color(level))
    text = str(level)
    font = _font(46 if len(text) < 3 else 32)
    box = draw.textbbox((0, 0), text, font=font)
    x = (SIZE - (box[2] - box[0])) / 2 - box[0]
    y = (SIZE - (box[3] - box[1])) / 2 - box[1]
    draw.text((x, y), text, font=font, fill=(255, 255, 255))
    return img


def summarize(devices: List[dict]):
    """Return (lowest level or None, tooltip text)."""
    levels = [d["battery_level"] for d in devices if d["battery_level"] is not None]
    lines = [f"{d['name']}: %{d['battery_level']}" for d in devices if d["battery_level"] is not None]
    tooltip = "\n".join(lines) if lines else "BatteryBuddy"
    if len(tooltip) > 127:
        tooltip = tooltip[:124] + "..."
    return (min(levels) if levels else None), tooltip
