"""
=====================================================================================
01_EKSTRAK_SAMPEL.PY — MENGAMBIL NILAI FITUR DI DALAM POLIGON LATIH
=====================================================================================
Apa yang dilakukan?
    Poligon latih hasil digitasi manual memberi tahu "di sini kelasnya X". Script ini
    mengambil nilai fitur citra (reflektan, NDVI, dst.) pada piksel-piksel di dalam
    poligon tersebut, sesuai tahun citra yang dipakai saat digitasi.
      1. Tepi poligon dikikis KIKIS_TEPI_M meter agar tidak mengambil piksel campuran.
      2. Poligon diubah menjadi piksel di grid citra.
      3. Dari setiap poligon diambil maksimum MAKS_PIKSEL_PER_POLIGON piksel acak,
         supaya poligon besar tidak mendominasi model.
      4. Nilai fitur dibaca per potongan baris citra (hemat memori).

Output: output/sampel_latih.csv  (1 baris = 1 piksel: id poligon, kelas, tahun, fitur...)
Cara  : python src/01_ekstrak_sampel.py
=====================================================================================
"""
from config import *
import numpy as np, pandas as pd, geopandas as gpd
import rasterio
from rasterio.features import rasterize
from features import fitur_potongan, buka_tahun, tutup, nama_fitur

rng = np.random.default_rng(SEED)
NAMA = nama_fitur()

# =============================================================================
# BAGIAN 1: Membaca & membersihkan poligon
# =============================================================================
g = gpd.read_file(POLIGON_LATIH)
g = g[g.is_valid & ~g.geometry.is_empty & g[KOLOM_KELAS].isin(list(CLASSES)) & g[KOLOM_TAHUN].isin(list(CITRA))]
g = g.reset_index(drop=True)
g["_pid"] = np.arange(1, len(g) + 1)                     # nomor internal unik (1, 2, 3, ...)

# Pengikisan tepi dilakukan dalam meter (proyeksi UTM yang diperkirakan otomatis).
utm = g.estimate_utm_crs()
gu = g.to_crs(utm)
gu["geometry"], dikikis = kikis_tepi(gu.geometry)
print(f"poligon dipakai: {len(gu)} ({dikikis.sum()} dikikis {KIKIS_TEPI_M} m, {(~dikikis).sum()} terlalu kecil -> dipakai utuh)")

# =============================================================================
# BAGIAN 2: Poligon -> piksel, lalu ambil fitur per tahun
# -----------------------------------------------------------------------------
# rasterize: setiap piksel yang titik tengahnya di dalam poligon diberi nomor _pid.
# Lalu dari setiap poligon diambil maks MAKS_PIKSEL_PER_POLIGON piksel acak.
# =============================================================================
tabel = []
for th, gt in gu.groupby(KOLOM_TAHUN):
    ds = buka_tahun(int(th))
    ref = next(iter(ds.values()))
    gt = gt.to_crs(ref.crs)
    pid_raster = rasterize(((geom, pid) for geom, pid in zip(gt.geometry, gt["_pid"])),
                           out_shape=(ref.height, ref.width), transform=ref.transform,
                           fill=0, dtype="int32", all_touched=False)
    flat = pid_raster.ravel()
    idx = np.flatnonzero(flat)                           # nomor piksel yang masuk poligon
    pid = flat[idx]
    # Acak lalu batasi jumlah piksel per poligon.
    order = rng.permutation(len(idx))
    idx, pid = idx[order], pid[order]
    urut = pd.Series(pid).groupby(pid).cumcount().values  # piksel ke-berapa dari poligonnya
    keep = urut < MAKS_PIKSEL_PER_POLIGON
    idx, pid = idx[keep], pid[keep]
    rows, cols = np.divmod(idx, ref.width)               # nomor piksel -> (baris, kolom)

    # Baca fitur hanya pada potongan baris yang berisi sampel.
    X = np.full((len(idx), len(NAMA)), np.nan, np.float32)
    ok = np.zeros(len(idx), bool)
    for r0 in range(0, ref.height, BARIS_PER_POTONGAN):
        n = min(BARIS_PER_POTONGAN, ref.height - r0)
        sel = np.flatnonzero((rows >= r0) & (rows < r0 + n))
        if len(sel) == 0:
            continue
        F, valid = fitur_potongan(ds, r0, n)
        X[sel] = F[:, rows[sel] - r0, cols[sel]].T
        ok[sel] = valid[rows[sel] - r0, cols[sel]]
    tutup(ds)

    info = gt.set_index("_pid").loc[pid[ok], [KOLOM_ID, KOLOM_KELAS]]
    df = pd.DataFrame(X[ok], columns=NAMA)
    df.insert(0, "baris", rows[ok]); df.insert(1, "kolom", cols[ok])
    df.insert(0, "tahun", int(th))
    df.insert(0, "kelas", info[KOLOM_KELAS].astype(int).values)
    df.insert(0, "id_poligon", info[KOLOM_ID].astype(str).values)
    tabel.append(df)
    print(f"tahun {th}: {ok.sum()} piksel dari {len(np.unique(pid[ok]))} poligon "
          f"({(~ok).sum()} piksel dibuang karena di luar data citra)")

# =============================================================================
# BAGIAN 3: Simpan & rekap
# =============================================================================
S = pd.concat(tabel, ignore_index=True)
S.to_csv(PROSES / "sampel_latih.csv", index=False)
rek = S.groupby(["tahun", "kelas"]).agg(n_poligon=("id_poligon", "nunique"), n_piksel=("id_poligon", "size"))
print(rek.to_string())
rek.to_csv(PROSES / "rekap_sampel_latih.csv", encoding="utf-8-sig")
