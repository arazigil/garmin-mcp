@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0install-garmin-mcp.ps1"
if errorlevel 1 pause
