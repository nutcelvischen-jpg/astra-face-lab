@echo off
setlocal
set "PYTHONUTF8=1"
py -3.11 "%~dp0scripts\classroom.py" %*
if errorlevel 1 (
    echo.
    echo Check Python 3.11, FFmpeg and the error above.
    pause
    exit /b 1
)
