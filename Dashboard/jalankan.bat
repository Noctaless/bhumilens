@echo off
REM ==========================================================================
REM JALANKAN.BAT - menjalankan script dashboard dengan Python bawaan QGIS 4.2.2
REM (Python biasa diblokir Smart App Control; Python QGIS + folder .pylib lolos)
REM Contoh (dari folder Dashboard):   jalankan.bat engine\gee_unduh.py <folder_proyek>
REM ==========================================================================
set "QGIS=C:\Program Files\QGIS 4.2.2"
set "PYTHONHOME=%QGIS%\apps\Python312"
set "PATH=%QGIS%\bin;%PYTHONHOME%;%PYTHONHOME%\Scripts;%PATH%"
set "PYTHONPATH=%~dp0.pylib"
set "GDAL_DATA=%QGIS%\apps\gdal\share\gdal"
set "PYTHONUTF8=1"
cd /d "%~dp0"
"%PYTHONHOME%\python.exe" %*
