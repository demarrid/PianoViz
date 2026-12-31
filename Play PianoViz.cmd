@echo off
title PianoViz
echo Building PianoViz. The game opens by itself when this finishes.
echo.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Play-PianoViz.ps1" %*
if errorlevel 1 (
    echo.
    echo PianoViz did not start. The reason is shown above.
    pause
    exit /b 1
)
