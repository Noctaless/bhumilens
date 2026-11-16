"""
=====================================================================================
04_DESAIN_TITIK_UJI.PY — MEMBUAT TITIK UJI ACAK TERSTRATIFIKASI UNTUK DILABELI
=====================================================================================
Kenapa titik uji dibuat dari peta, bukan dipilih bebas oleh pelabel?
    Akurasi peta hanya sah secara statistik bila lokasi uji dipilih ACAK dengan
    peluang yang diketahui (Olofsson dkk. 2014). Titik pilihan manusia cenderung jatuh
    di lokasi yang "jelas" sehingga akurasinya terlalu tinggi.

Apa yang dilakukan?
    1. Strata = kelas peta tahun terakhir. Bila peta dua tahun tersedia dan
       STRATA_BERUBAH = True, piksel yang kelasnya berbeda antartahun dijadikan strata
       sendiri ("Berubah", kode 9) supaya perubahan ikut teruji.
    2. Jumlah titik total: n = ( Σ W_h · S_h / SE_target )², S_h = √(U_h(1 − U_h)),
       W_h = proporsi luas strata, U_h = dugaan User's Accuracy (config.DUGAAN_UA).
    3. Setiap strata minimal MIN_TITIK_PER_STRATA titik; sisanya dibagi sebanding luas.
    4. Titik diacak di dalam setiap strata (titik tengah piksel).

Output (folder output/titik_uji/):
    titik_uji_untuk_labeling.gpkg -> HANYA id + kolom label kosong (label_2016, label_2021) + catatan
                                     + lintang/bujur. Kelas peta sengaja TIDAK dicantumkan agar
                                     pelabel bekerja "buta" (tidak terpengaruh peta).
    titik_uji_kunci_desain.csv    -> id, strata, koordinat (disimpan analis, JANGAN dibagikan ke pelabel)
    strata_luas.csv               -> luas, bobot, & jumlah titik per strata
Setelah label diisi, simpan sebagai config.TITIK_UJI lalu jalankan 05.
Cara  : python src/04_desain_titik_uji.py
=====================================================================================
"""
from config import *
import numpy as np, pandas as pd, geopandas as gpd
import rasterio
from pathlib import Path

rng = np.random.default_rng(SEED + 1)
DIR = PROSES / "titik_uji"; DIR.mkdir(exist_ok=True)
NAMA_STRATA = CLASSES | {KODE_BERUBAH: "Berubah"}

# =============================================================================
# BAGIAN 1: Membentuk raster strata
# =============================================================================
ada = [th for th in tahun_list() if peta_kelas(th).exists()]
if not ada:
    raise SystemExit("Belum ada peta klasifikasi -> jalankan 03_klasifikasi.py dulu")
ds = rasterio.open(peta_kelas(ada[-1]))
strata = ds.read(1)
if STRATA_BERUBAH and len(ada) >= 2:
    awal = rasterio.open(peta_kelas(ada[0])).read(1)
    berubah = (awal > 0) & (strata > 0) & (awal != strata)
    strata = np.where(berubah, KODE_BERUBAH, strata).astype(np.uint8)
    print(f"strata 'Berubah' = piksel beda kelas antara {ada[0]} dan {ada[-1]}")

if Path(BATAS_AOI).exists():
    # Hanya di dalam wilayah kajian (laut & kabupaten tetangga di kotak citra dibuang).
    from rasterio.features import rasterize
    b = gpd.read_file(BATAS_AOI).to_crs(ds.crs)
    dalam = rasterize(((g, 1) for g in b.geometry), out_shape=strata.shape, transform=ds.transform, fill=0, dtype="uint8")
    strata = np.where(dalam == 1, strata, 0).astype(np.uint8)
    print(f"titik dibatasi ke {BATAS_AOI.name} ({len(b)} wilayah)")

area = luas_piksel_ha_baris(ds)
kode = [k for k in list(CLASSES) + [KODE_BERUBAH] if (strata == k).any()]
info = pd.DataFrame({"strata": kode, "nama": [NAMA_STRATA[k] for k in kode],
                     "N_piksel": [int((strata == k).sum()) for k in kode],
                     "luas_ha": [luas_ha(strata == k, area) for k in kode]}).set_index("strata")
info["W"] = info.luas_ha / info.luas_ha.sum()

# =============================================================================
# BAGIAN 2: Jumlah titik (Olofsson dkk. 2014) & pembagian per strata
# =============================================================================
S = np.sqrt([DUGAAN_UA.get(k, 0.8) * (1 - DUGAAN_UA.get(k, 0.8)) for k in kode])
n_total = int(np.ceil(((info.W.values * S).sum() / TARGET_SE_OA) ** 2))
n_min = np.minimum(MIN_TITIK_PER_STRATA, info.N_piksel.values)
n_total = max(n_total, int(n_min.sum()))
sisa = n_total - n_min.sum()
n_h = n_min + np.floor(sisa * info.W.values).astype(int)          # minimum + porsi sebanding luas
n_h = np.minimum(n_h, info.N_piksel.values)
info["n_titik"] = n_h
print(f"jumlah titik total: {n_h.sum()} (target galat baku OA {TARGET_SE_OA:.1%})")
print(info.round(4).to_string())
info.round(6).to_csv(DIR / "strata_luas.csv", encoding="utf-8-sig")

# =============================================================================
# BAGIAN 3: Mengacak titik di dalam setiap strata
# =============================================================================
rec = []
flat = strata.ravel()
for k, n in zip(kode, n_h):
    idx = rng.choice(np.flatnonzero(flat == k), int(n), replace=False)
    r, c = np.divmod(idx, ds.width)
    x, y = ds.transform * (c + 0.5, r + 0.5)                       # titik tengah piksel
    rec += [dict(strata=int(k), x=float(xi), y=float(yi)) for xi, yi in zip(x, y)]
T = pd.DataFrame(rec).sample(frac=1, random_state=SEED).reset_index(drop=True)   # acak urutan
T.insert(0, "id", np.arange(1, len(T) + 1))
T.to_csv(DIR / "titik_uji_kunci_desain.csv", index=False)

op = gpd.GeoDataFrame(T[["id"]].copy(), geometry=gpd.points_from_xy(T.x, T.y), crs=ds.crs)
for th in tahun_list():
    op[f"label_{th}"] = pd.Series([None] * len(op), dtype="Int64")   # diisi: 1..4, 0 = tidak dapat ditentukan
op["catatan"] = ""
ll = op.to_crs("EPSG:4326")                                        # koordinat derajat untuk dicari di Google Earth
op["lintang"], op["bujur"] = ll.geometry.y.round(6), ll.geometry.x.round(6)
op.to_file(DIR / "titik_uji_untuk_labeling.gpkg", driver="GPKG")
print("tersimpan:", DIR / "titik_uji_untuk_labeling.gpkg")
