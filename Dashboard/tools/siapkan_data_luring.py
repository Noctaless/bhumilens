"""
=====================================================================================
SIAPKAN_DATA_LURING.PY — MENYIAPKAN FOLDER DATA UNTUK SERVER TANPA INTERNET (MODE LURING)
=====================================================================================
Dijalankan SEKALI di komputer yang terhubung internet. Hasilnya (satu folder) disalin ke storage
server lalu ditunjuk BHUMI_DATA_LURING (bawaan /data/luring). Isi folder:

    batas_desa_big.gpkg                 batas desa/kelurahan BIG (WADMPR, WADMKK, WADMKC, WADMKD, Status)
    cop-dem-glo-30/*.tif                Copernicus DEM GLO-30 (petak 1 derajat)
    io-lulc-annual-v02/<tahun>/*.tif    Esri/Impact Observatory LULC tahunan (2017-2023)
    esa-worldcover/<tahun>/*.tif        ESA WorldCover 10 m (2020, 2021)

Semua diambil utuh (per petak) dari Microsoft Planetary Computer dan layanan BIG, tanpa akun.
Dengan data ini dashboard bisa mengklasifikasi CITRA UNGGAHAN pengguna tanpa internet: DEM & peta
acuan sampel latih dibaca dari folder ini (engine/terbuka_unduh.py mode luring), dan pilihan batas
administrasi BIG dibaca dari batas_desa_big.gpkg.

Perkiraan ukuran: satu provinsi kecil (mis. Bali) ±2-4 GB; seluruh Indonesia ratusan GB
(sebaiknya per provinsi yang dilayani). Unduhan bisa dilanjutkan: jalankan ulang perintah yang sama.

Cara pakai (dari folder Dashboard):
    jalankan.bat tools\\siapkan_data_luring.py D:\\data_luring --provinsi Bali
    jalankan.bat tools\\siapkan_data_luring.py D:\\data_luring --provinsi "Jawa Barat" Banten --jenis big dem
    jalankan.bat tools\\siapkan_data_luring.py D:\\data_luring --bbox 114.4 -8.9 115.8 -8.0 --jenis dem acuan
=====================================================================================
"""
import argparse, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
import requests

import batas_big
import terbuka_unduh as tu

ASET = {tu.DEM: "data", tu.IO: "data", tu.WC: "map"}
RENTANG = {tu.DEM: ("2000-01-01", "2031-01-01"), tu.IO: ("2017-01-01", "2031-01-01"), tu.WC: ("2020-01-01", "2022-01-01")}


def _ukuran(n):
    return f"{n / 1024 ** 3:,.2f} GB" if n > 1024 ** 3 else f"{n / 1024 ** 2:,.1f} MB"


def unduh_berkas(url, tujuan):
    """Unduh utuh dengan berkas .part (dilanjutkan dari awal bila terputus); lewati bila sudah ada."""
    if tujuan.exists():
        return 0
    tujuan.parent.mkdir(parents=True, exist_ok=True)
    part = tujuan.with_suffix(tujuan.suffix + ".part")
    for i in range(5):
        try:
            with requests.get(url, stream=True, timeout=300) as r:
                r.raise_for_status()
                with open(part, "wb") as o:
                    for blok in r.iter_content(8 * 1024 ** 2):
                        o.write(blok)
            part.replace(tujuan)
            return tujuan.stat().st_size
        except (requests.RequestException, OSError) as e:
            print(f"    gagal ({e}); coba lagi {i + 1}/5")
            time.sleep(10 * (i + 1))
    raise SystemExit(f"Gagal mengunduh {tujuan.name}")


def siapkan_big(keluar, provinsi):
    import geopandas as gpd
    import pandas as pd
    f = keluar / "batas_desa_big.gpkg"
    lama = gpd.read_file(f) if f.exists() else None
    bagian = [] if lama is None else [lama[~lama.WADMPR.isin(provinsi)]]
    for prov in provinsi:
        kab = [r["nama"] for r in batas_big.daftar("kabkota", {"provinsi": prov})]
        print(f"[BIG] {prov}: {len(kab)} kabupaten/kota")
        for k in kab:
            g = batas_big.desa_kabkota(prov, k)
            print(f"    {k}: {len(g)} desa/kelurahan")
            bagian.append(g)
    g = gpd.GeoDataFrame(pd.concat(bagian, ignore_index=True), geometry="geometry", crs=4326)
    sementara = f.with_suffix(".part.gpkg")
    g.to_file(sementara, driver="GPKG")
    sementara.replace(f)
    print(f"[BIG] {f.name}: {len(g)} desa, provinsi: {sorted(g.WADMPR.unique())}")
    return g


def siapkan_koleksi(keluar, koleksi, bbox, tahun=None):
    items = tu.cari(koleksi, bbox, *RENTANG[koleksi])
    # petak dekat garis tanggal internasional ber-bbox -180..180 ikut terjaring pencarian: buang
    items = [it for it in items if it["bbox"][2] - it["bbox"][0] < 180]
    if tahun and koleksi != tu.DEM:
        items = [it for it in items if tu._tahun(it) in tahun]
    total = 0
    print(f"[{koleksi}] {len(items)} petak")
    for it in items:
        href = it["assets"][ASET[koleksi]]["href"]
        nama = href.split("?")[0].rsplit("/", 1)[-1]
        sub = keluar / koleksi / ("" if koleksi == tu.DEM else str(tu._tahun(it)))
        n = unduh_berkas(tu.tanda(href, koleksi), sub / nama)
        total += n
        print(f"    {sub.name}/{nama}: {'sudah ada' if not n else _ukuran(n)}")
    return total


def main():
    ap = argparse.ArgumentParser(description="Siapkan folder data luring BhumiLens (butuh internet)")
    ap.add_argument("keluar", type=Path)
    ap.add_argument("--provinsi", nargs="+", default=[], help="nama provinsi persis seperti di layanan BIG")
    ap.add_argument("--bbox", nargs=4, type=float, metavar=("LON0", "LAT0", "LON1", "LAT1"),
                    help="kotak wilayah untuk DEM & acuan (bawaan: batas provinsi terpilih + 0,05 derajat)")
    ap.add_argument("--jenis", nargs="+", choices=["big", "dem", "acuan"], default=["big", "dem", "acuan"])
    ap.add_argument("--tahun-acuan", nargs="+", type=int, help="tahun IO LULC/WorldCover saja (bawaan: semua)")
    a = ap.parse_args()
    a.keluar.mkdir(parents=True, exist_ok=True)
    if not a.provinsi and not a.bbox:
        raise SystemExit("Isi --provinsi atau --bbox.")
    g = None
    if "big" in a.jenis:
        if not a.provinsi:
            raise SystemExit("Batas BIG butuh --provinsi.")
        g = siapkan_big(a.keluar, a.provinsi)
    bbox = a.bbox
    if bbox is None and ({"dem", "acuan"} & set(a.jenis)):
        if g is None:
            import geopandas as gpd
            g = gpd.read_file(a.keluar / "batas_desa_big.gpkg", where=batas_big._where({"provinsi": a.provinsi}))
            if g.empty:
                raise SystemExit("Provinsi belum ada di batas_desa_big.gpkg; jalankan dengan --jenis big dulu atau isi --bbox.")
        x0, y0, x1, y1 = g.to_crs(4326).total_bounds
        bbox = [x0 - 0.05, y0 - 0.05, x1 + 0.05, y1 + 0.05]
    total = 0
    if "dem" in a.jenis:
        total += siapkan_koleksi(a.keluar, tu.DEM, bbox)
    if "acuan" in a.jenis:
        total += siapkan_koleksi(a.keluar, tu.IO, bbox, a.tahun_acuan)
        total += siapkan_koleksi(a.keluar, tu.WC, bbox, a.tahun_acuan)
    print(f"Selesai. Terunduh {_ukuran(total)} ke {a.keluar}. Salin folder ini ke server dan isi BHUMI_DATA_LURING.")


if __name__ == "__main__":
    main()
