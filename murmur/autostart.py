"""'Start with Windows' via the per-user Run registry key (no admin needed)."""
import sys

from murmur.paths import APP_NAME, FROZEN

KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def _command():
    if FROZEN:
        return f'"{sys.executable}"'
    return f'"{sys.executable}" "{__import__("pathlib").Path(__file__).resolve().parents[1] / "main.py"}"'


def enabled():
    if sys.platform != "win32":
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as k:
            winreg.QueryValueEx(k, APP_NAME)
            return True
    except OSError:
        return False


def set_enabled(on):
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, _command())
        else:
            try:
                winreg.DeleteValue(k, APP_NAME)
            except OSError:
                pass


def toggle():
    set_enabled(not enabled())


def migrate_old_names():
    """If an older name of the app (FlowType) starts with Windows, switch that entry to this app."""
    if sys.platform != "win32" or not FROZEN:
        return
    import winreg
    from murmur.paths import OLD_NAMES
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY, 0,
                        winreg.KEY_QUERY_VALUE | winreg.KEY_SET_VALUE) as k:
        for old in OLD_NAMES:
            try:
                winreg.QueryValueEx(k, old)
            except OSError:
                continue
            winreg.DeleteValue(k, old)
            winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, _command())
