@echo off
title Vision
echo Building Vision. The game opens by itself when this finishes.
echo.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Play-Vision.ps1" %*
if errorlevel 1 (
    echo.
    echo Vision did not start. The reason is shown above.
    pause
    exit /b 1
)
