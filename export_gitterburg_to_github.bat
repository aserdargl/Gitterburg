@echo off
setlocal
title Gitterburg Main Branch Backup
set "SCRIPT_DIR=%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT_DIR%tools\export_gitterburg_to_github.ps1" %*
set "EXPORT_EXIT_CODE=%ERRORLEVEL%"
if not "%EXPORT_EXIT_CODE%"=="0" echo Backup failed. Review the error above.
if "%~1"=="" pause
exit /b %EXPORT_EXIT_CODE%

