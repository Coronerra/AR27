@echo off
rem AR27 portable installer. Put the AR27 package in an EMPTY folder (e.g. D:\AR27) and double-click this file.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
echo.
pause
