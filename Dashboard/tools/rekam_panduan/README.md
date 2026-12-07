# Perekam video panduan BhumiLens

Membuat ulang video di `web/panduan/` secara otomatis: Chrome headless menjalankan skenario
(klik, ketik, unggah berkas, menggambar di peta) dengan kursor tiruan dan sorotan, layar direkam
(CDP screencast), lalu dirakit menjadi MP4 dengan ffmpeg. Teks keterangan (ID & EN) dan daftar bagian
video ditulis dari skenario yang sama, sehingga selalu sinkron dengan videonya. Setiap skenario direkam
**dua kali**: tampilan + keterangan bahasa Indonesia (`<id>.id.mp4`) dan English (`<id>.en.mp4`);
halaman Panduan memutar versi yang sesuai bahasa tampilan.

| Berkas | Isi |
|---|---|
| `skenario.mjs` | 9 skenario video, termasuk teks keterangan `r.cap(id, en)` dan bagian video `r.bab(id, en)` |
| `lib.mjs` | Chrome + CDP, overlay kursor/klik/sorotan, perakitan MP4 + `.vtt` |
| `daftar.mjs` | menyalin hasil ke `web/panduan/` dan menyusun `daftar.json` (judul & ringkasan video) |
| `siapkan_data.py` | data contoh: potongan citra Denpasar 2016/2021, batas Sarbagita & Kota Denpasar, poligon berkolom teks (ID: kolom `Lahan`; EN: kolom `LandCover`) |

Folder kerja: `%LOCALAPPDATA%\BPN_Dashboard\rekam_panduan\` (data contoh, frame, profil Chrome,
hasil), di luar Google Drive. Proyek yang dipakai: `sarbagita_2016_2021` (demo) dan `karawang_2026-10-13`.
Skenario **tidak** membuat proyek baru dan tidak mengunduh dari GEE (berhenti di tombol "Buat proyek
dan jalankan").

## Cara membuat ulang

Kebutuhan: Node.js 22+ (WebSocket bawaan), Google Chrome, ffmpeg (path di `lib.mjs` atau env `FFMPEG`).

```
:: 1. data contoh (sekali saja), dari folder Dashboard
jalankan.bat tools\rekam_panduan\siapkan_data.py

:: 2. server khusus perekaman di port 8799 (server utama 8765 tidak terganggu)
set BHUMI_PORT=8799 && jalankan.bat server.py

:: 3. di jendela lain, dari folder tools\rekam_panduan
node skenario.mjs                      :: semua video, dua bahasa
node skenario.mjs 07_unduh 03_unggah_batas   :: video tertentu
node skenario.mjs 07_unduh --lang=en  :: satu bahasa saja
node daftar.mjs                        :: salin ke web\panduan + perbarui daftar.json
```

Satu video ±30–90 detik perekaman. Video berukuran 1920×1200 (viewport 1440×900), H.264, tanpa suara.
Bila tampilan berubah (id elemen), sesuaikan selector di `skenario.mjs`. Selector sengaja tidak memakai
teks tombol (kunci `data-l`, kunci kelompok unduhan, status `S.cakup`) agar sama untuk kedua bahasa;
nama tombol di keterangan EN harus sama dengan kamus `web/i18n.js`.

## Catatan 2026-11-18
- Keterangan ditahan minimal sesuai kecepatan baca (`CPS` = 16 huruf/detik, 2,5–10 dtk) di `lib.mjs` (`tahanCap`).
- Galat JavaScript halaman selama rekaman dicatat ke `rekam/galat_js.log` dan konsol (sekaligus uji UI).
- Video 03 memuat bagian batas administrasi BIG. Bila layanan BIG tidak terjangkau saat merekam, jalankan server
  rekam dengan tiruan layanan (batas_big._minta diganti pembaca batas desa BIG lokal); video 2026-11-18 direkam
  dengan tiruan berisi data desa BIG Bali (Sarbagita) dan daftar 38 provinsi.
- Video 09 (uji akurasi) memakai proyek demo; tidak menekan tombol yang menimpa hasil demo.

## Catatan 2026-11-25
- Langkah 1 berubah (tahun target + interval; tombol jenis citra + pratinjau warna): video 02 dan 04 direkam ulang; video 05 memakai tahun manual 2016/2021 (`#pakaiManual`) sebelum perekaman.

## Catatan 2026-12-07
- Layanan BIG asli sudah terjangkau dari laptop: video 03 direkam ulang tanpa tiruan (Badung + Kota Denpasar,
  2 wilayah, 52.342 ha, 105 desa). Cache daftar provinsi tiruan dipindah keluar dari `batas_big/daftar/`.
- Skenario 03: pilihan kabupaten digulir ke tampilan daftar (`scrollIntoView`) sebelum diklik; tanpa itu klik ke
  "Kota Denpasar" (di bawah batas daftar) mengenai "Pilih semua" sehingga seluruh Bali terpilih.
- Video 05 (poligon digitasi) masih menampilkan unggah poligon di langkah 3; sejak 1 Des poligon diunggah dari
  panel langkah 4 ("Unduh bahan digitasi") -> perlu skenario baru.
- Video 05 (2026-12-07) direkam ulang untuk alur baru (poligon di panel langkah 4). Butuh proyek rekaman
  `sarbagita_poligon` = salinan `proyek/sarbagita_2016_2021` tanpa `poligon_uji`, akurasi, verifikasi, dan proyeksi
  (berkas besar di-hardlink, hanya dibaca), di `%LOCALAPPDATA%\BPN_Dashboard\rekam_panduan\proyek`. Server rekaman:
  `set BHUMI_PORT=8799 && set BHUMI_PROYEK=%LOCALAPPDATA%\BPN_Dashboard\rekam_panduan\proyek && jalankan.bat server.py`.
  Tombol Simpan tidak diklik di video (agar salinan tidak diproses ulang).
