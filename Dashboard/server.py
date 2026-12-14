"""
=====================================================================================
SERVER.PY — SERVER LOKAL DASHBOARD BHUMILENS (KLASIFIKASI & PROYEKSI TUTUPAN LAHAN)
=====================================================================================
Hanya pustaka standar Python (http.server) + engine/. Internet hanya dipakai untuk
Google Earth Engine dan peta dasar di browser.

Menjalankan (dari folder Dashboard):
    jalankan.bat server.py            -> buka http://127.0.0.1:8765
    (atau klik ganda Mulai_Dashboard.bat)

API (JSON kecuali tile & unduh):
    PUT  /api/berkas?nama=<file>             unggah SATU file (isi = body mentah, dialirkan ke disk)
                                             -> {token, nama, ukuran, jenis, info}  (info = pratinjau)
    GET  /api/templat                        templat band citra unggahan
    GET  /api/kelompok_citra                 tombol jenis citra (Sentinel-2, Landsat, ...) untuk pengguna awam
    GET  /api/pratinjau_citra?token=&rgb=4,3,2   PNG kecil tiga band citra unggahan (cek susunan band)
    GET  /api/pengaturan                     ID project GEE, proyek demo
    GET  /api/proyek                         daftar proyek
    POST /api/cakupan                        {citra:[token..], aoi:token|null, aoi_geojson} -> irisan jejak
                                             data semua citra + % batas yang tertutup (pratinjau)
    POST /api/proyek                         buat proyek (JSON, lihat buat_proyek_baru)
    GET  /api/proyek/<id>                    info + status proses + QC
    POST /api/proyek/<id>/jalankan           unduh GEE -> klasifikasi (latar belakang)
    POST /api/proyek/<id>/poligon            {poligon_tahun:{tahun:{token,kolom,peta}}, hapus:[tahun], jalankan:bool}
                                             poligon digitasi untuk proyek yang sudah ada (+ klasifikasi ulang, citra tidak diunduh ulang)
    POST /api/proyek/<id>/bahan_digitasi     citra warna asli + templat + petunjuk -> {job} (pantau lewat /api/zip/<job>)
    GET  /api/proyek/<id>/statistik|akurasi|kesesuaian|aoi|log   (kesesuaian = perkiraan vs ESA WorldCover)
    GET  /api/proyek/<id>/titik?lon=&lat=    kelas & confidence di satu titik (+ proyeksi bila ada)
    PUT  /api/berkas?nama=<file>&jenis=rbi|rtrw|lp2b   unggah RBI / RTRW / LP2B untuk proyeksi (pratinjau)
    GET  /api/proyek/<id>/proyeksi           pengaturan + status + ringkasan hasil proyeksi
    GET  /api/proyek/<id>/proyeksi/data?kunci=rbi|rbi_proyeksi|rtrw|lp2b   pratinjau data proyeksi tersimpan
    POST /api/proyek/<id>/proyeksi           simpan pengaturan proyeksi (+ unggahan) lalu jalankan (latar)
    GET  /tile/<id>/<lapisan>/<z>/<x>/<y>.png
    GET  /unduh/<id>/hasil.zip | /unduh/<id>/<path di output>
    GET  /api/proyek/<id>/berkas             berkas proyek yang bisa diunduh, per kelompok (+ ukuran)
    GET  /api/proyek/<id>/laporan?bagian=klasifikasi|proyeksi|lengkap&format=pdf|xlsx&bahasa=id|en
                                             laporan hasil (tabel + penjelasan + peta), disimpan juga di output/laporan/
    POST /api/proyek/<id>/zip                {berkas:[path..], nama} -> susun zip di latar -> {job, progres}
    GET  /api/zip/<job>                      progres penyusunan zip + perkiraan sisa waktu
    GET  /unduh/zip/<job>                    unduh zip yang sudah siap (dialirkan, Content-Length)
    GET  /api/kecepatan?n=<byte>             data acak untuk mengukur kecepatan jaringan (perkiraan waktu unduh)
    GET  /api/big/daftar?tingkat=provinsi|kabkota|kecamatan|desa&induk=<JSON>   nama wilayah BIG (dropdown)
    POST /api/big/batas                      {provinsi, kabkota:[..], kecamatan:[..], desa:[..], satuan}
                                             -> batas wilayah dari BIG sebagai "unggahan" {token, token_desa, info}
Pengaturan di pengaturan.yaml (folder proyek, ID project GEE, port, proyek demo).
=====================================================================================
"""
import base64, hmac, json, mimetypes, os, re, shutil, socket, subprocess, sys, tempfile, threading, time, traceback, uuid
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, parse_qs, unquote

DASAR = Path(__file__).resolve().parent
sys.path.insert(0, str(DASAR / "engine"))
import yaml
from proyek import Proyek, baca_batas, zona_utm, rapikan_bujur
import hasil, unggah, proyeksi, validasi, batas_big, laporan
from proyek import BATAS_MAKS_HA

ATUR = {"folder_proyek": "proyek", "gee_project": None, "host": "127.0.0.1", "port": 8765, "demo_proyek": None,
        "lbs_nasional": None, "kata_sandi": None}
_F_ATUR = Path(os.environ.get("BHUMI_PENGATURAN") or DASAR / "pengaturan.yaml")
if _F_ATUR.exists():
    ATUR |= yaml.safe_load(_F_ATUR.read_text(encoding="utf-8")) or {}
# Mode server: nilai rahasia/lokasi dari variabel lingkungan (docker-compose .env) menimpa berkas
for _k, _env in (("gee_project", "BHUMI_GEE_PROJECT"), ("kata_sandi", "BHUMI_KATA_SANDI"), ("demo_proyek", "BHUMI_DEMO")):
    if os.environ.get(_env):
        ATUR[_k] = os.environ[_env]
# Mode luring (server tanpa internet): citra wajib diunggah; DEM, peta acuan, batas BIG dari folder lokal
ATUR["luring"] = bool(ATUR.get("luring")) or os.environ.get("BHUMI_LURING", "") not in ("", "0")
# Mode berbagi (Bagikan_Dashboard.bat): host diganti lewat variabel lingkungan BHUMI_HOST=0.0.0.0
ATUR["host"] = os.environ.get("BHUMI_HOST", ATUR["host"])
ATUR["port"] = int(os.environ.get("BHUMI_PORT", ATUR["port"]))
# Folder proyek lain (mis. perekam video panduan memakai salinan proyek agar demo tidak berubah)
ATUR["folder_proyek"] = os.environ.get("BHUMI_PROYEK", ATUR["folder_proyek"])
INDUK = (DASAR / ATUR["folder_proyek"]).resolve()
INDUK.mkdir(parents=True, exist_ok=True)
# File unggahan sebelum proyek dibuat. Sengaja di luar folder proyek: folder proyek disinkronkan
# Google Drive, yang menyisipkan desktop.ini ke setiap folder (dulu terbaca sebagai berkas unggahan).
SINGGAH = Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "BPN_Dashboard" / "unggahan_sementara"
WEB = DASAR / "web"
PROSES = {}                                      # id proyek -> thread yang sedang berjalan
# Mode server (Docker, lihat deploy/): proses berat dikirim ke worker Dramatiq lewat Redis, bukan thread.
ANTREAN = bool(os.environ.get("BHUMI_ANTREAN"))
DETAK_MATI, ANTRE_MATI = 300, 24 * 3600          # detik tanpa detak -> dianggap terhenti
KUNCI = threading.Lock()
MAKS_UNGGAH = 8 * 1024 ** 3                      # 8 GB per file


def _json_file(f):
    try:
        return json.loads(Path(f).read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return None


# =============================================================================
# BAGIAN 1: Proses latar belakang (unduh GEE -> klasifikasi)
# =============================================================================
LANGKAH = {"klasifikasi": [("unduh", "gee_unduh.py"), ("klasifikasi", "klasifikasi.py"),
                           ("pembanding", "worldcover.py")],          # perkiraan kesesuaian (tidak pernah gagal)
           "proyeksi": [("proyeksi", "proyeksi.py")]}


def _f_proses(p, jenis):
    return p.folder / ("proses.json" if jenis == "klasifikasi" else f"proses_{jenis}.json")


def _status_proses(p, jenis="klasifikasi"):
    f = _f_proses(p, jenis)
    if f.exists():
        s = json.loads(f.read_text())
    elif jenis == "klasifikasi":                       # proyek yang dijalankan dari terminal (CLI)
        k = _json_file(p.output / "status_klasifikasi.json") or {}
        s = {"status": "selesai" if k.get("selesai") else "belum"}
    else:
        k = _json_file(proyeksi.folder_keluaran(p) / "status_proyeksi.json") or {}
        s = {"status": "selesai" if k.get("selesai") else "gagal" if k.get("galat") else "belum"}
    if ANTREAN:                                        # mode server: proses dijalankan worker lain
        umur = time.time() - float(s.get("detak") or 0)
        if (s.get("status") == "berjalan" and umur > DETAK_MATI) or (s.get("status") == "antre" and umur > ANTRE_MATI):
            s["status"] = "terhenti"                   # worker mati / antrean hilang saat proses berjalan
    elif s.get("status") == "berjalan" and p.folder.name not in PROSES:
        s["status"] = "terhenti"                       # server sempat dimatikan saat proses berjalan
    return s


def _sedang_jalan(p):
    """Proses klasifikasi/proyeksi proyek ini masih antre/berjalan?"""
    if ANTREAN:
        return any(_status_proses(p, j).get("status") in ("antre", "berjalan") for j in LANGKAH)
    return p.folder.name in PROSES


def _jalankan_latar(p, jenis="klasifikasi"):
    """Menjalankan tahap-tahap proses sebagai subprocess. Dipanggil thread server (laptop) atau worker
    Dramatiq (server, lihat antrean.py). 'detak' diperbarui tiap 30 detik agar backend tahu worker masih hidup."""
    f, log = _f_proses(p, jenis), p.folder / "log_proses.txt"
    s = {"status": "berjalan", "tahap": LANGKAH[jenis][0][0], "mulai": time.strftime("%Y-%m-%d %H:%M:%S")}

    def tulis():
        s["detak"] = time.time()
        f.write_text(json.dumps(s, indent=1))
    tulis()
    env = os.environ | {"PYTHONUNBUFFERED": "1", "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    try:
        with open(log, "a", encoding="utf-8") as lg:
            for tahap, script in LANGKAH[jenis]:
                if script == "gee_unduh.py" and p.terbuka:            # sumber data terbuka (tanpa GEE)
                    script = "terbuka_unduh.py"
                s["tahap"] = tahap; tulis()
                lg.write(f"\n===== {time.strftime('%H:%M:%S')} {tahap} =====\n"); lg.flush()
                r = subprocess.Popen([sys.executable, str(DASAR / "engine" / script), str(p.folder)],
                                     stdout=lg, stderr=subprocess.STDOUT, env=env, cwd=DASAR)
                while True:
                    try:
                        kode = r.wait(timeout=30)
                        break
                    except subprocess.TimeoutExpired:
                        tulis()
                if kode:
                    raise RuntimeError(f"tahap {tahap} gagal (kode {kode}), lihat log")
        s.update(status="selesai", tahap=None)
    except Exception as e:                                          # noqa: BLE001
        s.update(status="gagal", galat=str(e))
    finally:
        s["selesai"] = time.strftime("%Y-%m-%d %H:%M:%S")
        tulis()
        with KUNCI:
            PROSES.pop(p.folder.name, None)


def mulai_proses(p, jenis="klasifikasi"):
    """Satu proses latar per proyek (klasifikasi & proyeksi tidak bersamaan: proyeksi membaca peta klasifikasi).
    Mode server (BHUMI_ANTREAN): status 'antre' ditulis lalu pesan dikirim ke worker Dramatiq."""
    if ANTREAN:
        with KUNCI:
            if _sedang_jalan(p):
                return False
            _f_proses(p, jenis).write_text(json.dumps({"status": "antre", "tahap": None, "detak": time.time(),
                                                       "mulai": time.strftime("%Y-%m-%d %H:%M:%S")}, indent=1))
        import antrean
        antrean.jalankan_proses.send(p.folder.name, jenis)
        return True
    with KUNCI:
        if p.folder.name in PROSES:
            return False
        t = threading.Thread(target=_jalankan_latar, args=(p, jenis), daemon=True)
        PROSES[p.folder.name] = t
        t.start()
        return True


# =============================================================================
# BAGIAN 2: Unggahan (satu file per permintaan, dialirkan ke disk) & pratinjau
# =============================================================================
VEKTOR = (".gpkg", ".geojson", ".json", ".kml", ".zip")
RASTER = (".tif", ".tiff")


def siapkan_unggahan(nama, n):
    """Periksa nama & ukuran, lalu siapkan path tujuan unggahan -> (token, path)."""
    nama = Path(nama).name
    if not re.fullmatch(r"[\w .()\-]+", nama):
        raise ValueError("Nama berkas mengandung karakter yang tidak diizinkan.")
    if n <= 0 or n > MAKS_UNGGAH:
        raise ValueError("Ukuran berkas tidak valid (maksimum 8 GB).")
    token = uuid.uuid4().hex[:12]
    f = SINGGAH / token / nama
    f.parent.mkdir(parents=True)
    return token, f


def terima_berkas(handler, nama, jenis=None):
    n = int(handler.headers.get("Content-Length", 0))
    token, f = siapkan_unggahan(nama, n)
    sisa = n
    with open(f, "wb") as o:
        while sisa:
            blok = handler.rfile.read(min(sisa, 4 * 1024 * 1024))
            if not blok:
                shutil.rmtree(f.parent, ignore_errors=True)
                raise ValueError("Unggahan terputus. Silakan unggah ulang.")
            o.write(blok)
            sisa -= len(blok)
    return periksa_unggahan(token, f, jenis)


def periksa_unggahan(token, f, jenis=None):
    """Pratinjau/pemeriksaan berkas yang sudah tertulis di SINGGAH/<token>/ (dipakai server.py & api.py)."""
    out = {"token": token, "nama": f.name, "ukuran": f.stat().st_size}
    suf = f.suffix.lower()
    try:
        if jenis in ("lapangan", "desain"):                         # validasi lapangan: tabel/GeoJSON titik
            if suf not in (".xlsx", ".xls", ".csv", ".geojson", ".json", ".gpkg", ".zip"):
                raise ValueError("Gunakan Excel (.xlsx), CSV, GeoJSON (ekspor aplikasi lapangan), atau .gpkg.")
            out["jenis"], out["info"] = jenis, validasi.periksa(f)
        elif jenis == "foto":
            if suf != ".zip":
                raise ValueError("Foto lapangan diunggah dalam satu berkas .zip.")
            out["jenis"], out["info"] = jenis, validasi.periksa_foto(f)
        elif jenis == "peta_uji":
            if suf not in RASTER:
                raise ValueError("Peta yang diuji berupa GeoTIFF (.tif) dengan kode kelas 1–4.")
            out["jenis"], out["info"] = jenis, validasi.periksa_peta(f)
        elif jenis in ("rbi", "rtrw", "lp2b"):                     # data proyeksi
            if suf not in (".zip", ".gpkg", ".geojson", ".json"):
                raise ValueError("Gunakan berkas .zip (berisi .gdb atau shapefile), .gpkg, atau .geojson.")
            out["jenis"] = jenis
            out["info"] = {"rbi": proyeksi.periksa_rbi, "rtrw": proyeksi.periksa_rtrw, "lp2b": proyeksi.periksa_lp2b}[jenis](f)
        elif suf in RASTER:
            out["jenis"], out["info"] = "raster", unggah.deteksi_citra(f)
        elif suf in VEKTOR:
            out["jenis"], out["info"] = "vektor", pratinjau_vektor(f, poligon=(jenis == "poligon"))
        elif suf in (".shp", ".dbf", ".shx", ".prj"):
            raise ValueError("Shapefile harus diunggah dalam berkas .zip yang berisi .shp, .shx, .dbf, dan .prj.")
        else:
            raise ValueError(f"Format {suf} tidak didukung.")
    except ValueError:
        shutil.rmtree(f.parent, ignore_errors=True)
        raise
    except Exception as e:                                          # noqa: BLE001
        shutil.rmtree(f.parent, ignore_errors=True)
        raise ValueError(f"Berkas {f.name} tidak dapat dibaca ({type(e).__name__}). Periksa format dan isinya.") from e
    return out


def _dari_token(token):
    if not token:
        return None
    if not re.fullmatch(r"[0-9a-f]{12}", token):
        raise ValueError("Referensi unggahan tidak valid.")
    d = SINGGAH / token
    f = next((x for x in d.iterdir() if _berkas_unggahan(x)), None) if d.exists() else None
    if f is None:
        raise ValueError("Berkas unggahan tidak ditemukan. Silakan unggah ulang.")
    return f


def _berkas_unggahan(f):
    """Abaikan berkas sistem yang bukan unggahan (desktop.ini, Thumbs.db, berkas tersembunyi)."""
    return f.is_file() and f.name.lower() not in ("desktop.ini", "thumbs.db") and not f.name.startswith(".")


def pratinjau_vektor(f, poligon=False):
    """poligon=True (isian poligon digitasi): + kolom/nilai kandidat kelas, saran pemetaan, GeoJSON per poligon."""
    g = baca_batas(f)
    c = g.to_crs(4326).union_all().centroid
    epsg = zona_utm(c.x, c.y)
    w = g.to_crs(4326)
    w["geometry"] = w.geometry.simplify(0.0002)
    kolom = [k for k in g.columns if k != "geometry"]
    dikenali = unggah.kolom_poligon(kolom)          # tanpa membedakan huruf besar/kecil (Kelas = kelas)
    tahun_ada = []                                  # isi kolom tahun (bila ada), untuk keterangan di UI
    if "tahun" in dikenali:
        import pandas as pd
        tahun_ada = sorted(int(t) for t in pd.to_numeric(g[dikenali["tahun"]], errors="coerce").dropna().unique())
    return {"n_bagian": int(g.geometry.explode(index_parts=False).shape[0]), "tahun_ada": tahun_ada,
            "kelas": "kelas" in dikenali,"geojson": json.loads(w[["geometry"]].to_json()), "n": len(g), "kolom": kolom,
            "luas_ha": float(g.to_crs(epsg).area.sum() / 1e4), "epsg": epsg,
            "kelas_tahun": ("kelas" in dikenali and "tahun" in dikenali), "peran": "peran" in dikenali,
            "kolom_poligon": dikenali, "poligon": unggah.info_poligon(g) if poligon else None}


def _aoi_dari(d):
    aoi = _dari_token(d.get("aoi"))
    if aoi is None and d.get("aoi_geojson"):
        aoi = SINGGAH / uuid.uuid4().hex[:12] / "wilayah_digambar.geojson"
        aoi.parent.mkdir(parents=True)
        aoi.write_text(json.dumps(rapikan_bujur(d["aoi_geojson"])))
    return aoi


def batas_dari_big(d):
    """Pilihan wilayah administrasi BIG -> dua berkas di folder unggahan sementara (diperlakukan seperti
    unggahan): batas per satuan wilayah (token, dipakai sebagai AoI) dan batas desa terpilih (token_desa,
    disimpan ke proyek sebagai batas_desa.gpkg untuk rekap per desa/kecamatan tanpa RBI)."""
    w, desa = batas_big.susun(d)
    c = w.union_all().centroid
    luas = float(w.to_crs(zona_utm(c.x, c.y)).area.sum() / 1e4)
    if luas > BATAS_MAKS_HA:
        raise ValueError(f"Wilayah terpilih seluas {luas:,.0f} ha melebihi batas {BATAS_MAKS_HA:,} ha. "
                         "Pilih lebih sedikit kabupaten/kota, lalu buat proyek terpisah untuk sisanya.")
    out = {}
    for kunci, g, nama in (("token", w, "batas_BIG.geojson"), ("token_desa", desa, "batas_desa_BIG.geojson")):
        tk = uuid.uuid4().hex[:12]
        f = SINGGAH / tk / nama
        f.parent.mkdir(parents=True)
        g.to_file(f, driver="GeoJSON")
        out[kunci] = tk
    out |= {"nama": "batas_BIG.geojson", "jenis": "vektor", "info": pratinjau_vektor(SINGGAH / out["token"] / "batas_BIG.geojson"),
            "n_desa": len(desa), "status_desa": batas_big.ringkas_status(desa), "sumber": batas_big.sumber()}
    return out


def cek_cakupan(d):
    citra = [_dari_token(t) for t in d.get("citra") or []]
    if not citra:
        raise ValueError("Citra belum diunggah.")
    return unggah.cakupan(citra, _aoi_dari(d))


def buat_proyek_baru(d):
    """d (JSON): {nama, tahun:[..], aoi:token|null, aoi_geojson:{..}|null, lbs:token,
    poligon_tahun:{tahun: token} (satu berkas poligon digitasi per tahun; poligon_uji:token = format lama,
    satu berkas berkolom tahun),
    sumber_citra:"gee"|"unggah", citra:{berkas:{tahun:{musim:token}}, band:[..], skala, offset,
    nodata, resolusi_m, sensor}, rencana:{tahun_target, interval} (opsional; disimpan sebagai
    rencana_proyeksi agar langkah 6 terisi otomatis)}"""
    tahun = sorted({int(t) for t in d.get("tahun") or []})
    if d.get("sumber_citra") == "unggah":
        tahun = sorted(int(t) for t in (d.get("citra") or {}).get("berkas", {}))
    if not tahun:
        raise ValueError("Pilih sekurang-kurangnya satu tahun.")
    if any(t < 2016 or t > time.localtime().tm_year for t in tahun):
        raise ValueError("Tahun harus berada pada rentang 2016 hingga tahun berjalan, karena Dynamic World sebagai acuan sampel latih tersedia sejak 2016.")
    gee = ATUR["gee_project"]
    sumber_data = d.get("sumber_data") if d.get("sumber_data") in ("terbuka", "luring") else "gee"
    if ATUR["luring"]:
        sumber_data = "luring"
    if sumber_data == "luring" and d.get("sumber_citra") != "unggah":
        raise ValueError("Server ini bekerja tanpa internet (mode luring), sehingga citra satelit tidak dapat diambil "
                         "otomatis. Pilih 'Citra milik Anda sendiri' lalu unggah citra.")
    if sumber_data == "gee" and not gee:
        raise ValueError("ID project Google Earth Engine belum diatur (pengaturan.yaml: gee_project). "
                         "Isi ID tersebut, atau pilih sumber data terbuka (tanpa Google Earth Engine).")
    aoi = _aoi_dari(d)
    citra = None
    if d.get("sumber_citra") == "unggah":
        c = d["citra"]
        citra = {k: c.get(k) for k in ("band", "skala", "offset", "nodata", "resolusi_m", "sensor")}
        citra["berkas"] = {int(th): {m: _dari_token(tk) for m, tk in mm.items()} for th, mm in c["berkas"].items()}
        if not citra["band"] or citra["skala"] in (None, ""):
            raise ValueError("Urutan band dan skala citra belum diisi.")
    nama = (d.get("nama") or "").strip() or "Proyek baru"
    # Sumber LBS: "nasional" (bawaan, dari pengaturan.yaml), "unggah" (berkas pengguna), atau "tidak"
    sumber_lbs = d.get("lbs_sumber") or ("unggah" if d.get("lbs") else "nasional")
    lbs = _dari_token(d.get("lbs")) if sumber_lbs == "unggah" else None
    if sumber_lbs == "unggah" and lbs is None:
        raise ValueError("Berkas LBS belum diunggah.")
    nasional = ATUR["lbs_nasional"] if sumber_lbs == "nasional" else None
    # poligon_tahun: {tahun: token} atau {tahun: {token, kolom, peta}} (pemetaan kolom/nilai -> kelas dari dashboard)
    pol_aturan = {int(th): (v if isinstance(v, dict) else {"token": v}) for th, v in (d.get("poligon_tahun") or {}).items() if v}
    pol_tahun = {th: v["token"] for th, v in pol_aturan.items() if v.get("token")}
    if pol_tahun:
        luar = sorted(set(pol_tahun) - set(tahun))
        if luar:
            raise ValueError(f"Poligon digitasi diunggah untuk tahun {luar} yang tidak termasuk tahun citra proyek.")
        poligon = {th: (_dari_token(tk), {"kolom": pol_aturan[th].get("kolom"), "peta": pol_aturan[th].get("peta")})
                   if pol_aturan[th].get("kolom") else _dari_token(tk) for th, tk in sorted(pol_tahun.items())}
    else:
        poligon = _dari_token(d.get("poligon_uji"))
    aoi_desa = _dari_token(d.get("aoi_desa")) if d.get("aoi") else None     # batas desa BIG (opsional)
    rencana = _rencana_proyeksi(d.get("rencana"), tahun)
    p, catatan = unggah.buat_dari_unggahan(INDUK, nama, tahun, aoi, gee, lbs, poligon, citra, nasional, sumber_data)
    if rencana:                                                  # langkah 6 terisi otomatis dari rencana ini
        f = p.folder / "proyek.yaml"
        cfg = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
        cfg["rencana_proyeksi"] = rencana
        f.write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    if aoi_desa is not None:
        import geopandas as gpd
        gpd.read_file(aoi_desa).to_file(p.folder / "batas_desa.gpkg", driver="GPKG")
        shutil.rmtree(aoi_desa.parent, ignore_errors=True)
    # simpan file asli di proyek/unggahan (bukti & bisa diproses ulang)
    simpan = p.folder / "unggahan"
    simpan.mkdir(exist_ok=True)
    awalan = {tk: f"poligon_{th}_" for th, tk in pol_tahun.items()}     # nama berkas antartahun bisa sama
    for tk in [d.get("aoi"), d.get("lbs"), d.get("poligon_uji"), *pol_tahun.values(),
               *[t for mm in ((d.get("citra") or {}).get("berkas") or {}).values() for t in mm.values()]]:
        if tk and (SINGGAH / tk).exists():
            for f in filter(_berkas_unggahan, (SINGGAH / tk).iterdir()):
                tujuan = simpan / (awalan.get(tk, "") + f.name)
                if tujuan.exists():
                    tujuan = simpan / f"{tk}_{tujuan.name}"
                shutil.move(str(f), str(tujuan))
            shutil.rmtree(SINGGAH / tk, ignore_errors=True)
    return {"id": p.folder.name, "catatan": catatan}


def info_pengaturan():
    """GET /api/pengaturan: ID GEE, proyek demo, LBS nasional, dan kesiapan data luring."""
    ln = ATUR["lbs_nasional"] or {}
    import terbuka_unduh
    d = terbuka_unduh.folder_luring()
    luring = {"aktif": ATUR["luring"], "folder": str(d),
              "dem": any((d / terbuka_unduh.DEM).rglob("*.tif")) if (d / terbuka_unduh.DEM).is_dir() else False,
              "acuan": all((d / k).is_dir() and any((d / k).rglob("*.tif")) for k in (terbuka_unduh.IO, terbuka_unduh.WC)),
              "batas_big": batas_big.berkas_lokal() is not None}
    return {"gee_project": None if ATUR["luring"] else ATUR["gee_project"], "demo_proyek": ATUR["demo_proyek"],
            "lbs_nasional": {"label": ln.get("label"), "keterangan": ln.get("keterangan")} if ln else None,
            "luring": luring}


def _rencana_proyeksi(r, tahun):
    """{tahun_target, interval} dari langkah 1 -> {tahun_target, interval, tahun_awal, tahun_akhir, langkah} atau None.
    Periode kalibrasi = dua tahun citra terakhir; langkah = (target - tahun akhir) / interval."""
    if not r or not r.get("tahun_target"):
        return None
    target, interval = int(r["tahun_target"]), int(r.get("interval") or 5)
    akhir = max(tahun)
    awal = akhir - interval
    langkah = (target - akhir) / interval
    if awal not in tahun or langkah != int(langkah) or not 1 <= langkah <= proyeksi.LANGKAH_MAKS:
        raise ValueError(f"Rencana proyeksi {target} dengan interval {interval} tahun tidak cocok dengan tahun citra "
                         f"{', '.join(map(str, tahun))}. Muat ulang halaman lalu pilih kembali tahun proyeksi.")
    return {"tahun_target": target, "interval": interval, "tahun_awal": awal, "tahun_akhir": akhir, "langkah": int(langkah)}


def _validasi_berkas(p):
    """Berkas validasi lapangan tersimpan di proyek: {tabel, foto, desain, peta} -> path atau None."""
    d = p.folder / "unggahan" / "validasi"
    cari = lambda dasar: next((f for f in sorted(d.glob(dasar + ".*")) if _berkas_unggahan(f)), None) if d.exists() else None
    return {k: cari(k) for k in ("tabel", "foto", "desain", "peta", "proyeksi", "awal")}


def info_validasi(p):
    b = _validasi_berkas(p)
    ada = {}
    for k, f in b.items():
        if f:
            try:
                info = (validasi.periksa_foto(f) if k == "foto" else validasi.periksa_peta(f) if k in ("peta", "proyeksi", "awal") else validasi.periksa(f))
            except Exception:                                       # noqa: BLE001
                info = None
            ada[k] = {"nama": (json.loads((f.parent / "nama.json").read_text(encoding="utf-8")).get(k) if (f.parent / "nama.json").exists() else None) or f.name,
                      "info": info}
    return {"opsi": validasi.opsi(p), "berkas": ada, "hasil": validasi.baca(p), "desain_titik": validasi.info_desain(p)}


def jalankan_validasi(p, d):
    """d: {tabel|foto|desain|peta_tif: token | "tetap" | null, sheet, kolom, tanggal_mulai, desain_sheet,
    desain_kolom, posisi, batas_m, peta, proyeksi} -> berkas disalin ke proyek/unggahan/validasi, lalu dihitung."""
    simpan = p.folder / "unggahan" / "validasi"
    simpan.mkdir(parents=True, exist_ok=True)
    nama_f = simpan / "nama.json"
    nama = json.loads(nama_f.read_text(encoding="utf-8")) if nama_f.exists() else {}
    lama = _validasi_berkas(p)
    pakai = {}
    for k, kunci in (("tabel", "tabel"), ("foto", "foto"), ("desain", "desain"), ("peta", "peta_tif"), ("proyeksi", "proyeksi_tif"), ("awal", "awal_tif")):
        v = d.get(kunci)
        if v == "tetap":
            pakai[k] = lama[k]
        elif v:
            src = _dari_token(v)
            for f in simpan.glob(k + ".*"):
                f.unlink()
            dst = simpan / (k + src.suffix.lower())
            shutil.copy2(src, dst)
            pakai[k], nama[k] = dst, src.name
        else:
            pakai[k] = None
    if not pakai["tabel"]:
        raise ValueError("Unggah tabel/GeoJSON hasil validasi lapangan terlebih dahulu.")
    nama_f.write_text(json.dumps(nama, ensure_ascii=False), encoding="utf-8")
    atur = {k: d.get(k) for k in ("sheet", "kolom", "tanggal_mulai", "desain_sheet", "desain_kolom", "posisi", "batas_m", "peta", "proyeksi",
                                "proyeksi_tahun", "awal_tahun")}
    atur["nama_berkas"], atur["nama_peta"] = nama.get("tabel"), nama.get("peta")
    atur["nama_proyeksi"], atur["nama_awal"] = nama.get("proyeksi"), nama.get("awal")
    hasil_v = validasi.jalankan(p, pakai["tabel"], atur, f_peta=pakai["peta"], f_foto=pakai["foto"], f_desain=pakai["desain"],
                               f_proyeksi=pakai["proyeksi"], f_awal=pakai["awal"])
    return {**info_validasi(p), "hasil": hasil_v}


def hitung_titik_uji(p, d):
    """Isian pelabel titik uji acak (token) -> akurasi berbobot luas. Sama dengan langkah 7 bagian C dengan
    kunci_titik_uji.xlsx sebagai titik desain (jarak padanan 5 m, kelas dibaca di posisi titik desain)."""
    h = validasi.info_titik_uji(p)["hasil"]
    kunci = validasi.folder_titik_uji(p) / "kunci_titik_uji.xlsx"
    if not h or not kunci.exists():
        raise ValueError("Buat titik uji terlebih dahulu.")
    f = _dari_token(d.get("tabel"))
    if f is None:
        raise ValueError("Unggah isian pelabel yang sudah diisi.")
    info = validasi.periksa(f)
    tb = info["tebakan"]
    if not tb.get("kelas"):
        raise ValueError("Kolom kelas_acuan belum berisi angka 1–4. Isi kelas setiap titik lalu unggah lagi.")
    tk = uuid.uuid4().hex[:12]
    (SINGGAH / tk).mkdir(parents=True)
    shutil.copy2(kunci, SINGGAH / tk / kunci.name)
    return jalankan_validasi(p, {"tabel": d["tabel"], "desain": tk, "sheet": info["sheet"],
                                 "kolom": {k: tb.get(k) for k in ("kelas", "lintang", "bujur", "kode")},
                                 "desain_sheet": "Titik", "posisi": "desain", "batas_m": 5,
                                 "peta": f"klasifikasi_{h['atur']['tahun']}", "proyeksi": None})


def simpan_proyeksi(p, d):
    """d (JSON): {tahun_awal, tahun_akhir, langkah, algoritma:[..], rbi|rbi_proyeksi|rtrw|lp2b: token | "tetap" | null,
    rtrw_aturan: {lindung|kp2b|perkotaan: [[kolom, nilai], ..]}, faktor_koreksi: angka | null,
    faktor_koreksi_sumber: teks} -> proyeksi.yaml (berkas ke proyek/unggahan),
    lalu proyeksi dijalankan di latar belakang."""
    if _sedang_jalan(p):
        raise ValueError("Proses proyek ini masih berjalan.")
    lama = proyeksi.baca_pengaturan(p)
    c = dict(lama)
    for k in ("tahun_awal", "tahun_akhir", "langkah"):
        if d.get(k) is not None:
            c[k] = int(d[k])
    c["algoritma"] = ["logistik"] + (["ann"] if "ann" in (d.get("algoritma") or []) else [])
    if "faktor_koreksi" in d:                                       # kosong = tanpa koreksi luas
        c["faktor_koreksi"] = d.get("faktor_koreksi") if d.get("faktor_koreksi") not in ("", None) else None
        c["faktor_koreksi_sumber"] = str(d.get("faktor_koreksi_sumber") or "")[:200]
    berkas = {}
    for k in ("rbi", "rbi_proyeksi", "rtrw", "lp2b"):
        v = d.get(k)
        if v == "tetap":
            continue
        berkas[k] = _dari_token(v) if v else None
        c[k] = None
    if (c.get("rbi_proyeksi") or berkas.get("rbi_proyeksi")) and not (c.get("rbi") or berkas.get("rbi")):
        raise ValueError("RBI terbaru hanya dipakai bersama RBI kondisi tahun awal kalibrasi; unggah RBI tersebut terlebih dahulu.")
    simpan = p.folder / "unggahan"
    for k, sumber in berkas.items():
        if sumber is None:
            continue
        simpan.mkdir(exist_ok=True)
        tujuan = simpan / f"{k}_{sumber.name}"
        if tujuan.exists():
            tujuan.unlink()
        shutil.move(str(sumber), str(tujuan))
        shutil.rmtree(sumber.parent, ignore_errors=True)
        c[k] = tujuan.relative_to(p.folder).as_posix()
    at = d.get("rtrw_aturan") or {}
    c["rtrw_aturan"] = ({j: [[str(a), str(b)] for a, b in at.get(j) or []] for j in ("lindung", "kp2b", "perkotaan")}
                        if c.get("rtrw") else {"lindung": [], "kp2b": [], "perkotaan": []})
    proyeksi.tulis_pengaturan(p, c)
    try:
        proyeksi.baca_pengaturan(p)                                 # validasi periode kalibrasi
    except ValueError:
        proyeksi.tulis_pengaturan(p, lama)
        raise
    if not mulai_proses(p, "proyeksi"):
        raise ValueError("Proses proyek ini masih berjalan.")
    return {"ok": True}


def data_proyeksi(p, kunci):
    """Pratinjau RBI / RTRW yang sudah tersimpan di proyek (untuk mengisi ulang formulir)."""
    c = proyeksi.baca_pengaturan(p)
    if kunci not in ("rbi", "rbi_proyeksi", "rtrw", "lp2b") or not c.get(kunci):
        raise FileNotFoundError(kunci)
    f = (p.folder / c[kunci]).resolve()
    if not f.exists():
        raise FileNotFoundError(f.name)
    fungsi = {"rtrw": proyeksi.periksa_rtrw, "lp2b": proyeksi.periksa_lp2b}.get(kunci, proyeksi.periksa_rbi)
    return {"nama": f.name, "info": fungsi(f)}


def info_proyeksi(p):
    d = proyeksi.ringkasan(p)
    d["proses"] = _status_proses(p, "proyeksi")
    return d


# =============================================================================
# BAGIAN 3: Ringkasan proyek
# =============================================================================
def _proyek(pid):
    f = INDUK / pid
    if not re.fullmatch(r"[\w.\-]+", pid) or pid.startswith("_") or not (f / "proyek.yaml").exists():
        raise FileNotFoundError(pid)
    return Proyek(f)


def _ringkas_poligon(p):
    """{tahun: {latih, uji}} poligon digitasi proyek + apakah lebih baru dari peta klasifikasi (perlu jalankan ulang)."""
    if not (p.poligon_uji and p.poligon_uji.exists()):
        return None
    import geopandas as gpd
    g = gpd.read_file(p.poligon_uji, ignore_geometry=True)
    per = {int(th): {"latih": int((x.peran == "latih").sum()), "uji": int((x.peran == "uji").sum())}
           for th, x in g.groupby("tahun")}
    peta = [p.output / "1_hasil" / f"klasifikasi_{th}.tif" for th in p.tahun]
    baru = any(f.exists() for f in peta) and p.poligon_uji.stat().st_mtime > max(f.stat().st_mtime for f in peta if f.exists())
    return {"tahun": per, "perlu_jalankan_ulang": bool(baru)}


def simpan_poligon(p, d):
    """Poligon digitasi untuk proyek yang sudah ada (POST /api/proyek/<id>/poligon).
    d = {poligon_tahun: {tahun: {token, kolom, peta}}, hapus: [tahun]}: tahun yang diunggah diganti,
    tahun di hapus dibuang, tahun lain tetap. Lalu (jalankan=true) klasifikasi diulang tanpa unduh ulang citra."""
    if _sedang_jalan(p):
        raise ValueError("Proses proyek ini masih berjalan. Tunggu sampai selesai sebelum mengganti poligon.")
    aturan = {int(th): (v if isinstance(v, dict) else {"token": v}) for th, v in (d.get("poligon_tahun") or {}).items() if v}
    luar = sorted(set(aturan) - set(p.tahun))
    if luar:
        raise ValueError(f"Poligon digitasi diunggah untuk tahun {luar} yang tidak termasuk tahun citra proyek.")
    sumber = {th: (_dari_token(v["token"]), {"kolom": v.get("kolom"), "peta": v.get("peta")}) if v.get("kolom")
              else _dari_token(v["token"]) for th, v in sorted(aturan.items())}
    if any(v is None or (isinstance(v, tuple) and v[0] is None) for v in sumber.values()):
        raise ValueError("Berkas poligon tidak ditemukan di server. Unggah ulang berkasnya.")
    hapus = [int(t) for t in d.get("hapus") or []]
    if not sumber and not hapus:
        raise ValueError("Belum ada poligon yang diunggah.")
    n, per = unggah.perbarui_poligon(p, sumber, hapus)
    for th in p.tahun:                     # akurasi lama tidak berlaku lagi (06 menulis ulang untuk tahun yang masih berpoligon uji)
        (p.output / "1_hasil" / f"akurasi_poligon_{th}.xlsx").unlink(missing_ok=True)
        (p.output / "2_cek" / "uji_poligon" / f"poligon_dinilai_{th}.gpkg").unlink(missing_ok=True)
    simpan = p.folder / "unggahan"
    simpan.mkdir(exist_ok=True)
    jam = time.strftime("%Y%m%d_%H%M")
    for th, v in aturan.items():                                  # berkas asli disimpan (bukti & bisa diproses ulang)
        tk = v["token"]
        if (SINGGAH / tk).exists():
            for f in filter(_berkas_unggahan, (SINGGAH / tk).iterdir()):
                shutil.move(str(f), str(simpan / f"poligon_{th}_{jam}_{f.name}"))
            shutil.rmtree(SINGGAH / tk, ignore_errors=True)
    p = Proyek(p.folder)
    jalan = bool(d.get("jalankan")) and mulai_proses(p)
    return {"ok": True, "jumlah": n, "per_tahun": per, "berjalan": jalan}


def mulai_bahan_digitasi(p):
    """Citra warna asli + templat + petunjuk (+ confidence) -> zip lewat mekanisme unduhan pilihan."""
    import bahan_digitasi
    if not any(p.citra(th, mu).exists() for th in p.tahun for mu in p.musim):
        raise ValueError("Citra proyek belum tersedia. Jalankan langkah 4 sampai unduhan citra selesai.")
    ZIP_DIR.mkdir(parents=True, exist_ok=True)
    job = uuid.uuid4().hex[:12]
    s = ZIP_JOB[job] = {"status": "menyusun", "proyek": p.folder.name, "byte_total": 0, "byte_selesai": 0, "jumlah": 0,
                        "mulai": time.time(), "sekarang": "menyiapkan citra warna asli",
                        "nama_unduh": f"{p.folder.name}_bahan_digitasi.zip"}

    def kerja():
        try:
            berkas = bahan_digitasi.siapkan(p.folder, kabar=lambda t: s.update(sekarang=t))
            s.update(byte_total=sum((p.folder / r).stat().st_size for r in berkas), jumlah=len(berkas), mulai=time.time())
            _susun_zip(job, p, berkas)
        except Exception as e:                                      # noqa: BLE001
            s.update(status="gagal", galat=str(e), selesai=time.time())
    threading.Thread(target=kerja, daemon=True).start()
    return {"job": job, **status_zip(job)}


def detail(p):
    from klasifikasi import metode
    d = hasil.info(p)
    d["proses"] = _status_proses(p)
    d["unduhan"] = _json_file(p.data / "status_unduh.json")
    d["klasifikasi"] = _json_file(p.output / "status_klasifikasi.json")
    d["metode"] = metode(p)
    d["poligon"] = _ringkas_poligon(p)
    d["citra_ada"] = any(p.citra(th, mu).exists() for th in p.tahun for mu in p.musim)
    d["citra_lengkap"] = all(p.citra(th, mu).exists() for th in p.tahun for mu in p.musim)
    d["sumber_citra"] = p.cfg.get("sumber_citra", "gee")
    d["sumber_data"] = p.cfg.get("sumber_data", "gee")
    d["sumber_terbuka"] = _json_file(p.data / "sumber_terbuka.json") if p.terbuka else None
    d["citra"] = p.cfg.get("citra")
    d["rencana_proyeksi"] = p.cfg.get("rencana_proyeksi")
    d["lbs_sumber"] = p.cfg.get("lbs_sumber") or ("LBS (unggahan)" if p.lbs else None)
    d["batas_desa_big"] = (p.folder / "batas_desa.gpkg").exists()
    d["proyeksi"] = {"ada": (proyeksi.folder_keluaran(p) / "proyeksi.json").exists(),
                     "proses": _status_proses(p, "proyeksi")}
    try:
        d["qc"] = hasil.qc(p) if any(d["data"].values()) else []
    except Exception as e:                                          # noqa: BLE001
        d["qc"] = [{"tingkat": "peringatan", "kode": "qc_gagal", "pesan": f"QC gagal dihitung: {e}"}]
    return d


def daftar():
    out = []
    for f in sorted(INDUK.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
        if (f / "proyek.yaml").exists():
            try:
                p = Proyek(f)
                i = hasil.info(p)
                out.append({k: i[k] for k in ("id", "nama", "tahun", "luas_aoi_ha", "ada_hasil")}
                           | {"proses": _status_proses(p).get("status")})
            except Exception as e:                                  # noqa: BLE001
                out.append({"id": f.name, "nama": f.name, "galat": str(e)})
    return out


def aoi_geojson(p):
    import geopandas as gpd
    g = gpd.read_file(p.batas).to_crs(4326)
    g["geometry"] = g.geometry.simplify(0.0002)
    return json.loads(g.to_json())


def hasil_zip(p):
    import io, zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted((p.output / "1_hasil").glob("*")):
            if f.suffix in (".tif", ".xlsx"):
                z.write(f, f"{p.folder.name}/{f.name}")
        for f in sorted((proyeksi.folder_keluaran(p) / "1_hasil").glob("*")):
            if f.suffix in (".tif", ".xlsx"):
                z.write(f, f"{p.folder.name}/proyeksi/{f.name}")
        if (p.output / "BACA_SAYA.txt").exists():
            z.write(p.output / "BACA_SAYA.txt", f"{p.folder.name}/BACA_SAYA.txt")
    return buf.getvalue()


# ---- Unduhan pilihan: daftar berkas per kelompok -> zip disusun di latar (progres) -> unduh ----
ZIP_DIR = Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "BPN_Dashboard" / "zip"
ZIP_JOB = {}                                     # id pekerjaan -> status penyusunan zip
ABAIKAN = {"desktop.ini", "thumbs.db"}
# (kunci, judul, keterangan, folder relatif proyek, pola glob, rekursif, dicentang bawaan)
GRUP_BERKAS = [
    ("klasifikasi", "Hasil klasifikasi", "Peta kelas per tahun, luas, dan akurasi.", "output/1_hasil", "*", False, True),
    ("klasifikasi_cek", "Pemeriksaan klasifikasi", "Peta confidence, sampel latih, dan uji poligon.", "output/2_cek", "*", True, False),
    ("klasifikasi_proses", "Proses klasifikasi", "Model Random Forest, tabel sampel latih, dan cross validation.", "output/3_proses", "*", True, False),
    ("proyeksi", "Hasil proyeksi", "Peta proyeksi per skenario dan tahun serta rekapitulasinya.", "output/proyeksi/1_hasil", "*", False, True),
    ("proyeksi_cek", "Pemeriksaan proyeksi", "Peta kesesuaian, penghambat, dan faktor pendorong.", "output/proyeksi/2_cek", "*", True, False),
    ("proyeksi_proses", "Proses proyeksi", "Model, faktor, dan data Open Buildings.", "output/proyeksi/3_proses", "*", True, False),
    ("bahan_digitasi", "Bahan digitasi poligon", "Citra warna asli per tahun, templat, dan petunjuk untuk menggambar poligon di QGIS.", "output/bahan_digitasi", "*", False, False),
    ("titik_uji", "Titik uji akurasi", "Titik acak per kelas untuk dilabeli dari citra resolusi tinggi.", "output/titik_uji_akurasi", "*", False, False),
    ("validasi", "Validasi lapangan", "Titik validasi untuk tim lapangan, akurasi peta, dan validasi proyeksi.", "output/validasi_lapangan", "*", True, True),
    ("citra", "Citra satelit", "Komposit citra per tahun dan musim.", "data", "citra_*.tif", False, False),
    ("pendukung", "Data pendukung GEE", "DEM, lereng, Dynamic World, dan ESA WorldCover.", "data", "*.tif", False, False),
    ("batas", "Batas dan data unggahan", "Batas wilayah kajian, LBS, poligon digitasi, RBI, RTRW, dan pengaturan proyek.", ".", "*", False, False),
    ("log", "Catatan proses", "Log unduhan, klasifikasi, dan proyeksi.", ".", "log_*.txt", True, False),
]


def daftar_berkas(p):
    """Semua berkas proyek yang boleh diunduh, dikelompokkan (path relatif folder proyek)."""
    sudah, keluar = set(), []
    for kunci, judul, ket, folder, pola, rek, bawaan in GRUP_BERKAS:
        d = (p.folder / folder)
        if kunci == "klasifikasi":
            fs = [*sorted(d.glob(pola)), p.output / "BACA_SAYA.txt"]
        elif kunci == "batas":
            fs = [p.folder / "batas_aoi.gpkg", p.folder / "batas_desa.gpkg", p.folder / "proyek.yaml", p.folder / "proyeksi.yaml",
                  *p.data.glob("*.gpkg"), *(p.folder / "unggahan").rglob("*")]
        else:
            fs = d.rglob(pola) if rek else d.glob(pola)
        isi = []
        for f in sorted(fs):
            r = f.relative_to(p.folder).as_posix()
            if (not f.is_file() or r in sudah or f.name.lower() in ABAIKAN or f.name.startswith(".")
                    or ".part" in f.name or f.suffix == ".ovr"):
                continue
            sudah.add(r)
            isi.append({"path": r, "nama": f.name, "ukuran": f.stat().st_size})
        if isi:
            keluar.append({"kunci": kunci, "judul": judul, "keterangan": ket, "bawaan": bawaan, "berkas": isi})
    return {"grup": keluar}


def _susun_zip(job, p, berkas):
    s = ZIP_JOB[job]
    import zipfile
    tujuan = ZIP_DIR / f"{job}.zip"
    try:
        with zipfile.ZipFile(tujuan, "w", allowZip64=True) as z:
            for r in berkas:
                f = p.folder / r
                s["sekarang"] = r
                # GeoTIFF/zip/gpkg sudah terkompresi -> disimpan apa adanya (jauh lebih cepat)
                mode = zipfile.ZIP_STORED if f.suffix.lower() in (".tif", ".tiff", ".zip", ".joblib") else zipfile.ZIP_DEFLATED
                zi = zipfile.ZipInfo.from_file(f, f"{p.folder.name}/{r}")
                zi.compress_type = mode
                with open(f, "rb") as src, z.open(zi, "w", force_zip64=True) as dst:
                    while blok := src.read(4 * 1024 ** 2):
                        dst.write(blok)
                        s["byte_selesai"] += len(blok)
        s["ukuran_zip"] = tujuan.stat().st_size
        s["status"] = "siap"
    except Exception as e:                                          # noqa: BLE001
        s["status"], s["galat"] = "gagal", str(e)
        tujuan.unlink(missing_ok=True)
    s["selesai"] = time.time()


def mulai_zip(p, body):
    """Validasi pilihan (hanya berkas dari daftar_berkas) lalu susun zip di thread latar."""
    boleh = {b["path"]: b["ukuran"] for g in daftar_berkas(p)["grup"] for b in g["berkas"]}
    berkas = [r for r in dict.fromkeys(body.get("berkas") or []) if r in boleh]
    if not berkas:
        raise ValueError("Pilih minimal satu berkas.")
    ZIP_DIR.mkdir(parents=True, exist_ok=True)
    for f in ZIP_DIR.glob("*.zip"):                                 # bersihkan zip lama (> 3 jam)
        if time.time() - f.stat().st_mtime > 3 * 3600:
            f.unlink(missing_ok=True)
    job = uuid.uuid4().hex[:12]
    ZIP_JOB[job] = {"status": "menyusun", "proyek": p.folder.name, "byte_total": sum(boleh[r] for r in berkas),
                    "byte_selesai": 0, "jumlah": len(berkas), "mulai": time.time(), "sekarang": None,
                    "nama_unduh": f"{p.folder.name}_{body.get('nama') or 'unduhan'}.zip"}
    threading.Thread(target=_susun_zip, args=(job, p, berkas), daemon=True).start()
    return {"job": job, **status_zip(job)}


def status_zip(job):
    s = ZIP_JOB.get(job)
    if not s:
        raise FileNotFoundError(f"pekerjaan unduhan {job}")
    lalu = (s.get("selesai") or time.time()) - s["mulai"]
    laju = s["byte_selesai"] / lalu if lalu > 0.5 and s["byte_selesai"] else None
    sisa = (s["byte_total"] - s["byte_selesai"]) / laju if laju else None
    return {k: v for k, v in s.items() if k not in ("mulai", "selesai")} | {
        "detik_berjalan": round(lalu, 1), "laju_byte_per_detik": laju, "perkiraan_sisa_detik": sisa}


# =============================================================================
# BAGIAN 4: Penangan HTTP
# =============================================================================

def _tanpa_nan(x):
    """NaN/Infinity -> null: JSON.parse di peramban menolak NaN (mis. jarak_desain_m tanpa berkas titik desain)."""
    if isinstance(x, float):
        return None if (x != x or x in (float("inf"), float("-inf"))) else x
    if isinstance(x, dict):
        return {k: _tanpa_nan(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_tanpa_nan(v) for v in x]
    return x


class Penangan(BaseHTTPRequestHandler):
    server_version = "BhumiLens/2.0"

    def log_message(self, fmt, *args):                   # hanya catat galat
        if len(args) > 1 and str(args[1])[:1] in "45":
            sys.stderr.write(f"{self.address_string()} {fmt % args}\n")

    def _kirim(self, isi, tipe="application/json", kode=200, extra=None):
        if not isinstance(isi, (bytes, bytearray)):
            isi = json.dumps(_tanpa_nan(isi), ensure_ascii=False).encode()
            tipe = "application/json; charset=utf-8"
        self.send_response(kode)
        self.send_header("Content-Type", tipe)
        self.send_header("Content-Length", str(len(isi)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(isi)

    def _alirkan(self, f, nama):
        """Kirim berkas besar per blok (tidak dimuat ke memori); Content-Length membuat browser
        bisa menampilkan progres dan sisa waktu unduhan."""
        self.send_response(200)
        self.send_header("Content-Type", "application/zip")
        self.send_header("Content-Length", str(f.stat().st_size))
        self.send_header("Content-Disposition", f'attachment; filename="{nama}"')
        self.end_headers()
        with open(f, "rb") as src:
            shutil.copyfileobj(src, self.wfile, 4 * 1024 ** 2)

    def _kirim_rentang(self, f):
        """Berkas video dengan dukungan header Range (206 Partial Content); browser memakainya untuk
        memutar dari tengah (seek) tanpa mengunduh seluruh berkas."""
        n = f.stat().st_size
        m = re.match(r"bytes=(\d*)-(\d*)$", self.headers.get("Range", "").strip())
        a, b = 0, n - 1
        if m and (m.group(1) or m.group(2)):
            if m.group(1):
                a = int(m.group(1)); b = min(int(m.group(2)), n - 1) if m.group(2) else n - 1
            else:
                a = max(0, n - int(m.group(2)))
            if a > b or a >= n:
                self.send_response(416); self.send_header("Content-Range", f"bytes */{n}")
                self.send_header("Content-Length", "0"); self.end_headers(); return
        self.send_response(206 if m else 200)
        self.send_header("Content-Type", "video/mp4" if f.suffix.lower() == ".mp4" else "video/webm")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(b - a + 1))
        if m:
            self.send_header("Content-Range", f"bytes {a}-{b}/{n}")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        with open(f, "rb") as src:
            src.seek(a); sisa = b - a + 1
            while sisa > 0:
                blok = src.read(min(sisa, 1024 ** 2))
                if not blok:
                    break
                self.wfile.write(blok); sisa -= len(blok)

    def _galat(self, e, kode=400):
        self._kirim({"galat": str(e)}, kode=kode)

    def _boleh(self):
        """Kata sandi (HTTP Basic) bila diatur di pengaturan.yaml; nama pengguna bebas.
        Browser menyimpan sandi untuk situs ini, jadi tile peta & unduhan ikut terautentikasi."""
        sandi = ATUR.get("kata_sandi")
        if not sandi:
            return True
        h = self.headers.get("Authorization", "")
        if h.startswith("Basic "):
            try:
                diberikan = base64.b64decode(h[6:]).decode("utf-8").partition(":")[2]
            except Exception:                                       # noqa: BLE001
                diberikan = ""
            if hmac.compare_digest(diberikan.encode(), str(sandi).encode()):
                return True
            time.sleep(1)                                           # perlambat tebakan kata sandi
        isi = "Masukkan kata sandi BhumiLens.".encode()
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="BhumiLens", charset="UTF-8"')
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(isi)))
        self.end_headers()
        self.wfile.write(isi)
        return False

    def _bungkus(self, fn):
        if not self._boleh():
            return
        try:
            fn()
        except FileNotFoundError as e:
            self._galat(f"tidak ditemukan: {e}", 404)
        except (ValueError, KeyError) as e:
            self._galat(e, 400)
        except Exception as e:                                      # noqa: BLE001
            traceback.print_exc()
            self._galat(e, 500)

    def do_GET(self):
        self._bungkus(self._get)

    def do_POST(self):
        self._bungkus(self._post)

    def do_PUT(self):
        self._bungkus(self._put)

    def _get(self):
        u = urlparse(self.path)
        bag = [unquote(x) for x in u.path.strip("/").split("/") if x]
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if not bag or bag[0] not in ("api", "tile", "unduh"):
            f = (WEB / (u.path.strip("/") or "index.html")).resolve()
            if not str(f).startswith(str(WEB)) or not f.is_file():
                return self._galat("tidak ada", 404)
            if f.suffix.lower() in (".mp4", ".webm"):               # video panduan: dukung Range agar bisa di-seek
                return self._kirim_rentang(f)
            tipe = {".vtt": "text/vtt; charset=utf-8"}.get(f.suffix.lower()) or mimetypes.guess_type(f.name)[0]
            return self._kirim(f.read_bytes(), tipe or "application/octet-stream", extra={"Cache-Control": "no-cache"})
        if bag[0] == "tile":
            png = hasil.tile(_proyek(bag[1]), bag[2], int(bag[3]), int(bag[4]), int(bag[5].split(".")[0]))
            if png is None:
                return self._kirim(b"", "image/png", 204)
            return self._kirim(png, "image/png", extra={"Cache-Control": "max-age=60"})
        if bag[:2] == ["unduh", "zip"] and len(bag) == 3:
            s = ZIP_JOB.get(bag[2])
            f = ZIP_DIR / f"{bag[2]}.zip"
            if not s or s["status"] != "siap" or not f.exists():
                return self._galat("berkas unduhan belum siap atau sudah kedaluwarsa", 404)
            return self._alirkan(f, s["nama_unduh"])
        if bag[0] == "unduh":
            p = _proyek(bag[1])
            if bag[2:] == ["hasil.zip"]:
                return self._kirim(hasil_zip(p), "application/zip",
                                   extra={"Content-Disposition": f'attachment; filename="{p.folder.name}_hasil.zip"'})
            f = (p.output / "/".join(bag[2:])).resolve()
            if not str(f).startswith(str(p.output)) or not f.is_file():
                return self._galat("file tidak ada", 404)
            return self._kirim(f.read_bytes(), mimetypes.guess_type(f.name)[0] or "application/octet-stream",
                               extra={"Content-Disposition": f'attachment; filename="{f.name}"'})
        if bag[1:] == ["proyek"]:
            return self._kirim(daftar())
        if bag[1:] == ["kecepatan"]:                 # uji kecepatan jaringan untuk perkiraan waktu unduh
            n = min(int(q.get("n", 4 * 1024 ** 2)), 16 * 1024 ** 2)
            return self._kirim(os.urandom(n), "application/octet-stream", extra={"Cache-Control": "no-store"})
        if len(bag) == 3 and bag[1] == "zip":
            return self._kirim(status_zip(bag[2]))
        if bag[1:] == ["big", "daftar"]:
            return self._kirim(batas_big.daftar(q.get("tingkat", ""), json.loads(q.get("induk") or "{}")))
        if bag[1:] == ["templat"]:
            return self._kirim(unggah.TEMPLAT)
        if bag[1:] == ["kelompok_citra"]:
            return self._kirim(unggah.KELOMPOK)
        if bag[1:] == ["pratinjau_citra"]:            # gambar kecil 3 band citra unggahan (cek susunan band)
            rgb = [int(x) for x in q.get("rgb", "1,2,3").split(",")][:3]
            if len(rgb) != 3:
                raise ValueError("Parameter rgb berisi tiga nomor band.")
            return self._kirim(unggah.pratinjau_png(_dari_token(q.get("token")), rgb), "image/png",
                               extra={"Cache-Control": "max-age=300"})
        if bag[1:] == ["pengaturan"]:
            return self._kirim(info_pengaturan())
        p = _proyek(bag[2])
        aksi = bag[3] if len(bag) > 3 else None
        if aksi is None:
            return self._kirim(detail(p))
        if aksi == "statistik":
            return self._kirim(hasil.statistik(p))
        if aksi == "akurasi":
            return self._kirim(hasil.akurasi(p))
        if aksi == "kesesuaian":
            return self._kirim(hasil.kesesuaian(p))
        if aksi == "aoi":
            return self._kirim(aoi_geojson(p))
        if aksi == "laporan":                    # laporan PDF/Excel dari berkas hasil (engine/laporan.py)
            if not any((p.output / "1_hasil").glob("klasifikasi_*.tif")):
                return self._galat("Belum ada hasil klasifikasi untuk dilaporkan.")
            fmt = q.get("format", "pdf")
            f = laporan.buat(p, q.get("bagian", "lengkap"), fmt, "en" if q.get("bahasa") == "en" else "id")
            tipe = ("application/pdf" if fmt == "pdf" else
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
            return self._kirim(f.read_bytes(), tipe, extra={"Content-Disposition": f'attachment; filename="{f.name}"'})
        if aksi == "berkas":
            return self._kirim(daftar_berkas(p))
        if aksi == "proyeksi":
            if bag[4:] == ["data"]:
                return self._kirim(data_proyeksi(p, q.get("kunci", "")))
            return self._kirim(info_proyeksi(p))
        if aksi == "titik":
            return self._kirim(hasil.nilai_titik(p, float(q["lon"]), float(q["lat"])))
        if aksi == "validasi":
            return self._kirim(info_validasi(p))
        if aksi == "titik_uji":
            return self._kirim(validasi.info_titik_uji(p))
        if aksi == "foto":                                          # foto lapangan dari zip unggahan
            import zipfile
            f = _validasi_berkas(p)["foto"]
            if not f:
                return self._galat("foto tidak ada", 404)
            with zipfile.ZipFile(f) as z:
                if q.get("f") not in z.namelist():
                    return self._galat("foto tidak ada", 404)
                isi = z.read(q["f"])
            return self._kirim(isi, mimetypes.guess_type(q["f"])[0] or "image/jpeg", extra={"Cache-Control": "max-age=3600"})
        if aksi == "log":
            teks = ""
            berkas = ([proyeksi.folder_keluaran(p) / "log_proyeksi.txt"] if q.get("jenis") == "proyeksi"
                      else [p.folder / "log_proses.txt", p.output / "log_klasifikasi.txt"])
            for f in berkas:
                if f.exists():
                    teks += f"--- {f.name} ---\n" + f.read_text(encoding="utf-8", errors="replace")[-6000:] + "\n"
            return self._kirim({"log": teks.replace("\r", "\n")})
        self._galat("aksi tidak dikenal", 404)

    def _put(self):
        u = urlparse(self.path)
        if u.path != "/api/berkas":
            return self._galat("tidak dikenal", 404)
        q = parse_qs(u.query)
        self._kirim(terima_berkas(self, q.get("nama", ["berkas"])[0], q.get("jenis", [None])[0]))

    def _post(self):
        bag = [x for x in urlparse(self.path).path.strip("/").split("/") if x]
        if bag == ["api", "big", "batas"]:
            n = int(self.headers.get("Content-Length", 0))
            return self._kirim(batas_dari_big(json.loads(self.rfile.read(n) or b"{}")))
        if bag == ["api", "cakupan"]:
            n = int(self.headers.get("Content-Length", 0))
            return self._kirim(cek_cakupan(json.loads(self.rfile.read(n) or b"{}")))
        if bag == ["api", "proyek"]:
            n = int(self.headers.get("Content-Length", 0))
            return self._kirim(buat_proyek_baru(json.loads(self.rfile.read(n) or b"{}")))
        if len(bag) == 4 and bag[:2] == ["api", "proyek"] and bag[3] == "proyeksi":
            n = int(self.headers.get("Content-Length", 0))
            return self._kirim(simpan_proyeksi(_proyek(bag[2]), json.loads(self.rfile.read(n) or b"{}")))
        if len(bag) == 5 and bag[:2] == ["api", "proyek"] and bag[3:] == ["titik_uji", "hitung"]:
            n = int(self.headers.get("Content-Length", 0))
            return self._kirim(hitung_titik_uji(_proyek(bag[2]), json.loads(self.rfile.read(n) or b"{}")))
        if len(bag) == 4 and bag[:2] == ["api", "proyek"] and bag[3] == "titik_uji":
            n = int(self.headers.get("Content-Length", 0))
            p = _proyek(bag[2])
            validasi.titik_uji(p, json.loads(self.rfile.read(n) or b"{}"))
            return self._kirim(validasi.info_titik_uji(p))
        if len(bag) == 5 and bag[:2] == ["api", "proyek"] and bag[3:] == ["validasi", "desain"]:
            n = int(self.headers.get("Content-Length", 0))
            p = _proyek(bag[2])
            validasi.desain_titik(p, json.loads(self.rfile.read(n) or b"{}"))
            return self._kirim(info_validasi(p))
        if len(bag) == 4 and bag[:2] == ["api", "proyek"] and bag[3] == "validasi":
            n = int(self.headers.get("Content-Length", 0))
            return self._kirim(jalankan_validasi(_proyek(bag[2]), json.loads(self.rfile.read(n) or b"{}")))
        if len(bag) == 4 and bag[:2] == ["api", "proyek"] and bag[3] == "zip":
            n = int(self.headers.get("Content-Length", 0))
            return self._kirim(mulai_zip(_proyek(bag[2]), json.loads(self.rfile.read(n) or b"{}")))
        if len(bag) == 4 and bag[:2] == ["api", "proyek"] and bag[3] == "poligon":
            n = int(self.headers.get("Content-Length", 0))
            return self._kirim(simpan_poligon(_proyek(bag[2]), json.loads(self.rfile.read(n) or b"{}")))
        if len(bag) == 4 and bag[:2] == ["api", "proyek"] and bag[3] == "bahan_digitasi":
            return self._kirim(mulai_bahan_digitasi(_proyek(bag[2])))
        if len(bag) == 4 and bag[:2] == ["api", "proyek"] and bag[3] == "jalankan":
            if not mulai_proses(_proyek(bag[2])):
                return self._galat("proses proyek ini masih berjalan", 409)
            return self._kirim({"ok": True})
        self._galat("tidak dikenal", 404)


def alamat_jaringan():
    """Alamat IPv4 laptop ini di jaringan lokal (untuk dibagikan ke rekan satu jaringan)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as so:
            so.connect(("10.255.255.255", 1))                       # tidak benar-benar mengirim data
            return so.getsockname()[0]
    except OSError:
        return socket.gethostbyname(socket.gethostname())


if __name__ == "__main__":
    lokal = ATUR["host"] in ("127.0.0.1", "localhost")
    if not lokal and not ATUR.get("kata_sandi"):
        raise SystemExit("Mode berbagi butuh kata sandi: isi 'kata_sandi' di pengaturan.yaml, lalu jalankan ulang.")
    srv = ThreadingHTTPServer((ATUR["host"], int(ATUR["port"])), Penangan)
    if lokal:
        print(f"BhumiLens berjalan di http://127.0.0.1:{ATUR['port']}  (hanya dari laptop ini)")
    else:
        print("=" * 66)
        print(f"  BhumiLens DIBAGIKAN di jaringan lokal")
        print(f"  Alamat untuk rekan satu jaringan : http://{alamat_jaringan()}:{ATUR['port']}")
        print(f"  Alamat di laptop ini             : http://127.0.0.1:{ATUR['port']}")
        print(f"  Kata sandi                       : lihat pengaturan.yaml (kata_sandi)")
        print("  Biarkan jendela ini terbuka selama dashboard dipakai.")
        print("=" * 66)
    print(f"Folder proyek: {INDUK}")
    print("Tekan Ctrl+C untuk berhenti.")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
