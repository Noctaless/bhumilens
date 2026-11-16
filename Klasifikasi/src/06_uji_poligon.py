"""
=====================================================================================
06_UJI_POLIGON.PY — AKURASI INDIKATIF DARI POLIGON UJI DIGITASI MANUAL
=====================================================================================
Apa yang dilakukan?
    Alternatif 04 -> 05 (titik uji acak) bila acuannya poligon digitasi manual.
      1. Membaca poligon uji (config.POLIGON_UJI; kolom id, kelas, tahun, opsional peran).
         Tepi dikikis KIKIS_TEPI_M agar piksel campuran di batas tidak ikut dinilai.
      2. Mengambil kelas peta di setiap piksel di dalam poligon, untuk peta kita dan
         (bila ada) peta pembanding (mis. hasil plugin QGIS).
      3. Menghitung akurasi dengan POLIGON sebagai satuan (bukan piksel; piksel
         berdempetan dalam satu poligon hampir identik, jadi tidak boleh dihitung
         sebagai ribuan bukti terpisah):
           a. "mayoritas": tiap poligon dinilai benar bila kelas terbanyak peta di
              dalamnya = kelas acuan.
           b. "proporsi": tiap poligon menyumbang bobot 1 yang dibagi menurut proporsi
              pikselnya -> poligon besar tidak mendominasi.
         Selang kepercayaan 95% OA dari bootstrap per poligon (diacak per kelas).
      4. Akurasi per kab/kota dan uji McNemar (peta kita vs peta pembanding pada poligon
         yang sama).

Aturan sah/tidak (penting!):
    - Peta pembanding hanya dinilai pada poligon peran = "uji" (poligon "latih" dipakai
      melatih plugin -> nilainya pasti tinggi, tidak jujur). Bila kolom peran tidak
      ada, nilai peta pembanding tetap dihitung tetapi DITANDAI tidak sah.
    - Peta kita: opsi "aturan" -> semua poligon sah; opsi "poligon" -> hanya "uji".
    - Hasil = INDIKATIF: poligon bukan sampel acak (cenderung di tempat yang mudah
      dikenali) -> akurasi cenderung lebih tinggi dari aslinya, dan tidak bisa
      dipakai untuk luas terkoreksi. Untuk angka resmi tetap 04 -> 05.

Output (folder output/opsi_<sumber>/uji_poligon/):
    akurasi_poligon_<tahun>.xlsx (+ .csv)   ringkasan, matriks, PA/UA, per kab, McNemar
    poligon_dinilai_<tahun>.gpkg            tiap poligon + kelas mayoritas peta + benar/salah
                                            (buka di QGIS, saring benar_klasifikasi = 0)
Cara: jalankan.bat src\\06_uji_poligon.py
=====================================================================================
"""
from config import *
import numpy as np, pandas as pd, geopandas as gpd, rasterio
from rasterio.features import rasterize
from accuracy import kappa, save_report
from pembanding import ada_peta_pembanding, baca_peta_pembanding

LABELS = list(CLASSES)
K = max(LABELS) + 1
rng = np.random.default_rng(SEED)
DIR = CEK / "uji_poligon"
DIR.mkdir(exist_ok=True)

# =============================================================================
# BAGIAN 1: Baca & periksa poligon uji
# =============================================================================
if not POLIGON_UJI.exists():
    raise SystemExit(f"Poligon uji belum ada: {POLIGON_UJI}\n(atur config.POLIGON_UJI atau  set POLIGON_UJI=<file>)")
P = gpd.read_file(POLIGON_UJI)
kurang = {KOLOM_ID, KOLOM_KELAS, KOLOM_TAHUN} - set(P.columns)
if kurang:
    raise SystemExit(f"Kolom {sorted(kurang)} tidak ada di {POLIGON_UJI.name} (kolom: {list(P.columns)})")
P = P.rename(columns={KOLOM_ID: "id", KOLOM_KELAS: "kelas", KOLOM_TAHUN: "tahun"})
P["kelas"] = pd.to_numeric(P.kelas, errors="coerce")
P["tahun"] = pd.to_numeric(P.tahun, errors="coerce")
buang = ~P.kelas.isin(LABELS) | ~P.tahun.isin(tahun_list()) | P.geometry.isna()
if buang.any():
    print(f"[PERINGATAN] {buang.sum()} poligon dibuang (kelas bukan 1..{max(LABELS)} / tahun bukan "
          f"{tahun_list()} / tanpa geometri)")
P = P[~buang].copy()
P["kelas"] = P.kelas.astype(int); P["tahun"] = P.tahun.astype(int)

ada_peran = KOLOM_PERAN in P.columns
P["peran"] = P[KOLOM_PERAN].astype(str).str.strip().str.lower() if ada_peran else "?"
if ada_peran and not P.peran.isin(["latih", "uji"]).all():
    print(f"[PERINGATAN] nilai kolom {KOLOM_PERAN} selain latih/uji: {sorted(set(P.peran) - {'latih', 'uji'})} -> dianggap latih")
    P.loc[~P.peran.isin(["latih", "uji"]), "peran"] = "latih"
# Poligon mana yang sah menilai peta mana
P["sah_klasifikasi"] = (P.peran == "uji") if (SUMBER_SAMPEL in ("poligon", "gabungan") and ada_peran) else True
P["sah_pembanding"] = (P.peran == "uji") if ada_peran else True
if SUMBER_SAMPEL == "poligon" and not ada_peran:
    print("[PERINGATAN] opsi 'poligon' tanpa kolom peran: bila poligon ini juga data latih, akurasi peta kita TIDAK sah")
if not ada_peran:
    print(f"[INFO] tanpa kolom '{KOLOM_PERAN}': peta pembanding tidak dinilai di sini (poligon dipakai melatihnya) -> pakai 07")

with rasterio.open(peta_kelas(tahun_list()[0])) as ds:
    CRS = ds.crs
P = P.to_crs(CRS)
P["geometry"] = P.geometry.make_valid()
P["luas_ha"] = P.area / 1e4
P["geom_nilai"], P["dikikis"] = kikis_tepi(P.geometry)      # poligon terlalu kecil -> tidak dikikis
if (~P.dikikis).any():
    print(f"[INFO] {(~P.dikikis).sum()} poligon terlalu kecil untuk dikikis {KIKIS_TEPI_M} m -> dinilai utuh")

# Kab/kota tiap poligon (dari titik di dalam poligon)
if BATAS_AOI.exists():
    aoi = gpd.read_file(BATAS_AOI).to_crs(CRS)
    kol = "kabkota" if "kabkota" in aoi.columns else aoi.columns[0]
    tp = gpd.GeoDataFrame(geometry=P.geometry.representative_point(), crs=CRS)
    P["kabkota"] = gpd.sjoin(tp, aoi[[kol, "geometry"]], how="left", predicate="within")[kol] \
        .groupby(level=0).first().reindex(P.index).fillna("di luar AoI").values
else:
    P["kabkota"] = "-"
if UJI_DALAM_AOI and BATAS_AOI.exists():
    luar = P.kabkota == "di luar AoI"
    if luar.any():
        print(f"[INFO] {luar.sum()} poligon di luar AoI tidak dinilai (UJI_DALAM_AOI; per kelas: "
              f"{P[luar].kelas.value_counts().sort_index().to_dict()})")
    P = P[~luar].copy()
print(f"poligon uji: {len(P)} | per tahun: {P.tahun.value_counts().sort_index().to_dict()} | "
      f"per kelas: {P.kelas.value_counts().sort_index().to_dict()} | peran: {P.peran.value_counts().to_dict()}")


# =============================================================================
# BAGIAN 2: Fungsi akurasi dengan poligon sebagai satuan
# =============================================================================
def tabel_cm(m, desimal):
    """Confusion matrix (baris = acuan, kolom = peta) + kolom/baris Total, PA (%) dan UA (%)."""
    nm = [CLASSES[k] for k in LABELS]
    with np.errstate(divide="ignore", invalid="ignore"):
        pa, ua = 100 * np.diag(m) / m.sum(1), 100 * np.diag(m) / m.sum(0)
    t = pd.DataFrame(m, index=[f"Ref: {n}" for n in nm], columns=[f"Peta: {n}" for n in nm])
    t["Total"] = m.sum(1)
    t.loc["Total"] = [*m.sum(0), m.sum()]
    t = (t.round().astype(int) if desimal == 0 else t.round(desimal)).astype(object)
    t["Producer_Accuracy_%"] = [*np.round(pa, 1), np.nan]
    t.loc["User_Accuracy_%"] = [*np.round(ua, 1), np.nan, round(100 * np.trace(m) / m.sum(), 1)]   # sudut kanan bawah = OA
    return t, pa, ua


def metrik(ref, hit, frac_benar, M):
    """ref: kelas acuan per poligon; hit: kelas mayoritas peta; M: matriks proporsi (ref x peta)."""
    # bootstrap per poligon, diacak di dalam tiap kelas acuan (komposisi kelas tetap)
    grup = [np.flatnonzero(ref == k) for k in LABELS if (ref == k).any()]
    oa_b = np.empty((N_BOOTSTRAP, 2))
    for b in range(N_BOOTSTRAP):
        i = np.concatenate([rng.choice(g, len(g)) for g in grup])
        oa_b[b] = (hit[i] == ref[i]).mean(), frac_benar[i].mean()
    lo, hi = np.percentile(oa_b, [2.5, 97.5], axis=0)
    m_hit = np.zeros((K, K)); np.add.at(m_hit, (ref, hit), 1)
    m_hit = m_hit[np.ix_(LABELS, LABELS)]
    ringkas = {"n_poligon": len(ref),
               "OA_mayoritas_%": 100 * (hit == ref).mean(), "OA_mayoritas_CI95": f"{100 * lo[0]:.1f}-{100 * hi[0]:.1f}",
               "Kappa_mayoritas": kappa(m_hit),
               "OA_proporsi_%": 100 * frac_benar.mean(), "OA_proporsi_CI95": f"{100 * lo[1]:.1f}-{100 * hi[1]:.1f}",
               "Kappa_proporsi": kappa(M)}
    cm_may, pa_m, ua_m = tabel_cm(m_hit, 0)
    cm_pro, pa_p, ua_p = tabel_cm(M, 2)
    per = pd.DataFrame({"kode": LABELS, "kelas": [CLASSES[k] for k in LABELS],
                        "n_poligon_acuan": [(ref == k).sum() for k in LABELS],
                        "PA_mayoritas_%": pa_m, "UA_mayoritas_%": ua_m,
                        "PA_proporsi_%": pa_p, "UA_proporsi_%": ua_p}).round(2)
    return ringkas, per, cm_may, cm_pro


# =============================================================================
# BAGIAN 3: Per tahun: ambil kelas peta di dalam poligon -> akurasi
# =============================================================================
for th in tahun_list():
    Q = P[P.tahun == th].reset_index(drop=True)
    peta_f = peta_kelas(th)
    if Q.empty or not peta_f.exists():
        print(f"\n{th}: dilewati ({'tidak ada poligon' if Q.empty else 'peta belum ada'})")
        continue
    with rasterio.open(peta_f) as ds:
        peta = {"klasifikasi": ds.read(1)}
        if ada_peta_pembanding(th) and ada_peran:      # tanpa poligon yang disisihkan -> pembanding cukup di 07
            peta["pembanding"] = baca_peta_pembanding(th, ds)
        idx = rasterize(((g, i + 1) for i, g in enumerate(Q.geom_nilai)), (ds.height, ds.width),
                        transform=ds.transform, dtype="int32")
    pilih = idx > 0
    pid = idx[pilih] - 1
    print(f"\n=== {th}: {len(Q)} poligon, {pilih.sum():,} piksel | peta: {', '.join(peta)} ===")

    lembar, ringkasan, benar = {}, [], {}
    for nama, a in peta.items():
        hit = np.bincount(pid * K + a[pilih], minlength=len(Q) * K).reshape(len(Q), K)
        hit[:, 0] = 0                                       # piksel kosong/di luar peta tidak dihitung
        n = hit.sum(1)
        Q[f"n_px_{nama}"] = n
        Q[f"mayoritas_{nama}"] = np.where(n > 0, hit.argmax(1), 0)
        Q[f"frac_benar_{nama}"] = np.where(n > 0, hit[np.arange(len(Q)), Q.kelas] / np.maximum(n, 1), np.nan)
        Q[f"benar_{nama}"] = (Q[f"mayoritas_{nama}"] == Q.kelas).astype(int)
        sah = Q[f"sah_{nama}"].values & (n > 0)
        if not sah.any():
            print(f"  {nama}: tidak ada poligon sah untuk dinilai"); continue
        frac = hit[sah][:, LABELS] / n[sah, None]
        M = np.zeros((K, len(LABELS))); np.add.at(M, Q.kelas.values[sah], frac)
        M = M[LABELS]
        r, per, cm_may, cm_pro = metrik(Q.kelas.values[sah], Q[f"mayoritas_{nama}"].values[sah],
                             Q[f"frac_benar_{nama}"].values[sah], M)
        r = {"peta": nama, "status": "SAH" if (nama == "klasifikasi" or ada_peran) else "TIDAK SAH bila poligon melatih plugin"} | r
        ringkasan.append(r); benar[nama] = sah
        sfx = "" if nama == "klasifikasi" else f"_{nama}"
        lembar[f"PA_UA{sfx}"] = per.set_index("kode")
        # mayoritas: isi = JUMLAH POLIGON; proporsi: isi = poligon dibagi menurut proporsi pikselnya
        lembar[f"Confusion_Matrix_mayoritas{sfx}"] = cm_may
        lembar[f"Confusion_Matrix_proporsi{sfx}"] = cm_pro
        print(f"  {nama}: " + " | ".join(f"{k} {v:.2f}" if isinstance(v, float) else f"{k} {v}" for k, v in r.items() if k != "peta"))
        print(per.to_string(index=False))
        tidak_terbaca = (n == 0).sum()
        if tidak_terbaca:
            print(f"  [INFO] {tidak_terbaca} poligon tanpa piksel peta {nama} (terlalu kecil / di luar peta)")

    R = pd.DataFrame(ringkasan).set_index("peta").T
    lembar = {"Ringkasan": R} | lembar

    # Per kab/kota (OA mayoritas)
    kab = []
    for nama, sah in benar.items():
        g = Q[sah].groupby("kabkota")[f"benar_{nama}"]
        kab.append(pd.DataFrame({f"n_poligon_{nama}": g.size(), f"OA_mayoritas_{nama}_%": (100 * g.mean()).round(1)}))
    if kab:
        lembar["Per_Kabkota"] = pd.concat(kab, axis=1)

    # McNemar: peta kita vs peta pembanding pada poligon yang sama-sama sah
    if {"klasifikasi", "pembanding"} <= set(benar):
        from scipy.stats import binomtest
        sama = benar["klasifikasi"] & benar["pembanding"]
        bk, bt = Q.benar_klasifikasi.values[sama].astype(bool), Q.benar_pembanding.values[sama].astype(bool)
        n01, n10 = int((bk & ~bt).sum()), int((~bk & bt).sum())
        p = binomtest(n01, n01 + n10, 0.5).pvalue if n01 + n10 else 1.0
        mc = {"n_poligon_bersama": int(sama.sum()), "OA_klasifikasi_%": round(float(100 * bk.mean()), 2),
              "OA_pembanding_%": round(float(100 * bt.mean()), 2), "klasifikasi_benar_pembanding_salah": n01,
              "klasifikasi_salah_pembanding_benar": n10, "p_value_McNemar_eksak": round(float(p), 4),
              "kesimpulan": ("beda NYATA (p<0,05)" if p < 0.05 else "beda TIDAK nyata (p>=0,05)")}
        print("  McNemar:", mc)
        lembar["McNemar"] = pd.DataFrame([mc]).T.rename(columns={0: "nilai"})

        # Kedua peta dinilai pada poligon uji yang SAMA (apple-to-apple): OA (+CI95), kappa, PA/UA
        ref_s = Q.kelas.values[sama]
        grup = [np.flatnonzero(ref_s == k) for k in LABELS if (ref_s == k).any()]
        banding = {}
        for nama in ("klasifikasi", "pembanding"):
            hit_s = Q[f"mayoritas_{nama}"].values[sama]
            m = np.zeros((K, K)); np.add.at(m, (ref_s, hit_s), 1); m = m[np.ix_(LABELS, LABELS)]
            _, pa, ua = tabel_cm(m, 0)
            oa_b = [(hit_s[i] == ref_s[i]).mean() for i in
                    (np.concatenate([rng.choice(g, len(g)) for g in grup]) for _ in range(N_BOOTSTRAP))]
            lo, hi = np.percentile(oa_b, [2.5, 97.5])
            banding[nama] = {"n_poligon": int(sama.sum()), "OA_%": round(100 * np.trace(m) / m.sum(), 2),
                             "OA_CI95": f"{100 * lo:.1f}-{100 * hi:.1f}", "Kappa": round(kappa(m), 3)} | \
                            {f"PA_{CLASSES[k]}_%": round(pa[i], 1) for i, k in enumerate(LABELS)} | \
                            {f"UA_{CLASSES[k]}_%": round(ua[i], 1) for i, k in enumerate(LABELS)}
            lembar[f"Confusion_Matrix_uji_{nama}"[:31]] = tabel_cm(m, 0)[0]
        lembar["Banding_poligon_uji"] = pd.DataFrame(banding)
        print(pd.DataFrame(banding).to_string())

    save_report(str(HASIL / f"akurasi_poligon_{th}"), lembar)
    kol = [c for c in Q.columns if c not in ("geometry", "geom_nilai")]
    gpd.GeoDataFrame(Q[kol], geometry=Q.geometry, crs=CRS).to_file(DIR / f"poligon_dinilai_{th}.gpkg", driver="GPKG")

print(f"\nSelesai -> {DIR}\nCatatan: akurasi dari poligon = INDIKATIF (bukan sampel acak, tanpa luas terkoreksi).")
