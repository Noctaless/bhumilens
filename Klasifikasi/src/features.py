"""
=====================================================================================
FEATURES.PY — MEMBACA CITRA & MENGHITUNG FITUR UNTUK RANDOM FOREST
=====================================================================================
Apa isinya?
    Random Forest tidak "melihat" sawah atau rumah; ia hanya melihat angka. File ini
    mengubah band citra menjadi kumpulan angka ciri (fitur) untuk setiap piksel:
      - Reflektan tiap band (blue, green, red, nir, swir1, swir2)
      - Indeks spektral: NDVI (kehijauan), MNDWI (air), NDBI (bangunan), BSI (tanah terbuka)
      - Tekstur & konteks: keragaman NDVI 5x5, rata-rata NDVI 9x9, keragaman kecerahan 5x5
    Bila satu tahun punya beberapa komposit musim, fitur dihitung per musim lalu
    digabung (nama fitur diberi awalan musim, mis. "kemarau_NDVI"), ditambah fitur
    antarmusim (rentang NDVI, indeks air maksimum) = jejak siklus tanam & genangan.
    Bila citra hanya RGB, indeks diganti versi kanal tampak (VARI, GLI, ExG).
    Opsional (otomatis bila file ada): elevasi + lereng (DEM).

Dipakai oleh: 00_cek_data.py, 01_ekstrak_sampel.py, 03_klasifikasi.py.
=====================================================================================
"""
import numpy as np
from scipy.ndimage import uniform_filter
from config import BAND, SKALA, OFFSET, NODATA_CITRA, CITRA, DEM, NODATA_DEM

HALO = 8          # baris tambahan di atas/bawah potongan agar fitur tekstur tidak rusak di tepi
EPS = 1e-6        # angka sangat kecil pencegah pembagian dengan nol


# =============================================================================
# BAGIAN 1: Fungsi bantu
# =============================================================================
def _nd(a, b):
    """Normalized difference (a - b) / (a + b), dibatasi ke -1..1."""
    return np.clip((a - b) / (a + b + EPS), -1, 1)


def _local_mean(x, size):
    return uniform_filter(x, size=size, mode="nearest")


def _local_std(x, size):
    m = _local_mean(x, size)
    return np.sqrt(np.maximum(_local_mean(x * x, size) - m * m, 0))


# =============================================================================
# BAGIAN 2: Fitur untuk satu komposit
# -----------------------------------------------------------------------------
# refl: array (jumlah band, tinggi, lebar) berisi reflektan 0..1.
# Hasil: list pasangan (nama fitur, array 2D). Urutan & nama selalu sama untuk
# konfigurasi band yang sama, sehingga model yang dilatih bisa dipakai di tahun lain.
# =============================================================================
def _fitur_komposit(refl):
    b = {n: refl[i] for i, n in enumerate(BAND)}
    out = [(n, b[n]) for n in BAND]                                  # reflektan asli
    visible = [b[n] for n in ("red", "green", "blue") if n in b]
    bright = np.mean(visible, axis=0)                                # kecerahan kanal tampak

    if "nir" in b and "red" in b:
        veg = _nd(b["nir"], b["red"])                                # NDVI: kehijauan
        out.append(("NDVI", veg))
        if "swir1" in b:
            out.append(("MNDWI", _nd(b["green"], b["swir1"])))       # air (Xu 2006)
            out.append(("NDBI", _nd(b["swir1"], b["nir"])))          # lahan terbangun
            out.append(("BSI", _nd(b["swir1"] + b["red"], b["nir"] + b["blue"])))   # tanah terbuka
        else:
            out.append(("NDWI", _nd(b["green"], b["nir"])))          # air (McFeeters 1996)
    else:
        # Citra hanya RGB: indeks kehijauan dari kanal tampak sebagai pengganti NDVI.
        r, g, bl = b["red"], b["green"], b["blue"]
        veg = np.clip((2 * g - r - bl) / (2 * g + r + bl + EPS), -1, 1)   # GLI
        out.append(("GLI", veg))
        out.append(("VARI", np.clip((g - r) / (g + r - bl + EPS), -1, 1)))
        out.append(("ExG", (2 * g - r - bl) / (r + g + bl + EPS)))
        out.append(("R_G", r / (g + EPS)))

    out.append(("std_veg_5", _local_std(veg, 5)))                    # tekstur: sawah berpetak vs hutan
    out.append(("mean_veg_9", _local_mean(veg, 9)))                  # konteks sekitar 90 m
    out.append(("std_bright_5", _local_std(bright, 5)))              # tekstur: permukiman kasar
    return out


# =============================================================================
# BAGIAN 2b: Fitur antarmusim (aktif bila satu tahun punya >= 2 komposit musim)
# -----------------------------------------------------------------------------
# Penanda sawah: siklus tanam membuat kehijauan naik-turun tajam antarmusim
# (genang -> hijau -> panen), dan pada fase genang indeks air melonjak. Vegetasi
# tertutup hampir selalu hijau; tegalan tidak pernah tergenang; air selalu basah.
#   rentang_<veg> = kehijauan tertinggi - terendah antarmusim
#   maks_<air>    = indeks air tertinggi antarmusim (jejak genangan)
# =============================================================================
def _fitur_antarmusim(per_musim):
    """per_musim: list (satu per musim) berisi list (nama, array) dari _fitur_komposit."""
    if len(per_musim) < 2:
        return []
    d = [dict(f) for f in per_musim]
    veg = "NDVI" if "NDVI" in d[0] else "GLI"
    air = next((n for n in ("MNDWI", "NDWI") if n in d[0]), None)
    v = np.stack([x[veg] for x in d])
    out = [(f"rentang_{veg}", v.max(0) - v.min(0))]
    if air:
        out.append((f"maks_{air}", np.stack([x[air] for x in d]).max(0)))
    return out


# =============================================================================
# BAGIAN 2c: Fitur tambahan dari file terpisah (DEM: elevasi & lereng)
# -----------------------------------------------------------------------------
# DEM sama untuk semua tahun, jadi daftar fitur tetap sama antartahun.
# =============================================================================
def ada_dem():
    return DEM.exists()


def _nama_tambahan():
    return ["elevasi", "lereng"] if ada_dem() else []


def _fitur_tambahan(ds_musim, row0, nrows, width):
    """Baca fitur DEM untuk baris row0..row0+nrows -> (list array, mask valid)."""
    import rasterio
    win = rasterio.windows.Window(0, row0, width, nrows)
    out, valid = [], np.ones((nrows, width), bool)
    if "_dem" in ds_musim:
        raw = ds_musim["_dem"].read([1, 2], window=win)
        valid &= ~np.any(raw == NODATA_DEM, axis=0)
        out += [raw[0].astype(np.float32), raw[1].astype(np.float32) / 10]               # meter, derajat
    return out, valid


def nama_fitur():
    """Daftar nama fitur sesuai konfigurasi (tanpa perlu membaca citra)."""
    dummy = np.full((len(BAND), 9, 9), 0.1, np.float32)
    musim = list(next(iter(CITRA.values())))
    per = [_fitur_komposit(dummy) for _ in musim]
    return ([f"{m}_{n}" for m, f in zip(musim, per) for n, _ in f]
            + [f"antarmusim_{n}" for n, _ in _fitur_antarmusim(per)] + _nama_tambahan())


# =============================================================================
# BAGIAN 3: Membaca citra per potongan baris (hemat memori)
# -----------------------------------------------------------------------------
# Citra dibaca per beberapa ratus baris + "halo" (baris ekstra di atas & bawah)
# supaya fitur tekstur di tepi potongan tetap benar. Fitur dihitung untuk setiap
# musim lalu ditumpuk. Hasil: F (jumlah fitur, nrows, lebar) dan valid (nrows, lebar).
# =============================================================================
def fitur_potongan(ds_musim, row0, nrows, halo=HALO):
    """ds_musim: dict musim -> dataset rasterio (sudah dibuka) untuk SATU tahun."""
    import rasterio
    musim = [m for m in ds_musim if not m.startswith("_")]     # "_dem" = file tambahan
    ref = ds_musim[musim[0]]
    r0 = max(row0 - halo, 0)
    r1 = min(row0 + nrows + halo, ref.height)
    win = rasterio.windows.Window(0, r0, ref.width, r1 - r0)
    off = row0 - r0                                                  # baris halo di atas (dibuang nanti)
    per, valid = [], np.ones((r1 - r0, ref.width), bool)
    for m in musim:                                                  # urutan musim mengikuti CITRA
        raw = ds_musim[m].read(window=win)
        v = ~np.all(raw == NODATA_CITRA, axis=0) & np.all(np.isfinite(raw), axis=0)
        valid &= v
        refl = np.where(v, raw.astype(np.float32) * SKALA + OFFSET, 0).astype(np.float32)
        per.append(_fitur_komposit(refl))
    feats = [a[off:off + nrows] for f in per for _, a in f] + [a[off:off + nrows] for _, a in _fitur_antarmusim(per)]
    valid = valid[off:off + nrows]
    tambah, v_tambah = _fitur_tambahan(ds_musim, row0, nrows, ref.width)
    F = np.stack(feats + tambah).astype(np.float32)
    return F, valid & v_tambah


def buka_tahun(tahun):
    """Buka semua komposit musim satu tahun (+ DEM bila ada) -> dict nama -> dataset rasterio."""
    import rasterio
    ds = {m: rasterio.open(p) for m, p in CITRA[tahun].items()}
    if ada_dem():
        ds["_dem"] = rasterio.open(DEM)
    return ds


def tutup(ds_musim):
    for d in ds_musim.values():
        d.close()
