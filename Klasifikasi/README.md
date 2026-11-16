# Klasifikasi Tutupan Lahan 4 Kelas — Random Forest

Pipeline klasifikasi versi baru (pengganti tahap klasifikasi `sarbagita_lulc`). Fokus saat ini: **klasifikasi saja**. Proyeksi (Markov + logistik) menyusul.

**Keputusan rapat 2026-10-07:** interval 5 tahun, citra **2016 → 2021** (2026 menyusul), dan **4 kelas** dengan sawah digabung ke lahan terbuka.

| Kode | Kelas | Keterangan |
|---|---|---|
| 1 | Badan Air | sungai, danau, waduk, tambak/empang |
| 2 | Lahan Terbangun | bangunan, jalan, perkerasan |
| 3 | Vegetasi Tertutup | hutan, mangrove, perkebunan monokultur bertajuk rapat |
| 4 | Sawah & Vegetasi/Lahan Terbuka | sawah **semua fase** (genang, vegetatif, panen, bera), tegalan/ladang, semak, rumput, tanah terbuka, pasir, pekarangan & kebun campur di sekitar permukiman |

Statistik sawah diperoleh lewat overlay kelas 4 dengan LBS/LSD (kelas sawah tidak terpisah di peta).

## Urutan menjalankan

Semua perintah dijalankan dari folder ini lewat `jalankan.bat` (lihat catatan lingkungan di bawah).

```
jalankan.bat src\00_cek_data.py           # cek data (aman dijalankan kapan saja)
jalankan.bat src\01_ekstrak_sampel.py     # opsi "poligon": fitur di dalam poligon latih
jalankan.bat src\01b_sampel_otomatis.py   # ATAU opsi "aturan": sampel otomatis dari aturan spektral
jalankan.bat src\01c_sampel_konsensus.py  # ATAU opsi "konsensus": sampel otomatis dari Dynamic World + LBS
jalankan.bat src\02_latih_rf.py           # latih RF + validasi silang per poligon/blok
jalankan.bat src\03_klasifikasi.py        # peta klasifikasi + confidence + luas, semua tahun
jalankan.bat src\04_desain_titik_uji.py   # titik uji acak terstratifikasi untuk dilabeli
#   -> pelabel mengisi label titik di QGIS, simpan sebagai data/sampel/titik_uji_terlabel.gpkg
jalankan.bat src\05_uji_akurasi.py        # akurasi & luas terkoreksi
jalankan.bat src\06_uji_poligon.py        # ATAU akurasi indikatif dari poligon uji digitasi (+ McNemar vs peta pembanding)
jalankan.bat src\07_banding_peta.py       # crosscheck peta kita vs peta pembanding (mis. hasil plugin QGIS) (kesepakatan, bukan akurasi)
```

Semua pengaturan ada di `src/config.py`. Opsi sampel dipilih lewat `SUMBER_SAMPEL` (`"aturan"` default, `"konsensus"`, atau `"poligon"`; mis. `set SUMBER_SAMPEL=konsensus`); hasil tiap opsi terpisah di `output/opsi_<sumber>/`.

## Isi folder output (`output/opsi_<sumber>/`, lihat juga `BACA_SAYA.txt` di dalamnya)
| Subfolder | Isi |
|---|---|
| `1_hasil/` | **Produk akhir untuk diserahkan**: `klasifikasi_<tahun>.tif` (dipotong ke batas AoI bila `POTONG_AOI`), `luas_tutupan_lahan.xlsx` (luas per tahun, per kab/kota, matriks perubahan), `akurasi_poligon_<tahun>.xlsx`, `akurasi_titik_uji_<tahun>.xlsx` |
| `2_cek/` | Bahan cek di QGIS: `confidence_<tahun>.tif`, `uji_poligon/poligon_dinilai_<tahun>.gpkg`, sampel latih (tif/gpkg), `lbs_pembagian.gpkg`, `banding_peta/` |
| `3_proses/` | File kerja: `sampel_latih.csv`, `model_rf.joblib`, validasi silang, kurva OOB, `qc/`, `titik_uji/` (desain + file labeling) |

## Kontrak data

### 1. Citra → `data/citra/2016-2021/`
- `citra_<tahun>_kemarau.tif` dan `citra_<tahun>_hujan.tif` (2016, 2021), dibuat dengan **`gee/01_ekspor_citra_s2.js`**: S2 L1C harmonized, Cloud Score+ ≥0,60, median kemarau (1 Mei–31 Okt) dan hujan (1 Nov tahun sebelumnya–30 Apr), lubang diisi median 12 bulan, UTM 50S (EPSG:32750) 10 m grid tetap, uint16 ×10000, nodata 0. Juga `qc_obs_<tahun>_<musim>.tif` (jumlah pengamatan bersih).
- **Semua tahun harus: sensor & tingkat proses sama, urutan band sama, grid sama persis.** Grid berbeda = perubahan palsu.
- Catatan: komposit **hujan 2016** lemah (baru S2A; ±2.300 ha tanpa pengamatan) → cek `qc_obs_2016_hujan.tif`.
- `data/citra/dem_lereng.tif` (opsional, dari **`gee/02_ekspor_dem_lereng.js`**): elevasi (m) + lereng (derajat ×10). Bila ada, otomatis jadi fitur dan syarat aturan.

- `data/referensi/dynamic_world/dw_<tahun>.tif` (dari **`gee/03_ekspor_dynamic_world.js`**): rangkuman Dynamic World setahun (Nov th−1 – Okt th) di grid yang sama: peluang 9 kelas, modus, 4 kelas versi kita, konsistensi, n_obs. Untuk opsi sampel "konsensus" (belum dibuat), **bukan** data uji.

### 2. Poligon latih (opsi "poligon") → `data/sampel/poligon_latih.gpkg`

| Kolom | Isi |
|---|---|
| `id` | nomor unik poligon. **Poligon di lokasi yang sama untuk tahun berbeda boleh (dan sebaiknya) ber-id sama** supaya validasi silang tidak bocor antartahun |
| `kelas` | 1–4 |
| `tahun` | tahun citra acuan saat digitasi (2016 atau 2021) |

Pedoman: ±60–100 poligon per kelas per tahun, kecil & homogen (±0,1–2 ha), jauh dari batas kelas, tersebar di semua kab/kota dan ketinggian. Kelas **4** wajib mencakup semua ragamnya: sawah di semua fase (genang, hijau, panen, bera), tegalan, semak, rumput, tanah terbuka, dan pekarangan/kebun campur. Sawah hijau dan vegetasi tertutup mudah tertukar, jadi keduanya perlu banyak contoh. Tepi poligon otomatis dikikis 10 m.

### 3. Titik uji → `data/sampel/titik_uji_terlabel.gpkg`
- **Jangan dibuat bebas.** Jalankan `04_desain_titik_uji.py` setelah peta jadi; berikan `output/opsi_<sumber>/3_proses/titik_uji/titik_uji_untuk_labeling.gpkg` ke pelabel.
- Isi `label_2016`, `label_2021` (1–4; **0 = tidak dapat ditentukan**) dari citra resolusi tinggi tahun yang sesuai (Google Earth Pro historis / Esri Wayback). File sengaja **tidak memuat kelas peta** (labeling buta).
- File `titik_uji_kunci_desain.csv` & `strata_luas.csv` **jangan dihapus** (dibutuhkan untuk bobot).
- **Titik uji tidak boleh dipakai sebagai data latih.**

### 4. Poligon uji & peta pembanding (06, 07)
- **Poligon uji** → `data/sampel/poligon_digitasi.gpkg` (dibuat dari shapefile ROI dengan `tools/siapkan_poligon_digitasi.py`) (atau `set POLIGON_UJI=<file>`): poligon yang didigit **manual** dari citra resolusi tinggi. Kolom `id`, `kelas` (1–4), `tahun`, dan opsional `peran` (`latih` = dipakai melatih model pembanding, `uji` = disisihkan).
  - Peta pembanding hanya sah dinilai pada poligon `uji`. Peta kita (opsi aturan) sah dinilai pada semua poligon.
  - Akurasi dihitung **per poligon** (mayoritas & proporsi piksel, CI95 bootstrap), per kab/kota, dan McNemar kita vs pembanding. Hasilnya **indikatif** (bukan sampel acak, tanpa luas terkoreksi).
  - `poligon_dinilai_<tahun>.gpkg` bisa dibuka di QGIS untuk melihat poligon yang salah.
- **Peta pembanding (mis. hasil plugin QGIS)** → `data/pembanding/peta_pembanding_<tahun>.tif` (atau ubah `config.PETA_PEMBANDING`). Grid/extent boleh beda (diselaraskan otomatis). **Kode kelasnya wajib dicocokkan** lewat `config.KELAS_PEMBANDING`.
  - Contoh: trial `Class_RF` kelihatannya 1 Air, 2 Sawah/terbuka, 3 Terbangun, 4 Vegetasi → `{1: 1, 2: 4, 3: 2, 4: 3}`, tapi **konfirmasi ke pembuat peta**.
  - 07 menghasilkan kesepakatan %, beda kuantitas/alokasi, per kab, perubahan 2016→2021 kedua peta berdampingan, dan raster `beda_<tahun>.tif` (kode `<kita><pembanding>`, mis. 43).

## Opsi "konsensus" — sampel otomatis dari Dynamic World + LBS
- Jalankan: `set SUMBER_SAMPEL=konsensus` lalu `01c_sampel_konsensus.py` → `02` → `03` → `06`. Semua hasil di `output/opsi_konsensus/`.
- Dynamic World (`dw_<tahun>.tif`) dan LBS hanya **menunjuk piksel contoh**. Masukan model tetap nilai citra + DEM (sama dengan opsi lain).
- Sampel diambil **per tahun** (tidak harus stabil antartahun). Kelas 4 = separuh dari dalam LBS, separuh dari luar LBS menurut DW; air = separuh di dalam AoI, separuh di luar.
- LBS dibagi acak 50:50 (`output/opsi_konsensus/2_cek/lbs_pembagian.gpkg`): bagian `uji` tidak dipakai sebagai sampel → uji kesesuaian LBS tetap independen.
- Ambang juri di `config.KONSENSUS`. Jangan disetel berulang-ulang demi angka di poligon uji (poligon uji jadi "bocor").

## Opsi "aturan" — sampel otomatis dari aturan spektral
- Aturan & ambang: `src/aturan_spektral.py` (`AMBANG`). Kelas 4 = gabungan aturan sawah (rentang NDVI antarmusim + jejak genangan), semak/tegalan, dan tanah/pasir. Piksel yang lolos >1 aturan dibuang (ragu).
- Sampel tersebar: blok 1 km, maks 25 px/kelas/blok, 4.000 px/kelas/tahun, hanya piksel stabil 2016 = 2021 (`SAMPEL_STABIL`).
- Akurasi validasi silang di 02 = konsistensi terhadap aturan (sirkular), **bukan** akurasi peta. Akurasi peta = titik uji (04 → 05).
- Ambang disetel pada citra 2023 → **cek ulang di 2016/2021** dengan `tools/cek_indeks_landmark.py [tahun]`. Hasil aturan dicek di QGIS: `output/opsi_aturan/2_cek/sampel_otomatis_<tahun>.tif`.

## Digitasi poligon latih di QGIS
- Project `Digitasi_Poligon_Latih.qgz` + template `data/sampel/poligon_latih.gpkg` dibuat oleh `tools/buat_project_qgis.py` (PyQGIS; tidak menimpa gpkg yang sudah ada). Isi: layer poligon latih (form: `id` otomatis, `kelas` dropdown 1–4, `tahun` dropdown dengan default dari variabel project `@tahun_digit` = 2021), citra 2016 & 2021 (kemarau/hujan × warna asli, NIR-R-G, SWIR-NIR-R, stretch sama antartahun), LBS Sarbagita (acuan mencari sawah untuk kelas 4, **bukan** label otomatis), basemap Esri/Google.
- Menjalankan PyQGIS headless: `PYTHONPATH=<QGIS>\apps\qgis\python`, `PATH` + `<QGIS>\apps\qgis\bin;<QGIS>\apps\Qt6\bin`, `QT_QPA_PLATFORM=offscreen`.

## Catatan lingkungan (laptop ini)
Windows Smart App Control memblokir DLL rasterio/scikit-learn pada Python biasa. Solusinya: **Python bawaan QGIS 4.2.2** + library tambahan di `.pylib/` (rasterio, scikit-learn, joblib, threadpoolctl, cloudpickle, affine, attrs, click, cligj, certifi), dijalankan lewat `jalankan.bat`.
Memasang ulang `.pylib`: `jalankan.bat -m pip install --target .pylib --no-deps scikit-learn joblib threadpoolctl cloudpickle rasterio affine attrs click cligj click-plugins certifi`.
