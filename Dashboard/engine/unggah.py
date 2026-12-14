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


def perbarui_poligon(p, sumber=None, hapus=()):
    """Poligon digitasi untuk proyek yang SUDAH ada (digambar setelah citra proyek tersedia).
    sumber = {tahun: berkas | (berkas, aturan)}: poligon tahun itu DIGANTI; tahun lain dipertahankan.
    hapus = tahun yang poligonnya dibuang. Menulis data/poligon_uji.gpkg + proyek.yaml (poligon_uji),
    lalu klasifikasi berikutnya otomatis memakai metode gabungan (klasifikasi.metode)."""
    import geopandas as gpd
    import pandas as pd
    crs = p.grid()["crs"]
    ganti = {int(t) for t in (sumber or {})} | {int(t) for t in hapus}
    lama = None
    if p.poligon_uji and p.poligon_uji.exists():
        lama = gpd.read_file(p.poligon_uji).to_crs(crs)
        lama = lama[~lama.tahun.astype(int).isin(ganti)].drop(columns="id", errors="ignore")
    bagian = [lama] if lama is not None and len(lama) else []
    if sumber:
        g = gabung_poligon(sumber, p.tahun).drop(columns="id")
        peran = g["peran"].astype(str).str.strip().str.lower() if "peran" in g.columns else None
        acak = bagi_peran(g)
        g["peran"] = acak if peran is None else peran.where(peran.isin(["latih", "uji"]), acak)
        bagian.append(g.to_crs(crs))
    f_yaml = p.folder / "proyek.yaml"
    cfg = yaml.safe_load(f_yaml.read_text(encoding="utf-8")) or {}
    out = p.data / "poligon_uji.gpkg"
    if bagian:
        g = gpd.GeoDataFrame(pd.concat(bagian, ignore_index=True), crs=crs)
        g["tahun"] = g.tahun.astype(int)
        g = g.sort_values("tahun", kind="stable").reset_index(drop=True)
        g.insert(0, "id", g.tahun * 10000 + g.groupby("tahun").cumcount() + 1)
        g = g[["id", "kelas", "tahun", "peran", "geometry"]]
        out.unlink(missing_ok=True)
        g.to_file(out, driver="GPKG")
        cfg["poligon_uji"] = "data/poligon_uji.gpkg"
        per = g.groupby(["tahun", "peran"]).size().unstack(fill_value=0).to_dict("index")
    else:
        out.unlink(missing_ok=True)
        cfg["poligon_uji"] = None
        g, per = [], {}
    f_yaml.write_text("# Pengaturan proyek. Nilai yang tidak ditulis memakai bawaan di engine/proyek.py (BAGIAN 1).\n"
                      + yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return len(g), {int(k): {kk: int(vv) for kk, vv in v.items()} for k, v in per.items()}


# =============================================================================
# Citra milik pengguna (sumber_citra = "unggah")
# -----------------------------------------------------------------------------
# Templat = urutan band + konversi nilai piksel -> reflektan (reflektan = nilai x skala + offset).
# Nama band yang dikenali pipeline: blue, green, red, nir, swir1, swir2; band lain diberi nama
# "lain" dan diabaikan. Band yang tidak ada (mis. NIR pada foto udara RGB) membuat fitur/saringan
# terkait otomatis tidak dipakai.
# =============================================================================
# kelompok = tombol "jenis citra" di dashboard (bahasa awam); ket = penjelasan singkat untuk tombol itu.
L = "lain"
TEMPLAT = {
    "s2_gee":  {"nama": "Sentinel-2 (ekspor GEE, 6 band B2-B3-B4-B8-B11-B12, x10000)", "kelompok": "sentinel",
                "ket": "6 band: biru, hijau, merah, inframerah dekat, dua inframerah gelombang pendek",
                "band": ["blue", "green", "red", "nir", "swir1", "swir2"], "skala": 1e-4, "offset": 0.0},
    "s2_10m":  {"nama": "Sentinel-2 4 band 10 m (B2-B3-B4-B8, x10000)", "kelompok": "sentinel",
                "ket": "4 band: biru, hijau, merah, inframerah dekat",
                "band": ["blue", "green", "red", "nir"], "skala": 1e-4, "offset": 0.0},
    "s2_semua": {"nama": "Sentinel-2 semua band (B1-B12, 12 band, x10000)", "kelompok": "sentinel",
                 "ket": "12 band lengkap (B1 sampai B12, termasuk B8A)",
                 "band": [L, "blue", "green", "red", L, L, L, "nir", L, L, "swir1", "swir2"], "skala": 1e-4, "offset": 0.0},
    "landsat": {"nama": "Landsat 8/9 Collection 2 Level-2 (SR_B2..SR_B7)", "kelompok": "landsat89",
                "ket": "6 band SR_B2 sampai SR_B7",
                "band": ["blue", "green", "red", "nir", "swir1", "swir2"], "skala": 2.75e-5, "offset": -0.2},
    "landsat7b": {"nama": "Landsat 8/9 Collection 2 Level-2 (SR_B1..SR_B7, 7 band)", "kelompok": "landsat89",
                  "ket": "7 band SR_B1 sampai SR_B7",
                  "band": [L, "blue", "green", "red", "nir", "swir1", "swir2"], "skala": 2.75e-5, "offset": -0.2},
    "landsat457": {"nama": "Landsat 4/5/7 Collection 2 Level-2 (SR_B1..SR_B5, SR_B7)", "kelompok": "landsat57",
                   "ket": "6 band SR_B1, B2, B3, B4, B5, B7",
                   "band": ["blue", "green", "red", "nir", "swir1", "swir2"], "skala": 2.75e-5, "offset": -0.2},
    "planet":  {"nama": "PlanetScope 4 band SR (B-G-R-NIR, x10000)", "kelompok": "planet",
                "ket": "4 band: biru, hijau, merah, inframerah dekat",
                "band": ["blue", "green", "red", "nir"], "skala": 1e-4, "offset": 0.0},
    "planet8": {"nama": "PlanetScope 8 band SR (SuperDove, x10000)", "kelompok": "planet",
                "ket": "8 band SuperDove (biru pesisir sampai inframerah dekat)",
                "band": [L, "blue", L, "green", L, "red", L, "nir"], "skala": 1e-4, "offset": 0.0},
    "rgbn8":   {"nama": "RGB + NIR 8-bit (mis. SPOT/CSRT multispektral 8-bit)", "kelompok": "resolusi_tinggi",
                "ket": "4 band 8-bit: merah, hijau, biru, inframerah dekat (SPOT, Pleiades, CSRT)",
                "band": ["red", "green", "blue", "nir"], "skala": 1 / 255, "offset": 0.0},
    "rgb8":    {"nama": "RGB 8-bit (foto udara, drone, CSRT warna asli)", "kelompok": "foto_udara",
                "ket": "3 band warna asli 8-bit (nilai 0 sampai 255)",
                "band": ["red", "green", "blue"], "skala": 1 / 255, "offset": 0.0},
}
# Tombol jenis citra (urutan tampil); templat pertama kelompok = bawaan bila jumlah band tidak cocok templat lain
KELOMPOK = {
    "sentinel": {"nama": "Sentinel-2", "ket": "Satelit Eropa, gratis, detail 10 m. Biasanya diunduh dari Google Earth Engine atau Copernicus."},
    "landsat89": {"nama": "Landsat 8 atau 9", "ket": "Satelit Amerika, gratis, detail 30 m, sejak 2013."},
    "landsat57": {"nama": "Landsat 5 atau 7", "ket": "Landsat generasi lama (1984 sampai 2022), detail 30 m."},
    "planet": {"nama": "PlanetScope", "ket": "Satelit komersial Planet, detail 3 m."},
    "resolusi_tinggi": {"nama": "SPOT, Pleiades, atau CSRT", "ket": "Citra resolusi tinggi 4 band (ada inframerah) dengan nilai 0 sampai 255."},
    "foto_udara": {"nama": "Foto udara atau drone", "ket": "Gambar warna biasa (merah, hijau, biru) tanpa inframerah."},
}
# Nama band yang dikenali dari metadata citra (deskripsi band) -> nama band pipeline
_BAND_S2 = {"B1": L, "B2": "blue", "B3": "green", "B4": "red", "B5": L, "B6": L, "B7": L, "B8": "nir", "B8A": L,
            "B9": L, "B10": L, "B11": "swir1", "B12": "swir2"}
_BAND_L89 = {"SR_B1": L, "SR_B2": "blue", "SR_B3": "green", "SR_B4": "red", "SR_B5": "nir", "SR_B6": "swir1", "SR_B7": "swir2"}
_BAND_L457 = {"SR_B1": "blue", "SR_B2": "green", "SR_B3": "red", "SR_B4": "nir", "SR_B5": "swir1", "SR_B7": "swir2"}
_BAND_UMUM = {"BLUE": "blue", "BIRU": "blue", "GREEN": "green", "HIJAU": "green", "RED": "red", "MERAH": "red",
              "NIR": "nir", "NEAR INFRARED": "nir", "NEAR-INFRARED": "nir", "SWIR1": "swir1", "SWIR 1": "swir1",
              "SWIR2": "swir2", "SWIR 2": "swir2"}
NAMA_BAND = ["blue", "green", "red", "nir", "swir1", "swir2"]
MAKS_PIKSEL = 400_000_000        # per citra; lebih dari ini -> pilih resolusi kerja lebih kasar


def _statistik_band(s, maks_px=400):
    """Persentil 2/50/98 tiap band dari versi diperkecil (tanpa NoData) -> [[p2, p50, p98], ...]."""
    import numpy as np
    f = max(1, max(s.width, s.height) / maks_px)
    a = s.read(out_shape=(s.count, max(1, int(s.height / f)), max(1, int(s.width / f))), masked=True)
    out = []
    for b in a:
        v = b.compressed() if np.ma.isMaskedArray(b) else b.ravel()
        v = v[np.isfinite(v)] if v.dtype.kind == "f" else v
        out.append([float(x) for x in np.percentile(v, [2, 50, 98])] if v.size else [0.0, 0.0, 0.0])
    return out


def _band_dari_deskripsi(d):
    """Nama band di metadata (B2, SR_B4, red, NIR, ...) -> (urutan band pipeline, sensor tebakan) atau (None, None)."""
    kunci = [x.strip().upper() for x in d]
    if not any(kunci):
        return None, None
    if any(k.startswith("SR_B") for k in kunci):
        # SR_B6 hanya ada pada Landsat 8/9 (Landsat 4/5/7 Level-2 SR tidak punya SR_B6)
        peta, sensor = (_BAND_L89, "landsat89") if "SR_B6" in kunci else (_BAND_L457, "landsat57")
    elif all(k in _BAND_S2 for k in kunci if k):
        peta, sensor = _BAND_S2, "sentinel"
    else:
        peta, sensor = _BAND_UMUM, None
    band = [peta.get(k, L) for k in kunci]
    dikenal = [b for b in band if b != L]
    if len(dikenal) < 3 or len(set(dikenal)) != len(dikenal):
        return None, None
    return band, sensor


def deteksi_citra(path):
    """Ringkasan citra + tebakan jenis citra (pengguna tetap bisa mengganti).
    templat   : kunci TEMPLAT tebakan (None = tidak dikenali)
    band_tebakan, skala_tebakan, offset_tebakan : diisi bila urutan/skala dibaca dari metadata atau nilai piksel
                (menimpa isi templat)
    yakin     : "tinggi" (dari nama band di metadata), "sedang" (jumlah band + tipe data + rentang nilai cocok),
                "rendah" (hanya jumlah band); alasan = kalimat sederhana untuk pengguna"""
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
        try:
            stat = _statistik_band(s)
        except Exception:                                          # noqa: BLE001 - statistik hanya pelengkap
            stat = None
    info["statistik"] = stat
    info |= tebak_jenis(info, Path(path).name)
    from shapely.geometry import mapping
    info["jejak"] = mapping(jejak_citra(path))              # jejak data (WGS84) untuk ditampilkan di peta
    return info


def tebak_jenis(info, nama_berkas=""):
    n, dt, d, stat = info["band"], info["dtype"], info["deskripsi"], info.get("statistik")
    p98 = max((x[2] for x in stat), default=0) if stat else None
    p50 = sorted(x[1] for x in stat)[len(stat) // 2] if stat else None
    nama = nama_berkas.upper()
    out = {"templat": None, "band_tebakan": None, "skala_tebakan": None, "offset_tebakan": None,
           "yakin": "rendah", "alasan": ""}
    # skala dari rentang nilai piksel: 0-1 (sudah reflektan), 0-255 (8-bit), ribuan (x10000), puluhan ribu (Landsat C2)
    if dt.startswith("float") and p98 is not None and p98 <= 1.6:
        skala, offset, ket_skala = 1.0, 0.0, "nilai piksel sudah berupa reflektan (0 sampai 1)"
    elif dt == "uint8":
        skala, offset, ket_skala = 1 / 255, 0.0, "nilai piksel 0 sampai 255"
    else:
        skala = offset = ket_skala = None
    landsat_nilai = p50 is not None and p50 > 7000 and dt in ("uint16", "int32", "float32")

    # 1. nama band di metadata
    band, sensor = _band_dari_deskripsi(d)
    if band:
        cocok = next((k for k, t in TEMPLAT.items() if t["band"] == band and (sensor is None or t["kelompok"] == sensor)), None)
        if sensor is None and cocok is None:
            sensor = "sentinel" if n >= 6 else None
        if cocok is None and sensor:
            cocok = next(k for k, t in TEMPLAT.items() if t["kelompok"] == sensor)
        if cocok and skala is None and abs(TEMPLAT[cocok]["skala"] - 1 / 255) < 1e-9:
            # nama band umum (red/green/blue/nir) tetapi bukan 8-bit -> templat 8-bit tidak cocok; skala dari nilai piksel
            cocok = None
            if p98 is not None and p98 <= 12000:
                skala, offset = 1e-4, 0.0
        out |= {"templat": cocok, "band_tebakan": band, "yakin": "tinggi",
                "alasan": "Nama band ditemukan di dalam berkas (" + ", ".join(x for x in d if x)[:120] + ")."}
        if skala is not None:
            out |= {"skala_tebakan": skala, "offset_tebakan": offset}
        elif cocok and TEMPLAT[cocok]["kelompok"].startswith("landsat") and not landsat_nilai and p98 is not None and p98 < 12000:
            out |= {"skala_tebakan": 1e-4, "offset_tebakan": 0.0}   # Landsat yang sudah dibagi ulang (x10000)
        return out

    # 2. jumlah band + tipe data + rentang nilai + nama berkas
    tebak = None
    if n == 3:
        tebak = "rgb8"
    elif n == 4:
        tebak = "rgbn8" if dt == "uint8" else "s2_10m" if ("S2" in nama or "SENTINEL" in nama) else "planet"
    elif n == 6:
        tebak = "landsat457" if landsat_nilai and any(k in nama for k in ("LT05", "LE07", "LT04", "L5", "L7")) \
            else "landsat" if landsat_nilai or "LC0" in nama or "LANDSAT" in nama else "s2_gee"
    elif n == 7 and (landsat_nilai or "LC0" in nama or "LANDSAT" in nama):
        tebak = "landsat7b"
    elif n == 8:
        tebak = "planet8"
    elif n in (12, 13):
        tebak = "s2_semua"
        if n == 13:                                             # L1C: B1..B12 termasuk B10 (tanpa B8A di sebagian ekspor)
            out["band_tebakan"] = [L, "blue", "green", "red", L, L, L, "nir", L, L, L, "swir1", "swir2"]
    if tebak is None:
        out["alasan"] = (f"Jenis citra tidak dapat ditebak dari {n} band ({dt}). Pilih jenis citra, "
                         "atau atur urutan band pada pengaturan lanjutan.")
        if skala is not None:
            out |= {"skala_tebakan": skala, "offset_tebakan": offset}
        return out
    t = TEMPLAT[tebak]
    sesuai_tipe = (dt == "uint8") == (t["skala"] == 1 / 255) or skala == 1.0
    out |= {"templat": tebak, "yakin": "sedang" if sesuai_tipe else "rendah",
            "alasan": f"Ditebak dari jumlah band ({n}) dan tipe data ({dt})" + (f"; {ket_skala}" if ket_skala else "")
            + ". Periksa pratinjau warna di bawah untuk memastikan."}
    if skala is not None and abs(skala - t["skala"]) > 1e-9:
        out |= {"skala_tebakan": skala, "offset_tebakan": offset}
    return out


def pratinjau_png(path, rgb, maks_px=520):
    """Gambar pratinjau PNG dari tiga band (nomor band berkas, mulai 1), direntangkan per band (persentil 2-98)."""
    import io
    import numpy as np
    import rasterio
    from PIL import Image
    with rasterio.open(path) as s:
        if any(not 1 <= b <= s.count for b in rgb):
            raise ValueError(f"Nomor band harus 1 sampai {s.count}.")
        f = max(1, max(s.width, s.height) / maks_px)
        oh, ow = max(1, int(s.height / f)), max(1, int(s.width / f))
        a = s.read(list(rgb), out_shape=(3, oh, ow), masked=True).astype("float32")
        ada = ~np.ma.getmaskarray(a).any(0)
    v = np.zeros((oh, ow, 4), np.uint8)
    for i in range(3):
        x = np.ma.filled(a[i], np.nan)
        isi = x[ada & np.isfinite(x)]
        lo, hi = (np.percentile(isi, [2, 98]) if isi.size else (0, 1))
        v[..., i] = np.clip((np.nan_to_num(x) - lo) / max(hi - lo, 1e-6) * 255, 0, 255).astype(np.uint8)
    v[..., 3] = np.where(ada, 255, 0)
    buf = io.BytesIO()
    Image.fromarray(v, "RGBA").save(buf, "PNG")
    return buf.getvalue()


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
    if sumber_data == "luring":
        if not citra:
            raise ValueError("Mode luring (tanpa internet) hanya bisa memakai citra unggahan.")
        catatan.append("data pendukung dari folder data lokal server (mode luring, tanpa internet): Copernicus DEM, "
                       "juri sampel Esri/IO LULC + ESA WorldCover; uji akurasi dengan poligon uji.")
    elif sumber_data == "terbuka":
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
