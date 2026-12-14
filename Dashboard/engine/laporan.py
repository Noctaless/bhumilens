"""
=====================================================================================
LAPORAN.PY — LAPORAN HASIL PROYEK (PDF & EXCEL) UNTUK DIUNDUH DARI DASHBOARD
=====================================================================================
Menyusun laporan dari berkas hasil proyek yang sudah ada (tidak menghitung ulang apa pun):
  - klasifikasi : luas tutupan lahan, luas per wilayah, matriks perubahan, peta, akurasi poligon uji
                  (confusion matrix, OA, Kappa, PA/UA), cross validation model, kesesuaian WorldCover,
                  pemeriksaan mutu, uji akurasi titik / verifikasi lapangan (langkah 7)
  - proyeksi    : pengaturan, luas per skenario, alih fungsi LP2B/LBS, rekap wilayah & kecamatan,
                  validasi model (FoM, Kappa simulasi, AUC), faktor pendorong, laju Markov, penghambat, peta
  - lengkap     : keduanya
Setiap tabel diberi penjelasan cara membacanya. Bahasa: "id" (Indonesia) atau "en" (English).
Keluaran disimpan di output/laporan/ lalu dikirim server sebagai unduhan.

Cara cek dari baris perintah (folder Dashboard):
    jalankan.bat engine\\laporan.py <folder_proyek> [klasifikasi|proyeksi|lengkap] [pdf|xlsx] [id|en]
=====================================================================================
"""
import json, sys, tempfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
import pandas as pd
import rasterio

from proyek import Proyek

KELAS = {1: ("Badan Air", "Water"), 2: ("Lahan Terbangun", "Built-up Land"), 3: ("Vegetasi Tertutup", "Closed Vegetation"),
         4: ("Sawah & Vegetasi/Lahan Terbuka", "Paddy & Open Vegetation/Land")}
NAMA_ID = {v[0]: k for k, v in KELAS.items()}
WARNA = {1: "#3987e5", 2: "#e66767", 3: "#1f9a1f", 4: "#e6a300"}   # sama dengan dashboard
MAKS_BARIS_PDF = 40


# =============================================================================
# BAGIAN 1: Penampung isi laporan (dipakai bersama oleh PDF dan Excel)
# -----------------------------------------------------------------------------
# Blok: ("h1", judul) | ("h2", judul) | ("p", teks) | ("info", teks) |
#       ("tabel", judul, DataFrame, penjelasan, desimal{kolom: n}, nama_sheet) | ("gambar", path, judul)
# =============================================================================
class Laporan:
    def __init__(self, p, bagian, bahasa):
        self.p, self.bagian, self.en = p, bagian, bahasa == "en"
        self.blok, self.ringkas, self.tmp = [], [], Path(tempfile.mkdtemp(prefix="bhumi_lap_"))
        self.no_h1 = self.no_h2 = 0

    def t(self, id_, en):
        return en if self.en else id_

    def kelas(self, k):
        return KELAS[int(k)][1 if self.en else 0]

    def angka(self, v, d=1):
        if v is None or (isinstance(v, float) and not np.isfinite(v)):
            return "–"
        if abs(v) < 0.5 * 10 ** -d:
            v = 0.0                                      # hindari "-0,000"
        s = f"{v:,.{d}f}"
        return s if self.en else s.replace(",", "§").replace(".", ",").replace("§", ".")

    def ci(self, s):
        """'93.3-98.9' -> '93,3–98,9' (format bahasa)."""
        s = str(s or "–").replace("-", "–")
        return s if self.en else s.replace(".", ",")

    def h1(self, teks):
        self.no_h1 += 1
        self.blok.append(("h1", f"{self.no_h1}. {teks}"))
        self.no_h2 = 0

    def h2(self, teks):
        self.no_h2 += 1
        self.blok.append(("h2", f"{self.no_h1}.{self.no_h2} {teks}"))

    def p_(self, teks):
        self.blok.append(("p", teks))

    def info(self, teks):
        self.blok.append(("info", teks))

    def tabel(self, judul, df, penjelasan="", desimal=None, sheet=None):
        if df is None or not len(df):
            return
        self.blok.append(("tabel", judul, df.reset_index(drop=True), penjelasan, desimal or {}, sheet or judul))

    def gambar(self, path, judul):
        if path and Path(path).exists():
            self.blok.append(("gambar", str(path), judul))


def _json(f):
    try:
        return json.loads(Path(f).read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return None


def _xl(f, sheet, **kw):
    try:
        return pd.read_excel(f, sheet_name=sheet, **kw)
    except (FileNotFoundError, ValueError):
        return None


def _salah_terbesar(M, L):
    """Kebingungan terbesar di luar diagonal (baris = acuan, kolom = peta) -> kalimat."""
    M = np.asarray(M, float)
    if M.sum() == 0:
        return ""
    D = M.copy()
    np.fill_diagonal(D, 0)
    if D.max() <= 0:
        return L.t("Tidak ada sampel uji yang salah kelas.", "No test sample was misclassified.")
    i, j = np.unravel_index(D.argmax(), D.shape)
    porsi = 100 * D[i, j] / max(M[i].sum(), 1e-9)
    return L.t(f"Kesalahan terbesar: acuan {L.kelas(i + 1)} yang terpetakan sebagai {L.kelas(j + 1)} "
               f"({L.angka(porsi, 1)}% dari acuan {L.kelas(i + 1)}).",
               f"Largest error: reference {L.kelas(i + 1)} mapped as {L.kelas(j + 1)} "
               f"({L.angka(porsi, 1)}% of reference {L.kelas(i + 1)}).")


def _matriks_df(M, L, kode=(1, 2, 3, 4), label_baris=None, label_kolom=None):
    M = np.asarray(M, float)
    lb = label_baris or L.t("Acuan \\ Peta", "Reference \\ Map")
    df = pd.DataFrame(M, columns=[L.kelas(k) for k in kode])
    df.insert(0, lb, [L.kelas(k) for k in kode])
    df[L.t("Total acuan", "Reference total")] = M.sum(1)
    df[L.t("PA (%)", "PA (%)")] = [100 * M[i, i] / M[i].sum() if M[i].sum() else np.nan for i in range(len(kode))]
    tot = [L.t("Total peta", "Map total"), *M.sum(0), M.sum(), np.nan]
    ua = [L.t("UA (%)", "UA (%)"), *[100 * M[i, i] / M[:, i].sum() if M[:, i].sum() else np.nan for i in range(len(kode))], np.nan, np.nan]
    df.loc[len(df)] = tot
    df.loc[len(df)] = ua
    return df


# =============================================================================
# BAGIAN 2: Peta & grafik (matplotlib -> PNG)
# =============================================================================
def _baca_kecil(path, maks=1400):
    with rasterio.open(path) as s:
        f = max(1, int(np.ceil(max(s.height, s.width) / maks)))
        a = s.read(1, out_shape=(max(1, s.height // f), max(1, s.width // f)))
        return a, s.bounds, s.crs


def _plt():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    return plt


def _batas(ax, p, crs):
    try:
        import geopandas as gpd
        gpd.read_file(p.batas).to_crs(crs).boundary.plot(ax=ax, color="#222", linewidth=0.5)
    except Exception:
        pass


def peta_klasifikasi(L, th):
    f = L.p.output / "1_hasil" / f"klasifikasi_{th}.tif"
    if not f.exists():
        return None
    plt = _plt()
    from matplotlib.patches import Patch
    a, b, crs = _baca_kecil(f)
    rgba = np.ones(a.shape + (4,))
    for k, w in WARNA.items():
        h = w.lstrip("#")
        rgba[a == k, :3] = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    rgba[a == 0, 3] = 0
    fig, ax = plt.subplots(figsize=(7.5, 6.2), dpi=150)
    ax.imshow(rgba, extent=(b.left, b.right, b.bottom, b.top), interpolation="nearest")
    _batas(ax, L.p, crs)
    ax.set_axis_off()
    ax.legend(handles=[Patch(color=WARNA[k], label=L.kelas(k)) for k in KELAS], loc="lower center",
              bbox_to_anchor=(0.5, -0.12), ncol=2, frameon=False, fontsize=8)
    ax.set_title(L.t(f"Peta tutupan lahan {th}", f"Land cover map {th}"), fontsize=11)
    out = L.tmp / f"peta_{th}.png"
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)
    return out


def peta_proyeksi(L, folder, algo, skenario, akhir):
    f = folder / f"tahun_jadi_terbangun_{algo}_{skenario}.tif"
    dasar = L.p.output / "1_hasil" / f"klasifikasi_{akhir}.tif"
    if not f.exists() or not dasar.exists():
        return None
    plt = _plt()
    from matplotlib.patches import Patch
    a, b, crs = _baca_kecil(dasar)
    y, *_ = _baca_kecil(f)
    y = y[:a.shape[0], :a.shape[1]]
    rgba = np.ones(a.shape + (4,))
    rgba[a > 0, :3] = 0.93
    rgba[a == 2, :3] = 0.45
    rgba[a == 0, 3] = 0
    thn = sorted(int(v) for v in np.unique(y) if v > 0)
    pal = ["#f59e0b", "#d946ef", "#0ea5e9", "#22c55e"]
    for i, v in enumerate(thn):
        h = pal[i % len(pal)].lstrip("#")
        rgba[y == v, :3] = [int(h[j:j + 2], 16) / 255 for j in (0, 2, 4)]
        rgba[y == v, 3] = 1
    fig, ax = plt.subplots(figsize=(7.5, 6.2), dpi=150)
    ax.imshow(rgba, extent=(b.left, b.right, b.bottom, b.top), interpolation="nearest")
    _batas(ax, L.p, crs)
    ax.set_axis_off()
    leg = [Patch(color="#737373", label=L.t(f"Terbangun {akhir} (peta)", f"Built-up {akhir} (map)"))]
    leg += [Patch(color=pal[i % len(pal)], label=L.t(f"Terbangun baru s.d. {v}", f"New built-up by {v}")) for i, v in enumerate(thn)]
    ax.legend(handles=leg, loc="lower center", bbox_to_anchor=(0.5, -0.12), ncol=2, frameon=False, fontsize=8)
    ax.set_title(L.t(f"Proyeksi lahan terbangun, skenario {skenario}", f"Built-up projection, {skenario} scenario"), fontsize=11)
    out = L.tmp / f"proyeksi_{skenario}.png"
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)
    return out


def grafik_luas(L, luas):
    """luas: {tahun: {kode: ha}} -> batang berkelompok per kelas."""
    plt = _plt()
    th = list(luas)
    fig, ax = plt.subplots(figsize=(7.5, 3.4), dpi=150)
    lebar = 0.8 / max(len(th), 1)
    x = np.arange(4)
    abu = ["#9ca3af", "#4b5563", "#111827", "#6b7280"]
    for i, t in enumerate(th):
        ax.bar(x + i * lebar - 0.4 + lebar / 2, [luas[t].get(k, 0) for k in KELAS], lebar,
               label=str(t), color=abu[i % len(abu)], edgecolor="white")
    import textwrap
    ax.set_xticks(x, [textwrap.fill(L.kelas(k), 18) for k in KELAS], fontsize=8)
    ax.set_ylabel("ha", fontsize=8)
    ax.tick_params(axis="y", labelsize=8)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(fontsize=8, frameon=False)
    ax.yaxis.set_major_formatter(lambda v, _: L.angka(v, 0))
    out = L.tmp / "grafik_luas.png"
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)
    return out


def grafik_terbangun(L, seri):
    """seri: {label skenario: [(tahun, ha), ...]} -> garis luas terbangun."""
    plt = _plt()
    fig, ax = plt.subplots(figsize=(7.5, 3.2), dpi=150)
    for (nama, titik), w in zip(seri.items(), ["#e66767", "#3987e5", "#1f9a1f"]):
        ax.plot([a for a, _ in titik], [b for _, b in titik], marker="o", color=w, label=nama)
    ax.set_ylabel("ha", fontsize=8)
    ax.tick_params(labelsize=8)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(fontsize=8, frameon=False)
    ax.yaxis.set_major_formatter(lambda v, _: L.angka(v, 0))
    ax.set_title(L.t("Luas lahan terbangun", "Built-up area"), fontsize=10)
    out = L.tmp / "grafik_terbangun.png"
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)
    return out


# =============================================================================
# BAGIAN 3: Isi bagian klasifikasi
# =============================================================================
def isi_klasifikasi(L):
    p, H = L.p, L.p.output / "1_hasil"
    f = H / "luas_tutupan_lahan.xlsx"
    Lh = _xl(f, "Luas_ha", index_col=0)
    if Lh is None:
        L.h1(L.t("Klasifikasi tutupan lahan", "Land cover classification"))
        L.info(L.t("Klasifikasi belum dijalankan pada proyek ini.", "Classification has not been run for this project."))
        return
    th = [int(c) for c in Lh.columns if not str(c).endswith("(%)")]
    luas = {t: {k: float(Lh.loc[KELAS[k][0], t]) for k in KELAS if KELAS[k][0] in Lh.index} for t in th}

    # ---------------------------------------------------------------- luas
    L.h1(L.t("Luas tutupan lahan", "Land cover area"))
    L.p_(L.t("Luas dihitung dari peta klasifikasi di dalam batas wilayah kajian (piksel 10 m = 0,01 ha). "
             "Empat kelas dipetakan: Badan Air, Lahan Terbangun, Vegetasi Tertutup (hutan, mangrove, perkebunan rapat), "
             "serta Sawah & Vegetasi/Lahan Terbuka (sawah semua fase, tegalan, semak, tanah terbuka, pekarangan).",
             "Areas are computed from the classification maps inside the study boundary (10 m pixel = 0.01 ha). "
             "Four classes are mapped: Water, Built-up Land, Closed Vegetation (forest, mangrove, dense plantation), "
             "and Paddy & Open Vegetation/Land (paddy in all phases, dry fields, shrubs, bare land, home gardens)."))
    df = pd.DataFrame({L.t("Kelas", "Class"): [L.kelas(k) for k in KELAS] + [L.t("Total", "Total")]})
    for t in th:
        v = [luas[t].get(k, 0) for k in KELAS]
        df[f"{t} (ha)"] = v + [sum(v)]
        df[f"{t} (%)"] = [100 * x / max(sum(v), 1e-9) for x in v] + [100.0]
    if len(th) >= 2:
        a, b = th[0], th[-1]
        df[L.t(f"Perubahan {a}–{b} (ha)", f"Change {a}–{b} (ha)")] = df[f"{b} (ha)"] - df[f"{a} (ha)"]
    L.tabel(L.t("Luas tutupan lahan per tahun", "Land cover area by year"), df,
            L.t("Kolom (%) = porsi luas wilayah kajian. Kolom perubahan = selisih luas bersih antara tahun pertama dan "
                "terakhir; perubahan kotor (yang saling menutup antar kelas) terlihat di matriks perubahan.",
                "(%) columns = share of the study area. The change column is the net difference between the first and last "
                "year; gross changes that offset each other are shown in the change matrix."),
            {c: (2 if "(%)" in c else 1) for c in df.columns[1:]}, "Luas")
    L.gambar(grafik_luas(L, luas), L.t("Luas kelas tutupan lahan per tahun", "Land cover class area by year"))
    terb = [luas[t].get(2, 0) for t in th]
    if len(th) >= 2:
        L.ringkas.append(L.t(f"Lahan terbangun {L.angka(terb[0], 0)} ha ({th[0]}) menjadi {L.angka(terb[-1], 0)} ha ({th[-1]}), "
                             f"bertambah {L.angka(terb[-1] - terb[0], 0)} ha.",
                             f"Built-up land grew from {L.angka(terb[0], 0)} ha ({th[0]}) to {L.angka(terb[-1], 0)} ha ({th[-1]}), "
                             f"an increase of {L.angka(terb[-1] - terb[0], 0)} ha."))

    W = _xl(f, "Per_Kabkota_ha", index_col=0, header=[0, 1])
    if W is not None:
        W = W.dropna(how="all")
        t1 = W.columns.get_level_values(0).unique()[-1]
        d = pd.DataFrame({L.t("Wilayah", "Region"): [str(i) for i in W.index]})
        for k in KELAS:
            d[f"{L.kelas(k)} (ha)"] = W[(t1, KELAS[k][0])].values
        if len(th) >= 2:
            t0 = W.columns.get_level_values(0).unique()[0]
            d[L.t(f"Terbangun baru {t0}–{t1} (ha)", f"Built-up change {t0}–{t1} (ha)")] = (
                W[(t1, KELAS[2][0])].values - W[(t0, KELAS[2][0])].values)
        L.tabel(L.t(f"Luas tutupan lahan per wilayah, {t1}", f"Land cover area by region, {t1}"), d,
                L.t("Wilayah mengikuti kolom wilayah pada batas kajian. Rincian semua tahun ada di berkas luas_tutupan_lahan.xlsx.",
                    "Regions follow the region column of the study boundary. All years are in luas_tutupan_lahan.xlsx."),
                {c: 1 for c in d.columns[1:]}, "Luas_wilayah")

    if len(th) >= 2:
        M = _xl(f, f"Perubahan_{th[0]}_{th[-1]}_ha", index_col=0)
        if M is not None:
            m = M.values[:4, :4].astype(float)
            d = pd.DataFrame(m, columns=[f"{th[-1]}: {L.kelas(k)}" for k in KELAS])
            d.insert(0, L.t(f"{th[0]} \\ {th[-1]}", f"{th[0]} \\ {th[-1]}"), [f"{th[0]}: {L.kelas(k)}" for k in KELAS])
            stabil = np.trace(m) / max(m.sum(), 1e-9) * 100
            L.h2(L.t("Matriks perubahan", "Change matrix"))
            L.tabel(L.t(f"Matriks perubahan tutupan lahan {th[0]}–{th[-1]} (ha)", f"Land cover change matrix {th[0]}–{th[-1]} (ha)"), d,
                    L.t(f"Baris = kelas pada {th[0]}, kolom = kelas pada {th[-1]}. Diagonal = luas yang tidak berubah "
                        f"({L.angka(stabil, 1)}% wilayah); sel di luar diagonal = luas yang berpindah kelas. "
                        "Perubahan antara Vegetasi Tertutup dan Kelas 4 sering mencerminkan beda tafsiran tajuk (kebun campur), "
                        "bukan perubahan nyata; perubahan Lahan Terbangun ke kelas lain umumnya galat peta tahun awal.",
                        f"Rows = class in {th[0]}, columns = class in {th[-1]}. The diagonal is unchanged area "
                        f"({L.angka(stabil, 1)}% of the area); off-diagonal cells are area that changed class. "
                        "Changes between Closed Vegetation and Class 4 often reflect canopy interpretation (mixed gardens) "
                        "rather than real change; Built-up to other classes is usually an error in the first-year map."),
                    {c: 1 for c in d.columns[1:]}, "Matriks_perubahan")

    # ---------------------------------------------------------------- peta
    L.h1(L.t("Peta tutupan lahan", "Land cover maps"))
    L.p_(L.t("Pratinjau peta resolusi rendah; berkas GeoTIFF resolusi penuh tersedia di menu Unduh berkas.",
             "Low-resolution map previews; full-resolution GeoTIFF files are available in the Download files menu."))
    for t in th:
        L.gambar(peta_klasifikasi(L, t), L.t(f"Peta tutupan lahan {t}", f"Land cover map {t}"))

    # ---------------------------------------------------------------- akurasi
    L.h1(L.t("Akurasi peta", "Map accuracy"))
    L.info(L.t("Cara membaca: Overall Accuracy (OA) = persentase sampel uji yang kelas petanya sama dengan acuan. "
               "Kappa = kesepakatan setelah dikurangi kesepakatan karena kebetulan (≥ 0,80 sangat baik, 0,60–0,80 baik, "
               "0,40–0,60 sedang). Producer's Accuracy (PA) = dari acuan suatu kelas, berapa persen terpetakan benar "
               "(100 − PA = galat omisi/terlewat). User's Accuracy (UA) = dari piksel peta suatu kelas, berapa persen benar "
               "menurut acuan (100 − UA = galat komisi/kelebihan). Confusion matrix: baris = kelas acuan, kolom = kelas peta, "
               "diagonal = benar. CI 95% = rentang kepercayaan 95% untuk OA.",
               "How to read: Overall Accuracy (OA) = percentage of test samples whose map class equals the reference. "
               "Kappa = agreement after removing chance agreement (≥ 0.80 very good, 0.60–0.80 good, 0.40–0.60 moderate). "
               "Producer's Accuracy (PA) = of the reference samples of a class, the percentage mapped correctly "
               "(100 − PA = omission error). User's Accuracy (UA) = of the map pixels of a class, the percentage correct "
               "according to the reference (100 − UA = commission error). Confusion matrix: rows = reference class, "
               "columns = map class, diagonal = correct. 95% CI = 95% confidence interval of OA."))
    ada_akurasi = False
    for t in th:
        fa = H / f"akurasi_poligon_{t}.xlsx"
        R = _xl(fa, "Ringkasan", index_col=0)
        if R is None:
            continue
        ada_akurasi = True
        R = R.iloc[:, 0]
        L.h2(L.t(f"Uji poligon {t}", f"Polygon test {t}"))
        oa, ka = float(R.get("OA_mayoritas_%", np.nan)), float(R.get("Kappa_mayoritas", np.nan))
        L.p_(L.t(f"Peta {t} diuji dengan {int(R.get('n_poligon', 0))} poligon digitasi manual yang tidak dipakai melatih model: "
                 f"OA {L.angka(oa, 1)}% (CI 95% {L.ci(R.get('OA_mayoritas_CI95'))}), Kappa {L.angka(ka, 3)}. "
                 "Kelas tiap poligon dinilai dari kelas mayoritas piksel di dalamnya.",
                 f"The {t} map was tested with {int(R.get('n_poligon', 0))} manually digitized polygons not used for training: "
                 f"OA {L.angka(oa, 1)}% (95% CI {L.ci(R.get('OA_mayoritas_CI95'))}), Kappa {L.angka(ka, 3)}. "
                 "Each polygon is judged by the majority class of its pixels."))
        L.ringkas.append(L.t(f"Akurasi peta {t} (poligon uji): OA {L.angka(oa, 1)}%, Kappa {L.angka(ka, 3)}.",
                             f"Map accuracy {t} (test polygons): OA {L.angka(oa, 1)}%, Kappa {L.angka(ka, 3)}."))
        CM = _xl(fa, "Confusion_Matrix_mayoritas", index_col=0)
        if CM is not None:
            M = CM.iloc[:4, :4].values.astype(float)
            d = _matriks_df(M, L)
            L.tabel(L.t(f"Confusion matrix {t} (jumlah poligon)", f"Confusion matrix {t} (number of polygons)"), d,
                    _salah_terbesar(M, L), {c: (1 if "(%)" in c else 0) for c in d.columns[1:]}, f"CM_poligon_{t}")
        W = _xl(fa, "Per_Kabkota")
        if W is not None and len(W):
            d = W.iloc[:, :3].copy()
            d.columns = [L.t("Wilayah", "Region"), L.t("Jumlah poligon", "Polygons"), "OA (%)"]
            L.tabel(L.t(f"Akurasi per wilayah {t}", f"Accuracy by region {t}"), d,
                    L.t("Jumlah poligon per wilayah kecil, sehingga angka per wilayah hanya indikatif.",
                        "Polygon counts per region are small, so per-region figures are indicative only."),
                    {d.columns[1]: 0, "OA (%)": 1}, f"Akurasi_wilayah_{t}")
    if not ada_akurasi:
        L.info(L.t("Akurasi terukur belum tersedia karena proyek ini tidak memiliki poligon uji. Unggah poligon digitasi "
                   "manual (langkah 3) atau buat titik uji acak (langkah 7).",
                   "Measured accuracy is not available because this project has no test polygons. Upload manually digitized "
                   "polygons (step 3) or create random test points (step 7)."))

    isi_lapangan(L)

    fc = p.output / "3_proses" / "akurasi_cross_validation.xlsx"
    R = _xl(fc, "Ringkasan", index_col=0)
    if R is not None:
        L.h2(L.t("Cross validation model", "Model cross validation"))
        v = R.iloc[:, 0]
        L.p_(L.t(f"Cross validation pada sampel latih: OA {L.angka(float(v.get('Overall_Accuracy_%', np.nan)), 1)}%, "
                 f"Kappa {L.angka(float(v.get('Cohen_Kappa', np.nan)), 3)}, {L.angka(float(v.get('n_sampel', np.nan)), 0)} sampel. "
                 "Angka ini hanya menunjukkan kemampuan model meniru sampel latih otomatis, BUKAN akurasi peta; "
                 "akurasi peta diukur dengan poligon atau titik uji yang independen.",
                 f"Cross validation on training samples: OA {L.angka(float(v.get('Overall_Accuracy_%', np.nan)), 1)}%, "
                 f"Kappa {L.angka(float(v.get('Cohen_Kappa', np.nan)), 3)}, {L.angka(float(v.get('n_sampel', np.nan)), 0)} samples. "
                 "This only shows how well the model reproduces the automatic training samples, NOT map accuracy; "
                 "map accuracy is measured with independent test polygons or points."))
        PU = _xl(fc, "PA_UA_per_kelas")
        if PU is not None:
            d = pd.DataFrame({L.t("Kelas", "Class"): [L.kelas(k) for k in PU.kode], L.t("Sampel acuan", "Reference samples"): PU.n_referensi,
                              "PA (%)": PU["Producer_Accuracy_%"], "UA (%)": PU["User_Accuracy_%"]})
            L.tabel(L.t("Cross validation per kelas", "Cross validation by class"), d, "",
                    {d.columns[1]: 0, "PA (%)": 1, "UA (%)": 1}, "Cross_validation")

    ws = _json(p.output / "2_cek" / "kesesuaian_worldcover.json")
    if ws:
        L.h2(L.t("Kesesuaian dengan ESA WorldCover", "Agreement with ESA WorldCover"))
        rows = [{L.t("Tahun", "Year"): t, L.t("Kesesuaian (%)", "Agreement (%)"): v.get("kesesuaian_pct"), "Kappa": v.get("kappa"),
                 L.t("Kesesuaian bila Veg. Tertutup & Kelas 4 digabung (%)", "Agreement with Closed Veg. & Class 4 merged (%)"):
                     v.get("kesesuaian_kelas_3_4_digabung_pct")} for t, v in ws.get("tahun", {}).items()]
        d = pd.DataFrame(rows)
        L.tabel(L.t("Kesesuaian peta dengan ESA WorldCover", "Map agreement with ESA WorldCover"), d,
                L.t(f"Sumber: {ws.get('sumber', 'ESA WorldCover')}. WorldCover adalah peta global lain, bukan kebenaran lapangan; "
                    "definisi kelasnya juga berbeda (mis. pohon di pekarangan = tree cover). Angka ini perkiraan kewajaran, bukan akurasi.",
                    f"Source: {ws.get('sumber', 'ESA WorldCover')}. WorldCover is another global map, not ground truth, and its "
                    "class definitions differ (e.g. trees in home gardens = tree cover). These figures are a plausibility check, not accuracy."),
                {d.columns[1]: 1, "Kappa": 3, d.columns[3]: 1}, "WorldCover")

    qc = _json(p.output / "qc.json")
    if qc and qc.get("daftar"):
        L.h2(L.t("Pemeriksaan mutu otomatis", "Automatic quality checks"))
        d = pd.DataFrame([{L.t("Tingkat", "Level"): q.get("tingkat"), L.t("Pesan", "Message"): q.get("pesan")} for q in qc["daftar"]])
        L.tabel(L.t("Hasil pemeriksaan mutu", "Quality check results"), d,
                L.t("Pesan ditulis oleh dashboard dalam bahasa Indonesia.", "Messages are written by the dashboard in Indonesian."),
                {}, "Pemeriksaan_mutu")


def isi_lapangan(L):
    """Uji akurasi titik / verifikasi lapangan (langkah 7) bila sudah dihitung."""
    v = _json(L.p.output / "validasi_lapangan" / "hasil.json")
    if not v or not v.get("peta"):
        return
    pk = v["peta"]
    L.h2(L.t("Uji titik / verifikasi lapangan", "Point test / field verification"))
    L.p_(L.t(f"Berkas: {v.get('berkas', '–')}; {v.get('n_dipakai', pk.get('n'))} dari {v.get('n_baris', '–')} rekaman dipakai; "
             f"peta diuji: {pk.get('label', '–')}. " + ("Penduga berbobot luas (setiap titik mewakili luas selnya). " if v.get("berbobot") else "")
             + f"OA {L.angka(pk.get('OA'), 1)}% (CI 95% {L.angka((pk.get('OA_CI95') or [None])[0], 1)}–"
             f"{L.angka((pk.get('OA_CI95') or [None, None])[1], 1)}%), Kappa {L.angka(pk.get('Kappa'), 3)}.",
             f"File: {v.get('berkas', '–')}; {v.get('n_dipakai', pk.get('n'))} of {v.get('n_baris', '–')} records used; "
             f"map tested: {pk.get('label', '–')}. " + ("Area-weighted estimator (each point represents its cell area). " if v.get("berbobot") else "")
             + f"OA {L.angka(pk.get('OA'), 1)}% (95% CI {L.angka((pk.get('OA_CI95') or [None])[0], 1)}–"
             f"{L.angka((pk.get('OA_CI95') or [None, None])[1], 1)}%), Kappa {L.angka(pk.get('Kappa'), 3)}."))
    L.ringkas.append(L.t(f"Akurasi peta dari titik uji/lapangan: OA {L.angka(pk.get('OA'), 1)}%, Kappa {L.angka(pk.get('Kappa'), 3)}.",
                         f"Map accuracy from test/field points: OA {L.angka(pk.get('OA'), 1)}%, Kappa {L.angka(pk.get('Kappa'), 3)}."))
    if pk.get("matriks_n"):
        M = np.asarray(pk["matriks_n"], float)
        d = _matriks_df(M, L, label_baris=L.t("Lapangan \\ Peta", "Field \\ Map"))
        L.tabel(L.t("Confusion matrix titik (jumlah titik)", "Point confusion matrix (number of points)"), d,
                L.t("Baris = kelas di lapangan/acuan, kolom = kelas peta. PA/UA di tabel ini dari jumlah titik tanpa bobot; "
                    "PA/UA berbobot luas ada di tabel berikutnya. ", "Rows = field/reference class, columns = map class. PA/UA in this "
                    "table use unweighted point counts; area-weighted PA/UA are in the next table. ") + _salah_terbesar(M, L),
                {c: (1 if "(%)" in c else 0) for c in d.columns[1:]}, "CM_titik")
    if pk.get("matriks_pct") and v.get("berbobot"):
        M = np.asarray(pk["matriks_pct"], float)
        d = _matriks_df(M, L, label_baris=L.t("Lapangan \\ Peta", "Field \\ Map"))
        d = d.rename(columns={L.t("Total acuan", "Reference total"): L.t("Total acuan (%)", "Reference total (%)")})
        L.tabel(L.t("Confusion matrix berbobot luas (% wilayah)", "Area-weighted confusion matrix (% of area)"), d,
                L.t("Setiap sel = perkiraan persen luas wilayah kajian. Diagonal dijumlah = OA berbobot.",
                    "Each cell = estimated percentage of the study area. The diagonal sums to the weighted OA."),
                {c: 2 for c in d.columns[1:]}, "CM_titik_berbobot")
    pr = v.get("proyeksi")
    if pr and pr.get("FoM") is not None:
        j = pr.get("jumlah", {}); b = pr.get("bobot", {})
        kat = ["benar berubah", "terlewat", "salah prediksi", "benar tetap"]
        nama = {"benar berubah": L.t("Benar berubah", "Correct change"), "terlewat": L.t("Terlewat", "Missed"),
                "salah prediksi": L.t("Salah prediksi", "False prediction"), "benar tetap": L.t("Benar tetap", "Correct persistence")}
        d = pd.DataFrame({L.t("Kategori", "Category"): [nama[k] for k in kat], L.t("Jumlah titik", "Points"): [j.get(k, 0) for k in kat],
                          L.t("Luas berbobot (ha)", "Weighted area (ha)"): [b.get(k, 0) for k in kat]})
        L.tabel(L.t(f"Validasi proyeksi {pr.get('tahun_awal')}–{pr.get('tahun')} ({pr.get('skenario')})",
                    f"Projection validation {pr.get('tahun_awal')}–{pr.get('tahun')} ({pr.get('skenario')})"), d,
                L.t(f"Hanya titik yang bukan terbangun di peta {pr.get('tahun_awal')}. Figure of Merit (FoM) = benar berubah ÷ "
                    f"(benar berubah + terlewat + salah prediksi) = {L.angka(pr['FoM'], 3)} (0 = tidak ada yang tepat, 1 = sempurna). "
                    f"Presisi = {L.angka(100 * (pr.get('presisi') or 0), 1)}% (perubahan yang diprediksi dan memang terjadi); "
                    f"kelengkapan = {L.angka(100 * (pr.get('kelengkapan') or 0), 1)}% (perubahan nyata yang tertangkap). "
                    f"Perubahan nyata ±{L.angka(pr.get('nyata_ha'), 0)} ha vs diprediksi {L.angka(pr.get('prediksi_ha'), 0)} ha.",
                    f"Only points that were not built-up in the {pr.get('tahun_awal')} map. Figure of Merit (FoM) = correct change ÷ "
                    f"(correct change + missed + false prediction) = {L.angka(pr['FoM'], 3)} (0 = none correct, 1 = perfect). "
                    f"Precision = {L.angka(100 * (pr.get('presisi') or 0), 1)}% (predicted change that happened); "
                    f"completeness = {L.angka(100 * (pr.get('kelengkapan') or 0), 1)}% (real change captured). "
                    f"Real change ±{L.angka(pr.get('nyata_ha'), 0)} ha vs predicted {L.angka(pr.get('prediksi_ha'), 0)} ha."),
                {d.columns[1]: 0, d.columns[2]: 1}, "Validasi_proyeksi_titik")
    if v.get("catatan"):
        L.p_(L.t("Catatan pengolahan: ", "Processing notes (Indonesian): ") + " ".join(v["catatan"]))


# =============================================================================
# BAGIAN 4: Isi bagian proyeksi
# =============================================================================
LABEL_KOLOM = {
    "wilayah": ("Wilayah", "Region"), "kabkota": ("Kab/kota", "Regency/city"), "kecamatan": ("Kecamatan", "District"),
    "terbangun_baru_ha": ("Terbangun baru (ha)", "New built-up (ha)"), "terbangun_total_ha": ("Terbangun total (ha)", "Total built-up (ha)"),
    "baru_di_LP2B_ha": ("Baru di LP2B (ha)", "New in LP2B (ha)"), "LP2B_ha": ("Luas LP2B (ha)", "LP2B area (ha)"),
    "baru_di_LBS_ha": ("Baru di LBS (ha)", "New in LBS (ha)"), "LBS_ha": ("Luas LBS (ha)", "LBS area (ha)"),
    "pct_LBS_terancam": ("% LBS jadi terbangun", "% LBS built-up"), "luas_ha": ("Luas (ha)", "Area (ha)"),
    "baru_total_ha": ("Baru total (ha)", "Total new (ha)"), "di_LP2B_ha": ("Di LP2B (ha)", "In LP2B (ha)"),
    "di_LBS_ha": ("Di LBS (ha)", "In LBS (ha)"), "skenario": ("Skenario", "Scenario"), "tahun": ("Tahun", "Year"),
    "periode": ("Periode", "Period"),
}


def _label(L, k, lp2b="LP2B"):
    if k in LABEL_KOLOM:
        s = LABEL_KOLOM[k][1 if L.en else 0]
    elif k.startswith("terbangun_") and k.endswith("_ha"):
        s = L.t(f"Terbangun {k[10:-3]} (ha)", f"Built-up {k[10:-3]} (ha)")
    elif k.startswith("baru_") and k.endswith("_ha"):
        s = L.t(f"Baru s.d. {k[5:-3]} (ha)", f"New by {k[5:-3]} (ha)")
    else:
        s = k.replace("_", " ")
    return s.replace("LP2B", lp2b)


def _desimal(df):
    out = {}
    for c in df.columns[1:]:
        s = pd.to_numeric(df[c], errors="coerce")
        if s.notna().any():
            out[c] = 2 if "%" in c else (0 if (s.dropna() % 1 == 0).all() else 1)
    return out


def isi_proyeksi(L):
    folder = L.p.output / "proyeksi"
    pj = _json(folder / "proyeksi.json")
    L.h1(L.t("Proyeksi lahan terbangun", "Built-up land projection"))
    if not pj or not pj.get("hasil"):
        L.info(L.t("Proyeksi belum dijalankan pada proyek ini.", "The projection has not been run for this project."))
        return
    algo = "logistik" if "logistik" in pj["hasil"] else next(iter(pj["hasil"]))
    h = pj["hasil"][algo]
    lp2b = pj.get("label_lp2b") or "LP2B"
    a, b, thp = pj.get("tahun_awal"), pj.get("tahun_akhir"), pj.get("tahun", [])
    fk = pj.get("faktor_koreksi")
    nama_algo = {"logistik": L.t("regresi logistik biner", "binary logistic regression"), "ann": "ANN (MLP)"}.get(algo, algo)
    L.p_(L.t(f"Proyeksi dikalibrasi dari perubahan peta {a}–{b} dan diproyeksikan ke {', '.join(map(str, thp))}. "
             "Hanya perubahan Vegetasi Tertutup dan Kelas 4 menjadi Lahan Terbangun yang dimodelkan; lahan terbangun dianggap permanen. "
             f"Berapa luas: laju rantai Markov per wilayah{' dikali faktor koreksi luas ' + L.angka(fk, 3) if fk else ''}. "
             f"Di mana: {nama_algo} dari faktor pendorong; jatah luas diberikan ke piksel berpeluang tertinggi yang tidak terkena penghambat. "
             "Hasil adalah gambaran tren bila laju periode kalibrasi berlanjut, bukan kepastian.",
             f"The projection is calibrated on map changes {a}–{b} and projected to {', '.join(map(str, thp))}. "
             "Only Closed Vegetation and Class 4 to Built-up transitions are modelled; built-up land is treated as permanent. "
             f"How much: Markov chain rates per region{' multiplied by an area correction factor of ' + L.angka(fk, 3) if fk else ''}. "
             f"Where: {nama_algo} on driving factors; the area quota goes to the highest-probability pixels outside constraints. "
             "Results show the trend if the calibration-period rate continues, not a certainty."))
    if fk:
        L.info(L.t(f"Faktor koreksi luas {L.angka(fk, 3)} ({pj.get('faktor_koreksi_sumber') or 'diisi pengguna'}): laju perubahan di peta "
                   "dikoreksi dengan perbandingan perubahan nyata (titik cek/lapangan) terhadap perubahan di peta.",
                   f"Area correction factor {L.angka(fk, 3)} ({pj.get('faktor_koreksi_sumber') or 'user input'}): map change rates are "
                   "corrected by the ratio of real change (check/field points) to mapped change."))

    # luas & alih fungsi
    lk = h.get("luas_kelas", {})
    if lk:
        d = pd.DataFrame({L.t("Tahun / skenario", "Year / scenario"): list(lk)})
        for k in KELAS:
            d[f"{L.kelas(k)} (ha)"] = [lk[x].get(str(k), 0) for x in lk]
        L.tabel(L.t("Luas kelas per tahun dan skenario", "Class area by year and scenario"), d,
                L.t("Baris '(peta)' = peta klasifikasi; baris lain = hasil proyeksi.", "'(peta)' rows = classification maps; other rows = projection."),
                {c: 1 for c in d.columns[1:]}, "Proyeksi_luas")
        seri = {}
        for sk in pj.get("skenario", []):
            tt = [(a, lk.get(f"{a} (peta)", {}).get("2")), (b, lk.get(f"{b} (peta)", {}).get("2"))]
            tt += [(t, lk.get(f"{t} {sk}", {}).get("2")) for t in thp]
            seri[sk] = [(x, y) for x, y in tt if y is not None]
        if seri:
            L.gambar(grafik_terbangun(L, seri), L.t("Luas lahan terbangun: peta dan proyeksi", "Built-up area: maps and projection"))
    af = h.get("alih_fungsi")
    if af:
        d = pd.DataFrame(af)
        d = d[[c for c in ["skenario", "periode", "terbangun_baru_ha", "di_LP2B_ha", "di_LBS_ha", "terbangun_total_ha"] if c in d]]
        d.columns = [_label(L, c, lp2b) for c in d.columns]
        L.tabel(L.t(f"Lahan terbangun baru dan alih fungsi {lp2b}/LBS", f"New built-up land and {lp2b}/LBS conversion"), d,
                L.t(f"BAU = tanpa perlindungan tambahan; {lp2b}_dilindungi = {lp2b} dikunci sebagai penghambat dengan jatah luas sama, "
                    f"sehingga perubahan berpindah ke lokasi lain. 'Di LBS' = sawah (Lahan Baku Sawah) yang diproyeksikan menjadi terbangun.",
                    f"BAU = no additional protection; {lp2b}_dilindungi = {lp2b} locked as a constraint with the same area quota, "
                    "so change moves elsewhere. 'In LBS' = paddy fields (Lahan Baku Sawah) projected to become built-up."),
                _desimal(d), "Alih_fungsi")
        for r in af:
            if r.get("skenario") == "BAU" and r.get("tahun") == thp[-1]:
                L.ringkas.append(L.t(f"Proyeksi BAU {r.get('periode')}: terbangun baru {L.angka(r.get('terbangun_baru_ha'), 0)} ha, "
                                     f"di antaranya {L.angka(r.get('di_LBS_ha'), 0)} ha di LBS dan {L.angka(r.get('di_LP2B_ha'), 0)} ha di {lp2b}.",
                                     f"BAU projection {r.get('periode')}: {L.angka(r.get('terbangun_baru_ha'), 0)} ha new built-up, "
                                     f"of which {L.angka(r.get('di_LBS_ha'), 0)} ha in LBS and {L.angka(r.get('di_LP2B_ha'), 0)} ha in {lp2b}."))

    for sk, rows in (h.get("wilayah") or {}).items():
        d = pd.DataFrame(rows)
        d.columns = [_label(L, c, lp2b) for c in d.columns]
        L.tabel(L.t(f"Rekap per wilayah, skenario {sk}", f"Summary by region, {sk} scenario"), d,
                L.t("'Baru s.d.' = luas yang menjadi terbangun pada langkah tersebut. % LBS = porsi LBS wilayah yang diproyeksikan menjadi terbangun.",
                    "'New by' = area that becomes built-up in that step. % LBS = share of the region's LBS projected to become built-up."),
                _desimal(d), f"Wilayah_{sk}")
    kec = (h.get("kecamatan") or {}).get("BAU")
    if kec:
        d = pd.DataFrame(kec)
        urut = "baru_di_LBS_ha" if "baru_di_LBS_ha" in d and d["baru_di_LBS_ha"].sum() > 0 else "baru_total_ha"
        d = d.sort_values(urut, ascending=False)
        d.columns = [_label(L, c, lp2b) for c in d.columns]
        L.tabel(L.t("Kecamatan dengan terbangun baru terbesar (BAU)", "Districts with the largest new built-up (BAU)"), d,
                L.t(f"Diurutkan menurut {_label(L, urut, lp2b)}.", f"Sorted by {_label(L, urut, lp2b)}."),
                _desimal(d), "Kecamatan_BAU")

    # peta
    L.h2(L.t("Peta proyeksi", "Projection maps"))
    for sk in pj.get("skenario", []):
        L.gambar(peta_proyeksi(L, folder / "1_hasil", algo, sk, b), L.t(f"Proyeksi lahan terbangun, skenario {sk}", f"Built-up projection, {sk} scenario"))

    # validasi model
    m = _json(folder / "model.json")
    if m and m.get("uji"):
        L.h1(L.t("Validasi model proyeksi", "Projection model validation"))
        L.info(L.t("Cara membaca: model diuji dengan mensimulasikan periode kalibrasi pada blok spasial 2 km yang tidak dipakai belajar. "
                   "Figure of Merit (FoM) = benar berubah ÷ (benar berubah + terlewat + salah prediksi); 0 = tidak ada yang tepat, 1 = sempurna. "
                   "Pembanding literatur: median FoM 13 model di Pontius dkk. (2008) sekitar 0,21. Kappa simulasi menilai ketepatan lokasi "
                   "perubahan. AUC (0,5 = acak, 1 = sempurna) menilai kemampuan peta peluang memisahkan piksel berubah dan tidak. "
                   "PA/UA di sini untuk perubahan: PA = perubahan nyata yang tertangkap, UA = perubahan prediksi yang benar terjadi. "
                   "Model harus jauh lebih baik dari pembanding 'lokasi acak'.",
                   "How to read: the model is tested by simulating the calibration period on 2 km spatial blocks not used for learning. "
                   "Figure of Merit (FoM) = correct change ÷ (correct change + missed + false prediction); 0 = none correct, 1 = perfect. "
                   "Literature benchmark: median FoM of 13 models in Pontius et al. (2008) is about 0.21. Kappa simulation assesses the "
                   "location of change. AUC (0.5 = random, 1 = perfect) measures how well the probability map separates changed and "
                   "unchanged pixels. PA/UA here refer to change: PA = real change captured, UA = predicted change that happened. "
                   "The model should clearly beat the 'random location' benchmark."))
        d = pd.DataFrame(m["uji"])
        kol = [c for c in ["model", "AUC", "FoM", "PA", "UA", "Kappa_simulasi", "r_sel_1km", "tebakan_ha", "nyata_ha", "benar_ha"] if c in d]
        d = d[kol].rename(columns={"model": L.t("Model", "Model"), "Kappa_simulasi": L.t("Kappa simulasi", "Kappa simulation"),
                                   "r_sel_1km": L.t("r jumlah per sel 1 km", "r count per 1 km cell"),
                                   "tebakan_ha": L.t("Prediksi (ha)", "Predicted (ha)"), "nyata_ha": L.t("Nyata (ha)", "Real (ha)"),
                                   "benar_ha": L.t("Benar (ha)", "Correct (ha)")})
        L.tabel(L.t("Hasil uji model", "Model test results"), d, "",
                {c: (1 if "(ha)" in c else 3) for c in d.columns[1:]}, "Uji_model")
        utama = [r for r in m["uji"] if r.get("varian") and r.get("algoritma") == algo]
        if utama:
            u = utama[-1]
            L.ringkas.append(L.t(f"Validasi model proyeksi: FoM {L.angka(u.get('FoM'), 3)}, AUC {L.angka(u.get('AUC'), 3)}.",
                                 f"Projection model validation: FoM {L.angka(u.get('FoM'), 3)}, AUC {L.angka(u.get('AUC'), 3)}."))
        if m.get("koefisien"):
            d = pd.DataFrame(m["koefisien"])
            d = d[[c for c in ["label", "b_terstandar", "odds_ratio_per_1_SD", "contoh_pengaruh"] if c in d]]
            d.columns = [L.t("Faktor pendorong", "Driving factor"), L.t("Koefisien terstandar", "Standardized coefficient"),
                         L.t("Odds ratio per 1 SD", "Odds ratio per 1 SD"), L.t("Contoh pengaruh", "Example effect")][:len(d.columns)]
            L.tabel(L.t("Faktor pendorong (regresi logistik)", "Driving factors (logistic regression)"), d,
                    L.t("Koefisien negatif = makin besar nilai faktor, makin kecil peluang menjadi terbangun. Odds ratio < 1 menurunkan peluang, "
                        "> 1 menaikkan. Kolom contoh ditulis oleh model dalam bahasa Indonesia.",
                        "Negative coefficient = the larger the factor, the lower the chance of becoming built-up. Odds ratio < 1 lowers the "
                        "chance, > 1 raises it. The example column is written by the model in Indonesian."),
                    {d.columns[1]: 3, d.columns[2]: 3} if len(d.columns) > 2 else {}, "Faktor_pendorong")
        if m.get("laju"):
            d = pd.DataFrame(m["laju"])
            d.columns = [{"wilayah": L.t("Wilayah", "Region"), "kelas_asal": L.t("Kelas asal", "From class"),
                          "laju_per_periode": L.t("Laju per periode", "Rate per period"),
                          "luas_kelas_asal_ha": L.t("Luas kelas asal (ha)", "From-class area (ha)"),
                          "jadi_terbangun_ha": L.t("Jadi terbangun (ha)", "Became built-up (ha)")}.get(c, c) for c in d.columns]
            L.tabel(L.t("Laju Markov periode kalibrasi (sebelum faktor koreksi)", "Markov rates of the calibration period (before correction)"), d,
                    L.t("Laju = porsi kelas asal yang menjadi terbangun selama satu periode kalibrasi di peta.",
                        "Rate = share of the from-class that became built-up during one calibration period on the maps."),
                    {d.columns[2]: 4, d.columns[3]: 1, d.columns[4]: 1}, "Laju_Markov")

    ph = _json(folder / "penghambat.json")
    if ph and ph.get("lapis"):
        d = pd.DataFrame(ph["lapis"])
        d = d[[c for c in ["penghambat", "jenis", "sumber", "luas_ha", "pct_wilayah", "jadi_terbangun_kalibrasi_ha"] if c in d]]
        d.columns = [{"penghambat": L.t("Penghambat", "Constraint"), "jenis": L.t("Jenis", "Type"), "sumber": L.t("Sumber", "Source"),
                      "luas_ha": L.t("Luas (ha)", "Area (ha)"), "pct_wilayah": L.t("% wilayah", "% of area"),
                      "jadi_terbangun_kalibrasi_ha": L.t("Terbangun di periode kalibrasi (ha)", "Built-up in calibration period (ha)")}[c] for c in d.columns]
        L.h2(L.t("Penghambat", "Constraints"))
        L.tabel(L.t("Lapisan penghambat", "Constraint layers"), d,
                L.t("Penghambat mutlak tidak boleh menjadi terbangun di semua skenario. Kolom terakhir = luas yang ternyata tetap "
                    "dibangun pada periode kalibrasi (pelanggaran historis). Nama penghambat ditulis dalam bahasa Indonesia.",
                    "Absolute constraints may not become built-up in any scenario. The last column = area that was built anyway in the "
                    "calibration period (historical violations). Constraint names are in Indonesian."),
                _desimal(d), "Penghambat")
    ob = _json(folder / "open_buildings.json")
    if ob and ob.get("pesan"):
        L.h2(L.t("Pemeriksaan dengan Open Buildings", "Check against Open Buildings"))
        L.p_(L.t("", "(Message in Indonesian) ") + ob["pesan"])
    if m and m.get("catatan"):
        L.h2(L.t("Catatan metode", "Method notes"))
        L.p_(L.t("", "(In Indonesian) ") + " · ".join(m["catatan"]))


# =============================================================================
# BAGIAN 5: Susun laporan
# =============================================================================
def susun(p, bagian="lengkap", bahasa="id"):
    L = Laporan(p, bagian, bahasa)
    if bagian in ("klasifikasi", "lengkap"):
        isi_klasifikasi(L)
    if bagian in ("proyeksi", "lengkap"):
        isi_proyeksi(L)
    return L


def _identitas(L):
    p = L.p
    sumber = (L.t("citra unggahan pengguna", "user-uploaded imagery") if p.unggah else
              L.t("Sentinel-2 L2A Planetary Computer (sumber terbuka)", "Sentinel-2 L2A Planetary Computer (open source)") if p.terbuka
              else "Sentinel-2 L1C, Google Earth Engine")
    try:
        import geopandas as gpd
        luas = float(gpd.read_file(p.batas).area.sum() / 1e4)
    except Exception:
        luas = None
    judul = {"klasifikasi": L.t("Laporan Klasifikasi Tutupan Lahan", "Land Cover Classification Report"),
             "proyeksi": L.t("Laporan Proyeksi Lahan Terbangun", "Built-up Land Projection Report"),
             "lengkap": L.t("Laporan Klasifikasi dan Proyeksi Tutupan Lahan", "Land Cover Classification and Projection Report")}[L.bagian]
    baris = [(L.t("Proyek", "Project"), p.nama), (L.t("Tahun peta", "Map years"), ", ".join(map(str, p.tahun))),
             (L.t("Luas wilayah kajian", "Study area"), f"{L.angka(luas, 0)} ha" if luas else "–"),
             (L.t("Sumber citra", "Imagery source"), sumber),
             (L.t("Dibuat", "Generated"), datetime.now().strftime("%Y-%m-%d %H:%M"))]
    return judul, baris


def nama_berkas(p, bagian, fmt, bahasa):
    return f"laporan_{bagian}_{p.folder.name}{'_en' if bahasa == 'en' else ''}.{fmt}"


def buat(p, bagian="lengkap", fmt="pdf", bahasa="id"):
    """Tulis laporan ke output/laporan/ dan kembalikan path-nya."""
    if bagian not in ("klasifikasi", "proyeksi", "lengkap") or fmt not in ("pdf", "xlsx"):
        raise ValueError("bagian = klasifikasi|proyeksi|lengkap, format = pdf|xlsx")
    L = susun(p, bagian, bahasa)
    out = p.output / "laporan" / nama_berkas(p, bagian, fmt, bahasa)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".part" + out.suffix)
    (tulis_pdf if fmt == "pdf" else tulis_xlsx)(L, tmp)
    tmp.replace(out)
    return out


# ------------------------------------------------------------------ PDF
def tulis_pdf(L, out):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.pdfmetrics import stringWidth
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import (Image, KeepTogether, LongTable, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table,
                                    TableStyle)
    from xml.sax.saxutils import escape

    huruf, tebal = "Helvetica", "Helvetica-Bold"
    # Arial (Windows) atau Liberation Sans (Linux/server, metrik sama): memuat ≥, ±, –, ÷ (Helvetica bawaan tidak)
    for biasa, tbl in ((Path("C:/Windows/Fonts/arial.ttf"), Path("C:/Windows/Fonts/arialbd.ttf")),
                       (Path("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"),
                        Path("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"))):
        if biasa.exists() and tbl.exists():
            try:
                pdfmetrics.registerFont(TTFont("BhArial", str(biasa)))
                pdfmetrics.registerFont(TTFont("BhArial-B", str(tbl)))
                huruf, tebal = "BhArial", "BhArial-B"
                break
            except Exception:
                pass
    AKSEN = colors.HexColor("#0f766e")
    st = {
        "judul": ParagraphStyle("judul", fontName=tebal, fontSize=20, leading=25, textColor=AKSEN, spaceAfter=10),
        "h1": ParagraphStyle("h1", fontName=tebal, fontSize=14, leading=18, textColor=AKSEN, spaceBefore=12, spaceAfter=6, keepWithNext=1),
        "h2": ParagraphStyle("h2", fontName=tebal, fontSize=11.5, leading=15, spaceBefore=8, spaceAfter=4, keepWithNext=1),
        "p": ParagraphStyle("p", fontName=huruf, fontSize=9.5, leading=13.5, spaceAfter=6, alignment=4),
        "info": ParagraphStyle("info", fontName=huruf, fontSize=9, leading=12.5, backColor=colors.HexColor("#ecfdf5"),
                               borderColor=colors.HexColor("#99d5c9"), borderWidth=0.6, borderPadding=6, spaceBefore=4, spaceAfter=10),
        "cap": ParagraphStyle("cap", fontName=tebal, fontSize=9, leading=12, spaceBefore=6, spaceAfter=3, keepWithNext=1),
        "ket": ParagraphStyle("ket", fontName=huruf, fontSize=8.3, leading=11, textColor=colors.HexColor("#374151"), spaceBefore=3, spaceAfter=8),
        "sel": ParagraphStyle("sel", fontName=huruf, fontSize=7.6, leading=9.4),
        "selb": ParagraphStyle("selb", fontName=tebal, fontSize=7.6, leading=9.4, textColor=colors.white),
    }
    lebar = A4[0] - 3.6 * cm
    judul, ident = _identitas(L)

    def kaki(c, d):
        c.saveState()
        c.setFont(huruf, 7.5)
        c.setFillColor(colors.HexColor("#6b7280"))
        c.drawString(1.8 * cm, 1.1 * cm, f"BhumiLens · {L.p.nama}")
        c.drawRightString(A4[0] - 1.8 * cm, 1.1 * cm, L.t(f"Halaman {d.page}", f"Page {d.page}"))
        c.restoreState()

    doc = SimpleDocTemplate(str(out), pagesize=A4, leftMargin=1.8 * cm, rightMargin=1.8 * cm, topMargin=1.6 * cm,
                            bottomMargin=1.8 * cm, title=judul, author="BhumiLens")
    F = [Paragraph(escape(judul), st["judul"])]
    t = Table([[Paragraph(f"<b>{escape(a)}</b>", st["sel"]), Paragraph(escape(str(b)), st["sel"])] for a, b in ident],
              colWidths=[4 * cm, lebar - 4 * cm])
    t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.HexColor("#d1d5db")), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    F += [t, Spacer(1, 10)]
    if L.ringkas:
        F.append(Paragraph(escape(L.t("Ringkasan temuan", "Key findings")), st["h1"]))
        F += [Paragraph("• " + escape(s), st["p"]) for s in L.ringkas]
    F.append(Paragraph(escape(L.t("Laporan ini disusun otomatis oleh BhumiLens dari berkas hasil proyek. Angka sama dengan berkas "
                                  "Excel hasil di folder output; tabel panjang dipotong di PDF dan tersedia lengkap di laporan Excel.",
                                  "This report is generated automatically by BhumiLens from the project result files. Figures match the "
                                  "result Excel files in the output folder; long tables are truncated in the PDF and complete in the Excel report.")),
                       st["ket"]))
    pertama = True
    no_tab = no_gb = 0
    tunda = []                                   # judul ditahan lalu disatukan dengan elemen sesudahnya (tidak yatim)

    def tambah(*fl):
        if tunda:
            F.append(KeepTogether(tunda + list(fl)))
            tunda.clear()
        else:
            F.extend(fl)

    for b in L.blok:
        if b[0] == "h1":
            if not pertama:
                F.append(PageBreak())
            pertama = False
            tunda.append(Paragraph(escape(b[1]), st["h1"]))
        elif b[0] == "h2":
            tunda.append(Paragraph(escape(b[1]), st["h2"]))
        elif b[0] == "p":
            tambah(Paragraph(escape(b[1]), st["p"]))
        elif b[0] == "info":
            tambah(Paragraph(escape(b[1]), st["info"]))
        elif b[0] == "gambar":
            no_gb += 1
            from PIL import Image as PI
            w, h = PI.open(b[1]).size
            lw = min(lebar, 16 * cm)
            tinggi = lw * h / w
            if tinggi > 17 * cm:
                lw, tinggi = lw * 17 * cm / tinggi, 17 * cm
            tambah(KeepTogether([Image(b[1], width=lw, height=tinggi),
                                 Paragraph(escape(L.t(f"Gambar {no_gb}. ", f"Figure {no_gb}. ") + b[2]), st["ket"])]))
        elif b[0] == "tabel":
            no_tab += 1
            _, jdl, df, ket, des, _ = b
            pot = len(df) > MAKS_BARIS_PDF
            d = df.head(MAKS_BARIS_PDF)
            kepala = [Paragraph(escape(str(c)), st["selb"]) for c in d.columns]
            isi = []
            for _, r in d.iterrows():
                baris = []
                persen = str(r.iloc[0]).startswith(("UA", "PA"))       # baris UA/PA matriks: 1 desimal
                for c in d.columns:
                    v = r[c]
                    if isinstance(v, (int, float, np.integer, np.floating)) and not isinstance(v, bool):
                        baris.append(Paragraph(L.angka(float(v), 1 if persen else des.get(c, 1)) if pd.notna(v) else "–",
                                               ParagraphStyle("k", parent=st["sel"], alignment=2)))
                    else:
                        baris.append(Paragraph(escape("–" if v is None or (isinstance(v, float) and np.isnan(v)) else str(v)), st["sel"]))
                isi.append(baris)
            # lebar kolom: kata terpanjang di kepala & isi terpanjang (teks dibatasi), lalu disesuaikan ke lebar halaman
            nat, teks = [], []
            for j, c in enumerate(d.columns):
                kata = max((stringWidth(w_, tebal, 7.6) for w_ in str(c).split()), default=20)
                isi_w = max((stringWidth(str(baris[j].getPlainText()), huruf, 7.6) for baris in isi), default=20)
                teks.append(not pd.api.types.is_numeric_dtype(d[c]))
                nat.append(max(kata, min(isi_w, 7 * cm if teks[-1] else 3 * cm)) + 8)
            if sum(nat) <= lebar:
                cw = [w_ + (lebar - sum(nat)) * w_ / sum(nat) for w_ in nat]
            else:                                  # terlalu lebar: kolom teks yang menyempit (dibungkus), angka tetap utuh
                tetap = sum(w_ for w_, t_ in zip(nat, teks) if not t_)
                sisa = max(lebar - tetap, 2 * cm * max(sum(teks), 1))
                tt = sum(w_ for w_, t_ in zip(nat, teks) if t_) or 1
                cw = [w_ * sisa / tt if t_ else w_ for w_, t_ in zip(nat, teks)]
                if sum(cw) > lebar:
                    cw = [w_ * lebar / sum(cw) for w_ in cw]
            tb = LongTable([kepala] + isi, colWidths=cw, repeatRows=1)
            gaya = [("BACKGROUND", (0, 0), (-1, 0), AKSEN), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#d1d5db")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f6f7f9")]),
                    ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5)]
            for i, (_, r) in enumerate(d.iterrows(), start=1):            # baris total & UA ditebalkan
                if str(r.iloc[0]).startswith(("Total", "UA")):
                    gaya.append(("BACKGROUND", (0, i), (-1, i), colors.HexColor("#e5e7eb")))
            tb.setStyle(TableStyle(gaya))
            tunda.append(Paragraph(escape(L.t(f"Tabel {no_tab}. ", f"Table {no_tab}. ") + jdl), st["cap"]))
            catatan = ket + ((" " if ket else "") + L.t(f"(Ditampilkan {MAKS_BARIS_PDF} dari {len(df)} baris; lengkap di laporan Excel.)",
                                                        f"(Showing {MAKS_BARIS_PDF} of {len(df)} rows; complete in the Excel report.)") if pot else "")
            tambah(tb, Paragraph(escape(catatan), st["ket"]) if catatan else Spacer(1, 8))
    tambah()
    doc.build(F, onFirstPage=kaki, onLaterPages=kaki)


# ------------------------------------------------------------------ Excel
def tulis_xlsx(L, out):
    from openpyxl import Workbook
    from openpyxl.drawing.image import Image as XImg
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = L.t("Ringkasan", "Summary")
    TEBAL, KEPALA = Font(bold=True), PatternFill("solid", fgColor="0F766E")
    garis = Border(*(Side(style="thin", color="D1D5DB"),) * 4)
    judul, ident = _identitas(L)
    ws["A1"] = judul
    ws["A1"].font = Font(bold=True, size=15, color="0F766E")
    r = 3
    for a, b in ident:
        ws.cell(r, 1, a).font = TEBAL
        ws.cell(r, 2, str(b))
        r += 1
    r += 1
    if L.ringkas:
        ws.cell(r, 1, L.t("Ringkasan temuan", "Key findings")).font = Font(bold=True, size=12, color="0F766E")
        r += 1
        for s in L.ringkas:
            ws.cell(r, 1, "• " + s)
            r += 1
        r += 1
    ws.cell(r, 1, L.t("Isi laporan", "Contents")).font = Font(bold=True, size=12, color="0F766E")
    r += 1
    nama_pakai = {ws.title}

    def nama_sheet(s):
        s = "".join(ch for ch in s if ch not in '[]:*?/\\')[:28] or "Tabel"
        n, k = s, 2
        while n in nama_pakai:
            n, k = f"{s[:26]}_{k}", k + 1
        nama_pakai.add(n)
        return n

    teks_bab, gambar = [], []
    for b in L.blok:
        if b[0] in ("h1", "h2"):
            ws.cell(r, 1, b[1]).font = Font(bold=True, size=11 if b[0] == "h1" else 10, color="0F766E" if b[0] == "h1" else "111827")
            r += 1
        elif b[0] in ("p", "info"):
            c = ws.cell(r, 1, b[1])
            c.alignment = Alignment(wrap_text=True, vertical="top")
            if b[0] == "info":
                c.fill = PatternFill("solid", fgColor="ECFDF5")
            ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=8)
            ws.row_dimensions[r].height = 15 * max(1, len(b[1]) // 110 + 1)
            r += 1
        elif b[0] == "gambar":
            gambar.append(b)
            ws.cell(r, 1, L.t("Gambar: ", "Figure: ") + b[2] + L.t(" (sheet Gambar)", " (Figures sheet)")).font = Font(italic=True)
            r += 1
        elif b[0] == "tabel":
            _, jdl, df, ket, des, sh = b
            nm = nama_sheet(sh)
            c = ws.cell(r, 1, f"→ {jdl}")
            c.hyperlink = f"#'{nm}'!A1"
            c.font = Font(color="0563C1", underline="single")
            r += 1
            t = wb.create_sheet(nm)
            t["A1"] = jdl
            t["A1"].font = Font(bold=True, size=12, color="0F766E")
            baris = 2
            if ket:
                t.cell(2, 1, ket).alignment = Alignment(wrap_text=True, vertical="top")
                t.merge_cells(start_row=2, start_column=1, end_row=2, end_column=max(6, len(df.columns)))
                t.row_dimensions[2].height = 15 * max(1, len(ket) // 100 + 1)
                baris = 3
            baris += 1
            for j, col in enumerate(df.columns, start=1):
                c = t.cell(baris, j, str(col))
                c.font, c.fill, c.border = Font(bold=True, color="FFFFFF"), KEPALA, garis
                c.alignment = Alignment(wrap_text=True, vertical="center")
            for i, (_, rr) in enumerate(df.iterrows(), start=baris + 1):
                tot = str(rr.iloc[0]).startswith(("Total", "UA"))
                for j, col in enumerate(df.columns, start=1):
                    v = rr[col]
                    if isinstance(v, (np.integer, np.floating)):
                        v = None if pd.isna(v) else v.item()
                    elif isinstance(v, float) and np.isnan(v):
                        v = None
                    c = t.cell(i, j, v)
                    c.border = garis
                    if isinstance(v, (int, float)) and not isinstance(v, bool):
                        d_ = 1 if tot and str(rr.iloc[0]).startswith("UA") else des.get(col, 1)
                        c.number_format = "#,##0" + ("." + "0" * d_ if d_ else "")
                    if tot:
                        c.font = TEBAL
            t.freeze_panes = t.cell(baris + 1, 2)
            for j, col in enumerate(df.columns, start=1):
                pj = max([len(str(col))] + [len(str(x)) for x in df[col].head(200)])
                t.column_dimensions[get_column_letter(j)].width = min(max(10, pj + 2), 60)
            t.row_dimensions[baris].height = 30
    ws.column_dimensions["A"].width = 30
    ws.column_dimensions["B"].width = 60

    if gambar:
        g = wb.create_sheet(nama_sheet(L.t("Gambar", "Figures")))
        r = 1
        from PIL import Image as PI
        for _, path, jdl in gambar:
            g.cell(r, 1, jdl).font = TEBAL
            im = XImg(path)
            w, h = PI.open(path).size
            sk = min(1.0, 900 / w)
            im.width, im.height = w * sk, h * sk
            g.add_image(im, f"A{r + 1}")
            r += int(im.height / 20) + 4

    p = wb.create_sheet(nama_sheet(L.t("Istilah", "Glossary")))
    istilah = [
        ("Overall Accuracy (OA)", L.t("Persentase sampel uji yang kelas petanya sama dengan acuan.", "Percentage of test samples whose map class equals the reference.")),
        ("Kappa", L.t("Kesepakatan peta-acuan setelah dikurangi kesepakatan karena kebetulan; ≥ 0,80 sangat baik.", "Map-reference agreement after removing chance agreement; ≥ 0.80 very good.")),
        ("Producer's Accuracy (PA)", L.t("Dari acuan suatu kelas, persen yang terpetakan benar (100 − PA = galat omisi).", "Of the reference samples of a class, the percentage mapped correctly (100 − PA = omission error).")),
        ("User's Accuracy (UA)", L.t("Dari peta suatu kelas, persen yang benar menurut acuan (100 − UA = galat komisi).", "Of the map pixels of a class, the percentage correct per reference (100 − UA = commission error).")),
        ("Confusion matrix", L.t("Tabel silang kelas acuan (baris) dan kelas peta (kolom); diagonal = benar.", "Cross-table of reference class (rows) and map class (columns); diagonal = correct.")),
        ("CI 95%", L.t("Rentang kepercayaan 95%: nilai sebenarnya kemungkinan besar berada di rentang ini.", "95% confidence interval: the true value very likely lies in this range.")),
        ("Cross validation", L.t("Uji model pada sampel latih yang disisihkan; bukan akurasi peta.", "Model test on held-out training samples; not map accuracy.")),
        ("Figure of Merit (FoM)", L.t("Benar berubah ÷ (benar berubah + terlewat + salah prediksi); ukuran utama ketepatan proyeksi.", "Correct change ÷ (correct change + missed + false prediction); main measure of projection accuracy.")),
        ("Kappa simulasi", L.t("Ketepatan lokasi perubahan hasil simulasi dibanding perubahan nyata.", "Accuracy of the simulated change locations against real change.")),
        ("AUC", L.t("Luas di bawah kurva ROC; 0,5 = acak, 1 = sempurna.", "Area under the ROC curve; 0.5 = random, 1 = perfect.")),
        ("Rantai Markov", L.t("Laju perpindahan kelas per periode yang dipakai untuk menentukan berapa luas perubahan.", "Class transition rate per period used to set how much change occurs.")),
        ("BAU", L.t("Business as usual: tren berlanjut tanpa perlindungan tambahan.", "Business as usual: the trend continues without additional protection.")),
        ("LBS / LP2B", L.t("Lahan Baku Sawah / Lahan Pertanian Pangan Berkelanjutan.", "Paddy field baseline (Lahan Baku Sawah) / protected sustainable food farmland (LP2B).")),
    ]
    p["A1"] = L.t("Istilah", "Term"); p["B1"] = L.t("Arti", "Meaning")
    for c in (p["A1"], p["B1"]):
        c.font, c.fill = Font(bold=True, color="FFFFFF"), KEPALA
    for i, (a, b) in enumerate(istilah, start=2):
        p.cell(i, 1, a).font = TEBAL
        p.cell(i, 2, b).alignment = Alignment(wrap_text=True)
    p.column_dimensions["A"].width, p.column_dimensions["B"].width = 26, 100
    wb.save(out)


if __name__ == "__main__":
    a = sys.argv[1:]
    proj = Proyek(a[0])
    f = buat(proj, a[1] if len(a) > 1 else "lengkap", a[2] if len(a) > 2 else "pdf", a[3] if len(a) > 3 else "id")
    print("->", f, f"{f.stat().st_size / 1024:.0f} KB")
