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

Pilih salah satu cara menyiapkan Python (dashboard menjalankan semua tahap, termasuk `Klasifikasi/src`,
dengan Python yang sama). `Dashboard\jalankan.bat` otomatis memakai **Cara A** bila folder `Dashboard\.venv` ada,
dan **Cara B** bila tidak ada.

**Cara A: virtual environment (umum, tanpa QGIS).** Disarankan Python 3.12, dari folder `Dashboard`:
```
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-venv.txt
```

**Cara B: Python bawaan QGIS 4.2.2 + folder `.pylib`.** Untuk laptop dengan *Smart App Control* Windows,
yang memblokir DLL rasterio/scikit-learn pada Python biasa. Dari folder `Dashboard`:
```
"C:\Program Files\QGIS 4.2.2\apps\Python312\python.exe" -m pip install --target .pylib --no-deps -r requirements.txt
```
Bila QGIS terpasang di lokasi lain, isi variabel lingkungan `BHUMI_QGIS` dengan folder QGIS tersebut.
(Untuk menjalankan `Klasifikasi/src` sendiri tanpa dashboard: `Klasifikasi\requirements.txt` + `Klasifikasi\jalankan.bat`.)

Setelah Python siap:

1. Salin `Dashboard/pengaturan.contoh.yaml` menjadi `Dashboard/pengaturan.yaml`, lalu isi `gee_project`
   (ID Google Cloud project yang terdaftar di Earth Engine) dan `kata_sandi`.
2. Login Earth Engine sekali: `Dashboard\jalankan.bat -c "import ee; ee.Authenticate(auth_mode='localhost')"`.
   Uji: `Dashboard\jalankan.bat -c "import ee; ee.Initialize(project='ee-namaproject'); print(ee.Number(1).getInfo())"` harus mencetak `1`.
3. Jalankan `Dashboard\BhumiLens.bat` (menu), lalu buka http://127.0.0.1:8765.

### Sumber data: Google Earth Engine atau sumber terbuka

Di langkah 1 dashboard ada pilihan **Sumber data otomatis**:
- **Google Earth Engine** (bawaan, metode yang sudah diuji akurasinya): perlu login dan ID project GEE di `pengaturan.yaml`.
- **Sumber terbuka tanpa akun** (Microsoft Planetary Computer): Sentinel-2 L2A, Copernicus DEM, serta Esri Land Cover
  + ESA WorldCover sebagai pengganti Dynamic World. Tidak perlu akun, tetapi lebih lambat untuk wilayah luas dan
  akurasinya perlu diuji dengan poligon uji. Server tanpa `gee_project` otomatis memakai pilihan ini.

Rincian di `Dashboard/README.md`.

Data (citra, LBS, poligon digitasi, hasil proyek) tidak disertakan di repo ini.
