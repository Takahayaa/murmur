"""Murmur: hold a key, speak, release -> polished text appears where your cursor is.

Usage:
    python main.py                 # run with a tray icon (what the installed app does)
    python main.py --console       # run in this terminal, printing each dictation
    python main.py --file a.wav    # transcribe + format an audio file, print result
    python main.py --text "um so first buy milk second call mom"   # test formatter only
"""
import argparse
import json
import os
import queue
import sys
import threading
import time
from pathlib import Path

from murmur.paths import APP_NAME, CONFIG_PATH, FROZEN, LOG_PATH, ensure_data_dir, model_path

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
DEFAULTS = {
    "hotkey_mode": "hold",          # "hold" = push-to-talk, "toggle" = press once to start/stop
    "hold_key": "right ctrl",
    "toggle_hotkey": "ctrl+alt+space",
    "model": "base.en",             # tiny.en (potato PCs, ~150 MB RAM) | base.en (~180 MB)
    "cpu_threads": 4,
    "beam_size": 5,                 # 1 = fastest, 5 = more accurate (~10% slower)
    "language": "en",
    "mic_device": None,
    "keep_mic_open": True,          # pre-roll buffer so the first word isn't cut (<1% CPU)
    "use_context": True,            # feed recent dictation back as context (names, topic)
    "vocabulary": [],               # names / jargon Whisper should spell right
    "replacements": {},             # always fix these, e.g. {"Kubernetis": "Kubernetes"}
    "snippets": {},                 # say the trigger, get the text: {"my email": "me@example.com"}
    "app_aware": True,              # adapt style to the app you dictate into
    "tones": {                      # normal | formal | casual | very_casual
        "personal": "casual",       # WhatsApp, Telegram, Discord, Messenger...
        "work": "casual",           # Slack, Teams, Google Chat...
        "email": "normal",          # Outlook, Gmail, Thunderbird... (+ greeting/sign-off layout)
        "code": "casual",           # VS Code, Cursor, terminals (no final period)
        "other": "normal",
    },
    "smart_spacing": True,          # add a space after each paste so dictations don't run together
    "sounds": True,
    "restore_clipboard": True,
    "format": {
        "remove_fillers": True,
        "scratch_that": True,
        "voice_commands": True,
        "spoken_punctuation": True,
        "auto_lists": True,
        "code_casing": True,        # "camel case user name" -> userName
        "email_layout": True,
        "bullet": "•",
    },
    "llm_polish": {"enabled": False, "model": "hf.co/LiquidAI/LFM2.5-350M-GGUF:Q8_0",
                   "url": "http://127.0.0.1:11434", "timeout": 4.0},
}


def load_config():
    cfg = json.loads(json.dumps(DEFAULTS))
    path = CONFIG_PATH
    if path.exists():
        user = json.loads(path.read_text(encoding="utf-8"))
        for k, v in user.items():
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                cfg[k].update(v)
            else:
                cfg[k] = v
    return cfg


def apply_replacements(text, table):
    import re
    for wrong, right in table.items():
        text = re.sub(r"\b" + re.escape(wrong) + r"\b", right, text, flags=re.I)
    return text


_POLISHER = None


def get_polisher(cfg):
    global _POLISHER
    if _POLISHER is None and cfg["llm_polish"]["enabled"]:
        from murmur.polish import Polisher
        p = cfg["llm_polish"]
        _POLISHER = Polisher(p["model"], p["url"], timeout=p.get("timeout", 4.0),
                             vocabulary=cfg.get("vocabulary") or [])
    return _POLISHER


def process(raw, cfg, category="other"):
    from murmur.formatter import format_text
    raw = apply_replacements(raw, cfg.get("replacements") or {})
    polisher = get_polisher(cfg)
    if polisher and category != "code":
        # Grammar pass on Whisper's text first; rules (commands, lists, tone, layout) run after,
        # so the model can't undo them.
        raw = polisher.polish(raw)
    fmt = dict(cfg["format"], snippets=cfg.get("snippets") or {},
               tones=cfg.get("tones") or {}, vocabulary=cfg.get("vocabulary") or [])
    return format_text(raw, fmt, category)


def beep(cfg, freq):
    if cfg["sounds"] and sys.platform == "win32":
        import winsound
        threading.Thread(target=winsound.Beep, args=(freq, 60), daemon=True).start()


def make_transcriber(cfg):
    from murmur.transcriber import Transcriber
    print(f"Loading model '{cfg['model']}' (first run downloads it)...", flush=True)
    t0 = time.time()
    tr = Transcriber(model_path(cfg["model"]), cpu_threads=cfg["cpu_threads"], language=cfg["language"],
                     beam_size=cfg["beam_size"], vocabulary=cfg["vocabulary"],
                     use_context=cfg["use_context"])
    tr.warmup()  # first real dictation is then as fast as the rest
    print(f"Model ready in {time.time() - t0:.1f}s", flush=True)
    return tr


def run_app(cfg, status=lambda s, d="": None):
    """Load models, hook the hotkey, start the worker. Returns immediately."""
    import keyboard
    from murmur.audio import Recorder, SAMPLE_RATE
    from murmur.output import type_into_active_window

    transcriber = make_transcriber(cfg)
    if get_polisher(cfg):
        get_polisher(cfg).warmup()  # loads the LLM in the background
    rec = Recorder(cfg["mic_device"], keep_open=cfg["keep_mic_open"])
    jobs = queue.Queue()
    state = {"down": False, "cancel": False, "t": 0.0, "app": ("other", "")}
    from murmur.appcontext import active_app

    def start():
        if rec.recording:
            return
        try:
            rec.start()
        except Exception as e:
            print(f"[mic] {e}")
            return
        state["cancel"] = False
        state["t"] = time.time()
        # Remember where the text goes now, before any window focus changes.
        state["app"] = active_app() if cfg["app_aware"] else ("other", "")
        beep(cfg, 880)
        status("listening")
        cat, exe = state["app"]
        print(f"● listening...  [{exe or '?'} -> {cat}]", flush=True)

    def stop():
        if not rec.recording:
            return
        held = time.time() - state["t"]
        audio = rec.stop()   # waits a short tail so the last word isn't clipped
        if held < 0.3:
            print("  (tap too short, ignored)")
            status("ready")
            return
        if state["cancel"]:
            print("  (cancelled: key was used as a shortcut)")
            status("ready")
            return
        beep(cfg, 600)
        status("thinking")
        jobs.put((audio, state["app"][0]))

    def stop_async():
        # keyboard hook callbacks must return fast, or Windows input stutters
        threading.Thread(target=stop, daemon=True).start()

    def worker():
        while True:
            audio, category = jobs.get()
            t0 = time.time()
            try:
                raw = transcriber.transcribe(audio)
                text = process(raw, cfg, category)
            except Exception as e:
                print(f"  [error] {e}")
                status("error")
                continue
            dt = time.time() - t0
            status("ready")
            if not text:
                print("  (no speech)")
                continue
            print(f"  [{len(audio) / SAMPLE_RATE:.1f}s audio -> {dt:.2f}s] {text!r}", flush=True)
            if cfg["smart_spacing"] and not text.endswith(("\n", " ")):
                text += " "  # next dictation won't run into this one
            type_into_active_window(text, cfg["restore_clipboard"])

    threading.Thread(target=worker, daemon=True).start()

    if cfg["hotkey_mode"] == "toggle":
        keyboard.add_hotkey(cfg["toggle_hotkey"], lambda: stop_async() if rec.recording else start())
        hint = f"press {cfg['toggle_hotkey']} to dictate"
    else:
        key = cfg["hold_key"]

        def on_down(_):
            if not state["down"]:          # ignore key auto-repeat
                state["down"] = True
                start()

        def on_up(_):
            state["down"] = False
            stop_async()

        hold_codes = set(keyboard.key_to_scan_codes(key))

        def on_any(e):
            # Hold key used as a modifier (e.g. Right Ctrl + C) -> it's a shortcut, not dictation.
            if (e.event_type == "down" and state["down"] and e.scan_code not in hold_codes):
                state["cancel"] = True

        keyboard.on_press_key(key, on_down)
        keyboard.on_release_key(key, on_up)
        keyboard.hook(on_any)
        hint = f"hold {key} to dictate"
    status("ready")
    print(f"Ready: {hint}.", flush=True)
    return hint


def hotkey_hint(cfg):
    if cfg["hotkey_mode"] == "toggle":
        return f"press {cfg['toggle_hotkey']} to dictate"
    return f"hold {cfg['hold_key']} to dictate"


def single_instance():
    """False if Murmur is already running (Windows named mutex)."""
    if sys.platform != "win32":
        return True
    import ctypes
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    single_instance.handle = kernel32.CreateMutexW(None, False, "Local\\" + APP_NAME + "-single-instance")
    return kernel32.GetLastError() != 183  # ERROR_ALREADY_EXISTS


def log_to_file():
    """Windowed app has no console: send prints/errors to the log file."""
    if LOG_PATH.exists() and LOG_PATH.stat().st_size > 1_000_000:
        LOG_PATH.replace(LOG_PATH.with_suffix(".old.log"))
    f = open(LOG_PATH, "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = f
    print(f"\n==== {APP_NAME} started {time.strftime('%Y-%m-%d %H:%M:%S')} ====")


def restart():
    import subprocess
    args = [sys.executable] if FROZEN else [sys.executable, str(Path(__file__).resolve())]
    subprocess.Popen(args + ["--restarted"], close_fds=True)
    os._exit(0)


def run_tray(cfg):
    from murmur.tray import Tray
    tray = Tray(hotkey_hint(cfg), on_quit=lambda: (tray.stop(), os._exit(0)), on_restart=restart)

    def setup():
        try:
            run_app(cfg, status=tray.set_status)
            tray.notify(f"Ready. {hotkey_hint(cfg).capitalize()}.")
        except Exception as e:
            import traceback
            traceback.print_exc()
            tray.set_status("error", str(e))
            tray.notify(f"Could not start: {e}")
    tray.run(setup)


def main():
    ap = argparse.ArgumentParser(description=f"{APP_NAME} local dictation")
    ap.add_argument("--console", action="store_true", help="run in this terminal instead of the tray")
    ap.add_argument("--file", help="transcribe an audio file and print the result")
    ap.add_argument("--text", help="run only the formatter on this text")
    ap.add_argument("--app", default="other",
                    help="pretend the text goes to: email | work | personal | code | other")
    ap.add_argument("--restarted", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args()
    ensure_data_dir()
    if FROZEN or sys.stdout is None:
        log_to_file()
    try:
        from murmur.autostart import migrate_old_names
        migrate_old_names()
    except Exception as e:
        print(f"[autostart] {e}")
    cfg = load_config()

    if args.text is not None:
        print(process(args.text, cfg, args.app))
    elif args.file:
        tr = make_transcriber(cfg)
        raw = tr.transcribe(args.file)
        print("RAW:      ", raw)
        print("FORMATTED:\n" + process(raw, cfg, args.app))
    else:
        if args.restarted:
            time.sleep(1.0)  # let the old instance release the mutex
        if not single_instance():
            print(f"{APP_NAME} is already running (see the tray icon).")
            return
        if args.console:
            run_app(cfg)
            print("Ctrl+C here to quit.")
            try:
                while True:
                    time.sleep(1)
            except KeyboardInterrupt:
                print("bye")
        else:
            run_tray(cfg)


if __name__ == "__main__":
    main()
