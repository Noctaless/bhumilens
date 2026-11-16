"""
=====================================================================================
KLASIFIKASI.PY — MENJALANKAN PIPELINE KLASIFIKASI (opsi gabungan / konsensus) UNTUK SATU PROYEK
=====================================================================================
Adaptor: script di Draft/Klasifikasi/src dipakai APA ADANYA (tidak diubah, tidak
disalin). Yang ditukar hanya modul `config`: config.py asli dibaca, dijalankan,
lalu alamat file (citra, DW, DEM, batas AoI, LBS, poligon uji, folder output)
diganti ke folder proyek. Script lain mengambil pengaturan lewat
`from config import *`, jadi otomatis memakai alamat proyek.

Metode sampel (otomatis, bisa dipaksa lewat "metode:" di proyek.yaml):
    gabungan  : bila proyek punya poligon digitasi dengan peran latih/uji -> sampel konsensus
                + poligon "latih"; akurasi HANYA dari poligon "uji"  (opsi utama project)
    konsensus : tanpa poligon digitasi -> sampel dari Dynamic World + LBS saja (tanpa akurasi)

Tahap yang dijalankan (masing-masing proses terpisah, berurutan):
    01c  sampel latih otomatis (konsensus DW + LBS, + poligon latih bila gabungan)
    02   latih Random Forest
    03   klasifikasi semua tahun + confidence + luas
    06   akurasi dari poligon uji (hanya bila proyek punya poligon_uji)

Hasil di <folder_proyek>/output/{1_hasil, 2_cek, 3_proses}, log di
output/log_klasifikasi.txt, kemajuan di output/status_klasifikasi.json (dibaca dashboard).

Pengaturan klasifikasi bisa diubah per proyek tanpa menyentuh Klasifikasi, lewat
bagian "klasifikasi" di proyek.yaml (nama variabel config.py, huruf besar), mis.:
    klasifikasi:
      N_POHON: 200
      SAMPEL_PER_KELAS: 3000

Cara pakai (dari folder Dashboard):
    jalankan.bat engine\\klasifikasi.py <folder_proyek>
    jalankan.bat engine\\klasifikasi.py <folder_proyek> --tahap 03 06     (tahap tertentu saja)
Lokasi folder Klasifikasi bisa diganti lewat variabel lingkungan KLASIFIKASI_SRC.
=====================================================================================
"""
import argparse, json, os, runpy, subprocess, sys, time, types
from pathlib import Path

sys.dont_write_bytecode = True        # jangan menulis __pycache__ ke folder Klasifikasi
sys.path.insert(0, str(Path(__file__).resolve().parent))
from proyek import Proyek

SRC = Path(os.environ.get("KLASIFIKASI_SRC",
                          Path(__file__).resolve().parents[2] / "Klasifikasi" / "src")).resolve()
TAHAP = {"01c": "01c_sampel_konsensus.py", "02": "02_latih_rf.py",
         "03": "03_klasifikasi.py", "06": "06_uji_poligon.py"}
NAMA_TAHAP = {"01c": "Penyusunan sampel latih (konsensus dan poligon latih)", "02": "Pelatihan model Random Forest",
              "03": "Klasifikasi dan perhitungan luas", "06": "Uji akurasi dengan poligon uji"}


# =============================================================================
# BAGIAN 1: Membuat modul config untuk proyek
# =============================================================================
def _lbs_kosong(p, g):
    """Proyek tanpa LBS: buat LBS 'kosong' (1 kotak kecil di luar grid) supaya 01c
    tetap jalan; kelas 4 lalu hanya diambil dari Dynamic World (lebih lemah untuk sawah)."""
    import geopandas as gpd
    from shapely.geometry import box
    f = p.output / "3_proses" / "lbs_kosong.gpkg"
    if not f.exists():
        x, y = g["x0"] - 5000, g["y0"] + 5000
        gpd.GeoDataFrame({"WADMKK": ["-"], "LUASHA": [0.0]}, geometry=[box(x, y, x + 10, y + 10)],
                         crs=g["crs"]).to_file(f, layer="lbs", driver="GPKG")
    return f, "lbs"


def metode(p):
    """'gabungan' bila poligon digitasi punya peran latih, selain itu 'konsensus'."""
    if p.cfg.get("metode"):
        return p.cfg["metode"]
    if p.poligon_uji and p.poligon_uji.exists():
        import geopandas as gpd
        g = gpd.read_file(p.poligon_uji, ignore_geometry=True)
        if "peran" in g.columns and (g.peran.astype(str).str.lower() == "latih").any():
            return "gabungan"
    return "konsensus"


def buat_config(p):
    os.environ["SUMBER_SAMPEL"] = sumber = metode(p)
    asli = SRC / "config.py"
    m = types.ModuleType("config")
    # __file__ palsu di folder proyek -> ROOT = folder proyek, DATA = proyek/data,
    # folder yang dibuat config asli saat dibaca ikut berada di proyek (bukan di Klasifikasi)
    m.__file__ = str(p.folder / "src" / "config.py")
    exec(compile(asli.read_text(encoding="utf-8"), str(asli), "exec"), m.__dict__)
    for d in ("1_hasil", "2_cek", "3_proses"):                     # buang folder kosong opsi_<sumber>/*
        try:
            (p.output / f"opsi_{sumber}" / d).rmdir()
        except OSError:
            pass
    try:
        (p.output / f"opsi_{sumber}").rmdir()
    except OSError:
        pass

    g = p.grid()
    c = m.__dict__
    c["OUT"] = p.output
    c["HASIL"], c["CEK"], c["PROSES"] = p.output / "1_hasil", p.output / "2_cek", p.output / "3_proses"
    for d in (c["HASIL"], c["CEK"], c["PROSES"]):
        d.mkdir(parents=True, exist_ok=True)
    c["CITRA"] = {th: {mu: p.citra(th, mu) for mu in p.musim} for th in p.tahun}
    if p.unggah:                                                    # citra milik pengguna: kontrak band sendiri
        k = p.cfg["citra"]
        c["BAND"], c["SKALA"], c["OFFSET"], c["NODATA_CITRA"] = k["band"], k["skala"], k["offset"], k["nodata"]
    c["DW"] = {th: p.dw(th) for th in p.tahun}
    c["DEM"] = p.dem
    c["BATAS_AOI"] = p.batas
    if p.lbs:
        c["LBS"], c["LBS_LAYER"] = p.lbs, p.cfg.get("lbs_layer")
    else:
        c["LBS"], c["LBS_LAYER"] = _lbs_kosong(p, g)
    c["POLIGON_UJI"] = p.poligon_uji or p.data / "poligon_uji_tidak_ada.gpkg"
    c["POLIGON_LATIH"] = p.data / "poligon_latih.gpkg"
    c["TITIK_UJI"] = p.data / "titik_uji_terlabel.gpkg"
    c["PEMBANDING"] = p.data / "pembanding"
    c["PETA_PEMBANDING"] = {th: p.data / "pembanding" / f"peta_pembanding_{th}.tif" for th in p.tahun}
    for k, v in (p.cfg.get("klasifikasi") or {}).items():          # pengaturan tambahan per proyek
        if k not in c:
            raise SystemExit(f"proyek.yaml klasifikasi.{k}: tidak ada di config.py Klasifikasi")
        c[k] = v
    return m


def jalankan_satu(folder, tahap, argumen=()):
    """Dipanggil di proses anak: pasang config proyek lalu jalankan script tahap itu."""
    p = Proyek(folder)
    sys.modules["config"] = buat_config(p)
    sys.path.insert(0, str(SRC))                                   # features.py, accuracy.py, dll.
    sys.argv = [str(SRC / TAHAP[tahap]), *argumen]
    runpy.run_path(str(SRC / TAHAP[tahap]), run_name="__main__")


# =============================================================================
# BAGIAN 2: Urutan tahap + status untuk dashboard
# =============================================================================
def cek_data(p):
    kurang = [str(f) for f in [p.dem, *[p.citra(t, m) for t in p.tahun for m in p.musim],
                                *[p.dw(t) for t in p.tahun]] if not f.exists()]
    if kurang:
        raise SystemExit("Data belum lengkap (jalankan gee_unduh.py dulu):\n  " + "\n  ".join(kurang))


MIN_KELOMPOK = 2       # validasi silang 02 butuh >= 2 poligon/blok per kelas
MIN_PIKSEL = 50        # di bawah ini kelas dianggap tidak terwakili


def saring_sampel(p, log):
    """Setelah 01c: kelas yang sampelnya terlalu sedikit (mis. AoI hampir seluruhnya laut/tambak tanpa
    Vegetasi Tertutup) dikeluarkan dari sampel latih supaya 02 tidak gagal; peta lalu hanya memuat
    kelas yang terwakili. Daftar kelas yang dikeluarkan -> 3_proses/kelas_tanpa_sampel.json (dibaca QC)."""
    import pandas as pd
    f = p.output / "3_proses" / "sampel_latih.csv"
    catat = p.output / "3_proses" / "kelas_tanpa_sampel.json"
    S = pd.read_csv(f, dtype={"id_poligon": str})
    n = S.groupby("kelas").agg(piksel=("kelas", "size"), kelompok=("id_poligon", "nunique"))
    buang = n[(n.kelompok < MIN_KELOMPOK) | (n.piksel < MIN_PIKSEL)]
    hilang = [k for k in (1, 2, 3, 4) if k not in n.index]
    daftar = [{"kelas": int(k), "piksel": int(r.piksel), "kelompok": int(r.kelompok)} for k, r in buang.iterrows()] + \
             [{"kelas": k, "piksel": 0, "kelompok": 0} for k in hilang]
    if len(buang):
        S[~S.kelas.isin(buang.index)].to_csv(f, index=False)
        log.write(f"[PERINGATAN] kelas dengan sampel terlalu sedikit dikeluarkan dari sampel latih: "
                  f"{buang.to_dict('index')}\n")
    if len(n) - len(buang) < 2:
        raise SystemExit("Sampel latih hanya mewakili kurang dari 2 kelas; wilayah kajian terlalu seragam atau terlalu kecil.")
    catat.write_text(json.dumps(daftar))


def jalankan(folder, tahap=None):
    p = Proyek(folder)
    cek_data(p)
    if not tahap:
        tahap = ["01c", "02", "03"] + (["06"] if p.poligon_uji and p.poligon_uji.exists() else [])
    p.output.mkdir(parents=True, exist_ok=True)
    f_status, f_log = p.output / "status_klasifikasi.json", p.output / "log_klasifikasi.txt"
    s = {"mulai": time.strftime("%Y-%m-%d %H:%M:%S"), "selesai": False, "galat": None,
         "lbs": bool(p.lbs), "poligon_uji": "06" in tahap, "metode": metode(p),
         "tahap": {t: {"nama": (NAMA_TAHAP[t] if t != "01c" or metode(p) == "gabungan" else "Penyusunan sampel latih (konsensus)"), "status": "menunggu", "detik": None} for t in tahap}}

    def tulis():
        tmp = f_status.with_suffix(".tmp")
        tmp.write_text(json.dumps(s, indent=1))
        os.replace(tmp, f_status)

    tulis()
    env = os.environ | {"PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"}
    with open(f_log, "a", encoding="utf-8") as log:
        log.write(f"\n===== {s['mulai']}  tahap {tahap}  (src: {SRC}) =====\n")
        if not p.lbs:
            log.write("[PERINGATAN] proyek tanpa LBS -> kelas 4 hanya dari Dynamic World\n")
        for t in tahap:
            s["tahap"][t]["status"] = "berjalan"; tulis()
            print(f"[{t}] {NAMA_TAHAP[t]} ...", flush=True)
            log.write(f"\n--- [{t}] {TAHAP[t]} ---\n"); log.flush()
            t0 = time.time()
            r = subprocess.run([sys.executable, __file__, str(p.folder), "--_satu", t],
                               stdout=log, stderr=subprocess.STDOUT, env=env)
            s["tahap"][t]["detik"] = round(time.time() - t0)
            if r.returncode:
                s["tahap"][t]["status"] = "gagal"
                s["galat"] = f"tahap {t} gagal (kode {r.returncode}); lihat {f_log.name}"
                tulis()
                raise SystemExit(s["galat"])
            if t == "01c":
                try:
                    saring_sampel(p, log)
                except SystemExit as e:
                    s["tahap"][t]["status"] = "gagal"; s["galat"] = str(e); tulis()
                    raise
            s["tahap"][t]["status"] = "selesai"; tulis()
            print(f"     selesai ({s['tahap'][t]['detik']} dtk)")
    s["selesai"] = True
    tulis()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Klasifikasi (opsi konsensus) untuk satu folder proyek")
    ap.add_argument("folder")
    ap.add_argument("--tahap", nargs="+", choices=list(TAHAP))
    ap.add_argument("--_satu", help=argparse.SUPPRESS)
    a, sisa = ap.parse_known_args()
    if a._satu:
        jalankan_satu(a.folder, a._satu, sisa)
    else:
        jalankan(a.folder, a.tahap)
