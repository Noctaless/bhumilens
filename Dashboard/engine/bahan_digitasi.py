"""
=====================================================================================
BAHAN_DIGITASI.PY — BAHAN UNTUK MENGGAMBAR POLIGON LATIH/UJI SETELAH CITRA PROYEK TERSEDIA
=====================================================================================
Masalah yang diselesaikan: poligon digitasi sebaiknya digambar di atas citra yang SAMA dengan yang
dipakai model (tahun, musim, awan), bukan di atas basemap Google/Esri yang menampilkan citra terbaru.
Citra proyek baru ada setelah langkah 4 berjalan, sehingga bahan ini disiapkan sesudahnya:

    output/bahan_digitasi/
        citra_warna_asli_<tahun>_<musim>.tif   GeoTIFF 8-bit RGB (JPEG + overview) dari komposit proyek
        templat_poligon_digitasi.gpkg / _shp.zip   salinan templat di web/
        PETUNJUK_DIGITASI.txt                   langkah singkat di QGIS
    (+ output/2_cek/confidence_<tahun>.tif bila klasifikasi pertama sudah selesai: lokasi yang perlu poligon)

Dipakai server.py (POST /api/proyek/<id>/bahan_digitasi). Bisa juga dari baris perintah:
    jalankan.bat engine\\bahan_digitasi.py <folder_proyek>
=====================================================================================
"""
import shutil, sys
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.windows import Window

sys.path.insert(0, str(Path(__file__).resolve().parent))
from proyek import Proyek

WEB = Path(__file__).resolve().parent.parent / "web"
PERSEN = (2, 98)          # peregangan warna: persentil reflektan per band (piksel valid)

PETUNJUK = """BAHAN DIGITASI POLIGON LATIH DAN UJI - {nama}
==================================================================

Isi paket
- citra_warna_asli_<tahun>_<musim>.tif : citra yang dipakai model, warna asli (merah-hijau-biru).
  Gunakan citra tahun yang sama dengan poligon yang digambar.
- confidence_<tahun>.tif (bila ada) : tingkat keyakinan model pada klasifikasi pertama.
  Nilai rendah = model ragu. Beri poligon di lokasi seperti ini.
- templat_poligon_digitasi.gpkg / templat_poligon_digitasi_shp.zip : templat kosong.

Langkah di QGIS
1. Buka citra warna asli tahun yang akan didigitasi. Basemap Google Satellite atau Esri boleh
   ditampilkan sebagai pembantu, tetapi yang menentukan kelas adalah citra proyek ini.
2. Buka templat, simpan sebagai berkas baru per tahun (misalnya poligon_{tahun_contoh}.gpkg).
3. Aktifkan mode edit, gambar poligon kecil (+-20 x 20 m sampai 1 ha) di area yang seragam.
   Kolom kelas: 1 Badan Air, 2 Lahan Terbangun, 3 Vegetasi Tertutup,
   4 Sawah dan Vegetasi/Lahan Terbuka.
4. Sebar poligon ke seluruh wilayah, minimal 30 poligon per kelas. Utamakan lokasi yang
   salah atau ber-confidence rendah pada peta pertama.
5. Kolom peran boleh dikosongkan (dibagi otomatis 70% latih, 30% uji).
6. Di dashboard, buka proyek ini, unggah poligon pada isian tahunnya di kartu
   "4 Jalankan", lalu klik "Simpan poligon dan jalankan ulang klasifikasi".
   Citra tidak diunduh ulang, jadi prosesnya jauh lebih cepat dari putaran pertama.
"""


def _band_rgb(p):
    """Indeks band (1-based) merah, hijau, biru + skala/offset/nodata citra proyek."""
    if p.unggah:
        k = p.cfg["citra"]
        band, skala, offset, nodata = k["band"], k["skala"], k["offset"], k.get("nodata")
    else:
        band, skala, offset, nodata = ["blue", "green", "red", "nir", "swir1", "swir2"], 0.0001, 0.0, 0
    if not {"red", "green", "blue"} <= set(band):
        raise ValueError("Citra proyek tidak memiliki band merah, hijau, dan biru.")
    return [band.index(b) + 1 for b in ("red", "green", "blue")], skala, offset, nodata


def warna_asli(src_path, out_path, idx, nodata):
    """Komposit reflektan -> GeoTIFF RGB 8-bit (peregangan persentil, JPEG/YCbCr, overview)."""
    with rasterio.open(src_path) as s:
        f = max(1, int(max(s.width, s.height) / 2000))                # statistik dari versi diperkecil
        kecil = s.read(idx, out_shape=(3, max(1, s.height // f), max(1, s.width // f)),
                       resampling=Resampling.nearest).astype("float32")
        valid = np.all(kecil != nodata, axis=0) if nodata is not None else np.ones(kecil.shape[1:], bool)
        valid &= np.all(np.isfinite(kecil), axis=0)
        if not valid.any():
            raise ValueError(f"{src_path.name} tidak berisi piksel valid.")
        rentang = [np.percentile(b[valid], PERSEN) for b in kecil]
        prof = dict(driver="GTiff", width=s.width, height=s.height, count=3, dtype="uint8", crs=s.crs,
                    transform=s.transform, tiled=True, blockxsize=512, blockysize=512, compress="JPEG",
                    photometric="YCBCR", jpeg_quality=90, BIGTIFF="IF_SAFER")
        tmp = out_path.with_suffix(".part.tif")
        with rasterio.Env(GDAL_TIFF_INTERNAL_MASK=True), rasterio.open(tmp, "w", **prof) as o:
            for y in range(0, s.height, 1024):
                for x in range(0, s.width, 1024):
                    w = Window(x, y, min(1024, s.width - x), min(1024, s.height - y))
                    a = s.read(idx, window=w).astype("float32")
                    ok = np.all(np.isfinite(a), axis=0)
                    if nodata is not None:
                        ok &= np.all(a != nodata, axis=0)
                    rgb = np.stack([np.clip((b - lo) / max(hi - lo, 1e-6), 0, 1) for b, (lo, hi) in zip(a, rentang)])
                    rgb = (np.power(rgb, 1 / 1.2) * 254 + 1).astype("uint8")
                    rgb[:, ~ok] = 0
                    o.write(rgb, window=w)
                    o.write_mask((ok * 255).astype("uint8"), window=w)
            o.build_overviews([2, 4, 8, 16, 32], Resampling.average)
            o.update_tags(ns="rio_overview", resampling="average")
            o.update_tags(KETERANGAN="Warna asli (merah, hijau, biru) dari komposit proyek, peregangan persentil 2-98")
        tmp.replace(out_path)


def siapkan(folder, kabar=print):
    """-> daftar path relatif folder proyek yang masuk paket bahan digitasi."""
    p = Proyek(folder)
    out = p.output / "bahan_digitasi"
    out.mkdir(parents=True, exist_ok=True)
    idx, skala, offset, nodata = _band_rgb(p)
    berkas = []
    for th in p.tahun:
        for mu in p.musim:
            src = p.citra(th, mu)
            if not src.exists():
                continue
            tujuan = out / f"citra_warna_asli_{th}_{mu}.tif"
            if not tujuan.exists() or tujuan.stat().st_mtime < src.stat().st_mtime:
                kabar(f"menyiapkan citra warna asli {th} ({mu})")
                warna_asli(src, tujuan, idx, nodata)
            berkas.append(tujuan)
    if not berkas:
        raise ValueError("Citra proyek belum tersedia. Jalankan langkah 4 sampai unduhan citra selesai.")
    for f in ("templat_poligon_digitasi.gpkg", "templat_poligon_digitasi_shp.zip"):
        if (WEB / f).exists():
            shutil.copy2(WEB / f, out / f)
            berkas.append(out / f)
    (out / "PETUNJUK_DIGITASI.txt").write_text(
        PETUNJUK.format(nama=p.nama, tahun_contoh=p.tahun[-1]), encoding="utf-8")
    berkas.append(out / "PETUNJUK_DIGITASI.txt")
    berkas += [p.output / "2_cek" / f"confidence_{th}.tif" for th in p.tahun
               if (p.output / "2_cek" / f"confidence_{th}.tif").exists()]
    return [f.relative_to(p.folder).as_posix() for f in berkas]


if __name__ == "__main__":
    for r in siapkan(sys.argv[1]):
        print(r)
