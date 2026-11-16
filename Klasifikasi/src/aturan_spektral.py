"""
=====================================================================================
ATURAN_SPEKTRAL.PY — ATURAN "KALAU-MAKA" UNTUK MENCARI PIKSEL YANG PASTI (opsi "aturan")
=====================================================================================
Apa isinya?
    Pengganti poligon digitasi: piksel yang SANGAT meyakinkan diberi label otomatis
    dari karakteristik band/indeks komposit median kemarau/hujan, lalu dipakai
    melatih Random Forest (01b -> 02). Aturan sengaja ketat. Piksel yang lolos >1
    aturan dianggap ragu (0) dan dibuang.

    Skema 4 kelas (2026-10-07): sawah digabung dengan vegetasi/lahan terbuka, jadi
    kelas 4 = gabungan aturan sawah + semak/rumput/tegalan + tanah/pasir.
    Bila DEM ada, lereng/elevasi dipakai sebagai syarat tambahan (sawah hijau mirip
    hutan secara spektral -> hutan hanya diambil di lereng/dataran tinggi).

    Catatan kejujuran metode: karena RF belajar dari label buatan aturan pada fitur
    yang sama, akurasi validasi silang di 02 hanya mengukur "konsistensi terhadap
    aturan", BUKAN akurasi peta. Akurasi peta = titik uji (04 -> 05).

    Semua ambang reflektan/indeks berlaku untuk S2 L1C (TOA) komposit GEE. Ambang
    disetel 2026-10-06 dari citra 2023; perlu dicek ulang pada citra 2016/2021
    (tools/cek_indeks_landmark.py), terutama 2016 hujan yang pengamatannya jarang.

Dipakai oleh: 01b_sampel_otomatis.py.
=====================================================================================
"""
import numpy as np

# =============================================================================
# BAGIAN 1: Ambang (ubah di sini)
# =============================================================================
AMBANG = {
    # --- 1 Badan Air
    "air_ndvi_maks": 0.05, "air_mndwi_min": 0.15,          # kedua musim
    # --- 2 Lahan Terbangun
    "bgn_ndbi_min": 0.0, "bgn_ndvi_maks": 0.25, "bgn_mndwi_maks": -0.05, "bgn_tekstur_min": 0.008,
    # --- 3 Vegetasi Tertutup
    "veg_ndvi_min": 0.62, "veg_ndbi_maks": -0.33, "veg_swir1_maks": 0.15, "veg_tekstur_maks": 0.04,
    "veg_lereng_min": 15.0, "veg_elevasi_min": 700.0,       # bila DEM ada: lereng >= ATAU elevasi >=
    # Lereng 12-15 derajat sengaja jadi "zona ragu" (bukan sampel sawah maupun hutan berdasar lereng).
    # --- 4 Sawah & Vegetasi/Lahan Terbuka: (a) sawah, (b) tanah/pasir, (c) semak/rumput/tegalan
    "swh_rentang_ndvi_min": 0.15, "swh_mndwi_maks_min": -0.15, "swh_ndvi_maks_min": 0.50,
    "swh_lereng_maks": 12.0,
    "tnh_ndvi_maks": 0.20, "tnh_tekstur_maks": 0.004, "tnh_bsi_min": -0.05,
    "smk_ndvi_km": (0.30, 0.55), "smk_ndvi_hj": (0.30, 0.60), "smk_ndbi_km": (-0.25, -0.05), "smk_mndwi_maks": -0.25,
}


# =============================================================================
# BAGIAN 2: Aturan
# -----------------------------------------------------------------------------
# d = dict nama fitur -> array 2D (nama sesuai features.nama_fitur()).
# Tanda & = DAN, | = ATAU, ~ = BUKAN. Hasil: uint8 0..4 (0 = ragu / tidak lolos).
# =============================================================================
def label_aturan(d, A=None):
    A = A or AMBANG
    musim = sorted({k.split("_")[0] for k in d if k.endswith("_NDVI") and not k.startswith("antarmusim")})
    m0 = "kemarau" if "kemarau" in musim else musim[0]
    g = lambda nama: np.stack([d[f"{m}_{nama}"] for m in musim])          # semua musim
    ndvi, mndwi, ndbi = g("NDVI"), g("MNDWI"), g("NDBI")
    tekstur = d[f"{m0}_std_bright_5"]
    dem = "lereng" in d
    within = lambda x, ab: (x > ab[0]) & (x < ab[1])

    air = (ndvi.max(0) < A["air_ndvi_maks"]) & (mndwi.min(0) > A["air_mndwi_min"])
    bgn = ((ndbi.min(0) > A["bgn_ndbi_min"]) & (ndvi.max(0) < A["bgn_ndvi_maks"])
           & (mndwi.max(0) < A["bgn_mndwi_maks"]) & (tekstur > A["bgn_tekstur_min"]))
    veg = ((ndvi.min(0) > A["veg_ndvi_min"]) & (ndbi.max(0) < A["veg_ndbi_maks"])
           & (d[f"{m0}_swir1"] < A["veg_swir1_maks"]) & (d[f"{m0}_std_veg_5"] < A["veg_tekstur_maks"]))
    if dem:
        veg &= (d["lereng"] >= A["veg_lereng_min"]) | (d["elevasi"] >= A["veg_elevasi_min"])

    # Kelas 4 (a) sawah: naik-turun kehijauan antarmusim + jejak genangan (butuh >= 2 musim)
    if "antarmusim_rentang_NDVI" in d:
        swh = ((d["antarmusim_rentang_NDVI"] > A["swh_rentang_ndvi_min"])
               & (d["antarmusim_maks_MNDWI"] > A["swh_mndwi_maks_min"]) & (ndvi.max(0) > A["swh_ndvi_maks_min"]))
        if dem:
            swh &= d["lereng"] < A["swh_lereng_maks"]
    else:
        swh = np.zeros_like(air)
    # Kelas 4 (b) tanah terbuka/pasir
    tanah = ((ndvi.max(0) < A["tnh_ndvi_maks"]) & (mndwi.max(0) < A["bgn_mndwi_maks"])
             & (tekstur < A["tnh_tekstur_maks"]) & (d[f"{m0}_BSI"] > A["tnh_bsi_min"]))
    # Kelas 4 (c) semak/rumput/tegalan
    semak = (within(d["kemarau_NDVI"], A["smk_ndvi_km"]) & within(d["hujan_NDVI"], A["smk_ndvi_hj"])
             & within(d["kemarau_NDBI"], A["smk_ndbi_km"]) & (mndwi.max(0) < A["smk_mndwi_maks"])
             if {"kemarau", "hujan"} <= set(musim) else np.zeros_like(air))

    # =========================================================================
    # BAGIAN 3: Gabungkan; piksel yang lolos lebih dari satu aturan = ragu (0)
    # =========================================================================
    st = np.stack([air, bgn, veg, swh | tanah | semak])
    out = (st.argmax(0) + 1).astype(np.uint8)
    out[st.sum(0) != 1] = 0
    return out
