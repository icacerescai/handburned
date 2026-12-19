@echo off
rem Opens the window with a simulated burner. It never touches a drive.
cd /d "%~dp0"
if not exist .venv\Scripts\pythonw.exe uv sync --locked --no-dev || pause
start "" .venv\Scripts\pythonw.exe -m cdapp --simulated
