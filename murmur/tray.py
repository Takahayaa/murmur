"""System tray icon: shows status (ready / listening / thinking) and a small menu."""
import os
import subprocess
import sys

import pystray
from PIL import Image, ImageDraw

from murmur import autostart
from murmur.paths import APP_NAME, CONFIG_PATH, LOG_PATH

COLORS = {"loading": (120, 120, 120), "ready": (40, 40, 48), "listening": (220, 50, 60),
          "thinking": (230, 160, 30), "error": (150, 0, 0)}


def make_icon(color, size=64):
    """A round badge with a microphone glyph, drawn at runtime (no image files needed)."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((2, 2, size - 2, size - 2), fill=color)
    w = size / 64
    white = (255, 255, 255)
    d.rounded_rectangle((25 * w, 12 * w, 39 * w, 36 * w), radius=7 * w, fill=white)   # capsule
    d.arc((18 * w, 22 * w, 46 * w, 44 * w), 0, 180, fill=white, width=int(3 * w))   # cradle
    d.line((32 * w, 44 * w, 32 * w, 51 * w), fill=white, width=int(3 * w))           # stem
    d.line((25 * w, 52 * w, 39 * w, 52 * w), fill=white, width=int(3 * w))           # base
    return img


class Tray:
    def __init__(self, hint, on_quit, on_restart):
        self.hint = hint
        self._icons = {k: make_icon(c) for k, c in COLORS.items()}
        self._status = "loading"
        self.icon = pystray.Icon(APP_NAME, self._icons["loading"], f"{APP_NAME}: loading...",
                                 menu=pystray.Menu(
            pystray.MenuItem(lambda _: f"{APP_NAME}: {self.hint}", None, enabled=False),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Settings", lambda: _open(CONFIG_PATH)),
            pystray.MenuItem("Restart (apply settings)", lambda: on_restart()),
            pystray.MenuItem("View log", lambda: _open(LOG_PATH)),
            pystray.MenuItem("Start with Windows", lambda: autostart.toggle(),
                             checked=lambda _: autostart.enabled()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit", lambda: on_quit()),
        ))

    def set_status(self, status, detail=""):
        if status == self._status and not detail:
            return
        self._status = status
        self.icon.icon = self._icons.get(status, self._icons["ready"])
        text = {"loading": "loading...", "ready": self.hint, "listening": "listening...",
                "thinking": "writing...", "error": "error, see log"}.get(status, status)
        self.icon.title = f"{APP_NAME}: {detail or text}"[:120]

    def notify(self, message):
        try:
            self.icon.notify(message, APP_NAME)
        except Exception:
            pass

    def run(self, setup):
        """Blocks. `setup` runs in a background thread once the icon is visible."""
        def _setup(icon):
            icon.visible = True
            setup()
        self.icon.run(setup=_setup)

    def stop(self):
        self.icon.stop()


def _open(path):
    if sys.platform == "win32":
        if str(path).endswith(".json"):
            subprocess.Popen(["notepad.exe", str(path)])   # .json may open in a browser otherwise
        else:
            os.startfile(str(path))
