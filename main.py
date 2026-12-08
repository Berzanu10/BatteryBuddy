"""
BatteryBuddy - Cute wireless device battery monitor for Windows.
Shows battery levels of connected wireless peripherals in a
beautiful dark-themed UI with system tray support.
"""

import os
import sys
import threading
import webview
from battery import get_all_devices


class BatteryAPI:
    """Exposes battery data to the JavaScript frontend."""

    def get_devices(self):
        devices = get_all_devices()
        return [d.to_dict() for d in devices]


def get_resource_path(filename):
    if getattr(sys, "frozen", False):
        base = sys._MEIPASS
    else:
        base = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, filename)


def create_tray_icon(window):
    try:
        import pystray
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return

    def create_icon_image():
        img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        draw.rounded_rectangle(
            [8, 16, 56, 48], radius=6,
            fill=(124, 92, 252), outline=(200, 180, 255), width=2,
        )
        draw.rounded_rectangle(
            [56, 24, 60, 40], radius=2,
            fill=(124, 92, 252),
        )
        draw.rounded_rectangle(
            [14, 22, 38, 42], radius=3,
            fill=(74, 222, 128),
        )
        return img

    def on_show(icon, item):
        window.show()
        window.restore()

    def on_quit(icon, item):
        icon.stop()
        window.destroy()

    icon = pystray.Icon(
        "BatteryBuddy",
        create_icon_image(),
        "BatteryBuddy",
        menu=pystray.Menu(
            pystray.MenuItem("Göster", on_show, default=True),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Çıkış", on_quit),
        ),
    )

    def run_tray():
        icon.run()

    tray_thread = threading.Thread(target=run_tray, daemon=True)
    tray_thread.start()
    return icon


def on_closing():
    return False


def main():
    api = BatteryAPI()
    html_path = get_resource_path("ui.html")

    window = webview.create_window(
        "BatteryBuddy",
        url=html_path,
        js_api=api,
        width=420,
        height=560,
        resizable=True,
        min_size=(350, 400),
        background_color="#0d0d1a",
        text_select=False,
    )

    tray_icon = None

    def on_shown():
        nonlocal tray_icon
        tray_icon = create_tray_icon(window)

    window.events.shown += on_shown

    webview.start(debug=False)

    if tray_icon:
        tray_icon.stop()


if __name__ == "__main__":
    main()
