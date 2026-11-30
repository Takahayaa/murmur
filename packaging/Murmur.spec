# PyInstaller build file:  .venv\Scripts\pyinstaller packaging\Murmur.spec --noconfirm
# Produces dist\Murmur\Murmur.exe (folder build: starts faster than a one-file exe).
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

ROOT = Path(SPECPATH).parent
ASSETS = ROOT / "packaging" / "assets"

datas = [
    (str(ROOT / "packaging" / "default_config.json"), "."),
    (str(ASSETS / "models"), "models"),
    (str(ROOT / "README.md"), "."),
    (str(ROOT / "THIRD_PARTY_NOTICES.md"), "."),
]
datas += collect_data_files("faster_whisper")          # Silero VAD model
binaries = collect_dynamic_libs("ctranslate2") + collect_dynamic_libs("onnxruntime")

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=["pystray._win32", "murmur.tray", "murmur.autostart", "murmur.polish"],
    excludes=["tkinter", "matplotlib", "IPython", "pytest", "scipy", "pandas", "torch",
              "librosa", "numba", "PyQt5", "PySide6"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="Murmur",
    icon=str(ASSETS / "icon.ico"),
    console=False,                 # tray app, no black console window
    upx=False,
    version=None,
)
coll = COLLECT(exe, a.binaries, a.datas, name="Murmur", upx=False)
