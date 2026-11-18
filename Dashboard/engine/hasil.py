"""
=====================================================================================
HASIL.PY — MEMBACA HASIL PROYEK UNTUK DASHBOARD (luas, akurasi, QC, tile peta)
=====================================================================================
Hanya MEMBACA folder proyek (kecuali file overview .ovr untuk mempercepat peta dan
cache qc.json). Dipakai server.py; bisa juga dipanggil langsung untuk cek:
    jalankan.bat engine\\hasil.py <folder_proyek>
=====================================================================================
"""
import io, json, math, re, sys
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
import pandas as pd
import rasterio
from rasterio.warp import reproject, transform as tr_koord
from rasterio.enums import Resampling
from rasterio.transform import from_bounds
from PIL import Image

from proyek import Proyek

KELAS = {1: "Badan Air", 2: "Lahan Terbangun", 3: "Vegetasi Tertutup", 4: "Sawah & Vegetasi/Lahan Terbuka"}
# Warna kelas di dashboard (tema gelap BhumiLens): lolos uji buta warna & beda warna normal;
# kuning sengaja sedikit di atas batas kecerahan agar tetap terbaca "kuning sawah" (CLAUDE.md 2026-10-08)
WARNA = {1: "#3987e5", 2: "#e66767", 3: "#1f9a1f", 4: "#e6a300"}
FAKTOR_OVR = [2, 4, 8, 16, 32]


# =============================================================================
# BAGIAN 1: Ringkasan proyek & statistik dari file xlsx
# =============================================================================
def _excel(f, sheet, **kw):
    try:
        return pd.read_excel(f, sheet_name=sheet, **kw)
    except (FileNotFoundError, ValueError):
        return None


def _bersih(x):
    """NaN/numpy -> tipe JSON."""
    if isinstance(x, dict):
        return {str(k): _bersih(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_bersih(v) for v in x]
    if isinstance(x, (np.floating, float)):
        return None if not np.isfinite(x) else round(float(x), 4)
    if isinstance(x, np.integer):
        return int(x)
    return x


def info(p):
    g = p.grid()
    hasil = p.output / "1_hasil"
    peta = {th: (hasil / f"klasifikasi_{th}.tif").exists() for th in p.tahun}
    import geopandas as gpd
    b = gpd.read_file(p.batas)
    return _bersih({
        "id": p.folder.name, "nama": p.nama, "tahun": p.tahun, "musim": p.musim,
        "luas_aoi_ha": float(b.area.sum() / 1e4), "wilayah": b["wilayah"].tolist(),
        "grid": g, "lbs": bool(p.lbs), "poligon_uji": bool(p.poligon_uji and p.poligon_uji.exists()),
        "data": {f.name: f.exists() for *_, f in p.daftar_unduhan()},
        "peta": peta, "ada_hasil": any(peta.values()),
        "unduh": [f.relative_to(p.output).as_posix() for f in sorted(hasil.glob("*"))
                  if f.suffix in (".tif", ".xlsx")] if hasil.exists() else [],
    })


def statistik(p):
    f = p.output / "1_hasil" / "luas_tutupan_lahan.xlsx"
    if not f.exists():
        return None
    L = pd.read_excel(f, sheet_name="Luas_ha", index_col=0)
    th = [c for c in L.columns if not str(c).endswith("(%)")]
    out = {"tahun": [int(t) for t in th], "kelas": KELAS, "warna": WARNA,
           "luas": {str(int(t)): {k: float(L.loc[KELAS[k], t]) for k in KELAS} for t in th},
           "total": {str(int(t)): float(L.loc["Total", t]) for t in th}}
    W = _excel(f, "Per_Kabkota_ha", index_col=0, header=[0, 1])
    if W is not None:
        W = W.dropna(how="all")
        out["wilayah"] = {str(w): {str(int(t)): {k: float(W.loc[w, (t, KELAS[k])]) for k in KELAS}
                                   for t in W.columns.get_level_values(0).unique()} for w in W.index}
    if len(th) >= 2:
        M = _excel(f, f"Perubahan_{int(th[0])}_{int(th[-1])}_ha", index_col=0)
        if M is not None:
            out["perubahan"] = {"dari": int(th[0]), "ke": int(th[-1]), "matriks": M.values.tolist()}
    return _bersih(out)


def akurasi(p):
    out = {}
    for th in p.tahun:
        f = p.output / "1_hasil" / f"akurasi_poligon_{th}.xlsx"
        if not f.exists():
            continue
        R = pd.read_excel(f, sheet_name="Ringkasan", index_col=0).iloc[:, 0]
        PU = pd.read_excel(f, sheet_name="PA_UA")
        CM = pd.read_excel(f, sheet_name="Confusion_Matrix_mayoritas", index_col=0)
        k = list(KELAS)
        out[str(th)] = {
            "ringkasan": {i: (v if isinstance(v, str) else float(v)) for i, v in R.items()},
            "kelas": [{"kode": int(r.kode), "n": int(r.n_poligon_acuan),
                       "PA": r["PA_mayoritas_%"], "UA": r["UA_mayoritas_%"]} for _, r in PU.iterrows()],
            "matriks": CM.iloc[:len(k), :len(k)].values.tolist(),
            "per_wilayah": (_excel(f, "Per_Kabkota", index_col=0).iloc[:, :2].reset_index().values.tolist()
                            if _excel(f, "Per_Kabkota") is not None else []),
        }
    return _bersih(out) or None


def kesesuaian(p):
    """Perkiraan kesesuaian peta dengan ESA WorldCover (engine/worldcover.py); None bila belum dihitung."""
    f = p.output / "2_cek" / "kesesuaian_worldcover.json"
    if not f.exists():
        return None
    return json.loads(f.read_text(encoding="utf-8"))


# =============================================================================
# BAGIAN 2: Pemeriksaan otomatis (QC) -> daftar peringatan untuk dashboard
# -----------------------------------------------------------------------------
# tingkat: "info" | "peringatan" | "kritis". Dihitung dari raster pada level
# overview (cepat), disimpan di output/qc.json dan dihitung ulang bila file berubah.
# =============================================================================
def _baca_kasar(path, band=1, faktor=8):
    with rasterio.open(path) as s:
        h, w = max(1, s.height // faktor), max(1, s.width // faktor)
        return s.read(band, out_shape=(h, w), resampling=Resampling.nearest), s.nodata


def _aoi_kasar(p, shape):
    import geopandas as gpd
    from rasterio.features import rasterize
    g = p.grid()
    t = from_bounds(g["x0"], g["y0"] - g["tinggi"] * g["res"], g["x0"] + g["lebar"] * g["res"], g["y0"],
                    shape[1], shape[0])
    return rasterize(gpd.read_file(p.batas).geometry, shape, transform=t, dtype="uint8").astype(bool)


def qc(p):
    sumber = [f for *_, f in p.daftar_unduhan()] + list((p.output / "1_hasil").glob("*")) + \
             [p.output / "3_proses" / "rekap_sampel_konsensus.csv", p.output / "3_proses" / "kelas_tanpa_sampel.json",
              p.folder / "proyek.yaml"]
    tanda = "v3|" + str(sum(f.stat().st_mtime for f in sumber if f.exists()))   # v2 = teks pesan baku
    cache = p.output / "qc.json"
    if cache.exists():
        c = json.loads(cache.read_text())
        if c.get("tanda") == tanda:
            return c["daftar"]
    d = []
    tambah = lambda tk, kode, pesan: d.append({"tingkat": tk, "kode": kode, "pesan": pesan})
    angka = lambda x, n=1: f"{x:,.{n}f}".replace(",", "_").replace(".", ",").replace("_", ".")   # format Indonesia

    luas = info(p)["luas_aoi_ha"]
    if luas > 500_000:
        tambah("info", "aoi_besar", f"Wilayah kajian seluas {angka(luas, 0)} ha; pengunduhan data dari Google Earth Engine dapat memerlukan waktu beberapa jam.")
    if not p.lbs:
        tambah("peringatan", "tanpa_lbs", "Data LBS tidak tersedia. Sampel kelas sawah hanya berasal dari "
               "Dynamic World sehingga pemetaan sawah kurang akurat. Unggah LBS apabila tersedia.")
    if not (p.poligon_uji and p.poligon_uji.exists()):
        tambah("info", "tanpa_uji", "Poligon uji belum tersedia sehingga akurasi peta belum dapat dihitung. "
               "Hasil cross validation pada folder 3_proses bukan merupakan akurasi peta.")

    for th in p.tahun:
        for m in p.musim:
            f = p.citra(th, m)
            if f.exists():
                a, nd = _baca_kasar(f)
                aoi = _aoi_kasar(p, a.shape)
                kosong = 100 * ((a == nd) & aoi).sum() / max(aoi.sum(), 1)
                if kosong > 1:
                    tambah("kritis" if kosong > 10 else "peringatan", f"citra_kosong_{th}_{m}",
                           f"Citra {th} ({m}): {angka(kosong)}% wilayah kajian tidak memiliki data, akibat tutupan awan atau tidak adanya akuisisi.")
        f = p.dw(th)
        if f.exists():
            n, nd = _baca_kasar(f, band=15)
            aoi = _aoi_kasar(p, n.shape)
            sedikit = 100 * ((n < 3) | (n == nd))[aoi].mean()
            med = float(np.median(n[aoi & (n != nd)])) if (aoi & (n != nd)).any() else 0
            if sedikit > 5:
                tambah("peringatan", f"dw_jarang_{th}",
                       f"Dynamic World {th}: {angka(sedikit, 0)}% wilayah kajian diamati kurang dari tiga kali "
                       f"(median {angka(med, 0)} kali); sampel konsensus tidak diambil pada area tersebut.")
        f = p.output / "2_cek" / f"confidence_{th}.tif"
        if f.exists():
            c, nd = _baca_kasar(f)
            ok = c != nd
            rendah = 100 * (c[ok] < 60).mean() if ok.any() else 0
            if rendah > 20:
                tambah("peringatan", f"confidence_{th}",
                       f"Peta {th}: {angka(rendah, 0)}% piksel memiliki confidence di bawah 60. Periksa area tersebut pada lapisan confidence.")

    rk = p.output / "3_proses" / "rekap_sampel_konsensus.csv"
    if rk.exists():
        R = pd.read_csv(rk, encoding="utf-8-sig")
        if not p.lbs:                                              # sudah diwakili peringatan "tanpa_lbs"
            R = R[R["sub"] != 41]
        # Nama sub-sumber dari rekap Klasifikasi -> bahasa baku untuk tampilan
        NAMA_SUMBER = {"Badan Air - dalam AoI": "Badan Air (di dalam wilayah kajian)",
                       "Badan Air - luar AoI": "Badan Air (di luar wilayah kajian)",
                       "Terbangun (DW)": "Lahan Terbangun (Dynamic World)",
                       "Vegetasi Tertutup (DW)": "Vegetasi Tertutup (Dynamic World)",
                       "Kelas 4 - dalam LBS": "Sawah dan Vegetasi/Lahan Terbuka (di dalam LBS)",
                       "Kelas 4 - luar LBS (DW)": "Sawah dan Vegetasi/Lahan Terbuka (di luar LBS, Dynamic World)",
                       "Poligon digitasi (latih)": "Poligon digitasi (latih)"}
        R["sumber"] = R["sumber"].map(lambda x: NAMA_SUMBER.get(x, x))
        for _, r in R[R.n_sampel < 300].iterrows():
            tambah("peringatan", f"sampel_{r.tahun}_{r['sub']}",
                   f"Sampel {r.sumber} tahun {r.tahun} hanya berjumlah {angka(int(r.n_sampel), 0)} piksel (kurang dari 300).")
    kt = p.output / "3_proses" / "kelas_tanpa_sampel.json"
    if kt.exists():
        NAMA_KELAS = {1: "Badan Air", 2: "Lahan Terbangun", 3: "Vegetasi Tertutup", 4: "Sawah dan Vegetasi/Lahan Terbuka"}
        for r in json.loads(kt.read_text()):
            tambah("kritis", f"kelas_tanpa_sampel_{r['kelas']}",
                   f"Kelas {NAMA_KELAS[r['kelas']]} tidak dipetakan karena sampel latihnya terlalu sedikit "
                   f"({angka(r['piksel'], 0)} piksel dari {r['kelompok']} lokasi). Area kelas ini akan masuk ke kelas lain; "
                   "perluas wilayah kajian atau unggah poligon digitasi untuk kelas tersebut.")

    s = statistik(p)
    if s and "perubahan" in s:
        M = np.array(s["perubahan"]["matriks"], float)
        ubah = 100 * (M.sum() - np.trace(M)) / M.sum()
        if ubah > 15:
            tambah("peringatan", "perubahan_besar",
                   f"Sebanyak {angka(ubah)}% wilayah kajian berubah kelas pada periode {s['perubahan']['dari']}–"
                   f"{s['perubahan']['ke']}. Angka ini tergolong besar; sebagian kemungkinan merupakan perubahan semu "
                   "akibat perbedaan kondisi citra.")
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps({"tanda": tanda, "daftar": d}, indent=1))
    return d


# =============================================================================
# BAGIAN 3: Tile peta XYZ (Web Mercator, 256 px) untuk Leaflet
# =============================================================================
def _hex(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


PALET_KELAS = np.zeros((256, 4), np.uint8)
for _k, _h in WARNA.items():
    PALET_KELAS[_k] = (*_hex(_h), 255)
# Confidence 0-100: satu hue biru, makin RAGU makin gelap (yang perlu dicek menonjol).
# Piksel confidence >= 80 dibuat transparan (lihat _tile_cache).
_RAMPA = ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"]
PALET_CONF = np.zeros((256, 4), np.uint8)
for _v in range(101):
    PALET_CONF[_v] = (*_hex(_RAMPA[min(6, (100 - _v) * 7 // 101)]), 220)


# Lapisan proyeksi. Terbangun baru: warna per langkah proyeksi (merah -> oranye -> kuning -> ungu);
# terbangun tahun akhir kalibrasi abu-abu sebagai konteks.
PALET_SESUAI = np.zeros((256, 4), np.uint8)              # kesesuaian 0-100 (inferno, makin terang makin sesuai)
_INFERNO = ["#1b0c41", "#4a0c6b", "#781c6d", "#a52c60", "#cf4446", "#ed6925", "#fbb61a", "#fcffa4"]
for _v in range(101):
    PALET_SESUAI[_v] = (*_hex(_INFERNO[min(7, _v * 8 // 101)]), 210)
WARNA_BARU = ["#ff4d5a", "#ff9f1c", "#ffe14d", "#c58cff"]
WARNA_HAMBAT = {"mutlak": "#a3aebb", "kp2b": "#2ec4a6", "lbs": "#c9ef6b"}


def lapisan_path(p, nama):
    """nama: klasifikasi_<th> | confidence_<th> | citra_<th> | perubahan |
    proyeksi_<alg>_<skenario>_<th> | baru_<alg>_<skenario> | kesesuaian_<alg> | penghambat."""
    import proyeksi
    jenis, _, th = nama.partition("_")
    if jenis in ("proyeksi", "baru", "kesesuaian", "penghambat"):
        if th and not re.fullmatch(r"[A-Za-z0-9_]+", th):
            raise KeyError(nama)
        o = proyeksi.folder_keluaran(p)
        if jenis == "proyeksi":
            return [o / "1_hasil" / f"proyeksi_{th}.tif"]
        if jenis == "baru":
            return [o / "1_hasil" / f"tahun_jadi_terbangun_{th}.tif",
                    p.output / "1_hasil" / f"klasifikasi_{proyeksi.baca_pengaturan(p)['tahun_akhir']}.tif"]
        if jenis == "kesesuaian":
            return [o / "2_cek" / f"kesesuaian_terbangun_{th}.tif"]
        return [o / "2_cek" / "penghambat.tif"]
    if jenis == "klasifikasi":
        return [p.output / "1_hasil" / f"klasifikasi_{th}.tif"]
    if jenis == "confidence":
        return [p.output / "2_cek" / f"confidence_{th}.tif"]
    if jenis == "citra":
        return [p.citra(int(th), p.musim[0])]
    if jenis == "perubahan":
        return [p.output / "1_hasil" / f"klasifikasi_{t}.tif" for t in (p.tahun[0], p.tahun[-1])]
    raise KeyError(nama)


import hashlib, os, shutil, tempfile, threading
CACHE = Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "BPN_Dashboard" / "tampilan"
_KUNCI_OVR = threading.Lock()


def _salinan_tampil(path):
    """Raster untuk tile peta: bila belum punya overview, disalin SEKALI ke cache lokal (di luar
    folder proyek yang disinkronkan Drive) lalu diberi overview internal. Kunci = path + waktu ubah,
    jadi peta yang dijalankan ulang otomatis mendapat salinan baru. Folder proyek tidak ditulisi."""
    path = Path(path)
    with rasterio.open(path) as s:
        if s.overviews(1) or s.width < 1024:
            return path
    dasar = hashlib.md5(str(path.resolve()).lower().encode()).hexdigest()[:10]       # per file
    versi = hashlib.md5(str(path.stat().st_mtime).encode()).hexdigest()[:8]          # per versi file
    tujuan = CACHE / f"{dasar}_{versi}.tif"
    if tujuan.exists():
        return tujuan
    with _KUNCI_OVR:
        if not tujuan.exists():
            CACHE.mkdir(parents=True, exist_ok=True)
            for lama in CACHE.glob(f"{dasar}_*.tif"):                  # salinan versi lama file ini
                lama.unlink(missing_ok=True)
            tmp = tujuan.with_suffix(".tmp.tif")
            shutil.copyfile(path, tmp)
            with rasterio.open(tmp, "r+") as o:
                o.build_overviews(FAKTOR_OVR, Resampling.nearest)
            os.replace(tmp, tujuan)
    return tujuan


def _tile_bounds(z, x, y):
    n = 2 ** z
    R = 6378137.0
    keliling = 2 * math.pi * R
    ukuran = keliling / n
    x0 = -keliling / 2 + x * ukuran
    y1 = keliling / 2 - y * ukuran
    return x0, y1 - ukuran, x0 + ukuran, y1


def _baca_tile(path, z, x, y, band=1, resampling=Resampling.nearest):
    b = _tile_bounds(z, x, y)
    res_tile = (b[2] - b[0]) / 256
    with rasterio.open(path) as s:
        # tile di luar raster -> None
        lb = tr_koord(s.crs, "EPSG:3857", [s.bounds.left, s.bounds.right], [s.bounds.bottom, s.bounds.top])
        if b[2] < min(lb[0]) or b[0] > max(lb[0]) or b[3] < min(lb[1]) or b[1] > max(lb[1]):
            return None, None
        lv = -1
        for i, f in enumerate(s.overviews(1)):
            if f * s.res[0] <= res_tile * 0.9:
                lv = i
    with rasterio.open(path, overview_level=lv) if lv >= 0 else rasterio.open(path) as s:
        out = np.full((len(band) if isinstance(band, list) else 1, 256, 256), s.nodata or 0, s.dtypes[0])
        for i, bd in enumerate(band if isinstance(band, list) else [band]):
            reproject(rasterio.band(s, bd), out[i], dst_transform=from_bounds(*b, 256, 256),
                      dst_crs="EPSG:3857", resampling=resampling, src_nodata=s.nodata, dst_nodata=s.nodata or 0)
        return out, s.nodata


@lru_cache(maxsize=4096)
@lru_cache(maxsize=64)
def _rentang(path, mtime, bands):
    """Rentang tampilan per band (persentil 2-98 dari overview) -> peregangan warna generik."""
    with rasterio.open(path) as s:
        f = max(1, max(s.width, s.height) // 1024)
        a = s.read(list(bands), out_shape=(len(bands), s.height // f, s.width // f)).astype("f4")
        ok = (a != (s.nodata if s.nodata is not None else 0)).all(0)
        return tuple((float(np.percentile(b[ok], 2)), float(np.percentile(b[ok], 98))) if ok.any() else (0., 1.)
                     for b in a)


def _tile_cache(paths, mtimes, jenis, z, x, y, rgb=(3, 2, 1), tahun=()):
    paths = tuple(str(_salinan_tampil(f)) for f in paths)
    if jenis == "baru":                                    # tahun jadi terbangun + terbangun awal
        a, _ = _baca_tile(paths[0], z, x, y)
        if a is None:
            return None
        k, _ = _baca_tile(paths[1], z, x, y)
        a = a[0]
        rgba = np.zeros((256, 256, 4), np.uint8)
        if k is not None:
            rgba[k[0] == 2] = (*_hex("#c4ccd6"), 120)
        for i, th in enumerate(tahun):
            rgba[a == th] = (*_hex(WARNA_BARU[min(i, len(WARNA_BARU) - 1)]), 255)
    elif jenis == "penghambat":
        a, _ = _baca_tile(paths[0], z, x, y)
        if a is None:
            return None
        a = a[0]
        rgba = np.zeros((256, 256, 4), np.uint8)
        ok = a != 255
        rgba[ok & ((a & 32) > 0)] = (*_hex(WARNA_HAMBAT["kp2b"]), 170)
        rgba[ok & ((a & 31) > 0)] = (*_hex(WARNA_HAMBAT["mutlak"]), 190)
    elif jenis == "kesesuaian":
        a, _ = _baca_tile(paths[0], z, x, y)
        if a is None:
            return None
        rgba = PALET_SESUAI[a[0]]                          # 255 (bukan kandidat) -> transparan
    elif jenis == "perubahan":
        a, _ = _baca_tile(paths[0], z, x, y)
        b, _ = _baca_tile(paths[1], z, x, y)
        if a is None:
            return None
        a, b = a[0], b[0]
        rgba = PALET_KELAS[np.where((a != b) & (a > 0) & (b > 0), b, 0)]
    elif jenis == "citra":
        a, nd = _baca_tile(paths[0], z, x, y, band=list(rgb), resampling=Resampling.bilinear)
        if a is None:
            return None
        r = _rentang(paths[0], mtimes[0], rgb)
        v = np.stack([np.clip((a[i].astype("f4") - lo) / max(hi - lo, 1e-6) * 255, 0, 255)
                      for i, (lo, hi) in enumerate(r)]).astype(np.uint8)
        rgba = np.dstack([v[0], v[1], v[2], np.where((a == (nd or 0)).all(0), 0, 255).astype(np.uint8)])
    else:
        a, nd = _baca_tile(paths[0], z, x, y)
        if a is None:
            return None
        a = a[0]
        if jenis == "confidence":
            rgba = PALET_CONF[np.where(a == nd, 255, np.minimum(a, 100))]
            rgba[a >= 80, 3] = 0                               # yakin -> transparan; sorot yang ragu
        else:
            rgba = PALET_KELAS[a]
    buf = io.BytesIO()
    Image.fromarray(rgba, "RGBA").save(buf, "PNG", optimize=False, compress_level=3)
    return buf.getvalue()


def tile(p, nama, z, x, y):
    paths = lapisan_path(p, nama)
    if not all(f.exists() for f in paths):
        return None
    band = p.cfg["citra"]["band"] if p.unggah else ["blue", "green", "red", "nir", "swir1", "swir2"]
    rgb = tuple(band.index(b) + 1 if b in band else 1 for b in ("red", "green", "blue"))
    jenis = nama.partition("_")[0]
    tahun = ()
    if jenis == "baru":
        import proyeksi
        tahun = tuple(proyeksi.tahun_proyeksi(proyeksi.baca_pengaturan(p)))
    if jenis == "proyeksi":
        jenis = "klasifikasi"                               # peta kelas biasa
    return _tile_cache(tuple(str(f) for f in paths), tuple(f.stat().st_mtime for f in paths),
                       jenis, z, x, y, rgb, tahun)


def nilai_titik(p, lon, lat):
    """Kelas & confidence semua tahun di satu titik (untuk popup klik peta)."""
    g = p.grid()
    xs, ys = tr_koord("EPSG:4326", g["crs"], [lon], [lat])
    out = {}
    for th in p.tahun:
        r = {}
        for nama, f in [("kelas", p.output / "1_hasil" / f"klasifikasi_{th}.tif"),
                        ("confidence", p.output / "2_cek" / f"confidence_{th}.tif")]:
            if f.exists():
                with rasterio.open(f) as s:
                    v = int(next(s.sample([(xs[0], ys[0])]))[0])
                    r[nama] = None if v == s.nodata else v
        if r:
            r["nama_kelas"] = KELAS.get(r.get("kelas"))
            out[str(th)] = r
    return {"tahun": out, "proyeksi": _titik_proyeksi(p, xs[0], ys[0])}


def _titik_proyeksi(p, x, y):
    """Tahun jadi terbangun per skenario (algoritma utama), kesesuaian, dan penghambat di satu titik."""
    import proyeksi
    o = proyeksi.folder_keluaran(p)
    if not (o / "proyeksi.json").exists():
        return None
    r = json.loads((o / "proyeksi.json").read_text(encoding="utf-8"))
    alg = r["algoritma"][0]
    def ambil(f):
        if not f.exists():
            return None
        with rasterio.open(f) as s:
            return int(next(s.sample([(x, y)]))[0])

    out = {"algoritma": alg, "skenario": {}}
    for sk in r["skenario"]:
        v = ambil(o / "1_hasil" / f"tahun_jadi_terbangun_{alg}_{sk}.tif")
        out["skenario"][sk] = v or None
    k = ambil(o / "2_cek" / f"kesesuaian_terbangun_{alg}.tif")
    out["kesesuaian"] = None if k in (None, 255) else k
    h = ambil(o / "2_cek" / "penghambat.tif")
    if h not in (None, 255):
        f_ph = o / "penghambat.json"
        lb = (json.loads(f_ph.read_text(encoding="utf-8")).get("label_lp2b") if f_ph.exists() else None) or "KP2B"
        nama = {1: "badan air", 2: "kawasan lindung", 4: "sempadan pantai", 8: "sempadan sungai", 16: "lereng curam",
                32: lb}                                              # 64 = LBS: acuan rekap, bukan penghambat
        out["penghambat"] = [n for b, n in nama.items() if h & b]
    return out


if __name__ == "__main__":
    p = Proyek(sys.argv[1])
    print(json.dumps({"info": info(p), "qc": qc(p)}, indent=1, ensure_ascii=False)[:3000])
