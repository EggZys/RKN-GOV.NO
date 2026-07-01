@echo off
rem Waits until winws2 exits, then fully removes the WinDivert filter driver.
rem Launched hidden+detached by zapret.bat, survives console close.
:loop
ping -n 3 127.0.0.1 >nul
tasklist /fi "imagename eq winws2.exe" | find /i "winws2.exe" >nul && goto loop
sc stop WinDivert >nul 2>&1
sc delete WinDivert >nul 2>&1
exit
