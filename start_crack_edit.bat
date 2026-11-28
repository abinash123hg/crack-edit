@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"

echo.
echo  ========================================
echo   CRACK EDIT  v0.4.0
echo   Local prompt-assisted video editor
echo  ========================================
echo.

REM ---- Check Python ----
where py >nul 2>nul
if errorlevel 1 (
  where python >nul 2>nul
  if errorlevel 1 (
    echo  Python is not installed or not on PATH.
    echo  Download it from: https://www.python.org/downloads/
    echo  IMPORTANT: check "Add Python to PATH" during install.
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

REM ---- Create / activate venv ----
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

REM ---- Install dependencies ----
echo  Checking dependencies...
python -m pip install --upgrade pip >nul 2>nul
pip install -r requirements.txt
if errorlevel 1 (
  echo  Failed to install requirements.
  pause
  exit /b 1
)

REM ---- FFmpeg check (PATH or imageio-ffmpeg fallback) ----
where ffmpeg >nul 2>nul
if errorlevel 1 (
  echo  System FFmpeg not found on PATH.
  echo  Will use imageio-ffmpeg fallback (bundled binary).
  echo  For best performance install system FFmpeg later.
  echo.
) else (
  echo  FFmpeg found on PATH.
)

echo.
echo  Starting server at http://127.0.0.1:8765
echo  Press Ctrl+C to stop.
echo.

REM Open browser after a short delay
start "" cmd /c "timeout /t 2 /nobreak >nul && start http://127.0.0.1:8765"

uvicorn backend.app:app --host 127.0.0.1 --port 8765

endlocal
