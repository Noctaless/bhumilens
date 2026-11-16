"""
=====================================================================================
05_UJI_AKURASI.PY — AKURASI PETA DARI TITIK UJI YANG SUDAH DILABELI OPERATOR
=====================================================================================
Apa yang dilakukan?
    1. Membaca titik uji terlabel (config.TITIK_UJI; kolom label_<tahun>).
       Label 0 atau kosong = "tidak dapat ditentukan" -> tidak dihitung (dilaporkan).
    2. Mengambil kelas peta di setiap titik untuk setiap tahun.
    3. Menghitung:
       a. Akurasi sederhana (matriks konfusi, OA, Kappa, PA, UA) — mudah dibandingkan
          dengan laporan lama.
       b. Bila kunci desain dari 04_desain_titik_uji.py tersedia: akurasi & LUAS
          TERKOREKSI berbobot luas strata, lengkap dengan selang kepercayaan 95%
          (Olofsson dkk. 2014). Inilah angka yang layak dilaporkan resmi.

Output: output/akurasi_titik_uji_<tahun>.xlsx (+ .csv)
Cara  : python src/05_uji_akurasi.py
=====================================================================================
"""
from config import *
import numpy as np, pandas as pd, geopandas as gpd
import rasterio
from accuracy import report, akurasi_terstratifikasi, save_report

t = gpd.read_file(TITIK_UJI)
kunci_f = PROSES / "titik_uji" / "titik_uji_kunci_desain.csv"
strata_f = PROSES / "titik_uji" / "strata_luas.csv"
pakai_desain = kunci_f.exists() and strata_f.exists()
if pakai_desain:
    kunci = pd.read_csv(kunci_f)[["id", "strata"]]
    info = pd.read_csv(strata_f, index_col="strata").rename(columns={"N_piksel": "N"})
    t = t.merge(kunci, on="id", how="left")
    if t.strata.isna().any():
        print(f"[PERINGATAN] {t.strata.isna().sum()} titik tidak ada di kunci desain -> dibuang dari perhitungan berbobot")
else:
    print("[PERINGATAN] kunci desain tidak ditemukan -> hanya akurasi sederhana (tidak berbobot luas)")

labels = list(CLASSES)
for th in tahun_list():
    kol, peta_f = f"label_{th}", peta_kelas(th)
    if kol not in t.columns or not peta_f.exists():
        print(f"{th}: dilewati (kolom {kol} atau peta belum ada)")
        continue
    with rasterio.open(peta_f) as ds:
        pts = t.to_crs(ds.crs)
        t[f"peta_{th}"] = [v[0] for v in ds.sample(zip(pts.geometry.x, pts.geometry.y))]
        total_ha = luas_ha(ds.read(1) > 0, luas_piksel_ha_baris(ds))

    # =========================================================================
    # BAGIAN 1: Saring titik yang bisa dinilai
    # =========================================================================
    lab = pd.to_numeric(t[kol], errors="coerce")
    ok = lab.isin(labels) & t[f"peta_{th}"].isin(labels)
    print(f"\n{th}: {ok.sum()} titik dinilai, {(lab == 0).sum()} 'tidak dapat ditentukan', "
          f"{lab.isna().sum()} belum dilabeli, {(~t[f'peta_{th}'].isin(labels)).sum()} di luar peta")
    ref, prd = lab[ok].astype(int).values, t.loc[ok, f"peta_{th}"].astype(int).values

    # =========================================================================
    # BAGIAN 2: Akurasi sederhana
    # =========================================================================
    cm, per, summ = report(ref, prd, labels, CLASSES)
    print(summ); print(per.to_string(index=False))
    sheets = {"Ringkasan": pd.DataFrame([summ]).T.rename(columns={0: "nilai"}), "Confusion_Matrix": cm,
              "PA_UA_per_kelas": per.set_index("kode")}

    # =========================================================================
    # BAGIAN 3: Akurasi & luas terkoreksi (berbobot strata)
    # =========================================================================
    if pakai_desain:
        okd = ok & t.strata.notna()
        s2, per2, mat = akurasi_terstratifikasi(t.loc[okd, f"peta_{th}"].astype(int).values,
                                                lab[okd].astype(int).values, t.loc[okd, "strata"].astype(int).values,
                                                info, labels, CLASSES, total_ha)
        with rasterio.open(peta_f) as ds:
            area = luas_piksel_ha_baris(ds); a = ds.read(1)
            per2.insert(per2.columns.get_loc("luas_terkoreksi_ha"), "luas_peta_ha",
                        [round(luas_ha(a == k, area), 1) for k in labels])
        print(s2); print(per2.to_string(index=False))
        sheets |= {"Ringkasan_Berbobot": pd.DataFrame([s2]).T.rename(columns={0: "nilai"}),
                   "Per_Kelas_Berbobot": per2.set_index("kode"), "Error_Matrix_Area_Proportion": mat}
    save_report(str(HASIL / f"akurasi_titik_uji_{th}"), sheets)
