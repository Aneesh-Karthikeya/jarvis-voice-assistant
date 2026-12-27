@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
    echo The Python environment for Jarvis is missing. Double-click "Install Jarvis", or see README.md.
    pause
    exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" main.py
