@echo off
REM ============================================================
REM  GHXZ Crisp Export – Windows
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
set "OUTPUT=%~dpn1_CRISP.mp4"

echo.
echo  Input : %INPUT%
echo  Output: %OUTPUT%
echo.
echo  Applying unsharp + contrast/sat + high-bitrate x264...
echo.

ffmpeg -y -i "%INPUT%" ^
  -vf "unsharp=luma_msize_x=5:luma_msize_y=5:luma_amount=0.8,eq=contrast=1.06:saturation=1.08" ^
  -c:v libx264 -crf 16 -preset slow -pix_fmt yuv420p ^
  -c:a aac -b:a 192k ^
  -movflags +faststart ^
  "%OUTPUT%"

if errorlevel 1 (
    echo.
    echo  FFmpeg failed. Make sure ffmpeg is on your PATH.
    pause
    exit /b 1
)

echo.
echo  Done → %OUTPUT%
echo.
pause
