"""
=====================================================================================
08_MODEL_TAHUN_BARU.PY — MODEL RF KHUSUS TAHUN BARU (MIS. 2026) + PETA + UJI AKURASI
=====================================================================================
Apa yang dilakukan? (opsi gabungan; peta & model 2016/2021 TIDAK berubah)
    1. Sampel konsensus tahun baru dari Dynamic World + LBS dengan aturan & kuota yang sama dengan
       01c (pembagian LBS sampel/uji sama karena SEED sama).
    2. Titik digitasi tahun baru (config.SAMPEL_TAHUN_BARU; lingkaran ±15 m): dibagi acak per kelas,
       PORSI_UJI_TAHUN_BARU jadi penguji; sisanya latih. Piksel latih = pusat piksel di dalam lingkaran
       (tanpa kikis tepi: lingkaran terlalu kecil), diulang supaya porsinya GABUNGAN_PORSI_POLIGON
       per kelas (rumus 01c).
    3. Model = sampel latih lama (sampel_latih.csv: 2016 + 2021) + konsensus + titik latih tahun baru;
       parameter & jumlah pohon sama dengan model_rf.joblib -> model_rf_<th>.joblib.
    4. Peta tahun baru dibuat ulang lewat 03_klasifikasi.py <th> (memakai model khusus bila ada);
       peta & confidence sebelumnya dipindah ke 1_hasil/_arsip/.
    5. Uji akurasi pada titik uji di AoI (kelas peta di titik): OA, Kappa, PA/UA, CI 95% bootstrap,
       rincian Veg. Tertutup pesisir (elevasi < 15 m), pembanding peta sebelumnya pada titik yang sama.
Output: 3_proses/model_rf_<th>.joblib, 2_cek/titik_<th>_peran.gpkg, 1_hasil/akurasi_titik_<th>.xlsx,
        1_hasil/klasifikasi_<th>.tif (baru), 1_hasil/_arsip/klasifikasi_<th>_model_<tahun lama>.tif
Cara  : set SUMBER_SAMPEL=gabungan  lalu  jalankan.bat src\\08_model_tahun_baru.py [tahun]   (bawaan 2026)
=====================================================================================
"""
import sys, subprocess, shutil, datetime
from config import *
import numpy as np, pandas as pd, geopandas as gpd, rasterio, joblib
from rasterio.features import rasterize
from sklearn.ensemble import RandomForestClassifier
from features import fitur_potongan, buka_tahun, tutup, nama_fitur

if SUMBER_SAMPEL != "gabungan":
    raise SystemExit("Jalankan dengan  set SUMBER_SAMPEL=gabungan")
TH = int(sys.argv[1]) if len(sys.argv) > 1 else 2026
F_SAMPEL, KOL = SAMPEL_TAHUN_BARU[TH]
NAMA, A = nama_fitur(), KONSENSUS
M0 = joblib.load(PROSES / "model_rf.joblib")
lama = sorted(pd.read_csv(PROSES / "sampel_latih.csv", usecols=["tahun"]).tahun.unique())
S = pd.read_csv(PROSES / "sampel_latih.csv", dtype={"id_poligon": str})
print(f"sampel latih lama ({lama}): {len(S):,} | pohon {M0['model'].n_estimators}")

# =============================================================================
# BAGIAN 1: Label juri tahun baru (aturan 01c)
# =============================================================================
rng = np.random.default_rng(SEED)
ref = rasterio.open(CITRA[TH]["kemarau"])
H, W, TR, CRS = ref.height, ref.width, ref.transform, ref.crs
batas = gpd.read_file(BATAS_AOI).to_crs(CRS)
aoi = rasterize(((g, 1) for g in batas.geometry), (H, W), transform=TR, dtype="uint8").astype(bool)
lbs = gpd.read_file(LBS, layer=LBS_LAYER).to_crs(CRS)
lbs["geometry"] = lbs.geometry.make_valid()
lbs["peran"] = np.where(rng.random(len(lbs)) < LBS_PORSI_SAMPEL, "sampel", "uji")       # = pembagian di 01c
lbs_semua = rasterize(((g, 1) for g in lbs.geometry), (H, W), transform=TR, dtype="uint8").astype(bool)
lbs_sampel = rasterize(((g, 1) for g in lbs.geometry[lbs.peran == "sampel"]), (H, W), transform=TR, dtype="uint8").astype(bool)
with rasterio.open(DW[TH]) as s:
    k4p, p, k4m, kons, nobs = (s.read(i) for i in range(11, 16))
baca = lambda b: ref.read(BAND.index(b) + 1).astype("f4")
with np.errstate(divide="ignore", invalid="ignore"):
    ndvi = (baca("nir") - baca("red")) / (baca("nir") + baca("red"))
    mndwi = (baca("green") - baca("swir1")) / (baca("green") + baca("swir1"))
ok = (nobs != 255) & (nobs >= A["nobs_min"]) & np.isfinite(ndvi)
sepakat = ok & (k4p == k4m)
yakin = lambda kls, pm, km: sepakat & (k4p == kls) & (p >= pm) & (kons >= km)
SUB = {11: (1, .5), 12: (1, .5), 2: (2, 1.), 3: (3, 1.), 41: (4, .5), 42: (4, .5)}
lab = np.zeros((H, W), np.uint8)
for kode, m in [(11, yakin(1, A["air_p"], A["air_kons"]) & (mndwi > A["air_mndwi_min"]) & aoi),
                (12, yakin(1, A["air_p"], A["air_kons"]) & (mndwi > A["air_mndwi_min"]) & ~aoi),
                (2, yakin(2, A["bgn_p"], A["bgn_kons"]) & (ndvi < A["bgn_ndvi_maks"]) & ~lbs_semua),
                (3, yakin(3, A["veg_p"], A["veg_kons"]) & (ndvi > A["veg_ndvi_min"]) & ~lbs_semua),
                (41, ok & lbs_sampel & ~np.isin(k4p, [1, 2]) & ~np.isin(k4m, [1, 2])),
                (42, yakin(4, A["k4_p"], A["k4_kons"]) & ~lbs_semua)]:
    lab[m] = kode
del ndvi, mndwi, k4p, p, k4m, kons, nobs, sepakat, ok, lbs_semua, lbs_sampel
r_k = np.random.default_rng(SEED + TH)
flat = lab.ravel(); idx = np.flatnonzero(flat); idx = idx[r_k.permutation(len(idx))]
sub = flat[idx]; rows, cols = np.divmod(idx, W)
blok = (rows // BLOK_PX) * (W // BLOK_PX + 1) + cols // BLOK_PX
keep = pd.DataFrame({"s": sub, "b": blok}).groupby(["s", "b"]).cumcount().values < MAKS_PER_BLOK
sub, rows, cols, blok = sub[keep], rows[keep], cols[keep], blok[keep]
keep = pd.Series(sub).groupby(sub).cumcount().values < np.array([int(SAMPEL_PER_KELAS * SUB[s][1]) for s in sub])
sub, rows, cols, blok = sub[keep], rows[keep], cols[keep], blok[keep]
del lab, flat, idx

# =============================================================================
# BAGIAN 2: Titik digitasi tahun baru -> latih / uji
# =============================================================================
T = gpd.read_file(F_SAMPEL)
T = (T.set_crs(CRS, allow_override=True) if T.crs is None else T.to_crs(CRS)).explode(index_parts=False).reset_index(drop=True)
T["kelas"] = T[KOL].astype(int)
pusat = T.geometry.centroid
T["di_aoi"] = pusat.within(batas.union_all())
r_t = np.random.default_rng(SEED + TH + 1)
T["peran"] = "latih"
for k in CLASSES:
    ix = r_t.permutation(np.flatnonzero(T.kelas == k))
    T.loc[ix[:int(round(len(ix) * PORSI_UJI_TAHUN_BARU))], "peran"] = "uji"
rt, ct = (np.asarray(v) for v in rasterio.transform.rowcol(TR, pusat.x, pusat.y))
R = 2
dy, dx = np.mgrid[-R:R + 1, -R:R + 1]
lt = np.flatnonzero(T.peran == "latih")
pr, pc, pk = [], [], []
for i in lt:
    cx = TR.c + (ct[i] + dx + 0.5) * TR.a; cy = TR.f + (rt[i] + dy + 0.5) * TR.e
    m = np.hypot(cx - pusat.x[i], cy - pusat.y[i]) <= 15
    pr += list(rt[i] + dy[m]); pc += list(ct[i] + dx[m]); pk += [T.kelas[i]] * int(m.sum())
pr, pc, pk = np.array(pr), np.array(pc), np.array(pk)
kls_k = np.array([SUB[s][0] for s in sub])
ulang = np.ones(len(pk), int)
for k in CLASSES:
    nk, mk = (kls_k == k).sum(), (pk == k).sum()
    if mk:
        ulang[pk == k] = max(1, round(GABUNGAN_PORSI_POLIGON / (1 - GABUNGAN_PORSI_POLIGON) * nk / mk))

# =============================================================================
# BAGIAN 3: Fitur & model
# =============================================================================
semua_r, semua_c = np.concatenate([rows, pr]), np.concatenate([cols, pc])
X = np.full((len(semua_r), len(NAMA)), np.nan, np.float32); okx = np.zeros(len(semua_r), bool)
ds = buka_tahun(TH)
for r0 in range(0, H, BARIS_PER_POTONGAN):
    n = min(BARIS_PER_POTONGAN, H - r0)
    sel = np.flatnonzero((semua_r >= r0) & (semua_r < r0 + n))
    if len(sel):
        F, valid = fitur_potongan(ds, r0, n)
        X[sel] = F[:, semua_r[sel] - r0, semua_c[sel]].T
        okx[sel] = valid[semua_r[sel] - r0, semua_c[sel]]
    print(f"  fitur {TH}: baris {r0 + n}/{H}", end="\r")
tutup(ds)
nk_ = len(rows)
Xk, Yk = X[:nk_][okx[:nk_]], kls_k[okx[:nk_]]
okt = okx[nk_:]
Xt, Yt = np.repeat(X[nk_:][okt], ulang[okt], 0), np.repeat(pk[okt], ulang[okt])
print(f"\nkonsensus {TH}: {np.bincount(Yk, minlength=5)[1:].tolist()} | titik latih {len(lt)} -> {okt.sum()} piksel, "
      f"diulang -> {np.bincount(Yt, minlength=5)[1:].tolist()}")
Xa = np.vstack([S[NAMA].values.astype(np.float32), Xk, Xt])
Ya = np.concatenate([S["kelas"].values, Yk, Yt])
rf = RandomForestClassifier(n_estimators=M0["model"].n_estimators, **RF_PARAM).fit(Xa, Ya)
joblib.dump({**{k: v for k, v in M0.items() if k != "model"}, "model": rf, "tahun_latih": lama + [TH],
             "sampel_tahun_baru": F_SAMPEL.name, "dibuat": datetime.datetime.now().isoformat(timespec="seconds")},
            PROSES / f"model_rf_{TH}.joblib")
T.drop(columns=[c for c in T.columns if c not in ("kelas", "peran", "di_aoi", "geometry")]).to_file(
    CEK / f"titik_{TH}_peran.gpkg", driver="GPKG")
print(f"model tersimpan: model_rf_{TH}.joblib ({len(Ya):,} sampel; porsi {TH} = {(len(Yk) + len(Yt)) / len(Ya):.0%})")

# =============================================================================
# BAGIAN 4: Peta baru (03) -> arsip peta lama
# =============================================================================
ARSIP = HASIL / "_arsip"
ARSIP.mkdir(exist_ok=True)
lama_peta = ARSIP / f"klasifikasi_{TH}_model_{'_'.join(map(str, lama))}.tif"
if peta_kelas(TH).exists() and not lama_peta.exists():
    shutil.move(peta_kelas(TH), lama_peta)
    shutil.move(CEK / f"confidence_{TH}.tif", ARSIP / f"confidence_{TH}_model_{'_'.join(map(str, lama))}.tif")
subprocess.run([sys.executable, str(Path(__file__).with_name("03_klasifikasi.py")), str(TH)], check=True)

# =============================================================================
# BAGIAN 5: Uji akurasi pada titik uji (di AoI)
# =============================================================================
U = T[(T.peran == "uji") & T.di_aoi].copy()
ru, cu = (np.asarray(v) for v in rasterio.transform.rowcol(TR, U.centroid.x, U.centroid.y))
U["peta_baru"] = rasterio.open(peta_kelas(TH)).read(1)[ru, cu]
U["peta_lama"] = rasterio.open(lama_peta).read(1)[ru, cu] if lama_peta.exists() else 0
U["elevasi"] = rasterio.open(DEM).read(1)[ru, cu]
KL = list(CLASSES)


def nilai(acuan, tebak, rng_b=np.random.default_rng(0)):
    cm = np.array([[((acuan == i) & (tebak == j)).sum() for j in KL] for i in KL])
    n = cm.sum(); po = np.trace(cm) / n; pe = (cm.sum(0) * cm.sum(1)).sum() / n ** 2
    boot = [(acuan[s] == tebak[s]).mean() for s in (rng_b.integers(0, len(acuan), len(acuan)) for _ in range(N_BOOTSTRAP))]
    return {"n": int(n), "OA_pct": po * 100, "OA_CI95_bawah": np.percentile(boot, 2.5) * 100,
            "OA_CI95_atas": np.percentile(boot, 97.5) * 100, "Kappa": (po - pe) / (1 - pe),
            **{f"PA_{CLASSES[k]}": cm[i, i] / max(cm[i].sum(), 1) * 100 for i, k in enumerate(KL)},
            **{f"UA_{CLASSES[k]}": cm[i, i] / max(cm[:, i].sum(), 1) * 100 for i, k in enumerate(KL)}}, cm


a = U.kelas.to_numpy()
hasil, cm = nilai(a, U.peta_baru.to_numpy())
ringkas = {f"peta {TH} model khusus (baru)": hasil}
if lama_peta.exists():
    ringkas[f"peta {TH} model {'+'.join(map(str, lama))} (lama)"] = nilai(a, U.peta_lama.to_numpy())[0]
ringkas = pd.DataFrame(ringkas)
vp = U[(U.kelas == 3) & (U.elevasi < 15)]
ringkas.loc["Veg. Tertutup pesisir (<15 m) benar"] = [f"{(vp[c] == 3).sum()}/{len(vp)}" for c in ("peta_baru", "peta_lama")][:ringkas.shape[1]]
matriks = pd.DataFrame(cm, index=[f"acuan: {CLASSES[k]}" for k in KL],
                       columns=[f"peta: {CLASSES[k]}" for k in KL])
catatan = pd.DataFrame({"keterangan": [
    f"Titik uji = {PORSI_UJI_TAHUN_BARU:.0%} titik digitasi {TH} per kelas ({F_SAMPEL.name}), diundi SEED {SEED + TH + 1}, "
    "tidak ikut melatih; yang dinilai hanya titik di dalam batas AoI; kelas peta = piksel di pusat lingkaran",
    f"Model {TH} = sampel latih {lama} (opsi gabungan) + konsensus DW {TH} + titik latih {TH} (porsi "
    f"{GABUNGAN_PORSI_POLIGON:.0%} per kelas); RF {M0['model'].n_estimators} pohon, parameter sama dengan model_rf.joblib",
    "Peta lama = peta tahun ini dari model bersama (sebelum model khusus), dinilai pada titik uji yang sama",
    "Titik digitasi dipilih penafsir (bukan sampel acak) -> akurasi indikatif; angka resmi dari survei lapangan",
]})
with pd.ExcelWriter(HASIL / f"akurasi_titik_{TH}.xlsx") as w:
    ringkas.to_excel(w, sheet_name="Ringkasan")
    matriks.to_excel(w, sheet_name="Confusion_Matrix")
    U.drop(columns="geometry").to_excel(w, sheet_name="Titik_uji", index=False)
    catatan.to_excel(w, sheet_name="Catatan", index=False)
pd.set_option("display.width", 250)
print(ringkas.to_string()); print(matriks.to_string())
