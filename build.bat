@echo off
rem Builds dist\Murmur-Setup-<version>.exe
cd /d "%~dp0"
if not exist .venv (
  python -m venv .venv
  .venv\Scripts\python -m pip install -r requirements.txt pyinstaller pystray pillow
)
.venv\Scripts\python packaging\prepare_assets.py || exit /b 1
.venv\Scripts\pyinstaller packaging\Murmur.spec --noconfirm --distpath dist --workpath build || exit /b 1
"%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" /Q packaging\installer.iss || exit /b 1
echo.
echo Installer ready in dist\
