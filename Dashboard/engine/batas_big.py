"""
=====================================================================================
BATAS_BIG.PY — BATAS WILAYAH KAJIAN DARI LAYANAN BATAS ADMINISTRASI BIG (KHUSUS INDONESIA)
=====================================================================================
Langkah 2 dashboard dapat memakai batas administrasi resmi Badan Informasi Geospasial tanpa
mengunggah berkas: pengguna memilih Provinsi -> Kabupaten/Kota -> (Kecamatan) -> (Desa/Kelurahan).

Sumber: layanan ArcGIS REST BIG `BATASWILAYAH/BATAS_DESAKEL_AR` (satu layer desa/kelurahan yang
juga memuat nama kecamatan, kabupaten/kota, dan provinsi: WADMKD, WADMKC, WADMKK, WADMPR). Kecamatan,
kabupaten/kota, dan provinsi dibentuk dengan menggabungkan (dissolve) desa, sehingga semua tingkat
konsisten satu sama lain.

Cara kerja:
  - daftar(tingkat, induk)  -> nama wilayah (tanpa geometri; returnDistinctValues, cadangan outStatistics)
  - desa_kabkota(prov, kab) -> poligon desa satu kabupaten/kota (diambil per 100 objek, disimpan di cache)
  - susun(pilihan)          -> (batas per satuan wilayah, batas desa terpilih)
Cache di %LOCALAPPDATA%\\BPN_Dashboard\\batas_big (daftar 30 hari, geometri 90 hari), sehingga
pemakaian kedua tidak bergantung pada layanan BIG. Bila layanan tidak merespons, pesan galat
menyarankan unggah berkas batas atau menggambar di peta.

Catatan: status batas desa banyak yang masih "Batas Indikatif"; jumlahnya dilaporkan ke pengguna.

Mode luring (server tanpa internet): bila ada salinan lokal `batas_desa_big.gpkg` (kolom WADMPR, WADMKK,
WADMKC, WADMKD, Status; dibuat tools/siapkan_data_luring.py) di folder BHUMI_DATA_LURING, atau berkas yang
ditunjuk BHUMI_BIG_LURING, daftar & geometri dibaca dari berkas itu dan layanan BIG tidak dihubungi.
=====================================================================================
"""
import hashlib, json, os, re, tempfile, time, urllib.error, urllib.parse, urllib.request
import concurrent.futures as cf
from pathlib import Path

LAYANAN = "https://geoservices.big.go.id/rbi/rest/services/BATASWILAYAH/BATAS_DESAKEL_AR/MapServer/0/query"
SUMBER = "Badan Informasi Geospasial, layanan BATASWILAYAH/BATAS_DESAKEL_AR (geoservices.big.go.id)"
SUMBER_LOKAL = "Badan Informasi Geospasial, BATAS_DESAKEL_AR (salinan lokal server)"
KOLOM = {"provinsi": "WADMPR", "kabkota": "WADMKK", "kecamatan": "WADMKC", "desa": "WADMKD"}
URUTAN = ["provinsi", "kabkota", "kecamatan", "desa"]
CACHE = Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "BPN_Dashboard" / "batas_big"
UMUR_DAFTAR = 30 * 86400
UMUR_GEOMETRI = 90 * 86400
WAKTU_TUNGGU = 90                 # detik per permintaan geometri (layanan BIG kadang lambat)
WAKTU_DAFTAR = 25                 # detik per permintaan daftar nama (dropdown harus cepat gagal bila layanan mati)
_MATI = {"sampai": 0.0, "galat": ""}   # layanan baru saja gagal -> permintaan daftar berikutnya langsung ditolak
POTONG = 100                      # objek per permintaan geometri
GAGAL = ("Layanan batas administrasi BIG (geoservices.big.go.id) tidak merespons. Coba lagi beberapa saat, "
         "atau gunakan opsi unggah berkas batas atau gambar di peta.")


# -----------------------------------------------------------------------------
# Permintaan ke layanan
# -----------------------------------------------------------------------------
def _minta(param, coba=3, tunggu=WAKTU_TUNGGU):
    data = urllib.parse.urlencode(param).encode()          # POST: klausa where/objectIds bisa panjang
    galat = None
    for i in range(coba):
        try:
            req = urllib.request.Request(LAYANAN, data=data, headers={"User-Agent": "BhumiLens"})
            with urllib.request.urlopen(req, timeout=tunggu) as r:
                j = json.loads(r.read().decode("utf-8"))
            if isinstance(j, dict) and "error" in j:
                raise RuntimeError(j["error"].get("message") or str(j["error"]))
            return j
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as e:
            galat = e
            if i + 1 < coba:
                time.sleep(2 * (i + 1))
    _MATI.update(sampai=time.time() + 30, galat=str(galat))
    raise ConnectionError(f"{GAGAL} (Rincian: {galat})")


def _minta_daftar(param):
    if time.time() < _MATI["sampai"]:                      # baru saja gagal: jangan membuat pengguna menunggu lagi
        raise ConnectionError(f"{GAGAL} (Rincian: {_MATI['galat']})")
    return _minta(param, coba=1, tunggu=WAKTU_DAFTAR)


def _sql(v):
    return "'" + str(v).replace("'", "''") + "'"


def _where(induk):
    """induk: {tingkat: nama atau [nama..]} -> klausa SQL. Hanya kolom yang dikenal yang dipakai."""
    bag = []
    for t in URUTAN:
        v = (induk or {}).get(t)
        if v in (None, "", []):
            continue
        v = v if isinstance(v, list) else [v]
        bag.append(f"{KOLOM[t]} IN ({','.join(_sql(x) for x in v)})")
    return " AND ".join(bag) or "1=1"


def berkas_lokal():
    """Salinan lokal batas desa BIG (mode luring) atau None."""
    f = os.environ.get("BHUMI_BIG_LURING")
    f = Path(f) if f else Path(os.environ.get("BHUMI_DATA_LURING") or "/data/luring") / "batas_desa_big.gpkg"
    return f if f.is_file() else None


def sumber():
    return SUMBER_LOKAL if berkas_lokal() else SUMBER


def _baris_lokal(f, tingkat, induk):
    import pyogrio
    kol = [KOLOM[t] for t in URUTAN]
    d = pyogrio.read_dataframe(f, columns=kol, read_geometry=False, where=_where(induk))
    return d.to_dict("records")


def _cache(nama, umur):
    f = CACHE / nama
    return f if f.exists() and time.time() - f.stat().st_mtime < umur else None


def _kunci(*isi):
    return hashlib.sha1(json.dumps(isi, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def _slug(s):
    return re.sub(r"[^0-9A-Za-z]+", "_", str(s)).strip("_")[:60] or "x"


# -----------------------------------------------------------------------------
# Daftar nama wilayah (dropdown)
# -----------------------------------------------------------------------------
def daftar(tingkat, induk=None):
    """Nama unik pada `tingkat` di dalam `induk`. Kecamatan & desa dikembalikan bersama induknya
    (nama kecamatan/desa bisa sama di kabupaten/kecamatan lain)."""
    if tingkat not in KOLOM:
        raise ValueError("Tingkat wilayah tidak dikenal.")
    syarat = {"kabkota": ["provinsi"], "kecamatan": ["provinsi", "kabkota"],
              "desa": ["provinsi", "kabkota", "kecamatan"]}.get(tingkat, [])
    for s in syarat:
        if not (induk or {}).get(s):
            raise ValueError(f"Pilih {s.replace('kabkota', 'kabupaten/kota')} terlebih dahulu.")
    induk = {k: (induk or {}).get(k) for k in syarat}
    lokal = berkas_lokal()
    f = CACHE / "daftar" / f"{tingkat}_{_kunci(induk)}.json"
    if lokal is None and _cache(f"daftar/{f.name}", UMUR_DAFTAR):
        return json.loads(f.read_text(encoding="utf-8"))
    # kolom yang ikut diambil: tingkat ini + induk langsung (agar nama ganda bisa dibedakan)
    ikut = [KOLOM[t] for t in URUTAN[:URUTAN.index(tingkat) + 1] if t in ("kabkota", "kecamatan") or t == tingkat]
    where = _where(induk)
    baris = _baris_lokal(lokal, tingkat, induk) if lokal else _daftar_layanan(where, ikut)
    out = []
    for b in baris:
        b = {k.upper(): v for k, v in b.items()}
        nama = (b.get(KOLOM[tingkat]) or "").strip()
        if not nama:
            continue
        r = {"nama": nama}
        if tingkat in ("kecamatan", "desa"):
            r["kabkota"] = (b.get("WADMKK") or "").strip()
        if tingkat == "desa":
            r["kecamatan"] = (b.get("WADMKC") or "").strip()
        out.append(r)
    out = sorted({json.dumps(r, sort_keys=True): r for r in out}.values(),
                 key=lambda r: (r.get("kabkota", ""), r.get("kecamatan", ""), r["nama"]))
    if not out:
        raise ValueError("Layanan BIG tidak mengembalikan wilayah untuk pilihan ini.")
    if lokal is None:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return out


def _daftar_layanan(where, ikut):
    baris = None
    try:
        j = _minta_daftar({"where": where, "outFields": ",".join(ikut), "returnDistinctValues": "true",
                    "returnGeometry": "false", "orderByFields": ",".join(ikut), "f": "json"})
        baris = [ft["attributes"] for ft in j.get("features", [])]
        if j.get("exceededTransferLimit"):
            baris = None                                   # terpotong: ulangi dengan statistik
    except RuntimeError:
        baris = None                                       # layanan tidak mendukung returnDistinctValues
    if baris is None:
        j = _minta_daftar({"where": where, "groupByFieldsForStatistics": ",".join(ikut), "returnGeometry": "false",
                    "outStatistics": json.dumps([{"statisticType": "count", "onStatisticField": ikut[-1],
                                                  "outStatisticFieldName": "n"}]), "f": "json"})
        baris = [ft["attributes"] for ft in j.get("features", [])]
    return baris


# -----------------------------------------------------------------------------
# Geometri desa per kabupaten/kota
# -----------------------------------------------------------------------------
def desa_kabkota(provinsi, kabkota):
    """GeoDataFrame (EPSG:4326) seluruh desa/kelurahan satu kabupaten/kota, dari cache bila ada."""
    import geopandas as gpd
    lokal = berkas_lokal()
    if lokal is not None:                                  # mode luring: salinan lokal, tanpa cache
        g = gpd.read_file(lokal, where=_where({"provinsi": provinsi, "kabkota": kabkota}))
        if g.empty:
            raise ValueError(f"Desa/kelurahan untuk {kabkota} ({provinsi}) tidak ada di salinan lokal batas BIG.")
        return _rapikan(g.to_crs(4326))
    f = CACHE / "geometri" / f"{_slug(provinsi)}__{_slug(kabkota)}_{_kunci(provinsi, kabkota)}.gpkg"
    if _cache(f"geometri/{f.name}", UMUR_GEOMETRI):
        return gpd.read_file(f)
    where = _where({"provinsi": provinsi, "kabkota": kabkota})
    ids = _minta({"where": where, "returnIdsOnly": "true", "f": "json"}, coba=2, tunggu=WAKTU_DAFTAR * 2).get("objectIds") or []
    if not ids:
        raise ValueError(f"Desa/kelurahan untuk {kabkota} ({provinsi}) tidak ditemukan di layanan BIG.")
    ids = sorted(ids)

    def ambil(potong):
        j = _minta({"objectIds": ",".join(map(str, potong)), "outFields": "*", "returnGeometry": "true",
                    "outSR": "4326", "f": "geojson"})
        return j.get("features", [])

    fitur = []
    with cf.ThreadPoolExecutor(4) as ex:
        for bag in ex.map(ambil, [ids[i:i + POTONG] for i in range(0, len(ids), POTONG)]):
            fitur += bag
    g = gpd.GeoDataFrame.from_features(fitur, crs=4326)
    if len(g) < len(ids):
        raise ConnectionError(f"{GAGAL} (Hanya {len(g)} dari {len(ids)} desa terunduh.)")
    g = _rapikan(g)
    f.parent.mkdir(parents=True, exist_ok=True)
    g.to_file(f, driver="GPKG")
    return g


def _rapikan(g):
    """Kolom baku WADMPR/WADMKK/WADMKC/WADMKD/Status + geometri valid."""
    besar = {k.upper(): k for k in g.columns}
    simpan = {"WADMPR": "WADMPR", "WADMKK": "WADMKK", "WADMKC": "WADMKC", "WADMKD": "WADMKD", "STATUS": "Status"}
    g = g[[besar[k] for k in simpan if k in besar] + ["geometry"]].rename(
        columns={besar[k]: v for k, v in simpan.items() if k in besar})
    for k in ("WADMPR", "WADMKK", "WADMKC", "WADMKD", "Status"):
        if k not in g.columns:
            g[k] = ""
        g[k] = g[k].fillna("").astype(str).str.strip()
    g = g[g.geometry.notna() & ~g.geometry.is_empty].copy()
    g["geometry"] = g.geometry.make_valid()
    return g


# -----------------------------------------------------------------------------
# Susun batas wilayah kajian dari pilihan pengguna
# -----------------------------------------------------------------------------
def susun(pilihan):
    """pilihan: {provinsi: str, kabkota: [..] (kosong = seluruh provinsi),
                 kecamatan: [{kabkota, nama}..] (opsional), desa: [{kabkota, kecamatan, nama}..] (opsional),
                 satuan: "provinsi"|"kabkota"|"kecamatan"|"desa"}
    -> (wilayah GeoDataFrame [wilayah, provinsi, kabkota?, kecamatan?, desa?], desa GeoDataFrame), EPSG:4326."""
    import geopandas as gpd
    import pandas as pd
    prov = (pilihan.get("provinsi") or "").strip()
    if not prov:
        raise ValueError("Pilih provinsi terlebih dahulu.")
    kab_ada = {r["nama"] for r in daftar("kabkota", {"provinsi": prov})}
    kab = [k for k in (pilihan.get("kabkota") or []) if k] or sorted(kab_ada)
    asing = sorted(set(kab) - kab_ada)
    if asing:
        raise ValueError(f"Kabupaten/kota tidak dikenal di {prov}: {', '.join(asing)}.")
    with cf.ThreadPoolExecutor(3) as ex:
        g = pd.concat(list(ex.map(lambda k: desa_kabkota(prov, k), kab)), ignore_index=True)
    g = gpd.GeoDataFrame(g, geometry="geometry", crs=4326)
    kec = pilihan.get("kecamatan") or []
    if kec:
        kunci = {(x["kabkota"], x["nama"]) for x in kec}
        g = g[[(a, b) in kunci for a, b in zip(g.WADMKK, g.WADMKC)]]
    desa = pilihan.get("desa") or []
    if desa:
        kunci = {(x["kabkota"], x["kecamatan"], x["nama"]) for x in desa}
        g = g[[(a, b, c) in kunci for a, b, c in zip(g.WADMKK, g.WADMKC, g.WADMKD)]]
    if g.empty:
        raise ValueError("Tidak ada desa/kelurahan yang cocok dengan pilihan ini.")
    g = g.reset_index(drop=True)

    satuan = pilihan.get("satuan") or "kabkota"
    if satuan not in KOLOM:
        raise ValueError("Satuan wilayah tidak dikenal.")
    banyak_kab = g.WADMKK.nunique() > 1
    if satuan == "provinsi":
        g["wilayah"] = g.WADMPR
    elif satuan == "kabkota":
        g["wilayah"] = g.WADMKK
    elif satuan == "kecamatan":
        g["wilayah"] = g.WADMKC + (", " + g.WADMKK if banyak_kab else "")
    else:
        g["wilayah"] = g.WADMKD + " (" + g.WADMKC + ")" + (", " + g.WADMKK if banyak_kab else "")
    atribut = {"provinsi": "WADMPR", "kabkota": "WADMKK", "kecamatan": "WADMKC", "desa": "WADMKD"}
    ikut = [t for t in URUTAN[:URUTAN.index(satuan) + 1]]
    w = g.dissolve("wilayah", aggfunc="first", as_index=False)
    w = w[["wilayah"] + [atribut[t] for t in ikut] + ["geometry"]].rename(columns={atribut[t]: t for t in ikut})
    w["sumber"] = sumber()
    d = g[["WADMPR", "WADMKK", "WADMKC", "WADMKD", "Status", "geometry"]].copy()
    d["sumber"] = sumber()
    return w, d


def ringkas_status(desa):
    """Jumlah desa per status batas (mis. Batas Indikatif / Batas Definitif)."""
    s = desa["Status"].replace("", "tidak tercatat").value_counts()
    return {str(k): int(v) for k, v in s.items()}
