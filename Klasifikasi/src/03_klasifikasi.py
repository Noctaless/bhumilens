"""
=====================================================================================
03_KLASIFIKASI.PY — MEMETAKAN SELURUH CITRA SEMUA TAHUN DENGAN MODEL RANDOM FOREST
=====================================================================================
Apa yang dilakukan?
    Untuk setiap tahun di config.CITRA:
      1. Fitur dihitung per potongan baris, lalu model memberi PELUANG tiap kelas
         untuk setiap piksel (predict_proba = persentase suara 150-500 pohon).
      2. Kelas = kelas dengan peluang tertinggi; CONFIDENCE = peluang tertinggi itu
         (0-100). Confidence rendah = piksel meragukan (campuran / bayangan / awan tipis).
      3. Filter mayoritas 3x3 (opsional): piksel diganti kelas terbanyak di sekitarnya
         untuk menghapus bintik-bintik acak.
      4. Bila POTONG_AOI: piksel di luar BATAS_AOI dijadikan NoData (laut & kab tetangga
         di kotak citra tidak ikut peta/luas).
      5. Rekap luas dari SEMUA peta tahun yang sudah ada: total AoI, per kab/kota, dan
         matriks perubahan tahun pertama -> terakhir.

Output (folder output/opsi_<sumber>/):
    1_hasil/klasifikasi_<tahun>.tif   -> peta kelas 1..4 (0 = NoData), dengan legenda warna
    1_hasil/luas_tutupan_lahan.xlsx   -> luas per tahun, per kab/kota, matriks perubahan
    2_cek/confidence_<tahun>.tif       -> peluang kelas terpilih 0..100 (255 = NoData)
    BACA_SAYA.txt                     -> penjelasan isi folder
Cara  : python src/03_klasifikasi.py           (semua tahun)
        python src/03_klasifikasi.py 2021      (tahun tertentu saja)
=====================================================================================
"""
import sys
from config import *
import numpy as np, pandas as pd, joblib, geopandas as gpd
import rasterio
from rasterio.features import rasterize
from scipy.ndimage import uniform_filter
from features import fitur_potongan, buka_tahun, tutup, nama_fitur
from accuracy import save_report

def muat_model(th):
    """Model khusus tahun (model_rf_<th>.joblib, dari 08_model_tahun_baru.py) bila ada, selain itu model bersama."""
    f = PROSES / f"model_rf_{th}.joblib"
    M = joblib.load(f if f.exists() else PROSES / "model_rf.joblib")
    if M["fitur"] != nama_fitur():
        raise SystemExit("Fitur model berbeda dengan config sekarang (BAND/musim berubah?) -> latih ulang 02_latih_rf.py")
    print(f"{th}: model {f.name if f.exists() else 'model_rf.joblib'}")
    return M["model"]


KODE = np.array(sorted(CLASSES))                       # daftar kelas (filter mayoritas); kelas model diambil dari model
tahun = [int(a) for a in sys.argv[1:]] or tahun_list()


# =============================================================================
# BAGIAN 1: Filter mayoritas per potongan
# -----------------------------------------------------------------------------
# Untuk setiap kelas dihitung proporsinya di jendela size x size (uniform_filter),
# lalu dipilih kelas dengan proporsi terbesar. Piksel NoData tidak ikut dihitung dan
# tetap NoData. Dikerjakan per potongan baris + halo agar memori cukup.
# =============================================================================
def filter_mayoritas(peta, size):
    out = peta.copy()
    h = size // 2
    for r0 in range(0, peta.shape[0], BARIS_PER_POTONGAN):
        a, b = max(r0 - h, 0), min(r0 + BARIS_PER_POTONGAN + h, peta.shape[0])
        blk = peta[a:b]
        hit = np.stack([uniform_filter((blk == k).astype(np.float32), size, mode="nearest") for k in KODE])
        maj = KODE[hit.argmax(0)].astype(np.uint8)
        seg = slice(r0 - a, r0 - a + min(BARIS_PER_POTONGAN, peta.shape[0] - r0))
        out[r0:r0 + seg.stop - seg.start] = np.where(blk[seg] > 0, maj[seg], 0)
    return out


def simpan(arr, ref, path, nodata, warna=None):
    prof = ref.profile | dict(count=1, dtype="uint8", nodata=nodata, compress="lzw", tiled=True,
                              blockxsize=256, blockysize=256)
    prof.pop("photometric", None)
    with rasterio.open(path, "w", **prof) as o:
        o.write(arr, 1)
        if warna:
            o.write_colormap(1, warna)


# =============================================================================
# BAGIAN 2: Klasifikasi per tahun
# =============================================================================
for th in tahun:
    rf = muat_model(th)
    kode_m = np.asarray(rf.classes_)                   # bisa kurang dari 4 kelas (wilayah tanpa kelas tertentu)
    if not set(kode_m) <= set(KODE):
        raise SystemExit(f"Kelas model {list(kode_m)} tidak ada di daftar kelas {list(KODE)}")
    ds = buka_tahun(th)
    ref = next(iter(ds.values()))
    H, W = ref.height, ref.width
    peta = np.zeros((H, W), np.uint8)
    yakin = np.full((H, W), 255, np.uint8)
    for r0 in range(0, H, BARIS_PER_POTONGAN):
        n = min(BARIS_PER_POTONGAN, H - r0)
        F, valid = fitur_potongan(ds, r0, n)
        v = valid.ravel()
        if not v.any():
            continue
        X = F.reshape(F.shape[0], -1).T[v]             # tabel piksel valid x fitur
        prob = rf.predict_proba(X)
        kelas = np.zeros(n * W, np.uint8); kelas[v] = kode_m[prob.argmax(1)]
        conf = np.full(n * W, 255, np.uint8); conf[v] = np.round(prob.max(1) * 100)
        peta[r0:r0 + n] = kelas.reshape(n, W)
        yakin[r0:r0 + n] = conf.reshape(n, W)
        print(f"  {th}: baris {r0 + n}/{H}", end="\r")
    if FILTER_MAYORITAS:
        peta = filter_mayoritas(peta, FILTER_MAYORITAS)
    if POTONG_AOI and BATAS_AOI.exists():
        aoi = rasterize(((g, 1) for g in gpd.read_file(BATAS_AOI).to_crs(ref.crs).geometry), (H, W),
                        transform=ref.transform, dtype="uint8").astype(bool)
        peta[~aoi], yakin[~aoi] = 0, 255
    simpan(peta, ref, peta_kelas(th), 0, WARNA)
    simpan(yakin, ref, CEK / f"confidence_{th}.tif", 255)
    yk = {CLASSES[k]: float(np.median(yakin[peta == k])) if (peta == k).any() else np.nan for k in CLASSES}
    print(f"\n{th} median confidence (%): {yk}")
    tutup(ds)

# =============================================================================
# BAGIAN 3: Rekap luas dari semua peta tahun yang sudah ada
# -----------------------------------------------------------------------------
# Dihitung dari file peta (bukan hanya tahun yang barusan diproses), sehingga
# menjalankan 03 untuk satu tahun saja tetap menghasilkan rekap lengkap.
# =============================================================================
ada = [t for t in tahun_list() if peta_kelas(t).exists()]
P = {}
for t in ada:
    with rasterio.open(peta_kelas(t)) as s:
        P[t], area, crs, tr = s.read(1), luas_piksel_ha_baris(s), s.crs, s.transform
nama = [CLASSES[k] for k in CLASSES]
L = pd.DataFrame({t: [luas_ha(P[t] == k, area) for k in CLASSES] for t in ada}, index=nama)
L.loc["Total"] = L.sum()
Lp = (100 * L / L.loc["Total"]).add_suffix(" (%)")
lembar = {"Luas_ha": L.round(1).join(Lp.round(2))}
if BATAS_AOI.exists():
    b = gpd.read_file(BATAS_AOI).to_crs(crs)
    kol = "kabkota" if "kabkota" in b.columns else b.columns[0]
    kab = rasterize(((g, i + 1) for i, g in enumerate(b.geometry)), P[ada[0]].shape, transform=tr, dtype="uint8")
    lembar["Per_Kabkota_ha"] = pd.concat(
        {t: pd.DataFrame({nk: [luas_ha((kab == i + 1) & (P[t] == k), area) for k in CLASSES] for i, nk in enumerate(b[kol])},
                         index=nama).T for t in ada}, axis=1).round(1)
if len(ada) >= 2:
    t0, t1 = ada[0], ada[-1]
    ok = (P[t0] > 0) & (P[t1] > 0)
    ha = luas_ha(ok, area) / ok.sum() if ok.any() else 0
    m = np.bincount(P[t0][ok] * 10 + P[t1][ok], minlength=100).reshape(10, 10)[np.ix_(list(CLASSES), list(CLASSES))] * ha
    mat = pd.DataFrame(m, index=[f"{t0}: {n}" for n in nama], columns=[f"{t1}: {n}" for n in nama]).round(1)
    lembar[f"Perubahan_{t0}_{t1}_ha"] = mat
    print(f"\nMatriks perubahan {t0} -> {t1} (ha):\n{mat.round(0).to_string()}")
save_report(str(HASIL / "luas_tutupan_lahan"), lembar)
print(f"\nLuas (ha){' di dalam ' + BATAS_AOI.stem if POTONG_AOI and BATAS_AOI.exists() else ''}:\n{L.round(0).to_string()}")

(OUT / "BACA_SAYA.txt").write_text(f"""ISI FOLDER {OUT.name}  (sumber sampel latih: {SUMBER_SAMPEL})

1_hasil/   PRODUK AKHIR
  klasifikasi_<tahun>.tif     peta tutupan lahan 4 kelas (berwarna; 0 = di luar wilayah)
                              1 Badan Air, 2 Lahan Terbangun, 3 Vegetasi Tertutup,
                              4 Sawah & Vegetasi/Lahan Terbuka
  luas_tutupan_lahan.xlsx     luas per kelas per tahun (ha, %), per kab/kota, matriks perubahan
  akurasi_poligon_<tahun>.xlsx  uji akurasi dengan poligon acuan digitasi manual (indikatif)
  akurasi_titik_uji_<tahun>.xlsx  uji akurasi resmi dari titik uji acak (bila sudah ada)

2_cek/     BAHAN PENGECEKAN (buka di QGIS)
  confidence_<tahun>.tif       confidence = peluang kelas terpilih per piksel 0-100 (rendah = rawan salah; BUKAN confidence interval)
  uji_poligon/poligon_dinilai_<tahun>.gpkg   poligon acuan + benar/salah (benar_klasifikasi)
  sampel_*.tif, sampel_latih_titik.gpkg, lbs_pembagian.gpkg   piksel contoh latih
  banding_peta/               perbandingan dengan peta pembanding (bila ada)

3_proses/  FILE KERJA SCRIPT (tidak perlu dibuka)
  model, sampel mentah, cross-validation (bukan akurasi peta), kurva OOB, QC
""", encoding="utf-8")
