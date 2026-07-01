@echo off
chcp 65001 >nul
title Сборка RKN GOV.NO (GUI + лаунчер)
cd /d "%~dp0.."

echo === [1/2] Сборка GUI-exe (Zapret-GUI-NEW.exe) ===
pyinstaller --clean --noconfirm --distpath dist --workpath build\work build\gui.spec
if errorlevel 1 goto err

echo.
echo === [2/2] Сборка лаунчера (RKN-Setup.exe) ===
pyinstaller --clean --noconfirm --distpath dist --workpath build\work build\launcher.spec
if errorlevel 1 goto err

echo.
echo ГОТОВО:
echo   dist\Zapret-GUI-NEW.exe
echo   dist\RKN-Setup.exe
echo.
pause
goto :eof

:err
echo.
echo [!] СБОРКА УПАЛА. Смотри вывод выше.
pause
exit /b 1
