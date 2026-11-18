"""
=====================================================================================
BUAT_TEMPLAT_POLIGON.PY — TEMPLAT POLIGON DIGITASI (LATIH & UJI) UNTUK DIUNDUH DARI DASHBOARD
=====================================================================================
Keluaran (di web/, disajikan langsung oleh server):
  templat_poligon_digitasi.gpkg      GeoPackage, gaya QGIS tersimpan di dalam berkas (layer_styles)
  templat_poligon_digitasi_shp.zip   Shapefile + .qml (gaya otomatis terbaca QGIS) + PETUNJUK.txt
Kolom: kelas (1-4, pilihan), peran (latih / uji / kosong = dibagi otomatis 70:30), catatan.
Gaya (warna kelas, pilihan isian) diambil dari templat lama lalu ditambah pilihan kolom peran.

Jalankan dari folder Dashboard:  .\\jalankan.bat tools\\buat_templat_poligon.py
=====================================================================================
"""
import rasterio  # noqa: F401  (DLL PROJ lebih dulu)
import re, shutil, sqlite3, zipfile
from datetime import date
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pyogrio

WEB = Path(__file__).resolve().parents[1] / "web"
GPKG = WEB / "templat_poligon_digitasi.gpkg"
ZIP = WEB / "templat_poligon_digitasi_shp.zip"
LAYER = "poligon_digitasi"
NULL_QGIS = "{2839923C-8B7D-419E-B84B-CA2FE9B80EC7}"     # penanda nilai NULL pada widget ValueMap QGIS

PETUNJUK = """TEMPLAT POLIGON DIGITASI MANUAL (BhumiLens)
=============================================
Satu berkas = satu tahun citra. Salin templat untuk tahun lain.

Kolom
  kelas    1 Badan Air, 2 Lahan Terbangun, 3 Vegetasi Tertutup, 4 Sawah & Vegetasi/Lahan Terbuka
  peran    latih = ikut melatih model; uji = HANYA untuk mengukur akurasi (tidak dipakai melatih);
           kosong = dibagi otomatis (±70% latih, ±30% uji per kelas)
  catatan  bebas (mis. "sawah fase air", "atap seng")

Cara pakai
  1. Ekstrak zip ini ke satu folder, lalu tarik templat_poligon_digitasi.shp ke QGIS
     (warna kelas dan pilihan isian otomatis terbaca dari berkas .qml yang namanya sama).
  2. Tampilkan citra resolusi tinggi (Google Satellite / Esri World Imagery) pada tahun yang sama dengan citra.
  3. Aktifkan mode edit, gambar poligon kecil (±20 x 20 m sampai 1 ha) di area yang SERAGAM: satu poligon = satu kelas.
  4. Sebar ke seluruh wilayah, minimal 30 poligon per kelas. Poligon uji sebaiknya di lokasi berbeda dari poligon latih.
  5. Simpan, zip kembali SEMUA berkas (.shp .shx .dbf .prj .cpg .qml), lalu unggah di langkah 3 dashboard
     pada isian tahun yang sesuai.
Sistem koordinat templat WGS 84 (EPSG:4326); berkas dengan sistem koordinat lain juga diterima.
"""


def qml_baru(qml):
    """Tambah konfigurasi kolom peran (ValueMap latih/uji/kosong), alias, dan nilai bawaan ke QML lama."""
    peran = f"""  <field configurationFlags="0" name="peran">
   <editWidget type="ValueMap">
    <config>
     <Option type="Map">
      <Option name="map" type="List">
       <Option type="Map">
        <Option name="(kosong: dibagi otomatis 70:30)" type="QString" value="{NULL_QGIS}"/>
       </Option>
       <Option type="Map">
        <Option name="latih: melatih model" type="QString" value="latih"/>
       </Option>
       <Option type="Map">
        <Option name="uji: hanya mengukur akurasi" type="QString" value="uji"/>
       </Option>
      </Option>
     </Option>
    </config>
   </editWidget>
  </field>
"""
    q = re.sub(r'  <field configurationFlags="\d+" name="tahun">.*?</field>\n', "", qml, flags=re.S)  # kolom lama
    q = q.replace(' <field configurationFlags="0" name="catatan">', peran.rstrip("\n").replace("  <field", " <field", 1) + "\n  <field configurationFlags=\"0\" name=\"catatan\">", 1) \
        if ' <field configurationFlags="0" name="catatan">' in q else q.replace("</fieldConfiguration>", peran + " </fieldConfiguration>", 1)
    q = re.sub(r'  <alias field="tahun"[^>]*/>\n', "", q)
    q = q.replace("</aliases>", '  <alias field="peran" index="3" name="peran (latih / uji / kosong)"/>\n </aliases>', 1)
    q = re.sub(r'  <default [^>]*field="tahun"/>\n', "", q)
    q = q.replace("</defaults>", '  <default applyOnUpdate="0" expression="" field="peran"/>\n </defaults>', 1)
    return q


def rapikan(q):
    """Buang sisa kolom lama (tahun, id) dari batasan & pratinjau QML: templat kini satu berkas per tahun."""
    q = re.sub(r'\s*<constraint [^>]*field="(tahun|id)"[^>]*/>', "", q)
    q = re.sub(r'\s*<field configurationFlags="\d+" name="id">.*?</field>', "", q, flags=re.S)
    q = re.sub(r'\s*<alias field="id"[^>]*/>', "", q)
    q = re.sub(r'\s*<default [^>]*field="id"/>', "", q)
    return re.sub(r"<previewExpression>.*?</previewExpression>", "<previewExpression>'kelas ' || \"kelas\" || ' | ' || coalesce(\"peran\", 'otomatis')</previewExpression>", q, flags=re.S)


def main():
    con = sqlite3.connect(GPKG)
    qml = con.execute("select styleQML from layer_styles where f_table_name=?", (LAYER,)).fetchone()[0]
    ddl = con.execute("select sql from sqlite_master where name='layer_styles'").fetchone()[0]
    kolom = [r[1] for r in con.execute("pragma table_info(layer_styles)")]
    baris = dict(zip(kolom, con.execute("select * from layer_styles where f_table_name=?", (LAYER,)).fetchone()))
    con.close()
    if "name=\"peran\"" in qml:
        print("templat sudah memuat kolom peran; dibuat ulang dari gaya yang ada")
        q = qml
    else:
        q = qml_baru(qml)
    q = rapikan(q)

    arsip = WEB / "_arsip" / f"{date.today()}_templat_poligon_tanpa_peran"
    if not (arsip / GPKG.name).exists() and "name=\"peran\"" not in qml:
        arsip.mkdir(parents=True, exist_ok=True)
        shutil.copy2(GPKG, arsip / GPKG.name)

    kosong = gpd.GeoDataFrame({"kelas": pd.Series(dtype="int32"), "peran": pd.Series(dtype="object"),
                               "catatan": pd.Series(dtype="object")}, geometry=gpd.GeoSeries([], crs=4326))
    sementara = WEB / "_templat_baru.gpkg"
    sementara.unlink(missing_ok=True)
    pyogrio.write_dataframe(kosong, sementara, layer=LAYER, driver="GPKG", geometry_type="Polygon")
    con = sqlite3.connect(sementara)
    con.execute(ddl)
    baris.pop("id", None)
    baris.update(styleQML=q, styleSLD="", update_time=None)
    baris = {k: v for k, v in baris.items() if v is not None}
    con.execute(f"insert into layer_styles ({','.join(baris)}) values ({','.join('?' * len(baris))})", list(baris.values()))
    con.execute("insert or ignore into gpkg_contents (table_name, data_type, identifier) values ('layer_styles','attributes','layer_styles')")
    con.commit(); con.close()
    shutil.move(sementara, GPKG)

    # Shapefile + qml (QGIS membaca <nama>.qml otomatis)
    tmp = WEB / "_templat_shp"
    shutil.rmtree(tmp, ignore_errors=True); tmp.mkdir()
    pyogrio.write_dataframe(kosong, tmp / "templat_poligon_digitasi.shp", geometry_type="Polygon", encoding="UTF-8")
    (tmp / "templat_poligon_digitasi.qml").write_text(re.sub(r'  <field configurationFlags="\d+" name="fid">.*?</field>\n', "", q, flags=re.S), encoding="utf-8")
    (tmp / "PETUNJUK.txt").write_text(PETUNJUK, encoding="utf-8")
    ZIP.unlink(missing_ok=True)
    with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(tmp.iterdir()):
            z.write(f, f.name)
    shutil.rmtree(tmp)
    print("selesai:", GPKG.name, ZIP.name, sorted(zipfile.ZipFile(ZIP).namelist()))


if __name__ == "__main__":
    main()
