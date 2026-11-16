"""
=====================================================================================
WORLDCOVER.PY — PERKIRAAN KESESUAIAN PETA DENGAN ESA WORLDCOVER (TANPA POLIGON UJI)
=====================================================================================
Akurasi sebenarnya hanya bisa diukur dengan acuan manusia (poligon uji / titik uji). Tanpa itu,
dashboard menampilkan PERKIRAAN: seberapa sama peta klasifikasi dengan ESA WorldCover 10 m,
peta global independen (bukan dipakai untuk melatih model; juri sampel kita = Dynamic World + LBS).

    WorldCover v100 = 2020, v200 = 2021 -> tiap tahun peta dibandingkan dengan edisi terdekat.
    Pemetaan ke 4 kelas: 80 air -> 1; 50 terbangun -> 2; 10 pohon, 95 mangrove -> 3;
    20 semak, 30 rumput, 40 pertanian, 60 terbuka, 90 lahan basah, 100 lumut -> 4; 70 salju -> 0.

Catatan pembacaan (ditampilkan di dashboard):
    - BUKAN akurasi: WorldCover sendiri punya galat (akurasi global ±75-77%).
    - Definisi berbeda: WorldCover menyebut pekarangan/kebun campur berpohon sebagai "pohon" (kelas 3),
      sedangkan definisi kita kelas 4 -> kesesuaian kelas 3/4 cenderung lebih rendah dari kenyataan.
      Karena itu juga dilaporkan kesesuaian dengan kelas 3 dan 4 digabung.
    - Tahun peta bisa berbeda dari tahun WorldCover (perubahan nyata ikut terhitung sebagai beda).

Tidak pernah menggagalkan proses: bila GEE tidak bisa diakses, alasannya ditulis di json.
Output: data/worldcover_<2020|2021>.tif (kode kelas 1-4, 0 = tidak ada data),
        output/2_cek/kesesuaian_worldcover.json
Cara  : jalankan.bat engine\\worldcover.py <folder_proyek>
=====================================================================================
"""
import argparse, json, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rasterio                                              # sebelum geopandas (urutan DLL pyproj)
import numpy as np
from proyek import Proyek

EDISI = {2020: "ESA/WorldCover/v100", 2021: "ESA/WorldCover/v200"}
PETA_WC = {80: 1, 50: 2, 10: 3, 95: 3, 20: 4, 30: 4, 40: 4, 60: 4, 90: 4, 100: 4}
KELAS = {1: "Badan Air", 2: "Lahan Terbangun", 3: "Vegetasi Tertutup", 4: "Sawah & Vegetasi/Lahan Terbuka"}


def edisi_untuk(th):
    return 2020 if th <= 2020 else 2021


def _unduh(p, tahun_wc, path):
    if p.terbuka:                                            # sumber data terbuka: Planetary Computer, tanpa GEE
        import terbuka_unduh
        return terbuka_unduh.unduh_worldcover(p, tahun_wc, path, PETA_WC)
    import ee
    import gee_unduh as gu
    gu.inisialisasi(p.cfg["gee"]["project"])
    img = (ee.ImageCollection(EDISI[tahun_wc]).first().select("Map")
           .remap(list(PETA_WC), list(PETA_WC.values()), 0).rename("kelas").toUint8())

    class _Status:                                           # unduh_raster menulis kemajuan; cukup dicetak
        def ubah(self, nama, **kw):
            pass
    g_akhir = p.grid()
    gu.unduh_raster(p, gu.grid_unduh(g_akhir), img, "uint8", 0, ["kelas"], path, _Status(), g_akhir)


def bandingkan(peta, wc):
    """Matriks kesesuaian (peta x WorldCover) + ringkasan; hanya piksel yang berdata di keduanya."""
    ok = (peta > 0) & (wc > 0)
    n = int(ok.sum())
    if not n:
        return None
    m = np.bincount(peta[ok].astype(int) * 5 + wc[ok].astype(int), minlength=25).reshape(5, 5)[1:, 1:].astype(float)
    tot = m.sum()
    oa = np.trace(m) / tot
    pe = (m.sum(1) * m.sum(0)).sum() / tot ** 2
    gab = m.copy()                                           # kelas 3 dan 4 digabung
    gab34 = (np.trace(gab[:2, :2]) + gab[2:, 2:].sum()) / tot
    per = []
    for i, k in enumerate(KELAS):
        per.append({"kode": k, "kelas": KELAS[k],
                    "porsi_peta_pct": round(100 * m[i].sum() / tot, 1),
                    "porsi_worldcover_pct": round(100 * m[:, i].sum() / tot, 1),
                    # dari piksel yang peta sebut kelas k, berapa % WorldCover juga k (mirip user's accuracy)
                    "sama_menurut_peta_pct": round(100 * m[i, i] / m[i].sum(), 1) if m[i].sum() else None,
                    # dari piksel WorldCover kelas k, berapa % peta juga k (mirip producer's accuracy)
                    "sama_menurut_worldcover_pct": round(100 * m[i, i] / m[:, i].sum(), 1) if m[:, i].sum() else None})
    return {"kesesuaian_pct": round(100 * oa, 1), "kappa": round((oa - pe) / (1 - pe), 3) if pe < 1 else None,
            "kesesuaian_kelas_3_4_digabung_pct": round(100 * gab34, 1), "n_piksel": n,
            "per_kelas": per, "matriks_piksel": m.astype(int).tolist()}


def jalankan(folder):
    p = Proyek(folder)
    out = p.output / "2_cek" / "kesesuaian_worldcover.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    hasil = {"dibuat": time.strftime("%Y-%m-%d %H:%M:%S"), "sumber": "ESA WorldCover 10 m (v100 2020, v200 2021)",
             "tahun": {}, "galat": None}
    if p.terbuka:
        hasil["catatan"] = ("Proyek ini memakai sumber data terbuka: ESA WorldCover ikut menjadi juri sampel latih, "
                            "sehingga kesesuaian ini TIDAK independen dan cenderung lebih tinggi dari kenyataan.")
    try:
        for th in p.tahun:
            f_peta = p.output / "1_hasil" / f"klasifikasi_{th}.tif"
            if not f_peta.exists():
                continue
            twc = edisi_untuk(th)
            f_wc = p.data / f"worldcover_{twc}.tif"
            if not f_wc.exists():
                print(f"[UNDUH] WorldCover {twc}")
                _unduh(p, twc, f_wc)
            with rasterio.open(f_peta) as a, rasterio.open(f_wc) as b:
                if (a.width, a.height, a.transform) != (b.width, b.height, b.transform):
                    raise RuntimeError(f"grid WorldCover {twc} tidak sama dengan peta {th}")
                r = bandingkan(a.read(1), b.read(1))
            if r:
                r["tahun_worldcover"] = twc
                r["selisih_tahun"] = abs(th - twc)
                hasil["tahun"][str(th)] = r
                print(f"{th} vs WorldCover {twc}: kesesuaian {r['kesesuaian_pct']}% "
                      f"(kelas 3+4 digabung {r['kesesuaian_kelas_3_4_digabung_pct']}%)")
    except BaseException as e:                               # noqa: BLE001 -- tidak menggagalkan proses
        hasil["galat"] = f"{type(e).__name__}: {e}"
        print("[LEWATI] perbandingan WorldCover:", hasil["galat"])
    out.write_text(json.dumps(hasil, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Perkiraan kesesuaian peta dengan ESA WorldCover")
    ap.add_argument("folder")
    jalankan(ap.parse_args().folder)
