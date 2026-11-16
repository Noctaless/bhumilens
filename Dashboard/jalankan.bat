@echo off
REM ==========================================================================
REM JALANKAN.BAT - menjalankan script dashboard
REM   Cara A (otomatis bila ada): virtual environment .venv di folder ini
REM           (lihat requirements-venv.txt)
REM   Cara B: Python bawaan QGIS 4.2.2 + folder .pylib
REM           (dipakai di laptop dengan Smart App Control, yang memblokir DLL
REM            rasterio/scikit-learn pada Python biasa)
REM Lokasi QGIS lain: set BHUMI_QGIS=D:\QGIS 4.2.2 sebelum menjalankan.
REM Contoh (dari folder Dashboard):   jalankan.bat engine\gee_unduh.py <folder_proyek>
REM ==========================================================================
set "PYTHONUTF8=1"
cd /d "%~dp0"
if exist "%~dp0.venv\Scripts\python.exe" (
  "%~dp0.venv\Scripts\python.exe" %*
  exit /b %ERRORLEVEL%
)
set "QGIS=C:\Program Files\QGIS 4.2.2"
if defined BHUMI_QGIS set "QGIS=%BHUMI_QGIS%"
if not exist "%QGIS%\apps\Python312\python.exe" (
  echo Python tidak ditemukan. Buat virtual environment ^(lihat requirements-venv.txt^)
  echo atau pasang QGIS 4.2.2 ^(atau set BHUMI_QGIS ke folder QGIS Anda^).
  exit /b 1
)
set "PYTHONHOME=%QGIS%\apps\Python312"
set "PATH=%QGIS%\bin;%PYTHONHOME%;%PYTHONHOME%\Scripts;%PATH%"
set "PYTHONPATH=%~dp0.pylib"
set "GDAL_DATA=%QGIS%\apps\gdal\share\gdal"
"%PYTHONHOME%\python.exe" %*
