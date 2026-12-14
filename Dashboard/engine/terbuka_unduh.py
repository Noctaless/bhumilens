"""
=====================================================================================
TERBUKA_UNDUH.PY — AMBIL DATA MASUKAN DARI SUMBER TERBUKA (TANPA AKUN GOOGLE EARTH ENGINE)
=====================================================================================
Alternatif gee_unduh.py untuk proyek dengan `sumber_data: terbuka` di proyek.yaml. Semua data
diambil dari katalog STAC Microsoft Planetary Computer (tanpa akun; tanda tangan sementara diminta
otomatis lewat `requests`), piksel dibaca langsung dari Cloud Optimized GeoTIFF dengan rasterio
(hanya bagian wilayah kerja), lalu ditulis ke berkas dengan NAMA, BAND, TIPE, dan GRID yang SAMA
dengan gee_unduh.py, sehingga tahap klasifikasi tidak perlu diubah.

    citra_<th>_<musim>.tif  Sentinel-2 L2A (sentinel-2-l2a), piksel awan/bayangan dibuang menurut
                            SCL, median per musim; piksel kosong diisi median 12 bulan (setara GEE).
                            6 band uint16 blue..swir2 (reflektan x10000; offset -1000 baseline >= 04.00
                            dikoreksi), nodata 0.
    dem_lereng.tif          Copernicus DEM GLO-30 (cop-dem-glo-30): elevasi + lereng (derajat x10,
                            metode Horn pada grid 30 m), lalu bilinear ke grid proyek. Produk sama
                            dengan GEE.
    dw_<th>.tif             PENGGANTI Dynamic World (format 15 band sama): juri sampel dari dua peta
                            independen, Esri/Impact Observatory LULC tahunan (io-lulc-annual-v02, tahun
                            terdekat 2017-2023) dan ESA WorldCover (esa-worldcover, edisi terdekat
                            2020/2021). Peluang = 100 bila keduanya sepakat, 50 bila tidak; konsistensi
                            = 100 bila sepakat dalam 4 kelas, 50 bila tidak. Dengan ambang konsensus
                            Klasifikasi (p >= 60, konsistensi >= 60-80) sampel hanya diambil di piksel
                            yang disepakati kedua peta (+ saringan spektral + LBS seperti biasa).
    sumber_terbuka.json     catatan produk, tahun/edisi, dan jumlah adegan yang dipakai.

PERBEDAAN dengan jalur GEE (ditampilkan di dashboard): L2A (bukan L1C), SCL (bukan Cloud Score+),
juri sampel bukan Dynamic World. Angka akurasi jalur GEE TIDAK berlaku; uji dengan poligon uji.
Lebih lambat untuk wilayah besar (semua adegan dibaca dan dihitung di laptop).

Cara pakai:
    jalankan.bat engine\\terbuka_unduh.py <folder_proyek>               -> semua file yang belum ada
    jalankan.bat engine\\terbuka_unduh.py <folder_proyek> --jenis dem   -> hanya DEM
Unduhan yang terputus bisa dilanjutkan: jalankan ulang perintah yang sama.

MODE LURING (sumber_data: luring, server tanpa internet): katalog STAC diganti folder data lokal
BHUMI_DATA_LURING (bawaan /data/luring) dengan susunan yang dibuat tools/siapkan_data_luring.py:
    <folder>/cop-dem-glo-30/*.tif
    <folder>/io-lulc-annual-v02/<tahun>/*.tif
    <folder>/esa-worldcover/<tahun>/*.tif
Berkas dibaca dengan cara yang sama (WarpedVRT ke grid proyek), jadi hasilnya identik dengan jalur
terbuka daring. Sentinel-2 tidak tersedia luring: citra wajib diunggah pengguna.
=====================================================================================
"""
import argparse, json, os, shutil, sys, threading, time, warnings
import concurrent.futures as cf
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.transform import Affine
from rasterio.vrt import WarpedVRT
from rasterio.warp import transform_bounds
from rasterio.windows import Window
import requests

from proyek import Proyek, tanggal
import gee_unduh as gu          # Status, folder kerja, tile, grid, penyelarasan (tanpa memanggil GEE)

STAC = "https://planetarycomputer.microsoft.com/api/stac/v1"
SAS = "https://planetarycomputer.microsoft.com/api/sas/v1/token/"
S2, DEM, IO, WC = "sentinel-2-l2a", "cop-dem-glo-30", "io-lulc-annual-v02", "esa-worldcover"
BAND_L2A = ["B02", "B03", "B04", "B08", "B11", "B12"]          # -> gu.NAMA_BAND (blue..swir2)
NAMA_DW = [f"p_{k}" for k in gu.KELAS_DW] + ["label9_modus", "kelas4_peluang", "kelas4_p",
                                             "kelas4_modus", "kelas4_konsisten", "n_obs"]
# kode kelas produk -> indeks 9 kelas Dynamic World (water, trees, grass, flooded_vegetation, crops,
# shrub_and_scrub, built, bare, snow_and_ice); 255 = tidak ada data / awan
LUT_IO = np.full(256, 255, np.uint8)
for k, v in {1: 0, 2: 1, 4: 3, 5: 4, 7: 6, 8: 7, 9: 8, 11: 5}.items():   # 10 awan -> tidak ada data
    LUT_IO[k] = v
LUT_WC = np.full(256, 255, np.uint8)
for k, v in {10: 1, 20: 5, 30: 2, 40: 4, 50: 6, 60: 7, 70: 8, 80: 0, 90: 3, 95: 1, 100: 2}.items():
    LUT_WC[k] = v                                                     # 95 mangrove = Veg. Tertutup (pohon)
KE4 = np.array(gu.DW_KE_4 + [0] * (256 - len(gu.DW_KE_4)), np.uint8)  # indeks 9 kelas -> 4 kelas kita
KE4[255] = 0
N_OBS_SEMU = 10                 # n_obs semu (>= nobs_min Klasifikasi); 255 = tidak ada data
GDAL_ENV = dict(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="6", GDAL_HTTP_RETRY_DELAY="3",
                VSI_CACHE="TRUE", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif,.TIF,.tiff",
                GDAL_HTTP_MULTIRANGE="YES", GDAL_HTTP_MERGE_CONSECUTIVE_RANGES="YES")


# =============================================================================
# BAGIAN 1: Katalog STAC & tanda tangan (requests)
# =============================================================================
def _http(metode, url, **kw):
    for i in range(6):
        try:
            r = requests.request(metode, url, timeout=120, **kw)
            if r.status_code in (429, 500, 502, 503, 504):
                raise requests.HTTPError(f"HTTP {r.status_code}")
            r.raise_for_status()
            return r
        except (requests.ConnectionError, requests.Timeout, requests.HTTPError) as e:
            if i == 5 or (isinstance(e, requests.HTTPError) and "HTTP 4" in str(e) and "429" not in str(e)):
                raise RuntimeError(f"Planetary Computer tidak dapat diakses ({url}): {e}") from e
            time.sleep(min(60, 3 * 2 ** i))


_TOKEN, _KUNCI = {}, threading.Lock()
LURING = None                    # folder data lokal (mode luring); diisi pakai_luring()


def folder_luring():
    return Path(os.environ.get("BHUMI_DATA_LURING") or "/data/luring")


def pakai_luring(p):
    """Proyek luring -> pencarian & pembacaan memakai folder data lokal, bukan Planetary Computer."""
    global LURING
    if not p.luring:
        return
    LURING = folder_luring()
    if not LURING.is_dir():
        raise SystemExit(f"Folder data luring {LURING} tidak ada. Siapkan dengan tools/siapkan_data_luring.py "
                         "lalu isi BHUMI_DATA_LURING.")


def _tahun_path(rel):
    """Tahun dari nama folder/berkas (mis. io-lulc-annual-v02/2021/x.tif -> 2021); None bila tidak ada."""
    for bag in rel.parts:
        if bag.isdigit() and len(bag) == 4 and 1990 < int(bag) < 2100:
            return int(bag)
    return None


_INDEKS = {}


def _indeks_lokal(koleksi):
    """Semua GeoTIFF koleksi di folder luring sebagai 'item' berformat STAC sederhana (bbox WGS84)."""
    if koleksi in _INDEKS:
        return _INDEKS[koleksi]
    d = LURING / koleksi
    out = []
    for f in sorted(d.rglob("*.tif")) if d.is_dir() else []:
        with rasterio.open(f) as s:
            bb = transform_bounds(s.crs, "EPSG:4326", *s.bounds)
        th = _tahun_path(f.relative_to(d))
        aset = {"href": str(f)}
        out.append({"bbox": list(bb), "properties": {"datetime": f"{th or 2000}-01-01T00:00:00Z"},
                    "assets": {"data": aset, "map": aset}, "_tahun": th})
    _INDEKS[koleksi] = out
    return out


def _cari_lokal(koleksi, bbox, mulai, akhir):
    if koleksi == S2:
        raise SystemExit("Mode luring (tanpa internet): citra Sentinel-2 tidak tersedia. Unggah citra sendiri.")
    a, b = int(mulai[:4]), int(akhir[:4])
    out = [it for it in _indeks_lokal(koleksi) if _menyentuh(it, bbox)
           and (it["_tahun"] is None or (a <= it["_tahun"] < b) or (it["_tahun"] == b and akhir[4:] > "-01-01"))]
    if not out:
        raise SystemExit(f"Data luring {koleksi} tidak mencakup wilayah ini ({LURING / koleksi}). "
                         "Lengkapi dengan tools/siapkan_data_luring.py.")
    return out


def tanda(href, koleksi):
    """URL aset + token SAS koleksi (berlaku ±1 jam; diperbarui otomatis 10 menit sebelum habis).
    Berkas lokal (mode luring) dikembalikan apa adanya."""
    if not href.startswith("http"):
        return href
    with _KUNCI:
        t = _TOKEN.get(koleksi)
        if not t or t[1] - time.time() < 600:
            j = _http("get", SAS + koleksi).json()
            habis = datetime.fromisoformat(j["msft:expiry"].replace("Z", "+00:00")).timestamp()
            t = _TOKEN[koleksi] = (j["token"], habis)
    return f"{href}?{t[0]}"


def cari(koleksi, bbox, mulai, akhir, query=None):
    """Semua item STAC (dengan paging) yang menyentuh bbox [lon0, lat0, lon1, lat1]; akhir tidak ikut."""
    if LURING is not None:
        return _cari_lokal(koleksi, bbox, mulai, akhir)
    sampai = (date.fromisoformat(akhir) - timedelta(days=1)).isoformat()
    badan = {"collections": [koleksi], "bbox": list(bbox), "limit": 250,
             "datetime": f"{mulai}T00:00:00Z/{sampai}T23:59:59Z"}
    if query:
        badan["query"] = query
    out, url, metode = [], STAC + "/search", "post"
    while url:
        j = _http(metode, url, **({"json": badan} if metode == "post" else {})).json()
        out += j.get("features", [])
        lanjut = next((l for l in j.get("links", []) if l.get("rel") == "next"), None)
        if not lanjut:
            break
        url, metode = lanjut["href"], lanjut.get("method", "GET").lower()
        if metode == "post":
            badan = (badan | lanjut.get("body", {})) if lanjut.get("merge") else lanjut.get("body", badan)
    return out


def _tahun(item):
    p = item["properties"]
    return int((p.get("datetime") or p.get("start_datetime"))[:4])


def _menyentuh(item, bb):
    a = item["bbox"]
    if a[2] - a[0] >= 180:                 # petak melintasi garis tanggal internasional (bbox -180..180)
        return False
    return not (a[2] < bb[0] or a[0] > bb[2] or a[3] < bb[1] or a[1] > bb[3])


# =============================================================================
# BAGIAN 2: Membaca piksel ke grid (rasterio, hanya bagian yang perlu)
# =============================================================================
def _blok(g, x, y, w, h):
    tr = Affine(g["res"], 0, g["x0"] + x * g["res"], 0, -g["res"], g["y0"] - y * g["res"])
    bb = transform_bounds(g["crs"], "EPSG:4326", tr.c, tr.f - h * g["res"], tr.c + w * g["res"], tr.f)
    return tr, bb


def _baca(href, g, tr, w, h, resampling, nodata=0, dtype=None):
    """Satu band raster daring -> array (h, w) di grid blok; nodata di luar jejak data."""
    with rasterio.Env(**GDAL_ENV), rasterio.open(href) as s:
        src_nd = s.nodata if s.nodata is not None else nodata
        with WarpedVRT(s, crs=g["crs"], transform=tr, width=w, height=h, resampling=resampling,
                       src_nodata=src_nd, nodata=nodata, dtype=dtype or s.dtypes[0]) as v:
            return v.read(1)


def _mosaik(items, aset, koleksi, g, tr, bb, w, h, resampling=Resampling.nearest, nodata=0, dtype="uint8"):
    """Gabungan beberapa item (petak) ke satu blok; item pertama yang berdata menang."""
    out = np.full((h, w), nodata, dtype)
    for it in items:
        if _menyentuh(it, bb):
            a = _baca(tanda(it["assets"][aset]["href"], koleksi), g, tr, w, h, resampling, nodata, dtype)
            isi = (out == nodata) & (a != nodata)
            out[isi] = a[isi]
    return out


def per_blok(p, g, path, nama_band, dtype, nodata, fungsi, status, g_akhir=None,
             resampling=Resampling.nearest):
    """Menulis raster per blok (fungsi(x, y, w, h) -> array band x h x w), bisa dilanjutkan bila
    terputus; berkas kerja di luar folder proyek (lihat gee_unduh BAGIAN 2)."""
    if path.exists():
        status.ubah(path.name, status="sudah ada")
        print(f"[ADA] {path.name}")
        return
    kerja = gu._folder_kerja(p)
    part, catat = kerja / f"{path.stem}.part.tif", kerja / f"{path.stem}.part.json"
    blok = gu._tile_perlu(p, g, int(p.cfg["terbuka"]["ukuran_blok_px"]))
    selesai = set(map(tuple, json.loads(catat.read_text()))) if catat.exists() and part.exists() else set()
    sisa = [b for b in blok if b[:2] not in selesai]
    status.ubah(path.name, status="mengunduh", tile_total=len(blok), tile_selesai=len(blok) - len(sisa))
    print(f"[UNDUH] {path.name}: {len(sisa)}/{len(blok)} blok tersisa")
    prof = dict(driver="GTiff", width=g["lebar"], height=g["tinggi"], count=len(nama_band), dtype=dtype,
                nodata=nodata, crs=g["crs"], transform=Affine(g["res"], 0, g["x0"], 0, -g["res"], g["y0"]),
                tiled=True, blockxsize=512, blockysize=512, compress="deflate", predictor=2, BIGTIFF="IF_SAFER")
    if not part.exists():
        with rasterio.open(part, "w", **prof) as o:
            o.descriptions = tuple(nama_band)
    t0 = time.time()
    with rasterio.open(part, "r+") as o:
        for n, (x, y, w, h) in enumerate(sisa, 1):
            a = fungsi(x, y, w, h)
            o.write(a.astype(dtype), window=Window(x, y, w, h))
            selesai.add((x, y))
            catat.write_text(json.dumps(sorted(selesai)))
            status.ubah(path.name, tile_selesai=len(blok) - len(sisa) + n)
            print(f"  {path.name}: {len(blok) - len(sisa) + n}/{len(blok)} blok ({time.time() - t0:,.0f} dtk)")
    if g_akhir is not None and g_akhir != g:
        halus = part.with_name(part.stem + "_halus.tif")
        gu._selaraskan(part, g_akhir, resampling, halus)
        part.unlink()
        os.replace(halus, part)
    with rasterio.open(part, "r+") as o:
        o.build_overviews([2, 4, 8, 16, 32], Resampling.nearest)
    path.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(part), str(path))
    catat.unlink(missing_ok=True)
    status.ubah(path.name, status="selesai")
    print(f"[SELESAI] {path.name}")


# =============================================================================
# BAGIAN 3: Sentinel-2 L2A komposit median per musim
# =============================================================================
def _offset(item):
    """Baseline >= 04.00 (sejak 2022) menambah 1000 pada DN L2A; dikurangkan agar setara."""
    try:
        return 1000 if float(item["properties"].get("s2:processing_baseline", "0")) >= 4 else 0
    except ValueError:
        return 0


def _scl_bersih(item, g, tr, w, h, buang):
    scl = _baca(tanda(item["assets"]["SCL"]["href"], S2), g, tr, w, h, Resampling.nearest, 0, "uint8")
    return (scl != 0) & ~np.isin(scl, buang)


def _band(item, b, g, tr, w, h, bersih):
    """Satu band satu adegan -> float32 reflektan x10000, nan = awan/bayangan/tanpa data."""
    v = _baca(tanda(item["assets"][b]["href"], S2), g, tr, w, h, Resampling.bilinear, 0, "uint16")
    v = np.clip(v.astype(np.float32) - _offset(item), 1, 65535)
    v[~bersih | (v <= 1)] = np.nan
    return v


def _median_adegan(items, g, tr, w, h, buang, paralel, piksel=None):
    """Median per band dari adegan (hanya piksel bersih). piksel = indeks datar yang dihitung (None =
    semua). Dibaca per band agar memori kecil. -> (6, n_piksel) float32 dan daftar nilai per band."""
    with cf.ThreadPoolExecutor(paralel) as ex:
        masker = list(ex.map(lambda it: _scl_bersih(it, g, tr, w, h, buang), items))
        pakai = [(it, m) for it, m in zip(items, masker) if m.any()]
        nilai = []
        for b in BAND_L2A:
            st = list(ex.map(lambda im: _band(im[0], b, g, tr, w, h, im[1]), pakai))
            v = np.stack([s.ravel() if piksel is None else s.ravel()[piksel] for s in st]) if st else None
            nilai.append(v)
    return nilai


def _nanmedian(v, n):
    if v is None or not len(v):
        return np.full(n, np.nan, np.float32)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)              # piksel tanpa pengamatan -> nan
        return np.nanmedian(v, axis=0)


def citra_musim(p, g, th, musim, bbox, status, path, catat):
    w, c = p.cfg["musim"][musim], p.cfg["terbuka"]
    a_u, b_u = tanggal(th, w["awal"]), tanggal(th, w["akhir"])
    a_i, b_i = tanggal(th, w["isi_awal"]), tanggal(th, w["isi_akhir"])
    items = cari(S2, bbox, min(a_u, a_i), max(b_u, b_i), {"eo:cloud_cover": {"lt": c["maks_awan_adegan"]}})
    tgl = lambda it: it["properties"]["datetime"][:10]
    utama = [it for it in items if a_u <= tgl(it) < b_u]
    pengisi = [it for it in items if a_i <= tgl(it) < b_i and not (a_u <= tgl(it) < b_u)]
    catat[path.name] = {"produk": f"Planetary Computer {S2}", "adegan_musim": len(utama),
                        "adegan_pengisi_12_bulan": len(utama) + len(pengisi), "periode": [a_u, b_u], "pengisi": [a_i, b_i]}
    if not utama:
        raise SystemExit(f"Tidak ada adegan Sentinel-2 L2A untuk {th} musim {musim} ({a_u} s.d. {b_u}).")
    print(f"{path.name}: {len(utama)} adegan musim, {len(pengisi)} adegan pengisi tambahan (dibaca bila ada piksel kosong)")
    buang, paralel = list(c["scl_buang"]), int(c["paralel"])

    def fungsi(x, y, ww, hh):
        tr, bb = _blok(g, x, y, ww, hh)
        n = ww * hh
        nilai = _median_adegan([it for it in utama if _menyentuh(it, bb)], g, tr, ww, hh, buang, paralel)
        med = np.stack([_nanmedian(v, n) for v in nilai])                       # 6 x n
        kosong = np.flatnonzero(np.isnan(med).any(0))
        tambah = [it for it in pengisi if _menyentuh(it, bb)]
        if len(kosong) and tambah:                                                # isi dengan median 12 bulan
            ekstra = _median_adegan(tambah, g, tr, ww, hh, buang, paralel, kosong)
            for i in range(len(BAND_L2A)):
                gab = [v for v in ((nilai[i][:, kosong] if nilai[i] is not None else None), ekstra[i]) if v is not None]
                isi = _nanmedian(np.concatenate(gab) if gab else None, len(kosong))
                m = np.isnan(med[i, kosong])
                med[i, kosong[m]] = isi[m]
        out = np.where(np.isnan(med), 0, np.clip(np.round(med), 1, 65535)).astype(np.uint16)
        return out.reshape(len(BAND_L2A), hh, ww)

    per_blok(p, g, path, gu.NAMA_BAND, "uint16", 0, fungsi, status)


# =============================================================================
# BAGIAN 4: Copernicus DEM + lereng
# =============================================================================
def dem_lereng(p, g_akhir, bbox, status, path, catat):
    if path.exists():
        status.ubah(path.name, status="sudah ada")
        return
    status.ubah(path.name, status="mengunduh", tile_total=1, tile_selesai=0)
    g = gu.grid_unduh(g_akhir, 30.0)                                  # lereng dihitung di 30 m (resolusi DEM)
    items = cari(DEM, bbox, "2000-01-01", "2031-01-01")
    tr = Affine(g["res"], 0, g["x0"], 0, -g["res"], g["y0"])
    z = np.full((g["tinggi"], g["lebar"]), np.nan, np.float32)
    for it in items:
        a = _baca(tanda(it["assets"]["data"]["href"], DEM), g, tr, g["lebar"], g["tinggi"],
                  Resampling.bilinear, np.nan, "float32")
        isi = np.isnan(z) & np.isfinite(a)
        z[isi] = a[isi]
    # lereng metode Horn (sama dengan ee.Terrain.slope), tepi diulang
    q = np.pad(z, 1, mode="edge")
    a, b, c = q[:-2, :-2], q[:-2, 1:-1], q[:-2, 2:]
    d, f = q[1:-1, :-2], q[1:-1, 2:]
    gg, h, i = q[2:, :-2], q[2:, 1:-1], q[2:, 2:]
    dzdx = ((c + 2 * f + i) - (a + 2 * d + gg)) / (8 * g["res"])
    dzdy = ((gg + 2 * h + i) - (a + 2 * b + c)) / (8 * g["res"])
    lereng = np.degrees(np.arctan(np.hypot(dzdx, dzdy)))
    out = np.stack([np.round(z), np.round(lereng * 10)])
    out = np.where(np.isfinite(out), out, -32768).astype(np.int16)
    kerja = gu._folder_kerja(p)
    kasar, part = kerja / "dem_lereng_30m.tif", kerja / "dem_lereng.part.tif"
    with rasterio.open(kasar, "w", driver="GTiff", width=g["lebar"], height=g["tinggi"], count=2, dtype="int16",
                       nodata=-32768, crs=g["crs"], transform=tr, compress="deflate") as o:
        o.write(out)
        o.descriptions = ("elevasi", "lereng_x10")
    gu._selaraskan(kasar, g_akhir, Resampling.bilinear, part)
    kasar.unlink()
    with rasterio.open(part, "r+") as o:
        o.build_overviews([2, 4, 8, 16, 32], Resampling.nearest)
    shutil.move(str(part), str(path))
    catat[path.name] = {"produk": f"Planetary Computer {DEM} (Copernicus DEM GLO-30)", "petak": len(items)}
    status.ubah(path.name, status="selesai", tile_selesai=1)
    print(f"[SELESAI] {path.name}")


# =============================================================================
# BAGIAN 5: Pengganti Dynamic World (Esri/IO LULC tahunan + ESA WorldCover)
# =============================================================================
def pengganti_dw(p, g, g_akhir, th, bbox, status, path, catat, io_items, wc_items):
    th_io = min({_tahun(it) for it in io_items}, key=lambda t: (abs(t - th), -t))
    th_wc = min({_tahun(it) for it in wc_items}, key=lambda t: (abs(t - th), -t))
    io_th = [it for it in io_items if _tahun(it) == th_io]
    wc_th = [it for it in wc_items if _tahun(it) == th_wc]
    catat[path.name] = {"produk": "pengganti Dynamic World: kesepakatan Esri/IO LULC tahunan + ESA WorldCover",
                        "tahun_io_lulc": th_io, "edisi_worldcover": th_wc}
    print(f"{path.name}: IO LULC {th_io}, WorldCover {th_wc}")

    def fungsi(x, y, w, h):
        tr, bb = _blok(g, x, y, w, h)
        i9 = LUT_IO[_mosaik(io_th, "data", IO, g, tr, bb, w, h)]
        w9 = LUT_WC[_mosaik(wc_th, "map", WC, g, tr, bb, w, h)]
        ada_i, ada_w = i9 != 255, w9 != 255
        dua = ada_i & ada_w
        bobot_i = np.where(dua, 50, 100) * ada_i
        bobot_w = np.where(dua, 50, 100) * ada_w
        p9 = np.stack([bobot_i * (i9 == k) + bobot_w * (w9 == k) for k in range(9)]).astype(np.uint8)
        lab9 = np.where(ada_i, i9, w9)
        p4 = np.stack([p9[0], p9[6], p9[1], p9[[2, 3, 4, 5, 7]].sum(0)])
        k4_peluang = (np.argmax(p4, 0) + 1).astype(np.uint8)
        k4_p = p4.max(0)
        k4_modus = KE4[lab9]
        kons = np.where(dua & (KE4[i9] == KE4[w9]), 100, 50)
        apa = ada_i | ada_w
        out = np.concatenate([p9, np.stack([lab9, k4_peluang, k4_p, k4_modus, kons,
                                            np.full((h, w), N_OBS_SEMU)])]).astype(np.uint8)
        out[:, ~apa] = 255
        return out

    per_blok(p, g, path, NAMA_DW, "uint8", 255, fungsi, status, g_akhir, Resampling.nearest)


# =============================================================================
# BAGIAN 6: WorldCover untuk perkiraan kesesuaian (dipanggil worldcover.py)
# =============================================================================
def unduh_worldcover(p, tahun_wc, path, peta_wc):
    """data/worldcover_<th>.tif (kode 4 kelas) dari Planetary Computer; dipakai worldcover.py."""
    import geopandas as gpd
    pakai_luring(p)
    g_akhir = p.grid()
    g = gu.grid_unduh(g_akhir)
    bbox = gpd.read_file(p.batas).buffer(2000).to_crs(4326).total_bounds
    items = [it for it in cari(WC, bbox, "2020-01-01", "2022-01-01") if _tahun(it) == tahun_wc]
    lut = np.zeros(256, np.uint8)
    for k, v in peta_wc.items():
        lut[k] = v

    class _Status:
        def ubah(self, nama, **kw):
            pass

    per_blok(p, g, path, ["kelas"], "uint8", 0,
             lambda x, y, w, h: lut[_mosaik(items, "map", WC, g, *_blok(g, x, y, w, h), w, h)][None],
             _Status(), g_akhir)


# =============================================================================
# BAGIAN 7: Program utama
# =============================================================================
def unduh_semua(folder, jenis=None, tahun=None):
    import geopandas as gpd
    p = Proyek(folder)
    pakai_luring(p)
    g_akhir = p.grid()
    g = gu.grid_unduh(g_akhir)
    bbox = gpd.read_file(p.batas).buffer(2000).to_crs(4326).total_bounds   # AoI + 2 km
    daftar = [d for d in p.daftar_unduhan()
              if (not jenis or d[0] in jenis) and (not tahun or d[1] in (None, *tahun))]
    status = gu.Status(p, daftar)
    f_catat = p.data / "sumber_terbuka.json"
    catat = json.loads(f_catat.read_text(encoding="utf-8")) if f_catat.exists() else {}
    if LURING is not None:
        catat["mode"] = f"luring: data lokal server ({LURING}), tanpa internet"
    io_items = wc_items = None
    try:
        for jns, th, m, path in daftar:
            if jns == "citra":
                citra_musim(p, g_akhir, th, m, bbox, status, path, catat)
            elif jns == "dem":
                dem_lereng(p, g_akhir, bbox, status, path, catat)
            else:
                if io_items is None:
                    io_items = cari(IO, bbox, "2017-01-01", "2031-01-01")
                    wc_items = cari(WC, bbox, "2020-01-01", "2022-01-01")
                    if not io_items or not wc_items:
                        raise SystemExit("Peta tutupan lahan Esri/IO atau ESA WorldCover tidak tersedia di wilayah ini.")
                pengganti_dw(p, g, g_akhir, th, bbox, status, path, catat, io_items, wc_items)
            f_catat.write_text(json.dumps(catat, indent=1, ensure_ascii=False), encoding="utf-8")
    except BaseException as e:
        status.s["galat"] = f"{type(e).__name__}: {e}"
        status.tulis()
        raise
    status.s["selesai"] = True
    status.tulis()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Unduh Sentinel-2 L2A, DEM, dan juri sampel dari sumber terbuka")
    ap.add_argument("folder")
    ap.add_argument("--jenis", nargs="+", choices=["citra", "dem", "dw"])
    ap.add_argument("--tahun", type=int, nargs="+")
    a = ap.parse_args()
    unduh_semua(a.folder, a.jenis, a.tahun)
