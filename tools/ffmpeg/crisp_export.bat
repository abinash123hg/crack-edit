@echo off
REM ============================================================
REM  GHXZ Crisp Export - Windows (Instagram Viral Proof)
REM  Default: 1080x1920, 60fps CFR, hardware encoder when available
REM  Usage: drag an .mp4/.mov onto this file
REM         or: crisp_export.bat input.mp4 [proxy]
REM ============================================================

setlocal enabledelayedexpansion

if "%~1"=="" (
    echo.
    echo  Drag and drop an .mp4 or .mov file onto this script.
    echo  Optional second argument: proxy ^(fast 540x960 preview^)
    echo.
    pause
    exit /b 1
)

set "INPUT=%~1"
set "MODE=%~2"

if /I "%MODE%"=="proxy" (
    set "OUTPUT=%~dpn1_IG_PROXY.mp4"
    set "FILTER=scale=540:960:flags=lanczos,cas=0.3,fps=24"
    set "VOPTS=-preset ultrafast -crf 30"
    set "AUDIO=-c:a aac -b:a 96k -ar 44100"
) else (
    set "OUTPUT=%~dpn1_IG_VIRAL_60FPS.mp4"
    set "FILTER=scale=1080:1920:flags=lanczos,cas=0.5,fps=60"
    set "VOPTS=-preset slow -crf 15 -profile:v high -level 4.2"
    set "AUDIO=-c:a aac -b:a 320k -ar 48000"
)

set "VCODEC=libx264"
if /I not "%MODE%"=="proxy" (
    ffmpeg -hide_banner -encoders 2>nul | findstr /C:"h264_nvenc" >nul && (
        set "VCODEC=h264_nvenc"
        set "VOPTS=-preset p6 -rc vbr -cq 19 -b:v 0"
    )
    if "!VCODEC!"=="libx264" (
        ffmpeg -hide_banner -encoders 2>nul | findstr /C:"h264_amf" >nul && (
            set "VCODEC=h264_amf"
            set "VOPTS=-quality quality -rc cqp -qp_i 19 -qp_p 19"
        )
    )
    if "!VCODEC!"=="libx264" (
        ffmpeg -hide_banner -encoders 2>nul | findstr /C:"h264_qsv" >nul && (
            set "VCODEC=h264_qsv"
            set "VOPTS=-preset veryfast -global_quality 19"
        )
    )
)

echo.
echo  Input : %INPUT%
echo  Output: %OUTPUT%
echo  Codec : %VCODEC%
echo.

ffmpeg -y -i "%INPUT%" ^
  -vf "%FILTER%" ^
  -c:v %VCODEC% %VOPTS% ^
  -pix_fmt yuv420p ^
  -movflags +faststart ^
  %AUDIO% ^
  "%OUTPUT%"

if errorlevel 1 (
    if /I not "%VCODEC%"=="libx264" (
        echo.
        echo  Hardware encoder failed. Retrying on CPU ^(libx264^)...
        echo.
        ffmpeg -y -i "%INPUT%" ^
          -vf "%FILTER%" ^
          -c:v libx264 -preset slow -crf 15 -profile:v high -level 4.2 ^
          -pix_fmt yuv420p ^
          -movflags +faststart ^
          %AUDIO% ^
          "%OUTPUT%"
    )
)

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
