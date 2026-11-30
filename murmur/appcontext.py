"""Which kind of app is the user dictating into?

Reads the foreground window (exe name, window class, title) with plain Win32
calls (no extra packages, <1 ms) and sorts it into:
  "email" | "work" | "personal" | "code" | "other"

App/site lists and matching rules ported from OpenWhispr
(src/helpers/toneAppCategories.js, MIT, (c) 2024 OpenWhispr Team).
The "code" category (editors, IDEs, terminals) is Murmur's own addition.
"""
import re
import sys

APP_SIGNATURES = {
    "personal": [
        "whatsapp", "telegram", "telegramdesktop", "messages", "phoneexperiencehost",
        "signal", "messenger", "instagram", "facebook", "wechat", "weixin", "line.exe",
        "viber", "kakaotalk", "discord", "beeper", "threema", "zalo",
    ],
    "work": [
        "slack", "teams", "msteams", "ms-teams", "google chat", "linkedin", "mattermost",
        "rocket.chat", "rocketchat", "zulip", "webex", "zoom", "lark", "feishu",
        "dingtalk", "wxwork", "wecom", "chanty", "flock", "pumble", "ringcentral",
    ],
    "email": [
        "mail", "outlook", "olk", "hxoutlook", "gmail", "superhuman", "spark", "airmail",
        "thunderbird", "betterbird", "mimestream", "hey", "protonmail", "canarymail",
        "postbox", "em client", "mailclient", "mailspring", "bluemail", "missive",
        "shortwave", "tutanota",
    ],
    # Murmur addition: places where text is usually code or commands.
    "code": [
        "code", "cursor", "windsurf", "zed", "sublime_text", "notepad++", "idea64",
        "pycharm64", "webstorm64", "clion64", "goland64", "rider64", "devenv",
        "windowsterminal", "wt", "powershell", "pwsh", "cmd", "conhost", "mintty",
        "alacritty", "wezterm-gui", "warp",
    ],
}

BROWSER_SIGNATURES = [
    "chrome", "chromium", "firefox", "msedge", "microsoft edge", "arc", "brave", "opera",
    "vivaldi", "zen", "librewolf", "waterfox", "floorp", "thorium", "yandex", "comet",
]

SITE_TITLES = {
    "personal": ["whatsapp", "whatsapp business", "telegram", "telegram web", "instagram",
                 "messenger", "facebook", "x", "discord", "google messages",
                 "messages for web", "phone link"],
    "work": ["slack", "microsoft teams", "google chat", "linkedin", "zoom"],
    "email": ["gmail", "outlook", "yahoo mail", "proton mail", "fastmail", "superhuman",
              "hey", "zoho mail", "icloud mail"],
    "code": ["github", "gitlab", "replit", "codesandbox", "stackblitz", "colab"],
}

CATEGORIES = ["email", "work", "personal", "code"]


def _token(entry):
    return re.compile(r"(?:^|[^a-z0-9])" + re.escape(entry) + r"(?:$|[^a-z0-9])")


APP_PATTERNS = {c: [_token(e) for e in APP_SIGNATURES[c]] for c in CATEGORIES}
TITLE_JUDGED = [_token(e) for e in BROWSER_SIGNATURES + ["applicationframehost"]]
BROWSER_TITLE_NAME = re.compile(
    r"^(?:google chrome|chromium|microsoft edge|mozilla firefox|firefox|librewolf|waterfox|"
    r"floorp|zen browser|brave|opera|vivaldi|thorium|yandex)(?: private browsing| \(.*\))?$")
TITLE_SEPARATOR = re.compile(r"\s[-–—|·•/]\s")
CHROMIUM_CLASS = re.compile(r"chrome_widgetwin_\d+")


def _match_title(title):
    title = re.sub(r"[​-‍﻿]", "", title.lower())
    segs = [s.strip() for s in TITLE_SEPARATOR.split(title)]
    if segs and BROWSER_TITLE_NAME.match(segs[-1]):
        segs = segs[:-1]
    elif len(segs) > 1 and BROWSER_TITLE_NAME.match(segs[-2]):
        segs = segs[:-2]
    cands = segs[-2:] if title.endswith("microsoft edge") else segs[-1:]
    cands = [re.sub(r"^\(\d+\+?\)\s*", "", s).strip() for s in cands]
    for c in CATEGORIES:
        if any(s in SITE_TITLES[c] for s in cands):
            return c
    return "other"


def classify(exe="", window_class="", title=""):
    """Sort an app into email / work / personal / code / other."""
    sig = CHROMIUM_CLASS.sub(" ", f"{exe} {window_class}".lower())
    sig = re.sub(r"\.exe\b", " ", sig)
    for c in CATEGORIES:
        if any(p.search(sig) for p in APP_PATTERNS[c]):
            return c
    if any(p.search(sig) for p in TITLE_JUDGED) and title:
        return _match_title(title)
    return "other"


def foreground_window():
    """(exe_name, window_class, title) of the active window; empty strings off Windows."""
    if sys.platform != "win32":
        return "", "", ""
    import ctypes
    from ctypes import wintypes
    user32, kernel32 = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    user32.GetForegroundWindow.restype = wintypes.HWND
    kernel32.OpenProcess.restype = wintypes.HANDLE
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return "", "", ""
    buf = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, buf, 512)
    title = buf.value
    user32.GetClassNameW(hwnd, buf, 512)
    cls = buf.value
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    exe = ""
    h = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if h:
        size = wintypes.DWORD(512)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            exe = buf.value.replace("\\", "/").rsplit("/", 1)[-1]
        kernel32.CloseHandle(h)
    return exe, cls, title


def active_app():
    """Returns (category, exe_name) for the window that currently has focus."""
    exe, cls, title = foreground_window()
    return classify(exe, cls, title), exe
