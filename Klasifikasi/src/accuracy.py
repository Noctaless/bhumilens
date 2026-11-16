"""
=====================================================================================
ACCURACY.PY — RUMUS UJI AKURASI
=====================================================================================
Dua jenis perhitungan:

A. Akurasi sederhana (tanpa bobot) — dipakai untuk validasi silang data latih:
     Matriks konfusi, Overall Accuracy (OA), Cohen's Kappa, Producer's & User's Accuracy.

B. Akurasi & luas terkoreksi berbasis desain sampel terstratifikasi
   (Olofsson dkk. 2014; Stehman 2014) — dipakai untuk titik uji yang dilabeli pelabel:
     - Setiap titik diberi bobot sesuai luas strata asalnya, sehingga strata kecil yang
       sengaja diberi titik banyak (mis. "Berubah", Badan Air) tidak membuat OA bias.
     - Hasil: OA, UA, PA beserta selang kepercayaan 95%, matriks galat dalam proporsi
       luas, dan LUAS TERKOREKSI tiap kelas (ha ± 95%).
     - Rumus berlaku untuk strata apa pun (strata tidak harus sama dengan kelas peta),
       sehingga titik yang sama bisa dipakai menilai peta 2016 maupun 2021.

Dipakai oleh: 02_latih_rf.py, 05_uji_akurasi.py.
=====================================================================================
"""
import numpy as np, pandas as pd

Z95 = 1.96        # pengali selang kepercayaan 95%


# =============================================================================
# BAGIAN 1: Akurasi sederhana
# =============================================================================
def confusion(y_true, y_pred, labels):
    idx = {l: i for i, l in enumerate(labels)}
    unknown = (set(np.unique(y_true)) | set(np.unique(y_pred))) - set(idx)
    if unknown:
        raise ValueError(f"Kode kelas {sorted(unknown)} tidak ada di daftar labels {labels}")
    m = np.zeros((len(labels), len(labels)), np.int64)
    to_i = np.vectorize(idx.get, otypes=[np.int64])
    np.add.at(m, (to_i(y_true), to_i(y_pred)), 1)
    return m  # baris = referensi, kolom = prediksi


def kappa(m):
    n = m.sum()
    po = np.trace(m) / n
    pe = (m.sum(0) * m.sum(1)).sum() / n ** 2
    return (po - pe) / (1 - pe) if pe < 1 else 1.0


def report(y_true, y_pred, labels, names):
    """Kembalikan (df_matriks, df_per_kelas, dict_ringkasan)."""
    m = confusion(np.asarray(y_true), np.asarray(y_pred), labels)
    with np.errstate(divide="ignore", invalid="ignore"):
        pa = np.diag(m) / m.sum(1)
        ua = np.diag(m) / m.sum(0)
    nm = [names[l] for l in labels]
    cm = pd.DataFrame(m, index=[f"Ref: {n}" for n in nm], columns=[f"Pred: {n}" for n in nm])
    per = pd.DataFrame({"kode": labels, "kelas": nm, "n_referensi": m.sum(1), "n_prediksi": m.sum(0),
                        "Producer_Accuracy_%": pa * 100, "User_Accuracy_%": ua * 100}).round(2)
    summ = {"Overall_Accuracy_%": round(float(np.trace(m) / m.sum() * 100), 2),
            "Cohen_Kappa": round(float(kappa(m)), 4), "n_sampel": int(m.sum())}
    return cm, per, summ


# =============================================================================
# BAGIAN 2: Penduga terstratifikasi (Stehman 2014)
# -----------------------------------------------------------------------------
# Untuk variabel y per titik (mis. 1 = peta benar, 0 = salah):
#   rata-rata populasi  = Σ W_h · ȳ_h
#   ragam               = Σ W_h² · (1 − n_h/N_h) · s²_h / n_h
# W_h = proporsi luas strata h, n_h = jumlah titik di strata h, N_h = jumlah piksel strata h.
# Untuk rasio (UA, PA) dipakai penduga rasio: R = Σ W_h ȳ_h / Σ W_h x̄_h.
# =============================================================================
def _stats_strata(strata, info):
    """info: DataFrame index strata, kolom W (proporsi luas) & N (jumlah piksel)."""
    hs = [h for h in info.index if (strata == h).any()]
    return hs, {h: strata == h for h in hs}


def _mean_var(y, strata, info):
    hs, sel = _stats_strata(strata, info)
    est = var = 0.0
    for h in hs:
        yh = y[sel[h]]; n = len(yh); W = info.at[h, "W"]; N = info.at[h, "N"]
        est += W * yh.mean()
        if n > 1:
            var += W ** 2 * (1 - n / N) * yh.var(ddof=1) / n
    return est, var


def _ratio_var(y, x, strata, info):
    hs, sel = _stats_strata(strata, info)
    Y = sum(info.at[h, "W"] * y[sel[h]].mean() for h in hs)
    X = sum(info.at[h, "W"] * x[sel[h]].mean() for h in hs)
    if X == 0:
        return np.nan, np.nan
    R = Y / X
    var = 0.0
    for h in hs:
        yh, xh = y[sel[h]], x[sel[h]]; n = len(yh); W = info.at[h, "W"]; N = info.at[h, "N"]
        if n > 1:
            sxy = np.cov(yh, xh, ddof=1)[0, 1]
            var += W ** 2 * (1 - n / N) * (yh.var(ddof=1) + R ** 2 * xh.var(ddof=1) - 2 * R * sxy) / n
    return R, var / X ** 2


def akurasi_terstratifikasi(peta, ref, strata, info, labels, names, total_ha):
    """peta, ref, strata: array per titik. info: DataFrame per strata (W, N).
    Kembalikan (ringkasan, tabel_per_kelas, matriks_proporsi_luas)."""
    peta, ref, strata = map(np.asarray, (peta, ref, strata))
    oa, v_oa = _mean_var((peta == ref).astype(float), strata, info)
    rows = []
    for k in labels:
        benar = ((peta == k) & (ref == k)).astype(float)
        ua, v_ua = _ratio_var(benar, (peta == k).astype(float), strata, info)
        pa, v_pa = _ratio_var(benar, (ref == k).astype(float), strata, info)
        p, v_p = _mean_var((ref == k).astype(float), strata, info)
        rows.append({"kode": k, "kelas": names[k],
                     "User_Accuracy_%": ua * 100, "UA_CI95_%": Z95 * np.sqrt(v_ua) * 100,
                     "Producer_Accuracy_%": pa * 100, "PA_CI95_%": Z95 * np.sqrt(v_pa) * 100,
                     "luas_terkoreksi_ha": p * total_ha, "luas_CI95_ha": Z95 * np.sqrt(v_p) * total_ha})
    per = pd.DataFrame(rows).round(2)
    mat = pd.DataFrame([[(_mean_var(((peta == i) & (ref == j)).astype(float), strata, info)[0])
                         for j in labels] for i in labels],
                       index=[f"Peta: {names[i]}" for i in labels],
                       columns=[f"Ref: {names[j]}" for j in labels]).round(5)
    summ = {"Overall_Accuracy_terstratifikasi_%": round(float(oa * 100), 2),
            "OA_CI95_%": round(float(Z95 * np.sqrt(v_oa) * 100), 2), "n_titik": int(len(ref))}
    return summ, per, mat


# =============================================================================
# BAGIAN 3: Simpan laporan ke Excel (.xlsx, satu sheet per tabel)
# =============================================================================
def save_report(path_prefix, sheets):
    with pd.ExcelWriter(f"{path_prefix}.xlsx") as w:
        for name, df in sheets.items():
            df.to_excel(w, sheet_name=name[:31])
