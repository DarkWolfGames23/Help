@echo off
title Jarvis
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  echo.
  echo Python is not installed. Get it from https://www.python.org/downloads/
  echo During install, tick "Add python.exe to PATH". Then double-click this file again.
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
  py -3 -m venv .venv
)
call .venv\Scripts\activate.bat
python -m pip install -q --disable-pip-version-check -r requirements.txt
python -m jarvis
pause
