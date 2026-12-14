# BhumiLens di Server (Docker Compose)

Panduan memasang dashboard BhumiLens di server Linux, mengikuti rancangan arsitektur Pusdatin
(Nginx → Frontend → Backend FastAPI → Worker Python/Dramatiq/GDAL ↔ Storage).

## 1. Susunan layanan

| Layanan | Image | Port | Isi |
|---|---|---|---|
| `frontend` | `bhumilens-web` (Nginx) | 3005 | Halaman `web/` (HTML + JavaScript, tanpa build). `/api`, `/tile`, `/unduh` diteruskan ke backend. |
| `backend` | `bhumilens-app` | 8000 | FastAPI (`api.py`): endpoint sama dengan `server.py` versi laptop. Dokumentasi API: `/api/docs`. |
| `worker` | `bhumilens-app` | – | Dramatiq (`antrean.py`): unduh citra → klasifikasi → pembanding, serta proyeksi. |
| `redis` | `redis:7-alpine` | – | Antrean tugas backend → worker. |

Backend dan worker memakai **satu image** dan **satu penyimpanan bersama** (`/data`):

```
/data/proyek/<id proyek>/   proyek.yaml, batas, data citra (GeoTIFF), output/ (peta, Excel, laporan), log
/data/lokal/BPN_Dashboard/  unggahan sementara, cache tile & batas BIG, zip unduhan (boleh dihapus kapan saja)
```

PostGIS belum dipakai pada tahap ini: semua hasil masih berupa berkas di `/data/proyek` (lihat bagian 7).

```
Pengguna ─► Nginx Pusdatin (443) ─► frontend:3005 ─┬─► web/ (statis)
                                                   └─► backend:8000 ──► redis ──► worker
                                                          │                         │
                                                          └──────── /data ──────────┘
```

## 2. Kebutuhan server

- Linux x86-64 dengan Docker Engine ≥ 24 dan Docker Compose v2.
- Saran awal: **8 core, 16–32 GB RAM, ±500 GB** penyimpanan. Satu proses klasifikasi satu kabupaten
  ±4–8 GB RAM; jumlah proses bersamaan diatur `BHUMI_THREAD_WORKER`.
- **Akses internet keluar (HTTPS)** dari container worker/backend ke:
  - `earthengine.googleapis.com`, `earthengine-highvolume.googleapis.com`, `oauth2.googleapis.com` (bila memakai GEE);
  - `planetarycomputer.microsoft.com`, `*.blob.core.windows.net` (sumber data terbuka tanpa akun);
  - `geoservices.big.go.id` (pilihan batas administrasi BIG).
  Pembanding ESA WorldCover dan Open Buildings ikut lewat GEE. Peramban pengguna mengambil sendiri
  pustaka Leaflet (`cdnjs.cloudflare.com`) dan peta dasar (OpenStreetMap, Esri).

## 3. Memasang

```bash
git clone <repo> bhumilens && cd bhumilens/Dashboard/deploy
cp .env.contoh .env            # isi kata sandi, ID project GEE, lokasi storage
mkdir -p rahasia               # pengaturan.yaml (opsional) dan gee.json (opsional)
docker compose up -d --build --wait
BHUMI_KATA_SANDI=<sandi di .env> bash uji_asap.sh    # uji asap
```

Buka `http://<server>:3005`. Nginx utama Pusdatin cukup meneruskan semua jalur ke port 3005, dengan:

```nginx
client_max_body_size 8g;        # unggahan citra sampai 8 GB
proxy_request_buffering off;
proxy_read_timeout 3600s;
```

## 4. Pengaturan (`.env`)

| Variabel | Arti |
|---|---|
| `BHUMI_KATA_SANDI` | Kata sandi dashboard (HTTP Basic, nama pengguna bebas). Kosongkan hanya bila login sudah ditangani di depan (SSO). |
| `BHUMI_GEE_PROJECT` | ID project Google Cloud yang terdaftar di Earth Engine. Kosong = sumber data terbuka. |
| `GOOGLE_APPLICATION_CREDENTIALS` | `/rahasia/gee.json` (kunci service account GEE milik instansi). |
| `BHUMI_DATA` | Path storage di server (pemilik UID 1000). Kosong = volume Docker. |
| `BHUMI_RAHASIA` | Folder berisi `pengaturan.yaml` & `gee.json`, dipasang baca-saja. |
| `BHUMI_DEMO` | Nama folder proyek contoh untuk tombol "Coba dengan data contoh". |
| `BHUMI_THREAD_WORKER` | Jumlah proses yang boleh berjalan bersamaan. |

`rahasia/pengaturan.yaml` (opsional) memakai format sama dengan `Dashboard/pengaturan.contoh.yaml`,
terutama untuk **LBS nasional bawaan** (`lbs_nasional.path` menunjuk berkas di dalam `/data` atau `/rahasia`).

**Google Earth Engine.** Buat service account di project Google Cloud instansi, daftarkan project ke
Earth Engine, beri peran *Earth Engine Resource Viewer* dan *Service Usage Consumer*, unduh kuncinya
sebagai `rahasia/gee.json`, lalu isi `BHUMI_GEE_PROJECT` dan aktifkan `GOOGLE_APPLICATION_CREDENTIALS`.

## 5. Memperbarui & merawat

```bash
git pull && docker compose up -d --build --wait     # proses yang sedang berjalan di worker akan terhenti
docker compose logs -f worker                        # log proses
docker compose exec backend python engine/laporan.py /data/proyek/<id> lengkap pdf id   # perintah engine manual
```

- Cadangan: cukup `/data/proyek` (folder `/data/lokal` hanya cache).
- Status proses: `proses.json` di folder proyek (`antre` → `berjalan` → `selesai`/`gagal`). Worker
  memperbarui "detak" tiap 30 detik; bila worker mati, status berubah menjadi `terhenti` setelah 5 menit
  dan pengguna cukup menekan **Jalankan** lagi (berkas yang sudah terunduh tidak diunduh ulang).
- Uji otomatis: setiap push ke `main` di GitHub membangun image dan menjalankan `uji_asap.sh`
  (`.github/workflows/docker.yml`).

## 6. Perbedaan dengan versi laptop

| | Laptop (`server.py`) | Server (`api.py` + `antrean.py`) |
|---|---|---|
| Proses berat | thread di dalam server | worker Dramatiq lewat Redis |
| Halaman web | disajikan `server.py` | container Nginx `frontend` |
| Folder sementara | `%LOCALAPPDATA%\BPN_Dashboard` | `/data/lokal/BPN_Dashboard` |
| Python | QGIS 4.2.2 + `.pylib` | `python:3.12-slim` + `requirements-server.txt` |

Logika tidak digandakan: `api.py` hanya lapisan HTTP yang memanggil fungsi di `server.py` dan `engine/`.

## 7. Belum dikerjakan (menunggu kesepakatan dengan Pusdatin)

1. **Login akun ATR/BPN (SSO)** dan pemisahan proyek per pengguna; saat ini satu kata sandi bersama.
2. **PostGIS**: batas wilayah, LBS nasional, dan rekap per desa/kecamatan bisa dipindah ke PostGIS +
   MVT; peta raster tetap dari tile backend (`/tile/...`) atau COG + TiTiler.
3. Akun/service account GEE instansi (sementara akun pribadi pengembang).
4. Batas ukuran unggahan, kuota ruang per proyek, dan pembersihan proyek lama.
