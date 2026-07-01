@echo off
chcp 866 >nul

:: ############################################################################
:: ##  ZAPRET v2 LAUNCHER + SERVICE MANAGER   (by LoST202)
set "BRAND=MY DPI BYPASS"
:: ############################################################################
:: Режим: запустил батник = обход работает; закрыл окно / S = выключилось.
:: winws2 запускается отдельным минимизированным окном. Меню остаётся тут.
:: ############################################################################

title %BRAND% - zapret2 launcher

net session >nul 2>&1
if %errorlevel% NEQ 0 (
  echo Set U = CreateObject^("Shell.Application"^) > "%temp%\zpadmin.vbs"
  echo U.ShellExecute "%~f0", "", "", "runas", 1 >> "%temp%\zpadmin.vbs"
  "%temp%\zpadmin.vbs"
  exit /b
)

cd /d "%~dp0"
set "BIN=%~dp0bin\"
set "LUA=%~dp0lua\"
set "LISTS=%~dp0lists\"
set "STATE=%~dp0state\"
if not exist "%STATE%" md "%STATE%"

:: Порядок авто-подбора. HFS-VK первый - он единственный полностью рабочий.
set "PRIORITY=bc alt12 alt9 alt alt11 alt4 alt10 autoalt3 simple simplealt simplealt2 alt3 general alt2 alt6 alt7 alt8 auto autoalt autoalt2"

set "CURRENT=(не запущено)"
set "RUNNING="
if exist "%LISTS%ipset-all.bak" (set "IPSTATE=ВЫКЛ") else (set "IPSTATE=ВКЛ")
set "LAST="
if exist "%STATE%last.txt" set /p LAST=<"%STATE%last.txt"

:: --- ANSI-цвета (Win10+) ---
for /f %%a in ('echo prompt $E ^| cmd') do set "ESC=%%a"
set "C0=%ESC%[0m"
set "CT=%ESC%[96m"
set "CG=%ESC%[92m"
set "CY=%ESC%[93m"
set "CW=%ESC%[97m"
set "CD=%ESC%[90m"

call :resume

call :preflight
set "TSVAL="
for /f "tokens=2 delims=:" %%T in ('netsh interface tcp show global ^| findstr /c:"1323"') do set "TSVAL=%%T"
echo %TSVAL% | findstr /i "enabled включен" >nul || netsh interface tcp set global timestamps=enabled >nul 2>&1

:menu
set "ZP_CUR=%CURRENT%" & set "ZP_IP=%IPSTATE%" & set "ZP_LAST=%LAST%" & set "ZP_BRAND=%BRAND%"
set "ZP_OUT=%TEMP%\zpsel.txt"
type nul > "%ZP_OUT%" 2>nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%BIN%menu.ps1"
set "SEL="
set /p SEL=<"%ZP_OUT%"
set "DQUIC=--lua-desync=fake:blob=quic_google:repeats=6" & set "QL7=--filter-l7=quic"
if "%SEL%"=="" goto menu
if /i "%SEL%"=="exit" goto doexit
if /i "%SEL%"=="stop" goto stopw
if /i "%SEL%"=="autopick" goto autoselect
if /i "%SEL%"=="test" goto testcur
if /i "%SEL%"=="testall" goto runtest
if /i "%SEL%"=="ip" goto toggleip
if /i "%SEL%"=="addsite" goto addsite
if /i "%SEL%"=="update" goto updlists
if /i "%SEL%"=="cache" goto dccache
if /i "%SEL%"=="diag" goto diag
set "NAME="
call :def_%SEL%
if not defined NAME goto menu
goto apply

:preflight
set "PFAIL="
for %%F in ("%BIN%winws2.exe" "%BIN%menu.ps1" "%BIN%cygwin1.dll" "%BIN%WinDivert.dll" "%BIN%WinDivert64.sys" "%LUA%zapret-lib.lua" "%LUA%zapret-antidpi.lua" "%LISTS%list-general.txt" "%LISTS%list-google.txt") do if not exist %%F call :pfmiss "%%~nxF"
if defined PFAIL (
  echo.
  echo   [ОШИБКА] Префлайт не пройден - не хватает файлов bin. Проверь распаковку.
  echo.
  pause
  exit /b
)
goto :eof
:pfmiss
echo   [нет файла] %~1
set "PFAIL=1"
goto :eof

:resume
tasklist /fi "imagename eq winws2.exe" | find /i "winws2.exe" >nul || goto :eof
if not exist "%STATE%current.txt" goto :eof
set "RESKEY="
set /p RESKEY=<"%STATE%current.txt"
if not defined RESKEY goto :eof
set "DQUIC=--lua-desync=fake:blob=quic_google:repeats=6" & set "QL7=--filter-l7=quic"
call :def_%RESKEY%
set "CURRENT=%NAME%"
set "RUNNING=1"
goto :eof

:def_bc
set "KEY=bc" & set "NAME=ALT12-v2" & set "DG=--lua-desync=hostfakesplit:host=www.google.com:tcp_ts=-1000:ip_id=zero" & set "DGEN=--lua-desync=fake:blob=blob_stun:tcp_ts=-1000:repeats=8 --lua-desync=fake:blob=tls_max:tcp_ts=-1000:repeats=8 --lua-desync=multisplit:pos=1:seqovl=664:seqovl_pattern=tls_max" & set "DQUIC=--lua-desync=fake:blob=quic_google:repeats=11" & set "QL7="
goto :eof
:def_general
set "KEY=general" & set "NAME=general" & set "DG=--lua-desync=multisplit:pos=1:seqovl=681:seqovl_pattern=tls_google" & set "DGEN=--lua-desync=multisplit:pos=1:seqovl=568:seqovl_pattern=tls_4pda"
goto :eof
:def_alt
set "KEY=alt" & set "NAME=ALT" & set "DG=--lua-desync=fake:blob=tls_google:tcp_ts=-1000:repeats=6 --lua-desync=fakedsplit:pos=midsld:pattern=0x00:tcp_ts=-1000" & set "DGEN=--lua-desync=fake:blob=blob_stun:tcp_ts=-1000:repeats=6 --lua-desync=fake:blob=tls_google:tcp_ts=-1000:repeats=6 --lua-desync=fakedsplit:pos=midsld:pattern=0x00:tcp_ts=-1000"
goto :eof
:def_alt2
set "KEY=alt2" & set "NAME=ALT2" & set "DG=--lua-desync=multisplit:pos=2:seqovl=652:seqovl_pattern=tls_google" & set "DGEN=--lua-desync=multisplit:pos=2:seqovl=652:seqovl_pattern=tls_google"
goto :eof
:def_alt3
set "KEY=alt3" & set "NAME=ALT3" & set "DG=--lua-desync=fake:blob=tls_google:tcp_ts=-1000:tls_mod=rnd,dupsid,sni=www.google.com --lua-desync=hostfakesplit:host=www.google.com:tcp_ts=-1000" & set "DGEN=--lua-desync=fake:blob=tls_4pda:tcp_ts=-1000:tls_mod=rnd,dupsid,sni=ya.ru --lua-desync=hostfakesplit:host=ya.ru:tcp_ts=-1000"
goto :eof
:def_alt4
set "KEY=alt4" & set "NAME=ALT4" & set "DG=--lua-desync=fake:blob=tls_google:tcp_seq=-10000:tcp_ack=-66000:tcp_ts_up:repeats=6 --lua-desync=multisplit:pos=2" & set "DGEN=--lua-desync=fake:blob=blob_stun:tcp_seq=-10000:tcp_ack=-66000:tcp_ts_up:repeats=6 --lua-desync=fake:blob=tls_google:tcp_seq=-10000:tcp_ack=-66000:tcp_ts_up:repeats=6 --lua-desync=multisplit:pos=2"
goto :eof
:def_alt6
set "KEY=alt6" & set "NAME=ALT6" & set "DG=--lua-desync=multisplit:pos=1:seqovl=681:seqovl_pattern=tls_google" & set "DGEN=--lua-desync=multisplit:pos=1:seqovl=681:seqovl_pattern=tls_google"
goto :eof
:def_alt7
set "KEY=alt7" & set "NAME=ALT7" & set "DG=--lua-desync=multisplit:pos=2,sniext+1:seqovl=679:seqovl_pattern=tls_google" & set "DGEN=--lua-desync=multisplit:pos=2,sniext+1:seqovl=679:seqovl_pattern=tls_google"
goto :eof
:def_alt8
set "KEY=alt8" & set "NAME=ALT8" & set "DG=--lua-desync=fake:blob=fake_default_tls:tcp_seq=-10000:tcp_ack=-66000:tcp_ts_up:repeats=6" & set "DGEN=--lua-desync=fake:blob=fake_default_tls:tcp_seq=-10000:tcp_ack=-66000:tcp_ts_up:repeats=6"
goto :eof
:def_alt9
set "KEY=alt9" & set "NAME=ALT9" & set "DG=--lua-desync=hostfakesplit:host=www.google.com:tcp_ts=-1000:repeats=4" & set "DGEN=--lua-desync=hostfakesplit:host=ozon.ru:tcp_ts=-1000:tcp_md5:repeats=4"
goto :eof
:def_alt10
set "KEY=alt10" & set "NAME=ALT10" & set "DG=--lua-desync=fake:blob=tls_google:tcp_ts=-1000:repeats=6" & set "DGEN=--lua-desync=fake:blob=blob_stun:tcp_ts=-1000:repeats=6 --lua-desync=fake:blob=tls_4pda:tcp_ts=-1000:repeats=6"
goto :eof
:def_alt11
set "KEY=alt11" & set "NAME=ALT11" & set "DG=--lua-desync=fake:blob=tls_google:tcp_ts=-1000:repeats=8 --lua-desync=multisplit:pos=1:seqovl=681:seqovl_pattern=tls_google" & set "DGEN=--lua-desync=fake:blob=blob_stun:tcp_ts=-1000:repeats=8 --lua-desync=fake:blob=tls_max:tcp_ts=-1000:repeats=8 --lua-desync=multisplit:pos=1:seqovl=664:seqovl_pattern=tls_max"
goto :eof
:def_alt12
set "KEY=alt12" & set "NAME=ALT12" & set "DG=--lua-desync=hostfakesplit:host=www.google.com:tcp_ts=-1000" & set "DGEN=--lua-desync=fake:blob=blob_stun:tcp_ts=-1000:repeats=8 --lua-desync=fake:blob=tls_max:tcp_ts=-1000:repeats=8 --lua-desync=multisplit:pos=1:seqovl=664:seqovl_pattern=tls_max"
goto :eof
:def_auto
set "KEY=auto" & set "NAME=AUTO" & set "DG=--lua-desync=fake:blob=0x00000000:tcp_seq=-10000:tcp_ack=-66000:tcp_ts_up:repeats=11 --lua-desync=fake:blob=fake_default_tls:tcp_seq=-10000:tcp_ack=-66000:tcp_ts_up:tls_mod=rnd,dupsid,sni=www.google.com:repeats=11 --lua-desync=multidisorder:pos=1,midsld" & set "DGEN=--lua-desync=fake:blob=0x00000000:tcp_seq=-10000:tcp_ack=-66000:tcp_ts_up:repeats=11 --lua-desync=fake:blob=fake_default_tls:tcp_seq=-10000:tcp_ack=-66000:tcp_ts_up:tls_mod=rnd,dupsid,sni=www.google.com:repeats=11 --lua-desync=multidisorder:pos=1,midsld"
goto :eof
:def_autoalt
set "KEY=autoalt" & set "NAME=AUTO-ALT" & set "DG=--lua-desync=fake:blob=fake_default_tls:tcp_seq=-10000:tcp_ack=-66000:tcp_ts_up:tls_mod=rnd,dupsid,sni=www.google.com:repeats=8 --lua-desync=fakedsplit:pos=1" & set "DGEN=--lua-desync=fake:blob=fake_default_tls:tcp_seq=-10000:tcp_ack=-66000:tcp_ts_up:tls_mod=rnd,dupsid,sni=www.google.com:repeats=8 --lua-desync=fakedsplit:pos=1"
goto :eof
:def_autoalt2
set "KEY=autoalt2" & set "NAME=AUTO-ALT2" & set "DG=--lua-desync=fake:blob=fake_default_tls:tcp_seq=-10000:tcp_ack=-66000:tcp_ts_up:tls_mod=rnd,dupsid,sni=www.google.com:repeats=8 --lua-desync=multisplit:pos=1:seqovl=681:seqovl_pattern=tls_google" & set "DGEN=--lua-desync=fake:blob=fake_default_tls:tcp_seq=-10000:tcp_ack=-66000:tcp_ts_up:tls_mod=rnd,dupsid,sni=www.google.com:repeats=8 --lua-desync=multisplit:pos=1:seqovl=681:seqovl_pattern=tls_google"
goto :eof
:def_autoalt3
set "KEY=autoalt3" & set "NAME=AUTO-ALT3" & set "DG=--lua-desync=fake:blob=fake_default_tls:tcp_ts=-1000:tls_mod=rnd,dupsid,sni=www.google.com:repeats=8 --lua-desync=multisplit:pos=1:seqovl=681:seqovl_pattern=tls_google" & set "DGEN=--lua-desync=fake:blob=fake_default_tls:tcp_ts=-1000:tls_mod=rnd,dupsid,sni=www.google.com:repeats=8 --lua-desync=multisplit:pos=1:seqovl=681:seqovl_pattern=tls_google"
goto :eof
:def_simple
set "KEY=simple" & set "NAME=SIMPLE" & set "DG=--lua-desync=fake:blob=tls_google:tcp_ts=-1000:repeats=6" & set "DGEN=--lua-desync=fake:blob=blob_stun:tcp_ts=-1000:repeats=6 --lua-desync=fake:blob=tls_google:tcp_ts=-1000:repeats=6"
goto :eof
:def_simplealt
set "KEY=simplealt" & set "NAME=SIMPLE-ALT" & set "DG=--lua-desync=fake:blob=tls_google:tcp_seq=-10000:tcp_ack=-66000:tcp_ts_up:repeats=6" & set "DGEN=--lua-desync=fake:blob=blob_stun:tcp_seq=-10000:tcp_ack=-66000:tcp_ts_up:repeats=6 --lua-desync=fake:blob=tls_google:tcp_seq=-10000:tcp_ack=-66000:tcp_ts_up:repeats=6"
goto :eof
:def_simplealt2
set "KEY=simplealt2" & set "NAME=SIMPLE-ALT2" & set "DG=--lua-desync=fake:blob=tls_google:tcp_ts=-1000:repeats=6" & set "DGEN=--lua-desync=fake:blob=blob_stun:tcp_ts=-1000:repeats=6 --lua-desync=fake:blob=tls_max:tcp_ts=-1000:repeats=6"
goto :eof

:launch
cd /d "%BIN%"
start "winws2 [%NAME%]" /min "%BIN%winws2.exe" ^
--wf-tcp-out=80,443,2053,2083,2087,2096,8443 ^
--wf-udp-out=443,19294-19344,50000-50100 ^
--lua-init=@"%LUA%zapret-lib.lua" --lua-init=@"%LUA%zapret-antidpi.lua" ^
--blob=quic_google:@"%BIN%quic_initial_www_google_com.bin" ^
--blob=quic_discord:@"%BIN%quic_initial_dbankcloud_ru.bin" ^
--blob=tls_google:@"%BIN%tls_clienthello_www_google_com.bin" ^
--blob=tls_4pda:@"%BIN%tls_clienthello_4pda_to.bin" ^
--blob=tls_max:@"%BIN%tls_clienthello_max_ru.bin" ^
--blob=blob_stun:@"%BIN%stun.bin" ^
--filter-udp=443 %QL7% --hostlist="%LISTS%list-general.txt" --hostlist="%LISTS%list-general-user.txt" --hostlist-exclude="%LISTS%list-exclude.txt" --hostlist-exclude="%LISTS%list-exclude-user.txt" --ipset-exclude="%LISTS%ipset-exclude.txt" --ipset-exclude="%LISTS%ipset-exclude-user.txt" ^
  --payload=quic_initial %DQUIC% ^
  --new ^
--filter-udp=19294-19344,50000-50100 --filter-l7=discord,stun ^
  --payload=stun,discord_ip_discovery --lua-desync=fake:blob=quic_discord:repeats=6 ^
  --new ^
--filter-tcp=2053,2083,2087,2096,8443 --filter-l7=tls --hostlist-domains=discord.media ^
  --payload=tls_client_hello %DG% ^
  --new ^
--filter-tcp=443 --filter-l7=tls --hostlist="%LISTS%list-google.txt" ^
  --payload=tls_client_hello %DG% ^
  --new ^
--filter-tcp=80,443 --filter-l7=tls,http --hostlist="%LISTS%list-general.txt" --hostlist="%LISTS%list-general-user.txt" --hostlist-exclude="%LISTS%list-exclude.txt" --hostlist-exclude="%LISTS%list-exclude-user.txt" --ipset-exclude="%LISTS%ipset-exclude.txt" --ipset-exclude="%LISTS%ipset-exclude-user.txt" ^
  --payload=tls_client_hello,http_req %DGEN% ^
  --new ^
--filter-udp=443 %QL7% --ipset="%LISTS%ipset-all.txt" --hostlist-exclude="%LISTS%list-exclude.txt" --hostlist-exclude="%LISTS%list-exclude-user.txt" --ipset-exclude="%LISTS%ipset-exclude.txt" --ipset-exclude="%LISTS%ipset-exclude-user.txt" ^
  --payload=quic_initial %DQUIC% ^
  --new ^
--filter-tcp=80,443,8443 --filter-l7=tls,http --ipset="%LISTS%ipset-all.txt" --hostlist-exclude="%LISTS%list-exclude.txt" --hostlist-exclude="%LISTS%list-exclude-user.txt" --ipset-exclude="%LISTS%ipset-exclude.txt" --ipset-exclude="%LISTS%ipset-exclude-user.txt" ^
  --payload=tls_client_hello,http_req %DGEN%
goto :eof

:startwatch
> "%temp%\zpwatch.vbs" echo CreateObject("WScript.Shell").Run "%~dp0bin\_killdriver.cmd", 0, False
"%temp%\zpwatch.vbs"
goto :eof

:apply
taskkill /F /IM winws2.exe >nul 2>&1
call :startwatch
call :launch
timeout /t 2 >nul
tasklist /fi "imagename eq winws2.exe" | find /i "winws2.exe" >nul || goto applyfail
set "CURRENT=%NAME%"
set "RUNNING=1"
if defined KEY (> "%STATE%current.txt" echo %KEY%)
goto menu
:applyfail
cls
echo.
echo   [!] winws2 не запустился со стратегией "%NAME%".
echo       Попробуй другую стратегию или нажми D (диагностика).
echo.
pause
goto menu

:autoselect
cls
echo.
echo   Авто-подбор рабочей стратегии (по приоритету). Цель: YouTube + Discord.
echo  --------------------------------------------------------------
taskkill /F /IM winws2.exe >nul 2>&1
set "FOUND="
if defined LAST call :as_try %LAST%
for %%V in (%PRIORITY%) do call :as_try %%V
echo  --------------------------------------------------------------
if defined FOUND (
  call :startwatch
  echo   Выбрано:  %CURRENT%  - работает.
) else (
  echo   Ни одна не пробила цель. Похоже на блок ECH/QUIC/IP или winws2 не стартует.
  echo   Нажми D (диагностика).
  set "CURRENT=(не подобрано)"
)
echo.
pause
goto menu
:as_try
if defined FOUND goto :eof
set "DQUIC=--lua-desync=fake:blob=quic_google:repeats=6" & set "QL7=--filter-l7=quic"
call :def_%1
call :launch
timeout /t 3 >nul
set "OK=0"
call :cq https://www.youtube.com
call :cq https://discord.com
call :cq https://i.ytimg.com
echo     %NAME%  :  %OK% / 3
if %OK% geq 2 (
  set "FOUND=1" & set "CURRENT=%NAME%" & set "RUNNING=1" & set "LAST=%1"
  > "%STATE%last.txt" echo %1
  > "%STATE%current.txt" echo %1
) else (
  taskkill /F /IM winws2.exe >nul 2>&1
)
goto :eof

:testcur
cls
echo.
echo   Тест текущей:  %CURRENT%
echo  --------------------------------------------------------------
set "OK=0" & set "TOTAL=0"
call :cc "YouTube        " https://www.youtube.com
call :cc "YouTube img    " https://i.ytimg.com
call :cc "Discord        " https://discord.com
call :cc "Instagram      " https://www.instagram.com
call :cc "WhatsApp       " https://web.whatsapp.com
call :cc "Google         " https://www.google.com
echo  --------------------------------------------------------------
echo   Итог:  %OK% из %TOTAL%
echo.
pause
goto menu
:cc
set /a TOTAL+=1
curl -s -o nul --connect-timeout 5 --max-time 8 %2
if errorlevel 1 ( echo     [ FAIL ]  %~1 ) else ( set /a OK+=1 & echo     [  OK  ]  %~1 )
goto :eof
:cq
curl -s -o nul --connect-timeout 4 --max-time 6 %1
if not errorlevel 1 set /a OK+=1
goto :eof

:runtest
cls
echo.
echo   ТЕСТ ВСЕХ СТРАТЕГИЙ  (YouTube + Discord + ytimg)
echo  --------------------------------------------------------------
taskkill /F /IM winws2.exe >nul 2>&1
set "CURRENT=(тест...)" & set "RUNNING="
set "BEST=" & set "BESTN=-1"
for %%V in (%PRIORITY%) do call :rt_one %%V
echo  --------------------------------------------------------------
if not defined BEST goto rt_none
echo   Лучшая стратегия:  %BEST%   ( %BESTN% / 3 )
set "AP="
set /p "AP=  Включить её сейчас? (Y = да, иначе в меню): "
if /i "%AP%"=="Y" ( call :def_%BEST% ^& goto apply )
goto menu
:rt_none
echo   Ни одна не пробила цель. Нажми D (диагностика).
pause
goto menu
:rt_one
call :def_%1
call :launch
timeout /t 3 >nul
set "OK=0"
call :cq https://www.youtube.com
call :cq https://discord.com
call :cq https://i.ytimg.com
echo     %NAME%  :  %OK% / 3
taskkill /F /IM winws2.exe >nul 2>&1
if %OK% gtr %BESTN% ( set "BESTN=%OK%" ^& set "BEST=%1" )
goto :eof

:diag
cls
echo.
echo   ДИАГНОСТИКА
echo  --------------------------------------------------------------
echo   [Файлы bin]
call :preflight
echo     [  OK  ] ключевые файлы на месте.
echo.
echo   [Base Filtering Engine] (нужен для работы WinDivert)
sc query BFE | findstr /I "RUNNING" >nul && (echo     [  OK  ] BFE запущен.) || (echo     [ !!!! ] BFE не запущен - обход НЕ заработает.)
echo.
echo   [TCP timestamps] (нужны для tcp_ts fooling)
netsh interface tcp show global | findstr /i "timestamps" | findstr /i "enabled включ" >nul && (echo     [  OK  ] включены.) || (echo     [  ??  ] выключены - включаю... & netsh interface tcp set global timestamps=enabled >nul 2>&1)
echo.
echo   [Системный прокси]
for /f "tokens=3" %%A in ('reg query "HKCU\Software\Microsoft\Windows\CurrentVersion\Internet Settings" /v ProxyEnable 2^>nul ^| findstr ProxyEnable') do set "PRX=%%A"
if "%PRX%"=="0x1" (echo     [  ??  ] системный прокси ВКЛЮЧЕН - может мешать.) else (echo     [  OK  ] прокси выключен.)
echo.
echo   [Конфликты ПО]
call :conf "AdguardSvc.exe" "Adguard (мешает Discord)" task
call :conf "Killer"        "Killer сетевой сервис"      svc
call :conf "SmartByte"     "SmartByte"                  svc
call :conf "TracSrvWrapper" "Check Point"               svc
call :conf "GoodbyeDPI"    "GoodbyeDPI (другой обход)"  svc
echo.
echo   [hosts файл]
findstr /I "youtube.com youtu.be" "%SystemRoot%\System32\drivers\etc\hosts" >nul 2>&1 && (echo     [  ??  ] в hosts есть youtube - может ломать доступ.) || (echo     [  OK  ] hosts чистый.)
echo.
echo   [WinDivert] (висящий драйвер без winws2)
tasklist /fi "imagename eq winws2.exe" | find /i "winws2.exe" >nul
set "WW=%errorlevel%"
sc query WinDivert | findstr /I "RUNNING" >nul
set "WD=%errorlevel%"
if "%WW%"=="1" if "%WD%"=="0" (echo     [  ??  ] WinDivert висит без winws2 - чищу... & sc stop WinDivert >nul 2>&1 & sc delete WinDivert >nul 2>&1 & echo     [  OK  ] удалён.)
if not "%WD%"=="0" echo     [  OK  ] WinDivert не висит.
echo.
echo   [winws2 / DNS / доступность]
tasklist /fi "imagename eq winws2.exe" | find /i "winws2.exe"
nslookup youtube.com 2>nul | find /i "Address"
set "OK=0" & set "TOTAL=0"
call :cc "YouTube        " https://www.youtube.com
call :cc "Discord        " https://discord.com
echo  --------------------------------------------------------------
echo.
pause
goto menu
:conf
if /i "%~3"=="task" ( tasklist /FI "IMAGENAME eq %~1" | find /I "%~1" >nul ) else ( sc query | findstr /I "%~1" >nul )
if not errorlevel 1 ( echo     [ !!!! ] найдено: %~2 ) else ( echo     [  OK  ] %~2 - нет )
goto :eof

:toggleip
if exist "%LISTS%ipset-all.bak" (
  move /y "%LISTS%ipset-all.bak" "%LISTS%ipset-all.txt" >nul
  set "IPSTATE=ВКЛ"
) else (
  move /y "%LISTS%ipset-all.txt" "%LISTS%ipset-all.bak" >nul
  echo 203.0.113.113/32> "%LISTS%ipset-all.txt"
  set "IPSTATE=ВЫКЛ"
)
if "%RUNNING%"=="1" goto apply
goto menu

:updlists
cls
echo.
echo   ОБНОВЛЕНИЕ СПИСКОВ (с GitHub Flowseal)
echo  --------------------------------------------------------------
echo   Качаю ipset-all.txt ...
set "IPURL=https://raw.githubusercontent.com/Flowseal/zapret-discord-youtube/refs/heads/main/.service/ipset-service.txt"
if exist "%LISTS%ipset-all.bak" del /q "%LISTS%ipset-all.bak" >nul 2>&1
curl --ssl-no-revoke -L -f -o "%LISTS%ipset-all.txt.new" "%IPURL%"
if exist "%LISTS%ipset-all.txt.new" (
  move /y "%LISTS%ipset-all.txt.new" "%LISTS%ipset-all.txt" >nul
  set "IPSTATE=ВКЛ"
  echo     [  OK  ] ipset-all.txt обновлён.
) else (
  echo     [ FAIL ] не скачалось. Проверь интернет.
)
echo.
echo   Списки доменов (list-general и т.п.) можно править вручную в папке lists.
echo  --------------------------------------------------------------
echo.
pause
goto menu

:dccache
cls
echo.
echo   ЧИСТКА КЭША DISCORD
echo  --------------------------------------------------------------
tasklist /FI "IMAGENAME eq Discord.exe" | find /I "Discord.exe" >nul
if not errorlevel 1 ( echo   Discord запущен, закрываю... & taskkill /IM Discord.exe /F >nul 2>&1 )
for %%d in ("Cache" "Code Cache" "GPUCache") do (
  if exist "%appdata%\discord\%%~d" (
    rd /s /q "%appdata%\discord\%%~d" 2>nul && echo     [  OK  ] удалено: %%~d
  )
)
echo  --------------------------------------------------------------
echo.
pause
goto menu

:stopw
taskkill /F /IM winws2.exe >nul 2>&1
sc stop WinDivert >nul 2>&1
sc delete WinDivert >nul 2>&1
type nul > "%STATE%current.txt" 2>nul
set "CURRENT=(остановлено)"
set "RUNNING="
goto menu
:doexit
taskkill /F /IM winws2.exe >nul 2>&1
sc stop WinDivert >nul 2>&1
sc delete WinDivert >nul 2>&1
type nul > "%STATE%current.txt" 2>nul
exit /b

:addsite
cls
echo.
echo   Добавить сайт  (list-general-user.txt)
echo   Вставь ссылку или домен, напр.:  https://www.example.com/page
echo.
set "S="
set /p "S=  Сайт (пусто = отмена): "
if not defined S goto menu
set "S=%S:https://=%"
set "S=%S:http://=%"
for /f "delims=/ tokens=1" %%a in ("%S%") do set "S=%%a"
for /f "delims=? tokens=1" %%a in ("%S%") do set "S=%%a"
for /f "delims=: tokens=1" %%a in ("%S%") do set "S=%%a"
if /i "%S:~0,4%"=="www." set "S=%S:~4%"
set "p1=" & set "p2="
for %%a in (%S:.= %) do call :ashift %%a
if not defined p2 goto menu
if defined p1 (set "BASE=%p1%.%p2%") else (set "BASE=%p2%")
findstr /i /x /c:"%BASE%" "%LISTS%list-general-user.txt" >nul 2>&1 && goto adup
echo %BASE%>>"%LISTS%list-general-user.txt"
echo.
echo   Добавлено:  %BASE%   (+ поддомены). Применится при следующем запуске.
echo.
pause
goto menu
:adup
echo.
echo   Уже в списке:  %BASE%
echo.
pause
goto menu
:ashift
set "p1=%p2%"
set "p2=%1"
goto :eof
