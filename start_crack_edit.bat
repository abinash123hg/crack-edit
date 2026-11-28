@echo off
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo Creating virtual environment...
  py -3.12 -m venv .venv
  if errorlevel 1 (
    echo Failed to create venv. Make sure Python 3.12+ is installed.
    pause
    exit /b 1
  )
  call .venv\Scripts\activate.bat
  python -m pip install --upgrade pip
  pip install -r requirements.txt
) else (
  call .venv\Scripts\activate.bat
)

where ffmpeg >nul 2>nul
if errorlevel 1 (
  echo.
  echo  FFmpeg is missing from PATH.
  echo  Install FFmpeg and add it to your system PATH, then try again.
  echo  https://ffmpeg.org/download.html
  echo.
  pause
  exit /b 1
)

echo.
echo  ========================================
echo   CRACK EDIT  v0.3.0
echo   Local prompt-assisted video editor
echo  ========================================
echo.
echo  Opening http://127.0.0.1:8765
echo  Press Ctrl+C to stop the server.
echo.
uvicorn backend.app:app --host 127.0.0.1 --port 8765
