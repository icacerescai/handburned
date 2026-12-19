@echo off
rem Opens the window with the real burner. Pressing Burn writes on the disc in the drive.
cd /d "%~dp0"
if not exist .venv\Scripts\pythonw.exe uv sync --locked --no-dev || pause
start "" .venv\Scripts\pythonw.exe -m cdapp
