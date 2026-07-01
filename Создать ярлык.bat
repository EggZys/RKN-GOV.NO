@echo off
chcp 65001 >nul
title Создание ярлыка "Обход DPI"

:: ############################################################################
:: Пересоздаёт "Обход DPI.lnk" с путём относительно ТЕКУЩЕЙ папки.
:: Запусти этот файл один раз на новом ПК — ярлык заработает где угодно.
:: ############################################################################

set "DIR=%~dp0"
if "%DIR:~-1%"=="\" set "DIR=%DIR:~0,-1%"

set "LNK=%DIR%\Обход DPI.lnk"
set "TARGET=%DIR%\zapret.bat"
set "ICON=%DIR%\icon.ico"

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$s=New-Object -ComObject WScript.Shell;" ^
  "$l=$s.CreateShortcut('%LNK%');" ^
  "$l.TargetPath='%SystemRoot%\System32\cmd.exe';" ^
  "$l.Arguments='/c \"%TARGET%\"';" ^
  "$l.WorkingDirectory='%DIR%';" ^
  "$l.IconLocation='%ICON%,0';" ^
  "$l.Description='Обход DPI (zapret)';" ^
  "$l.Save()"

echo.
echo   Готово. Ярлык "Обход DPI" пересоздан под эту папку:
echo   %DIR%
echo.
echo   Теперь его можно запускать на этом ПК. При переносе на другой ПК
echo   запусти этот файл снова.
echo.
pause
