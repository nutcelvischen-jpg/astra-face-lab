@echo off
setlocal DisableDelayedExpansion
set "PYTHONUTF8=1"
set "VIDEO_ENV=%LOCALAPPDATA%\AstraFaceLab\video-py311"
set "VIDEO_PY=%VIDEO_ENV%\Scripts\python.exe"
set "REQUIREMENTS=%~dp0requirements-video.txt"
if not defined LOCALAPPDATA goto setup_error
if not exist "%VIDEO_PY%" (
    echo Creating the local Python 3.11 environment...
    py -3.11 -m venv "%VIDEO_ENV%"
    if errorlevel 1 goto setup_error
)
if not exist "%VIDEO_ENV%\installed.txt" goto install
fc /b "%REQUIREMENTS%" "%VIDEO_ENV%\installed.txt" >nul 2>&1
if not errorlevel 1 goto launch

:install
echo Installing local video tools. The first start can take a few minutes.
"%VIDEO_PY%" -m pip install --disable-pip-version-check -r "%REQUIREMENTS%"
if errorlevel 1 goto setup_error
"%VIDEO_PY%" -c "import cv2, mediapipe, numpy, PIL, tkinter"
if errorlevel 1 goto setup_error
copy /y "%REQUIREMENTS%" "%VIDEO_ENV%\installed.txt" >nul
if errorlevel 1 goto setup_error

:launch
"%VIDEO_PY%" "%~dp0scripts\classroom.py" %*
if errorlevel 1 goto setup_error
exit /b 0

:setup_error
echo.
echo Cannot start ASTRA. Check your network, Python 3.11 and the error above.
pause
exit /b 1
