"""
=====================================================================================
01B_SAMPEL_OTOMATIS.PY — SAMPEL LATIH OTOMATIS DARI ATURAN SPEKTRAL (opsi "aturan")
=====================================================================================
Apa yang dilakukan?
    Pengganti 01_ekstrak_sampel.py bila tidak memakai poligon digitasi.
      1. Setiap piksel diberi label oleh aturan ketat (aturan_spektral.py); piksel
         yang tidak meyakinkan = 0. Hasil disimpan sebagai raster untuk dicek di QGIS.
      2. (SAMPEL_STABIL) hanya piksel yang lolos aturan kelas SAMA di semua tahun
         yang boleh jadi sampel -> mengurangi label yang salah karena beda kondisi citra.
      3. Sampel diambil tersebar: maks MAKS_PER_BLOK piksel per kelas per blok 1 km,
         lalu maks SAMPEL_PER_KELAS per kelas per tahun.
      4. Fitur di piksel terpilih diambil -> format SAMA dengan 01_ekstrak_sampel.py,
         sehingga 02, 03, 04, 05 dipakai tanpa perubahan. Kolom id_poligon berisi
         nomor blok (validasi silang di 02 dikelompokkan per blok).

Output (folder output/opsi_aturan/):
    sampel_otomatis_<tahun>.tif   label aturan (0 = ragu), berwarna, untuk dicek di QGIS
    sampel_latih.csv              piksel terpilih + fitur (masukan 02_latih_rf.py)
    sampel_latih_titik.gpkg       titik sampel terpilih (cek visual / bahan opsi gabungan)
    rekap_sampel_otomatis.csv     jumlah piksel lolos aturan & terpilih per kelas per tahun
Cara: jalankan.bat src\\01b_sampel_otomatis.py   (config: SUMBER_SAMPEL = "aturan")
=====================================================================================
"""
from config import *
import numpy as np, pandas as pd, rasterio
from features import fitur_potongan, buka_tahun, tutup, nama_fitur, ada_dem
from aturan_spektral import label_aturan

if SUMBER_SAMPEL != "aturan":
    raise SystemExit(f"SUMBER_SAMPEL = '{SUMBER_SAMPEL}'. Script ini untuk opsi 'aturan' (lihat config.py).")
rng = np.random.default_rng(SEED)
NAMA = nama_fitur()
TAHUN = tahun_list()
print(f"fitur: {len(NAMA)} | DEM: {'ADA' if ada_dem() else 'tidak ada'}")

# =============================================================================
# BAGIAN 1: Label aturan untuk seluruh citra, per tahun
# =============================================================================
label, rekap = {}, []
for th in TAHUN:
    ds = buka_tahun(th)
    ref = next(iter(ds.values()))
    H, W = ref.height, ref.width
    lab = np.zeros((H, W), np.uint8)
    for r0 in range(0, H, BARIS_PER_POTONGAN):
        n = min(BARIS_PER_POTONGAN, H - r0)
        F, valid = fitur_potongan(ds, r0, n)
        lb = label_aturan(dict(zip(NAMA, F)))
        lb[~valid] = 0
        lab[r0:r0 + n] = lb
        print(f"  {th}: baris {r0 + n}/{H}", end="\r")
    prof = ref.profile | dict(count=1, dtype="uint8", nodata=0, compress="lzw", tiled=True, blockxsize=256, blockysize=256)
    prof.pop("photometric", None)
    with rasterio.open(CEK / f"sampel_otomatis_{th}.tif", "w", **prof) as o:
        o.write(lab, 1); o.write_colormap(1, WARNA)
    label[th] = lab
    area = luas_piksel_ha_baris(ref)
    for k in CLASSES:
        rekap.append({"tahun": th, "kelas": k, "nama": CLASSES[k], "lolos_aturan_ha": round(luas_ha(lab == k, area), 1)})
    print(f"\n{th}: piksel lolos aturan = {np.count_nonzero(lab):,} dari {H * W:,}")
    tutup(ds)

# =============================================================================
# BAGIAN 2: Piksel stabil (kelas sama di semua tahun)
# =============================================================================
if SAMPEL_STABIL and len(TAHUN) > 1:
    sama = np.all([label[th] == label[TAHUN[0]] for th in TAHUN[1:]], axis=0)
    calon = {th: np.where(sama, label[th], 0) for th in TAHUN}
    print(f"piksel stabil lintas tahun: {np.count_nonzero(calon[TAHUN[0]]):,}")
else:
    calon = label

# =============================================================================
# BAGIAN 3: Ambil sampel tersebar + baca fitur
# -----------------------------------------------------------------------------
# blok = nomor kotak BLOK_PX x BLOK_PX piksel. Urutan piksel diacak, lalu
# cumcount() menghitung "piksel ke-berapa dari kelas & blok yang sama"; yang
# melebihi batas dibuang. Lokasi yang sama lintas tahun punya nomor blok sama.
# =============================================================================
tabel = []
for th in TAHUN:
    ds = buka_tahun(th)
    ref = next(iter(ds.values()))
    H, W = ref.height, ref.width
    flat = calon[th].ravel()
    idx = np.flatnonzero(flat)
    idx = idx[rng.permutation(len(idx))]
    kls = flat[idx]
    rows, cols = np.divmod(idx, W)
    blok = (rows // BLOK_PX) * (W // BLOK_PX + 1) + cols // BLOK_PX
    urut_blok = pd.DataFrame({"k": kls, "b": blok}).groupby(["k", "b"]).cumcount().values
    keep = urut_blok < MAKS_PER_BLOK
    idx, kls, rows, cols, blok = idx[keep], kls[keep], rows[keep], cols[keep], blok[keep]
    keep = pd.Series(kls).groupby(kls).cumcount().values < SAMPEL_PER_KELAS
    kls, rows, cols, blok = kls[keep], rows[keep], cols[keep], blok[keep]

    X = np.full((len(kls), len(NAMA)), np.nan, np.float32)
    ok = np.zeros(len(kls), bool)
    for r0 in range(0, H, BARIS_PER_POTONGAN):
        n = min(BARIS_PER_POTONGAN, H - r0)
        sel = np.flatnonzero((rows >= r0) & (rows < r0 + n))
        if len(sel) == 0:
            continue
        F, valid = fitur_potongan(ds, r0, n)
        X[sel] = F[:, rows[sel] - r0, cols[sel]].T
        ok[sel] = valid[rows[sel] - r0, cols[sel]]
    xs, ys = rasterio.transform.xy(ref.transform, rows[ok], cols[ok])
    crs = ref.crs
    tutup(ds)

    df = pd.DataFrame(X[ok], columns=NAMA)
    df.insert(0, "baris", rows[ok]); df.insert(1, "kolom", cols[ok])
    df.insert(0, "tahun", th)
    df.insert(0, "kelas", kls[ok].astype(int))
    df.insert(0, "id_poligon", [f"blok{b}" for b in blok[ok]])
    df["_x"], df["_y"] = xs, ys
    tabel.append(df)
    for k in CLASSES:
        r = next(x for x in rekap if x["tahun"] == th and x["kelas"] == k)
        r["n_sampel"] = int((df.kelas == k).sum())
        r["n_blok"] = int(df.loc[df.kelas == k, "id_poligon"].nunique())

# =============================================================================
# BAGIAN 4: Simpan
# =============================================================================
S = pd.concat(tabel, ignore_index=True)
import geopandas as gpd
gpd.GeoDataFrame(S[["id_poligon", "kelas", "tahun"]].assign(nama_kelas=S.kelas.map(CLASSES)),
                 geometry=gpd.points_from_xy(S._x, S._y), crs=crs).to_file(CEK / "sampel_latih_titik.gpkg", driver="GPKG")
S.drop(columns=["_x", "_y"]).to_csv(PROSES / "sampel_latih.csv", index=False)
R = pd.DataFrame(rekap)
R.to_csv(PROSES / "rekap_sampel_otomatis.csv", index=False, encoding="utf-8-sig")
print(R.to_string(index=False))
kurang = R[R.n_sampel < 300]
if len(kurang):
    print("[PERINGATAN] kelas dengan sampel < 300 piksel (aturan terlalu ketat / kelas sulit):")
    print(kurang[["tahun", "nama", "n_sampel", "n_blok"]].to_string(index=False))
