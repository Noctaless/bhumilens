"""
=====================================================================================
PEMBANDING.PY — BACA PETA PEMBANDING KE GRID PETA KITA
=====================================================================================
Apa isinya?
    baca_peta_pembanding(th, ref): membaca peta hasil model pembanding (config.PETA_PEMBANDING),
    memotong/menyelaraskannya ke grid peta kita (WarpedVRT, nearest; tidak perlu
    membaca seluruh file bila extent pembanding lebih luas), lalu mengubah kode kelas
    lewat config.KELAS_PEMBANDING. Kode yang tidak dikenal & nodata -> 0.

Dipakai oleh: 06_uji_poligon.py, 07_banding_peta.py.
=====================================================================================
"""
from config import PETA_PEMBANDING, KELAS_PEMBANDING, CLASSES
import numpy as np, rasterio
from rasterio.vrt import WarpedVRT
from rasterio.enums import Resampling


def ada_peta_pembanding(th):
    f = PETA_PEMBANDING.get(th)
    return f is not None and f.exists()


def baca_peta_pembanding(th, ref):
    """ref = dataset peta kita yang sedang terbuka. Hasil: uint8 (H, W), 0 = kosong."""
    with rasterio.open(PETA_PEMBANDING[th]) as s:
        if s.crs != ref.crs:
            print(f"  [INFO] peta pembanding {th} beda proyeksi ({s.crs}) -> diproyeksikan ulang (nearest)")
        elif (abs(s.res[0] - ref.res[0]) > 1e-6 or (s.transform.c - ref.transform.c) % ref.res[0]
              or (s.transform.f - ref.transform.f) % ref.res[1]):
            print(f"  [INFO] grid peta pembanding {th} tidak sejajar dengan grid kita -> di-resample (nearest)")
        with WarpedVRT(s, crs=ref.crs, transform=ref.transform, width=ref.width, height=ref.height,
                       resampling=Resampling.nearest, nodata=s.nodata) as v:
            a = v.read(1, masked=True)
    a = a.filled(0).astype(np.int64)
    if KELAS_PEMBANDING:
        lut = np.zeros(int(a.max()) + 1, np.int64)
        for asal, tujuan in KELAS_PEMBANDING.items():
            if 0 <= asal < len(lut):
                lut[asal] = tujuan
        a = np.where(a >= 0, lut[np.clip(a, 0, None)], 0)
    asing = np.setdiff1d(np.unique(a), [0, *CLASSES])
    if len(asing):
        print(f"  [PERINGATAN] peta pembanding {th} punya kode {asing.tolist()} di luar kelas 1..{max(CLASSES)} "
              f"-> dianggap kosong. Isi config.KELAS_PEMBANDING (kode pembanding -> kode kita).")
        a[np.isin(a, asing)] = 0
    return a.astype(np.uint8)
