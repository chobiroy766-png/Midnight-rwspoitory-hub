@echo off
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Creating virtual environment...
    python -m venv .venv || (echo Python 3.11+ is required: https://www.python.org/downloads/ & pause & exit /b 1)
)

echo Installing requirements...
".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r requirements.txt || (pause & exit /b 1)

if not exist ".env" (
    copy "SETUP-KEYS.txt" ".env" >nul
    echo Created .env - fill in DISCORD_TOKEN and the IDs, then run start.bat again.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" main.py
pause
