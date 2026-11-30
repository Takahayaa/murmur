@echo off
rem Developer run: prints every dictation in this window. The installed app uses the tray instead.
cd /d "%~dp0"
if not exist .venv (
  python -m venv .venv
  .venv\Scripts\python -m pip install -r requirements.txt
)
.venv\Scripts\python main.py --console %*
