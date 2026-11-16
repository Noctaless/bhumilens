"""
=====================================================================================
GEE_UNDUH.PY — AMBIL SEMUA DATA MASUKAN DARI GOOGLE EARTH ENGINE (OTOMATIS)
=====================================================================================
Pengganti menjalankan Klasifikasi/gee/01, 02, 03 (*.js) secara manual di Code Editor + unduh
dari Google Drive. Isi tiap citra SAMA dengan script .js tersebut; bedanya AoI &
grid diambil dari folder proyek (lihat engine/proyek.py), dan hasil langsung ditulis ke
data/ proyek lewat API computePixels (tanpa Google Drive).

Hasil (di <folder_proyek>/data/):
    citra_<th>_<musim>.tif   6 band uint16 (blue..swir2, reflektan x10000, nodata 0)
    dem_lereng.tif           2 band int16 (elevasi m, lereng derajat x10, nodata -32768)
    dw_<th>.tif              15 band uint8 rangkuman Dynamic World (nodata 255)
    status_unduh.json        kemajuan (dibaca dashboard)

Prasyarat (sekali saja di laptop ini):
    jalankan.bat -c "import ee; ee.Authenticate()"      -> login akun Earth Engine di browser
    lalu isi gee.project di proyek.yaml (ID Google Cloud project yang terdaftar di Earth Engine)

Cara pakai:
    jalankan.bat engine\\gee_unduh.py <folder_proyek>              -> semua file yang belum ada
    jalankan.bat engine\\gee_unduh.py <folder_proyek> --jenis dw   -> hanya Dynamic World
Unduhan yang terputus bisa dilanjutkan: jalankan ulang perintah yang sama.
=====================================================================================
"""
import argparse, hashlib, json, math, os, shutil, sys, tempfile, time, threading
import concurrent.futures as cf
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
import rasterio
from rasterio.io import MemoryFile
from rasterio.transform import Affine
from rasterio.windows import Window
try:
    import ee                    # tidak wajib bila proyek memakai sumber data terbuka (terbuka_unduh.py)
except ImportError:
    ee = None

from proyek import Proyek, tanggal

# =============================================================================
# BAGIAN 1: Definisi citra di Earth Engine (port dari gee/01, 02, 03 .js)
# =============================================================================
BAND_S2 = ["B2", "B3", "B4", "B8", "B11", "B12"]
NAMA_BAND = ["blue", "green", "red", "nir", "swir1", "swir2"]
KELAS_DW = ["water", "trees", "grass", "flooded_vegetation", "crops",
            "shrub_and_scrub", "built", "bare", "snow_and_ice"]
DW_KE_4 = [1, 3, 4, 4, 4, 4, 2, 4, 0]          # 9 kelas DW -> 4 kelas kita (urutan label 0..8)


def _koleksi_bersih(wilayah, awal, akhir, ambang):
    s2 = ee.ImageCollection("COPERNICUS/S2_HARMONIZED")
    cs = ee.ImageCollection("GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED")
    return (s2.filterBounds(wilayah).filterDate(awal, akhir)
            .filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", 90))
            .linkCollection(cs, ["cs_cdf"])
            .map(lambda img: img.select(BAND_S2, NAMA_BAND).resample("bilinear")
                 .updateMask(img.select("cs_cdf").gte(ambang))))


def citra_musim(p, th, musim, wilayah):
    """Komposit median S2 L1C per musim; lubang diisi median 12 bulan (= gee/01)."""
    w, ambang = p.cfg["musim"][musim], p.cfg["gee"]["awan_ambang"]
    utama = _koleksi_bersih(wilayah, tanggal(th, w["awal"]), tanggal(th, w["akhir"]), ambang)
    setahun = _koleksi_bersih(wilayah, tanggal(th, w["isi_awal"]), tanggal(th, w["isi_akhir"]), ambang).median()
    med = utama.median().unmask(setahun)
    return med.clamp(1, 65535).round().toUint16().unmask(0), "uint16", 0, NAMA_BAND


def dem_lereng(p, wilayah):
    """Copernicus GLO-30: elevasi (m) + lereng (derajat x10), bilinear ke grid 10 m (= gee/02)."""
    col = ee.ImageCollection("COPERNICUS/DEM/GLO30").filterBounds(wilayah).select("DEM")
    dem = col.mosaic().setDefaultProjection(col.first().projection()).rename("elevasi")
    lereng = ee.Terrain.slope(dem).rename("lereng_x10")
    img = ee.Image.cat([dem.round(), lereng.multiply(10).round()]).resample("bilinear").toInt16().unmask(-32768)
    return img, "int16", -32768, ["elevasi", "lereng_x10"]


def dynamic_world(p, th, wilayah):
    """Rangkuman Dynamic World setahun per piksel, 15 band (= gee/03)."""
    j = p.cfg["jendela_dw"]
    col = ee.ImageCollection("GOOGLE/DYNAMICWORLD/V1").filterBounds(wilayah) \
        .filterDate(tanggal(th, j["awal"]), tanggal(th, j["akhir"]))
    prob = col.select(KELAS_DW).mean()
    label9 = col.select("label").reduce(ee.Reducer.mode()).rename("label9_modus")
    n_obs = col.select("label").count().rename("n_obs")
    p4 = ee.Image.cat([prob.select("water"), prob.select("built"), prob.select("trees"),
                       prob.select(["grass", "flooded_vegetation", "crops", "shrub_and_scrub", "bare"])
                       .reduce(ee.Reducer.sum())]).toArray()
    k4_peluang = p4.arrayArgmax().arrayGet([0]).add(1).rename("kelas4_peluang")
    k4_p = p4.arrayReduce(ee.Reducer.max(), [0]).arrayGet([0]).rename("kelas4_p")
    lab4 = col.select("label").map(lambda img: img.remap(list(range(9)), DW_KE_4).selfMask().rename("k"))
    k4_modus = lab4.reduce(ee.Reducer.mode()).rename("kelas4_modus")
    kons = lab4.map(lambda img: img.eq(k4_modus)).mean().multiply(100).rename("kelas4_konsisten")
    nama = [f"p_{k}" for k in KELAS_DW] + ["label9_modus", "kelas4_peluang", "kelas4_p",
                                           "kelas4_modus", "kelas4_konsisten", "n_obs"]
    img = ee.Image.cat([prob.multiply(100).round().rename(nama[:9]), label9, k4_peluang,
                        k4_p.multiply(100).round(), k4_modus, kons.round(), n_obs.min(254)]).toUint8().unmask(255)
    return img, "uint8", 255, nama


# =============================================================================
# BAGIAN 2: Unduh per tile lewat computePixels
# -----------------------------------------------------------------------------
# GEE membatasi satu permintaan (±48 MB, dan batas waktu/memori komputasi). Grid
# dipecah jadi tile UKURAN_TILE; tile yang ditolak karena terlalu besar/berat
# dipecah 4 otomatis. Tile yang tidak menyentuh AoI (+penyangga) dilewati (NoData).
# Tile yang selesai dicatat di <file>.part.json -> unduhan bisa dilanjutkan.
# File kerja (.part) ditulis di folder lokal KERJA, BUKAN di folder proyek: folder
# proyek bisa berada di folder yang disinkronkan Google Drive, yang dapat membatalkan
# rename file yang sedang diunggah. File baru dipindah ke proyek setelah lengkap.
# =============================================================================
KERJA = Path(os.environ.get("BPN_KERJA") or Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir()))
             / "BPN_Dashboard" / "unduh")


def _folder_kerja(p):
    kode = hashlib.md5(str(p.folder).lower().encode()).hexdigest()[:10]
    d = KERJA / f"{p.folder.name}_{kode}"
    d.mkdir(parents=True, exist_ok=True)
    return d

PESAN_PECAH = ("too large", "memory", "timed out", "time limit", "computation", "exceeds")
PESAN_ULANG = ("too many", "rate", "quota", "429", "503", "500", "unavailable", "deadline", "connection")


def _minta(img, g, x, y, w, h):
    req = {"expression": img, "fileFormat": "GEO_TIFF",
           "grid": {"dimensions": {"width": w, "height": h},
                    "affineTransform": {"scaleX": g["res"], "shearX": 0, "translateX": g["x0"] + x * g["res"],
                                        "shearY": 0, "scaleY": -g["res"], "translateY": g["y0"] - y * g["res"]},
                    "crsCode": g["crs"]}}
    with MemoryFile(ee.data.computePixels(req)) as m, m.open() as s:
        return s.read()


def _ambil(img, g, x, y, w, h, coba=6):
    """-> list[(x, y, array)]; memecah tile bila GEE menolak karena berat."""
    for i in range(coba):
        try:
            return [(x, y, _minta(img, g, x, y, w, h))]
        except Exception as e:                                     # noqa: BLE001 (pesan GEE beragam)
            pesan = str(e).lower()
            if any(k in pesan for k in PESAN_PECAH) and min(w, h) > 128:
                w2, h2 = w // 2, h // 2
                return [r for (a, b, c, d) in [(x, y, w2, h2), (x + w2, y, w - w2, h2),
                                               (x, y + h2, w2, h - h2), (x + w2, y + h2, w - w2, h - h2)]
                        for r in _ambil(img, g, a, b, c, d)]
            if any(k in pesan for k in PESAN_ULANG) and i < coba - 1:
                time.sleep(min(60, 2 ** i * 3))
                continue
            raise


def _tile_perlu(p, g, ukuran):
    """Daftar tile (x, y, w, h) yang menyentuh AoI + penyangga."""
    import geopandas as gpd
    from shapely.geometry import box
    aoi = gpd.read_file(p.batas).to_crs(g["crs"]).buffer(p.cfg["penyangga_m"]).union_all()
    out = []
    for y in range(0, g["tinggi"], ukuran):
        for x in range(0, g["lebar"], ukuran):
            w, h = min(ukuran, g["lebar"] - x), min(ukuran, g["tinggi"] - y)
            x0, y1 = g["x0"] + x * g["res"], g["y0"] - y * g["res"]
            if aoi.intersects(box(x0, y1 - h * g["res"], x0 + w * g["res"], y1)):
                out.append((x, y, w, h))
    return out


class Status:
    """Menulis kemajuan ke data/status_unduh.json (dibaca dashboard) + layar."""
    def __init__(self, p, daftar):
        self.f = p.data / "status_unduh.json"
        self.s = {"mulai": time.strftime("%Y-%m-%d %H:%M:%S"), "selesai": False, "galat": None,
                  "file": {path.name: {"tile_selesai": 0, "tile_total": None, "status": "menunggu"}
                           for *_, path in daftar}}
        self.kunci = threading.Lock()
        self.tulis()

    def ubah(self, nama, **kw):
        with self.kunci:
            self.s["file"][nama].update(kw)
            self.tulis()

    def tulis(self):
        teks = json.dumps(self.s, indent=1)
        for i in range(5):                                         # sinkronisasi Drive kadang mengunci file sesaat
            try:
                self.f.write_text(teks)
                return
            except PermissionError:
                time.sleep(0.5 * (i + 1))


def grid_unduh(g, res_min=10.0):
    """Grid lebih halus dari 10 m (citra unggahan resolusi tinggi) -> unduh DW/DEM di 10 m
    (resolusi asli DW) lalu diselaraskan lokal; menghindari unduhan raksasa yang isinya sama."""
    if g["res"] >= res_min:
        return g
    x1, y0 = g["x0"] + g["lebar"] * g["res"], g["y0"] - g["tinggi"] * g["res"]
    return {"crs": g["crs"], "res": res_min, "x0": g["x0"], "y0": g["y0"],
            "lebar": int(math.ceil((x1 - g["x0"]) / res_min)), "tinggi": int(math.ceil((g["y0"] - y0) / res_min))}


def _selaraskan(src_path, g, resampling, dst_path):
    """Raster di grid kasar -> grid proyek (per potongan baris, hemat memori)."""
    from rasterio.vrt import WarpedVRT
    tr = Affine(g["res"], 0, g["x0"], 0, -g["res"], g["y0"])
    with rasterio.open(src_path) as s, WarpedVRT(s, crs=g["crs"], transform=tr, width=g["lebar"],
                                                 height=g["tinggi"], resampling=resampling) as v:
        prof = s.profile | dict(width=g["lebar"], height=g["tinggi"], transform=tr, crs=g["crs"],
                                tiled=True, blockxsize=512, blockysize=512, compress="deflate", BIGTIFF="IF_SAFER")
        with rasterio.open(dst_path, "w", **prof) as o:
            o.descriptions = s.descriptions
            for r0 in range(0, g["tinggi"], 1024):
                w = Window(0, r0, g["lebar"], min(1024, g["tinggi"] - r0))
                o.write(v.read(window=w), window=w)


def unduh_raster(p, g, img, dtype, nodata, nama_band, path, status, g_akhir=None,
                 resampling=rasterio.enums.Resampling.nearest):
    if path.exists():
        status.ubah(path.name, status="sudah ada")
        print(f"[ADA] {path.name}")
        return
    kerja = _folder_kerja(p)
    part, catat = kerja / f"{path.stem}.part.tif", kerja / f"{path.stem}.part.json"
    tiles = _tile_perlu(p, g, int(p.cfg["gee"]["ukuran_tile_px"]))
    selesai = set(map(tuple, json.loads(catat.read_text()))) if catat.exists() and part.exists() else set()
    sisa = [t for t in tiles if t[:2] not in selesai]
    status.ubah(path.name, status="mengunduh", tile_total=len(tiles), tile_selesai=len(tiles) - len(sisa))
    print(f"[UNDUH] {path.name}: {len(sisa)}/{len(tiles)} tile tersisa")

    prof = dict(driver="GTiff", width=g["lebar"], height=g["tinggi"], count=len(nama_band), dtype=dtype,
                nodata=nodata, crs=g["crs"], transform=Affine(g["res"], 0, g["x0"], 0, -g["res"], g["y0"]),
                tiled=True, blockxsize=512, blockysize=512, compress="deflate", predictor=2, BIGTIFF="IF_SAFER")
    if not part.exists():
        with rasterio.open(part, "w", **prof) as o:            # isi awal = nodata
            o.descriptions = tuple(nama_band)
    t0 = time.time()
    with rasterio.open(part, "r+") as o, cf.ThreadPoolExecutor(int(p.cfg["gee"]["paralel"])) as ex:
        kerja = {ex.submit(_ambil, img, g, *t): t for t in sisa}
        for n, fut in enumerate(cf.as_completed(kerja), 1):
            t = kerja[fut]
            for x, y, a in fut.result():                       # galat permanen -> berhenti di sini
                o.write(a.astype(dtype), window=Window(x, y, a.shape[2], a.shape[1]))
            selesai.add(t[:2])
            catat.write_text(json.dumps(sorted(selesai)))
            status.ubah(path.name, tile_selesai=len(tiles) - len(sisa) + n)
            print(f"  {path.name}: {len(tiles) - len(sisa) + n}/{len(tiles)} tile "
                  f"({time.time() - t0:,.0f} dtk)", end="\r")
    if g_akhir is not None and g_akhir != g:                     # grid kasar -> grid proyek
        halus = part.with_name(part.stem + "_halus.tif")
        _selaraskan(part, g_akhir, resampling, halus)
        part.unlink()
        os.replace(halus, part)
    with rasterio.open(part, "r+") as o:
        o.build_overviews([2, 4, 8, 16, 32], rasterio.enums.Resampling.nearest)
    path.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(part), str(path))
    time.sleep(1)
    if not path.exists():
        raise RuntimeError(f"{path.name} hilang setelah dipindah dari {kerja} (sinkronisasi Drive?)")
    catat.unlink(missing_ok=True)
    status.ubah(path.name, status="selesai")
    print(f"\n[SELESAI] {path.name}")


# =============================================================================
# BAGIAN 3: Program utama
# =============================================================================
def inisialisasi(project):
    if ee is None:
        raise SystemExit("Pustaka earthengine-api belum terpasang (pip install earthengine-api), "
                         "atau pilih sumber data terbuka (tanpa GEE).")
    if not project:
        raise SystemExit("gee.project belum diisi di proyek.yaml (ID Google Cloud project Earth Engine)")
    try:
        ee.Initialize(project=project, opt_url="https://earthengine-highvolume.googleapis.com")
    except Exception as e:                                       # noqa: BLE001
        raise SystemExit(f"Gagal masuk Earth Engine: {e}\n"
                         "Login dulu:  jalankan.bat -c \"import ee; ee.Authenticate()\"")


def unduh_semua(folder, jenis=None, tahun=None):
    p = Proyek(folder)
    inisialisasi(p.cfg["gee"]["project"])
    g_akhir = p.grid()
    g = grid_unduh(g_akhir)
    import geopandas as gpd
    b = gpd.read_file(p.batas).buffer(2000).to_crs(4326).union_all().envelope   # filter koleksi: AoI + 2 km
    wilayah = ee.Geometry.Rectangle(list(b.bounds), "EPSG:4326", False)
    daftar = [d for d in p.daftar_unduhan()
              if (not jenis or d[0] in jenis) and (not tahun or d[1] in (None, *tahun))]
    status = Status(p, daftar)
    try:
        for jns, th, m, path in daftar:
            if jns == "citra":
                spec = citra_musim(p, th, m, wilayah)
            elif jns == "dem":
                spec = dem_lereng(p, wilayah)
            else:
                spec = dynamic_world(p, th, wilayah)
            unduh_raster(p, g, *spec, path, status, g_akhir,
                         rasterio.enums.Resampling.bilinear if jns == "dem" else rasterio.enums.Resampling.nearest)
    except BaseException as e:
        status.s["galat"] = f"{type(e).__name__}: {e}"
        status.tulis()
        raise
    status.s["selesai"] = True
    status.tulis()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Unduh citra S2, DEM, Dynamic World dari GEE ke folder proyek")
    ap.add_argument("folder")
    ap.add_argument("--jenis", nargs="+", choices=["citra", "dem", "dw"])
    ap.add_argument("--tahun", type=int, nargs="+")
    a = ap.parse_args()
    unduh_semua(a.folder, a.jenis, a.tahun)
