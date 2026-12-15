"""
=====================================================================================
BACA_CITRA.PY — MENGENALI DAN MENYERAGAMKAN CITRA DARI BERBAGAI SUMBER
=====================================================================================
Dipakai bhumilens_lokal.py (tanpa internet). Masukan yang dikenali:
  - berkas raster tunggal apa pun yang dapat dibaca GDAL: GeoTIFF, JP2, IMG (Erdas), ENVI, NITF, JPG/PNG
    dengan world file (.jgw/.pgw); jenis citra ditebak oleh unggah.tebak_jenis lalu dikonfirmasi pengguna
  - hasil unduhan mentah Landsat Collection 2 (TAR, folder, atau salah satu berkas band *_SR_B4.TIF):
    Level-2 (reflektan permukaan, SR_B*) atau Level-1 (B*, dikonversi ke reflektan TOA dari berkas MTL)
  - hasil unduhan mentah Sentinel-2 (ZIP .SAFE, folder .SAFE, atau salah satu berkas band .jp2), L1C/L2A,
    termasuk offset radiometrik baseline 04.00 (BOA_ADD_OFFSET / RADIO_ADD_OFFSET)
  - ZIP berisi satu GeoTIFF
Hasil kenali() = "sumber": lapisan (uri GDAL + nomor band) beserta nama band, skala, dan offset PER BAND.
standarkan() menulis satu atau beberapa sumber (mozaik beberapa scene/ubin) menjadi GeoTIFF uint16
reflektan x 10000 dengan band baku (blue, green, red, nir, swir1, swir2: yang tersedia), sehingga citra
berbeda sensor antar tahun dapat diolah bersama oleh unggah.siapkan_citra (band sama, skala 1e-4).
=====================================================================================
"""
import re
import tarfile
import zipfile
from pathlib import Path

L = "lain"
KANON = ["blue", "green", "red", "nir", "swir1", "swir2"]
NAMA_BAND_ID = {"blue": "biru", "green": "hijau", "red": "merah", "nir": "inframerah dekat (NIR)",
                "swir1": "inframerah gelombang pendek 1 (SWIR1)", "swir2": "inframerah gelombang pendek 2 (SWIR2)", L: "lainnya"}
RASTER_TUNGGAL = (".tif", ".tiff", ".jp2", ".img", ".vrt", ".dat", ".bsq", ".bil", ".ntf", ".nitf", ".jpg", ".jpeg",
                  ".png", ".nc", ".hdf", ".h5")
TIDAK_DIDUKUNG = {".ecw": "ECW", ".sid": "MrSID"}

# Landsat: nomor band -> nama band baku, per generasi sensor
_LANDSAT89 = {2: "blue", 3: "green", 4: "red", 5: "nir", 6: "swir1", 7: "swir2"}
_LANDSAT457 = {1: "blue", 2: "green", 3: "red", 4: "nir", 5: "swir1", 7: "swir2"}
_POLA_LANDSAT = re.compile(r"(L[COTEM]0[4-9])_[^/\\]*?(_SR)?_B(\d{1,2})\.TIF$", re.I)
_POLA_MTL = re.compile(r"(L[COTEM]0[4-9])_[^/\\]*_MTL\.txt$", re.I)
# Sentinel-2: B02..B12 (+B8A), L2A memakai akhiran resolusi _10m/_20m/_60m
_SENTINEL = {"B02": "blue", "B03": "green", "B04": "red", "B08": "nir", "B11": "swir1", "B12": "swir2"}
_POLA_S2 = re.compile(r"IMG_DATA[/\\](?:R(\d\d)m[/\\])?[^/\\]*_(B\d[\dA])(?:_(\d\d)m)?\.jp2$", re.I)


class CitraTidakDikenal(ValueError):
    """Pesan untuk pengguna awam (dicetak apa adanya)."""


# =============================================================================
# BAGIAN 1: Daftar isi folder / arsip -> uri GDAL
# =============================================================================
def _daftar(path):
    """path folder/zip/tar -> list (nama relatif, uri GDAL)."""
    p = Path(path)
    if p.is_dir():
        return [(f.relative_to(p).as_posix(), str(f)) for f in p.rglob("*") if f.is_file()]
    s = p.name.lower()
    posix = p.resolve().as_posix()
    if s.endswith(".zip"):
        with zipfile.ZipFile(p) as z:
            return [(n, f"/vsizip/{posix}/{n}") for n in z.namelist() if not n.endswith("/")]
    if s.endswith((".tar", ".tar.gz", ".tgz")):
        with tarfile.open(p) as t:
            return [(m.name, f"/vsitar/{posix}/{m.name}") for m in t.getmembers() if m.isfile()]
    return []


def _teks_arsip(path, nama):
    """Isi berkas teks di dalam folder/zip/tar tanpa modul GDAL Python."""
    p = Path(path)
    if p.is_dir():
        return (p / nama).read_text(encoding="utf-8", errors="replace")
    if p.name.lower().endswith(".zip"):
        with zipfile.ZipFile(p) as z:
            return z.read(nama).decode("utf-8", "replace")
    with tarfile.open(p) as t:
        return t.extractfile(nama).read().decode("utf-8", "replace")


# =============================================================================
# BAGIAN 2: Mengenali paket unduhan Landsat dan Sentinel-2
# =============================================================================
def _landsat(isi, akar):
    """isi: [(nama, uri)] -> sumber Landsat atau None."""
    band = {}
    for n, u in isi:
        m = _POLA_LANDSAT.search(n)
        if m:
            band.setdefault((m.group(1).upper(), bool(m.group(2))), {})[int(m.group(3))] = u
    if not band:
        return None
    # utamakan Level-2 (SR) bila keduanya ada
    (gen, sr), berkas = sorted(band.items(), key=lambda kv: (not kv[0][1], kv[0][0]))[0]
    peta = _LANDSAT89 if gen in ("LC08", "LC09", "LO08", "LO09") else _LANDSAT457
    pilih = {no: nama for no, nama in peta.items() if no in berkas}
    if len(pilih) < 3:
        return None
    lapisan = [(berkas[no], 1) for no in pilih]
    nama_band = list(pilih.values())
    catatan = []
    if sr:
        skala, offset = [2.75e-5] * len(pilih), [-0.2] * len(pilih)
        jenis = f"Landsat {gen[-1]} Collection 2 Level-2 (reflektan permukaan)"
    else:
        mtl = next((n for n, _ in isi if _POLA_MTL.search(n)), None)
        if not mtl:
            raise CitraTidakDikenal(
                "Ini citra Landsat Level-1 (nilai mentah). Untuk mengubahnya menjadi reflektan diperlukan berkas "
                "*_MTL.txt dari paket unduhan yang sama. Sertakan berkas MTL, atau unduh produk Level-2 "
                "(nama berkas berakhiran _SR_B1.TIF dan seterusnya) yang lebih disarankan.")
        teks = _teks_arsip(akar, mtl)
        skala, offset = [], []
        for no in pilih:
            mm = re.search(rf"REFLECTANCE_MULT_BAND_{no}\s*=\s*([-\d.Ee+]+)", teks)
            aa = re.search(rf"REFLECTANCE_ADD_BAND_{no}\s*=\s*([-\d.Ee+]+)", teks)
            if not (mm and aa):
                raise CitraTidakDikenal(f"Berkas MTL tidak memuat koefisien reflektan untuk band {no}.")
            skala.append(float(mm.group(1)))
            offset.append(float(aa.group(1)))
        jenis = f"Landsat {gen[-1]} Collection 2 Level-1 (diubah ke reflektan puncak atmosfer)"
        catatan.append("Citra Level-1 belum dikoreksi atmosfer; produk Level-2 (SR) memberi hasil lebih konsisten antar tahun.")
    return {"jenis": jenis, "kelompok": "landsat89" if peta is _LANDSAT89 else "landsat57", "lapisan": lapisan,
            "band": nama_band, "skala": skala, "offset": offset, "nodata": 0, "crs_paksa": None, "catatan": catatan,
            "perlu_konfirmasi": False}


def _sentinel(isi, akar):
    """isi: [(nama, uri)] -> list sumber Sentinel-2 (satu per granule) atau None."""
    granule = {}
    for n, u in isi:
        m = _POLA_S2.search(n)
        if not m:
            continue
        kode = m.group(2).upper()
        if kode not in _SENTINEL:
            continue
        res = int(m.group(1) or m.group(3) or 10)
        g = re.search(r"GRANULE[/\\]([^/\\]+)", n)
        kunci = g.group(1) if g else "-"
        lama = granule.setdefault(kunci, {}).get(kode)
        if lama is None or res < lama[0]:
            granule[kunci][kode] = (res, u)
    granule = {k: v for k, v in granule.items() if len(v) >= 3}
    if not granule:
        return None
    mtd = next((n for n, _ in isi if re.search(r"MTD_MSIL(1C|2A)\.xml$", n, re.I)), None)
    tingkat = "L2A" if mtd and "2A" in mtd.upper() else "L1C" if mtd else "Level tidak diketahui"
    add = {}
    if mtd:
        teks = _teks_arsip(akar, mtd)
        for bid, v in re.findall(r'(?:BOA|RADIO)_ADD_OFFSET band_id="(\d+)"[^>]*>\s*(-?\d+)', teks):
            add[int(bid)] = float(v)
        q = re.search(r"(?:BOA_)?QUANTIFICATION_VALUE[^>]*>\s*([\d.]+)", teks)
        kuant = float(q.group(1)) if q else 10000.0
    else:
        kuant = 10000.0
    # band_id di metadata: 0=B01, 1=B02, ..., 7=B08, 8=B8A, 9=B09, 10=B10, 11=B11, 12=B12
    bid = {"B02": 1, "B03": 2, "B04": 3, "B08": 7, "B11": 11, "B12": 12}
    out = []
    for g, b in sorted(granule.items()):
        kode = [k for k in _SENTINEL if k in b]
        out.append({"jenis": f"Sentinel-2 {tingkat}", "kelompok": "sentinel",
                    "lapisan": [(b[k][1], 1) for k in kode], "band": [_SENTINEL[k] for k in kode],
                    "skala": [1 / kuant] * len(kode), "offset": [add.get(bid[k], 0.0) / kuant for k in kode],
                    "nodata": 0, "crs_paksa": None, "perlu_konfirmasi": False,
                    "catatan": ([] if mtd else ["Berkas metadata MTD tidak ditemukan; offset radiometrik dianggap 0."])
                    + (["Citra L1C belum dikoreksi atmosfer; produk L2A lebih disarankan."] if tingkat == "L1C" else [])})
    return out


# =============================================================================
# BAGIAN 3: Berkas raster tunggal
# =============================================================================
def _raster_tunggal(uri, nama):
    import rasterio
    import unggah
    from rasterio.errors import RasterioIOError
    try:
        s = rasterio.open(uri)
    except RasterioIOError:
        raise CitraTidakDikenal(
            f"Berkas {nama} tidak dapat dibaca sebagai citra. Buka berkas di QGIS, lalu simpan ulang sebagai GeoTIFF "
            "(klik kanan lapisan > Export > Save As..., format GeoTIFF).") from None
    with s:
        crs_paksa = None
        if not s.crs:
            if s.transform.is_identity:
                raise CitraTidakDikenal(
                    "Berkas ini adalah gambar biasa tanpa koordinat, sehingga letaknya di peta tidak diketahui. Untuk foto "
                    "drone, ekspor hasil olahan (orthomosaic) sebagai GeoTIFF dari perangkat lunak pengolahnya; untuk "
                    "gambar hasil pindai, beri koordinat di QGIS (menu Layer > Georeferencer) lalu simpan sebagai GeoTIFF.")
            crs_paksa = "PERLU"
        if s.count < 3:
            raise CitraTidakDikenal(
                f"Citra ini hanya memiliki {s.count} band. Klasifikasi memerlukan sekurang-kurangnya 3 band "
                "(misalnya merah, hijau, dan biru). Citra pankromatik atau hitam-putih tidak dapat dipakai.")
        d = [x or "" for x in s.descriptions]
        info = {"band": s.count, "dtype": s.dtypes[0], "deskripsi": d, "nodata": s.nodata,
                "res": abs(s.res[0]), "geografis": bool(s.crs and s.crs.is_geographic)}
        try:
            info["statistik"] = unggah._statistik_band(s)
        except Exception:                                           # noqa: BLE001
            info["statistik"] = None
    tebak = unggah.tebak_jenis(info, nama)
    t = unggah.TEMPLAT.get(tebak["templat"]) if tebak["templat"] else None
    band = tebak["band_tebakan"] or (t["band"] if t and len(t["band"]) == info["band"] else None)
    skala = tebak["skala_tebakan"] if tebak["skala_tebakan"] is not None else (t["skala"] if t else None)
    offset = tebak["offset_tebakan"] if tebak["offset_tebakan"] is not None else (t["offset"] if t else 0.0)
    n = info["band"]
    return {"jenis": t["nama"] if t else ("citra dengan nama band di metadata" if band else "belum dikenali"),
            "kelompok": t["kelompok"] if t else None, "lapisan": [(uri, i) for i in range(1, n + 1)],
            "band": band, "skala": None if skala is None else [skala] * n, "offset": [offset or 0.0] * n,
            "nodata": info["nodata"], "crs_paksa": crs_paksa, "perlu_konfirmasi": True, "catatan": [],
            "info": info, "alasan": tebak["alasan"], "templat": tebak["templat"]}


def skala_dari_nilai(info):
    """Skala nilai piksel -> reflektan bila tidak ada templat: dari tipe data dan nilai tertinggi (persentil 98)."""
    stat = info.get("statistik") or []
    p98 = max((x[2] for x in stat), default=0)
    dt = info["dtype"]
    if dt.startswith("float") and p98 <= 1.6:
        return 1.0, "nilai 0 sampai 1 (sudah berupa reflektan)"
    if dt == "uint8" or p98 <= 255:
        return 1 / 255, "nilai 0 sampai 255 (8-bit)"
    for maks, ket in ((1023, "10-bit"), (2047, "11-bit"), (4095, "12-bit")):
        if p98 <= maks:
            return 1 / maks, f"nilai 0 sampai {maks} ({ket})"
    if p98 <= 12000:
        return 1e-4, "nilai 0 sampai 10.000 (reflektan dikali 10.000)"
    return 1 / 65535, "nilai 0 sampai 65.535 (16-bit)"


# =============================================================================
# BAGIAN 4: Titik masuk
# =============================================================================
def kenali(path):
    """path (berkas/folder/arsip) -> list sumber (lebih dari satu bila paket berisi beberapa granule)."""
    p = Path(str(path).strip().strip('"'))
    if not p.exists():
        raise CitraTidakDikenal(f"Tidak ditemukan: {p}")
    akhiran = p.suffix.lower()
    if akhiran in TIDAK_DIDUKUNG:
        raise CitraTidakDikenal(
            f"Format {TIDAK_DIDUKUNG[akhiran]} tidak dapat dibaca program ini. Buka citra di QGIS lalu simpan ulang "
            "sebagai GeoTIFF (klik kanan lapisan > Export > Save As..., format GeoTIFF).")
    # berkas satu band Landsat/Sentinel -> baca seluruh paket di folder induknya
    if p.is_file() and (_POLA_LANDSAT.search(p.name) or p.suffix.lower() == ".jp2" and _POLA_S2.search(p.as_posix())):
        akar = p.parent
        if _POLA_S2.search(p.as_posix()):
            akar = next((a for a in p.parents if a.name.upper().endswith(".SAFE")), p.parents[3] if len(p.parents) > 3 else p.parent)
        p = akar
    if p.is_dir() or p.name.lower().endswith((".zip", ".tar", ".tar.gz", ".tgz")):
        isi = _daftar(p)
        ls = _landsat(isi, p)
        if ls:
            return [ls]
        s2 = _sentinel(isi, p)
        if s2:
            return s2
        tif = [(n, u) for n, u in isi if n.lower().endswith((".tif", ".tiff", ".img", ".jp2"))]
        if len(tif) == 1:
            return [_raster_tunggal(tif[0][1], tif[0][0])]
        if not tif:
            raise CitraTidakDikenal("Di dalam folder/arsip ini tidak ditemukan berkas citra (GeoTIFF, JP2, atau IMG).")
        raise CitraTidakDikenal(
            f"Di dalam folder/arsip ini ada {len(tif)} berkas citra yang bukan paket Landsat atau Sentinel-2. Masukkan "
            "path berkas citranya satu per satu (bila wilayah terbagi beberapa berkas, program akan menanyakan berkas "
            "berikutnya).")
    if akhiran not in RASTER_TUNGGAL:
        raise CitraTidakDikenal(f"Jenis berkas {akhiran or '(tanpa akhiran)'} bukan citra yang dikenali.")
    return [_raster_tunggal(str(p), p.name)]


def resolusi_m(sumber):
    """Resolusi terbaik (meter) di antara lapisan sumber."""
    import rasterio
    r = []
    for uri, _ in sumber["lapisan"]:
        with rasterio.open(uri) as s:
            geo = (s.crs.is_geographic if s.crs else False)
            r.append(abs(s.res[0]) * (111320 if geo else 1))
    return min(r)


def standarkan(sumber_list, band_target, keluaran, res_m=None, kabar=None):
    """Satu atau beberapa sumber (mozaik) -> GeoTIFF uint16 reflektan x 10000, band = band_target, NoData 0.
    Grid: CRS sumber pertama (UTM bila sumber berkoordinat geografis), resolusi = max(resolusi terbaik, res_m)."""
    import numpy as np
    import rasterio
    from rasterio.crs import CRS
    from rasterio.enums import Resampling
    from rasterio.transform import from_origin
    from rasterio.vrt import WarpedVRT
    from rasterio.warp import transform_bounds
    from rasterio.windows import Window

    def buka(sb, uri):
        s = rasterio.open(uri)
        return s, (CRS.from_user_input(sb["crs_paksa"]) if sb.get("crs_paksa") else s.crs)

    # grid keluaran
    s0, crs0 = buka(sumber_list[0], sumber_list[0]["lapisan"][0][0])
    s0.close()
    if crs0.is_geographic:
        b = transform_bounds(crs0, "EPSG:4326", *s0.bounds)
        lon, lat = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        crs0 = CRS.from_epsg((32600 if lat >= 0 else 32700) + int((lon + 180) // 6) + 1)
    batas, res_asli = None, []
    for sb in sumber_list:
        for uri, _ in sb["lapisan"]:
            s, crs = buka(sb, uri)
            with s:
                bb = transform_bounds(crs, crs0, *s.bounds)
                res_asli.append(abs(s.res[0]) * (111320 if crs.is_geographic else 1))
            batas = bb if batas is None else (min(batas[0], bb[0]), min(batas[1], bb[1]), max(batas[2], bb[2]), max(batas[3], bb[3]))
    res = max(min(res_asli), float(res_m or 0))
    lebar, tinggi = int(np.ceil((batas[2] - batas[0]) / res)), int(np.ceil((batas[3] - batas[1]) / res))
    tr = from_origin(batas[0], batas[3], res, res)
    prof = dict(driver="GTiff", width=lebar, height=tinggi, count=len(band_target), dtype="uint16", nodata=0,
                crs=crs0, transform=tr, tiled=True, blockxsize=512, blockysize=512, compress="deflate",
                BIGTIFF="IF_SAFER")
    Path(keluaran).parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(keluaran, "w+", **prof) as o:
        o.descriptions = tuple(band_target)
        for bi, nama in enumerate(band_target, 1):
            if kabar:
                kabar(f"band {NAMA_BAND_ID.get(nama, nama)}")
            for sb in sumber_list:
                i = sb["band"].index(nama)
                uri, no = sb["lapisan"][i]
                sk, of = sb["skala"][i], sb["offset"][i]
                s, crs = buka(sb, uri)
                with s:
                    nd = sb.get("nodata")
                    nd = s.nodata if nd is None else nd
                    nd = 0 if nd is None else nd
                    rs = Resampling.average if res > 1.5 * abs(s.res[0]) * (111320 if crs.is_geographic else 1) else Resampling.bilinear
                    with WarpedVRT(s, src_crs=crs, crs=crs0, transform=tr, width=lebar, height=tinggi,
                                   resampling=rs, src_nodata=nd, nodata=nd) as v:
                        for r0 in range(0, tinggi, 1024):
                            w = Window(0, r0, lebar, min(1024, tinggi - r0))
                            a = v.read(no, window=w, masked=True).astype("float32")
                            refl = np.clip(np.round((a.filled(np.nan) * sk + of) * 10000), 1, 65535)
                            nilai = np.where(np.isfinite(refl), refl, 0).astype("uint16")
                            lama = o.read(bi, window=w)
                            o.write(np.where(lama == 0, nilai, lama), bi, window=w)   # mozaik: isi yang masih kosong
    with rasterio.open(keluaran, "r+") as o:
        o.build_overviews([2, 4, 8, 16], Resampling.average)
    return {"res_m": res, "lebar": lebar, "tinggi": tinggi}
