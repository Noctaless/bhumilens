"""Data contoh untuk perekaman video panduan (potongan citra Denpasar, batas, poligon berkolom teks).
Ditulis ke <folder kerja>\data_contoh. Jalankan: jalankan.bat tools\rekam_panduan\siapkan_data.py
"""
import os
import rasterio
from rasterio.windows import from_bounds
import geopandas as gpd, sys
from pyproj import Transformer
S = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.environ["LOCALAPPDATA"], "BPN_Dashboard", "rekam_panduan")
os.makedirs(os.path.join(S, "data_contoh"), exist_ok=True)
DASAR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # folder Dashboard
P = os.path.join(DASAR, "proyek", "sarbagita_2016_2021")
tr = Transformer.from_crs(4326, 32750, always_xy=True)
def potong(th, lon0, lat0, lon1, lat1):
    x0, y0 = tr.transform(lon0, lat1); x1, y1 = tr.transform(lon1, lat0)
    x0, y0, x1, y1 = [round(v / 10) * 10 for v in (x0, y0, x1, y1)]
    with rasterio.open(fr"{P}\data\citra_{th}_kemarau.tif") as s:
        w = from_bounds(min(x0,x1), min(y0,y1), max(x0,x1), max(y0,y1), s.transform)
        a = s.read(window=w); prof = s.profile.copy()
        prof.update(width=a.shape[2], height=a.shape[1], transform=s.window_transform(w), compress="deflate", tiled=False)
        prof.pop("blockxsize", None); prof.pop("blockysize", None)
        with rasterio.open(fr"{S}\data_contoh\citra_denpasar_{th}_kemarau.tif", "w", **prof) as d:
            d.write(a); d.descriptions = s.descriptions
        print(th, a.shape)
potong(2016, 115.18, -8.71, 115.26, -8.62)
potong(2021, 115.19, -8.72, 115.27, -8.63)
b = gpd.read_file(fr"{P}\batas_aoi.gpkg"); print(b.columns.tolist(), b.iloc[:, 0].tolist())
b[b["wilayah"].str.contains("Denpasar")].to_file(fr"{S}\data_contoh\batas_kota_denpasar.gpkg")
b.to_file(fr"{S}\data_contoh\batas_sarbagita.gpkg")
pol = gpd.read_file(os.path.join(os.path.dirname(DASAR), "Klasifikasi", "data", "sampel", "poligon_digitasi.gpkg"))
print(pol.columns.tolist(), len(pol))
# kolom kelas berisi teks (bahasa sesuai video); "Awan"/"Cloud" sengaja tidak dikenali
VERSI = {"id": ("Lahan", {1: "Air", 2: "Bangunan", 3: "Hutan", 4: "Sawah"}, "Awan"),
         "en": ("LandCover", {1: "Water", 2: "Settlement", 3: "Forest", 4: "Paddy"}, "Cloud")}
for th in (2016, 2021):
    for lg, (kol, nama, awan) in VERSI.items():
        q = pol[pol.tahun == th].copy()
        q[kol] = q.kelas.map(nama)
        q.loc[q.sample(6, random_state=1).index, kol] = awan
        q[[kol, "geometry"]].to_file(os.path.join(S, "data_contoh", f"poligon_digitasi_{th}_{lg}.gpkg"))
        print(th, lg, q[kol].value_counts().to_dict())
