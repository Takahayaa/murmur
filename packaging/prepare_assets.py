"""Collect what the installer ships: Whisper models (offline use) and the app icon."""
import os
import sys
from pathlib import Path

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "packaging" / "assets"

from faster_whisper.utils import download_model  # noqa: E402

from murmur.tray import make_icon  # noqa: E402

MODELS = ["base.en", "tiny.en"]  # default + the potato-PC option


def main():
    (OUT / "models").mkdir(parents=True, exist_ok=True)
    for name in MODELS:
        dest = OUT / "models" / name
        if not (dest / "model.bin").exists():
            print(f"fetching {name} ...")
            download_model(name, output_dir=str(dest))
        size = sum(f.stat().st_size for f in dest.iterdir()) / 2**20
        print(f"{name}: {size:.0f} MB")

    big = make_icon((40, 40, 48), size=256)
    big.save(OUT / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("icon.ico written")


if __name__ == "__main__":
    main()
