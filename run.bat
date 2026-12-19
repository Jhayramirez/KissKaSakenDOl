@echo off
setlocal
cd /d "%~dp0"

echo Leave this window open. Closing it stops the desk.
echo.

set "PY="
where py >nul 2>&1 && set "PY=py -3"
if not defined PY where python >nul 2>&1 && set "PY=python"
if not defined PY (
  echo Python 3 is not installed.
  echo Install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
  echo Then double-click this file again.
  pause
  exit /b 1
)

if exist ".venv" if not exist ".venv\Scripts\python.exe" (
  echo Replacing a Python environment that is not for Windows...
  rmdir /s /q ".venv"
)

if not exist ".venv\Scripts\python.exe" (
  echo Creating the local Python environment...
  %PY% -m venv .venv
  if errorlevel 1 (
    echo Could not create the environment.
    pause
    exit /b 1
  )
)

".venv\Scripts\python.exe" -c "import segno" >nul 2>&1
if errorlevel 1 (
  echo Installing what the desk needs...
  ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt
  if errorlevel 1 (
    echo Could not install requirements.
    pause
    exit /b 1
  )
)

echo Starting KissKaSakenDOl at http://127.0.0.1:8734
".venv\Scripts\python.exe" -u app.py
if errorlevel 1 (
  echo.
  echo The desk stopped. If the page was already open, close the other window and try again.
  pause
)
