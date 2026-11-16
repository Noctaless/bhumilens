@echo off
REM ==========================================================================
REM BHUMILENS.BAT - menu peluncur dashboard (dipakai oleh shortcut di Desktop)
REM   1 = pakai sendiri (hanya laptop ini)
REM   2 = bagikan ke rekan di jaringan yang sama (wajib kata_sandi)
REM ==========================================================================
setlocal
cd /d "%~dp0"
title BhumiLens - Dashboard Klasifikasi Tutupan Lahan

REM --- baca port dan kata sandi dari pengaturan.yaml ---
set "PORT=8765"
for /f "tokens=2 delims=: " %%a in ('findstr /b /c:"port:" pengaturan.yaml') do set "PORT=%%a"
set "SANDI="
for /f "tokens=1,* delims=:" %%a in ('findstr /b /c:"kata_sandi:" pengaturan.yaml') do set "SANDI=%%b"
if defined SANDI set "SANDI=%SANDI: =%"
if defined SANDI set "SANDI=%SANDI:"=%"

REM --- alamat IP laptop ini di jaringan lokal ---
set "IP="
for /f "usebackq delims=" %%i in (`powershell -NoProfile -Command "(Get-NetIPConfiguration | Where-Object {$_.IPv4DefaultGateway} | Select-Object -First 1).IPv4Address.IPAddress"`) do set "IP=%%i"
if not defined IP set "IP=(tidak terhubung ke jaringan)"

REM --- apakah server sudah berjalan? ---
set "JALAN="
netstat -ano | findstr /r /c:":%PORT% .*LISTENING" >nul && set "JALAN=1"

:menu
cls
echo.
echo  ================================================================
echo    BHUMILENS  -  Dashboard Klasifikasi Tutupan Lahan
echo  ================================================================
echo.
if defined JALAN (
  echo    [!] Dashboard sudah berjalan di jendela lain.
  echo        Pilih 3 untuk membuka browser saja, atau tutup jendela
  echo        server lama dulu bila ingin ganti mode.
  echo.
)
echo    [1] PAKAI SENDIRI
echo        Hanya bisa dibuka dari laptop ini. Browser terbuka otomatis.
echo.
echo    [2] BAGIKAN KE REKAN (jaringan Wi-Fi/LAN yang sama)
echo        Rekan membuka dashboard dari laptopnya dengan kata sandi.
echo.
echo    [3] Buka browser saja (bila dashboard sudah berjalan)
echo    [0] Keluar
echo.
set "PILIH="
set /p "PILIH=   Pilihan Anda (1/2/3/0): "
if "%PILIH%"=="1" goto sendiri
if "%PILIH%"=="2" goto bagikan
if "%PILIH%"=="3" goto browser
if "%PILIH%"=="0" exit /b
goto menu

:sendiri
cls
echo.
echo  ================================================================
echo    MODE PAKAI SENDIRI
echo  ================================================================
echo    Alamat     : http://127.0.0.1:%PORT%
echo    Kata sandi : %SANDI%   (nama pengguna boleh apa saja)
echo.
echo    - Browser akan terbuka sendiri dalam beberapa detik.
echo    - Biarkan jendela ini terbuka selama dashboard dipakai.
echo    - Untuk berhenti: tutup jendela ini atau tekan Ctrl+C.
echo  ================================================================
echo.
start "" /min cmd /c "timeout /t 4 >nul & start http://127.0.0.1:%PORT%"
call jalankan.bat server.py
pause
exit /b

:bagikan
if not defined SANDI (
  echo.
  echo    Mode berbagi butuh kata sandi. Isi baris kata_sandi di
  echo    pengaturan.yaml, lalu jalankan ulang.
  pause
  goto menu
)
cls
echo.
echo  ================================================================
echo    MODE BAGIKAN KE REKAN
echo  ================================================================
echo.
echo    KIRIM KE REKAN ANDA:
echo    ----------------------------------------------------------
echo    Alamat     : http://%IP%:%PORT%
echo    Kata sandi : %SANDI%
echo    Nama pengguna boleh diisi apa saja.
echo    Tekan Ctrl+F5 sekali agar memuat versi terbaru.
echo    ----------------------------------------------------------
echo.
echo    CATATAN UNTUK ANDA:
echo    - Laptop Anda dan rekan harus di Wi-Fi/LAN yang sama.
echo    - Bila Windows Firewall bertanya: pilih Private networks,
echo      lalu Allow access.
echo    - Semua proses berjalan di laptop ini dan memakai akun GEE
echo      Anda. Jangan biarkan laptop sleep selama dipakai rekan.
echo    - Koneksi tanpa enkripsi: pakai hanya di jaringan tepercaya.
echo    - Anda sendiri tetap bisa membuka http://127.0.0.1:%PORT%
echo    - Untuk berhenti berbagi: tutup jendela ini.
echo  ================================================================
echo.
set "BHUMI_HOST=0.0.0.0"
start "" /min cmd /c "timeout /t 4 >nul & start http://127.0.0.1:%PORT%"
call jalankan.bat server.py
pause
exit /b

:browser
start "" http://127.0.0.1:%PORT%
exit /b
