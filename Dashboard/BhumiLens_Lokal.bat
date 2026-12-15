@echo off
REM ==========================================================================
REM BHUMILENS_LOKAL.BAT - BhumiLens tanpa internet (tanya-jawab di jendela ini)
REM   Klik dua kali berkas ini. Program menanyakan lokasi berkas citra, batas
REM   wilayah, dan data pendukung, lalu menjalankan seluruh tahapan berurutan.
REM ==========================================================================
title BhumiLens Lokal
chcp 65001 >nul
call "%~dp0jalankan.bat" "%~dp0bhumilens_lokal.py"
echo.
pause
