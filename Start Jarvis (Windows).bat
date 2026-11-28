@echo off
title Jarvis
cd /d "%~dp0"
if exist "%USERPROFILE%\.local\bin\claude.exe" set "PATH=%USERPROFILE%\.local\bin;%PATH%"
set PY=py -3
where py >nul 2>nul
if errorlevel 1 set PY=python
%PY% --version >nul 2>nul
if errorlevel 1 (
  echo.
  echo Python is not installed. Open PowerShell and paste:
  echo     winget install Python.Python.3.13
  echo Then close PowerShell and double-click this file again.
  echo.
  pause
  exit /b
)
where claude >nul 2>nul
if errorlevel 1 (
  echo.
  echo Claude Code is not installed. Open PowerShell and paste:
  echo     irm https://claude.ai/install.ps1 ^| iex
  echo Then type  claude  and log in. Then double-click this file again.
  echo.
  pause
  exit /b
)
if not exist .venv (
  echo First time setup, this takes a minute...
  %PY% -m venv .venv
)
call .venv\Scripts\activate.bat
python -m pip install -q --disable-pip-version-check -r requirements.txt
python -c "import tkinter" >nul 2>nul
if errorlevel 1 (
  python -m jarvis --console
  pause
  exit /b
)
rem Open the Jarvis window and close this black box.
start "" ".venv\Scripts\pythonw.exe" -m jarvis
exit
