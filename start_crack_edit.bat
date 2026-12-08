@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"

echo.
echo  ========================================
echo   CRACK EDIT  v0.6.0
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
python -m pip install -r requirements.txt
if errorlevel 1 (
  echo  Package install failed.
  pause
  exit /b 1
)

REM ---- 4. Make sure FFmpeg is on PATH (installed to C:\ffmpeg\bin) ----
if exist "C:\ffmpeg\bin\ffmpeg.exe" set "PATH=C:\ffmpeg\bin;%PATH%"
where ffmpeg >nul 2>nul
if errorlevel 1 (
  echo FFmpeg is missing. Install a full FFmpeg build and add its bin folder to PATH.
  echo https://ffmpeg.org/download.html
  pause
  exit /b 1
)
where ffprobe >nul 2>nul
if errorlevel 1 (
  echo ffprobe is missing. Install the full FFmpeg build and add its bin folder to PATH.
  pause
  exit /b 1
)

REM ---- 5. Start server + open browser ----
echo.
echo  Starting server at http://127.0.0.1:8765
echo  Press Ctrl+C to stop.
echo.

start "" http://127.0.0.1:8765
uvicorn backend.app:app --host 127.0.0.1 --port 8765

endlocal
