@echo off
setlocal
cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" "build_setup.py" %*
) else (
    py -3 "build_setup.py" %*
)

if errorlevel 1 (
    echo.
    echo Setup build failed.
    pause
    exit /b %errorlevel%
)

echo.
echo Setup build finished.
pause
