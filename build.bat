@echo off
setlocal
cd /d "%~dp0"

echo Building KissKaSakenDOl.exe. Leave this window open.
echo.

set "PY="
where py >nul 2>&1 && set "PY=py -3"
if not defined PY where python >nul 2>&1 && set "PY=python"
if not defined PY (
  echo Python 3 is not installed.
  echo Install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
  pause
  exit /b 1
)

echo Installing the build tool and the QR library...
%PY% -m pip install --disable-pip-version-check -q pyinstaller -r requirements.txt
if errorlevel 1 (
  echo Could not install PyInstaller.
  pause
  exit /b 1
)

echo Building...
%PY% build_exe.py
if errorlevel 1 (
  echo.
  echo The build failed.
  pause
  exit /b 1
)

echo.
echo Done. Send the dist folder.
echo It contains KissKaSakenDOl.exe and data\config.json.
pause
