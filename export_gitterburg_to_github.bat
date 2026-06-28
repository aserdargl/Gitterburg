@echo off
title Gitterburg Main Branch Backup
set SCRIPT_DIR=%~dp0
powershell -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT_DIR%tools\export_gitterburg_to_github.ps1"
if errorlevel 1 echo Backup failed. Review the error above.
pause

