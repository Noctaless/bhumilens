"""
=====================================================================================
02_LATIH_RF.PY — MELATIH RANDOM FOREST + VALIDASI SILANG PER POLIGON
=====================================================================================
Apa yang dilakukan?
    1. Memilih jumlah pohon dari kurva galat OOB (out-of-bag) 50..500 pohon:
       diambil jumlah terkecil yang galatnya sudah mendatar (selisih <= 0,1% dari
       galat terendah). Menambah pohon tidak membuat overfit, hanya memperlambat.
    2. Validasi silang 5 lipatan yang DIKELOMPOKKAN PER POLIGON (StratifiedGroupKFold):
       semua piksel dari satu poligon selalu berada di lipatan yang sama, sehingga
       model diuji pada poligon yang belum pernah dilihatnya. Tanpa ini, piksel
       tetangga yang mirip ikut menjadi data latih & uji -> akurasi semu ~99%.
    3. Melatih model final dengan SEMUA sampel (semua tahun digabung -> satu model
       yang sama untuk semua tahun, sehingga perbedaan peta antartahun bukan akibat
       model yang berbeda). Syarat: citra semua tahun diproses dengan cara yang sama.

Catatan: akurasi di sini adalah akurasi DATA LATIH (poligon dipilih manusia, tidak
acak). Akurasi resmi peta dihitung dari titik uji acak di 05_uji_akurasi.py.

Output (folder output/):
    kurva_oob.csv, akurasi_cross_validation.xlsx, feature_importance.csv,
    model_rf.joblib (model + daftar fitur + pengaturan)
Cara  : python src/02_latih_rf.py
=====================================================================================
"""
from config import *
import numpy as np, pandas as pd, joblib, datetime
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import StratifiedGroupKFold
from features import nama_fitur
from accuracy import report, save_report

S = pd.read_csv(PROSES / "sampel_latih.csv", dtype={"id_poligon": str})
NAMA = nama_fitur()
X, Y = S[NAMA].values, S["kelas"].values
G = S["id_poligon"].values                              # kelompok = poligon (lokasi yang sama lintas tahun ber-id sama)
labels = [k for k in CLASSES if k in set(Y)]
print("piksel latih:", len(Y), pd.Series(Y).value_counts().sort_index().to_dict())

# =============================================================================
# BAGIAN 1: Kurva galat OOB -> jumlah pohon
# -----------------------------------------------------------------------------
# OOB = setiap pohon hanya melihat sebagian data (bootstrap); sisanya dipakai menguji
# pohon itu. warm_start=True = pohon ditambahkan bertahap tanpa melatih ulang dari nol.
# Catatan: OOB dihitung per piksel sehingga nilainya optimistis, tetapi cukup untuk
# melihat di jumlah pohon berapa galat berhenti turun.
# =============================================================================
rf = RandomForestClassifier(warm_start=True, oob_score=True, **RF_PARAM)
kurva = []
for n in KANDIDAT_POHON:
    rf.set_params(n_estimators=n).fit(X, Y)
    kurva.append({"n_pohon": n, "galat_oob": 1 - rf.oob_score_})
kurva = pd.DataFrame(kurva)
kurva.to_csv(PROSES / "kurva_oob.csv", index=False)
print(kurva.to_string(index=False))
if N_POHON == "auto":
    n_pohon = int(kurva.loc[kurva.galat_oob <= kurva.galat_oob.min() + 0.001, "n_pohon"].min())
else:
    n_pohon = int(N_POHON)
print("jumlah pohon dipakai:", n_pohon)
mk = lambda: RandomForestClassifier(n_estimators=n_pohon, **RF_PARAM)

# =============================================================================
# BAGIAN 2: Validasi silang per poligon (StratifiedGroupKFold)
# -----------------------------------------------------------------------------
# "Stratified" = proporsi kelas di tiap lipatan dijaga mirip; "Group" = satu poligon
# tidak terbelah ke dua lipatan. Setiap piksel mendapat satu tebakan dari model yang
# tidak pernah melihat poligonnya (oof = out-of-fold).
# =============================================================================
n_grup_min = S.groupby("kelas")["id_poligon"].nunique().min()
n_fold = min(N_FOLD, int(n_grup_min))
if n_fold < N_FOLD:
    print(f"[PERINGATAN] ada kelas dengan {n_grup_min} poligon saja -> lipatan dikurangi menjadi {n_fold}")
oof = np.zeros_like(Y)
for tr, te in StratifiedGroupKFold(n_splits=n_fold, shuffle=True, random_state=0).split(X, Y, groups=G):
    oof[te] = mk().fit(X[tr], Y[tr]).predict(X[te])
cm, per, summ = report(Y, oof, labels, CLASSES)
summ |= {"n_pohon": n_pohon, "n_lipatan": n_fold, "n_poligon": int(pd.Series(G).nunique())}
if SUMBER_SAMPEL == "aturan":
    # Label dibuat aturan pada fitur yang sama -> angka ini = konsistensi terhadap aturan, BUKAN akurasi peta.
    summ |= {"catatan": "opsi aturan: kelompok = blok 1 km; angka = konsistensi terhadap aturan, bukan akurasi peta (pakai 05)"}
elif SUMBER_SAMPEL in ("konsensus", "gabungan"):
    summ |= {"catatan": f"opsi {SUMBER_SAMPEL}: kelompok = blok 1 km / poligon; angka = kecocokan dengan label sampel latih, bukan akurasi peta (pakai 05/06)"}
print(summ); print(per.to_string(index=False))
sheets = {"Ringkasan": pd.DataFrame([summ]).T.rename(columns={0: "nilai"}), "Confusion_Matrix": cm,
          "PA_UA_per_kelas": per.set_index("kode")}
# Akurasi per tahun (apakah model sama baiknya untuk 2016 dan 2021?)
for th in sorted(S.tahun.unique()):
    m = S.tahun.values == th
    sheets[f"Ringkasan_{th}"] = pd.DataFrame([report(Y[m], oof[m], labels, CLASSES)[2]]).T.rename(columns={0: "nilai"})
save_report(str(PROSES / "akurasi_cross_validation"), sheets)

# =============================================================================
# BAGIAN 3: Model final & feature importance
# =============================================================================
rf = mk().fit(X, Y)
imp = pd.Series(rf.feature_importances_, NAMA).sort_values(ascending=False)
imp.round(4).to_csv(PROSES / "feature_importance.csv", header=["importance"])
print(imp.head(10).round(4).to_string())
joblib.dump({"model": rf, "fitur": NAMA, "kelas": CLASSES, "band": BAND, "musim": list(next(iter(CITRA.values()))),
             "skala": (SKALA, OFFSET), "n_pohon": n_pohon, "dibuat": datetime.datetime.now().isoformat(timespec="seconds")},
            PROSES / "model_rf.joblib")
print("model tersimpan:", PROSES / "model_rf.joblib")
