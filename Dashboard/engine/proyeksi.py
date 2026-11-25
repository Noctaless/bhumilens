"""
=====================================================================================
PROYEKSI.PY — PROYEKSI LAHAN TERBANGUN UNTUK SATU PROYEK DASHBOARD
=====================================================================================
Metode sama dengan pipeline Draft/Proyeksi (02-05), tetapi generik untuk wilayah mana pun.
Draft/Proyeksi tidak dibaca maupun diubah; yang berbeda hanya data masukannya:
    selalu ada : peta klasifikasi proyek (2 tahun kalibrasi), DEM proyek, batas wilayah
    opsional   : LBS proyek, RBI (jalan, pusat pemerintahan, fasilitas, pantai, sungai, desa),
                 RBI terbaru untuk jalan saat proyeksi, RTRW (kawasan lindung, KP2B, perkotaan),
                 LP2B (poligon LP2B/usulan LP2B; dipakai skenario LP2B_dilindungi, menggantikan KP2B RTRW)
Faktor/penghambat yang datanya tidak ada dilewati (dicatat di ringkasan).

Model (keputusan 2026-10-12 di Draft/Proyeksi):
    - hanya perubahan Veg. Tertutup / Kelas 4 -> Terbangun; Terbangun permanen
    - BERAPA : laju Markov per wilayah (kolom "wilayah" batas proyek) x luas kelas asal
    - DI MANA: regresi logistik biner (utama) / ANN MLP (pembanding); alokasi ranking satu langkah
               per periode, piksel penghambat dilewati
    - uji blok spasial 2 km (50% belajar / 50% ujian): FoM, Kappa simulasi, AUC, PA/UA, r sel 1 km,
      dibanding model tanpa perubahan & acak
    - skenario: BAU (penghambat mutlak), LP2B_dilindungi (+ LP2B unggahan; bila tidak ada, + KP2B RTRW);
      jatah luas sama di semua skenario. LBS hanya untuk rekap (terbangun baru di LBS), bukan penghambat;
      skenario LBS_dilindungi dihapus 2026-11-18 (hasil proyek lama yang memuatnya tetap terbaca)

Pengaturan: <proyek>/proyeksi.yaml (ditulis dashboard), mis.:
    tahun_awal: 2016          # periode kalibrasi (bawaan: dua tahun peta terakhir)
    tahun_akhir: 2021
    langkah: 2                # jumlah langkah proyeksi; 2016->2021 -> 2026, 2031
    algoritma: [logistik, ann]
    rbi: unggahan/rbi.zip     # .zip (gdb/shp), folder .gdb, folder shp, atau .gpkg; path relatif proyek
    rbi_proyeksi: null        # opsional: RBI terbaru, khusus jalan saat proyeksi
    rtrw: unggahan/rtrw.zip
    rtrw_aturan: {lindung: [[kolom, nilai], ...], kp2b: [...], perkotaan: [...]}
    lp2b: unggahan/lp2b.zip   # opsional: poligon LP2B (seluruh poligon dianggap LP2B)

Hasil: <proyek>/output/proyeksi/{1_hasil, 2_cek, 3_proses} + ringkasan *.json untuk dashboard,
status di status_proyeksi.json, log di log_proyeksi.txt.

Cara pakai (dari folder Dashboard):
    jalankan.bat engine\\proyeksi.py <folder_proyek>
    jalankan.bat engine\\proyeksi.py <folder_proyek> --tahap model proyeksi
=====================================================================================
"""
import argparse, copy, json, os, re, subprocess, sys, time, warnings, zipfile
from collections import defaultdict
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import rasterio                                 # dimuat SEBELUM geopandas (DLL PROJ, lihat proyek.py)
import numpy as np
import pandas as pd
import yaml
from proyek import Proyek

warnings.filterwarnings("ignore", message=".*Measured \\(M\\) geometry.*")

# =============================================================================
# BAGIAN 1: Parameter (nilai sama dengan Draft/Proyeksi/src/config.py)
# =============================================================================
KELAS = {1: "Badan Air", 2: "Lahan Terbangun", 3: "Vegetasi Tertutup", 4: "Sawah & Vegetasi/Lahan Terbuka"}
SINGKAT = {1: "Air", 2: "Terbangun", 3: "Veg. Tertutup", 4: "Kelas 4"}
WARNA = {1: "#3987e5", 2: "#e66767", 3: "#1f9a1f", 4: "#e6a300"}       # = hasil.WARNA
KELAS_ASAL = [3, 4]
SEED = 42
BLOK_M, SEL_M, PORSI_LATIH = 2000, 1000, 0.5
SAMPEL_LATIH = (100000, 300000)
SAMPEL_SKRINING = 50000
SAMPEL_PENTING = 100000
JENDELA_M = 510                                  # proporsi terbangun sekitar (51 x 51 piksel 10 m)
ALGORITMA = {"logistik": "Regresi logistik biner", "ann": "ANN (MLP)"}
ANN_PARAM = dict(hidden_layer_sizes=(64, 32), activation="relu", alpha=1e-4, early_stopping=True,
                 validation_fraction=0.1, max_iter=200, random_state=SEED)
# RBI (nilai kolom REMARK)
JALAN_UTAMA = ["Jalan Arteri", "Jalan Kolektor"]
JALAN_LOKAL = ["Jalan Lokal", "Jalan Lain"]
PUSAT_KABKOTA = ["Kantor Bupati", "Kantor Wali Kota", "Kantor Gubernur"]
FASILITAS = ["PENDIDIKAN_PT_25K", "RUMAHSAKIT_PT_25K", "NIAGA_PT_25K", "TERMINALBUS_PT_25K"]
SUNGAI = ["Sungai", "Sungai Satu Garis"]
# Penghambat
SEMPADAN_PANTAI_M = 100                          # Perpres 51/2016
SEMPADAN_SUNGAI_M = {"perkotaan": {"Sungai": 15, "Sungai Satu Garis": 10},     # PP 38/2011, tidak bertanggul
                     "luar_perkotaan": {"Sungai": 50, "Sungai Satu Garis": 50}}
LERENG_MAKS_PERSEN = 40                          # Keppres 32/1990
PROKSI_KOTA = 0.5        # tanpa aturan perkotaan RTRW: perkotaan = proporsi terbangun 510 m >= 50% (peta akhir)

LANGKAH_MAKS = 6         # tahap proyeksi terbanyak (mis. 2025 -> 2055 per 5 tahun); makin jauh makin tidak pasti
BAWAAN = {"tahun_awal": None, "tahun_akhir": None, "langkah": 2, "algoritma": ["logistik"],
          "rbi": None, "rbi_proyeksi": None, "rtrw": None, "lp2b": None,
          "rtrw_aturan": {"lindung": [], "kp2b": [], "perkotaan": []},
          "faktor_koreksi": None, "faktor_koreksi_sumber": ""}
# Faktor koreksi luas (opsional, per proyek): laju Markov peta x faktor. Diisi dari titik cek berlabel
# (luas perubahan nyata / luas perubahan peta), TIDAK dipukul rata antarwilayah. Kosong = tanpa koreksi.
FAKTOR_KOREKSI_MAKS = 2.0
# Open Buildings Temporal (Google): pembanding luas perubahan, bukan faktor model
OB_KOLEKSI = "GOOGLE/Research/open-buildings-temporal/v1"
OB_TAHUN = (2016, 2023)          # tahun yang tersedia
OB_AMBANG_BARU = 0.2             # kenaikan building_presence (0-1) yang dihitung sebagai bangunan baru
OB_AMBANG_DUKUNG = 0.05          # kenaikan minimum agar piksel perubahan peta dianggap didukung
OB_TILE, OB_PARALEL = 512, 2

LABEL_FAKTOR = {
    "jarak_terbangun_m": "Jarak ke lahan terbangun",
    "prop_terbangun_510m": "Proporsi lahan terbangun di sekitar (jendela 510 m)",
    "kelas_asal_veg": "Kelas asal Vegetasi Tertutup (dibanding Kelas 4)",
    "lereng_deg": "Kemiringan lereng",
    "elevasi_m": "Elevasi",
    "jarak_jalan_lokal_m": "Jarak ke jalan lokal",
    "jarak_jalan_utama_m": "Jarak ke jalan arteri dan kolektor",
    "jarak_pusat_kabkota_m": "Jarak ke pusat kabupaten/kota",
    "jarak_fasilitas_m": "Jarak ke fasilitas umum",
}
# Layer RBI yang dipakai (nama baku KUGI) -> kegunaan; nama lain di edisi berbeda lewat ALIAS_RBI
LAYER_RBI = {
    "JALAN_LN_25K": "faktor jarak jalan",
    "PEMERINTAHAN_PT_25K": "faktor jarak pusat kabupaten/kota",
    "PENDIDIKAN_PT_25K": "faktor jarak fasilitas umum", "RUMAHSAKIT_PT_25K": "faktor jarak fasilitas umum",
    "NIAGA_PT_25K": "faktor jarak fasilitas umum", "TERMINALBUS_PT_25K": "faktor jarak fasilitas umum",
    "GARISPANTAI_LN_25K": "penghambat sempadan pantai",
    "SUNGAI_LN_25K": "penghambat sempadan sungai", "SUNGAI_AR_25K": "penghambat badan air dan sempadan sungai",
    "DANAU_AR_25K": "penghambat badan air", "WADUK_AR_25K": "penghambat badan air",
    "ADMINISTRASIDESA_AR": "rekap per desa dan kecamatan",
}
ALIAS_RBI = {"GARISPANTAI_LN_25K": ["GARISPANTAI_LN_25K", "GARISRPANTAI_LN_25K"],
             "ADMINISTRASIDESA_AR": ["ADMINISTRASIDESA_AR", "ADMINISTRASIDESA_AR_25K"]}

TAHAP = {"faktor": "Faktor pendorong", "penghambat": "Penghambat (lokasi yang tidak boleh terbangun)",
         "model": "Model dan uji blok spasial", "open_buildings": "Pembanding Open Buildings (luas perubahan)",
         "proyeksi": "Proyeksi dan rekapitulasi"}


# =============================================================================
# BAGIAN 2: Pengaturan & lokasi file
# =============================================================================
def folder_keluaran(p):
    return p.output / "proyeksi"


def baca_pengaturan(p):
    c = copy.deepcopy(BAWAAN)
    f = p.folder / "proyeksi.yaml"
    if f.exists():
        c.update(yaml.safe_load(f.read_text(encoding="utf-8")) or {})
    elif p.cfg.get("rencana_proyeksi"):           # belum pernah diatur: pakai rencana dari langkah 1 (target + interval)
        r = p.cfg["rencana_proyeksi"]
        c.update({k: r[k] for k in ("tahun_awal", "tahun_akhir", "langkah") if r.get(k)})
    c["rtrw_aturan"] ={k: [list(x) for x in (c.get("rtrw_aturan") or {}).get(k) or []]
                        for k in ("lindung", "kp2b", "perkotaan")}
    if len(p.tahun) < 2:
        raise ValueError("Proyeksi memerlukan peta klasifikasi sekurang-kurangnya dua tahun.")
    c["tahun_awal"] = int(c["tahun_awal"] or p.tahun[-2])
    c["tahun_akhir"] = int(c["tahun_akhir"] or p.tahun[-1])
    if c["tahun_awal"] not in p.tahun or c["tahun_akhir"] not in p.tahun or c["tahun_awal"] >= c["tahun_akhir"]:
        raise ValueError(f"Periode kalibrasi {c['tahun_awal']}-{c['tahun_akhir']} harus berupa dua tahun proyek "
                         f"({', '.join(map(str, p.tahun))}) dengan tahun awal lebih kecil.")
    c["langkah"] = max(1, min(LANGKAH_MAKS, int(c["langkah"])))
    c["algoritma"] = [a for a in ALGORITMA if a in (c["algoritma"] or [])] or ["logistik"]
    fk = c.get("faktor_koreksi")
    if fk in ("", None):
        c["faktor_koreksi"] = None
    else:
        fk = float(str(fk).replace(",", "."))
        if not 0 < fk <= FAKTOR_KOREKSI_MAKS:
            raise ValueError(f"Faktor koreksi luas harus di antara 0 dan {FAKTOR_KOREKSI_MAKS:g} (kosongkan bila tanpa koreksi).")
        c["faktor_koreksi"] = fk
    c["faktor_koreksi_sumber"] = str(c.get("faktor_koreksi_sumber") or "")
    return c


def tahun_proyeksi(c):
    d = c["tahun_akhir"] - c["tahun_awal"]
    return [c["tahun_akhir"] + d * k for k in range(1, c["langkah"] + 1)]


def tulis_pengaturan(p, c):
    simpan = {k: c.get(k) for k in BAWAAN}
    (p.folder / "proyeksi.yaml").write_text(
        "# Pengaturan proyeksi (ditulis dashboard). Lihat engine/proyeksi.py.\n"
        + yaml.safe_dump(simpan, allow_unicode=True, sort_keys=False), encoding="utf-8")


def _path(p, v):
    return (p.folder / v).resolve() if v else None


# =============================================================================
# BAGIAN 3: Pembaca RBI & RTRW (format apa pun)
# =============================================================================
def _vsi(path, anggota=None):
    return f"/vsizip/{Path(path).as_posix()}/{anggota}" if anggota else str(path)


def indeks_rbi(sumber):
    """{NAMA_LAYER (huruf besar): [(path baca, nama layer atau None), ...]} dari .zip (gdb/shp/gpkg),
    folder .gdb, folder berisi shp (boleh bersubfolder, mis. per kab/kota), atau .gpkg."""
    import pyogrio
    s = Path(sumber)
    out = defaultdict(list)

    def berlapis(path):
        for nm, _ in pyogrio.list_layers(path):
            out[nm.upper()].append((path, nm))

    if s.suffix.lower() == ".zip":
        with zipfile.ZipFile(s) as z:
            nama = z.namelist()
        for g in sorted({n[:n.lower().index(".gdb/") + 4] for n in nama if ".gdb/" in n.lower()}):
            berlapis(_vsi(s, g))
        for n in nama:
            nl = n.lower()
            if ".gdb/" in nl:
                continue
            if nl.endswith(".shp"):
                out[Path(n).stem.upper()].append((_vsi(s, n), None))
            elif nl.endswith(".gpkg"):
                berlapis(_vsi(s, n))
    elif s.is_dir() and s.suffix.lower() == ".gdb":
        berlapis(str(s))
    elif s.is_dir():
        for g in s.rglob("*.gdb"):
            berlapis(str(g))
        for f in s.rglob("*.shp"):
            out[f.stem.upper()].append((str(f), None))
    elif s.suffix.lower() in (".gpkg", ".gdb"):
        berlapis(str(s))
    else:
        raise ValueError("Format RBI tidak dikenali. Gunakan .zip berisi .gdb atau shapefile, atau .gpkg.")
    return dict(out)


def _nama_layer(ix, baku):
    """Nama layer di berkas yang cocok dengan nama baku (atau aliasnya), tanpa beda huruf besar/kecil.
    Urutan: sama persis; lalu nama yang MEMUAT nama baku sebagai kata utuh (mis. 5103_JALAN_LN_25K,
    JALAN_LN_25K_BADUNG), karena pemberi data sering menambah awalan/akhiran kode wilayah."""
    calon = ALIAS_RBI.get(baku, [baku])
    pola = [re.compile(rf"(^|[^A-Z0-9]){re.escape(c)}($|[^A-Z0-9])") for c in calon]
    # semua bagian digabung: mis. folder Badung "JALAN_LN_25K" + folder Gianyar "5104_jalan_ln_25k"
    return [n for n in calon if n in ix] + sorted(n for n in ix if n not in calon and any(p.search(n) for p in pola))


def _norm(s):
    """Normalisasi nilai teks untuk dicocokkan: huruf kecil, spasi tunggal, tanpa spasi tepi."""
    return re.sub(r"\s+", " ", str(s)).strip().lower()


def _kolom(df, *nama):
    """Nama kolom pertama yang cocok (tanpa beda huruf besar/kecil), atau None."""
    besar = {k.upper(): k for k in df.columns}
    return next((besar[n.upper()] for n in nama if n.upper() in besar), None)


def periksa_rbi(sumber):
    """Pratinjau unggahan RBI: layer yang dikenali, kegunaannya, dan jumlah objek yang nilai REMARK-nya
    dikenali (jalan, pusat pemerintahan, sungai) supaya pengguna tahu faktor mana yang benar-benar terisi."""
    import geopandas as gpd
    ix = indeks_rbi(sumber)
    ada, peringatan = {}, []
    for baku, guna in LAYER_RBI.items():
        cocok = _nama_layer(ix, baku)
        if cocok:
            ada[baku] = {"kegunaan": guna, "bagian": sum(len(ix[n]) for n in cocok), "layer": cocok[:3]}
    if not ada:
        raise ValueError("Tidak ada layer RBI yang dikenali (misalnya JALAN_LN_25K, SUNGAI_LN_25K, "
                         "ADMINISTRASIDESA_AR). Pastikan nama layer mengikuti RBI 1:25.000.")
    cek = {"JALAN_LN_25K": {"jalan utama": JALAN_UTAMA, "jalan lokal": JALAN_LOKAL},
           "PEMERINTAHAN_PT_25K": {"pusat kabupaten/kota": PUSAT_KABKOTA},
           "SUNGAI_LN_25K": {"sungai": SUNGAI}}
    for baku, kel in cek.items():
        if baku not in ada:
            continue
        bag = [gpd.read_file(p, layer=l, ignore_geometry=True) if l else gpd.read_file(p, ignore_geometry=True)
               for n in _nama_layer(ix, baku) for p, l in ix[n]]
        d = pd.concat([b.rename(columns=str.upper) for b in bag], ignore_index=True)
        kol = _kolom(d, "REMARK")
        if kol is None:
            peringatan.append(f"{baku}: kolom REMARK tidak ada, sehingga jenis objek tidak dapat dibedakan; layer ini tidak dipakai.")
            continue
        nilai = d[kol].map(_norm)
        ada[baku]["jumlah"] = {k: int(nilai.isin([_norm(x) for x in v]).sum()) for k, v in kel.items()}
        for k, n in ada[baku]["jumlah"].items():
            if n == 0:
                contoh = ", ".join(map(str, d[kol].dropna().astype(str).value_counts().index[:5]))
                peringatan.append(f"{baku}: tidak ada objek {k} (nilai REMARK yang diharapkan: "
                                  f"{', '.join(kel[k])}; ditemukan: {contoh or 'kosong'}).")
    if "ADMINISTRASIDESA_AR" in ada:
        p, l = ix[_nama_layer(ix, "ADMINISTRASIDESA_AR")[0]][0]
        d = gpd.read_file(p, layer=l, rows=1, ignore_geometry=True) if l else gpd.read_file(p, rows=1, ignore_geometry=True)
        if _kolom(d, *KOLOM_DESA) is None:
            peringatan.append("ADMINISTRASIDESA_AR: kolom nama desa (WADMKD/NAMOBJ) tidak ditemukan; rekap desa memakai nomor urut.")
    return {"n_layer": len(ix), "dikenali": ada, "tidak_ada": sorted(set(LAYER_RBI) - set(ada)),
            "peringatan": peringatan}


KOLOM_DESA = ("WADMKD", "NAMOBJ", "DESA", "NAMA_DESA", "NAMDES", "KELURAHAN", "DESA_KEL")
KOLOM_KEC = ("WADMKC", "KECAMATAN", "NAMA_KEC", "NAMKEC")
KOLOM_KAB = ("WADMKK", "KABUPATEN", "KAB_KOTA", "KABKOT", "NAMA_KAB")


def baca_rbi(ix, nama, remark=None, kotak=None, crs=None):
    """Satu layer RBI (gabungan semua bagian, mis. per kab/kota), disaring REMARK (tanpa beda huruf besar/kecil
    dan spasi), di CRS grid. None bila layer tidak ada atau kosong di wilayah ini."""
    import geopandas as gpd, shapely
    bagian = []
    for n in _nama_layer(ix, nama):
        for path, layer in ix.get(n, []):
            g = gpd.read_file(path, layer=layer, bbox=kotak) if layer else gpd.read_file(path, bbox=kotak)
            if len(g):
                if g.crs is None:
                    raise ValueError(f"Layer RBI {n} tidak memiliki sistem koordinat (berkas .prj hilang).")
                g.columns = [c if c == g.geometry.name else c.upper() for c in g.columns]   # REMARK/remark -> REMARK
                bagian.append(g.to_crs(crs) if crs is not None else g)
    if not bagian:
        return None
    g = pd.concat(bagian, ignore_index=True)
    g = g[g.geometry.notna() & ~g.geometry.is_empty]
    g["geometry"] = shapely.force_2d(g.geometry.values)
    g = g[~g.geometry.to_wkb().duplicated()]                 # objek perbatasan ada di 2 berkas kab/kota
    if remark is not None:
        g = g[g["REMARK"].map(_norm).isin([_norm(x) for x in remark])] if "REMARK" in g.columns else g.iloc[:0]
    g = gpd.GeoDataFrame(g, geometry="geometry", crs=crs)
    return g if len(g) else None


_POLA_LAYER_RTRW = re.compile(r"pola|ruang|rtrw|rencana", re.I)


def layer_rtrw(sumber):
    """[(path baca, layer atau None)] lapisan poligon RTRW di berkas. Shapefile/gpkg/geojson/gdb, boleh di
    dalam zip, boleh beberapa (mis. satu shapefile per kab/kota -> digabung). Bila satu basis data berisi
    beberapa lapisan poligon (mis. pola ruang + kawasan strategis), dipilih yang bernama pola ruang/RTRW."""
    import pyogrio
    s = Path(sumber)
    berkas = []
    if s.suffix.lower() == ".zip":
        with zipfile.ZipFile(s) as z:
            nama = z.namelist()
        berkas += [_vsi(s, g) for g in sorted({x[:x.lower().index(".gdb/") + 4] for x in nama if ".gdb/" in x.lower()})]
        berkas += [_vsi(s, x) for x in nama if ".gdb/" not in x.lower() and x.lower().endswith((".shp", ".gpkg", ".geojson", ".json", ".kml"))]
    elif s.is_dir():
        berkas += [str(x) for x in s.rglob("*.gdb")] + [str(x) for x in s.rglob("*.shp")]
    else:
        berkas.append(str(s))
    out = []
    for b in berkas:
        try:
            ly = [(n, t) for n, t in pyogrio.list_layers(b) if t is None or "polygon" in str(t).lower()]
        except Exception:                                           # noqa: BLE001  (berkas rusak/bukan vektor)
            continue
        if len(ly) > 1:
            pilih = [x for x in ly if _POLA_LAYER_RTRW.search(x[0])]
            ly = pilih or ly
        out += [(b, n if len(pyogrio.list_layers(b)) > 1 else None) for n, _ in ly]
    if not out:
        raise ValueError("Berkas RTRW tidak berisi lapisan poligon (.shp, .gpkg, .geojson, atau .gdb).")
    return out


def baca_rtrw(sumber, kotak=None, crs=None, geometri=True):
    """RTRW dari satu atau beberapa lapisan poligon (digabung). Kolom disatukan tanpa beda huruf besar/kecil."""
    import geopandas as gpd, shapely
    bagian = []
    for path, layer in layer_rtrw(sumber):
        kw = {"layer": layer} if layer else {}
        r = gpd.read_file(path, bbox=kotak if geometri else None, ignore_geometry=not geometri, **kw)
        if geometri and r.crs is None:
            raise ValueError(f"RTRW {Path(path).name} tidak memiliki sistem koordinat (berkas .prj hilang).")
        besar = {}
        for k in r.columns:                                         # Namobj / NAMOBJ / namobj -> satu kolom
            if k != getattr(r, "_geometry_column_name", None) and k != "geometry":
                besar.setdefault(k.upper(), k)
        r = r.rename(columns={v: k for k, v in besar.items()})
        r = r.loc[:, ~r.columns.duplicated()]
        if geometri and len(r):
            r = r[r.geometry.notna() & ~r.geometry.is_empty].copy()
            r["geometry"] = shapely.force_2d(shapely.make_valid(r.geometry.values))
            r = r.to_crs(crs) if crs is not None else r
        bagian.append(r)
    r = pd.concat(bagian, ignore_index=True) if len(bagian) > 1 else bagian[0]
    return gpd.GeoDataFrame(r, geometry="geometry", crs=crs or r.crs) if geometri else pd.DataFrame(r)


# Saran pemetaan RTRW (bisa diubah pengguna). Pola nama mengikuti nomenklatur pola ruang (PP 21/2021).
_POLA = {
    "lindung": r"lindung|cagar alam|cagar budaya|konservasi|taman nasional|taman hutan raya|taman wisata alam|"
               r"suaka|mangrove|perlindungan setempat|sempadan|resapan air|ruang terbuka hijau|\brth\b|taman kota|"
               r"jalur hijau|rimba kota|pemakaman|^badan air$",
    "kp2b": r"pertanian pangan berkelanjutan|\bkp2b\b|\blp2b\b",
    "perkotaan": r"perkotaan|perumahan|perdagangan|perkantoran|industri|pariwisata|fasilitas umum|transportasi|"
                 r"badan jalan|taman kota|jalur hijau|rimba kota|pemakaman",
}
_KOSONG = {"", "none", "nan", "tidak ada", "-", "0", "null"}


def periksa_rtrw(sumber, maks_nilai=250):
    """Pratinjau unggahan RTRW: kolom teks + nilai unik (dengan jumlah poligon) + saran pemetaan."""
    import pyogrio
    lapisan = layer_rtrw(sumber)
    for path, layer in lapisan:
        if not pyogrio.read_info(path, layer=layer).get("crs"):
            raise ValueError(f"RTRW {Path(path).name} tidak memiliki sistem koordinat (berkas .prj hilang).")
    r = baca_rtrw(sumber, geometri=False)
    kolom, saran = [], {k: [] for k in _POLA}
    for k in r.columns:
        v = r[k]
        if pd.api.types.is_numeric_dtype(v) and not k.upper().startswith(("KOD", "JNS")):
            continue
        vc = v.astype(str).str.strip().value_counts()
        if len(vc) > maks_nilai or len(vc) < 1:
            continue
        kolom.append({"nama": k, "nilai": [[str(x), int(n)] for x, n in vc.items()]})
        for x in vc.index:
            xl = x.lower()
            if xl in _KOSONG:
                continue
            if k.upper() == "KODKWS" and re.fullmatch(r"31\d*", x):
                saran["lindung"].append([k, x])
            elif "KP2B" in k.upper() or "LP2B" in k.upper():
                saran["kp2b"].append([k, x])
            elif k.upper() in ("NAMOBJ", "KELAS", "NAMA", "POLARUANG", "POLA_RUANG", "KAWASAN", "PERUNTUKAN") or \
                    any(re.search(_POLA[j], xl) for j in _POLA):
                for j in _POLA:
                    if re.search(_POLA[j], xl):
                        saran[j].append([k, x])
            if k.upper() == "WADMKK" and xl.startswith("kota "):
                saran["perkotaan"].append([k, x])
    if not kolom:
        raise ValueError("RTRW tidak memiliki kolom teks yang dapat dipetakan (misalnya NAMOBJ).")
    return {"n": int(len(r)), "kolom": kolom, "saran": saran,
            "lapisan": [f"{Path(p).name}{' / ' + l if l else ''}" for p, l in lapisan]}


def periksa_lp2b(sumber):
    """Pratinjau unggahan LP2B: jumlah poligon, luas, dan kolom (semua poligon dianggap LP2B)."""
    r = baca_rtrw(sumber)
    if not len(r):
        raise ValueError("Berkas LP2B tidak berisi poligon.")
    luas = float(r.to_crs(r.estimate_utm_crs()).area.sum() / 1e4)
    kolom = []
    for k in r.columns:
        if k == "geometry" or pd.api.types.is_numeric_dtype(r[k]):
            continue
        vc = r[k].astype(str).str.strip().value_counts()
        if 1 <= len(vc) <= 30:
            kolom.append({"nama": k, "nilai": [[str(x), int(n)] for x, n in vc.items()]})
    return {"n": int(len(r)), "luas_ha": luas, "kolom": kolom,
            "lapisan": [f"{Path(p).name}{' / ' + l if l else ''}" for p, l in layer_rtrw(sumber)]}


def cocok(gdf, aturan):
    """Baris yang cocok dengan SALAH SATU aturan [kolom, nilai]."""
    m = np.zeros(len(gdf), bool)
    norm = {}
    for kol, nilai in aturan:
        k = _kolom(gdf, kol)
        if k is None:
            continue
        if k not in norm:
            norm[k] = gdf[k].map(lambda x: "" if pd.isna(x) else _norm(x)).to_numpy()
        m |= norm[k] == _norm(nilai)
    return m


# =============================================================================
# BAGIAN 4: Konteks proyek (grid, data dasar, fungsi raster)
# =============================================================================
class Ctx:
    def __init__(self, folder):
        import geopandas as gpd
        from shapely.geometry import box
        from rasterio.transform import array_bounds
        self.p = p = Proyek(folder)
        self.c = baca_pengaturan(p)
        self.t0, self.t1 = self.c["tahun_awal"], self.c["tahun_akhir"]
        self.tahun = tahun_proyeksi(self.c)
        self.out = folder_keluaran(p)
        self.hasil, self.cek, self.proses = self.out / "1_hasil", self.out / "2_cek", self.out / "3_proses"
        for d in (self.hasil, self.cek, self.proses):
            d.mkdir(parents=True, exist_ok=True)
        f = self.peta(self.t0)
        if not f.exists() or not self.peta(self.t1).exists():
            raise SystemExit(f"Peta klasifikasi {self.t0}/{self.t1} belum ada; jalankan klasifikasi dulu.")
        with rasterio.open(f) as s:
            self.prof, self.tr, self.crs, self.shape = s.profile.copy(), s.transform, s.crs, s.shape
        self.H, self.W = self.shape
        self.res = abs(self.tr.a)
        self.ha = abs(self.tr.a * self.tr.e) / 1e4
        self.kotak = gpd.GeoSeries([box(*array_bounds(self.H, self.W, self.tr))], crs=self.crs)
        self._ix = {}
        self._rtrw = None

    def peta(self, th):
        return self.p.output / "1_hasil" / f"klasifikasi_{th}.tif"

    def px(self, meter, ganjil=False):
        n = max(1, int(round(meter / self.res)))
        return n + (1 - n % 2) if ganjil else n

    # ---- raster ----
    def baca(self, path, band=1, resampling="nearest"):
        """Satu band di grid peta (diselaraskan bila grid file berbeda, mis. DEM citra unggahan)."""
        from rasterio.vrt import WarpedVRT
        from rasterio.enums import Resampling
        with rasterio.open(path) as s:
            if s.crs == self.crs and s.transform == self.tr and s.shape == self.shape:
                return s.read(band)
            with WarpedVRT(s, crs=self.crs, transform=self.tr, width=self.W, height=self.H,
                           resampling=getattr(Resampling, resampling)) as v:
                return v.read(band)

    def kalibrasi(self):
        """Peta awal & akhir dengan aturan terbangun permanen (Draft/Proyeksi umum.peta_kalibrasi):
        Terbangun di peta awal yang jadi kelas lain di peta akhir = salah klasifikasi peta awal."""
        a, b = self.baca(self.peta(self.t0)), self.baca(self.peta(self.t1))
        salah = (a == 2) & (b > 0) & (b != 2)
        a = a.copy()
        a[salah] = b[salah]
        return a, b, salah

    def dem(self):
        e = self.baca(self.p.dem, 1, "bilinear").astype("float32")
        l = self.baca(self.p.dem, 2, "bilinear").astype("float32")
        kosong = e == -32768
        e[kosong], l[kosong] = np.nan, np.nan
        return e, l / 10.0

    def bakar(self, gdf):
        """Garis & titik: semua piksel tersentuh; area: piksel yang pusatnya di dalam poligon."""
        from rasterio.features import rasterize
        if gdf is None or len(gdf) == 0:
            return np.zeros(self.shape, bool)
        area = gdf.geom_type.str.contains("Polygon").all()
        return rasterize(((g, 1) for g in gdf.geometry if g is not None and not g.is_empty),
                         self.shape, transform=self.tr, dtype="uint8", all_touched=not area) == 1

    def jarak_m(self, mask):
        from scipy import ndimage
        if not mask.any():
            return np.full(mask.shape, np.nan, "float32")
        return (ndimage.distance_transform_edt(~mask) * self.res).astype("float32")

    @staticmethod
    def ketetanggaan(nilai, ukuran, valid):
        from scipy import ndimage
        v = nilai.astype("float32") * valid
        return ndimage.uniform_filter(v, ukuran) / np.maximum(ndimage.uniform_filter(valid.astype("float32"), ukuran), 1e-6)

    def tulis_tif(self, path, arr, nodata=None, deskripsi=None, warna=None, **opsi):
        prof = self.prof.copy()
        arr = arr if arr.ndim == 3 else arr[None]
        prof.update(driver="GTiff", count=arr.shape[0], dtype=str(arr.dtype), nodata=nodata, compress="deflate",
                    tiled=True, blockxsize=512, blockysize=512, BIGTIFF="IF_SAFER", **opsi)
        prof.pop("photometric", None)
        with rasterio.open(path, "w", **prof) as dst:
            dst.write(arr)
            if deskripsi:
                dst.descriptions = tuple(deskripsi)
            if warna:
                dst.write_colormap(1, warna)

    # ---- vektor ----
    def ix_rbi(self, proyeksi=False):
        kunci = "rbi_proyeksi" if proyeksi and self.c.get("rbi_proyeksi") else "rbi"
        if kunci not in self._ix:
            f = _path(self.p, self.c.get(kunci))
            self._ix[kunci] = indeks_rbi(f) if f else {}
        return self._ix[kunci]

    def rbi(self, nama, remark=None, proyeksi=False):
        return baca_rbi(self.ix_rbi(proyeksi), nama, remark, self.kotak, self.crs)

    def rtrw(self):
        if self._rtrw is None and self.c.get("rtrw"):
            self._rtrw = baca_rtrw(_path(self.p, self.c["rtrw"]), self.kotak, self.crs)
        return self._rtrw

    def lp2b(self):
        if not self.c.get("lp2b"):
            return None
        return self.bakar(baca_rtrw(_path(self.p, self.c["lp2b"]), self.kotak, self.crs))

    def unit_wilayah(self):
        """Raster id wilayah (1..n; 0 = di luar batas) + nama; dipakai untuk laju Markov per wilayah."""
        import geopandas as gpd
        from rasterio.features import rasterize
        b = gpd.read_file(self.p.batas).to_crs(self.crs)
        ids = rasterize(((g, i + 1) for i, g in enumerate(b.geometry)), self.shape, transform=self.tr, dtype="uint16")
        return ids, {0: "di luar batas", **dict(enumerate(b["wilayah"].astype(str), 1))}

    def lbs(self):
        import geopandas as gpd
        if not (self.p.lbs and self.p.lbs.exists()):
            return None
        g = gpd.read_file(self.p.lbs, layer=self.p.cfg.get("lbs_layer"), bbox=self.kotak)
        return self.bakar(g.to_crs(self.crs)) if len(g) else np.zeros(self.shape, bool)


def _json(path, isi):
    def bersih(x):
        if isinstance(x, dict):
            return {str(k): bersih(v) for k, v in x.items()}
        if isinstance(x, (list, tuple)):
            return [bersih(v) for v in x]
        if isinstance(x, (np.floating, float)):
            return None if not np.isfinite(x) else round(float(x), 4)
        if isinstance(x, (np.integer,)):
            return int(x)
        if isinstance(x, np.bool_):
            return bool(x)
        return x
    tmp = Path(path).with_suffix(".tmp")
    tmp.write_text(json.dumps(bersih(isi), ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def transformasi(nama, v):
    """Jarak (kecuali elevasi) -> log(1 + x)."""
    return np.log1p(v) if nama.endswith("_m") and nama != "elevasi_m" else v


# =============================================================================
# BAGIAN 5: Tahap 1 — faktor pendorong kondisi tahun awal + skrining
# =============================================================================
def tahap_faktor(c):
    from sklearn.metrics import roc_auc_score
    rng = np.random.default_rng(SEED)
    a, b, _ = c.kalibrasi()
    valid = (a > 0) & (b > 0)
    kandidat = valid & np.isin(a, KELAS_ASAL)
    berubah = kandidat & (b == 2)
    if berubah.sum() * c.ha < 1:
        raise SystemExit(f"Perubahan ke Lahan Terbangun {c.t0}-{c.t1} hampir tidak ada "
                         f"({berubah.sum() * c.ha:.1f} ha); model tidak dapat dikalibrasi.")
    ip, ineg = np.flatnonzero(berubah.ravel()), np.flatnonzero((kandidat & ~berubah).ravel())
    idx = np.concatenate([rng.choice(ip, min(SAMPEL_SKRINING, len(ip)), replace=False),
                          rng.choice(ineg, min(SAMPEL_SKRINING, len(ineg)), replace=False)])
    y = berubah.ravel()[idx]
    print(f"Kandidat {kandidat.sum() * c.ha:,.0f} ha; berubah ke Terbangun {berubah.sum() * c.ha:,.0f} ha", flush=True)

    elev, lereng = c.dem()
    ada_rbi = bool(c.ix_rbi())
    sumber_rbi = "RBI (unggahan)"

    def jarak_rbi(layer, remark=None):
        return c.jarak_m(c.bakar(c.rbi(layer, remark)))

    DAFTAR = [  # urutan = varian lengkap_tanpa_open_buildings di Draft/Proyeksi
        ("jarak_terbangun_m", lambda: c.jarak_m(a == 2), f"Peta klasifikasi {c.t0}"),
        ("prop_terbangun_510m", lambda: c.ketetanggaan(a == 2, c.px(JENDELA_M, True), valid), f"Peta klasifikasi {c.t0}"),
        ("kelas_asal_veg", lambda: (a == 3).astype("float32"), f"Peta klasifikasi {c.t0}"),
        ("lereng_deg", lambda: lereng, "DEM Copernicus GLO-30"),
        ("elevasi_m", lambda: elev, "DEM Copernicus GLO-30"),
    ]
    if ada_rbi:
        DAFTAR += [
            ("jarak_jalan_lokal_m", lambda: jarak_rbi("JALAN_LN_25K", JALAN_LOKAL), f"{sumber_rbi}: {', '.join(JALAN_LOKAL)}"),
            ("jarak_jalan_utama_m", lambda: jarak_rbi("JALAN_LN_25K", JALAN_UTAMA), f"{sumber_rbi}: {', '.join(JALAN_UTAMA)}"),
            ("jarak_pusat_kabkota_m", lambda: jarak_rbi("PEMERINTAHAN_PT_25K", PUSAT_KABKOTA), f"{sumber_rbi}: kantor bupati/wali kota/gubernur"),
            ("jarak_fasilitas_m", lambda: c.jarak_m(np.logical_or.reduce([c.bakar(c.rbi(n)) for n in FASILITAS])),
             f"{sumber_rbi}: pendidikan, rumah sakit, niaga, terminal"),
        ]
    lewat = [] if ada_rbi else ["Faktor jarak jalan, pusat kabupaten/kota, dan fasilitas umum tidak dipakai karena RBI tidak diunggah."]

    hasil, baris = {}, []
    for nama, buat, sumber in DAFTAR:
        x = buat().astype("float32")
        if not np.isfinite(x[kandidat]).any():
            lewat.append(f"{LABEL_FAKTOR[nama]}: objek tidak ditemukan di wilayah ini, faktor tidak dipakai.")
            continue
        x = np.round(x) if nama.endswith("_m") else np.round(x, 4)
        x[~valid] = np.nan
        hasil[nama] = x
        v = x.ravel()[idx]
        ok = np.isfinite(v)
        auc = roc_auc_score(y[ok], v[ok]) if ok.any() and v[ok].std() > 0 and 0 < y[ok].sum() < ok.sum() else np.nan
        baris.append({"faktor": nama, "label": LABEL_FAKTOR[nama], "sumber": sumber,
                      "median_berubah": np.nanmedian(v[y]), "median_tidak_berubah": np.nanmedian(v[~y]),
                      "AUC": auc, "kekuatan_AUC": abs(auc - 0.5) * 2,
                      "arah": "makin kecil makin mungkin berubah" if auc < 0.5 else "makin besar makin mungkin berubah"})
        print(f"  {nama:24s} AUC {auc:.3f}", flush=True)
    c.tulis_tif(c.proses / f"faktor_pendorong_{c.t0}.tif", np.stack(list(hasil.values())), nodata=np.nan,
                deskripsi=list(hasil), predictor=3)
    skr = pd.DataFrame(baris).set_index("faktor").sort_values("kekuatan_AUC", ascending=False)
    with pd.ExcelWriter(c.cek / "skrining_faktor.xlsx") as w:
        skr.round(3).to_excel(w, sheet_name="Skrining")
        pd.DataFrame({"keterangan": lewat + [
            "AUC satu faktor: 0,5 = tidak membedakan; kekuatan_AUC = |AUC - 0,5| x 2",
            f"Kandidat = Veg. Tertutup / Kelas 4 di peta {c.t0} (aturan terbangun permanen); berubah = Terbangun di {c.t1}"]}
        ).to_excel(w, sheet_name="Catatan", index=False)
    _json(c.out / "faktor.json", {"tahun": c.t0, "kandidat_ha": kandidat.sum() * c.ha,
                                  "berubah_ha": berubah.sum() * c.ha, "faktor": skr.reset_index().to_dict("records"),
                                  "catatan": lewat})


# =============================================================================
# BAGIAN 6: Tahap 2 — penghambat
# =============================================================================
def tahap_penghambat(c):
    a, b, _ = c.kalibrasi()
    valid = (a > 0) & (b > 0)
    _, lereng = c.dem()
    lereng_pct = np.tan(np.radians(np.nan_to_num(lereng))) * 100
    A, rt = c.c["rtrw_aturan"], c.rtrw()
    catatan = []

    sungai_area = c.bakar(c.rbi("SUNGAI_AR_25K"))
    LAPIS = {1: ("Badan air", (a == 1) | (b == 1) | sungai_area | c.bakar(c.rbi("DANAU_AR_25K")) | c.bakar(c.rbi("WADUK_AR_25K")),
                 "mutlak", "peta klasifikasi" + (" + RBI (sungai, danau, waduk)" if c.ix_rbi() else ""))}
    if rt is not None and A["lindung"]:
        LAPIS[2] = ("Kawasan lindung dan RTH (RTRW)", c.bakar(rt[cocok(rt, A["lindung"])]), "mutlak", "RTRW (unggahan)")
    else:
        catatan.append("Kawasan lindung RTRW tidak dipakai (RTRW tidak diunggah atau nilai kawasan lindung belum dipilih).")
    pantai = c.rbi("GARISPANTAI_LN_25K")
    if pantai is not None:
        LAPIS[4] = (f"Sempadan pantai {SEMPADAN_PANTAI_M} m", c.jarak_m(c.bakar(pantai)) <= SEMPADAN_PANTAI_M, "mutlak",
                    "RBI garis pantai (Perpres 51/2016)")
    elif c.ix_rbi():
        catatan.append("Garis pantai tidak ada di RBI wilayah ini; sempadan pantai tidak dipakai.")
    garis = {j: c.bakar(c.rbi("SUNGAI_LN_25K", [j])) for j in SUNGAI}
    if sungai_area.any() or any(m.any() for m in garis.values()):
        if rt is not None and A["perkotaan"]:
            kota, sk = c.bakar(rt[cocok(rt, A["perkotaan"])]), "perkotaan menurut RTRW"
        else:
            kota = c.ketetanggaan(b == 2, c.px(JENDELA_M, True), valid) >= PROKSI_KOTA
            sk = f"perkotaan = proporsi terbangun {c.t1} >= {PROKSI_KOTA:.0%} (RTRW perkotaan tidak tersedia)"
        sungai = np.zeros(c.shape, bool)
        for j in SUNGAI:
            d = c.jarak_m(garis[j] | sungai_area) if j == "Sungai" else c.jarak_m(garis[j])
            sungai |= np.where(kota, d <= SEMPADAN_SUNGAI_M["perkotaan"][j], d <= SEMPADAN_SUNGAI_M["luar_perkotaan"][j])
        LAPIS[8] = ("Sempadan sungai", sungai, "mutlak", f"RBI sungai, PP 38/2011 (10/15 m perkotaan, 50 m luar perkotaan; {sk})")
    else:
        catatan.append("Sempadan pantai dan sungai tidak dipakai karena RBI tidak diunggah." if not c.ix_rbi()
                       else "Sungai tidak ada di RBI wilayah ini; sempadan sungai tidak dipakai.")
    LAPIS[16] = (f"Lereng >= {LERENG_MAKS_PERSEN}%", lereng_pct >= LERENG_MAKS_PERSEN, "mutlak", "DEM (Keppres 32/1990)")
    lp2b = c.lp2b()
    if lp2b is not None and lp2b.any():
        LAPIS[32] = ("LP2B", lp2b, "skenario LP2B_dilindungi", "LP2B (unggahan)")
        label_lp2b = "LP2B"
        if rt is not None and A["kp2b"]:
            catatan.append("Skenario LP2B_dilindungi memakai LP2B unggahan; nilai KP2B pada RTRW tidak dipakai.")
    elif rt is not None and A["kp2b"]:
        LAPIS[32] = ("KP2B (RTRW)", c.bakar(rt[cocok(rt, A["kp2b"])]), "skenario LP2B_dilindungi", "RTRW (unggahan)")
        label_lp2b = "KP2B"
    else:
        label_lp2b = None
        catatan.append("LP2B tidak tersedia (LP2B tidak diunggah dan KP2B RTRW tidak dipilih); skenario LP2B_dilindungi tidak dibuat.")
    lbs = c.lbs()
    if lbs is not None:
        LAPIS[64] = ("LBS", lbs, "acuan rekap (bukan penghambat)", c.p.cfg.get("lbs_sumber") or "LBS proyek")

    kode = np.zeros(c.shape, "uint8")
    for bit, (_, m, _, _) in LAPIS.items():
        kode |= (m * bit).astype("uint8")
    mutlak, kp2b, lbs_m = (kode & 31) > 0, (kode & 32) > 0, (kode & 64) > 0
    out = np.stack([np.where(valid, kode, 255), np.where(valid, mutlak, 255),
                    np.where(valid, kp2b, 255), np.where(valid, lbs_m, 255)]).astype("uint8")
    c.tulis_tif(c.cek / "penghambat.tif", out, nodata=255, deskripsi=["kode_bit", "mutlak", "kp2b", "lbs"])

    kandidat = valid & np.isin(a, KELAS_ASAL)
    jadi = kandidat & (b == 2)
    semua = {**{str(bit): v for bit, v in LAPIS.items()},
             "M": ("SEMUA PENGHAMBAT MUTLAK", mutlak, "mutlak", "")}
    baris = []
    for k, (nama, m, jenis, sumber) in semua.items():
        m = m & valid
        baris.append({"kode": k, "penghambat": nama, "jenis": jenis, "sumber": sumber, "luas_ha": m.sum() * c.ha,
                      "pct_wilayah": m.sum() / max(valid.sum(), 1) * 100,
                      "kandidat_terkunci_ha": (m & kandidat).sum() * c.ha,
                      "pct_kandidat_terkunci": (m & kandidat).sum() / max(kandidat.sum(), 1) * 100,
                      "jadi_terbangun_kalibrasi_ha": (m & jadi).sum() * c.ha,
                      "pct_dari_perubahan": (m & jadi).sum() / max(jadi.sum(), 1) * 100})
    rk = pd.DataFrame(baris)
    with pd.ExcelWriter(c.hasil / "rekap_penghambat.xlsx") as w:
        rk.drop(columns="kode").round(1).to_excel(w, sheet_name="Rekap", index=False)
        pd.DataFrame({"keterangan": catatan + [
            "Kode bit penghambat.tif band 1: 1 badan air, 2 kawasan lindung RTRW, 4 sempadan pantai, 8 sempadan sungai, "
            "16 lereng curam, 32 LP2B (unggahan) atau KP2B RTRW, 64 LBS (acuan rekap, bukan penghambat); kode = jumlah bit; "
            "255 = di luar wilayah",
            f"jadi_terbangun_kalibrasi = perubahan ke Terbangun {c.t0}-{c.t1} yang berada di dalam penghambat "
            "(RTRW/LBS disusun belakangan: belum tentu pelanggaran pada saat terjadi)"]}).to_excel(w, sheet_name="Catatan", index=False)
    _json(c.out / "penghambat.json", {"lapis": rk.to_dict("records"), "catatan": catatan,
                                      "ada_kp2b": bool(kp2b.any()), "ada_lbs": bool(lbs_m.any()),
                                      "label_lp2b": label_lp2b})
    print(rk[["penghambat", "luas_ha", "pct_kandidat_terkunci"]].round(1).to_string(index=False), flush=True)


# =============================================================================
# BAGIAN 7: Tahap 3 — model (Markov + logistik/ANN) + uji blok spasial
# =============================================================================
def _latih(X, y, s, fitur, algoritma):
    from sklearn.linear_model import LogisticRegression
    from sklearn.neural_network import MLPClassifier
    from sklearn.preprocessing import StandardScaler
    from sklearn.pipeline import make_pipeline
    inti = LogisticRegression(max_iter=2000) if algoritma == "logistik" else MLPClassifier(**ANN_PARAM)
    M = make_pipeline(StandardScaler(), inti)
    M.fit(np.column_stack([X[f][s] for f in fitur]), y[s])
    return M


def _peluang(M, X, fitur, n):
    out = np.empty(n, "float32")
    for i in range(0, n, 2_000_000):
        out[i:i + 2_000_000] = M.predict_proba(np.column_stack([X[f][i:i + 2_000_000] for f in fitur]))[:, 1]
    return out


def tabel_koefisien(M, fitur):
    """= Draft/Proyeksi umum.tabel_koefisien: b terstandar, b asli (per satuan faktor setelah transformasi)."""
    sc, lr = M[0], M[-1]
    b_std = lr.coef_[0]
    b_asli = b_std / sc.scale_
    baris = []
    for f, bs, ba, sd in zip(fitur, b_std, b_asli, sc.scale_):
        if f.endswith("_m") and f != "elevasi_m":
            satuan, contoh = "ln(1 + meter)", f"jarak 2x lebih jauh -> odds x {2 ** ba:.2f}"
        elif f == "elevasi_m":
            satuan, contoh = "meter", f"+100 m -> odds x {np.exp(ba * 100):.2f}"
        elif f == "lereng_deg":
            satuan, contoh = "derajat", f"+5 derajat -> odds x {np.exp(ba * 5):.2f}"
        elif f == "kelas_asal_veg":
            satuan, contoh = "0/1 (1 = Veg. Tertutup)", f"Veg. Tertutup vs Kelas 4 -> odds x {np.exp(ba):.2f}"
        else:
            satuan, contoh = "proporsi 0-1", f"+0,10 -> odds x {np.exp(ba * 0.1):.2f}"
        baris.append({"faktor": f, "label": LABEL_FAKTOR.get(f, f), "satuan_dalam_model": satuan, "b_asli": ba,
                      "SD_faktor": sd, "b_terstandar": bs, "odds_ratio_per_1_SD": np.exp(bs),
                      "porsi_relatif_abs_b": abs(bs) / np.abs(b_std).sum(), "contoh_pengaruh": contoh})
    return pd.DataFrame(baris).set_index("faktor").sort_values("b_terstandar", key=np.abs, ascending=False)


def tahap_model(c):
    import joblib
    from sklearn.metrics import roc_auc_score
    rng = np.random.default_rng(SEED)
    H, W, ha = c.H, c.W, c.ha
    BLOK, SEL = c.px(BLOK_M), c.px(SEL_M)
    a, b, _ = c.kalibrasi()
    valid = (a > 0) & (b > 0)
    mutlak = c.baca(c.cek / "penghambat.tif", 2) == 1
    kand = valid & np.isin(a, KELAS_ASAL)
    idx = np.flatnonzero(kand.ravel())
    y = b.ravel()[idx] == 2
    asal = a.ravel()[idx]
    boleh = ~mutlak.ravel()[idx]
    if y.sum() < 20:
        raise SystemExit(f"Perubahan ke Lahan Terbangun hanya {y.sum() * ha:.1f} ha; terlalu sedikit untuk melatih model.")

    nbr, nbc = -(-H // BLOK), -(-W // BLOK)
    blok_latih = rng.random(nbr * nbc) < PORSI_LATIH
    rr, cc = np.divmod(idx, W)
    latih = blok_latih[(rr // BLOK) * nbc + (cc // BLOK)]
    uji = ~latih
    sel = (rr // SEL) * (-(-W // SEL)) + (cc // SEL)

    with rasterio.open(c.proses / f"faktor_pendorong_{c.t0}.tif") as ds:
        FITUR = list(ds.descriptions)
        X = {}
        for i, f in enumerate(FITUR, 1):
            v = ds.read(i).ravel()[idx].astype("float32")
            v[~np.isfinite(v)] = np.nanmedian(v) if np.isfinite(v).any() else 0     # celah DEM dsb.
            X[f] = transformasi(f, v)
    VARIAN = {"jarak_saja": ["jarak_terbangun_m"], "lengkap": FITUR}
    UJI = [("jarak_saja", "logistik"), ("lengkap", "logistik")] + [("lengkap", al) for al in c.c["algoritma"] if al != "logistik"]
    print(f"Kandidat {len(idx) * ha:,.0f} ha; berubah {y.sum() * ha:,.0f} ha; blok latih {latih.mean() * 100:.0f}% piksel; "
          f"faktor: {', '.join(FITUR)}", flush=True)

    unit_px, nama_unit = c.unit_wilayah()
    unit = unit_px.ravel()[idx]
    jatah, perm = {}, []
    for k in np.unique(unit):
        for cl in KELAS_ASAL:
            m = (unit == k) & (asal == cl)
            laju = y[m & latih].sum() / max((m & latih).sum(), 1)
            jatah[(k, cl)] = int(round(laju * (m & uji).sum()))
            perm.append({"wilayah": nama_unit.get(k, "-"), "kelas_asal": SINGKAT[cl], "laju_blok_latih": laju,
                         "jatah_blok_uji_ha": jatah[(k, cl)] * ha, "nyata_blok_uji_ha": y[m & uji].sum() * ha})
    perm = pd.DataFrame(perm)
    ada_uji = uji.any() and y[uji].any() and (~y[uji]).any()

    gb = (np.arange(H)[:, None] // BLOK) * nbc + (np.arange(W)[None, :] // BLOK)
    uji_px = valid & ~blok_latih[gb]
    act = np.where(np.isin(a, KELAS_ASAL) & (b == 2), 2, a)
    a_u, act_u = a[uji_px], act[uji_px]
    del gb, act
    peta_idx_u = np.searchsorted(np.flatnonzero(uji_px.ravel()), idx[uji])

    def alokasi(skor):
        sim = np.zeros(len(idx), bool)
        for (k, cl), jt in jatah.items():
            calon = np.flatnonzero(uji & (unit == k) & (asal == cl) & boleh)
            n = min(jt, len(calon))
            if n > 0:
                sim[calon[np.argpartition(-skor[calon], n - 1)[:n]]] = True
        return sim

    def kappa_simulasi(sim_u):
        K = [1, 2, 3, 4]
        p0, pe = (sim_u == act_u).mean(), 0.0
        for j in K:
            m = a_u == j
            if m.any():
                pe += m.mean() * (np.bincount(sim_u[m], minlength=5)[K] / m.sum() *
                                  np.bincount(act_u[m], minlength=5)[K] / m.sum()).sum()
        return (p0 - pe) / (1 - pe)

    def nilai(nama, sim, skor=None):
        s, o = sim[uji], y[uji]
        hit, miss, fa = (s & o).sum(), (~s & o).sum(), (s & ~o).sum()
        sim_u = a_u.copy()
        sim_u[peta_idx_u[s]] = 2
        ns = np.bincount(sel[uji], weights=s, minlength=sel.max() + 1)
        no = np.bincount(sel[uji], weights=o, minlength=sel.max() + 1)
        ada = np.bincount(sel[uji], minlength=sel.max() + 1) > 0
        return {"model": nama, "AUC": roc_auc_score(o, skor[uji]) if skor is not None else np.nan,
                "tebakan_ha": s.sum() * ha, "nyata_ha": o.sum() * ha, "benar_ha": hit * ha,
                "FoM": hit / max(hit + miss + fa, 1), "PA": hit / max(hit + miss, 1), "UA": hit / max(hit + fa, 1),
                "Kappa_simulasi": kappa_simulasi(sim_u),
                "r_sel_1km": np.corrcoef(ns[ada], no[ada])[0, 1] if ns[ada].std() > 0 and no[ada].std() > 0 else np.nan,
                "MAE_sel_1km_ha": np.abs(ns[ada] - no[ada]).mean() * ha}

    def sampel(mask):
        p_, n_ = np.flatnonzero(mask & y), np.flatnonzero(mask & ~y)
        return np.concatenate([rng.choice(p_, min(SAMPEL_LATIH[0], len(p_)), replace=False),
                               rng.choice(n_, min(SAMPEL_LATIH[1], len(n_)), replace=False)])

    def kepentingan(M, fitur):
        s = rng.choice(np.flatnonzero(uji), min(SAMPEL_PENTING, uji.sum()), replace=False)
        Xs = np.column_stack([X[f][s] for f in fitur])
        dasar = roc_auc_score(y[s], M.predict_proba(Xs)[:, 1])
        out = {}
        for j, f in enumerate(fitur):
            turun = []
            for _ in range(3):
                Xp = Xs.copy()
                Xp[:, j] = rng.permutation(Xp[:, j])
                turun.append(dasar - roc_auc_score(y[s], M.predict_proba(Xp)[:, 1]))
            out[f] = np.mean(turun)
        return out

    hasil, penting = [], {}
    if ada_uji:
        hasil.append(nilai("Pembanding: tanpa perubahan", np.zeros(len(idx), bool)))
        acak = rng.random(len(idx)).astype("float32")
        hasil.append(nilai("Pembanding: lokasi acak", alokasi(acak), acak))
        for varian, alg in UJI:
            fitur = VARIAN[varian]
            M = _latih(X, y, sampel(latih), fitur, alg)
            pr = _peluang(M, X, fitur, len(idx))
            nama = ("Hanya jarak ke terbangun" if varian == "jarak_saja" else "Model lengkap") + f" | {ALGORITMA[alg]}"
            hasil.append(nilai(nama, alokasi(pr), pr) | {"varian": varian, "algoritma": alg})
            if varian == "lengkap" and (y[uji].sum() and (~y[uji]).sum()):
                penting[alg] = kepentingan(M, fitur)
            print(f"  {nama:48s} AUC {hasil[-1]['AUC']:.3f}  FoM {hasil[-1]['FoM']:.3f}  "
                  f"Ksim {hasil[-1]['Kappa_simulasi']:.3f}", flush=True)
    uji_df = pd.DataFrame(hasil)

    # model akhir (seluruh wilayah) -> model, koefisien, peta kesesuaian
    ko = None
    for alg in c.c["algoritma"]:
        M = _latih(X, y, sampel(np.ones(len(idx), bool)), FITUR, alg)
        joblib.dump({"model": M, "fitur": FITUR, "algoritma": alg, "tahun_faktor": c.t0}, c.proses / f"model_{alg}.joblib")
        if alg == "logistik":
            ko = tabel_koefisien(M, FITUR)
        ks = np.full(H * W, 255, "uint8")
        ks[idx] = np.clip(np.round(_peluang(M, X, FITUR, len(idx)) * 100), 0, 100).astype("uint8")
        c.tulis_tif(c.cek / f"kesesuaian_terbangun_{alg}.tif", ks.reshape(H, W), nodata=255,
                    deskripsi=["peluang_jadi_terbangun_x100"])
    laju = pd.DataFrame([{"wilayah": nama_unit.get(k, "-"), "kelas_asal": SINGKAT[cl],
                          "laju_per_periode": y[(unit == k) & (asal == cl)].sum() / max(((unit == k) & (asal == cl)).sum(), 1),
                          "luas_kelas_asal_ha": ((unit == k) & (asal == cl)).sum() * ha,
                          "jadi_terbangun_ha": y[(unit == k) & (asal == cl)].sum() * ha}
                         for k in np.unique(unit) for cl in KELAS_ASAL])
    penting_df = pd.DataFrame(penting).rename(columns=ALGORITMA)
    catatan = [
        f"Periode kalibrasi {c.t0}-{c.t1} ({c.t1 - c.t0} tahun); hanya Veg. Tertutup / Kelas 4 -> Terbangun yang dimodelkan; "
        "Terbangun permanen",
        f"Uji: blok spasial {BLOK_M / 1000:.0f} km, {PORSI_LATIH:.0%} blok untuk belajar; ukuran dihitung hanya di blok ujian "
        "(satu pengundian blok, acak tetap 42)",
        "Jatah luas blok ujian = laju Markov blok latih x luas kelas asal di blok ujian (per wilayah)",
        "FoM = benar / (benar + terlewat + salah alarm); Kappa simulasi (van Vliet 2011): 0 = setara tanpa perubahan",
        "Peluang model tidak terkalibrasi (sampel latih tidak seimbang); yang dipakai hanya urutan (ranking) untuk alokasi",
    ] + ([] if ada_uji else ["Blok ujian tidak memuat perubahan (wilayah terlalu kecil); uji tidak dapat dihitung"])
    with pd.ExcelWriter(c.hasil / "uji_model.xlsx") as w:
        uji_df.round(3).to_excel(w, sheet_name="Uji_Model", index=False)
        perm.round(4).to_excel(w, sheet_name="Permintaan_Markov_Uji", index=False)
        laju.round(4).to_excel(w, sheet_name="Laju_Markov", index=False)
        if ko is not None:
            ko.round(3).to_excel(w, sheet_name="Koefisien_logistik_akhir")
        if len(penting_df):
            penting_df.round(4).to_excel(w, sheet_name="Permutation_Importance")
        pd.DataFrame({"keterangan": catatan}).to_excel(w, sheet_name="Catatan", index=False)
    sj = perm[["jatah_blok_uji_ha", "nyata_blok_uji_ha"]].sum()
    _json(c.out / "model.json", {
        "uji": uji_df.to_dict("records"), "laju": laju.to_dict("records"),
        "selisih_jumlah_pct": (sj.jatah_blok_uji_ha / sj.nyata_blok_uji_ha - 1) * 100 if sj.nyata_blok_uji_ha else None,
        "koefisien": ko.reset_index().to_dict("records") if ko is not None else [],
        "kepentingan": {ALGORITMA[k]: v for k, v in penting.items()}, "fitur": FITUR,
        "label_faktor": {f: LABEL_FAKTOR.get(f, f) for f in FITUR}, "catatan": catatan})


# =============================================================================
# BAGIAN 8: Tahap 4 — proyeksi skenario + rekap
# =============================================================================
def tahap_proyeksi(c):
    import joblib, geopandas as gpd
    from rasterio.features import rasterize
    H, W, ha = c.H, c.W, c.ha
    a, b, _ = c.kalibrasi()
    valid = (a > 0) & (b > 0)
    peta_awal = np.where(valid, b, 0).astype("uint8")
    P = c.cek / "penghambat.tif"
    LAR = {"mutlak": c.baca(P, 2) == 1, "kp2b": c.baca(P, 3) == 1, "lbs": c.baca(P, 4) == 1}
    SKENARIO = {"BAU": ["mutlak"]}
    if LAR["kp2b"].any():
        SKENARIO["LP2B_dilindungi"] = ["mutlak", "kp2b"]
    unit_px, nama_unit = c.unit_wilayah()
    UNIT = list(np.unique(unit_px[valid]))
    laju = {(k, cl): ((a == cl) & (b == 2) & valid & (unit_px == k)).sum() / max(((a == cl) & valid & (unit_px == k)).sum(), 1)
            for k in UNIT for cl in KELAS_ASAL}
    fk = c.c["faktor_koreksi"] or 1.0               # koreksi luas dari titik cek (1 = laju peta apa adanya)
    if fk != 1:
        print(f"  laju Markov dikali faktor koreksi luas {fk:.3f}", flush=True)

    with rasterio.open(c.proses / f"faktor_pendorong_{c.t0}.tif") as ds:
        STATIS = {d: ds.read(i + 1) for i, d in enumerate(ds.descriptions)}
    jalan_baru = bool(c.c.get("rbi_proyeksi"))
    _jl = {}

    def jarak_jalan(jenis, proyeksi):
        if (jenis, proyeksi) not in _jl:
            _jl[(jenis, proyeksi)] = c.jarak_m(c.bakar(c.rbi("JALAN_LN_25K", JALAN_UTAMA if jenis == "utama" else JALAN_LOKAL,
                                                            proyeksi=proyeksi)))
        return _jl[(jenis, proyeksi)]

    def faktor(nama, peta, jalan_lokal_baru):
        if nama == "jarak_terbangun_m":
            return c.jarak_m(peta == 2)
        if nama == "prop_terbangun_510m":
            return c.ketetanggaan(peta == 2, c.px(JENDELA_M, True), valid)
        if nama == "kelas_asal_veg":
            return (peta == 3).astype("float32")
        if jalan_baru and nama in ("jarak_jalan_lokal_m", "jarak_jalan_utama_m"):
            j = jarak_jalan("lokal" if "lokal" in nama else "utama", jalan_lokal_baru if "lokal" in nama else True)
            if np.isfinite(j).any():
                return j
        return STATIS[nama]

    def langkah(M, FITUR, peta, larangan, jalan_lokal_baru=True):
        idx = np.flatnonzero((valid & np.isin(peta, KELAS_ASAL)).ravel())
        Xm = {}
        for f in FITUR:
            v = faktor(f, peta, jalan_lokal_baru).ravel()[idx].astype("float32")
            v[~np.isfinite(v)] = np.nanmedian(v) if np.isfinite(v).any() else 0
            Xm[f] = transformasi(f, v)
        p = _peluang(M, Xm, FITUR, len(idx))
        baru = peta.ravel().copy()
        asal, boleh, unit = baru[idx], ~larangan.ravel()[idx], unit_px.ravel()[idx]
        catat = []
        for (k, cl), lj in laju.items():
            jatah = int(round(lj * fk * ((peta == cl) & (unit_px == k)).sum()))
            calon = np.flatnonzero((unit == k) & (asal == cl) & boleh)
            n = min(jatah, len(calon))
            if n > 0:
                baru[idx[calon[np.argpartition(-p[calon], n - 1)[:n]]]] = 2
            catat.append({"wilayah": nama_unit[k], "kelas_asal": SINGKAT[cl], "laju_peta_per_periode": lj,
                          "faktor_koreksi": fk, "laju_per_periode": lj * fk, "jatah_ha": jatah * ha,
                          "teralokasi_ha": n * ha, "calon_tersedia_ha": len(calon) * ha})
        return baru.reshape(peta.shape), catat

    warna = {0: (0, 0, 0, 0), **{k: (*(int(v[i:i + 2], 16) for i in (1, 3, 5)), 255) for k, v in WARNA.items()}}
    kp2b, lbs = LAR["kp2b"], LAR["lbs"]          # kp2b = lapisan skenario LP2B (LP2B unggahan atau KP2B RTRW)
    ada_kp2b, ada_lbs = kp2b.any(), lbs.any()
    f_ph = c.out / "penghambat.json"
    label_lp2b = (json.loads(f_ph.read_text(encoding="utf-8")).get("label_lp2b") if f_ph.exists() else None) or "KP2B"
    # desa & kecamatan dari RBI (bila ada); bila tidak, dari batas desa BIG yang dipilih di langkah 2
    desa = c.rbi("ADMINISTRASIDESA_AR")
    if desa is None and (c.p.folder / "batas_desa.gpkg").exists():
        desa = gpd.read_file(c.p.folder / "batas_desa.gpkg").to_crs(c.crs)
    batas = gpd.read_file(c.p.batas).to_crs(c.crs)
    if desa is not None:
        desa = desa[desa.intersects(batas.union_all())].reset_index(drop=True)
        def kol(nama, cadangan):
            k = _kolom(desa, *nama)
            return desa[k].fillna("").astype(str).str.strip().values if k else np.array(cadangan, dtype=object)
        info_desa = pd.DataFrame({"kabkota": kol(KOLOM_KAB, [""] * len(desa)), "kecamatan": kol(KOLOM_KEC, [""] * len(desa)),
                                  "desa": kol(KOLOM_DESA, [f"Desa {i + 1}" for i in range(len(desa))])})
        id_desa = rasterize(((g, i + 1) for i, g in enumerate(desa.geometry)), (H, W), transform=c.tr, dtype="uint16")
    rek = lambda ids, n, m: np.bincount(ids[m], minlength=n + 1)[1:n + 1] * ha

    RINGKAS, TAHUN_JADI = {}, {}
    # hasil lama dibuang dulu: skenario/algoritma yang tidak dijalankan lagi (mis. LBS_dilindungi yang dihapus,
    # ANN yang tidak dicentang) jangan sampai tetap terbaca dashboard sebagai hasil terbaru
    for pola in ("proyeksi_*_*_*.tif*", "tahun_jadi_terbangun_*.tif*", "rekap_proyeksi_*.xlsx"):
        for f in c.hasil.glob(pola):
            f.unlink(missing_ok=True)
    for ALG in c.c["algoritma"]:
        pk = joblib.load(c.proses / f"model_{ALG}.joblib")
        M, FITUR = pk["model"], pk["fitur"]
        hasil, jatah_log, tahun_jadi = {}, [], {}
        for sk, lapis in SKENARIO.items():
            larangan = np.logical_or.reduce([LAR[l] for l in lapis])
            peta, tj = peta_awal, np.zeros((H, W), "uint16")
            for th in c.tahun:
                baru, catat = langkah(M, FITUR, peta, larangan)
                tj[(baru == 2) & (peta != 2)] = th
                hasil[(sk, th)] = baru
                c.tulis_tif(c.hasil / f"proyeksi_{ALG}_{sk}_{th}.tif", baru.astype("uint8"), nodata=0,
                            deskripsi=["kelas"], warna=warna)
                jatah_log += [{"skenario": sk, "tahun": th, **x} for x in catat]
                print(f"  {ALG:8s} {sk:16s} {th}: terbangun baru {((baru == 2) & (peta != 2)).sum() * ha:,.0f} ha", flush=True)
                peta = baru
            tahun_jadi[sk] = tj
            c.tulis_tif(c.hasil / f"tahun_jadi_terbangun_{ALG}_{sk}.tif", tj, nodata=0, deskripsi=["tahun_jadi_terbangun"])
        TAHUN_JADI[ALG] = tahun_jadi

        sens = None
        if jalan_baru and "jarak_jalan_lokal_m" in FITUR:
            u, _ = langkah(M, FITUR, peta_awal, LAR["mutlak"], jalan_lokal_baru=False)
            bu, bj = (hasil[("BAU", c.tahun[0])] == 2) & (peta_awal != 2), (u == 2) & (peta_awal != 2)
            sens = {"pembanding": f"jalan lokal RBI kalibrasi vs RBI terbaru (BAU {c.tahun[0]})",
                    "terbangun_baru_utama_ha": bu.sum() * ha, "terbangun_baru_uji_ha": bj.sum() * ha,
                    "lokasi_sama_ha": (bu & bj).sum() * ha, "pct_lokasi_sama": (bu & bj).sum() / max(bu.sum(), 1) * 100}

        # ---- rekap ----
        luas = {f"{c.t0} (peta)": a, f"{c.t1} (peta)": peta_awal}
        luas.update({f"{th} {sk}": hasil[(sk, th)] for sk in SKENARIO for th in c.tahun})
        luas_kelas = pd.DataFrame({k: {KELAS[cl]: ((v == cl) & valid).sum() * ha for cl in KELAS} for k, v in luas.items()}).T
        af, per_w, per_desa, kec = [], {}, {}, {}
        for sk in SKENARIO:
            awal = peta_awal
            for i, th in enumerate(c.tahun):
                baru = (hasil[(sk, th)] == 2) & (awal != 2)
                af.append({"skenario": sk, "tahun": th, "periode": f"{c.t1 if i == 0 else c.tahun[i - 1]}-{th}",
                           "terbangun_baru_ha": baru.sum() * ha,
                           "di_LP2B_ha": (baru & kp2b).sum() * ha if ada_kp2b else None,
                           "di_LBS_ha": (baru & lbs).sum() * ha if ada_lbs else None,
                           "terbangun_total_ha": ((hasil[(sk, th)] == 2) & valid).sum() * ha})
                awal = hasil[(sk, th)]
            total = tahun_jadi[sk] > 0
            n = max(nama_unit)
            d = {f"terbangun_{c.t1}_ha": rek(unit_px, n, valid & (peta_awal == 2)),
                 **{f"baru_{th}_ha": rek(unit_px, n, tahun_jadi[sk] == th) for th in c.tahun}}
            if ada_kp2b:
                d["baru_di_LP2B_ha"] = rek(unit_px, n, total & kp2b)
                d["LP2B_ha"] = rek(unit_px, n, valid & kp2b)
            if ada_lbs:
                d["baru_di_LBS_ha"] = rek(unit_px, n, total & lbs)
                d["LBS_ha"] = rek(unit_px, n, valid & lbs)
            w = pd.DataFrame(d, index=[nama_unit[k] for k in range(1, n + 1)])
            w.loc["Seluruh wilayah"] = w.sum()
            if ada_lbs:
                w["pct_LBS_terancam"] = w["baru_di_LBS_ha"] / w["LBS_ha"].replace(0, np.nan) * 100
            per_w[sk] = w
            if desa is not None:
                nd = len(desa)
                dd = info_desa.assign(luas_ha=rek(id_desa, nd, valid),
                                      **{f"terbangun_{c.t1}_ha": rek(id_desa, nd, valid & (peta_awal == 2))},
                                      **{f"baru_{th}_ha": rek(id_desa, nd, tahun_jadi[sk] == th) for th in c.tahun},
                                      baru_total_ha=rek(id_desa, nd, total))
                if ada_kp2b:
                    dd["baru_di_LP2B_ha"] = rek(id_desa, nd, total & kp2b)
                if ada_lbs:
                    dd["baru_di_LBS_ha"] = rek(id_desa, nd, total & lbs)
                    dd["LBS_ha"] = rek(id_desa, nd, valid & lbs)
                urut = "baru_di_LBS_ha" if ada_lbs else "baru_total_ha"
                per_desa[sk] = dd[dd.luas_ha > 0].sort_values(urut, ascending=False)
                kec[sk] = per_desa[sk].groupby(["kabkota", "kecamatan"]).sum(numeric_only=True).sort_values(urut, ascending=False)
        af = pd.DataFrame(af)
        jl = pd.DataFrame(jatah_log)
        catatan = [
            f"Model: {ALGORITMA[ALG]} dengan faktor {', '.join(FITUR)} (dilatih pada kondisi {c.t0})",
            f"Laju Markov per periode {c.t1 - c.t0} tahun dari kalibrasi {c.t0}-{c.t1}, per wilayah; asumsi laju periode "
            "berikutnya sama; jatah tiap wilayah dialokasikan di dalam wilayah itu (satu langkah per periode)",
            (f"Koreksi luas: laju Markov peta x {fk:.3f}" + (f" ({c.c['faktor_koreksi_sumber']})" if c.c["faktor_koreksi_sumber"] else "")
             if fk != 1 else "Tanpa koreksi luas: laju dari peta perubahan apa adanya (cenderung batas atas bila peta "
                             "memuat perubahan palsu; lihat pembanding Open Buildings)"),
            "Faktor dinamis tiap langkah: jarak ke terbangun, proporsi terbangun sekitar, kelas asal"
            + ("; jalan dari RBI terbaru" if jalan_baru else ""),
            f"Skenario: BAU = penghambat mutlak; LP2B_dilindungi = + {'LP2B (unggahan)' if label_lp2b == 'LP2B' else 'KP2B RTRW'}; "
            "jatah luas sama",
            f"di_LP2B / di_LBS = lahan yang diproyeksikan jadi Terbangun di dalam {label_lp2b} / LBS = potensi alih fungsi",
            "Perubahan Veg. Tertutup <-> Kelas 4 tidak dimodelkan (kelas tetap)",
        ]
        with pd.ExcelWriter(c.hasil / f"rekap_proyeksi_{ALG}.xlsx") as wr:
            luas_kelas.round(0).to_excel(wr, sheet_name="Luas_Kelas_ha")
            af.round(1).to_excel(wr, sheet_name="Alih_Fungsi_Ringkas", index=False)
            for sk in SKENARIO:
                per_w[sk].round(1).to_excel(wr, sheet_name=f"Wilayah_{sk}"[:31])
                if sk in per_desa:
                    kec[sk].round(1).to_excel(wr, sheet_name=f"Kecamatan_{sk}"[:31])
                    per_desa[sk].round(1).to_excel(wr, sheet_name=f"Desa_{sk}"[:31], index=False)
            jl.round(4).to_excel(wr, sheet_name="Jatah_Markov", index=False)
            if sens:
                pd.DataFrame([sens]).round(1).to_excel(wr, sheet_name="Sensitivitas_Jalan", index=False)
            pd.DataFrame({"keterangan": catatan}).to_excel(wr, sheet_name="Catatan", index=False)
        RINGKAS[ALG] = {
            "luas_kelas": {k: {str(cl): luas_kelas.loc[k, KELAS[cl]] for cl in KELAS} for k in luas_kelas.index},
            "alih_fungsi": af.to_dict("records"),
            "wilayah": {sk: per_w[sk].reset_index(names="wilayah").to_dict("records") for sk in SKENARIO},
            "desa": {sk: per_desa[sk].head(25).to_dict("records") for sk in per_desa},
            "kecamatan": {sk: kec[sk].head(15).reset_index().to_dict("records") for sk in kec},
            "jatah": jl.to_dict("records"), "sensitivitas": sens}
        print(af.round(0).to_string(index=False), flush=True)

    banding = None
    if len(TAHUN_JADI) > 1:
        a1, a2 = list(TAHUN_JADI)[:2]
        banding = [{"skenario": sk, "tahun": th, f"baru_{a1}_ha": (TAHUN_JADI[a1][sk] == th).sum() * ha,
                    f"baru_{a2}_ha": (TAHUN_JADI[a2][sk] == th).sum() * ha,
                    "pct_lokasi_sama": ((TAHUN_JADI[a1][sk] == th) & (TAHUN_JADI[a2][sk] == th)).sum()
                    / max((TAHUN_JADI[a1][sk] == th).sum(), 1) * 100} for sk in SKENARIO for th in c.tahun]
        pd.DataFrame(banding).round(1).to_excel(c.hasil / "banding_algoritma.xlsx", index=False)
    _json(c.out / "proyeksi.json", {"tahun_awal": c.t0, "tahun_akhir": c.t1, "tahun": c.tahun,
                                    "skenario": list(SKENARIO), "algoritma": c.c["algoritma"], "hasil": RINGKAS,
                                    "banding_algoritma": banding, "ada_desa": desa is not None,
                                    "ada_kp2b": bool(ada_kp2b), "ada_lbs": bool(ada_lbs), "label_lp2b": label_lp2b,
                                    "faktor_koreksi": fk if fk != 1 else None,
                                    "faktor_koreksi_sumber": c.c["faktor_koreksi_sumber"]})


# =============================================================================
# BAGIAN 9: Urutan tahap + status untuk dashboard
# =============================================================================
def _unduh_open_buildings(c, tahun, path):
    """Open Buildings Temporal building_presence (rata-rata 0-1) tiap tahun di grid peta proyek.
    Citra 0,5 m dicuplik di 2,5 m lalu dirata-rata ke grid (langsung dari 0,5 m melebihi memori GEE)."""
    import ee
    from concurrent.futures import ThreadPoolExecutor
    from rasterio.io import MemoryFile
    from rasterio.warp import transform_bounds
    from rasterio.transform import array_bounds
    if c.p.terbuka:
        raise RuntimeError("Open Buildings Temporal hanya tersedia di Google Earth Engine; "
                           "proyek ini memakai sumber data terbuka, jadi pembanding ini dilewati")
    project = (c.p.cfg.get("gee") or {}).get("project")
    if not project:
        f = Path(__file__).resolve().parents[1] / "pengaturan.yaml"
        project = (yaml.safe_load(f.read_text(encoding="utf-8")) or {}).get("gee_project") if f.exists() else None
    if not project:
        raise RuntimeError("ID project Earth Engine belum diatur (proyek.yaml atau pengaturan.yaml)")
    ee.Initialize(project=project, opt_url="https://earthengine-highvolume.googleapis.com")
    aoi = ee.Geometry.Rectangle(list(transform_bounds(c.crs, "EPSG:4326", *array_bounds(c.H, c.W, c.tr))))
    col = ee.ImageCollection(OB_KOLEKSI).filterBounds(aoi)
    if col.size().getInfo() == 0:
        raise RuntimeError("Open Buildings Temporal tidak mencakup wilayah ini")

    def satu(th):
        k = col.filterDate(f"{th}-01-01", f"{th}-12-31")
        im = k.mosaic().setDefaultProjection(k.first().projection()).reproject(k.first().projection().atScale(2.5))
        return im.select("building_presence").reduceResolution(ee.Reducer.mean(), maxPixels=64).rename(f"pres_{th}")

    img = ee.Image.cat([satu(t) for t in tahun]).unmask(-1).toFloat()
    arr = np.full((len(tahun), c.H, c.W), -1, "float32")
    gagal = []

    def ambil(rc):
        r0, c0 = rc
        h, w = min(OB_TILE, c.H - r0), min(OB_TILE, c.W - c0)
        req = {"expression": img, "fileFormat": "GEO_TIFF",
               "grid": {"dimensions": {"width": w, "height": h},
                        "affineTransform": {"scaleX": c.tr.a, "shearX": 0, "translateX": c.tr.c + c0 * c.tr.a,
                                            "shearY": 0, "scaleY": c.tr.e, "translateY": c.tr.f + r0 * c.tr.e},
                        "crsCode": c.crs.to_string()}}
        for i in range(4):
            try:
                with MemoryFile(ee.data.computePixels(req)) as m, m.open() as s:
                    arr[:, r0:r0 + h, c0:c0 + w] = s.read()
                return
            except Exception as e:                                   # noqa: BLE001 (pesan GEE beragam)
                print(f"  ulang tile {rc}: {str(e)[:150]}", flush=True)
                time.sleep(10 * (i + 1))
        gagal.append(rc)

    tiles = [(r, k) for r in range(0, c.H, OB_TILE) for k in range(0, c.W, OB_TILE)]
    print(f"  unduh Open Buildings {tahun}: {len(tiles)} tile", flush=True)
    with ThreadPoolExecutor(OB_PARALEL) as ex:
        list(ex.map(ambil, tiles))
    if gagal:
        raise RuntimeError(f"{len(gagal)} tile Open Buildings gagal diunduh; jalankan ulang proyeksi")
    c.tulis_tif(path, arr, nodata=-1, deskripsi=[f"pres_{t}" for t in tahun], predictor=3)


def _koma(x, d=1):
    return f"{x:.{d}f}".replace(".", ",")


def tahap_open_buildings(c):
    """Petunjuk otomatis apakah luas perubahan -> Terbangun di peta masuk akal, dibanding Open Buildings
    Temporal (independen dari klasifikasi, tetapi hanya mendeteksi bangunan). Tidak pernah menghentikan
    proyeksi: bila data/GEE tidak tersedia, alasannya dicatat di open_buildings.json."""
    out = {"tersedia": False, "tahun_awal": c.t0, "tahun_akhir": c.t1}
    try:
        if not OB_TAHUN[0] <= c.t0 < OB_TAHUN[1]:
            raise LookupError(f"Open Buildings Temporal hanya tersedia {OB_TAHUN[0]}-{OB_TAHUN[1]}; "
                              f"tahun awal kalibrasi {c.t0} di luar rentang itu")
        tb = min(c.t1, OB_TAHUN[1])
        f = c.proses / f"open_buildings_{c.t0}_{tb}.tif"
        if not f.exists():
            _unduh_open_buildings(c, [c.t0, tb], f)
        p0, p1 = c.baca(f, 1), c.baca(f, 2)
        a, b, _ = c.kalibrasi()
        valid = (a > 0) & (b > 0)
        ada = valid & (p0 >= 0) & (p1 >= 0)
        d = np.where(ada, p1 - p0, 0)
        ubah = valid & np.isin(a, KELAS_ASAL) & (b == 2)
        ob_baru = ada & (a != 2) & (d >= OB_AMBANG_BARU)
        skala = (c.t1 - c.t0) / (tb - c.t0)          # OB berhenti 2023 -> disetarakan ke periode kalibrasi
        unit_px, nama_unit = c.unit_wilayah()

        def angka(m):
            peta = (ubah & m).sum() * c.ha
            ob = (ob_baru & m).sum() * c.ha * skala
            return {"perubahan_peta_ha": peta, "bangunan_baru_ob_ha": ob,
                    "rasio_ob_peta": ob / peta if peta > 0 else None,
                    "pct_perubahan_peta_didukung_ob": (ubah & m & (d >= OB_AMBANG_DUKUNG)).sum() / max((ubah & m).sum(), 1) * 100,
                    "pct_bangunan_baru_ob_tertangkap_peta": (ob_baru & m & ubah).sum() / max((ob_baru & m).sum(), 1) * 100}

        semua = angka(np.ones(c.shape, bool))
        r = semua["rasio_ob_peta"]
        if r is None:
            tingkat, pesan = "info", "Peta tidak memuat perubahan menjadi lahan terbangun; perbandingan tidak dapat dihitung."
        elif r < 0.8:
            tingkat = "peringatan"
            pesan = (f"Bangunan baru menurut Open Buildings hanya sekitar {r * 100:.0f}% dari perubahan menjadi lahan terbangun "
                     f"di peta. Peta kemungkinan melebihkan perubahan sekitar {_koma(1 / max(r, 1e-6))} kali, sehingga luas proyeksi "
                     "cenderung batas atas. Ukur faktor koreksi luas dengan titik cek berlabel, lalu isi di pengaturan proyeksi.")
        elif r > 1.25:
            tingkat = "info"
            pesan = (f"Bangunan baru menurut Open Buildings sekitar {_koma(r)} kali perubahan di peta; peta mungkin melewatkan "
                     "sebagian perubahan. Open Buildings juga dapat menghitung pemadatan bangunan di lahan yang sudah terbangun.")
        else:
            tingkat, pesan = "ok", (f"Luas bangunan baru menurut Open Buildings sejalan dengan perubahan di peta "
                                    f"(sekitar {r * 100:.0f}%).")
        out.update(tersedia=True, tahun_ob=[c.t0, tb], disetarakan=skala != 1, cakupan_pct=ada[valid].mean() * 100,
                   tingkat=tingkat, pesan=pesan, **semua,
                   wilayah=[{"wilayah": nama_unit[k], **angka(unit_px == k)} for k in sorted(nama_unit) if k > 0],
                   catatan=[f"Bangunan baru = kenaikan building_presence ≥ {_koma(OB_AMBANG_BARU)} di luar lahan terbangun peta {c.t0}",
                            f"Didukung = piksel perubahan peta dengan kenaikan building_presence ≥ {_koma(OB_AMBANG_DUKUNG, 2)}",
                            "Open Buildings hanya mendeteksi bangunan (jalan, perkerasan, dan lahan yang baru dibuka tidak); "
                            "angka ini petunjuk, bukan pengganti titik cek berlabel"]
                   + ([f"Open Buildings berhenti {tb}; luas bangunan baru disetarakan ke periode {c.t0}-{c.t1} (×{_koma(skala, 2)})"]
                      if skala != 1 else []))
        print(f"  Open Buildings: peta {semua['perubahan_peta_ha']:,.0f} ha, OB {semua['bangunan_baru_ob_ha']:,.0f} ha "
              f"-> {pesan}", flush=True)
    except Exception as e:                                           # noqa: BLE001 (petunjuk saja, tidak boleh menggagalkan)
        out["alasan"] = str(e)[:400]
        print(f"  Open Buildings dilewati: {out['alasan']}", flush=True)
    _json(c.out / "open_buildings.json", out)


FUNGSI = {"faktor": tahap_faktor, "penghambat": tahap_penghambat, "model": tahap_model,
          "open_buildings": tahap_open_buildings, "proyeksi": tahap_proyeksi}


def ringkasan(p):
    """Semua ringkasan JSON + status (dibaca server)."""
    out = folder_keluaran(p)
    baca = lambda f: json.loads((out / f).read_text(encoding="utf-8")) if (out / f).exists() else None
    d = {k: baca(f"{k}.json") for k in ("faktor", "penghambat", "model", "open_buildings", "proyeksi")}
    d["status"] = baca("status_proyeksi.json")
    try:
        d["pengaturan"] = baca_pengaturan(p)
        d["pengaturan"]["tahun_proyeksi"] = tahun_proyeksi(d["pengaturan"])
    except ValueError as e:
        d["pengaturan"], d["galat_pengaturan"] = None, str(e)
    # peta klasifikasi diperbarui setelah proyeksi -> hasil proyeksi basi
    st = d["status"] or {}
    if st.get("selesai") and d["pengaturan"]:
        f = [p.output / "1_hasil" / f"klasifikasi_{t}.tif" for t in (d["pengaturan"]["tahun_awal"], d["pengaturan"]["tahun_akhir"])]
        d["basi"] = any(x.exists() and x.stat().st_mtime > st.get("waktu_mulai", 0) for x in f)
    return d


def jalankan_satu(folder, tahap):
    c = Ctx(folder)
    FUNGSI[tahap](c)


def jalankan(folder, tahap=None):
    p = Proyek(folder)
    c = baca_pengaturan(p)
    out = folder_keluaran(p)
    out.mkdir(parents=True, exist_ok=True)
    tahap = tahap or list(TAHAP)
    f_status, f_log = out / "status_proyeksi.json", out / "log_proyeksi.txt"
    s = {"mulai": time.strftime("%Y-%m-%d %H:%M:%S"), "waktu_mulai": time.time(), "selesai": False, "galat": None,
         "tahun_awal": c["tahun_awal"], "tahun_akhir": c["tahun_akhir"], "tahun": tahun_proyeksi(c),
         "tahap": {t: {"nama": TAHAP[t], "status": "menunggu", "detik": None} for t in tahap}}
    tulis = lambda: _json(f_status, s)
    tulis()
    env = os.environ | {"PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"}
    with open(f_log, "a", encoding="utf-8") as log:
        log.write(f"\n===== {s['mulai']}  tahap {tahap}  kalibrasi {c['tahun_awal']}-{c['tahun_akhir']} -> "
                  f"{tahun_proyeksi(c)} =====\n")
        for t in tahap:
            s["tahap"][t]["status"] = "berjalan"; tulis()
            print(f"[{t}] {TAHAP[t]} ...", flush=True)
            log.write(f"\n--- [{t}] {TAHAP[t]} ---\n"); log.flush()
            t0 = time.time()
            r = subprocess.run([sys.executable, __file__, str(p.folder), "--_satu", t],
                               stdout=log, stderr=subprocess.STDOUT, env=env)
            s["tahap"][t]["detik"] = round(time.time() - t0)
            if r.returncode:
                s["tahap"][t]["status"] = "gagal"
                s["galat"] = f"tahap {TAHAP[t].lower()} gagal (kode {r.returncode}); lihat log proyeksi"
                tulis()
                raise SystemExit(s["galat"])
            s["tahap"][t]["status"] = "selesai"; tulis()
            print(f"     selesai ({s['tahap'][t]['detik']} dtk)", flush=True)
    s["selesai"] = True
    tulis()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Proyeksi lahan terbangun untuk satu folder proyek dashboard")
    ap.add_argument("folder")
    ap.add_argument("--tahap", nargs="+", choices=list(TAHAP))
    ap.add_argument("--_satu", help=argparse.SUPPRESS)
    a = ap.parse_args()
    if a._satu:
        jalankan_satu(a.folder, a._satu)
    else:
        jalankan(a.folder, a.tahap)
