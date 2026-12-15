"""
=====================================================================================
BHUMILENS_LOKAL.PY — BHUMILENS TANPA INTERNET, DIPANDU TANYA-JAWAB DI JENDELA PERINTAH
=====================================================================================
Untuk komputer yang tidak terhubung internet. Alurnya sama dengan dashboard BhumiLens (7 langkah),
tetapi semua data dimasukkan dari berkas di komputer: program menanyakan lokasi (path) berkas
satu per satu, lalu menjalankan seluruh tahapan secara berurutan.

    1 Sumber citra        path citra milik Anda per tahun: Sentinel-2, Landsat, PlanetScope, SPOT, foto udara,
                          drone, dll. (GeoTIFF/JP2/IMG, ZIP .SAFE, TAR Landsat; lihat engine/baca_citra.py)
    2 Wilayah             path batas wilayah (boleh dikosongkan: wilayah = cakupan citra)
    3 Data pendukung      folder data pendukung (DEM + peta acuan), LBS, poligon digitasi
    4 Klasifikasi         peta tutupan lahan 4 kelas per tahun
    5 Hasil               luas per kelas, akurasi, letak berkas; poligon digitasi tambahan
    6 Proyeksi            perkiraan lahan terbangun (RBI, RTRW, LP2B opsional)
    7 Uji akurasi         titik uji acak, desain titik verifikasi lapangan, hitung hasil lapangan
    8 Laporan             laporan PDF dan Excel

Mesin yang dipakai SAMA dengan dashboard (folder engine/, mode luring), sehingga proyek dari program
ini juga dapat dibuka di dashboard BhumiLens, dan sebaliknya. Jawaban tersimpan di folder proyek:
bila program ditutup, jalankan lagi lalu pilih "Lanjutkan proyek".

Folder data pendukung (DEM Copernicus + peta acuan Esri/IO LULC dan ESA WorldCover) disiapkan SEKALI
di komputer yang terhubung internet:
    jalankan.bat tools\\siapkan_data_luring.py D:\\data_pendukung --provinsi Bali
lalu folder itu disalin ke komputer tanpa internet.

Cara pakai: klik dua kali BhumiLens_Lokal.bat (atau: jalankan.bat bhumilens_lokal.py)
=====================================================================================
"""
import json
import os
import re
import shutil
import subprocess
import sys
import textwrap
import time
from pathlib import Path

DASAR = Path(__file__).resolve().parent
sys.path.insert(0, str(DASAR / "engine"))
import baca_citra  # noqa: E402
os.environ["BHUMI_LURING"] = "1"
os.environ.setdefault("PYTHONUTF8", "1")

LEBAR = 92
INGATAN = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "BPN_Dashboard" / "bhumilens_lokal.json"
KELAS = {1: "Badan Air", 2: "Lahan Terbangun", 3: "Vegetasi Tertutup", 4: "Sawah & Vegetasi/Lahan Terbuka"}
VEKTOR = (".shp", ".gpkg", ".geojson", ".json", ".kml", ".zip")
TABEL = (".xlsx", ".xls", ".csv", ".geojson", ".json")


# =============================================================================
# BAGIAN 1: Tampilan dan tanya-jawab
# =============================================================================
os.system("")                                   # aktifkan warna di jendela perintah Windows
W = {"judul": "\033[1;36m", "ok": "\033[32m", "awas": "\033[33m", "galat": "\033[31m", "redup": "\033[90m",
     "tebal": "\033[1m", "": "\033[0m"}


def warna(teks, jenis):
    return f"{W[jenis]}{teks}{W['']}"


def tulis(teks="", jenis=None, menjorok=0):
    for par in str(teks).split("\n"):
        baris = textwrap.wrap(par, LEBAR - menjorok) or [""]
        for b in baris:
            print(" " * menjorok + (warna(b, jenis) if jenis else b))


def judul(nomor, teks, penjelasan=None):
    print()
    print(warna("=" * LEBAR, "judul"))
    print(warna(f" LANGKAH {nomor}  {teks.upper()}" if nomor else f" {teks.upper()}", "judul"))
    print(warna("=" * LEBAR, "judul"))
    if penjelasan:
        tulis(penjelasan, menjorok=1)
        print()


def berhasil(teks):
    tulis("[berhasil] " + teks, "ok", 1)


def peringatan(teks):
    tulis("[perhatian] " + teks, "awas", 1)


def galat(teks):
    tulis("[gagal] " + teks, "galat", 1)


def tanya(teks, bawaan=None, wajib=True):
    """Pertanyaan teks bebas. Enter = nilai bawaan (bila ada)."""
    while True:
        akhiran = f" [{bawaan}]" if bawaan not in (None, "") else ""
        j = input(warna(f"\n > {teks}{akhiran}: ", "tebal")).strip()
        if j:
            return j
        if bawaan not in (None, ""):
            return str(bawaan)
        if not wajib:
            return ""
        peringatan("Jawaban ini wajib diisi.")


def tanya_ya(teks, bawaan=True):
    pilihan = "Y/t" if bawaan else "y/T"
    while True:
        j = input(warna(f"\n > {teks} ({pilihan}): ", "tebal")).strip().lower()
        if not j:
            return bawaan
        if j in ("y", "ya", "iya"):
            return True
        if j in ("t", "tidak", "n", "no"):
            return False
        peringatan("Ketik y (ya) atau t (tidak).")


def pilih(teks, opsi, bawaan=1):
    """Daftar bernomor; kembalikan indeks (mulai 0)."""
    print()
    tulis(teks, "tebal", 1)
    for i, o in enumerate(opsi, 1):
        tulis(f"{i}. {o}", menjorok=3)
    while True:
        j = tanya("Ketik nomor pilihan", bawaan)
        if j.isdigit() and 1 <= int(j) <= len(opsi):
            return int(j) - 1
        peringatan(f"Ketik angka 1 sampai {len(opsi)}.")


def tanya_angka(teks, bawaan=None, bulat=True, minimum=None, maksimum=None, wajib=True):
    if not wajib and bawaan is None:
        teks += " (tekan Enter untuk melewati)"
    while True:
        j = tanya(teks, bawaan, wajib).strip()
        if not j and not wajib:
            return None
        try:
            v = int(j) if bulat else float(j.replace(",", "."))
        except ValueError:
            peringatan("Ketik angka" + (" bulat." if bulat else " (boleh desimal, misalnya 0,6)."))
            continue
        if (minimum is not None and v < minimum) or (maksimum is not None and v > maksimum):
            peringatan(f"Angka harus di antara {minimum} dan {maksimum}.")
            continue
        return v


def tanya_path(teks, jenis="berkas", ekstensi=None, wajib=True, bawaan=None):
    """Path berkas/folder. Tanda kutip (hasil seret-lepas atau 'Copy as path') dibuang otomatis.
    Enter pada pertanyaan tidak wajib = dilewati (None)."""
    contoh = {"berkas": "contoh: D:\\Data\\nama_berkas.tif", "folder": "contoh: D:\\Data\\nama_folder",
              "citra": "contoh: D:\\Data\\citra_2021.tif atau D:\\Unduhan\\LC09_..._T1.tar"}[jenis]
    if not wajib:
        teks += " (tekan Enter untuk melewati)"
    tulis(f"Tip: seret berkas dari File Explorer ke jendela ini, atau klik kanan berkas > Copy as path ({contoh}).",
          "redup", 3)
    while True:
        j = tanya(teks, bawaan, wajib=wajib).strip().strip('"').strip("'").strip()
        if not j:
            return None
        f = Path(os.path.expandvars(os.path.expanduser(j)))
        if not f.exists():
            peringatan(f"Tidak ditemukan: {f}. Periksa kembali ejaan path-nya.")
            continue
        if jenis == "folder" and not f.is_dir():
            peringatan("Yang diminta adalah folder, bukan berkas.")
            continue
        if jenis == "berkas" and ekstensi and f.is_file() and f.suffix.lower() not in ekstensi:
            peringatan(f"Jenis berkas harus salah satu dari: {', '.join(ekstensi)}.")
            continue
        if jenis == "berkas" and f.is_dir() and not (f.suffix.lower() == ".gdb" or (ekstensi and None in ekstensi)):
            peringatan("Yang diminta adalah berkas, bukan folder.")
            continue
        return f.resolve()


def lanjut():
    input(warna("\n   Tekan Enter untuk melanjutkan ...", "redup"))


def baca_ingatan():
    try:
        return json.loads(INGATAN.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def simpan_ingatan(**kv):
    d = baca_ingatan() | kv
    INGATAN.parent.mkdir(parents=True, exist_ok=True)
    INGATAN.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def angka(x, d=0):
    return f"{x:,.{d}f}".replace(",", "#").replace(".", ",").replace("#", ".")


# =============================================================================
# BAGIAN 2: Menjalankan tahapan mesin (subprocess) dengan tanda kemajuan
# =============================================================================
def jalankan_tahap(nama, argumen, log):
    """Menjalankan satu script engine; keluaran ditulis ke log, layar menampilkan waktu & baris terakhir."""
    env = os.environ | {"PYTHONUNBUFFERED": "1", "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    mulai = time.time()
    with open(log, "a", encoding="utf-8") as lg:
        lg.write(f"\n===== {time.strftime('%Y-%m-%d %H:%M:%S')} {nama} =====\n")
        lg.flush()
        r = subprocess.Popen([sys.executable, *map(str, argumen)], stdout=lg, stderr=subprocess.STDOUT, env=env, cwd=DASAR)
        putar = "|/-\\"
        i = 0
        while r.poll() is None:
            time.sleep(1)
            i += 1
            akhir = _baris_terakhir(log)
            menit, detik = divmod(int(time.time() - mulai), 60)
            teks = f"   {putar[i % 4]} {nama} ... {menit:02d}:{detik:02d}  {akhir}"
            print("\r" + teks[:LEBAR].ljust(LEBAR), end="", flush=True)
    print("\r" + " " * LEBAR + "\r", end="")
    menit, detik = divmod(int(time.time() - mulai), 60)
    if r.returncode:
        galat(f"{nama} gagal setelah {menit} menit {detik} detik. Pesan terakhir dari log:")
        for b in _baris_terakhir(log, 12, semua=True):
            tulis(b, "redup", 4)
        tulis(f"Log lengkap: {log}", menjorok=1)
        return False
    berhasil(f"{nama} selesai ({menit} menit {detik} detik).")
    return True


def _baris_terakhir(log, n=1, semua=False):
    try:
        with open(log, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 6000))
            b = [x.strip() for x in f.read().decode("utf-8", "replace").splitlines() if x.strip() and not x.startswith("=====")]
    except OSError:
        b = []
    return b[-n:] if semua else (b[-1][:55] if b else "")


# =============================================================================
# BAGIAN 3: Langkah 1-3 (membuat proyek)
# =============================================================================
def folder_proyek_bawaan():
    """Sama dengan dashboard (pengaturan.yaml: folder_proyek) agar proyek tampil di kedua aplikasi."""
    import yaml
    f = DASAR / "pengaturan.yaml"
    nama = "proyek"
    if f.exists():
        nama = (yaml.safe_load(f.read_text(encoding="utf-8")) or {}).get("folder_proyek") or nama
    return (DASAR / nama).resolve()


def periksa_data_pendukung(d):
    import terbuka_unduh as tu
    kurang = []
    if not (d / tu.DEM).is_dir() or not any((d / tu.DEM).rglob("*.tif")):
        kurang.append(f"{tu.DEM} (data ketinggian/DEM)")
    for k, ket in ((tu.IO, "peta acuan Esri/IO LULC"), (tu.WC, "peta acuan ESA WorldCover")):
        if not (d / k).is_dir() or not any((d / k).rglob("*.tif")):
            kurang.append(f"{k} ({ket})")
    return kurang


def langkah_data_pendukung():
    """Folder data pendukung (sekali saja; diingat untuk proyek berikutnya)."""
    lama = baca_ingatan().get("data_pendukung")
    while True:
        d = tanya_path("Masukkan path folder data pendukung (berisi DEM dan peta acuan)", "folder",
                       bawaan=lama if lama and Path(lama).is_dir() else None)
        kurang = periksa_data_pendukung(d)
        if not kurang:
            os.environ["BHUMI_DATA_LURING"] = str(d)
            simpan_ingatan(data_pendukung=str(d))
            berhasil("Folder data pendukung lengkap.")
            return d
        galat("Folder ini belum lengkap. Yang belum ada: " + "; ".join(kurang) + ".")
        tulis("Folder data pendukung disiapkan sekali di komputer yang terhubung internet dengan perintah "
              "berikut (dari folder Dashboard), lalu disalin ke komputer ini:", menjorok=1)
        tulis("jalankan.bat tools\\siapkan_data_luring.py D:\\data_pendukung --provinsi <nama provinsi>", "redup", 4)


def langkah_citra():
    judul(1, "Sumber citra",
          "Program memakai citra milik Anda sendiri untuk setiap tahun yang akan dipetakan. Jenis yang dapat dipakai: "
          "Sentinel-2, Landsat 4 sampai 9, PlanetScope, SPOT, Pleiades, CSRT, foto udara, atau orthomosaic drone, dalam "
          "bentuk GeoTIFF, JP2, IMG, atau langsung berkas hasil unduhan (ZIP Sentinel-2 .SAFE, TAR Landsat, atau folder "
          "hasil ekstraknya). Untuk membuat proyeksi diperlukan sekurang-kurangnya dua tahun, misalnya 2021 dan 2026. "
          "Jenis citra antar tahun boleh berbeda (misalnya Landsat 2016 dan Sentinel-2 2026).")
    tahun_ini = time.localtime().tm_year
    while True:
        j = tanya("Masukkan tahun-tahun citra, pisahkan dengan koma (contoh: 2021, 2026)")
        try:
            tahun = sorted({int(x) for x in re.split(r"[,;\s]+", j) if x})
        except ValueError:
            peringatan("Tulis tahun sebagai angka, misalnya 2021, 2026.")
            continue
        if any(t < 1984 or t > tahun_ini for t in tahun):
            peringatan(f"Tahun harus di antara 1984 dan {tahun_ini}.")
            continue
        if len(tahun) == 1:
            peringatan("Dengan satu tahun, peta tutupan lahan dapat dibuat tetapi proyeksi tidak dapat dibuat.")
            if not tanya_ya("Tetap lanjut dengan satu tahun?", False):
                continue
        if min(tahun) < 2017:
            peringatan("Peta acuan untuk sampel latih tersedia mulai 2017; untuk tahun sebelumnya dipakai peta acuan tahun "
                       "terdekat. Lahan yang berubah di antara kedua tahun itu bisa membuat sampel latih kurang tepat, "
                       "sehingga poligon digitasi untuk tahun lama sangat disarankan.")
        break
    dua = tanya_ya("Apakah Anda memiliki dua citra per tahun (musim kemarau dan musim hujan)?", False)
    musim = ["kemarau", "hujan"] if dua else ["utama"]
    nama_musim = {"kemarau": "musim kemarau", "hujan": "musim hujan", "utama": "citra utama"}
    slot = {}
    for th in tahun:
        for mu in musim:
            slot[(th, mu)] = tanya_citra_slot(f"tahun {th} ({nama_musim[mu]})")
    asal = {str(th): {mu: [sb["asal"] for sb in slot[(th, mu)]] for mu in musim} for th in tahun}

    # band yang dimiliki semua citra (urutan baku)
    semua = [sb for v in slot.values() for sb in v]
    band = [b for b in baca_citra.KANON if all(b in sb["band"] for sb in semua)]
    if len(band) < 3 or "red" not in band or "green" not in band:
        galat("Citra antar tahun tidak memiliki cukup band yang sama (sekurang-kurangnya merah, hijau, dan biru atau "
              "inframerah dekat). Jalankan ulang program dengan citra yang sesuai.")
        raise SystemExit(1)
    hilang = [b for b in ("nir", "swir1") if b not in band]
    if hilang:
        peringatan("Band " + " dan ".join(baca_citra.NAMA_BAND_ID[b] for b in hilang) + " tidak dimiliki semua citra, "
                   "sehingga tidak dipakai. Klasifikasi tetap berjalan, tetapi pemisahan air, vegetasi, dan bangunan "
                   "biasanya kurang tajam dibanding citra yang memiliki band tersebut.")
    print()
    tulis("Band yang dipakai untuk semua tahun: " + ", ".join(baca_citra.NAMA_BAND_ID[b] for b in band) + ".", "tebal", 1)

    res = [baca_citra.resolusi_m(sb) for sb in semua]
    halus, kasar = min(res), max(res)
    resolusi = None
    if kasar / halus > 1.5:
        tulis(f"Resolusi citra berbeda-beda ({angka(halus, 1)} m sampai {angka(kasar, 1)} m). Agar perbandingan antar "
              "tahun adil, semua citra disarankan diolah pada resolusi yang paling kasar.", menjorok=1)
    if halus < 5 or kasar / halus > 1.5:
        saran = int(round(kasar)) if kasar >= 5 else 10
        if kasar < 5:
            peringatan(f"Resolusi citra {angka(kasar, 1)} m sangat detail sehingga pengolahan bisa sangat lama. Untuk wilayah "
                       "kecil (beberapa desa) Anda boleh memilih 2 sampai 5 m.")
        resolusi = tanya_angka(f"Resolusi kerja dalam meter (Enter = {angka(saran, 0)} m, disarankan)", saran, bulat=False,
                               minimum=0.5, maksimum=100)
    else:
        resolusi = None

    # citra satu berkas yang sama jenisnya di semua tahun dipakai langsung; selain itu diseragamkan dahulu
    pertama = semua[0]
    langsung = all(len(v) == 1 for v in slot.values()) and all(
        len({u for u, _ in sb["lapisan"]}) == 1 and not sb.get("crs_paksa") and sb["band"] == pertama["band"]
        and len(set(sb["skala"])) == 1 and len(set(sb["offset"])) == 1
        and (sb["skala"][0], sb["offset"][0], sb["nodata"]) == (pertama["skala"][0], pertama["offset"][0], pertama["nodata"])
        for sb in semua)
    kelompok = {sb.get("kelompok") for sb in semua}
    sensor = kelompok.pop() if len(kelompok) == 1 else None
    if langsung:
        berkas = {}
        for (th, mu), v in slot.items():
            berkas.setdefault(th, {})[mu] = v[0]["lapisan"][0][0]
        return tahun, {"berkas": berkas, "band": pertama["band"], "skala": pertama["skala"][0],
                       "offset": pertama["offset"][0], "nodata": pertama["nodata"], "resolusi_m": resolusi,
                       "sensor": sensor, "asal": asal}, None
    print()
    tulis("Menyeragamkan citra (menggabungkan band, mengubah nilai piksel menjadi reflektan, dan menyatukan citra "
          "yang terbagi beberapa berkas). Proses ini bisa memakan beberapa menit per citra.", menjorok=1)
    kerja = INGATAN.parent / "citra_lokal" / time.strftime("%Y%m%d_%H%M%S")
    berkas = {}
    for (th, mu), v in slot.items():
        f = kerja / f"citra_{th}_{mu}.tif"
        mulai = time.time()
        baca_citra.standarkan(v, band, f, resolusi,
                              kabar=lambda x, th=th: print(f"\r   ... citra {th}: {x}".ljust(LEBAR)[:LEBAR], end="", flush=True))
        print("\r" + " " * LEBAR + "\r", end="")
        berhasil(f"Citra {th} ({nama_musim[mu]}) siap ({int(time.time() - mulai)} detik).")
        berkas.setdefault(th, {})[mu] = f
    return tahun, {"berkas": berkas, "band": band, "skala": 1e-4, "offset": 0.0, "nodata": 0, "resolusi_m": resolusi,
                   "sensor": sensor, "asal": asal}, kerja


def tanya_citra_slot(label):
    """Satu atau beberapa citra (scene/ubin) untuk satu tahun dan musim -> list sumber yang sudah dikonfirmasi."""
    hasil = []
    while True:
        if not hasil:
            f = tanya_path(f"Masukkan path file citra {label}", "citra")
        else:
            f = tanya_path(f"Masukkan path citra berikutnya untuk {label}", "citra", wajib=False)
            if not f:
                return hasil
        try:
            daftar = baca_citra.kenali(f)
            for sb in daftar:
                konfirmasi_citra(sb)
        except baca_citra.CitraTidakDikenal as e:
            galat(str(e))
            continue
        except Exception as e:                                              # noqa: BLE001
            galat(f"Citra tidak dapat dibaca: {e}")
            continue
        for sb in daftar:
            sb["asal"] = str(f)
            tulis(f"Dikenali: {sb['jenis']}; band " + ", ".join(baca_citra.NAMA_BAND_ID[b] for b in sb["band"] if b != baca_citra.L)
                  + f"; resolusi {angka(baca_citra.resolusi_m(sb), 1)} m.", "ok", 3)
            for c in sb.get("catatan", []):
                tulis(c, "awas", 3)
        if len(daftar) > 1:
            tulis(f"Paket ini berisi {len(daftar)} petak citra; semuanya digabung.", menjorok=3)
        hasil += daftar
        if not tanya_ya(f"Apakah wilayah Anda untuk {label} terbagi ke citra lain (scene atau ubin lain) yang perlu "
                        "digabung?", False):
            return hasil


def konfirmasi_citra(sb):
    """Berkas tunggal: tebakan jenis dikonfirmasi pengguna, atau band diatur sendiri. Mengisi sb di tempat."""
    import unggah
    from rasterio.crs import CRS
    if sb.get("crs_paksa") == "PERLU":
        peringatan("Citra ini memiliki posisi (world file) tetapi tidak menyebutkan sistem koordinatnya.")
        tulis("Contoh kode EPSG: 32750 = UTM zona 50S (Bali, NTB), 32749 = UTM zona 49S (Jawa Timur, Jawa Tengah), "
              "32748 = UTM zona 48S (Jawa Barat, Banten, DKI Jakarta), 4326 = lintang-bujur WGS 84.", menjorok=3)
        while True:
            kode = tanya_angka("Kode EPSG sistem koordinat citra", None, minimum=1024, maksimum=999999)
            try:
                CRS.from_epsg(kode)
                sb["crs_paksa"] = f"EPSG:{kode}"
                break
            except Exception:                                               # noqa: BLE001
                peringatan("Kode EPSG tidak dikenal.")
    if not sb.get("perlu_konfirmasi"):
        return
    info = sb["info"]
    n = info["band"]
    print()
    tulis(f"Citra {n} band, tipe nilai {info['dtype']}.", "tebal", 1)
    if sb["band"]:
        tulis(f"Tebakan jenis citra: {sb['jenis']}.", menjorok=1)
        tulis("Urutan band: " + ", ".join(f"{i}={baca_citra.NAMA_BAND_ID[b]}" for i, b in enumerate(sb["band"], 1)) + ".",
              menjorok=1)
        if sb.get("alasan"):
            tulis(sb["alasan"], "redup", 1)
        if tanya_ya("Apakah jenis citra dan urutan band ini benar?", True):
            if sb["skala"] is None:
                sb["skala"] = [baca_citra.skala_dari_nilai(info)[0]] * n
            return
    else:
        peringatan(sb.get("alasan") or "Jenis citra tidak dapat dikenali otomatis.")
    T = unggah.TEMPLAT
    cocok = [k for k, t in T.items() if len(t["band"]) == n]
    opsi = [f"{T[k]['nama']}: {T[k]['ket']}" for k in cocok] + ["Atur sendiri isi setiap band (bila jenis citra tidak ada di daftar)"]
    i = pilih("Pilih jenis citra Anda:", opsi, len(opsi))
    if i < len(cocok):
        t = T[cocok[i]]
        sk, _ = baca_citra.skala_dari_nilai(info) if (info["dtype"] == "uint8") != (t["skala"] == 1 / 255) else (t["skala"], "")
        sb.update(band=list(t["band"]), skala=[sk] * n, offset=[t["offset"] if sk == t["skala"] else 0.0] * n,
                  jenis=t["nama"], kelompok=t["kelompok"])
        return
    atur_band_sendiri(sb)


def atur_band_sendiri(sb):
    info = sb["info"]
    n = info["band"]
    pilihan = baca_citra.KANON + [baca_citra.L]
    tulis("Untuk setiap band, pilih warna/gelombang yang direkamnya. Lihat keterangan band di dokumen pembelian atau "
          "metadata citra. Band yang tidak diketahui pilih 'lainnya' (diabaikan).", menjorok=1)
    while True:
        band = []
        for i in range(n):
            st = (info.get("statistik") or [None] * n)[i]
            ket = f" (nilai tengah {angka(st[1], 0)})" if st else ""
            band.append(pilihan[pilih(f"Band ke-{i + 1}{ket} merekam:", [baca_citra.NAMA_BAND_ID[b] for b in pilihan], len(pilihan))])
        dikenal = [b for b in band if b != baca_citra.L]
        if len(dikenal) != len(set(dikenal)):
            peringatan("Ada warna/gelombang yang dipilih lebih dari sekali. Ulangi pengisian.")
            continue
        if not ({"red", "green"} <= set(dikenal) and ({"blue", "nir"} & set(dikenal))):
            peringatan("Sekurang-kurangnya harus ada band merah, hijau, dan biru atau inframerah dekat. Ulangi pengisian.")
            continue
        break
    sk, ket = baca_citra.skala_dari_nilai(info)
    tulis(f"Rentang nilai piksel terbaca: {ket}.", menjorok=1)
    opsi = [(sk, 0.0, f"Sesuai tebakan: {ket}"), (1 / 255, 0.0, "0 sampai 255 (8-bit)"),
            (1e-4, 0.0, "0 sampai 10.000 (reflektan dikali 10.000, misalnya Sentinel-2 dan PlanetScope)"),
            (2.75e-5, -0.2, "Landsat Collection 2 Level-2 (dikali 0,0000275 lalu dikurangi 0,2)"),
            (1.0, 0.0, "0 sampai 1 (sudah berupa reflektan)")]
    j = pilih("Bagaimana nilai piksel citra ini diubah menjadi reflektan?", [o[2] for o in opsi], 1)
    sb.update(band=band, skala=[opsi[j][0]] * n, offset=[opsi[j][1]] * n, jenis="citra dengan band diatur sendiri",
              kelompok=None)


def langkah_proyek_baru(induk):
    import unggah
    import yaml
    tahun, citra, kerja = langkah_citra()
    rencana = None
    if len(tahun) >= 2:
        interval = tahun[-1] - tahun[-2]
        target = [tahun[-1] + interval * k for k in range(1, 7)]
        i = pilih(f"Sampai tahun berapa proyeksi dibuat? (langkah {interval} tahun, sama dengan jarak dua citra terakhir)",
                  [str(t) for t in target])
        rencana = {"tahun_target": target[i], "interval": interval, "tahun_awal": tahun[-2], "tahun_akhir": tahun[-1],
                   "langkah": i + 1}

    judul(2, "Wilayah",
          "Batas wilayah kajian dapat berupa batas kabupaten, kecamatan, atau desa (SHP, GPKG, GeoJSON, KML, atau ZIP "
          "berisi SHP). Bila dikosongkan, wilayah kajian adalah seluruh area yang tercakup oleh semua citra.")
    aoi = tanya_path("Masukkan path file batas wilayah", ekstensi=VEKTOR, wajib=False)

    judul(3, "Data pendukung",
          "Data pendukung terdiri atas (a) folder data pendukung berisi DEM dan peta acuan, yang wajib ada karena "
          "dipakai sebagai acuan sampel latih, (b) Lahan Baku Sawah (LBS) bila ada, dan (c) poligon digitasi bila ada. "
          "Poligon digitasi juga bisa ditambahkan nanti setelah citra diolah (langkah 5).")
    langkah_data_pendukung()
    lbs = tanya_path("Masukkan path file LBS (Lahan Baku Sawah)", ekstensi=VEKTOR + (".gdb",), wajib=False)
    poligon = {}
    if tanya_ya("Apakah Anda sudah memiliki poligon digitasi (kolom kelas, peran, catatan)?", False):
        for th in tahun:
            f = tanya_path(f"Masukkan path file poligon digitasi tahun {th}", ekstensi=VEKTOR, wajib=False)
            if f:
                poligon[th] = f
    nama = tanya("Beri nama proyek ini (contoh: Sukawati 2021-2026)", f"Proyek {time.strftime('%Y-%m-%d')}")

    print()
    tulis("Menyiapkan proyek: menyeragamkan citra ke satu grid, memotong batas, dan membaca LBS ...", menjorok=1)
    try:
        p, catatan = unggah.buat_dari_unggahan(induk, nama, tahun, aoi, None, lbs, poligon or None, citra, None, "luring")
    except Exception as e:                                                  # noqa: BLE001
        galat(str(e))
        tulis("Proyek tidak dibuat. Perbaiki data di atas lalu jalankan program lagi.", menjorok=1)
        return None
    finally:
        if kerja:                                       # citra seragam sementara sudah disalin ke proyek
            shutil.rmtree(kerja, ignore_errors=True)
    cfg_f = p.folder / "proyek.yaml"
    cfg = yaml.safe_load(cfg_f.read_text(encoding="utf-8")) or {}
    if rencana:
        cfg["rencana_proyeksi"] = rencana
    cfg["dibuat_dengan"] = "bhumilens_lokal.py"
    cfg_f.write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    # catat berkas asal (bukti & dapat diproses ulang tanpa menyalin citra besar)
    asal = {"citra": citra["asal"],
            "batas": str(aoi) if aoi else None, "lbs": str(lbs) if lbs else None,
            "poligon": {str(k): str(v) for k, v in poligon.items()}}
    (p.folder / "berkas_asal.json").write_text(json.dumps(asal, ensure_ascii=False, indent=1), encoding="utf-8")
    berhasil(f"Proyek '{nama}' dibuat di {p.folder}")
    for c in catatan:
        tulis("- " + c, "redup", 3)
    return p.folder


# =============================================================================
# BAGIAN 4: Langkah 4-5 (klasifikasi dan hasil)
# =============================================================================
def status_klasifikasi(p):
    f = p.output / "status_klasifikasi.json"
    try:
        return bool(json.loads(f.read_text(encoding="utf-8")).get("selesai"))
    except (OSError, ValueError):
        return False


def langkah_klasifikasi(p):
    judul(4, "Klasifikasi tutupan lahan",
          "Program menyiapkan DEM dan peta acuan dari folder data pendukung, melatih model Random Forest, lalu "
          "memetakan empat kelas tutupan lahan untuk setiap tahun. Lama proses bergantung pada luas wilayah, "
          "biasanya beberapa menit sampai satu jam. Jendela ini boleh dibiarkan; jangan ditutup.")
    if not os.environ.get("BHUMI_DATA_LURING"):
        langkah_data_pendukung()
    log = p.folder / "log_proses.txt"
    for nama, script in (("Menyiapkan DEM dan peta acuan", "terbuka_unduh.py"), ("Klasifikasi", "klasifikasi.py"),
                         ("Perbandingan dengan ESA WorldCover", "worldcover.py")):
        if not jalankan_tahap(nama, [DASAR / "engine" / script, p.folder], log):
            if script == "worldcover.py":
                peringatan("Perbandingan dengan WorldCover hanya pelengkap; hasil klasifikasi tetap dapat dipakai.")
                break
            return False
    (p.folder / "proses.json").write_text(json.dumps({"status": "selesai", "tahap": None,
                                                       "selesai": time.strftime("%Y-%m-%d %H:%M:%S")}), encoding="utf-8")
    return True


def langkah_hasil(p):
    import hasil
    judul(5, "Hasil klasifikasi")
    s = hasil.statistik(p)
    if not s:
        peringatan("Hasil klasifikasi belum ada. Jalankan langkah 4 terlebih dahulu.")
        return
    th = [str(t) for t in s["tahun"]]
    tulis("Luas tutupan lahan (hektare):", "tebal", 1)
    tulis(f"{'Kelas':<34}" + "".join(f"{t:>14}" for t in th), menjorok=3)
    for k, nm in s["kelas"].items():
        tulis(f"{nm:<34}" + "".join(f"{angka(s['luas'][t][k]):>14}" for t in th), menjorok=3)
    tulis(f"{'Total':<34}" + "".join(f"{angka(s['total'][t]):>14}" for t in th), menjorok=3)
    a = hasil.akurasi(p)
    print()
    if a:
        tulis("Akurasi dari poligon uji:", "tebal", 1)
        for t, v in a.items():
            r = v["ringkasan"]
            oa = next((x for k, x in r.items() if "OA" in k or "Overall" in k), None)
            ka = next((x for k, x in r.items() if "appa" in k), None)
            tulis(f"Tahun {t}: Overall Accuracy {angka(oa, 1) if isinstance(oa, float) else oa}%"
                  + (f", Kappa {angka(ka, 2)}" if isinstance(ka, float) else ""), menjorok=3)
    else:
        tulis("Akurasi belum dihitung karena proyek belum memiliki poligon uji. Anda dapat menambah poligon digitasi "
              "(menu nomor 3) atau membuat titik uji acak (langkah 7).", menjorok=1)
    k = hasil.kesesuaian(p)
    if k and k.get("tersedia", True) and k.get("kesesuaian_pct") is not None:
        tulis(f"Perkiraan kesesuaian dengan ESA WorldCover: {angka(k['kesesuaian_pct'], 1)}% (hanya gambaran).", menjorok=1)
    print()
    tulis("Berkas hasil:", "tebal", 1)
    tulis(f"Peta tutupan lahan : {p.output / '1_hasil'} (klasifikasi_<tahun>.tif)", menjorok=3)
    tulis(f"Tabel luas         : {p.output / '1_hasil' / 'luas_tutupan_lahan.xlsx'}", menjorok=3)
    tulis("Buka peta .tif di QGIS; warna kelas sudah tersimpan di dalam berkas.", "redup", 3)


def langkah_poligon(p):
    import unggah
    from proyek import Proyek
    judul(5, "Tambah atau ganti poligon digitasi",
          "Poligon digitasi membantu model mengenali kelas yang masih keliru dan sekaligus menjadi bahan uji akurasi. "
          "Gunakan templat dari menu 'Buat bahan digitasi' (kolom kelas 1-4, peran latih/uji, catatan). Poligon tahun "
          "yang diisi akan menggantikan poligon lama tahun tersebut; tahun lain tetap.")
    sumber = {}
    for th in p.tahun:
        f = tanya_path(f"Masukkan path file poligon digitasi tahun {th}", ekstensi=VEKTOR, wajib=False)
        if f:
            sumber[th] = f
    if not sumber:
        tulis("Tidak ada poligon yang dimasukkan.", menjorok=1)
        return p
    try:
        n, per = unggah.perbarui_poligon(p, sumber)
    except Exception as e:                                                  # noqa: BLE001
        galat(str(e))
        return p
    for th in p.tahun:
        (p.output / "1_hasil" / f"akurasi_poligon_{th}.xlsx").unlink(missing_ok=True)
    berhasil(f"{n} poligon tersimpan (latih/uji per tahun: {per}).")
    p = Proyek(p.folder)
    if tanya_ya("Jalankan ulang klasifikasi sekarang dengan poligon ini?", True):
        if langkah_klasifikasi(p):
            langkah_hasil(p)
    return p


def langkah_bahan_digitasi(p):
    import bahan_digitasi
    judul(5, "Bahan digitasi",
          "Program membuat citra warna asli dari citra proyek, salinan templat poligon, dan petunjuk singkat untuk "
          "menggambar poligon di QGIS.")
    try:
        berkas = bahan_digitasi.siapkan(p.folder, kabar=lambda t: tulis(t, "redup", 3))
    except Exception as e:                                                  # noqa: BLE001
        galat(str(e))
        return
    berhasil(f"{len(berkas)} berkas disiapkan di {p.output / 'bahan_digitasi'}")


# =============================================================================
# BAGIAN 5: Langkah 6 (proyeksi)
# =============================================================================
def pilih_aturan_rtrw(f):
    """Pemetaan zona RTRW -> lindung / LP2B RTRW (KP2B) / perkotaan. Saran otomatis engine dapat diterima atau diganti."""
    import proyeksi
    info = proyeksi.periksa_rtrw(f)
    saran = info["saran"]
    nama = {"lindung": "Kawasan lindung dan RTH (tidak boleh terbangun)", "kp2b": "LP2B dalam RTRW (KP2B)",
            "perkotaan": "Zona perkotaan/terbangun"}
    tulis(f"RTRW berisi {angka(info['n'])} poligon. Saran pemetaan zona otomatis:", "tebal", 1)
    for k, v in saran.items():
        contoh = ", ".join(sorted({x[1] for x in v})[:6]) or "(tidak ada)"
        tulis(f"{nama[k]}: {len(v)} nilai, mis. {contoh}", menjorok=3)
    if tanya_ya("Pakai saran pemetaan otomatis ini?", True):
        return saran
    kol = info["kolom"]
    i = pilih("Kolom RTRW yang berisi nama zona/pola ruang:", [f"{k['nama']} ({len(k['nilai'])} nilai)" for k in kol])
    nilai = kol[i]["nilai"]
    tulis("Nilai pada kolom ini:", menjorok=1)
    for j, (v, n) in enumerate(nilai, 1):
        tulis(f"{j:>3}. {v} ({n} poligon)", menjorok=3)
    aturan = {}
    for k in ("lindung", "kp2b", "perkotaan"):
        while True:
            j = tanya(f"Nomor nilai untuk '{nama[k]}', pisahkan dengan koma (Enter = tidak ada)", wajib=False)
            try:
                no = [int(x) for x in re.split(r"[,;\s]+", j) if x]
                aturan[k] = [[kol[i]["nama"], nilai[n - 1][0]] for n in no]
                break
            except (ValueError, IndexError):
                peringatan(f"Ketik nomor 1 sampai {len(nilai)}, dipisahkan koma.")
    return aturan


def langkah_proyeksi(p):
    import proyeksi
    from proyek import Proyek
    judul(6, "Proyeksi lahan terbangun",
          "Model mempelajari perubahan menjadi lahan terbangun antara dua tahun citra (periode kalibrasi), lalu "
          "memperkirakan lokasi lahan terbangun baru pada tahun-tahun berikutnya. Data tambahan berikut bersifat "
          "opsional tetapi membuat hasil lebih baik: RBI (jalan, sungai, fasilitas), RTRW (zona lindung dan "
          "rencana), dan LP2B (untuk skenario LP2B dilindungi).")
    if len(p.tahun) < 2:
        galat("Proyeksi memerlukan peta dari sekurang-kurangnya dua tahun.")
        return False
    if not status_klasifikasi(p):
        galat("Klasifikasi belum selesai. Jalankan langkah 4 terlebih dahulu.")
        return False
    c = proyeksi.baca_pengaturan(p)
    tulis(f"Periode kalibrasi: {c['tahun_awal']}-{c['tahun_akhir']}; tahun proyeksi: "
          f"{', '.join(map(str, proyeksi.tahun_proyeksi(c)))}.", menjorok=1)
    if not tanya_ya("Pakai periode dan tahun proyeksi ini?", True):
        th = [str(t) for t in p.tahun]
        a = pilih("Tahun awal kalibrasi:", th[:-1], len(th) - 1)
        b = pilih("Tahun akhir kalibrasi:", th[a + 1:], len(th) - a - 1)
        c["tahun_awal"], c["tahun_akhir"] = p.tahun[a], p.tahun[a + 1 + b]
        d = c["tahun_akhir"] - c["tahun_awal"]
        c["langkah"] = pilih("Sampai tahun berapa?", [str(c["tahun_akhir"] + d * k) for k in range(1, proyeksi.LANGKAH_MAKS + 1)]) + 1
    simpan = p.folder / "unggahan"
    simpan.mkdir(exist_ok=True)

    def ambil(kunci, teks, ekstensi, periksa):
        if c.get(kunci) and (p.folder / c[kunci]).exists():
            tulis(f"{teks} sudah ada: {Path(c[kunci]).name}", "redup", 1)
            if tanya_ya(f"Tetap pakai {teks} ini?", True):
                return
        f = tanya_path(f"Masukkan path {teks}", ekstensi=ekstensi, wajib=False)
        c[kunci] = None
        if not f:
            return
        try:
            info = periksa(f)
            tulis(f"Terbaca: {json.dumps({k: v for k, v in info.items() if k in ('n', 'luas_ha', 'lapisan')}, ensure_ascii=False)[:160]}",
                  "redup", 3)
        except Exception as e:                                              # noqa: BLE001
            galat(f"{teks} tidak dapat dibaca: {e}")
            return
        tujuan = simpan / f"{kunci}_{f.name}"
        if tujuan.exists():
            shutil.rmtree(tujuan) if tujuan.is_dir() else tujuan.unlink()
        (shutil.copytree if f.is_dir() else shutil.copy2)(f, tujuan)
        if f.suffix.lower() == ".shp":                                     # SHP: salin berkas pendampingnya
            for x in f.parent.glob(f.stem + ".*"):
                if x != f:
                    shutil.copy2(x, simpan / f"{kunci}_{x.name}")
        c[kunci] = tujuan.relative_to(p.folder).as_posix()

    ambil("rbi", "RBI (folder .gdb, ZIP, atau GPKG berisi lapisan JALAN_LN_25K dll.)", VEKTOR + (".gdb",), proyeksi.periksa_rbi)
    ambil("rtrw", "RTRW (pola ruang)", VEKTOR + (".gdb",), proyeksi.periksa_rtrw)
    if c.get("rtrw"):
        c["rtrw_aturan"] = pilih_aturan_rtrw(p.folder / c["rtrw"])
    else:
        c["rtrw_aturan"] = {"lindung": [], "kp2b": [], "perkotaan": []}
    ambil("lp2b", "LP2B", VEKTOR + (".gdb",), proyeksi.periksa_lp2b)
    c["algoritma"] = ["logistik"] + (["ann"] if tanya_ya(
        "Tambahkan model pembanding jaringan saraf tiruan (ANN)? Prosesnya lebih lama", False) else [])
    tulis("Faktor koreksi luas dipakai bila hasil verifikasi lapangan menunjukkan perubahan pada peta terlalu besar "
          "atau terlalu kecil (contoh: 0,6 berarti laju perubahan pada peta dikalikan 0,6).", menjorok=1)
    c["faktor_koreksi"] = tanya_angka("Faktor koreksi luas", None, bulat=False, minimum=0.01,
                                      maksimum=proyeksi.FAKTOR_KOREKSI_MAKS, wajib=False)
    c["faktor_koreksi_sumber"] = tanya("Sumber faktor koreksi (contoh: verifikasi lapangan November 2026)",
                                       wajib=False) if c["faktor_koreksi"] else ""
    proyeksi.tulis_pengaturan(p, c)
    try:
        proyeksi.baca_pengaturan(p)
    except ValueError as e:
        galat(str(e))
        return False
    # Pembanding Open Buildings memerlukan internet (Google Earth Engine), sehingga dilewati
    ok = jalankan_tahap("Proyeksi (faktor, penghambat, model, proyeksi)",
                        [DASAR / "engine" / "proyeksi.py", p.folder, "--tahap", "faktor", "penghambat", "model", "proyeksi"],
                        p.folder / "log_proses.txt")
    if ok:
        ringkas_proyeksi(Proyek(p.folder))
    return ok


def ringkas_proyeksi(p):
    import proyeksi
    d = proyeksi.ringkasan(p)
    uji = [u for u in (d.get("model") or {}).get("uji", []) if u.get("varian") == "lengkap"]
    for u in uji:
        tulis(f"Uji blok spasial ({u['model'].split('|')[-1].strip()}): Figure of Merit {angka(u['FoM'], 3)}, "
              f"AUC {angka(u['AUC'], 3) if u.get('AUC') is not None else '-'}", menjorok=1)
    for alg, h in ((d.get("proyeksi") or {}).get("hasil") or {}).items():
        for a in h.get("alih_fungsi", []):
            sk = {"BAU": "Business as Usual", "LP2B_dilindungi": "LP2B dilindungi"}.get(a["skenario"], a["skenario"])
            teks = f"{sk} {a['periode']}: lahan terbangun baru {angka(a['terbangun_baru_ha'])} ha"
            if a.get("di_LP2B_ha") is not None:
                teks += f", di LP2B {angka(a['di_LP2B_ha'])} ha"
            if a.get("di_LBS_ha") is not None:
                teks += f", di LBS {angka(a['di_LBS_ha'])} ha"
            tulis(teks + ("" if alg == "logistik" else f" (model {alg.upper()})"), menjorok=3)
    tulis(f"Peta proyeksi: {proyeksi.folder_keluaran(p) / '1_hasil'} (proyeksi_<model>_<skenario>_<tahun>.tif)", menjorok=1)
    tulis(f"Rekapitulasi : {proyeksi.folder_keluaran(p) / '1_hasil'} (berkas .xlsx)", menjorok=1)


# =============================================================================
# BAGIAN 6: Langkah 7 (uji akurasi) dan 8 (laporan)
# =============================================================================
def langkah_uji(p):
    import validasi
    judul(7, "Uji akurasi",
          "A. Titik uji acak: titik dibuat acak per kelas peta, lalu Anda (atau pelabel) mengisi kelas sebenarnya "
          "dari citra resolusi tinggi di berkas isian Excel; setelah terisi, akurasinya dihitung.\n"
          "B. Desain titik verifikasi lapangan: titik berstrata untuk dikunjungi tim lapangan (memerlukan proyeksi).\n"
          "C. Hitung hasil verifikasi lapangan: dari tabel hasil lapangan (Excel atau GeoJSON SIPETIK).")
    i = pilih("Pilih kegiatan:", ["A1. Buat titik uji acak", "A2. Hitung isian titik uji yang sudah diisi",
                                   "B. Buat desain titik verifikasi lapangan", "C. Hitung hasil verifikasi lapangan",
                                   "Kembali"])
    try:
        if i == 0:
            th = validasi.info_titik_uji(p)["tahun"]
            if not th:
                galat("Peta klasifikasi belum ada.")
                return
            t = th[pilih("Tahun peta yang diuji:", [str(x) for x in th], len(th))]
            n = tanya_angka("Jumlah titik per kelas", 50, minimum=1, maksimum=1000)
            h = validasi.titik_uji(p, {"tahun": t, "titik_per_kelas": n, "jarak_min_m": 100})
            berhasil(f"{h['n']} titik uji dibuat di {validasi.folder_titik_uji(p)}")
            tulis("Isi kolom kelas_acuan (1-4) pada isian_pelabel.xlsx dengan melihat citra resolusi tinggi "
                  "(titik_uji.kml dapat dibuka di Google Earth Pro). Jangan bagikan kunci_titik_uji.xlsx kepada pelabel.",
                  menjorok=1)
        elif i == 1:
            h = validasi.info_titik_uji(p)["hasil"]
            kunci = validasi.folder_titik_uji(p) / "kunci_titik_uji.xlsx"
            if not h or not kunci.exists():
                galat("Buat titik uji terlebih dahulu (A1).")
                return
            f = tanya_path("Masukkan path isian pelabel yang sudah diisi", ekstensi=TABEL)
            info = validasi.periksa(f)
            tb = info["tebakan"]
            if not tb.get("kelas"):
                galat("Kolom kelas_acuan belum berisi angka 1-4.")
                return
            r = validasi.jalankan(p, f, {"sheet": info["sheet"], "kolom": {k: tb.get(k) for k in ("kelas", "lintang", "bujur", "kode")},
                                         "desain_sheet": "Titik", "posisi": "desain", "batas_m": 5,
                                         "peta": f"klasifikasi_{h['atur']['tahun']}", "proyeksi": None, "nama_berkas": f.name},
                                  f_desain=kunci)
            cetak_validasi(p, r)
        elif i == 2:
            o = validasi.opsi(p)
            if not o["proyeksi"]:
                galat("Desain titik verifikasi memerlukan hasil proyeksi. Jalankan langkah 6 terlebih dahulu.")
                return
            pr = next((x for x in o["proyeksi"] if x["algoritma"] == "logistik" and x["skenario"] == "BAU"), o["proyeksi"][0])
            n = tanya_angka("Jumlah titik utama per wilayah", 75, minimum=1, maksimum=2000)
            cad = tanya_angka("Titik cadangan (persen)", 20, minimum=0, maksimum=100)
            atur = {"pembagian": "akar_luas", "titik_per_wilayah": n, "min_per_strata": 8, "porsi_cadangan": cad / 100,
                    "jarak_min_m": 100, "jarak_jalan_m": 300 if validasi.info_desain(p).get("jalan_tersedia") else None,
                    "acak": 2026, "proyeksi": pr["kunci"]}
            h = validasi.desain_titik(p, atur)
            berhasil(f"{h['n_utama']} titik utama dan {h['n_cadangan']} titik cadangan dibuat di {validasi.folder_desain(p)}")
            tulis("Berkas isian_validasi_lapangan.xlsx dibawa tim lapangan; titik desain otomatis dipakai pada kegiatan C.",
                  menjorok=1)
        elif i == 3:
            hitung_lapangan(p)
    except Exception as e:                                                  # noqa: BLE001
        galat(str(e))


def hitung_lapangan(p):
    import validasi
    f = tanya_path("Masukkan path tabel hasil verifikasi lapangan (Excel, CSV, atau GeoJSON SIPETIK)", ekstensi=TABEL)
    info = validasi.periksa(f)
    tb = info["tebakan"]
    tulis(f"Terbaca {info['n_baris']} baris, {info['n_berkelas']} berisi kelas 1-4.", menjorok=1)
    nama = {"kelas": "kelas lapangan", "lintang": "lintang", "bujur": "bujur", "kode": "kode titik"}
    for k, ket in nama.items():
        tulis(f"Kolom {ket}: {tb.get(k) or '(tidak ditemukan)'}", menjorok=3)
    if not tanya_ya("Apakah kolom-kolom ini benar?", True):
        kol = info["kolom"]
        for k, ket in nama.items():
            tb[k] = kol[pilih(f"Kolom {ket}:", kol)]
    foto = tanya_path("Masukkan path ZIP foto lapangan", ekstensi=(".zip",), wajib=False)
    f_desain = next(iter(sorted((p.folder / "unggahan" / "validasi").glob("desain.*"))), None) \
        if (p.folder / "unggahan" / "validasi").exists() else None
    lembar_desain = None
    if f_desain:
        lembar_desain = "Titik"
        tulis("Titik desain dari langkah 7B proyek ini dipakai untuk memadankan rekaman lapangan.", "redup", 1)
    else:
        f_desain = tanya_path("Masukkan path tabel titik desain (opsional)", ekstensi=TABEL, wajib=False)
    o = validasi.opsi(p)
    peta = o["peta"][-1]["kunci"] if o["peta"] else None
    pr = next((x["kunci"] for x in o["proyeksi"] if x["algoritma"] == "logistik" and x["skenario"] == "BAU"), None)
    atur = {"sheet": info["sheet"], "kolom": {k: tb.get(k) for k in nama}, "posisi": "desain" if f_desain else "rekaman",
            "batas_m": 100, "peta": peta, "proyeksi": pr, "nama_berkas": f.name, "desain_sheet": lembar_desain}
    r = validasi.jalankan(p, f, atur, f_foto=foto, f_desain=f_desain)
    cetak_validasi(p, r)


def cetak_validasi(p, r):
    import validasi
    if "peta" in r:
        a = r["peta"]
        berhasil(f"{a['label']}: Overall Accuracy {angka(a['OA'], 1)}% (selang kepercayaan 95%: "
                 f"{angka(a['OA_CI95'][0], 1)}-{angka(a['OA_CI95'][1], 1)}%), Kappa {angka(a['Kappa'], 2)}")
        for k in a["kelas"]:
            tulis(f"{KELAS[k['kode']]:<34} PA {angka(k['PA'], 1) if k['PA'] is not None else '-':>6}%   "
                  f"UA {angka(k['UA'], 1) if k['UA'] is not None else '-':>6}%   n = {k['n']}", menjorok=3)
    if "proyeksi" in r:
        v = r["proyeksi"]
        f = lambda x, k=1: "-" if x is None else angka(x * k, 3 if k == 1 else 1)
        tulis(f"Ketepatan proyeksi: Figure of Merit {f(v.get('FoM'))}, presisi {f(v.get('presisi'), 100)}%, "
              f"kelengkapan {f(v.get('kelengkapan'), 100)}%", menjorok=1)
    for c in r.get("catatan", []):
        tulis("- " + c, "redup", 3)
    tulis(f"Rincian: {validasi.folder(p) / 'hasil_validasi_lapangan.xlsx'}", menjorok=1)


def langkah_laporan(p):
    import laporan
    judul(8, "Laporan", "Laporan berisi peta, tabel luas, akurasi, dan hasil proyeksi (bila ada).")
    for fmt in ("pdf", "xlsx"):
        try:
            f = laporan.buat(p, "lengkap", fmt, "id")
            berhasil(f"Laporan {fmt.upper()}: {f}")
        except Exception as e:                                              # noqa: BLE001
            galat(f"Laporan {fmt.upper()} gagal dibuat: {e}")


# =============================================================================
# BAGIAN 7: Menu utama
# =============================================================================
def status_proyek(p):
    import proyeksi
    st_pr = proyeksi.folder_keluaran(p) / "status_proyeksi.json"
    try:
        pr = json.loads(st_pr.read_text(encoding="utf-8")).get("selesai")
    except (OSError, ValueError):
        pr = False
    return {"klasifikasi": status_klasifikasi(p), "proyeksi": bool(pr),
            "laporan": any((p.output / "laporan").glob("*.pdf")) if (p.output / "laporan").exists() else False}


def menu_proyek(folder):
    from proyek import Proyek
    p = Proyek(folder)
    if not os.environ.get("BHUMI_DATA_LURING"):
        lama = baca_ingatan().get("data_pendukung")
        if lama and not periksa_data_pendukung(Path(lama)):
            os.environ["BHUMI_DATA_LURING"] = lama
    urut = True                              # proyek baru: langkah dijalankan berurutan tanpa menu
    while True:
        p = Proyek(folder)
        s = status_proyek(p)
        if urut and not s["klasifikasi"]:
            if not langkah_klasifikasi(p):
                urut = False
                continue
            langkah_hasil(p)
            if not tanya_ya("Lanjut ke langkah 6 (proyeksi)?" if len(p.tahun) > 1 else "Lanjut ke menu proyek?", True):
                urut = False
                continue
            if len(p.tahun) > 1:
                langkah_proyeksi(Proyek(folder))
            urut = False
            continue
        urut = False
        tanda = lambda b: warna("[selesai]", "ok") if b else warna("[belum]", "redup")
        judul(None, f"Menu proyek: {p.nama}", f"Folder proyek: {p.folder}")
        opsi = [f"Langkah 4  Jalankan klasifikasi {tanda(s['klasifikasi'])}",
                "Langkah 5  Lihat hasil klasifikasi",
                "Langkah 5  Tambah atau ganti poligon digitasi, lalu klasifikasi ulang",
                "Langkah 5  Buat bahan digitasi (citra warna asli + templat poligon)",
                f"Langkah 6  Proyeksi lahan terbangun {tanda(s['proyeksi'])}",
                "Langkah 7  Uji akurasi (titik uji acak / verifikasi lapangan)",
                f"Langkah 8  Buat laporan PDF dan Excel {tanda(s['laporan'])}",
                "Buka folder proyek di File Explorer",
                "Kembali ke menu utama"]
        saran = 1 if not s["klasifikasi"] else 5 if (len(p.tahun) > 1 and not s["proyeksi"]) else 7 if not s["laporan"] else 9
        i = pilih("Apa yang ingin Anda lakukan?", opsi, saran)
        if i == 0:
            if langkah_klasifikasi(p):
                langkah_hasil(p)
        elif i == 1:
            langkah_hasil(p)
        elif i == 2:
            langkah_poligon(p)
        elif i == 3:
            langkah_bahan_digitasi(p)
        elif i == 4:
            langkah_proyeksi(p)
        elif i == 5:
            langkah_uji(p)
        elif i == 6:
            langkah_laporan(p)
        elif i == 7:
            os.startfile(p.folder) if hasattr(os, "startfile") else tulis(str(p.folder))
            continue
        else:
            return
        lanjut()


def daftar_proyek(induk):
    out = []
    for d in sorted(induk.glob("*/proyek.yaml"), key=lambda f: -f.stat().st_mtime):
        try:
            import yaml
            c = yaml.safe_load(d.read_text(encoding="utf-8")) or {}
        except Exception:                                                   # noqa: BLE001
            continue
        if c.get("sumber_citra") == "unggah":            # hanya proyek citra milik sendiri yang bisa jalan tanpa internet
            out.append((d.parent, c.get("nama") or d.parent.name, c.get("tahun") or []))
    return out


def main():
    print(warna("\n" + "=" * LEBAR, "judul"))
    print(warna(" BHUMILENS LOKAL - pemetaan dan proyeksi tutupan lahan tanpa internet", "judul"))
    print(warna("=" * LEBAR, "judul"))
    tulis("Program ini memandu Anda langkah demi langkah dengan pertanyaan. Siapkan: (1) citra satelit GeoTIFF per tahun, "
          "(2) batas wilayah (opsional), (3) folder data pendukung berisi DEM dan peta acuan, serta bila ada: LBS, "
          "poligon digitasi, RBI, RTRW, dan LP2B. Jawaban dalam tanda [ ] adalah pilihan bawaan; cukup tekan Enter "
          "untuk memakainya. Program dapat ditutup kapan saja; pekerjaan dilanjutkan dari menu 'Lanjutkan proyek'.",
          menjorok=1)
    induk = Path(baca_ingatan().get("folder_hasil") or folder_proyek_bawaan())
    while True:
        i = pilih("Menu utama:", ["Mulai proyek baru", "Lanjutkan proyek yang sudah ada",
                                  f"Ganti folder penyimpanan proyek (sekarang: {induk})", "Keluar"])
        if i == 0:
            induk.mkdir(parents=True, exist_ok=True)
            folder = langkah_proyek_baru(induk)
            if folder:
                menu_proyek(folder)
        elif i == 1:
            ada = daftar_proyek(induk)
            if not ada:
                peringatan(f"Belum ada proyek citra milik sendiri di {induk}.")
                continue
            j = pilih("Pilih proyek:", [f"{n} ({', '.join(map(str, t))}) - {f.name}" for f, n, t in ada] + ["Kembali"])
            if j < len(ada):
                menu_proyek(ada[j][0])
        elif i == 2:
            induk = tanya_path("Masukkan path folder penyimpanan proyek", "folder")
            simpan_ingatan(folder_hasil=str(induk))
        else:
            tulis("Terima kasih. Sampai jumpa.", menjorok=1)
            return


if __name__ == "__main__":
    try:
        import rasterio  # noqa: F401  (rasterio sebelum geopandas)
        main()
    except KeyboardInterrupt:
        print()
        peringatan("Program dihentikan. Pekerjaan yang sudah selesai tersimpan; jalankan lagi lalu pilih "
                   "'Lanjutkan proyek yang sudah ada'.")
    except EOFError:
        print()
