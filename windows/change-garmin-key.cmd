@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0change-garmin-key.ps1"
if errorlevel 1 pause
