@echo off
title AR27 installer
rem AR27 installer. Unpack the AR27 zip (e.g. to D:\ so you get D:\AR27), then double-click this file.
rem Everything installs inside this folder. Safe to run again: finished steps are skipped.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
echo.
if errorlevel 2 (
  echo  AR27 is installed, but still needs your sign-up downloads ^(see above^). Run install.bat again after downloading them.
) else if errorlevel 1 (
  echo  The installer stopped with an error ^(see above, and install_log.txt^). Fix it and run install.bat again.
) else (
  echo  All done. Start AR27 with the AR27 shortcut.
)
echo.
echo  Press any key to close this window.
pause > nul
