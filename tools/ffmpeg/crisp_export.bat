@echo off
REM ============================================================
REM  GHXZ Crisp Export – Windows (Instagram Viral Proof)
REM  1080x1920 · 60fps CFR · libx264 high · CRF 15 · slow
REM  Drag & drop an exported .mp4 or .mov onto this .bat file
REM ============================================================

if "%~1"=="" (
    echo.
    echo  Drag and drop an .mp4 or .mov file onto this script.
    echo.
    pause
    exit /b 1
)

set "INPUT=%~1"
set "OUTPUT=%~dpn1_IG_VIRAL_60FPS.mp4"

echo.
echo  Input : %INPUT%
echo  Output: %OUTPUT%
echo.
echo  Applying Instagram-proof settings (1080x1920 60fps CRF15)...
echo.

ffmpeg -y -i "%INPUT%" ^
  -vf "scale=1080:1920:flags=lanczos,cas=0.5,fps=60" ^
  -c:v libx264 -preset slow -crf 15 ^
  -profile:v high -level 4.2 -pix_fmt yuv420p ^
  -movflags +faststart ^
  -c:a aac -b:a 320k -ar 48000 ^
  "%OUTPUT%"

if errorlevel 1 (
    echo.
    echo  FFmpeg failed. Make sure ffmpeg is on your PATH.
    pause
    exit /b 1
)

echo.
echo  Export Complete: %OUTPUT%
echo.
pause
