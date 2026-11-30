"""Insert text into whatever app has focus: clipboard + Ctrl+V, then restore clipboard."""
import time

import keyboard
import pyperclip


def type_into_active_window(text, restore_clipboard=True):
    if not text:
        return
    previous = None
    if restore_clipboard:
        try:
            previous = pyperclip.paste()
        except Exception:
            previous = None
    pyperclip.copy(text)
    time.sleep(0.05)
    keyboard.send("ctrl+v")
    if restore_clipboard and previous is not None:
        time.sleep(0.3)  # let the target app read the clipboard first
        pyperclip.copy(previous)
