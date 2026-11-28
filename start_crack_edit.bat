@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"

echo.
echo  ========================================
echo   CRACK EDIT  v0.4.0
echo   100%% CPU-Only Local Video Editor
echo  ========================================
echo.

REM ---- 1. Check Python ----
where py >nul 2>nul
if errorlevel 1 (
  where python >nul 2>nul
  if errorlevel 1 (
    echo  Python is not installed or not on PATH.
    echo  Download Python 3.12+ from:
    echo  https://www.python.org/downloads/
    echo  IMPORTANT: check "Add python.exe to PATH" during install.
    echo.
    pause
    exit /b 1
  )
  set "PY=python"
) else (
  set "PY=py -3.12"
  %PY% --version >nul 2>nul
  if errorlevel 1 set "PY=py"
)

REM ---- 2. Create / activate venv ----
if not exist ".venv\Scripts\python.exe" (
  echo  Creating virtual environment...
  %PY% -m venv .venv
  if errorlevel 1 (
    echo  Failed to create venv.
    pause
    exit /b 1
  )
)
call .venv\Scripts\activate.bat

REM ---- 3. Install packages ----
echo  Checking packages...
python -m pip install --upgrade pip >nul 2>nul
pip install -r requirements.txt
if errorlevel 1 (
  echo  Package install failed.
  pause
  exit /b 1
)

REM ---- 4. FFmpeg check (PATH or imageio-ffmpeg fallback later) ----
where ffmpeg >nul 2>nul
if errorlevel 1 (
  echo.
  echo  FFmpeg not found on PATH.
  echo  The app will try imageio-ffmpeg as fallback.
  echo  For best results install FFmpeg:
  echo  https://ffmpeg.org/download.html
  echo.
)

REM ---- 5. Start server + open browser ----
echo.
echo  Starting server at http://127.0.0.1:8765
echo  Press Ctrl+C to stop.
echo.

start "" http://127.0.0.1:8765
uvicorn backend.app:app --host 127.0.0.1 --port 8765

endlocal
