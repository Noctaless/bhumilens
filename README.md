# derivatif-2026
Kegiatan ILASPP Mas Zidane dan Mba Haifa

## BhumiLens

Dashboard lokal untuk klasifikasi tutupan lahan 4 kelas (Sentinel-2 + Random Forest) dan proyeksi
lahan terbangun, beserta validasi lapangan. Dikembangkan untuk Kementerian ATR/BPN (pilot Sarbagita, Bali).

| Folder | Isi |
|---|---|
| `Dashboard/` | server lokal (`server.py`), tampilan web, engine (unduh GEE, klasifikasi, proyeksi, validasi), video panduan. Lihat `Dashboard/README.md`. |
| `Klasifikasi/` | pipeline klasifikasi (`src/`) dan skrip Google Earth Engine (`gee/`). Dashboard memanggil `Klasifikasi/src` apa adanya lewat adaptor `Dashboard/engine/klasifikasi.py`. |

Struktur `Dashboard/` dan `Klasifikasi/` harus bersebelahan (atau atur variabel lingkungan
`KLASIFIKASI_SRC` ke folder `src`).

### Memasang

1. Pasang **QGIS 4.2.2** (Python 3.12 + GDAL/geopandas bawaannya dipakai). Bila path QGIS berbeda,
   ubah baris `set "QGIS=..."` di `Dashboard/jalankan.bat` dan `Klasifikasi/jalankan.bat`.
2. Pasang pustaka tambahan ke folder `.pylib` masing-masing:
   ```
   "C:\Program Files\QGIS 4.2.2\apps\Python312\python.exe" -m pip install --target Dashboard\.pylib --no-deps -r Dashboard\requirements.txt
   "C:\Program Files\QGIS 4.2.2\apps\Python312\python.exe" -m pip install --target Klasifikasi\.pylib --no-deps -r Klasifikasi\requirements.txt
   ```
3. Salin `Dashboard/pengaturan.contoh.yaml` menjadi `Dashboard/pengaturan.yaml`, lalu isi `gee_project`
   (ID Google Cloud project yang terdaftar di Earth Engine) dan `kata_sandi`.
4. Login Earth Engine sekali: `Dashboard\jalankan.bat -c "import ee; ee.Authenticate(auth_mode='localhost')"`.
5. Jalankan `Dashboard\BhumiLens.bat` (menu), lalu buka http://127.0.0.1:8765.

Data (citra, LBS, poligon digitasi, hasil proyek) tidak disertakan di repo ini.
