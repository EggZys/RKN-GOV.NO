@echo off
chcp 65001 >nul
title MY DPI BYPASS - GUI
cd /d "%~dp0"

set "PYW="
where pythonw >nul 2>&1 && set "PYW=pythonw"
if not defined PYW if exist "%LOCALAPPDATA%\Programs\Python\Python311\pythonw.exe" set "PYW=%LOCALAPPDATA%\Programs\Python\Python311\pythonw.exe"
if not defined PYW (
  echo Python не найден. Установите Python 3 и pywebview: pip install pywebview
  pause
  exit /b
)

start "" "%PYW%" "%~dp0gui\app.py"
exit /b
