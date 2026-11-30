"""Where things live, for both `python main.py` and the installed .exe."""
import os
import shutil
import sys
from pathlib import Path

APP_NAME = "Murmur"
APP_VERSION = "1.0.0"

FROZEN = getattr(sys, "frozen", False)           # running from the PyInstaller build
BUNDLE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
SOURCE_ROOT = Path(__file__).resolve().parents[1]

# Installed app: settings and logs go to %APPDATA%\Murmur (Program Files is read-only).
DATA_DIR = (Path(os.environ.get("APPDATA", Path.home())) / APP_NAME) if FROZEN else SOURCE_ROOT
CONFIG_PATH = DATA_DIR / "config.json"
LOG_PATH = DATA_DIR / "murmur.log"
MODELS_DIR = BUNDLE / "models"                   # Whisper models shipped with the installer


OLD_NAMES = ["FlowType"]  # earlier names of this app; their settings are carried over


def ensure_data_dir():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if FROZEN and not CONFIG_PATH.exists():
        appdata = Path(os.environ.get("APPDATA", Path.home()))
        old = [appdata / n / "config.json" for n in OLD_NAMES]
        source = next((p for p in old if p.exists()), BUNDLE / "default_config.json")
        if source.exists():
            shutil.copy(source, CONFIG_PATH)


def model_path(name):
    """Use the bundled copy of a Whisper model if we shipped it, else let faster-whisper download it."""
    local = MODELS_DIR / name
    return str(local) if (local / "model.bin").exists() else name
