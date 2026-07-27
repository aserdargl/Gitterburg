@echo off
setlocal

set "LAUNCHER_PATH=%~dp0browser\tools\open_gitterburg_browser.ps1"
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%LAUNCHER_PATH%"

if errorlevel 1 (
    echo.
    echo Gitterburg Browser could not be opened.
    pause
)

endlocal

