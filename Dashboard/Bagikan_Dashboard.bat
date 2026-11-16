@echo off
REM ==========================================================================
REM BAGIKAN_DASHBOARD.BAT - membuka BhumiLens untuk rekan di JARINGAN YANG SAMA
REM (Wi-Fi/LAN kantor). Wajib ada kata_sandi di pengaturan.yaml.
REM Saat pertama kali, Windows Firewall akan bertanya: pilih "Private networks"
REM lalu Allow access. Tutup jendela ini untuk menghentikan berbagi.
REM ==========================================================================
cd /d "%~dp0"
set "BHUMI_HOST=0.0.0.0"
call jalankan.bat server.py
pause
