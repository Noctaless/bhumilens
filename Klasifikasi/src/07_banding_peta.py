"""
=====================================================================================
07_BANDING_PETA.PY — CROSSCHECK PETA KITA vs PETA PEMBANDING
=====================================================================================
Apa yang dilakukan?
    Membandingkan dua PETA (bukan peta vs acuan). Hasilnya = KESEPAKATAN, BUKAN
    akurasi: kedua peta dibuat dari citra yang sama, jadi bisa sama-sama salah di
    tempat yang sama. Gunanya: menemukan DI MANA kedua peta berbeda -> lokasi yang
    paling perlu dicek visual / didigit jadi poligon uji.
      1. Peta pembanding diselaraskan ke grid peta kita (pembanding.py), dibatasi AoI.
      2. Matriks silang (ha), kesepakatan %, beda kuantitas & beda alokasi
         (Pontius & Millones 2011): kuantitas = beda luas total per kelas,
         alokasi = luasnya mirip tetapi letaknya beda.
      3. Kesepakatan per kab/kota.
      4. Bila kedua tahun ada: matriks perubahan 2016 -> 2021 kedua peta berdampingan
         (mis. apakah peta pembanding juga punya lonjakan kelas 4 -> 3).
      5. Raster beda_<tahun>.tif: 0 = sepakat / di luar AoI, selain itu kode
         <kelas kita><kelas pembanding>, mis. 43 = kita kelas 4, pembanding kelas 3.

Output (folder output/opsi_<sumber>/banding_peta/):
    banding_<tahun>.xlsx (+ .csv), beda_<tahun>.tif, perubahan_klasifikasi_vs_pembanding.xlsx
Cara: jalankan.bat src\\07_banding_peta.py
=====================================================================================
"""
from config import *
import numpy as np, pandas as pd, geopandas as gpd, rasterio
from rasterio.features import rasterize
from accuracy import save_report
from pembanding import ada_peta_pembanding, baca_peta_pembanding

LABELS = list(CLASSES)
K = max(LABELS) + 1
NM = {k: CLASSES[k] for k in LABELS}
DIR = CEK / "banding_peta"
DIR.mkdir(exist_ok=True)

TAHUN = [th for th in tahun_list() if ada_peta_pembanding(th) and peta_kelas(th).exists()]
if not TAHUN:
    raise SystemExit(f"Peta pembanding belum ada. Taruh di: {', '.join(str(f) for f in PETA_PEMBANDING.values())}\n"
                     f"(atau ubah config.PETA_PEMBANDING / set PEMBANDING=<folder>)")


def silang(a, b, ha):
    m = np.bincount(a * K + b, minlength=K * K).reshape(K, K)[np.ix_(LABELS, LABELS)] * ha
    return pd.DataFrame(m, index=[f"Kita: {NM[k]}" for k in LABELS], columns=[f"Pembanding: {NM[k]}" for k in LABELS])


peta = {}
for th in TAHUN:
    with rasterio.open(peta_kelas(th)) as ds:
        kita, pembanding = ds.read(1), baca_peta_pembanding(th, ds)
        prof, tr, crs = ds.profile, ds.transform, ds.crs
        ha = abs(tr.a * tr.e) / 1e4
    if BATAS_AOI.exists():
        aoi = gpd.read_file(BATAS_AOI).to_crs(crs)
        kol = "kabkota" if "kabkota" in aoi.columns else aoi.columns[0]
        kab = rasterize(((g, i + 1) for i, g in enumerate(aoi.geometry)), kita.shape, transform=tr, dtype="uint8")
        nama_kab = dict(enumerate(aoi[kol], 1))
    else:
        kab, nama_kab = np.ones(kita.shape, np.uint8), {1: "seluruh citra"}
    ok = (kab > 0) & (kita > 0) & (pembanding > 0)
    print(f"\n=== {th}: dibandingkan {ok.sum() * ha:,.0f} ha | kosong di peta pembanding "
          f"{((kab > 0) & (kita > 0) & (pembanding == 0)).sum() * ha:,.0f} ha ===")
    peta[th] = (kita, pembanding, ok)

    # =========================================================================
    # BAGIAN 1: Matriks silang + kesepakatan + kuantitas/alokasi (Pontius)
    # =========================================================================
    M = silang(kita[ok], pembanding[ok], ha)
    tot = M.values.sum()
    sepakat = np.trace(M.values) / tot
    kuantitas = 0.5 * np.abs(M.values.sum(1) - M.values.sum(0)).sum() / tot
    ring = pd.DataFrame({"nilai": {"luas_dibandingkan_ha": round(tot), "kesepakatan_%": round(100 * sepakat, 2),
                                   "beda_total_%": round(100 * (1 - sepakat), 2),
                                   "beda_kuantitas_%": round(100 * kuantitas, 2),
                                   "beda_alokasi_%": round(100 * (1 - sepakat - kuantitas), 2)}})
    luas = pd.DataFrame({"luas_klasifikasi_ha": M.values.sum(1), "luas_pembanding_ha": M.values.sum(0)},
                        index=[NM[k] for k in LABELS])
    luas["selisih_ha"] = luas.luas_klasifikasi_ha - luas.luas_pembanding_ha
    with np.errstate(divide="ignore", invalid="ignore"):
        luas["sepakat_dari_luas_klasifikasi_%"] = 100 * np.diag(M.values) / M.values.sum(1)
        luas["sepakat_dari_luas_pembanding_%"] = 100 * np.diag(M.values) / M.values.sum(0)
    print(ring.to_string()); print(luas.round(1).to_string())

    # =========================================================================
    # BAGIAN 2: Kesepakatan per kab/kota
    # =========================================================================
    kb = kab[ok]; sp = kita[ok] == pembanding[ok]
    n_kab = np.bincount(kb, minlength=len(nama_kab) + 1)
    n_sp = np.bincount(kb, weights=sp, minlength=len(nama_kab) + 1)
    per_kab = pd.DataFrame({"luas_ha": n_kab[1:] * ha, "kesepakatan_%": 100 * n_sp[1:] / np.maximum(n_kab[1:], 1)},
                           index=[nama_kab[i] for i in range(1, len(nama_kab) + 1)]).round(1)
    print(per_kab.to_string())
    save_report(str(DIR / f"banding_{th}"), {"Ringkasan": ring, "Luas_per_kelas": luas.round(1),
                                              "Matriks_silang_ha": M.round(1), "Per_Kabkota": per_kab})

    # =========================================================================
    # BAGIAN 3: Raster beda (kode <klasifikasi><pembanding>)
    # =========================================================================
    beda = np.where(ok & (kita != pembanding), kita.astype(np.uint8) * 10 + pembanding, 0).astype(np.uint8)
    p = prof | dict(count=1, dtype="uint8", nodata=0, compress="lzw", tiled=True, blockxsize=256, blockysize=256)
    p.pop("photometric", None)
    with rasterio.open(DIR / f"beda_{th}.tif", "w", **p) as o:
        o.write(beda, 1)

# =============================================================================
# BAGIAN 4: Perubahan antartahun kedua peta, berdampingan
# =============================================================================
if len(TAHUN) >= 2:
    t0, t1 = TAHUN[0], TAHUN[-1]
    lembar = {}
    for i, nama in enumerate(["klasifikasi", "pembanding"]):
        a, b = peta[t0][i], peta[t1][i]
        ok = peta[t0][2] & peta[t1][2]                      # area yang sama untuk kedua peta
        m = np.bincount(a[ok] * K + b[ok], minlength=K * K).reshape(K, K)[np.ix_(LABELS, LABELS)] * ha
        df = pd.DataFrame(m, index=[f"{t0}: {NM[k]}" for k in LABELS], columns=[f"{t1}: {NM[k]}" for k in LABELS])
        lembar[f"Perubahan_{nama}"] = df.round(1)
        print(f"\nPerubahan {t0}->{t1} peta {nama} (ha), total berubah {(m.sum() - np.trace(m)):,.0f} ha:")
        print(df.round(0).astype(int).to_string())
    save_report(str(DIR / "perubahan_klasifikasi_vs_pembanding"), lembar)

print(f"\nSelesai -> {DIR}\nCatatan: ini KESEPAKATAN antarpeta, BUKAN akurasi.")
