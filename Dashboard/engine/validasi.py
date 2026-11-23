"""
validasi.py — VALIDASI LAPANGAN: titik hasil kegiatan lapangan dibandingkan dengan peta klasifikasi dan
peta proyeksi proyek.

Masukan: tabel Excel/CSV (satu baris = satu titik) dengan kolom kelas lapangan (1-4; 0/kosong = tidak dapat
ditentukan, tidak dihitung), lintang & bujur (WGS84), opsional kode titik dan bobot (ha yang diwakili titik,
mis. bobot_ha dari desain sampel berstrata).
  a) Akurasi peta: Confusion_Matrix, Overall Accuracy, Kappa, Producer's & User's Accuracy.
     Dengan kolom bobot = penduga berbobot luas (Olofsson dkk. 2014); tanpa bobot = setiap titik setara.
  b) Validasi proyeksi: di titik yang BUKAN terbangun pada peta awal proyeksi (tahun akhir kalibrasi),
     kelas lapangan Terbangun = berubah nyata; proyeksi Terbangun = diprediksi berubah ->
     benar berubah / terlewat / salah prediksi / benar tetap, FoM, presisi, kelengkapan.
Keluaran: output/validasi_lapangan/ (hasil.json, hasil_validasi_lapangan.xlsx, titik_validasi.geojson).
"""
import json
import re
import shutil
from datetime import datetime
from pathlib import Path

import numpy as np
import rasterio
import geopandas as gpd
import pandas as pd
from rasterio.transform import rowcol

import proyeksi

KELAS = {1: "Badan Air", 2: "Lahan Terbangun", 3: "Vegetasi Tertutup", 4: "Sawah & Vegetasi/Lahan Terbuka"}
POLA = {   # tebakan kolom: pola nama (huruf kecil), urut prioritas
    "kelas": [r"^kelas_lapangan$", r"kelas.*lap", r"tutupan_lahan_existing", r"jenis_tutupan", r"^kelas$", r"kelas",
              r"^class$", r"tutupan"],
    "lintang": [r"^lintang$", r"^lat(itude)?$", r"lintang", r"^lat", r"^y$"],
    "bujur": [r"^bujur$", r"^lon(gitude)?$", r"^lng$", r"bujur", r"^lon", r"^x$"],
    "kode": [r"^kode_titik$", r"^no_urut$", r"^kode", r"^id$", r"^no_titik$", r"^no", r"nama"],
    "bobot": [r"^bobot", r"weight", r"^w$"],
    "tanggal": [r"^pdate$", r"^tanggal", r"date", r"waktu"],
    "bangunan_lama": [r"^bangunan_lama$", r"^sebelum_20\d\d$", r"bangunan.*lama"],
    # kolom titik desain untuk bobot per sel (seperti 02_olah_hasil_survei.py)
    "luas_sel": [r"^luas_sel"],
    "sel": [r"^sel$", r"^kode_sel$", r"^sel_id$"],
    "grup": [r"^grup$", r"^kode_grup$"],
    "luas_grup": [r"^luas_grup"],
    "dihitung": [r"^dihitung$"],
}


def _ya_tidak(v):
    """Penanda 'dihitung': kosong/ya/1/true = ikut; tidak/0/false = keluar."""
    s = str(v).strip().lower()
    return s not in ("tidak", "no", "0", "false", "n", "t")


def _ya(v):
    """Penanda 'bangunan lama': hanya ya/1/true = ya; kosong = tidak."""
    return str(v).strip().lower() in ("ya", "yes", "y", "1", "1.0", "true")
LINTANG_G, BUJUR_G = "lintang (dari geometri)", "bujur (dari geometri)"
FOTO = (".jpg", ".jpeg", ".png")


def folder(p):
    return p.output / "validasi_lapangan"


def angka_kelas(s):
    """Kelas lapangan -> angka 0-4. Menerima angka (3) maupun teks berawalan angka ("3 - Vegetasi Tertutup")."""
    s = pd.Series(s)
    v = pd.to_numeric(s, errors="coerce")
    teks = s.astype(str).str.extract(r"^\s*([0-9])\b")[0]
    return v.fillna(pd.to_numeric(teks, errors="coerce"))


# ------------------------------------------------------------------ baca tabel
def _baca(f, sheet=None):
    """Excel/CSV, atau titik vektor (GeoJSON ekspor aplikasi lapangan, GeoPackage); koordinat titik vektor
    menjadi kolom lintang/bujur (dari geometri)."""
    f = Path(f)
    suf = f.suffix.lower()
    if suf == ".csv":
        return pd.read_csv(f), ["(csv)"], "(csv)"
    if suf in (".geojson", ".json", ".gpkg", ".zip"):
        g = gpd.read_file(f)
        g = g[g.geometry.notna() & ~g.geometry.is_empty]
        if g.crs is None:
            g = g.set_crs(4326)
        pt = g.geometry.to_crs(4326).representative_point()
        d = pd.DataFrame(g.drop(columns="geometry"))
        d[LINTANG_G], d[BUJUR_G] = pt.y.values, pt.x.values
        return d.reset_index(drop=True), ["(vektor)"], "(vektor)"
    with pd.ExcelFile(f) as xl:                                 # ditutup lagi agar berkas tidak terkunci di Windows
        lembar = xl.sheet_names
        if sheet not in lembar:
            sheet = "Isian" if "Isian" in lembar else lembar[0]
        return xl.parse(sheet), lembar, sheet


def _tebak(d):
    kolom = list(d.columns)
    low = {c: str(c).strip().lower() for c in kolom}
    out = {}
    for k, pola in POLA.items():
        calon = [c for p in pola for c in kolom if re.search(p, low[c])]
        if k == "kelas":                         # pilih kolom yang isinya memang kode 1-4
            calon = [c for c in calon if angka_kelas(d[c]).between(1, 4).sum() >= 0.5 * d[c].notna().sum() > 0]
        out[k] = calon[0] if calon else None
    if LINTANG_G in d.columns:
        out["lintang"], out["bujur"] = LINTANG_G, BUJUR_G
    return out


def periksa(f, sheet=None):
    """Pratinjau tabel unggahan: lembar, kolom, tebakan kolom, jumlah titik berkelas."""
    d, lembar, sheet = _baca(f, sheet)
    if d.empty:
        raise ValueError("Tabel kosong.")
    t = _tebak(d)
    n_kelas = int(angka_kelas(d[t["kelas"]]).between(1, 4).sum()) if t["kelas"] else 0
    return {"lembar": lembar, "sheet": sheet, "kolom": [str(c) for c in d.columns], "n_baris": len(d),
            "tebakan": {k: (str(v) if v is not None else None) for k, v in t.items()}, "n_berkelas": n_kelas}


def periksa_foto(f):
    """Zip foto lapangan: jumlah foto. Nama foto harus memuat kode/nomor rekaman, mis. bidang-<NO_URUT>_1.jpg."""
    import zipfile
    with zipfile.ZipFile(f) as z:
        n = [x for x in z.namelist() if x.lower().endswith(FOTO)]
    if not n:
        raise ValueError("Zip tidak berisi foto .jpg/.png.")
    return {"n_foto": len(n), "contoh": [Path(x).name for x in n[:3]]}


def indeks_foto(f, kode):
    """kode rekaman -> daftar nama foto di zip. Foto dicocokkan bila nama berkas diawali kode utuh
    (mis. TBN-045_1.jpg untuk kode TBN-045), atau bila salah satu angka di namanya = kode."""
    import zipfile
    kode = {str(k).strip(): k for k in kode}
    out = {}
    with zipfile.ZipFile(f) as z:
        for x in z.namelist():
            if not x.lower().endswith(FOTO):
                continue
            awal = re.match(r"(.+?)(?:_\d+)?$", Path(x).stem).group(1)
            if awal in kode and not awal.isdigit():
                out.setdefault(kode[awal], []).append(x)
                continue
            for a in re.findall(r"\d+", Path(x).stem):
                if a in kode or str(int(a)) in kode:
                    out.setdefault(kode.get(a, kode.get(str(int(a)))), []).append(x)
                    break
    return out


def padankan(rek_lon, rek_lat, desain, batas_m):
    """Rekaman lapangan -> titik desain terdekat, pasangan satu-satu optimal (jarak total minimum).
    Hasil: indeks desain per rekaman (-1 = tidak berpasangan) dan jarak (m)."""
    from scipy.optimize import linear_sum_assignment
    a = gpd.GeoSeries(gpd.points_from_xy(rek_lon, rek_lat), crs=4326)
    crs = a.estimate_utm_crs()
    a = a.to_crs(crs)
    b = gpd.GeoSeries(gpd.points_from_xy(desain._bujur, desain._lintang), crs=4326).to_crs(crs)
    D = np.hypot(a.x.values[:, None] - b.x.values[None, :], a.y.values[:, None] - b.y.values[None, :])
    biaya = np.where(D <= batas_m, D, 1e9)
    r, c = linear_sum_assignment(biaya)
    idx, jarak = np.full(len(a), -1), np.full(len(a), np.nan)
    ok = biaya[r, c] < 1e9
    idx[r[ok]], jarak[r[ok]] = c[ok], D[r[ok], c[ok]]
    return idx, jarak


def periksa_peta(f):
    """Pratinjau peta klasifikasi unggahan (GeoTIFF band 1 = kelas 1-4)."""
    with rasterio.open(f) as r:
        if r.crs is None:
            raise ValueError("GeoTIFF tidak memiliki sistem koordinat.")
        st = max(1, max(r.width, r.height) // 1000)
        a = r.read(1, out_shape=(r.height // st or 1, r.width // st or 1))
        nilai = sorted(int(v) for v in np.unique(a)[:20])
        if not set(nilai) & {1, 2, 3, 4}:
            raise ValueError("Band 1 tidak berisi kode kelas 1-4.")
        return {"crs": str(r.crs), "ukuran": [r.width, r.height], "resolusi_m": round(abs(r.res[0]), 2), "nilai": nilai}


# ------------------------------------------------------------------ pilihan peta proyek
def opsi(p):
    hasil1 = p.output / "1_hasil"
    peta = [{"kunci": f"klasifikasi_{t}", "label": f"Peta klasifikasi {t}"} for t in p.tahun
            if (hasil1 / f"klasifikasi_{t}.tif").exists()]
    pr = []
    d = proyeksi.folder_keluaran(p) / "1_hasil"
    for f in sorted(d.glob("proyeksi_*_*.tif")) if d.exists() else []:
        m = re.fullmatch(r"proyeksi_([a-z]+)_(.+)_(\d{4})", f.stem)
        if m:
            pr.append({"kunci": f.stem, "algoritma": m.group(1), "skenario": m.group(2), "tahun": int(m.group(3))})
    awal = proyeksi.baca_pengaturan(p).get("tahun_akhir") if pr else None
    return {"peta": peta, "proyeksi": pr, "tahun_awal_proyeksi": awal}


def _sampel(path, lon, lat):
    with rasterio.open(path) as r:
        x, y = (lon, lat) if r.crs.to_epsg() == 4326 else _ke_crs(lon, lat, r.crs)
        rr, cc = rowcol(r.transform, x, y)
        rr, cc = np.asarray(rr), np.asarray(cc)
        ok = (rr >= 0) & (rr < r.height) & (cc >= 0) & (cc < r.width)
        v = np.zeros(len(lon), "int32")
        if ok.any():
            a = r.read(1)
            v[ok] = a[rr[ok], cc[ok]]
        if r.nodata is not None:
            v[v == r.nodata] = 0
    v[(v < 1) | (v > 4)] = 0
    return v


def _ke_crs(lon, lat, crs):
    g = gpd.GeoSeries(gpd.points_from_xy(lon, lat), crs=4326).to_crs(crs)
    return g.x.values, g.y.values


# ------------------------------------------------------------------ ukuran akurasi
def _akurasi(acuan, peta, w):
    W = np.zeros((4, 4))
    for a, b, x in zip(acuan, peta, w):
        W[a - 1, b - 1] += x                      # baris = acuan (lapangan), kolom = peta
    n = np.zeros((4, 4), int)
    for a, b in zip(acuan, peta):
        n[a - 1, b - 1] += 1
    P = W / W.sum()
    oa = np.trace(P)
    pe = float((P.sum(1) * P.sum(0)).sum())
    kappa = (oa - pe) / (1 - pe) if pe < 1 else 1.0
    n_ef = w.sum() ** 2 / (w ** 2).sum()           # ukuran sampel efektif (= n bila tanpa bobot)
    se = np.sqrt(oa * (1 - oa) / max(n_ef - 1, 1))
    kelas = []
    for i in range(4):
        if n[i].sum() or n[:, i].sum():
            kelas.append({"kode": i + 1, "n": int(n[i].sum()),
                          "PA": 100 * P[i, i] / P[i].sum() if P[i].sum() else None,
                          "UA": 100 * P[i, i] / P[:, i].sum() if P[:, i].sum() else None})
    return {"OA": 100 * oa, "OA_CI95": [100 * max(oa - 1.96 * se, 0), 100 * min(oa + 1.96 * se, 1)], "Kappa": kappa,
            "n": int(len(acuan)), "kelas": kelas, "matriks_n": n.tolist(),
            "matriks_pct": (100 * P).round(2).tolist()}


def _proyeksi(lap, awal, pr, w, lama=None):
    """lama: penanda bangunan lama (Terbangun di lapangan tetapi sudah ada sebelum tahun awal, terlewat peta awal) ->
    kesalahan peta awal, bukan proyeksi, sehingga tidak dinilai (seperti 02_olah_hasil_survei.py)."""
    m = (awal > 0) & (awal != 2) & (pr > 0)
    if lama is not None:
        m &= ~lama
    nyata, tebak, ww = lap[m] == 2, pr[m] == 2, w[m]
    hasil = np.select([nyata & tebak, nyata & ~tebak, ~nyata & tebak], ["benar berubah", "terlewat", "salah prediksi"], "benar tetap")
    s = {k: float(ww[hasil == k].sum()) for k in ("benar berubah", "terlewat", "salah prediksi", "benar tetap")}
    n = {k: int((hasil == k).sum()) for k in s}
    b, t, x = s["benar berubah"], s["terlewat"], s["salah prediksi"]
    return m, hasil, {"n_titik": int(m.sum()), "jumlah": n, "bobot": s,
                      "FoM": b / (b + t + x) if b + t + x else None,
                      "presisi": b / (b + x) if b + x else None, "kelengkapan": b / (b + t) if b + t else None,
                      "nyata_ha": b + t, "prediksi_ha": b + x}


# ------------------------------------------------------------------ jalankan
def jalankan(p, f_tabel, atur, f_peta=None, f_foto=None, f_desain=None, f_proyeksi=None, f_awal=None):
    """atur: {sheet, kolom: {kelas, lintang, bujur, kode?, bobot?, tanggal?, bangunan_lama?}, tanggal_mulai?, peta: kunci | "unggah" | None,
    proyeksi: kunci | "unggah" | None (unggah = f_proyeksi + f_awal peta awalnya, tahun di atur proyeksi_tahun/awal_tahun),
    desain_kolom: {kode, lintang, bujur, bobot?}, posisi: "desain" | "rekaman", batas_m}."""
    d, _, sheet = _baca(f_tabel, atur.get("sheet"))
    k = atur.get("kolom") or {}
    for wajib in ("kelas", "lintang", "bujur"):
        if not k.get(wajib) or k[wajib] not in d.columns:
            raise ValueError(f"Kolom {wajib} belum dipilih atau tidak ada di tabel.")
    n_awal = len(d)
    d = d.assign(_kelas=angka_kelas(d[k["kelas"]]).values,
                 _lat=pd.to_numeric(d[k["lintang"]], errors="coerce"), _lon=pd.to_numeric(d[k["bujur"]], errors="coerce"))
    catatan = []
    if atur.get("tanggal_mulai") and k.get("tanggal") in d.columns:   # mis. buang rekaman uji coba sebelum kegiatan
        tg = pd.to_datetime(d[k["tanggal"]], errors="coerce", utc=True).dt.tz_localize(None)
        lama = tg < pd.Timestamp(atur["tanggal_mulai"])
        if lama.sum():
            catatan.append(f"{int(lama.sum())} rekaman sebelum {atur['tanggal_mulai']} (uji coba) tidak dihitung.")
        d = d[~lama.values]
    kode_kol = k.get("kode") if k.get("kode") in d.columns else None
    d["_kode"] = d[kode_kol].astype(str).str.replace(r"\.0$", "", regex=True) if kode_kol else [str(i + 1) for i in range(len(d))]
    tanpa_kelas = int((~d._kelas.between(1, 4)).sum())
    d = d[d._kelas.between(1, 4) & d._lat.between(-90, 90) & d._lon.between(-180, 180)].copy()
    if tanpa_kelas:
        catatan.append(f"{tanpa_kelas} rekaman tanpa kelas 1–4 (kosong, 0 = tidak dapat ditentukan, atau belum divalidasi) tidak dihitung.")
    if d.empty:
        raise ValueError("Tidak ada titik dengan kelas 1–4 dan koordinat yang sah.")
    d["_lat_rek"], d["_lon_rek"] = d._lat, d._lon

    # padanan ke titik desain (opsional): posisi & bobot diambil dari titik desain
    bobot = k.get("bobot") if k.get("bobot") in d.columns else None
    d["_w"] = pd.to_numeric(d[bobot], errors="coerce") if bobot else 1.0
    d["_desain"], d["_jarak"] = "", np.nan
    if f_desain:
        dd, _, _ = _baca(f_desain, atur.get("desain_sheet"))
        kd = atur.get("desain_kolom") or {}
        t = _tebak(dd)
        kd = {x: kd.get(x) or t.get(x) for x in ("kode", "lintang", "bujur", "bobot")}
        if not (kd["lintang"] and kd["bujur"]):
            raise ValueError("Kolom lintang/bujur titik desain tidak ditemukan.")
        dd = dd.assign(_lintang=pd.to_numeric(dd[kd["lintang"]], errors="coerce"),
                       _bujur=pd.to_numeric(dd[kd["bujur"]], errors="coerce")).dropna(subset=["_lintang", "_bujur"]).reset_index(drop=True)
        batas = float(atur.get("batas_m") or 100)
        idx, jarak = padankan(d._lon.values, d._lat.values, dd, batas)
        lepas = idx < 0
        if lepas.sum():
            catatan.append(f"{int(lepas.sum())} rekaman tidak berpasangan dengan titik desain (lebih dari {batas:g} m atau titik desain sudah terpakai) dan tidak dihitung.")
        d, idx, jarak = d[~lepas].copy(), idx[~lepas], jarak[~lepas]
        dp = dd.iloc[idx]
        d["_desain"] = dp[kd["kode"]].astype(str).values if kd["kode"] else [str(i) for i in idx]
        d["_jarak"] = jarak
        if atur.get("posisi", "desain") == "desain":
            d["_lat"], d["_lon"] = dp._lintang.values, dp._bujur.values
        catatan.append(f"Padanan ke titik desain: {len(d)} rekaman, jarak median {np.nanmedian(jarak):.0f} m, maksimum {np.nanmax(jarak):.0f} m; "
                       f"kelas dibaca di posisi {'titik desain' if atur.get('posisi', 'desain') == 'desain' else 'rekaman lapangan'}.")
        # titik yang dirancang di luar penduga berbobot (mis. LBS non-sawah, titik pantau)
        if t.get("dihitung"):
            ikut = dp[t["dihitung"]].map(_ya_tidak).values
            if (~ikut).sum():
                catatan.append(f"{int((~ikut).sum())} titik bertanda tidak dihitung di desain (mis. LBS non-sawah atau titik pantau) dikeluarkan dari perhitungan berbobot.")
            d, dp = d[ikut].copy(), dp[ikut]
        if t.get("luas_sel") and t.get("sel"):
            # bobot dihitung ulang dari titik yang benar-benar terisi (utama maupun cadangan), seperti 02_olah_hasil_survei.py:
            # bobot = luas sel / titik terisi di sel; lalu disetarakan per grup agar luas sel tanpa titik terbagi ke sel lain di grup itu
            bobot = "dihitung ulang per sel (luas sel ÷ titik terisi; cadangan ikut)"
            sel = dp[t["sel"]].astype(str).values
            grup = dp[t["grup"]].astype(str).values if t.get("grup") else sel
            luas = pd.to_numeric(dp[t["luas_sel"]], errors="coerce").values
            n_sel = pd.Series(sel).map(pd.Series(sel).value_counts()).values
            w = luas / n_sel
            dd_ok = dd if not t.get("dihitung") else dd[dd[t["dihitung"]].map(_ya_tidak)]
            dd_sel = dd_ok.assign(_sel=dd_ok[t["sel"]].astype(str), _grup=(dd_ok[t["grup"]] if t.get("grup") else dd_ok[t["sel"]]).astype(str),
                                  _luas=pd.to_numeric(dd_ok[t["luas_sel"]], errors="coerce")).drop_duplicates("_sel")
            N_h = (pd.to_numeric(dd_ok.groupby(dd_ok[t["grup"]].astype(str))[t["luas_grup"]].first(), errors="coerce")
                   if t.get("grup") and t.get("luas_grup") else dd_sel.groupby("_grup")._luas.sum())
            jumlah = pd.Series(w).groupby(grup).transform("sum").values
            d["_w"] = w * pd.Series(grup).map(N_h).values / jumlah
            kosong = dd_sel[dd_sel._grup.isin(set(grup)) & ~dd_sel._sel.isin(set(sel))]._luas.sum()   # hanya grup yang punya titik
            catatan.append(f"Bobot per sel: {len(set(sel))} sel terisi; luas {kosong:,.0f} ha di sel tanpa titik dibagi ke sel lain "
                           f"di grup yang sama.".replace(",", "."))
        elif t.get("bobot") or kd["bobot"]:
            kb = kd["bobot"] or t["bobot"]
            bobot = f"{kb} (titik desain)"
            d["_w"] = pd.to_numeric(dp[kb], errors="coerce").values
    if bobot:
        nb = int((~(d._w > 0)).sum())
        if nb:
            catatan.append(f"{nb} titik tanpa bobot tidak dihitung (mis. titik di luar desain sampel berbobot).")
        d = d[d._w > 0]
    lap = d._kelas.astype(int).values
    lon, lat, w = d._lon.values, d._lat.values, d._w.astype(float).values
    kode = d._kode.values
    kol_lama = k.get("bangunan_lama") if k.get("bangunan_lama") in d.columns else None
    lama = d[kol_lama].map(_ya).values.astype(bool) if kol_lama else None

    out = {"waktu": datetime.now().isoformat(timespec="seconds"), "berkas": atur.get("nama_berkas") or Path(f_tabel).name, "sheet": sheet,
           "kolom": k, "berbobot": bool(bobot), "bobot_kolom": bobot, "n_baris": n_awal, "n_dipakai": int(len(d)),
           "catatan": catatan, "desain": bool(f_desain), "foto": bool(f_foto),
           "peta_kunci": atur.get("peta") or "", "proyeksi_kunci": atur.get("proyeksi") or "", "tanggal_mulai": atur.get("tanggal_mulai"),
           "posisi": atur.get("posisi") or "desain", "batas_m": atur.get("batas_m"), "desain_sheet": atur.get("desain_sheet"),
           "proyeksi_tahun": atur.get("proyeksi_tahun"), "awal_tahun": atur.get("awal_tahun")}
    titik = pd.DataFrame({"kode": kode, "kode_desain": d._desain.values, "jarak_desain_m": d._jarak.round(1).values,
                          "lintang": lat, "bujur": lon, "lintang_rekaman": d._lat_rek.values, "bujur_rekaman": d._lon_rek.values,
                          "lapangan": lap, "bobot": w})
    if f_foto:
        fx = indeks_foto(f_foto, kode)
        titik["foto"] = [fx.get(x, []) for x in kode]
        catatan.append(f"Foto lapangan: {sum(1 for x in kode if fx.get(x))} dari {len(kode)} titik punya foto.")

    # a) akurasi peta
    pk = atur.get("peta")
    if pk:
        if pk == "unggah":
            if not f_peta:
                raise ValueError("Peta yang diuji belum diunggah.")
            path, label = Path(f_peta), f"peta unggahan ({atur.get('nama_peta') or Path(f_peta).name})"
        else:
            if not re.fullmatch(r"klasifikasi_\d{4}", pk):
                raise ValueError("Pilihan peta tidak dikenal.")
            path, label = p.output / "1_hasil" / f"{pk}.tif", f"peta klasifikasi {pk[-4:]}"
        v = _sampel(path, lon, lat)
        ok = v > 0
        if (~ok).sum():
            out["catatan"].append(f"{int((~ok).sum())} titik berada di luar peta yang diuji.")
        if ok.sum() < 2:
            raise ValueError("Hampir semua titik berada di luar peta yang diuji.")
        out["peta"] = {"label": label, **_akurasi(lap[ok], v[ok], w[ok])}
        titik["peta"] = v

    # b) validasi proyeksi
    kp = atur.get("proyeksi")
    if kp:
        if kp == "unggah":
            if not (f_proyeksi and f_awal):
                raise ValueError("Unggah peta proyeksi dan peta awal proyeksinya (GeoTIFF kelas 1–4).")
            th = lambda v: int(v) if str(v or "").strip().isdigit() else None
            awal_th = th(atur.get("awal_tahun"))
            tanpa_ext = lambda s: re.sub(r"\.tiff?$", "", str(s), flags=re.I)
            x = {"kunci": "unggah", "algoritma": "unggah", "skenario": tanpa_ext(atur.get("nama_proyeksi") or Path(f_proyeksi).name),
                 "tahun": th(atur.get("proyeksi_tahun")), "unggah": True, "nama_awal": tanpa_ext(atur.get("nama_awal") or Path(f_awal).name)}
            f_aw, f_pr = Path(f_awal), Path(f_proyeksi)
        else:
            o = opsi(p)
            x = next((r for r in o["proyeksi"] if r["kunci"] == kp), None)
            if not x:
                raise ValueError("Pilihan proyeksi tidak dikenal.")
            awal_th = o["tahun_awal_proyeksi"]
            f_aw, f_pr = p.output / "1_hasil" / f"klasifikasi_{awal_th}.tif", proyeksi.folder_keluaran(p) / "1_hasil" / f"{kp}.tif"
        awal = _sampel(f_aw, lon, lat)
        pr = _sampel(f_pr, lon, lat)
        lama_ok = (lama & (lap == 2) & (awal > 0) & (awal != 2)) if lama is not None else None
        m, hasil, r = _proyeksi(lap, awal, pr, w, lama_ok)
        if lama_ok is not None:
            r["n_bangunan_lama"] = int(lama_ok.sum())
            r["bangunan_lama_ha"] = float(w[lama_ok].sum())
            out["catatan"].append(f"{int(lama_ok.sum())} titik bangunan lama (kolom {kol_lama}: Terbangun di lapangan, sudah ada sebelum "
                                  f"{awal_th or 'tahun awal'} tetapi terlewat peta awal) tidak dinilai dalam validasi proyeksi.")
        out["proyeksi"] = {**x, "tahun_awal": awal_th, **r}
        titik["awal"] = awal
        titik["proyeksi"] = pr
        titik["hasil_proyeksi"] = np.where(awal == 2, "sudah terbangun (tidak dinilai)", "")
        if lama_ok is not None:
            titik.loc[lama_ok, "hasil_proyeksi"] = "bangunan lama (tidak dinilai)"
        titik.loc[m, "hasil_proyeksi"] = hasil
    if not pk and not kp:
        raise ValueError("Pilih peta dan/atau proyeksi yang akan diuji.")

    # simpan
    fo = folder(p)
    fo.mkdir(parents=True, exist_ok=True)
    out["titik"] = titik.round(6).to_dict("records")
    (fo / "hasil.json").write_text(json.dumps(out, ensure_ascii=False, default=float), encoding="utf-8")
    if "foto" in titik:
        titik["foto"] = titik.foto.map(lambda x: "; ".join(Path(f).name for f in x))
    g = gpd.GeoDataFrame(titik, geometry=gpd.points_from_xy(titik.bujur, titik.lintang), crs=4326)
    if (fo / "titik_validasi.geojson").exists():
        (fo / "titik_validasi.geojson").unlink()
    g.to_file(fo / "titik_validasi.geojson", driver="GeoJSON")
    with pd.ExcelWriter(fo / "hasil_validasi_lapangan.xlsx") as xw:
        info = [("Berkas", out["berkas"]), ("Titik dipakai", out["n_dipakai"]), ("Berbobot", "ya" if bobot else "tidak")]
        if "peta" in out:
            a = out["peta"]
            info += [("Peta diuji", a["label"]), ("Overall Accuracy (%)", round(a["OA"], 1)),
                     ("CI95 OA (%)", f"{a['OA_CI95'][0]:.1f}–{a['OA_CI95'][1]:.1f}"), ("Kappa", round(a["Kappa"], 3))]
            pd.DataFrame([{"Kelas": KELAS[r["kode"]], "n": r["n"], "Producer's Accuracy (%)": r["PA"], "User's Accuracy (%)": r["UA"]}
                          for r in a["kelas"]]).round(1).to_excel(xw, sheet_name="PA_UA", index=False)
            nm = [KELAS[i] for i in (1, 2, 3, 4)]
            pd.DataFrame(a["matriks_n"], index=[f"Lapangan: {x}" for x in nm], columns=[f"Peta: {x}" for x in nm]).to_excel(xw, sheet_name="Confusion_Matrix")
        if "proyeksi" in out:
            r = out["proyeksi"]
            info += [("Proyeksi diuji", f"proyeksi unggahan {r['skenario']} (peta awal {r['nama_awal']})" if r.get("unggah")
                      else f"{r['algoritma']} {r['skenario']} {r['tahun']} (dari peta {r['tahun_awal']})"),
                     ("FoM", r["FoM"]), ("Presisi", r["presisi"]), ("Kelengkapan", r["kelengkapan"])]
            if "n_bangunan_lama" in r:
                info += [("Bangunan lama (tidak dinilai)", f"{r['n_bangunan_lama']} titik")]
            pd.DataFrame([{"Hasil": h, "Jumlah titik": r["jumlah"][h], "Bobot": r["bobot"][h]} for h in r["jumlah"]]
                         ).to_excel(xw, sheet_name="Validasi_proyeksi", index=False)
        pd.DataFrame(info + [("Catatan", c) for c in out["catatan"]], columns=["Butir", "Nilai"]).to_excel(xw, sheet_name="Ringkasan", index=False)
        titik.to_excel(xw, sheet_name="Titik", index=False)
    return out


def baca(p):
    f = folder(p) / "hasil.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


# =============================================================================
# DESAIN TITIK VALIDASI LAPANGAN (acak berstrata) -> berkas tim lapangan + titik desain proyek
# =============================================================================
STRATA_DESAIN = {
    "T1": "Terbangun tetap",
    "T2": "Diprediksi jadi terbangun",
    "K1": "Sawah LBS (diprediksi tetap)",
    "K2": "Kelas 4 bukan LBS (diprediksi tetap)",
    "V": "Vegetasi tertutup (diprediksi tetap)",
}


def folder_desain(p):
    return folder(p) / "desain_titik"


def _jalan_m(p):
    """Jarak ke jalan (m) dari raster faktor proyeksi (bila RBI diunggah), atau None."""
    for f in sorted((proyeksi.folder_keluaran(p) / "3_proses").glob("faktor_pendorong_*.tif")):
        with rasterio.open(f) as r:
            jl = [i + 1 for i, n in enumerate(r.descriptions) if n in ("jarak_jalan_lokal_m", "jarak_jalan_utama_m")]
            if jl:
                return np.min(np.stack([r.read(i).astype("float32") for i in jl]), axis=0)
    return None


def _ada_jalan(p):
    for f in sorted((proyeksi.folder_keluaran(p) / "3_proses").glob("faktor_pendorong_*.tif")):
        with rasterio.open(f) as r:
            if {"jarak_jalan_lokal_m", "jarak_jalan_utama_m"} & set(r.descriptions):
                return True
    return False


def info_desain(p):
    f = folder_desain(p) / "desain.json"
    return {"hasil": json.loads(f.read_text(encoding="utf-8")) if f.exists() else None,
            "jalan_tersedia": _ada_jalan(p), "ada_proyeksi": bool(opsi(p)["proyeksi"])}


def _awalan_kode(nama_w):
    """Awalan kode titik per wilayah, mis. Badung -> BAD, Kota Denpasar -> DEN (unik)."""
    awalan, dipakai = {}, set()
    for nw in nama_w:
        a = re.sub(r"[^A-Z]", "", nw.upper().replace("KOTA ", "").replace("KABUPATEN ", ""))[:3] or "TTK"
        a = a.ljust(3, "X")
        while a in dipakai:
            a = a[:2] + (chr(ord(a[2]) + 1) if a[2] < "Z" else "A")
        dipakai.add(a)
        awalan[nw] = a
    return awalan


def desain_titik(p, atur):
    """atur: {titik_per_strata, porsi_cadangan, jarak_min_m, jarak_jalan_m (kosong = tanpa syarat), acak, proyeksi (kunci)}.
    Strata dari peta awal proyeksi + proyeksi + LBS proyek, per wilayah (kolom wilayah batas proyek)."""
    import tempfile
    import zipfile
    from rasterio import features
    pembagian = atur.get("pembagian") or "akar_luas"           # "akar_luas" = sebanding akar luas strata; "sama" = sama rata
    n_sama = int(atur.get("titik_per_strata") or 15)
    n_wil = int(atur.get("titik_per_wilayah") or 75)
    n_min = int(atur.get("min_per_strata") if atur.get("min_per_strata") is not None else 8)
    porsi_cad = float(atur.get("porsi_cadangan") or 0)
    jarak_min = float(atur.get("jarak_min_m") or 0)
    jarak_jalan = atur.get("jarak_jalan_m")
    acak = int(atur.get("acak") or 2026)
    rng = np.random.default_rng(acak)
    if pembagian not in ("akar_luas", "sama"):
        raise ValueError("Pembagian titik harus akar_luas atau sama.")
    if not 1 <= (n_wil if pembagian == "akar_luas" else n_sama) <= 2000 or not 0 <= n_min <= 500:
        raise ValueError("Jumlah titik di luar batas wajar.")
    if not 0 <= porsi_cad <= 1:
        raise ValueError("Porsi cadangan harus 0–100%.")

    o = opsi(p)
    pr_kunci = atur.get("proyeksi") or next((x["kunci"] for x in sorted(o["proyeksi"], key=lambda x: x["tahun"])
                                            if x["algoritma"] == "logistik" and x["skenario"] == "BAU"), None)
    if pr_kunci and not any(x["kunci"] == pr_kunci for x in o["proyeksi"]):
        raise ValueError("Pilihan proyeksi tidak dikenal.")
    peta_ada = [t for t in p.tahun if (p.output / "1_hasil" / f"klasifikasi_{t}.tif").exists()]
    if not peta_ada:
        raise ValueError("Proyek belum punya peta klasifikasi.")
    th_awal = o["tahun_awal_proyeksi"] if pr_kunci else max(peta_ada)
    with rasterio.open(p.output / "1_hasil" / f"klasifikasi_{th_awal}.tif") as r:
        awal, prof = r.read(1), r.profile
    if pr_kunci:
        with rasterio.open(proyeksi.folder_keluaran(p) / "1_hasil" / f"{pr_kunci}.tif") as r:
            pr = r.read(1)
    else:
        pr = awal.copy()                                           # tanpa proyeksi: strata dari peta saja
    bentuk, T = awal.shape, prof["transform"]

    def raster(gdf, nilai=None):
        g = gdf.to_crs(prof["crs"])
        nilai = nilai if nilai is not None else [1] * len(g)
        isi = [(geom, v) for geom, v in zip(g.geometry, nilai) if geom is not None and not geom.is_empty]
        if not isi:
            return np.zeros(bentuk, "int32")
        return features.rasterize(isi, out_shape=bentuk, transform=T, fill=0, dtype="int32")

    batas = gpd.read_file(p.batas)
    kol = p.cfg.get("kolom_wilayah") or "wilayah"
    nama_w = batas[kol].astype(str).tolist() if kol in batas else [f"Wilayah {i + 1}" for i in range(len(batas))]
    wil = raster(batas, list(range(1, len(batas) + 1)))
    lbs = np.zeros(bentuk, bool)
    if p.lbs and p.lbs.exists():
        lapisan = p.cfg.get("lbs_layer")
        crs_lbs = gpd.read_file(p.lbs, layer=lapisan, rows=1).crs
        kotak = tuple(batas.to_crs(crs_lbs).total_bounds)
        L = gpd.read_file(p.lbs, layer=lapisan, bbox=kotak)
        if len(L):
            lbs = raster(L).astype(bool)
    sah = (awal > 0) & (pr > 0) & (wil > 0)
    catatan = [f"Strata dari peta {th_awal}" + (f" dan proyeksi {pr_kunci.replace('proyeksi_', '').replace('_', ' ')}" if pr_kunci
               else " saja (proyek belum punya proyeksi, strata T2 tidak dibuat)") + ("; sawah dari LBS proyek." if lbs.any() else "; tanpa LBS (strata K1 kosong).")]
    if jarak_jalan not in (None, "", 0):
        jl = _jalan_m(p)
        if jl is None:
            catatan.append("Syarat jarak ke jalan diabaikan karena RBI belum diunggah di langkah 6.")
        else:
            sah &= jl <= float(jarak_jalan)
            catatan.append(f"Hanya lokasi ≤ {float(jarak_jalan):g} m dari jalan RBI.")
    mask = {"T1": awal == 2, "T2": np.isin(awal, (3, 4)) & (pr == 2), "K1": (awal == 4) & (pr == 4) & lbs,
            "K2": (awal == 4) & (pr == 4) & ~lbs, "V": (awal == 3) & (pr == 3)}
    if not pr_kunci:
        mask.pop("T2")

    luas_px = abs(T.a * T.e) / 1e4
    xy_pilih = np.empty((0, 2))
    baris, rekap = [], []
    for wi, nw in enumerate(nama_w, start=1):
        mw = {s: m & sah & (wil == wi) for s, m in mask.items()}
        luas_s = {s: float(m.sum() * luas_px) for s, m in mw.items()}
        ada = {s: a for s, a in luas_s.items() if a > 0}
        if pembagian == "akar_luas" and ada:                     # jatah sebanding akar luas, dengan minimum per strata
            akar = {s: np.sqrt(a) for s, a in ada.items()}
            jatah = {s: max(n_min, int(round(n_wil * v / sum(akar.values())))) for s, v in akar.items()}
        else:
            jatah = {s: n_sama for s in ada}
        for s, m in mw.items():
            luas = luas_s[s]
            n_utama = jatah.get(s, 0)
            n_c = int(np.ceil(n_utama * porsi_cad))
            ambil = []
            for i in rng.permutation(np.flatnonzero(m))[:200000]:
                r_, c_ = divmod(int(i), bentuk[1])
                xy = np.array([T.c + (c_ + 0.5) * T.a, T.f + (r_ + 0.5) * T.e])
                if jarak_min and len(xy_pilih) and np.hypot(*(xy_pilih - xy).T).min() < jarak_min:
                    continue
                xy_pilih = np.vstack([xy_pilih, xy])
                ambil.append(xy)
                if len(ambil) == n_utama + n_c:
                    break
            n_u = min(n_utama, len(ambil))
            for j, (x, y) in enumerate(ambil):
                baris.append({"wilayah": nw, "strata": s, "jenis": "utama" if j < n_u else "cadangan", "x": x, "y": y,
                              "luas_sel_ha": round(luas, 3)})
            rekap.append({"wilayah": nw, "strata": s, "nama_strata": STRATA_DESAIN[s], "luas_ha": round(luas, 1),
                          "utama": n_u, "cadangan": len(ambil) - n_u, "ha_per_titik": round(luas / n_u, 1) if n_u else None})
    if not baris:
        raise ValueError("Tidak ada lokasi yang memenuhi syarat (periksa jarak ke jalan atau peta proyek).")

    t = pd.DataFrame(baris).sample(frac=1, random_state=acak)
    t = t.sort_values(["wilayah", "jenis"], ascending=[True, False], kind="stable").reset_index(drop=True)
    awalan = _awalan_kode(nama_w)
    t["kode_titik"] = [f"{awalan[w]}-{i:03d}" for w, i in zip(t.wilayah, t.groupby("wilayah").cumcount() + 1)]
    g = gpd.GeoDataFrame(t, geometry=gpd.points_from_xy(t.x, t.y), crs=prof["crs"])
    w84 = g.to_crs(4326)
    t["lintang"], t["bujur"] = w84.geometry.y.round(7).values, w84.geometry.x.round(7).values
    sel_id = {k: i + 1 for i, k in enumerate(sorted(set(zip(t.wilayah, t.strata))))}
    t["sel"] = [sel_id[k] for k in zip(t.wilayah, t.strata)]
    t["grup"], t["luas_grup_ha"], t["dihitung"] = t.sel, t.luas_sel_ha, "ya"
    n_u_sel = t[t.jenis == "utama"].groupby("sel").size()
    t["bobot_ha_per_titik"] = (t.luas_sel_ha / t.sel.map(n_u_sel).fillna(1)).round(2)

    fo = folder_desain(p)
    fo.mkdir(parents=True, exist_ok=True)
    for f in fo.glob("*"):
        if f.is_file():
            f.unlink()
    kunci = t[["kode_titik", "wilayah", "jenis", "strata", "lintang", "bujur", "sel", "luas_sel_ha", "grup", "luas_grup_ha",
               "dihitung", "bobot_ha_per_titik"]]
    with pd.ExcelWriter(fo / "kunci_desain_titik_validasi.xlsx") as x:
        kunci.to_excel(x, sheet_name="Titik", index=False)
        pd.DataFrame(rekap).to_excel(x, sheet_name="Strata", index=False)
    lap = w84[["kode_titik", "wilayah", "jenis", "geometry"]].reset_index(drop=True)
    lap.to_file(fo / "titik_validasi_lapangan.kml", driver="KML")
    lap.to_file(fo / "titik_validasi_lapangan.geojson", driver="GeoJSON")
    with tempfile.TemporaryDirectory() as tmp:
        g[["kode_titik", "wilayah", "jenis", "geometry"]].to_file(Path(tmp) / "titik_validasi_lapangan.shp")
        with zipfile.ZipFile(fo / "titik_validasi_lapangan_shp.zip", "w", zipfile.ZIP_DEFLATED) as z:
            for f in Path(tmp).glob("titik_validasi_lapangan.*"):
                z.write(f, f.name)
    with pd.ExcelWriter(fo / "isian_validasi_lapangan.xlsx") as x:
        t[["kode_titik", "wilayah", "jenis", "lintang", "bujur"]].assign(kelas_lapangan="", catatan="").to_excel(x, sheet_name="Isian", index=False)
        pd.DataFrame({"kode": [0, 1, 2, 3, 4], "kelas": ["Tidak dapat ditentukan"] + list(KELAS.values())}).to_excel(x, sheet_name="Kode_Kelas", index=False)
    # titik desain proyek -> otomatis dipakai validasi lapangan (padanan, posisi desain, bobot per sel)
    simpan = p.folder / "unggahan" / "validasi"
    simpan.mkdir(parents=True, exist_ok=True)
    for f in simpan.glob("desain.*"):
        f.unlink()
    shutil.copy2(fo / "kunci_desain_titik_validasi.xlsx", simpan / "desain.xlsx")
    nf = simpan / "nama.json"
    nama = json.loads(nf.read_text(encoding="utf-8")) if nf.exists() else {}
    nama["desain"] = "kunci_desain_titik_validasi.xlsx (dibuat di dashboard)"
    nf.write_text(json.dumps(nama, ensure_ascii=False), encoding="utf-8")
    hasil = {"waktu": datetime.now().isoformat(timespec="seconds"), "atur": {**atur, "proyeksi": pr_kunci}, "tahun_awal": th_awal,
             "n_utama": int((t.jenis == "utama").sum()), "n_cadangan": int((t.jenis == "cadangan").sum()), "rekap": rekap,
             "catatan": catatan, "berkas": sorted(f.name for f in fo.glob("*")),
             "titik": t[["kode_titik", "wilayah", "jenis", "strata", "lintang", "bujur"]].to_dict("records")}
    (fo / "desain.json").write_text(json.dumps(hasil, ensure_ascii=False, default=float), encoding="utf-8")
    return hasil


# =============================================================================
# TITIK UJI ACAK UNTUK AKURASI KLASIFIKASI (strata = kelas peta) -> dilabeli dari citra resolusi tinggi
# =============================================================================
def folder_titik_uji(p):
    return p.output / "titik_uji_akurasi"


def info_titik_uji(p):
    f = folder_titik_uji(p) / "titik_uji.json"
    return {"hasil": json.loads(f.read_text(encoding="utf-8")) if f.exists() else None,
            "tahun": [t for t in p.tahun if (p.output / "1_hasil" / f"klasifikasi_{t}.tif").exists()]}


def titik_uji(p, atur):
    """atur: {tahun, titik_per_kelas, jarak_min_m, acak}. Titik acak berstrata per kelas peta (Olofsson dkk. 2014)."""
    th = int(atur.get("tahun") or max(info_titik_uji(p)["tahun"]))
    n = int(atur.get("titik_per_kelas") or 50)
    jarak_min = float(atur.get("jarak_min_m") or 0)
    acak = int(atur.get("acak") or 42)
    if not 1 <= n <= 1000:
        raise ValueError("Titik per kelas harus 1–1000.")
    f = p.output / "1_hasil" / f"klasifikasi_{th}.tif"
    if not f.exists():
        raise ValueError(f"Peta klasifikasi {th} belum ada.")
    with rasterio.open(f) as r:
        peta, prof = r.read(1), r.profile
    T, rng = prof["transform"], np.random.default_rng(acak)
    luas_px = abs(T.a * T.e) / 1e4
    xy_pilih, baris, rekap = np.empty((0, 2)), [], []
    for k in (1, 2, 3, 4):
        m = peta == k
        luas = float(m.sum() * luas_px)
        ambil = []
        for i in rng.permutation(np.flatnonzero(m))[:200000]:
            r_, c_ = divmod(int(i), peta.shape[1])
            xy = np.array([T.c + (c_ + 0.5) * T.a, T.f + (r_ + 0.5) * T.e])
            if jarak_min and len(xy_pilih) and np.hypot(*(xy_pilih - xy).T).min() < jarak_min:
                continue
            xy_pilih = np.vstack([xy_pilih, xy])
            ambil.append(xy)
            if len(ambil) == n:
                break
        baris += [{"kelas_peta": k, "x": x, "y": y, "luas_sel_ha": round(luas, 3)} for x, y in ambil]
        rekap.append({"kelas": k, "nama_kelas": KELAS[k], "luas_ha": round(luas, 1), "titik": len(ambil),
                      "ha_per_titik": round(luas / len(ambil), 1) if ambil else None})
    if not baris:
        raise ValueError("Peta tidak berisi kelas 1–4.")
    t = pd.DataFrame(baris).sample(frac=1, random_state=acak).reset_index(drop=True)   # urutan acak: pelabel tidak menebak kelas
    t.insert(0, "kode_titik", [f"UJI-{i + 1:03d}" for i in range(len(t))])
    g = gpd.GeoDataFrame(t, geometry=gpd.points_from_xy(t.x, t.y), crs=prof["crs"])
    w84 = g.to_crs(4326)
    t["lintang"], t["bujur"] = w84.geometry.y.round(7).values, w84.geometry.x.round(7).values
    t["sel"] = t["grup"] = t.kelas_peta
    t["luas_grup_ha"], t["dihitung"] = t.luas_sel_ha, "ya"
    t["bobot_ha_per_titik"] = (t.luas_sel_ha / t.groupby("sel").kode_titik.transform("size")).round(2)

    fo = folder_titik_uji(p)
    fo.mkdir(parents=True, exist_ok=True)
    for x in fo.glob("*"):
        if x.is_file():
            x.unlink()
    w84[["kode_titik", "geometry"]].reset_index(drop=True).to_file(fo / "titik_uji.kml", driver="KML")
    with pd.ExcelWriter(fo / "isian_pelabel.xlsx") as x:                 # buta: tanpa kelas peta
        t[["kode_titik", "lintang", "bujur"]].assign(kelas_acuan="", catatan="").to_excel(x, sheet_name="Isian", index=False)
        pd.DataFrame({"kode": [0, 1, 2, 3, 4], "kelas": ["Tidak dapat ditentukan"] + list(KELAS.values())}).to_excel(x, sheet_name="Kode_Kelas", index=False)
    with pd.ExcelWriter(fo / "kunci_titik_uji.xlsx") as x:               # analis saja
        t[["kode_titik", "kelas_peta", "lintang", "bujur", "sel", "luas_sel_ha", "grup", "luas_grup_ha", "dihitung",
           "bobot_ha_per_titik"]].to_excel(x, sheet_name="Titik", index=False)
        pd.DataFrame(rekap).to_excel(x, sheet_name="Strata", index=False)
    hasil = {"waktu": datetime.now().isoformat(timespec="seconds"), "atur": {**atur, "tahun": th}, "n": len(t), "rekap": rekap,
             "berkas": sorted(x.name for x in fo.glob("*"))}
    (fo / "titik_uji.json").write_text(json.dumps(hasil, ensure_ascii=False, default=float), encoding="utf-8")
    return hasil
