"""
=====================================================================================
CONFIG.PY — PENGATURAN BERSAMA (dibaca oleh semua script lain)
=====================================================================================
Satu-satunya file yang perlu diubah saat data baru datang:
    1. Lokasi citra per tahun (CITRA) dan urutan band-nya (BAND, SKALA, OFFSET).
    2. Lokasi poligon latih (POLIGON_LATIH) dan titik uji (TITIK_UJI).
    3. Pengaturan Random Forest, sampel, dan desain titik uji (bila perlu).

Urutan menjalankan (dari folder Klasifikasi):
    python src/00_cek_data.py           -> cek kelengkapan & konsistensi data
    python src/01_ekstrak_sampel.py     -> ambil nilai fitur di dalam poligon latih  (opsi "poligon")
    python src/01b_sampel_otomatis.py   -> ATAU sampel otomatis dari aturan spektral (opsi "aturan")
    python src/02_latih_rf.py           -> latih Random Forest + validasi silang per poligon
    python src/03_klasifikasi.py        -> petakan citra semua tahun + peta confidence + luas
    python src/04_desain_titik_uji.py   -> buat titik uji acak terstratifikasi untuk pelabel
    python src/05_uji_akurasi.py        -> hitung akurasi dari titik uji yang sudah dilabeli
    python src/06_uji_poligon.py        -> ATAU akurasi indikatif dari poligon uji digitasi (+ McNemar vs peta pembanding)
    python src/07_banding_peta.py       -> crosscheck peta kita vs peta pembanding (mis. hasil plugin QGIS) (kesepakatan, BUKAN akurasi)

Kontrak data (format yang diharapkan) dijelaskan di README.md.
=====================================================================================
"""
import os

# =============================================================================
# BAGIAN 1: Perbaikan lingkungan PROJ (khusus Windows)
# -----------------------------------------------------------------------------
# Memaksa rasterio memakai database proyeksi miliknya sendiri, supaya tidak bentrok
# dengan software lain (mis. PostGIS/QGIS) yang membawa versi PROJ berbeda.
# =============================================================================
try:
    import importlib.util as _u
    _d = os.path.join(os.path.dirname(_u.find_spec("rasterio").origin), "proj_data")
    if os.path.isdir(_d):
        os.environ["PROJ_DATA"] = os.environ["PROJ_LIB"] = _d
except Exception:
    pass

import numpy as np
from pathlib import Path

# =============================================================================
# BAGIAN 2: Lokasi folder & file
# =============================================================================
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"

# Sumber sampel latih (dua opsi klasifikasi; hasil masing-masing di folder terpisah):
#   "poligon" : poligon digitasi manual (data/sampel/poligon_latih.gpkg) -> 01_ekstrak_sampel.py
#   "aturan"  : sampel otomatis dari aturan spektral (aturan_spektral.py)  -> 01b_sampel_otomatis.py
#   "konsensus": sampel otomatis dari kesepakatan Dynamic World + LBS        -> 01c_sampel_konsensus.py
#   "gabungan" : konsensus + poligon digitasi berperan "latih"               -> 01c_sampel_konsensus.py
# Bisa juga diganti sementara lewat variabel lingkungan, mis.  set SUMBER_SAMPEL=poligon
SUMBER_SAMPEL = os.environ.get("SUMBER_SAMPEL", "aturan")
OUT = ROOT / "output" / f"opsi_{SUMBER_SAMPEL}"
# Isi OUT dibagi tiga (lihat BACA_SAYA.txt yang ditulis 03_klasifikasi.py):
#   1_hasil  : produk akhir (peta, luas, akurasi) -> yang diserahkan
#   2_cek    : bahan pengecekan visual di QGIS (confidence, poligon dinilai, sampel)
#   3_proses : file kerja antar-script (sampel mentah, model, validasi silang, QC)
HASIL, CEK, PROSES = OUT / "1_hasil", OUT / "2_cek", OUT / "3_proses"
for _d in (HASIL, CEK, PROSES):
    _d.mkdir(parents=True, exist_ok=True)


def peta_kelas(th):
    """Lokasi peta klasifikasi tahun th (dibuat 03, dibaca 04-07)."""
    return HASIL / f"klasifikasi_{th}.tif"

# Citra per tahun (interval 5 tahun: 2016 -> 2021; keputusan rapat 2026-10-07).
# Satu tahun boleh berisi SATU atau LEBIH komposit musim, mis. {"kemarau": ..., "hujan": ...}
# (sesuai gee/01_ekspor_citra_s2.js): kemarau = Mei-Okt tahun itu, hujan = Nov tahun
# sebelumnya - Apr tahun itu. Bila hanya punya komposit kemarau, hapus baris "hujan" (semua tahun).
# Syarat: nama musim, urutan band, ukuran grid, dan proyeksi SAMA untuk semua tahun.
# Catatan: hujan 2016 (Nov 2015-Apr 2016, baru S2A) lemah, ±2.300 ha tanpa pengamatan -> cek qc_obs.
# 2026 (ekspor 2026-10-13): kemarau baru s.d. ±12 Okt 2026 -> peta UJI COBA; ekspor ulang awal Nov.
# 2026 hanya dipetakan dengan model 2016+2021 (03); dw_2026.tif (data/citra/2026/) dibutuhkan bila
# 01b/01c dijalankan ulang (sampel 2026); tanpa file itu keluarkan dulu 2026 dari daftar ini.
CITRA = {
    2016: {"kemarau": DATA / "citra" / "2016-2021" / "citra_2016_kemarau.tif",
           "hujan": DATA / "citra" / "2016-2021" / "citra_2016_hujan.tif"},
    2021: {"kemarau": DATA / "citra" / "2016-2021" / "citra_2021_kemarau.tif",
           "hujan": DATA / "citra" / "2016-2021" / "citra_2021_hujan.tif"},
    2026: {"kemarau": DATA / "citra" / "2026" / "citra_2026_kemarau.tif",
           "hujan": DATA / "citra" / "2026" / "citra_2026_hujan.tif"},
}

# Fitur tambahan (opsional; otomatis dipakai bila file-nya ada): elevasi + lereng.
DEM = DATA / "citra" / "dem_lereng.tif"   # band 1 elevasi (m), band 2 lereng x10 (derajat)
NODATA_DEM = -32768

# Urutan band di dalam file citra (sama untuk semua tahun & musim).
# Nama yang dikenali untuk menghitung indeks: blue, green, red, nir, swir1, swir2.
# Bila citra hanya RGB, cukup ["red", "green", "blue"] sesuai urutan di file.
BAND = ["blue", "green", "red", "nir", "swir1", "swir2"]

# Konversi nilai piksel -> reflektan (0..1): reflektan = nilai x SKALA + OFFSET.
#   Sentinel-2 dari GEE (L1C/L2A)    : SKALA = 0.0001,    OFFSET = 0
#   Landsat 8/9 Collection 2 L2 (SR) : SKALA = 0.0000275, OFFSET = -0.2
#   Citra 8-bit (0..255)             : SKALA = 1/255,     OFFSET = 0
SKALA = 0.0001
OFFSET = 0.0
NODATA_CITRA = 0          # nilai piksel kosong di file citra (semua band bernilai ini = di luar area)

# =============================================================================
# BAGIAN 3: Daftar kelas tutupan lahan (4 kelas; sawah digabung, keputusan rapat 2026-10-07)
# -----------------------------------------------------------------------------
#   1 Badan Air          : sungai, danau, waduk, tambak/empang
#   2 Lahan Terbangun    : bangunan, jalan, perkerasan
#   3 Vegetasi Tertutup  : hutan, mangrove, perkebunan monokultur bertajuk rapat (bukan pekarangan)
#   4 Sawah & Vegetasi/Lahan Terbuka : sawah SEMUA fase (genang, vegetatif, panen, bera),
#                          tegalan/ladang, semak, rumput, tanah terbuka, pasir,
#                          PEKARANGAN & KEBUN CAMPUR di sekitar permukiman
# Statistik sawah diperoleh dari overlay dengan LBS/LSD (kelas sawah tidak terpisah).
# =============================================================================
CLASSES = {1: "Badan Air", 2: "Lahan Terbangun", 3: "Vegetasi Tertutup", 4: "Sawah & Vegetasi/Lahan Terbuka"}
NODATA = 0
WARNA = {0: (0, 0, 0, 0), 1: (30, 110, 230, 255), 2: (220, 40, 40, 255), 3: (20, 100, 40, 255),
         4: (230, 200, 90, 255)}                                   # (R, G, B, transparansi) legenda

# =============================================================================
# BAGIAN 4: Sampel latih (poligon digitasi manual)
# -----------------------------------------------------------------------------
# File GeoPackage/Shapefile dengan kolom:
#   id    : nomor poligon (poligon yang sama di tahun berbeda boleh ber-id sama)
#   kelas : kode kelas 1..4
#   tahun : tahun citra yang dipakai saat digitasi (2016, 2021, ...)
# =============================================================================
POLIGON_LATIH = DATA / "sampel" / "poligon_latih.gpkg"
KOLOM_ID, KOLOM_KELAS, KOLOM_TAHUN = "id", "kelas", "tahun"
KIKIS_TEPI_M = 10                # tepi poligon dikikis 10 m agar tidak mengambil piksel campuran
MIN_PX_SETELAH_KIKIS = 9         # bila sisa < 9 piksel (3x3), poligon dipakai UTUH (tidak dikikis);
                                 # poligon digitasi berupa kotak tetap ±26-35 m, habis bila dikikis 10 m
MAKS_PIKSEL_PER_POLIGON = 200    # poligon besar tidak boleh mendominasi data latih
SEED = 42                        # angka pengacak tetap -> hasil selalu sama setiap dijalankan


def kikis_tepi(geom):
    """GeoSeries (CRS meter) -> (geometri dikikis KIKIS_TEPI_M, atau utuh bila terlalu kecil; mask dikikis)."""
    k = geom.buffer(-KIKIS_TEPI_M)
    ok = ~k.is_empty & (k.area >= MIN_PX_SETELAH_KIKIS * 100)
    return k.where(ok, geom), ok

# =============================================================================
# BAGIAN 4b: Sampel otomatis dari aturan spektral (opsi "aturan")
# -----------------------------------------------------------------------------
# Aturan sengaja KETAT: hanya piksel yang sangat meyakinkan yang diberi label.
# Ambang aturan ada di aturan_spektral.py (AMBANG). Pengambilan sampel dibuat
# tersebar: citra dibagi blok BLOK_PX x BLOK_PX piksel, dari tiap blok diambil
# maks MAKS_PER_BLOK piksel per kelas, lalu total dibatasi SAMPEL_PER_KELAS per
# kelas per tahun. Nomor blok dipakai sebagai "id_poligon" sehingga validasi
# silang di 02 dikelompokkan per blok (mengurangi efek piksel berdempetan).
# =============================================================================
BLOK_PX = 100                    # 100 piksel x 10 m = blok 1 km
MAKS_PER_BLOK = 25
SAMPEL_PER_KELAS = 4000
SAMPEL_STABIL = True             # True = sampel hanya dari piksel yang lolos aturan kelas SAMA di semua tahun

# =============================================================================
# BAGIAN 4c: Sampel otomatis dari konsensus Dynamic World + LBS (opsi "konsensus")
# -----------------------------------------------------------------------------
# DW  : rangkuman Dynamic World per tahun (gee/03_ekspor_dynamic_world.js), grid sama dgn citra.
# LBS : Lahan Baku Sawah (EPSG:32750). Dibagi acak 50:50 per poligon: separuh boleh jadi
#       sampel kelas 4, separuh lagi TIDAK disentuh (uji kesesuaian LBS tetap independen).
# Sampel diambil PER TAHUN dari kondisi tahun itu sendiri (tidak harus stabil antartahun).
# Kelas 4 diambil dari dua sumber berimbang: (a) di dalam LBS, (b) di luar LBS menurut DW.
# Badan Air diambil berimbang di dalam & di luar AoI (supaya tidak didominasi laut).
# =============================================================================
DW = {th: next(iter(CITRA[th].values())).parent / f"dw_{th}.tif" for th in CITRA}   # satu folder dengan citra tahun itu
LBS = ROOT.parent / "LBS - Prov. Bali" / "LBS_Bali_UTM50S.gpkg"
LBS_LAYER = "LBS_Bali_64474HA"
LBS_PORSI_SAMPEL = 0.5
# Opsi "gabungan": porsi sampel dari poligon latih per kelas per tahun (ditetapkan SEBELUM melihat
# hasil uji, 2026-10-08; jangan disetel demi angka di poligon uji).
GABUNGAN_PORSI_POLIGON = 0.5
KONSENSUS = {
    "nobs_min": 3,                                            # min. jumlah citra DW per piksel
    "air_p": 60, "air_kons": 70, "air_mndwi_min": 0.0,
    "bgn_p": 70, "bgn_kons": 80, "bgn_ndvi_maks": 0.35,       # DW cenderung melebihkan terbangun -> ketat
    "veg_p": 60, "veg_kons": 70, "veg_ndvi_min": 0.55,
    "k4_p": 60, "k4_kons": 60,                                 # kelas 4 di luar LBS
}

# =============================================================================
# BAGIAN 5: Random Forest
# -----------------------------------------------------------------------------
# N_POHON = "auto" -> jumlah pohon dipilih dari kurva galat OOB (lihat 02_latih_rf.py);
# atau isi angka (mis. 300) untuk menetapkan sendiri.
# =============================================================================
N_POHON = "auto"
KANDIDAT_POHON = [50, 100, 150, 200, 300, 400, 500]
RF_PARAM = dict(min_samples_leaf=2, max_features="sqrt", class_weight="balanced_subsample",
                n_jobs=-1, random_state=0)
N_FOLD = 5                       # validasi silang 5 lipatan, dikelompokkan per poligon
FILTER_MAYORITAS = 3             # 3 = filter mayoritas 3x3 setelah klasifikasi; 0 = tidak dipakai
BARIS_PER_POTONGAN = 512         # citra diproses per 512 baris agar memori cukup


# =============================================================================
# BAGIAN 6: Desain titik uji (Olofsson dkk. 2014)
# -----------------------------------------------------------------------------
# Jumlah titik dihitung dari target galat baku Overall Accuracy dan dugaan
# User's Accuracy tiap strata. Strata = kelas peta; bila peta dua tahun tersedia,
# piksel yang berubah dijadikan strata tersendiri ("Berubah") agar ikut teruji.
# =============================================================================
TARGET_SE_OA = 0.01              # galat baku OA yang diinginkan (0,01 = ±1%)
DUGAAN_UA = {1: 0.90, 2: 0.85, 3: 0.85, 4: 0.85, 9: 0.60}   # 9 = strata "Berubah"
MIN_TITIK_PER_STRATA = 75
STRATA_BERUBAH = True
KODE_BERUBAH = 9
TITIK_UJI = DATA / "sampel" / "titik_uji_terlabel.gpkg"     # hasil labeling (file dari 04 yang sudah diisi)
# Batas wilayah kajian: titik uji & rekap luas hanya di dalam batas ini (laut & kab tetangga
# di dalam kotak citra tidak ikut; titik di laut pasti "benar" dan menggelembungkan akurasi).
# Dibuat dengan tools/buat_batas_aoi.py dari RBI. Bila file tidak ada, seluruh citra dipakai.
# env BATAS_AOI = batas lain (mis. data/batas/batas_sarbagita_big2026.gpkg = batas BIG Juni 2026, untuk kalibrasi ulang).
# 2026-11-19: bawaan = batas BIG 2026 (resmi pasca-kalibrasi); RBI lama = env BATAS_AOI=data/batas/batas_sarbagita.gpkg
BATAS_AOI = Path(os.environ.get("BATAS_AOI", DATA / "batas" / "batas_sarbagita_big2026.gpkg"))
POTONG_AOI = True                # True = peta & confidence di 1_hasil dipotong ke BATAS_AOI (luar = NoData)


# =============================================================================
# BAGIAN 7: Luas piksel (hektare)
# -----------------------------------------------------------------------------
# Disarankan citra diekspor dari GEE dalam UTM (Bali: EPSG:32750) sehingga luas
# piksel tetap (mis. 10 m x 10 m = 0,01 ha). Bila citra masih dalam derajat
# (EPSG:4326), luas dihitung per baris memakai elipsoid WGS84.
# =============================================================================
def _meter_per_derajat(lat_deg):
    """(meter per 1 derajat lintang, meter per 1 derajat bujur) pada lintang tsb."""
    p = np.deg2rad(lat_deg)
    m_lat = 111132.954 - 559.822 * np.cos(2 * p) + 1.175 * np.cos(4 * p)
    m_lon = 111412.84 * np.cos(p) - 93.5 * np.cos(3 * p) + 0.118 * np.cos(5 * p)
    return m_lat, m_lon


def luas_piksel_ha_baris(ds):
    """Luas satu piksel (ha) untuk setiap baris raster -> array sepanjang jumlah baris."""
    t = ds.transform
    if ds.crs is not None and ds.crs.is_projected:
        return np.full(ds.height, abs(t.a * t.e) / 1e4)
    lat = t.f + t.e * (np.arange(ds.height) + 0.5)
    m_lat, m_lon = _meter_per_derajat(lat)
    return (abs(t.e) * m_lat) * (abs(t.a) * m_lon) / 1e4


def luas_ha(mask, area_baris):
    """Luas (ha) piksel True pada `mask` (jumlah piksel per baris x luas piksel baris itu)."""
    return float(mask.sum(1) @ area_baris)


# =============================================================================
# BAGIAN 8: Uji pakai poligon & banding dengan peta pembanding (06, 07)
# -----------------------------------------------------------------------------
# POLIGON_UJI: poligon yang didigit MANUAL (interpretasi visual),
#   kolom id, kelas (1..4), tahun, dan opsional "peran" ("latih"/"uji").
#   Poligon berperan "latih" = dipakai melatih model pembanding -> TIDAK sah menguji
#   peta pembanding (sirkular). Untuk peta kita (opsi "aturan") semua poligon sah.
# PETA_PEMBANDING: peta HASIL model pembanding per tahun = peta pembanding, BUKAN acuan.
#   Grid boleh beda (otomatis diselaraskan ke grid peta kita, nearest).
# KELAS_PEMBANDING: tabel ubah kode kelas peta pembanding -> kode kita, mis. {11: 1, 47: 2}.
#   Kosong = kode pembanding sudah 1..4 dengan arti yang sama.
# Lokasi bisa diganti lewat variabel lingkungan POLIGON_UJI dan PEMBANDING (folder).
# =============================================================================
POLIGON_UJI = Path(os.environ.get("POLIGON_UJI", DATA / "sampel" / "poligon_digitasi.gpkg"))
KOLOM_PERAN = "peran"
# Model khusus tahun baru (08_model_tahun_baru.py): titik/lingkaran digitasi tahun itu (kolom kelas 1-4);
# PORSI_UJI_TAHUN_BARU disisihkan acak per kelas sebagai penguji (tidak ikut melatih).
SAMPEL_TAHUN_BARU = {2026: (DATA / "sampel" / "2026" / "Sampel_Polygon_19okt_update1.shp", "Kelas")}
PORSI_UJI_TAHUN_BARU = 0.3
PEMBANDING = Path(os.environ.get("PEMBANDING", ROOT / "output" / "trial" / "Random Forest"))
# Peta pembanding = RF plugin SCP (QGIS), citra kemarau saja, dilatih 70% poligon digitasi
# (data/sampel/Sample_<th>/sample_class_70%/), lalu di-sieve; band 1 = kelas (0..3, -1 = NoData).
# Grid bergeser 5 m dari grid citra -> diselaraskan (nearest).
PETA_PEMBANDING = {2016: PEMBANDING / "citra_2016_kemarau_70%_sieved.tif", 2021: PEMBANDING / "citra_2021_kemarau_70%_sieved.tif"}
KELAS_PEMBANDING = {0: 1, 1: 3, 2: 4, 3: 2}     # SCP: 0 Air, 1 Vegetasi, 2 Kelas 4, 3 Terbangun
UJI_DALAM_AOI = True             # True = hanya poligon di dalam BATAS_AOI yang dinilai (poligon laut
                                 # & kab tetangga tidak ikut; laut pasti "benar" -> akurasi menggelembung)
N_BOOTSTRAP = 1000              # ulangan bootstrap per poligon untuk selang kepercayaan 95%


def tahun_list():
    return sorted(CITRA)

