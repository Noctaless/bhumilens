"""
=====================================================================================
00_CEK_DATA.PY — MEMERIKSA KELENGKAPAN & KONSISTENSI DATA SEBELUM DIPROSES
=====================================================================================
Apa yang diperiksa?
    1. Citra: file ada, jumlah band sesuai BAND, dan SEMUA tahun/musim memiliki grid
       yang sama persis (proyeksi, ukuran piksel, jumlah baris & kolom). Grid yang
       berbeda membuat piksel tahun 2016 dan 2021 tidak bertumpuk -> perubahan palsu.
    2. Skala reflektan: setelah dikali SKALA, nilai seharusnya kira-kira 0..1.
    3. Poligon latih (bila sudah ada): kolom wajib, kode kelas & tahun valid, geometri
       rusak, jumlah poligon & luas per kelas per tahun, poligon tumpang tindih beda kelas.
    4. Titik uji terlabel (bila sudah ada): kolom label_<tahun> dan isinya.
Data yang belum tersedia hanya diberi peringatan, tidak menghentikan script.

Output: output/qc/laporan_cek_data.txt (+ tabel .csv)
Cara  : python src/00_cek_data.py
=====================================================================================
"""
from config import *
import numpy as np, pandas as pd

QC = PROSES / "qc"; QC.mkdir(exist_ok=True)
log, masalah = [], []


def tulis(msg, error=False):
    print(msg); log.append(msg)
    if error:
        masalah.append(msg)


# =============================================================================
# BAGIAN 1: Citra
# =============================================================================
tulis("=== CITRA ===")
acuan = None                                               # grid acuan = citra pertama yang ditemukan
musim_acuan = None
for th in tahun_list():
    if musim_acuan is None:
        musim_acuan = list(CITRA[th])
    elif list(CITRA[th]) != musim_acuan:
        tulis(f"[ERROR] Musim tahun {th} {list(CITRA[th])} berbeda dengan {musim_acuan}", True)
    for m, p in CITRA[th].items():
        if not Path(p).exists():
            tulis(f"[BELUM ADA] {th} {m}: {p}")
            continue
        import rasterio
        with rasterio.open(p) as ds:
            grid = (str(ds.crs), tuple(round(v, 9) for v in ds.transform[:6]), ds.height, ds.width)
            tulis(f"[ADA] {th} {m}: {ds.count} band, {ds.height} x {ds.width} piksel, CRS {ds.crs}, "
                  f"ukuran piksel {abs(ds.transform.a):.6g} x {abs(ds.transform.e):.6g}")
            if ds.count != len(BAND):
                tulis(f"[ERROR] {th} {m}: jumlah band {ds.count} != BAND di config ({len(BAND)})", True)
            if acuan is None:
                acuan = grid
            elif grid != acuan:
                tulis(f"[ERROR] {th} {m}: grid berbeda dengan citra pertama -> samakan saat ekspor GEE "
                      f"(crs, crsTransform, region yang sama)", True)
            if ds.crs is not None and not ds.crs.is_projected:
                tulis(f"[SARAN] {th} {m}: CRS geografis (derajat). Disarankan ekspor dalam UTM (Bali: EPSG:32750).")
            # Cek skala reflektan pada potongan tengah citra.
            r0 = ds.height // 2
            a = ds.read(window=rasterio.windows.Window(0, r0, ds.width, min(256, ds.height - r0))).astype(float)
            v = ~np.all(a == NODATA_CITRA, axis=0)
            if v.any():
                med = np.nanmedian(a[:, v] * SKALA + OFFSET, axis=1)
                tulis(f"      median reflektan per band: {np.round(med, 3).tolist()}")
                if np.nanmax(med) > 1.5 or np.nanmax(med) < 0.005:
                    tulis(f"[ERROR] {th} {m}: reflektan di luar 0..1 -> periksa SKALA/OFFSET di config", True)

# =============================================================================
# BAGIAN 2: Poligon latih
# =============================================================================
tulis("\n=== POLIGON LATIH ===")
if not Path(POLIGON_LATIH).exists():
    tulis(f"[BELUM ADA] {POLIGON_LATIH}")
else:
    import geopandas as gpd
    g = gpd.read_file(POLIGON_LATIH)
    kurang = [c for c in (KOLOM_ID, KOLOM_KELAS, KOLOM_TAHUN) if c not in g.columns]
    if len(g) == 0:
        tulis(f"[KOSONG] {POLIGON_LATIH} belum berisi poligon (template siap diisi)")
    elif kurang:
        tulis(f"[ERROR] kolom wajib tidak ada: {kurang} (kolom tersedia: {list(g.columns)})", True)
    else:
        salah_kelas = sorted(set(g[KOLOM_KELAS].dropna().astype(int)) - set(CLASSES))
        salah_tahun = sorted(set(g[KOLOM_TAHUN].dropna().astype(int)) - set(CITRA))
        if salah_kelas:
            tulis(f"[ERROR] kode kelas tidak dikenal: {salah_kelas}", True)
        if salah_tahun:
            tulis(f"[ERROR] tahun tanpa citra di config: {salah_tahun}", True)
        rusak = (~g.is_valid | g.geometry.is_empty | g.geometry.isna()).sum()
        if rusak:
            tulis(f"[PERINGATAN] {rusak} geometri rusak/kosong (perbaiki dengan 'Fix geometries' di QGIS)")
        gu = g[g.is_valid & ~g.geometry.is_empty]
        gu = gu if gu.crs.is_projected else gu.to_crs(gu.estimate_utm_crs())
        gu["luas_ha"] = gu.area / 1e4
        rek = gu.groupby([KOLOM_TAHUN, KOLOM_KELAS]).agg(n_poligon=(KOLOM_ID, "count"),
                                                          luas_total_ha=("luas_ha", "sum"),
                                                          luas_median_ha=("luas_ha", "median")).round(2)
        tulis(rek.to_string())
        rek.to_csv(QC / "rekap_poligon_latih.csv", encoding="utf-8-sig")
        for (th, k), r in rek.iterrows():
            if r.n_poligon < N_FOLD:
                tulis(f"[ERROR] tahun {th} kelas {k}: hanya {int(r.n_poligon)} poligon (< {N_FOLD} lipatan validasi)", True)
            elif r.n_poligon < 30:
                tulis(f"[PERINGATAN] tahun {th} kelas {k}: {int(r.n_poligon)} poligon; disarankan >= 60 per kelas")
        # Poligon tumpang tindih dengan kelas berbeda pada tahun yang sama.
        for th, gt in gu.groupby(KOLOM_TAHUN):
            j = gpd.sjoin(gt, gt, predicate="overlaps")
            konflik = j[j[f"{KOLOM_KELAS}_left"] != j[f"{KOLOM_KELAS}_right"]]
            if len(konflik):
                tulis(f"[PERINGATAN] tahun {th}: {len(konflik) // 2} pasang poligon tumpang tindih beda kelas")

# =============================================================================
# BAGIAN 3: Titik uji terlabel
# =============================================================================
tulis("\n=== TITIK UJI TERLABEL ===")
if not Path(TITIK_UJI).exists():
    tulis(f"[BELUM ADA] {TITIK_UJI} (dibuat dengan 04_desain_titik_uji.py lalu dilabeli pelabel)")
else:
    import geopandas as gpd
    t = gpd.read_file(TITIK_UJI)
    for th in tahun_list():
        c = f"label_{th}"
        if c not in t.columns:
            tulis(f"[PERINGATAN] kolom {c} tidak ada")
            continue
        vc = pd.to_numeric(t[c], errors="coerce").value_counts(dropna=False).sort_index()
        tulis(f"{c}: " + ", ".join(f"{k}={v}" for k, v in vc.items()))

tulis(f"\nSELESAI: {len(masalah)} masalah yang harus diperbaiki.")
(QC / "laporan_cek_data.txt").write_text("\n".join(log), encoding="utf-8")
