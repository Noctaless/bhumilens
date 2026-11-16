"""
=====================================================================================
UNGGAH.PY — MENYIAPKAN FILE YANG DIUNGGAH PENGGUNA KE FORMAT YANG DIPAHAMI PIPELINE
=====================================================================================
    buat_dari_unggahan()  AoI (+ LBS & poligon uji opsional) -> folder proyek baru
    siapkan_lbs()         LBS apa pun -> data/lbs.gpkg (kolom WADMKK, LUASHA; dipotong ke AoI)
    siapkan_poligon_uji() poligon digitasi (satu berkas per tahun, atau satu berkas berkolom tahun)
                          -> data/poligon_uji.gpkg (kolom id, kelas, tahun, peran)
=====================================================================================
"""
import re, shutil, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import yaml
from proyek import Proyek, buat_proyek, baca_batas


def nama_folder(induk, nama):
    dasar = re.sub(r"[^a-z0-9]+", "_", nama.lower()).strip("_")[:40] or "proyek"
    dasar = f"{dasar}_{time.strftime('%Y-%m-%d')}"
    f, i = Path(induk) / dasar, 2
    while f.exists():
        f, i = Path(induk) / f"{dasar}_{i}", i + 1
    return f


def siapkan_lbs(p, sumber, layer=None):
    """LBS dari sumber mana pun -> data/lbs.gpkg (dipotong ke AoI + penyangga). Kolom wilayah ditebak,
    luas dihitung ulang. Sumber besar (mis. LBS nasional .gdb di dalam zip) dibaca per kotak AoI saja,
    memakai indeks spasial berkas, tanpa memuat seluruh Indonesia."""
    import geopandas as gpd, pyogrio
    from shapely import force_2d
    src = str(sumber)
    info = pyogrio.read_info(src, layer=layer)
    aoi_g = gpd.read_file(p.batas).buffer(p.cfg["penyangga_m"])
    kotak = tuple(aoi_g.to_crs(info["crs"]).total_bounds)
    g = gpd.read_file(src, layer=layer, bbox=kotak)
    if g.empty:
        raise ValueError("Tidak terdapat poligon LBS yang beririsan dengan wilayah kajian.")
    g = g[g.geometry.notna()].copy()
    g["geometry"] = force_2d(g.geometry.make_valid().values)
    g = g.to_crs(p.grid()["crs"])
    g = g[g.intersects(aoi_g.union_all())].copy()
    if g.empty:
        raise ValueError("Tidak terdapat poligon LBS yang beririsan dengan wilayah kajian.")
    kol = next((k for k in ["WADMKK", "KABKOT", "kabkota", "NAMOBJ", "nama"] if k in g.columns), None)
    g["WADMKK"] = g[kol].astype(str) if kol else "-"
    g["LUASHA"] = g.area / 1e4
    out = p.data / "lbs.gpkg"
    g[["WADMKK", "LUASHA", "geometry"]].to_file(out, layer="lbs", driver="GPKG")
    return out, len(g), float(g.LUASHA.sum())


PORSI_UJI = 0.3                  # poligon tanpa kolom peran: 30% per kelas per tahun disisihkan untuk uji


def bagi_peran(g, porsi_uji=PORSI_UJI, seed=42):
    """Bagi poligon latih/uji secara acak berstrata (tahun x kelas). Strata 1 poligon -> uji."""
    import numpy as np
    rng = np.random.default_rng(seed)
    peran = np.array(["latih"] * len(g), dtype=object)
    for _, idx in g.groupby(["tahun", "kelas"]).indices.items():
        n_uji = max(1, int(round(len(idx) * porsi_uji)))
        peran[rng.permutation(idx)[:n_uji]] = "uji"
    return peran


# Nama kolom poligon digitasi yang dikenali (tanpa membedakan huruf besar/kecil; spasi diabaikan)
KOLOM_POLIGON = {"kelas": ["kelas", "class", "kode_kelas", "kd_kelas"],
                 "tahun": ["tahun", "year", "thn"],
                 "peran": ["peran", "role"],
                 "id": ["id"]}


def kolom_poligon(kolom):
    """{nama baku: nama kolom di berkas} untuk kolom yang dikenali, mis. {"kelas": "Kelas"}."""
    kunci = {}
    for k in kolom:
        if k != "geometry":
            kunci.setdefault(str(k).strip().lower(), k)
    out = {}
    for baku, alias in KOLOM_POLIGON.items():
        ada = next((kunci[a] for a in alias if a in kunci), None)
        if ada is not None:
            out[baku] = ada
    return out


# Tebakan kelas dari isi kolom (angka 1-4 atau nama kelas dalam bahasa Indonesia/Inggris). Frasa
# panjang dicek lebih dulu ("vegetasi tertutup" sebelum "vegetasi"); 0 = tidak dikenali.
KATA_KELAS = [
    ("vegetasi tertutup", 3), ("lahan terbuka", 4), ("vegetasi terbuka", 4), ("kebun campur", 4),
    ("badan air", 1), ("lahan terbangun", 2),
    ("air", 1), ("water", 1), ("sungai", 1), ("danau", 1), ("waduk", 1), ("tambak", 1), ("empang", 1),
    ("kolam", 1), ("laut", 1), ("situ", 1), ("embung", 1),
    ("terbangun", 2), ("bangunan", 2), ("permukiman", 2), ("pemukiman", 2), ("built", 2), ("gedung", 2),
    ("jalan", 2), ("urban", 2), ("settlement", 2), ("perumahan", 2), ("industri", 2), ("kota", 2),
    ("hutan", 3), ("forest", 3), ("tree", 3), ("pohon", 3), ("mangrove", 3), ("bakau", 3), ("perkebunan", 3),
    ("vegetasi", 3), ("vegetation", 3),
    ("sawah", 4), ("padi", 4), ("ladang", 4), ("tegalan", 4), ("semak", 4), ("belukar", 4), ("rumput", 4),
    ("tanah", 4), ("terbuka", 4), ("pertanian", 4), ("bera", 4), ("pekarangan", 4), ("crop", 4), ("grass", 4),
    ("shrub", 4), ("bare", 4), ("paddy", 4), ("rice", 4), ("agri", 4), ("pasir", 4),
]
NAMA_KOLOM_KELAS = ["kelas", "class", "kode_kelas", "kd_kelas", "mc_id", "c_id", "macroclass", "mc_name",
                    "c_name", "classname", "class_name", "lahan", "tutupan", "landcover", "land_cover", "jenis", "keterangan"]


def nilai_teks(v):
    """Nilai kolom -> teks baku untuk dicocokkan (1.0 -> "1"; spasi tepi dibuang)."""
    try:
        f = float(v)
        if f == int(f):
            return str(int(f))
    except (TypeError, ValueError):
        pass
    return "" if v is None else str(v).strip()


def tebak_kelas(v):
    t = nilai_teks(v).lower()
    if t in ("1", "2", "3", "4"):
        return int(t)
    return next((k for kata, k in KATA_KELAS if kata in t), 0) if t else 0


def info_poligon(g, maks_nilai=40, maks_bagian=5000):
    """Pratinjau poligon digitasi untuk pemetaan kolom/nilai di dashboard:
    kolom kandidat + nilai unik (jumlah poligon setelah multipolygon dipecah), saran kolom kelas
    beserta pemetaan nilai -> kelas, dan GeoJSON per poligon (WGS84) untuk pratinjau berwarna."""
    import json as _json
    h = g.explode(index_parts=False).reset_index(drop=True)
    h = h[h.geom_type == "Polygon"]
    kolom = []
    for k in [c for c in g.columns if c != "geometry"]:
        v = h[k].map(nilai_teks)
        hit = v.value_counts()
        if len(hit) > maks_nilai or hit.empty:
            continue
        nilai = [{"v": n, "n": int(c), "saran": tebak_kelas(n)} for n, c in hit.sort_index().items()]
        kenal = sum(x["n"] for x in nilai if x["saran"]) / max(len(h), 1)
        kolom.append({"kolom": k, "nilai": nilai, "kenal": round(kenal, 3)})
    # saran: kolom bernama lazim yang nilainya dikenali > kolom dengan porsi nilai dikenali tertinggi
    nama = {str(k["kolom"]).strip().lower(): k for k in kolom}
    saran = next((nama[n] for n in NAMA_KOLOM_KELAS if n in nama and nama[n]["kenal"] > 0), None)
    if saran is None and kolom:
        terbaik = max(kolom, key=lambda k: (k["kenal"], -len(k["nilai"])))
        saran = terbaik if terbaik["kenal"] > 0 else None
    utm = h.estimate_utm_crs() if h.crs and h.crs.is_geographic else h.crs
    luas = h.to_crs(utm).area if utm else h.area
    w = h.to_crs(4326)
    fitur = []
    if len(w) <= maks_bagian:
        for i, (geom, a) in enumerate(zip(w.geometry, luas)):
            fitur.append({"type": "Feature", "geometry": _json.loads(_json.dumps(geom.__geo_interface__)),
                          "properties": {"luas_m2": round(float(a), 1),
                                         **{k["kolom"]: nilai_teks(h[k["kolom"]].iloc[i]) for k in kolom}}})
    return {"kolom": kolom, "n_bagian": int(len(h)),
            "saran": ({"kolom": saran["kolom"], "peta": {x["v"]: x["saran"] for x in saran["nilai"]}} if saran else None),
            "geojson": {"type": "FeatureCollection", "features": fitur} if fitur else None}


def baca_poligon(sumber, tahun_proyek=None, tahun_berkas=None, aturan=None):
    """Poligon digitasi -> GeoDataFrame berkolom baku kelas, tahun (+ peran). Kolom lain dibuang
    (mis. OBJECTID, Id, Lahan) agar tidak bentrok saat ditulis ke GeoPackage. Multipolygon (mis.
    keluaran SCP: satu fitur per kelas) dipecah menjadi poligon tunggal agar pembagian latih/uji
    dan akurasi dihitung per poligon.
    tahun_berkas: berkas ini milik satu tahun (unggahan per tahun). Kolom tahun lalu tidak wajib:
      - tidak ada / kosong      -> semua poligon diberi tahun_berkas
      - berisi tahun_berkas     -> hanya baris tahun itu yang dipakai (berkas gabungan lama)
      - berisi tahun lain saja  -> ditolak (kemungkinan salah unggah).
    aturan: {"kolom": nama kolom kelas, "peta": {nilai: kode 1-4 | 0 (tidak dipakai)}} dari pemetaan
      di dashboard; kolom kelas lalu dibuat dari kolom itu (berkas tidak perlu berkolom 'kelas')."""
    import pandas as pd
    g = baca_batas(sumber)
    if aturan and aturan.get("kolom"):
        if aturan["kolom"] not in g.columns:
            raise ValueError(f"Kolom {aturan['kolom']} tidak ada di berkas poligon.")
        peta_nilai = {str(k): int(v or 0) for k, v in (aturan.get("peta") or {}).items()}
        kelas = g[aturan["kolom"]].map(lambda v: peta_nilai.get(nilai_teks(v), 0))
        g = g.drop(columns=[c for c in g.columns if c != "geometry" and kolom_poligon([c]).get("kelas")])
        g["kelas"] = kelas
        g = g[g["kelas"].between(1, 4)].copy()
        if g.empty:
            raise ValueError("Belum ada nilai yang dipetakan ke kelas 1–4.")
    peta = kolom_poligon(g.columns)
    wajib = ("kelas",) if tahun_berkas else ("kelas", "tahun")
    kurang = [k for k in wajib if k not in peta]
    if kurang:
        ada = ", ".join(str(k) for k in g.columns if k != "geometry") or "(tidak ada)"
        raise ValueError(f"Poligon digitasi wajib memiliki kolom {' dan '.join(kurang)}. "
                         f"Kolom yang ditemukan di berkas: {ada}.")
    h = g[[*peta.values(), "geometry"]].rename(columns={v: k for k, v in peta.items()})
    h = h.drop(columns="id", errors="ignore")       # id dibuat ulang (unik lintas tahun) di gabung_poligon
    for k in ("kelas", "tahun"):
        if k in h.columns:
            h[k] = pd.to_numeric(h[k].astype(str).str.strip().str.replace(",", "."), errors="coerce")
    if tahun_berkas:
        isi = set(h.tahun.dropna().astype(int)) if "tahun" in h.columns else set()
        if isi and int(tahun_berkas) not in isi:
            raise ValueError(f"Berkas poligon untuk tahun {tahun_berkas} berisi kolom tahun {sorted(isi)}. "
                             f"Periksa kembali apakah berkas diunggah pada tahun yang benar.")
        if isi:
            h = h[h.tahun == int(tahun_berkas)].copy()
        h["tahun"] = int(tahun_berkas)
    kosong = h.kelas.isna() | h.tahun.isna()
    if kosong.all():
        raise ValueError("Kolom kelas harus berisi angka 1–4" + ("" if tahun_berkas else " dan kolom tahun berisi tahun, misalnya 2021") + ".")
    h = h[~kosong].copy()
    h["kelas"], h["tahun"] = h.kelas.astype(int), h.tahun.astype(int)
    salah = sorted(set(h.kelas) - {1, 2, 3, 4})
    if salah:
        raise ValueError(f"Kolom kelas berisi kode {salah}; kode yang diizinkan hanya 1, 2, 3, dan 4.")
    if tahun_proyek:
        lain = sorted(set(h.tahun) - set(int(t) for t in tahun_proyek))
        if lain and not (set(h.tahun) & set(int(t) for t in tahun_proyek)):
            raise ValueError(f"Tahun poligon {lain} tidak sesuai dengan tahun citra proyek {list(tahun_proyek)}.")
        h = h[h.tahun.isin([int(t) for t in tahun_proyek])].copy()
    h = h.explode(index_parts=False).reset_index(drop=True)
    h = h[h.geom_type == "Polygon"].copy()
    return h, int(kosong.sum())


def gabung_poligon(sumber, tahun_proyek=None):
    """sumber = satu berkas berkolom tahun (format lama) ATAU {tahun: berkas} (satu berkas per tahun).
    -> GeoDataFrame (EPSG:4326) berkolom id, kelas, tahun (+ peran). id = tahun x 10000 + urutan,
    sama dengan konvensi Klasifikasi, sehingga unik lintas tahun."""
    import geopandas as gpd
    import pandas as pd
    if isinstance(sumber, dict):                    # nilai: berkas, atau (berkas, aturan pemetaan kelas)
        bagian = []
        for th, f in sorted(sumber.items()):
            berkas, aturan = f if isinstance(f, tuple) else (f, None)
            bagian.append(baca_poligon(berkas, tahun_proyek, th, aturan)[0].to_crs(4326))
        g = gpd.GeoDataFrame(pd.concat(bagian, ignore_index=True), crs=4326)
    else:
        g = baca_poligon(sumber, tahun_proyek)[0].to_crs(4326)
    if g.empty:
        raise ValueError("Tidak ada poligon digitasi yang dapat dipakai untuk tahun citra proyek.")
    g = g.sort_values("tahun", kind="stable").reset_index(drop=True)
    g.insert(0, "id", g.tahun * 10000 + g.groupby("tahun").cumcount() + 1)
    return g


def siapkan_poligon_uji(p, sumber):
    """Poligon digitasi manual -> data/poligon_uji.gpkg (kolom id, kelas, tahun, peran).
    sumber: lihat gabung_poligon. peran latih = ikut melatih model (opsi gabungan);
    peran uji = HANYA untuk akurasi. Baris tanpa peran dibagi acak berstrata tahun x kelas."""
    g = gabung_poligon(sumber, p.cfg.get("tahun"))
    peran = g["peran"].astype(str).str.strip().str.lower() if "peran" in g.columns else None
    if peran is None or not peran.isin(["latih", "uji"]).all():
        acak = bagi_peran(g)
        g["peran"] = acak if peran is None else peran.where(peran.isin(["latih", "uji"]), acak)
    else:
        g["peran"] = peran
    out = p.data / "poligon_uji.gpkg"
    g.to_crs(p.grid()["crs"]).to_file(out, driver="GPKG")
    per = g.groupby(["tahun", "peran"]).size().unstack(fill_value=0).to_dict("index")
    return out, len(g), per


# =============================================================================
# Citra milik pengguna (sumber_citra = "unggah")
# -----------------------------------------------------------------------------
# Templat = urutan band + konversi nilai piksel -> reflektan (reflektan = nilai x skala + offset).
# Nama band yang dikenali pipeline: blue, green, red, nir, swir1, swir2; band lain diberi nama
# "lain" dan diabaikan. Band yang tidak ada (mis. NIR pada foto udara RGB) membuat fitur/saringan
# terkait otomatis tidak dipakai.
# =============================================================================
TEMPLAT = {
    "s2_gee":  {"nama": "Sentinel-2 (ekspor GEE, 6 band B2-B3-B4-B8-B11-B12, x10000)",
                "band": ["blue", "green", "red", "nir", "swir1", "swir2"], "skala": 1e-4, "offset": 0.0},
    "s2_10m":  {"nama": "Sentinel-2 4 band 10 m (B2-B3-B4-B8, x10000)",
                "band": ["blue", "green", "red", "nir"], "skala": 1e-4, "offset": 0.0},
    "landsat": {"nama": "Landsat 8/9 Collection 2 Level-2 (SR_B2..SR_B7)",
                "band": ["blue", "green", "red", "nir", "swir1", "swir2"], "skala": 2.75e-5, "offset": -0.2},
    "planet":  {"nama": "PlanetScope 4 band SR (B-G-R-NIR, x10000)",
                "band": ["blue", "green", "red", "nir"], "skala": 1e-4, "offset": 0.0},
    "rgb8":    {"nama": "RGB 8-bit (foto udara, drone, CSRT warna asli)",
                "band": ["red", "green", "blue"], "skala": 1 / 255, "offset": 0.0},
    "rgbn8":   {"nama": "RGB + NIR 8-bit (mis. SPOT/CSRT multispektral 8-bit)",
                "band": ["red", "green", "blue", "nir"], "skala": 1 / 255, "offset": 0.0},
}
NAMA_BAND = ["blue", "green", "red", "nir", "swir1", "swir2"]
MAKS_PIKSEL = 400_000_000        # per citra; lebih dari ini -> pilih resolusi kerja lebih kasar


def deteksi_citra(path):
    """Ringkasan citra + tebakan templat (pengguna tetap bisa mengganti)."""
    import rasterio
    from rasterio.warp import transform_bounds
    with rasterio.open(path) as s:
        if not s.crs:
            raise ValueError("Citra tidak memiliki sistem koordinat (CRS). Simpan citra sebagai GeoTIFF yang bergeoreferensi.")
        d = [x or "" for x in s.descriptions]
        info = {"band": s.count, "dtype": s.dtypes[0], "crs": s.crs.to_string(),
                "res_m": round(abs(s.res[0]) * (111320 if s.crs.is_geographic else 1), 3),
                "lebar": s.width, "tinggi": s.height, "nodata": s.nodata, "deskripsi": d,
                "bounds_4326": list(transform_bounds(s.crs, "EPSG:4326", *s.bounds))}
    teks = " ".join(d).upper()
    n, dt = info["band"], info["dtype"]
    info["templat"] = ("landsat" if "SR_B" in teks else "s2_gee" if n >= 6 and dt in ("uint16", "int16")
                       else "rgbn8" if n == 4 and dt == "uint8" else "planet" if n == 4
                       else "rgb8" if n == 3 and dt == "uint8" else None)
    from shapely.geometry import mapping
    info["jejak"] = mapping(jejak_citra(path))              # jejak data (WGS84) untuk ditampilkan di peta
    return info


def jejak_citra(path, maks_px=1500):
    """Jejak DATA citra (bukan kotak file): piksel ber-nilai di versi diperkecil -> poligon WGS84.
    Tepi NoData (mis. hasil reproyeksi/mosaik foto udara) tidak ikut."""
    import geopandas as gpd, rasterio
    from rasterio.features import shapes
    from shapely.geometry import shape
    from shapely.ops import unary_union
    with rasterio.open(path) as s:
        f = max(1, max(s.width, s.height) / maks_px)
        oh, ow = max(1, int(s.height / f)), max(1, int(s.width / f))
        m = s.dataset_mask(out_shape=(oh, ow))
        tr = s.transform * s.transform.scale(s.width / ow, s.height / oh)
        geom = unary_union([shape(g) for g, v in shapes((m > 0).astype("uint8"), mask=m > 0, transform=tr) if v])
        if geom.is_empty:
            raise ValueError("Citra tidak berisi data (seluruh piksel bernilai NoData).")
        g = gpd.GeoSeries([geom.buffer(0)], crs=s.crs).to_crs(4326)
    return g.iloc[0].simplify(0.0003)


def _utm_dari(geom4326):
    from proyek import zona_utm
    c = geom4326.centroid
    return zona_utm(c.x, c.y)


def cakupan(citra_paths, aoi=None):
    """Irisan jejak data SEMUA citra (= area yang punya data di semua tahun) dan, bila ada batas
    AoI, berapa persen tiap wilayah yang tertutup. -> dict untuk pratinjau dashboard."""
    import geopandas as gpd
    jejak = [jejak_citra(f) for f in citra_paths]
    bersama = jejak[0]
    for j in jejak[1:]:
        bersama = bersama.intersection(j)
    epsg = _utm_dari(jejak[0])
    luas = lambda g: float(gpd.GeoSeries([g], crs=4326).to_crs(epsg).area.iloc[0] / 1e4)
    out = {"jejak": [gpd.GeoSeries([j], crs=4326).__geo_interface__ for j in jejak],
           "bersama": gpd.GeoSeries([bersama], crs=4326).__geo_interface__,
           "luas_bersama_ha": luas(bersama) if not bersama.is_empty else 0.0,
           "luas_jejak_ha": [luas(j) for j in jejak]}
    if aoi is not None:
        b = baca_batas(aoi).to_crs(4326)
        kol = next((k for k in ["wilayah", "kabkota", "WADMKK", "NAMOBJ", "nama", "NAME_2", "name"] if k in b.columns), None)
        b["wilayah"] = b[kol].astype(str) if kol else [f"Wilayah {i + 1}" for i in range(len(b))]
        b = b.dissolve("wilayah", as_index=False)
        u = b.to_crs(epsg)
        ter = u.intersection(gpd.GeoSeries([bersama], crs=4326).to_crs(epsg).iloc[0])
        out["wilayah"] = [{"wilayah": w, "luas_ha": float(a / 1e4), "tertutup_pct": float(100 * t / a) if a else 0.0}
                          for w, a, t in zip(b.wilayah, u.area, ter.area)]
        tot = float(u.area.sum())
        out["aoi_tertutup_pct"] = float(100 * ter.area.sum() / tot) if tot else 0.0
    return out


def wilayah_dari_citra(citra_paths, aoi, keluaran):
    """Batas proyek untuk citra unggahan: irisan data semua tahun; bila pengguna memberi batas,
    batas itu DIPOTONG ke irisan tsb (wilayah yang tidak tertutup sama sekali dibuang)."""
    import geopandas as gpd
    c = cakupan(citra_paths, aoi)
    bersama = gpd.GeoDataFrame.from_features(c["bersama"]["features"], crs=4326).geometry.iloc[0]
    if bersama.is_empty:
        raise ValueError("Citra antartahun tidak beririsan sehingga tidak ada area yang memiliki data pada semua tahun.")
    if aoi is None:
        g = gpd.GeoDataFrame({"wilayah": ["Area citra"]}, geometry=[bersama], crs=4326)
        catatan = [f"Wilayah kajian adalah cakupan data seluruh citra ({c['luas_bersama_ha']:,.0f} ha)."]
    else:
        if c["aoi_tertutup_pct"] < 0.01:
            raise ValueError("Batas wilayah sama sekali tidak tercakup oleh citra yang diunggah.")
        b = baca_batas(aoi).to_crs(4326)
        kol = next((k for k in ["wilayah", "kabkota", "WADMKK", "NAMOBJ", "nama", "NAME_2", "name"] if k in b.columns), None)
        b["wilayah"] = b[kol].astype(str) if kol else [f"Wilayah {i + 1}" for i in range(len(b))]
        g = b.dissolve("wilayah", as_index=False)[["wilayah", "geometry"]]
        g["geometry"] = g.geometry.intersection(bersama)
        g = g[~g.geometry.is_empty & (g.geometry.area > 0)]
        catatan = [f"Batas wilayah dipotong sesuai cakupan citra; {c['aoi_tertutup_pct']:.1f}% batas tercakup citra."]
        hilang = [w["wilayah"] for w in c["wilayah"] if w["tertutup_pct"] < 0.01]
        if hilang:
            catatan.append(f"Wilayah tanpa cakupan citra tidak disertakan: {', '.join(hilang)}.")
    g.to_file(keluaran, driver="GPKG")
    return keluaran, catatan


def siapkan_citra(p, berkas, band, skala, offset, nodata=None, resolusi_m=None, sensor=None):
    """berkas: {tahun: {musim: path}} -> data/citra_<th>_<musim>.tif, semua di satu grid UTM.
    Grid = batas AoI + penyangga; resolusi = resolusi_m atau resolusi asli citra pertama."""
    import rasterio
    from rasterio.vrt import WarpedVRT
    from rasterio.enums import Resampling
    from rasterio.windows import Window
    from rasterio.transform import Affine
    tahun = sorted(berkas)
    musim = list(berkas[tahun[0]])
    if any(list(berkas[t]) != musim for t in tahun):
        raise ValueError(f"Semua tahun harus memiliki musim citra yang sama: {musim}.")
    asli = deteksi_citra(berkas[tahun[0]][musim[0]])
    res = float(resolusi_m or asli["res_m"])
    res = round(res, 2) if res < 10 else float(round(res))
    cfg = yaml.safe_load((p.folder / "proyek.yaml").read_text(encoding="utf-8"))
    cfg["resolusi_m"] = res
    (p.folder / "proyek.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    (p.data / "grid.json").unlink(missing_ok=True)
    p = Proyek(p.folder)
    g = p.grid()
    if g["lebar"] * g["tinggi"] > MAKS_PIKSEL:
        raise ValueError(f"Grid {g['lebar']} × {g['tinggi']} piksel pada resolusi {res} m terlalu besar; "
                         "pilih resolusi kerja yang lebih kasar atau perkecil wilayah kajian.")
    tr = Affine(g["res"], 0, g["x0"], 0, -g["res"], g["y0"])
    nd = 0
    for th in tahun:
        for mu in musim:
            with rasterio.open(berkas[th][mu]) as s:
                if s.count != len(band):
                    raise ValueError(f"Citra {th} ({mu}) memiliki {s.count} band, sedangkan urutan band yang ditetapkan berisi {len(band)} band.")
                nd = nodata if nodata is not None else (s.nodata if s.nodata is not None else 0)
                res_src = abs(s.res[0]) * (111320 if s.crs.is_geographic else 1)
                rs = Resampling.average if g["res"] > 1.5 * res_src else Resampling.bilinear
                with WarpedVRT(s, crs=g["crs"], transform=tr, width=g["lebar"], height=g["tinggi"],
                               resampling=rs, src_nodata=nd, nodata=nd) as v:
                    prof = dict(driver="GTiff", width=g["lebar"], height=g["tinggi"], count=s.count,
                                dtype=s.dtypes[0], nodata=nd, crs=g["crs"], transform=tr, tiled=True,
                                blockxsize=512, blockysize=512, compress="deflate", BIGTIFF="IF_SAFER")
                    with rasterio.open(p.citra(th, mu), "w", **prof) as o:
                        o.descriptions = tuple(band)
                        for r0 in range(0, g["tinggi"], 1024):
                            w = Window(0, r0, g["lebar"], min(1024, g["tinggi"] - r0))
                            o.write(v.read(window=w), window=w)
                    with rasterio.open(p.citra(th, mu), "r+") as o:
                        o.build_overviews([2, 4, 8, 16, 32], Resampling.average)
    return {"sensor": sensor, "band": list(band), "skala": float(skala), "offset": float(offset),
            "nodata": float(nd), "musim": musim, "resolusi_m": res}


def buat_dari_unggahan(induk, nama, tahun, aoi, gee_project, lbs=None, poligon_uji=None, citra=None,
                       lbs_nasional=None, sumber_data="gee"):
    """lbs_nasional (opsional): {"path", "layer", "label"} dipakai bila lbs (unggahan) tidak diberikan."""
    """citra (opsional): {"berkas": {th: {musim: path}}, "band": [...], "skala", "offset", "nodata",
    "resolusi_m", "sensor"}. Tanpa citra -> Sentinel-2 otomatis dari GEE.
    aoi boleh None bila citra diunggah (AoI = jejak citra tahun pertama)."""
    if poligon_uji:                    # periksa lebih dulu agar proyek setengah jadi tidak tertinggal
        gabung_poligon(poligon_uji, tahun)
    folder = nama_folder(induk, nama)
    try:
        return _buat_dari_unggahan(folder, nama, tahun, aoi, gee_project, lbs, poligon_uji, citra, lbs_nasional,
                                   sumber_data)
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)   # galat di tengah jalan -> jangan tinggalkan proyek setengah jadi
        raise


def _buat_dari_unggahan(folder, nama, tahun, aoi, gee_project, lbs, poligon_uji, citra, lbs_nasional,
                        sumber_data="gee"):
    catatan = []
    if citra:
        # Citra unggahan menentukan wilayah: irisan data semua tahun (batas pengguna, bila ada, dipotong)
        folder.mkdir(parents=True)
        semua = [f for mm in citra["berkas"].values() for f in mm.values()]
        aoi, c = wilayah_dari_citra(semua, aoi, folder / "_wilayah_citra.gpkg")
        catatan += c
    elif aoi is None:
        raise ValueError("Batas wilayah wajib diisi apabila citra diambil otomatis.")
    p = buat_proyek(folder, aoi, tahun, gee_project, nama, timpa=True, sumber_data=sumber_data)
    if sumber_data == "terbuka":
        catatan.append("sumber data terbuka (Planetary Computer, tanpa Google Earth Engine): Sentinel-2 L2A, "
                       "Copernicus DEM, juri sampel Esri/IO LULC + ESA WorldCover; metode berbeda dari jalur GEE, "
                       "uji akurasi dengan poligon uji.")
    if citra:
        kontrak = siapkan_citra(p, citra["berkas"], citra["band"], citra["skala"], citra["offset"],
                                citra.get("nodata"), citra.get("resolusi_m"), citra.get("sensor"))
        cfg = yaml.safe_load((p.folder / "proyek.yaml").read_text(encoding="utf-8"))
        cfg["sumber_citra"], cfg["citra"] = "unggah", kontrak
        (p.folder / "proyek.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False),
                                              encoding="utf-8")
        p = Proyek(folder)
        g = p.grid()
        catatan.append(f"citra: {kontrak['sensor'] or 'unggahan'}, band {kontrak['band']}, "
                       f"{g['res']} m, grid {g['lebar']} x {g['tinggi']}")
        if not {"nir", "swir1"} <= set(kontrak["band"]):
            catatan.append("citra tanpa NIR/SWIR: saringan spektral sampel dilewati (juri DW + LBS saja)")
    cfg = yaml.safe_load((p.folder / "proyek.yaml").read_text(encoding="utf-8"))
    if lbs:
        f, n, ha = siapkan_lbs(p, lbs)
        cfg["lbs"], cfg["lbs_layer"], cfg["lbs_sumber"] = "data/lbs.gpkg", "lbs", "LBS unggahan pengguna"
        catatan.append(f"LBS unggahan: {n:,} poligon, {ha:,.0f} ha di sekitar wilayah kajian.")
    elif lbs_nasional:
        try:
            f, n, ha = siapkan_lbs(p, lbs_nasional["path"], lbs_nasional.get("layer"))
            cfg["lbs"], cfg["lbs_layer"], cfg["lbs_sumber"] = "data/lbs.gpkg", "lbs", lbs_nasional["label"]
            catatan.append(f"{lbs_nasional['label']}: {n:,} poligon, {ha:,.0f} ha di sekitar wilayah kajian.")
        except ValueError:
            catatan.append(f"{lbs_nasional['label']} tidak memiliki poligon di wilayah ini; proyek berjalan tanpa LBS.")
    if poligon_uji:
        f, n, per = siapkan_poligon_uji(p, poligon_uji)
        cfg["poligon_uji"] = "data/poligon_uji.gpkg"
        catatan.append(f"poligon digitasi: {n} poligon; latih/uji per tahun {per}")
    (p.folder / "proyek.yaml").write_text(
        "# Pengaturan proyek. Nilai yang tidak ditulis memakai bawaan di engine/proyek.py (BAGIAN 1).\n"
        + yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return Proyek(folder), catatan
