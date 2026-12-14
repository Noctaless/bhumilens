"""
=====================================================================================
PROYEK.PY — SATU FOLDER = SATU WILAYAH KAJIAN (AoI) YANG BISA DIPROSES PIPELINE
=====================================================================================
Tujuan: pipeline tidak lagi terikat ke Sarbagita. Pengguna cukup memberi batas
wilayah (AoI) + tahun; semua data lain diambil otomatis dari Google Earth Engine
(gee_unduh.py) dan semua hasil ditulis di folder proyek itu sendiri.

Isi folder proyek:
    proyek.yaml          pengaturan (nama, tahun, musim, GEE, data opsional)
    batas_aoi.gpkg       batas wilayah (UTM), satu baris per wilayah (mis. kab/kota)
    data/grid.json       grid piksel tetap (CRS UTM, 10 m) -> semua tahun bertumpuk
    data/citra_<th>_<musim>.tif, data/dem_lereng.tif, data/dw_<th>.tif   (dari GEE)
    output/1_hasil, 2_cek, 3_proses                                        (dari pipeline)

Membuat proyek baru (dari folder Dashboard):
    jalankan.bat engine\\proyek.py <folder_proyek> --aoi <file batas> --tahun 2016 2021 --gee-project <id>
    (file batas: .gpkg / .shp / .geojson / .kml / .zip berisi shapefile)
=====================================================================================
"""
import argparse, json, math, re, zipfile
from pathlib import Path

try:
    import rasterio  # noqa: F401  dimuat lebih dulu: DLL PROJ-nya yang dipakai pyproj/geopandas (Windows)
except ImportError:
    pass
import yaml

# =============================================================================
# BAGIAN 1: Nilai bawaan (dipakai bila tidak ditulis di proyek.yaml)
# -----------------------------------------------------------------------------
# Jendela musim bawaan = Bali (kemarau Mei-Okt, hujan Nov tahun sebelumnya-Apr).
# Format tanggal "<geser tahun>-BB-HH": "+0-05-01" = 1 Mei tahun itu,
# "-1-11-01" = 1 Nov tahun sebelumnya. Tanggal akhir tidak ikut.
# "isi_*" = jendela 12 bulan untuk mengisi piksel yang tidak punya pengamatan bersih.
# Wilayah dengan pola musim lain (mis. Sumatra bagian utara) ubah di proyek.yaml.
# =============================================================================
BAWAAN = {
    "tahun": [2016, 2021],
    "musim": {
        "kemarau": {"awal": "+0-05-01", "akhir": "+0-11-01", "isi_awal": "+0-01-01", "isi_akhir": "+1-01-01"},
        "hujan":   {"awal": "-1-11-01", "akhir": "+0-05-01", "isi_awal": "-1-11-01", "isi_akhir": "+0-11-01"},
    },
    "jendela_dw": {"awal": "-1-11-01", "akhir": "+0-11-01"},   # rangkuman Dynamic World setahun
    "resolusi_m": 10,
    "penyangga_m": 1000,        # citra diambil 1 km lebih luas dari AoI (filter tetangga tidak kehabisan piksel)
    "kolom_wilayah": None,      # kolom nama wilayah di batas_aoi (None = dideteksi otomatis)
    "gee": {
        "project": None,        # ID Google Cloud project yang terdaftar di Earth Engine
        "awan_ambang": 0.60,    # Cloud Score+ cs_cdf >= ambang dianggap bersih
        "ukuran_tile_px": 1024, # tile unduhan (dipecah otomatis bila GEE menolak)
        "paralel": 8,           # jumlah unduhan bersamaan
    },
    "lbs": None,                # opsional: file LBS (juri kelas 4 + uji kesesuaian sawah)
    "lbs_layer": None,
    "poligon_uji": None,        # opsional: poligon digitasi manual (kolom id, kelas, tahun, peran)
    # Sumber citra: "gee" = Sentinel-2 L1C otomatis (bawaan); "unggah" = citra milik pengguna.
    # Untuk "unggah", bagian "citra" berisi kontrak band (diisi engine/unggah.py):
    #   citra: {sensor: ..., band: [red, green, blue, ...], skala: 0.0001, offset: 0, nodata: 0,
    #           musim: [utama] atau [kemarau, hujan]}
    # DEM & Dynamic World tetap diambil otomatis dari GEE ke grid citra itu.
    "sumber_citra": "gee",
    "citra": None,
    # Sumber data otomatis: "gee" = Google Earth Engine (bawaan, metode tervalidasi);
    # "terbuka" = Microsoft Planetary Computer tanpa akun (engine/terbuka_unduh.py): Sentinel-2 L2A
    # (masking SCL, median), Copernicus DEM, juri sampel dari Esri/IO LULC tahunan + ESA WorldCover
    # pengganti Dynamic World. Satu proyek = satu sumber untuk semua tahun (jangan dicampur).
    # "luring" = sama dengan "terbuka", tetapi DEM & peta acuan dibaca dari folder data lokal server
    # (BHUMI_DATA_LURING, disiapkan tools/siapkan_data_luring.py), tanpa internet; citra wajib diunggah.
    "sumber_data": "gee",
    "terbuka": {
        "scl_buang": [0, 1, 3, 8, 9, 10, 11],   # nodata, saturasi, bayangan awan, awan sedang/tinggi, cirrus, salju
        "maks_awan_adegan": 90,                 # % awan adegan (= filter CLOUDY_PIXEL_PERCENTAGE < 90 di GEE)
        "ukuran_blok_px": 1024,
        "paralel": 16,
    },
}
BATAS_MAKS_HA = 2_000_000       # AoI lebih luas dari ini sebaiknya dipecah (memori & waktu unduh)


def _gabung(dasar, atas):
    out = dict(dasar)
    for k, v in (atas or {}).items():
        out[k] = _gabung(dasar[k], v) if isinstance(v, dict) and isinstance(dasar.get(k), dict) else v
    return out


def tanggal(th, teks):
    """('+0-05-01', 2021) -> '2021-05-01';  ('-1-11-01', 2021) -> '2020-11-01'."""
    m = re.fullmatch(r"([+-]?\d+)(-\d\d-\d\d)", teks)
    if not m:
        raise ValueError(f"format tanggal musim salah: {teks!r} (contoh '+0-05-01')")
    return f"{th + int(m.group(1))}{m.group(2)}"


# =============================================================================
# BAGIAN 2: Objek proyek
# =============================================================================
class Proyek:
    def __init__(self, folder):
        self.folder = Path(folder).resolve()
        f = self.folder / "proyek.yaml"
        if not f.exists():
            raise FileNotFoundError(f"{f} tidak ada. Buat dulu:  engine/proyek.py {folder} --aoi <batas> ...")
        self.cfg = _gabung(BAWAAN, yaml.safe_load(f.read_text(encoding="utf-8")) or {})
        self.nama = self.cfg.get("nama", self.folder.name)
        self.tahun = sorted(int(t) for t in self.cfg["tahun"])
        self.unggah = self.cfg.get("sumber_citra") == "unggah"
        self.luring = self.cfg.get("sumber_data") == "luring"
        self.terbuka = self.cfg.get("sumber_data") == "terbuka" or self.luring   # luring = jalur terbuka, data lokal
        self.musim = list(self.cfg["citra"]["musim"]) if self.unggah else list(self.cfg["musim"])
        self.data = self.folder / "data"
        self.output = self.folder / "output"
        self.batas = self.folder / "batas_aoi.gpkg"

    def _opsional(self, kunci):
        v = self.cfg.get(kunci)
        return (self.folder / v).resolve() if v else None

    @property
    def lbs(self):
        return self._opsional("lbs")

    @property
    def poligon_uji(self):
        return self._opsional("poligon_uji")

    def citra(self, th, musim):
        return self.data / f"citra_{th}_{musim}.tif"

    def dw(self, th):
        return self.data / f"dw_{th}.tif"

    @property
    def dem(self):
        return self.data / "dem_lereng.tif"

    def daftar_unduhan(self):
        """[(jenis, tahun, musim, path)] semua file yang harus diambil dari GEE."""
        out = [("dem", None, None, self.dem)]
        for th in self.tahun:
            if not self.unggah:                                    # citra unggahan sudah ada di data/
                out += [("citra", th, m, self.citra(th, m)) for m in self.musim]
            out.append(("dw", th, None, self.dw(th)))
        return out

    # -------------------------------------------------------------------------
    # Grid tetap: UTM zona dari titik tengah AoI, resolusi 10 m, titik asal
    # kelipatan 10 m (= grid asli Sentinel-2). Disimpan sekali di data/grid.json
    # supaya tahun yang ditambahkan belakangan tetap bertumpuk piksel demi piksel.
    # -------------------------------------------------------------------------
    def grid(self):
        f = self.data / "grid.json"
        if f.exists():
            return json.loads(f.read_text())
        import geopandas as gpd
        b = gpd.read_file(self.batas)
        crs = b.crs.to_string()
        res = float(self.cfg["resolusi_m"])
        x0, y0, x1, y1 = b.buffer(self.cfg["penyangga_m"]).total_bounds
        x0, y0 = math.floor(x0 / res) * res, math.floor(y0 / res) * res
        x1, y1 = math.ceil(x1 / res) * res, math.ceil(y1 / res) * res
        g = {"crs": crs, "res": res, "x0": x0, "y0": y1,
             "lebar": int(round((x1 - x0) / res)), "tinggi": int(round((y1 - y0) / res))}
        self.data.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(g, indent=2))
        return g


# =============================================================================
# BAGIAN 3: Membuat proyek baru dari file batas wilayah
# =============================================================================
def zona_utm(lon, lat):
    """EPSG UTM WGS84 untuk titik (lon, lat). Indonesia: zona 46-54, utara 326xx, selatan 327xx.
    Bujur dinormalkan ke -180..180 (peta web bisa memberi bujur > 180 bila peta digeser
    melewati satu putaran bumi); zona dibatasi 1-60."""
    lon = (lon + 180) % 360 - 180
    if not -80 <= lat <= 84:
        raise ValueError("Wilayah kajian berada di daerah kutub (di luar lintang 80° LS sampai 84° LU); "
                         "sistem koordinat UTM tidak berlaku di sana.")
    zona = min(max(int((lon + 180) // 6) + 1, 1), 60)
    return (32700 if lat < 0 else 32600) + zona


def rapikan_bujur(gj):
    """GeoJSON hasil gambar di peta web: geser tiap fitur kelipatan 360° agar titik tengahnya
    berada di -180..180 (Leaflet memberi bujur 200, 380, dst. bila peta digeser ke salinan
    bumi berikutnya). Fitur digeser utuh, bukan per titik, agar bentuknya tidak terpotong."""
    def koord(t):
        if isinstance(t, list) and t and isinstance(t[0], (int, float)):
            return [t]
        return [c for x in (t or []) for c in koord(x)]

    def geser(t, d):
        if isinstance(t, list) and t and isinstance(t[0], (int, float)):
            return [t[0] + d] + list(t[1:])
        return [geser(x, d) for x in t]

    fitur = gj.get("features") if gj.get("type") == "FeatureCollection" else [gj]
    for f in fitur:
        g = f.get("geometry", f) if f.get("type") == "Feature" else f
        xs = [c[0] for c in koord(g.get("coordinates"))]
        if not xs:
            continue
        tengah = (min(xs) + max(xs)) / 2
        d = -360 * round(tengah / 360)
        if d:
            g["coordinates"] = geser(g["coordinates"], d)
    return gj


def baca_batas(path):
    """Baca file batas (gpkg/shp/geojson/kml/zip) -> GeoDataFrame poligon valid."""
    import geopandas as gpd
    from shapely.ops import unary_union
    path = Path(path)
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as z:
            shp = [n for n in z.namelist() if n.lower().endswith((".shp", ".gpkg", ".geojson", ".kml"))]
        if not shp:
            raise ValueError("Berkas zip tidak berisi .shp, .gpkg, .geojson, atau .kml.")
        path = f"zip://{path}!{shp[0]}"
    g = gpd.read_file(path)
    if g.crs is None:
        raise ValueError("Berkas batas tidak memiliki sistem koordinat (CRS).")
    g = g[g.geometry.notna() & ~g.geometry.is_empty].copy()
    g["geometry"] = g.geometry.make_valid()
    g = g[g.geom_type.isin(["Polygon", "MultiPolygon", "GeometryCollection"])]
    g["geometry"] = g.geometry.apply(
        lambda x: x if x.geom_type != "GeometryCollection"
        else unary_union([p for p in x.geoms if p.area > 0]))
    if g.empty:
        raise ValueError("Berkas batas tidak berisi poligon.")
    return g


def buat_proyek(folder, aoi, tahun=None, gee_project=None, nama=None, kolom_wilayah=None, timpa=False,
                sumber_data="gee"):
    folder = Path(folder).resolve()
    if (folder / "proyek.yaml").exists() and not timpa:
        raise FileExistsError(f"proyek sudah ada di {folder} (pakai timpa=True / --timpa)")
    folder.mkdir(parents=True, exist_ok=True)
    g = baca_batas(aoi)
    c = g.to_crs(4326).union_all().centroid
    epsg = zona_utm(c.x, c.y)
    g = g.to_crs(epsg)
    ha = g.area.sum() / 1e4
    if ha > BATAS_MAKS_HA:
        raise ValueError(f"Wilayah kajian seluas {ha:,.0f} ha melebihi batas {BATAS_MAKS_HA:,} ha; pecah menjadi beberapa proyek per kabupaten atau provinsi.")
    # Kolom nama wilayah: pakai yang diminta, atau tebak dari nama kolom yang lazim (RBI/BIG/GADM)
    import pandas as pd
    teks = [k for k in g.columns if k != "geometry" and not pd.api.types.is_numeric_dtype(g[k])]
    if kolom_wilayah is None:
        lazim = ["wilayah", "kabkota", "WADMKK", "NAMOBJ", "nama", "NAME_2", "name"]
        kolom_wilayah = next((k for k in lazim if k in g.columns), teks[0] if teks else None)
    out = g[[kolom_wilayah, "geometry"]].rename(columns={kolom_wilayah: "wilayah"}) if kolom_wilayah \
        else g[["geometry"]].assign(wilayah=[f"wilayah_{i + 1}" for i in range(len(g))])
    out = out.dissolve("wilayah", as_index=False)[["wilayah", "geometry"]]
    out.to_file(folder / "batas_aoi.gpkg", driver="GPKG")

    cfg = {"nama": nama or folder.name, "tahun": [int(t) for t in (tahun or BAWAAN["tahun"])],
           "kolom_wilayah": "wilayah", "gee": {"project": gee_project}}
    if sumber_data in ("terbuka", "luring"):
        cfg["sumber_data"] = sumber_data
    (folder / "proyek.yaml").write_text(
        "# Pengaturan proyek. Nilai yang tidak ditulis memakai bawaan di engine/proyek.py (BAGIAN 1).\n"
        + yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    (folder / "data" / "grid.json").unlink(missing_ok=True)
    p = Proyek(folder)
    g = p.grid()
    print(f"proyek '{p.nama}': {len(out)} wilayah, {ha:,.0f} ha, EPSG:{epsg}, "
          f"grid {g['lebar']} x {g['tinggi']} piksel ({g['res']:.0f} m)")
    return p


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Buat folder proyek baru dari file batas AoI")
    ap.add_argument("folder")
    ap.add_argument("--aoi", required=True, help="file batas (.gpkg/.shp/.geojson/.kml/.zip)")
    ap.add_argument("--tahun", type=int, nargs="+")
    ap.add_argument("--gee-project")
    ap.add_argument("--nama")
    ap.add_argument("--kolom-wilayah")
    ap.add_argument("--timpa", action="store_true")
    ap.add_argument("--sumber-data", choices=["gee", "terbuka", "luring"], default="gee")
    a = ap.parse_args()
    buat_proyek(a.folder, a.aoi, a.tahun, a.gee_project, a.nama, a.kolom_wilayah, a.timpa, a.sumber_data)
