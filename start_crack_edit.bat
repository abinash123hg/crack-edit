@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -3.12 -m venv .venv
  call .venv\Scripts\activate.bat
  python -m pip install --upgrade pip
  pip install -r requirements.txt
) else (
  call .venv\Scripts\activate.bat
)
where ffmpeg >nul 2>nul
if errorlevel 1 (
  echo FFmpeg is missing. Install FFmpeg and add it to PATH.
  pause
  exit /b 1
)
uvicorn backend.app:app --host 127.0.0.1 --port 8765
