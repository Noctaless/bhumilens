"""
=====================================================================================
API.PY — BACKEND FASTAPI DASHBOARD BHUMILENS (MODE SERVER / DOCKER)
=====================================================================================
Endpoint SAMA dengan server.py (lihat daftar API di docstring server.py), sehingga web/ tidak
berubah. Logika tidak disalin: semua fungsi diambil dari server.py; berkas ini hanya lapisan HTTP.
Perbedaan dengan server.py di laptop:
  - proses berat dikirim ke worker Dramatiq (BHUMI_ANTREAN=1, lihat antrean.py), bukan thread;
  - web/ biasanya disajikan container frontend (Nginx); di sini tetap disajikan sebagai cadangan.

Menjalankan (dari folder Dashboard):
    uvicorn api:app --host 0.0.0.0 --port 8000 --workers 1
    (--workers 1 wajib: status penyusunan zip unduhan disimpan di memori proses)
=====================================================================================
"""
import base64, hmac, json, mimetypes, os, shutil, time, uuid, zipfile

from fastapi import Depends, FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

import server as inti                     # ATUR, folder, dan seluruh fungsi dashboard
from server import hasil, unggah, proyeksi, validasi, batas_big, laporan

app = FastAPI(title="BhumiLens API", version="2.0", docs_url="/api/docs", openapi_url="/api/openapi.json",
              redoc_url=None)


# ---------------------------------------------------------------------------------------------
# JSON, galat, kata sandi
# ---------------------------------------------------------------------------------------------
class JSONBhumi(JSONResponse):
    """NaN/Infinity -> null dan huruf non-ASCII apa adanya (sama dengan server.py)."""
    def render(self, isi):
        return json.dumps(inti._tanpa_nan(isi), ensure_ascii=False).encode()


def _json(isi, kode=200):
    return JSONBhumi(isi, status_code=kode)


@app.exception_handler(FileNotFoundError)
async def _tidak_ada(_, e):
    return _json({"galat": f"tidak ditemukan: {e}"}, 404)


@app.exception_handler(ValueError)
@app.exception_handler(KeyError)
async def _salah(_, e):
    return _json({"galat": str(e)}, 400)


@app.exception_handler(Exception)
async def _gagal(_, e):
    import traceback
    traceback.print_exception(e)
    return _json({"galat": str(e)}, 500)


class _PerluSandi(Exception):
    pass


@app.exception_handler(_PerluSandi)
async def _minta_sandi(_, __):
    return Response("Masukkan kata sandi BhumiLens.", 401, media_type="text/plain; charset=utf-8",
                    headers={"WWW-Authenticate": 'Basic realm="BhumiLens", charset="UTF-8"'})


def boleh(request: Request):
    """HTTP Basic, nama pengguna bebas (sama dengan server.py). Kosongkan kata sandi bila login
    ditangani di depan (Nginx/SSO instansi)."""
    sandi = inti.ATUR.get("kata_sandi")
    if not sandi:
        return
    h = request.headers.get("authorization", "")
    if h.startswith("Basic "):
        try:
            diberikan = base64.b64decode(h[6:]).decode("utf-8").partition(":")[2]
        except Exception:                                           # noqa: BLE001
            diberikan = ""
        if hmac.compare_digest(diberikan.encode(), str(sandi).encode()):
            return
        time.sleep(1)                                               # perlambat tebakan kata sandi
    raise _PerluSandi()


AMAN = [Depends(boleh)]


async def _body(request: Request):
    b = await request.body()
    return json.loads(b or b"{}")


def _lampiran(nama):
    return {"Content-Disposition": f'attachment; filename="{nama}"'}


# ---------------------------------------------------------------------------------------------
# Pemeriksaan kesehatan (untuk Docker/Nginx; tanpa kata sandi)
# ---------------------------------------------------------------------------------------------
@app.get("/api/sehat")
def sehat():
    out = {"ok": True, "antrean": inti.ANTREAN, "folder_proyek": str(inti.INDUK)}
    if inti.ANTREAN:
        try:
            import antrean
            br = antrean.dramatiq.get_broker()
            out["redis"] = bool(br.client.ping()) if hasattr(br, "client") else "stub"
        except Exception as e:                                      # noqa: BLE001
            out.update(ok=False, redis=False, galat=str(e))
    return _json(out, 200 if out["ok"] else 503)


# ---------------------------------------------------------------------------------------------
# Unggahan: PUT /api/berkas?nama=&jenis=  (isi = body mentah, dialirkan ke disk)
# ---------------------------------------------------------------------------------------------
@app.put("/api/berkas", dependencies=AMAN)
async def unggah_berkas(request: Request, nama: str = "berkas", jenis: str | None = None):
    n = int(request.headers.get("content-length") or 0)
    token, f = inti.siapkan_unggahan(nama, n)
    tertulis = 0
    try:
        with open(f, "wb") as o:
            async for blok in request.stream():
                tertulis += len(blok)
                if tertulis > inti.MAKS_UNGGAH:
                    raise ValueError("Ukuran berkas melebihi batas 8 GB.")
                o.write(blok)
        if tertulis != n:
            raise ValueError("Unggahan terputus. Silakan unggah ulang.")
    except Exception:
        shutil.rmtree(f.parent, ignore_errors=True)
        raise
    return _json(await run_in_threadpool(inti.periksa_unggahan, token, f, jenis))


# ---------------------------------------------------------------------------------------------
# GET umum
# ---------------------------------------------------------------------------------------------
@app.get("/api/proyek", dependencies=AMAN)
def daftar_proyek():
    return _json(inti.daftar())


@app.get("/api/kecepatan", dependencies=AMAN)
def kecepatan(n: int = 4 * 1024 ** 2):
    return Response(os.urandom(min(n, 16 * 1024 ** 2)), media_type="application/octet-stream",
                    headers={"Cache-Control": "no-store"})


@app.get("/api/zip/{job}", dependencies=AMAN)
def status_zip(job: str):
    return _json(inti.status_zip(job))


@app.get("/api/big/daftar", dependencies=AMAN)
def big_daftar(tingkat: str = "", induk: str = "{}"):
    return _json(batas_big.daftar(tingkat, json.loads(induk or "{}")))


@app.get("/api/templat", dependencies=AMAN)
def templat():
    return _json(unggah.TEMPLAT)


@app.get("/api/kelompok_citra", dependencies=AMAN)
def kelompok_citra():
    return _json(unggah.KELOMPOK)


@app.get("/api/pratinjau_citra", dependencies=AMAN)
def pratinjau_citra(token: str = "", rgb: str = "1,2,3"):
    band = [int(x) for x in rgb.split(",")][:3]
    if len(band) != 3:
        raise ValueError("Parameter rgb berisi tiga nomor band.")
    return Response(unggah.pratinjau_png(inti._dari_token(token), band), media_type="image/png",
                    headers={"Cache-Control": "max-age=300"})


@app.get("/api/pengaturan", dependencies=AMAN)
def pengaturan():
    ln = inti.ATUR["lbs_nasional"] or {}
    return _json({"gee_project": inti.ATUR["gee_project"], "demo_proyek": inti.ATUR["demo_proyek"],
                  "lbs_nasional": {"label": ln.get("label"), "keterangan": ln.get("keterangan")} if ln else None})


# ---------------------------------------------------------------------------------------------
# POST umum
# ---------------------------------------------------------------------------------------------
@app.post("/api/big/batas", dependencies=AMAN)
async def big_batas(request: Request):
    return _json(await run_in_threadpool(inti.batas_dari_big, await _body(request)))


@app.post("/api/cakupan", dependencies=AMAN)
async def cakupan(request: Request):
    return _json(await run_in_threadpool(inti.cek_cakupan, await _body(request)))


@app.post("/api/proyek", dependencies=AMAN)
async def proyek_baru(request: Request):
    return _json(await run_in_threadpool(inti.buat_proyek_baru, await _body(request)))


# ---------------------------------------------------------------------------------------------
# Per proyek: GET
# ---------------------------------------------------------------------------------------------
@app.get("/api/proyek/{pid}", dependencies=AMAN)
def proyek_detail(pid: str):
    return _json(inti.detail(inti._proyek(pid)))


@app.get("/api/proyek/{pid}/statistik", dependencies=AMAN)
def statistik(pid: str):
    return _json(hasil.statistik(inti._proyek(pid)))


@app.get("/api/proyek/{pid}/akurasi", dependencies=AMAN)
def akurasi(pid: str):
    return _json(hasil.akurasi(inti._proyek(pid)))


@app.get("/api/proyek/{pid}/kesesuaian", dependencies=AMAN)
def kesesuaian(pid: str):
    return _json(hasil.kesesuaian(inti._proyek(pid)))


@app.get("/api/proyek/{pid}/aoi", dependencies=AMAN)
def aoi(pid: str):
    return _json(inti.aoi_geojson(inti._proyek(pid)))


@app.get("/api/proyek/{pid}/laporan", dependencies=AMAN)
def unduh_laporan(pid: str, bagian: str = "lengkap", format: str = "pdf", bahasa: str = "id"):
    p = inti._proyek(pid)
    if not any((p.output / "1_hasil").glob("klasifikasi_*.tif")):
        raise ValueError("Belum ada hasil klasifikasi untuk dilaporkan.")
    f = laporan.buat(p, bagian, format, "en" if bahasa == "en" else "id")
    tipe = "application/pdf" if format == "pdf" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return FileResponse(f, media_type=tipe, headers=_lampiran(f.name))


@app.get("/api/proyek/{pid}/berkas", dependencies=AMAN)
def berkas(pid: str):
    return _json(inti.daftar_berkas(inti._proyek(pid)))


@app.get("/api/proyek/{pid}/proyeksi", dependencies=AMAN)
def info_proyeksi(pid: str):
    return _json(inti.info_proyeksi(inti._proyek(pid)))


@app.get("/api/proyek/{pid}/proyeksi/data", dependencies=AMAN)
def data_proyeksi(pid: str, kunci: str = ""):
    return _json(inti.data_proyeksi(inti._proyek(pid), kunci))


@app.get("/api/proyek/{pid}/titik", dependencies=AMAN)
def nilai_titik(pid: str, lon: float, lat: float):
    return _json(hasil.nilai_titik(inti._proyek(pid), lon, lat))


@app.get("/api/proyek/{pid}/validasi", dependencies=AMAN)
def info_validasi(pid: str):
    return _json(inti.info_validasi(inti._proyek(pid)))


@app.get("/api/proyek/{pid}/titik_uji", dependencies=AMAN)
def info_titik_uji(pid: str):
    return _json(validasi.info_titik_uji(inti._proyek(pid)))


@app.get("/api/proyek/{pid}/foto", dependencies=AMAN)
def foto(pid: str, f: str = ""):
    z = inti._validasi_berkas(inti._proyek(pid))["foto"]
    if not z:
        raise FileNotFoundError("foto")
    with zipfile.ZipFile(z) as arsip:
        if f not in arsip.namelist():
            raise FileNotFoundError("foto")
        isi = arsip.read(f)
    return Response(isi, media_type=mimetypes.guess_type(f)[0] or "image/jpeg", headers={"Cache-Control": "max-age=3600"})


@app.get("/api/proyek/{pid}/log", dependencies=AMAN)
def log(pid: str, jenis: str = ""):
    p = inti._proyek(pid)
    berkas = ([proyeksi.folder_keluaran(p) / "log_proyeksi.txt"] if jenis == "proyeksi"
              else [p.folder / "log_proses.txt", p.output / "log_klasifikasi.txt"])
    teks = ""
    for f in berkas:
        if f.exists():
            teks += f"--- {f.name} ---\n" + f.read_text(encoding="utf-8", errors="replace")[-6000:] + "\n"
    return _json({"log": teks.replace("\r", "\n")})


# ---------------------------------------------------------------------------------------------
# Per proyek: POST
# ---------------------------------------------------------------------------------------------
@app.post("/api/proyek/{pid}/jalankan", dependencies=AMAN)
def jalankan(pid: str):
    if not inti.mulai_proses(inti._proyek(pid)):
        return _json({"galat": "proses proyek ini masih berjalan"}, 409)
    return _json({"ok": True})


@app.post("/api/proyek/{pid}/proyeksi", dependencies=AMAN)
async def simpan_proyeksi(pid: str, request: Request):
    d = await _body(request)
    return _json(await run_in_threadpool(inti.simpan_proyeksi, inti._proyek(pid), d))


@app.post("/api/proyek/{pid}/titik_uji/hitung", dependencies=AMAN)
async def hitung_titik_uji(pid: str, request: Request):
    d = await _body(request)
    return _json(await run_in_threadpool(inti.hitung_titik_uji, inti._proyek(pid), d))


@app.post("/api/proyek/{pid}/titik_uji", dependencies=AMAN)
async def buat_titik_uji(pid: str, request: Request):
    d, p = await _body(request), inti._proyek(pid)
    await run_in_threadpool(validasi.titik_uji, p, d)
    return _json(validasi.info_titik_uji(p))


@app.post("/api/proyek/{pid}/validasi/desain", dependencies=AMAN)
async def desain_titik(pid: str, request: Request):
    d, p = await _body(request), inti._proyek(pid)
    await run_in_threadpool(validasi.desain_titik, p, d)
    return _json(inti.info_validasi(p))


@app.post("/api/proyek/{pid}/validasi", dependencies=AMAN)
async def jalankan_validasi(pid: str, request: Request):
    d = await _body(request)
    return _json(await run_in_threadpool(inti.jalankan_validasi, inti._proyek(pid), d))


@app.post("/api/proyek/{pid}/zip", dependencies=AMAN)
async def mulai_zip(pid: str, request: Request):
    return _json(inti.mulai_zip(inti._proyek(pid), await _body(request)))


@app.post("/api/proyek/{pid}/poligon", dependencies=AMAN)
async def simpan_poligon(pid: str, request: Request):
    d = await _body(request)
    return _json(await run_in_threadpool(inti.simpan_poligon, inti._proyek(pid), d))


@app.post("/api/proyek/{pid}/bahan_digitasi", dependencies=AMAN)
def bahan_digitasi(pid: str):
    return _json(inti.mulai_bahan_digitasi(inti._proyek(pid)))


# ---------------------------------------------------------------------------------------------
# Tile peta & unduhan
# ---------------------------------------------------------------------------------------------
@app.get("/tile/{pid}/{lapisan}/{z}/{x}/{y}.png", dependencies=AMAN)
def tile(pid: str, lapisan: str, z: int, x: int, y: int):
    png = hasil.tile(inti._proyek(pid), lapisan, z, x, y)
    if png is None:
        return Response(status_code=204, media_type="image/png")
    return Response(png, media_type="image/png", headers={"Cache-Control": "max-age=60"})


@app.get("/unduh/zip/{job}", dependencies=AMAN)
def unduh_zip(job: str):
    s = inti.ZIP_JOB.get(job)
    f = inti.ZIP_DIR / f"{job}.zip"
    if not s or s["status"] != "siap" or not f.exists():
        return _json({"galat": "berkas unduhan belum siap atau sudah kedaluwarsa"}, 404)
    return FileResponse(f, media_type="application/zip", headers=_lampiran(s["nama_unduh"]))


@app.get("/unduh/{pid}/hasil.zip", dependencies=AMAN)
def unduh_hasil(pid: str):
    p = inti._proyek(pid)
    return Response(inti.hasil_zip(p), media_type="application/zip", headers=_lampiran(f"{p.folder.name}_hasil.zip"))


@app.get("/unduh/{pid}/{jalur:path}", dependencies=AMAN)
def unduh_berkas(pid: str, jalur: str):
    p = inti._proyek(pid)
    f = (p.output / jalur).resolve()
    if not str(f).startswith(str(p.output.resolve())) or not f.is_file():
        return _json({"galat": "file tidak ada"}, 404)
    return FileResponse(f, media_type=mimetypes.guess_type(f.name)[0] or "application/octet-stream",
                        headers=_lampiran(f.name))


# ---------------------------------------------------------------------------------------------
# web/ (cadangan bila tidak ada container frontend). Kata sandi tetap diminta lewat /api.
# ---------------------------------------------------------------------------------------------
if os.environ.get("BHUMI_SAJIKAN_WEB", "1") == "1":
    app.mount("/", StaticFiles(directory=inti.WEB, html=True), name="web")
