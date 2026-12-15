# BhumiLens — Dashboard Klasifikasi & Proyeksi Tutupan Lahan

Dashboard lokal dengan alur BhumiLens (satu layar: langkah di kiri, peta di tengah, hasil di panel
bawah peta). Klasifikasi 4 kelas memakai script `Draft/Klasifikasi/src` **apa adanya** (adaptor,
tidak disalin). Proyeksi lahan terbangun memakai `engine/proyeksi.py`: metode sama dengan
`Draft/Proyeksi` (02–05), versi generik untuk AoI mana pun (kode Draft/Proyeksi tidak dipakai/diubah).

1. **Sumber citra**: otomatis Sentinel-2 dari GEE (kemarau + hujan, 10 m), **atau unggah citra
   sendiri** (GeoTIFF apa pun: Sentinel, Landsat, PlanetScope, SPOT, foto udara, drone RGB; templat
   band atau atur sendiri; resolusi kerja bisa dipilih). DEM & Dynamic World selalu dari GEE ke
   grid citra itu (diunduh 10 m, diselaraskan lokal bila grid lebih halus).
2. **Wilayah**: menyesuaikan sumber citra.
   - GEE: wilayah wajib (unggah batas gpkg/geojson/kml/zip-shp, atau gambar di peta); citra diambil
     mengikuti wilayah (+1 km di tepi).
   - **Pilih batas administrasi (BIG)**, khusus Indonesia: Provinsi -> Kabupaten/kota -> (Kecamatan) -> (Desa),
     satuan rekap kab/kota (bawaan), kecamatan, desa, atau satu wilayah. `engine/batas_big.py` membaca layanan
     `BATASWILAYAH/BATAS_DESAKEL_AR` (geoservices.big.go.id); kecamatan/kab/provinsi = gabungan desa. Cache di
     `%LOCALAPPDATA%\BPN_Dashboard\batas_big` (daftar 30 hari, geometri per kab/kota 90 hari). Hasilnya diperlakukan
     seperti berkas unggahan; batas desa terpilih disimpan ke proyek sebagai `batas_desa.gpkg` (rekap per
     desa/kecamatan di proyeksi tanpa RBI). Batas luas tetap 2 juta ha (`BATAS_MAKS_HA`).
   - Citra unggahan: wilayah = **irisan jejak data semua citra** (bukan kotak file). Batas yang
     diunggah/digambar opsional, hanya untuk memotong & merekap per wilayah, dan otomatis dipotong ke
     irisan itu (wilayah tanpa citra dibuang). Jejak & persen tertutup tampil di peta sebelum proyek dibuat.
   - CRS masukan apa pun; semua diproses & ditulis dalam UTM WGS84 (zona dari titik tengah).
3. **Data pendukung (opsional)**: LBS (juri kelas 4) dan poligon digitasi manual (**satu isian per tahun citra**).
4. **Jalankan**: unduh GEE → klasifikasi, dengan progres.
5. **Baca hasil**: lapisan peta (klasifikasi, perubahan, confidence, citra), Ringkasan, Akurasi,
   Luas, Perubahan, Pemeriksaan otomatis. **Unduh berkas…**: pilih kelompok/berkas (hasil, pemeriksaan,
   proses klasifikasi & proyeksi, citra, data pendukung GEE, batas & unggahan, log) dengan ukuran tiap berkas;
   perkiraan waktu = pengemasan + unduhan (kecepatan jaringan diukur saat jendela dibuka). Zip disusun di
   latar (`%LOCALAPPDATA%\BPN_Dashboard\zip\`, dihapus setelah 3 jam; GeoTIFF disimpan tanpa kompresi ulang)
   dengan progres, lalu diunduh browser.
   **Unduh laporan…**: laporan PDF (siap baca/cetak) atau Excel (satu sheet per tabel) berisi Klasifikasi,
   Proyeksi, atau Lengkap: luas, matriks perubahan, peta, confusion matrix, OA/Kappa/PA/UA, cross validation,
   uji titik/verifikasi lapangan, proyeksi per skenario & wilayah, validasi model (FoM, AUC), faktor pendorong,
   laju Markov, penghambat, masing-masing dengan penjelasan cara membaca; bahasa mengikuti tampilan (ID/EN);
   salinan di `output/laporan/` (`engine/laporan.py`).
6. **Proyeksi** (proyek dengan ≥ 2 tahun peta): periode kalibrasi, jumlah langkah, ANN pembanding
   (opsional), RBI & RTRW (opsional, dengan pemetaan nilai RTRW → lindung/KP2B/perkotaan). Hasil:
   lapisan peta (proyeksi per tahun, terbangun baru, kesesuaian, penghambat) + tab Proyeksi
   (hasil per skenario/wilayah/desa, validasi blok spasial, koefisien & permutation importance).

**Sumber data otomatis: Google Earth Engine atau sumber terbuka (2026-11-16).** Di langkah 1 ada pilihan
"Sumber data otomatis" (disimpan sebagai `sumber_data` di `proyek.yaml`, satu sumber untuk semua tahun):

| | Google Earth Engine (bawaan, `gee_unduh.py`) | Sumber terbuka tanpa akun (`terbuka_unduh.py`) |
|---|---|---|
| Akses | perlu login + ID project GEE | tanpa akun: katalog STAC Microsoft Planetary Computer (`requests`) + baca COG (rasterio) |
| Citra | Sentinel-2 L1C harmonized, Cloud Score+, median musim | Sentinel-2 L2A, masking SCL, median musim (dihitung di laptop, offset −1000 baseline ≥ 04.00 dikoreksi) |
| DEM | Copernicus GLO-30 | Copernicus GLO-30 (produk sama; lereng Horn di 30 m) |
| Juri sampel `dw_<th>.tif` | Dynamic World | kesepakatan Esri/IO LULC tahunan (2017–2023, tahun terdekat) + ESA WorldCover (2020/2021): peluang 100 bila sepakat, 50 bila tidak, format 15 band sama |
| Pembanding WorldCover | independen | **tidak independen** (WorldCover ikut menjadi juri; diberi catatan) |
| Open Buildings (proyeksi) | ada | dilewati |

Berkas keluaran sama nama, band, dan grid-nya, sehingga `Klasifikasi/src` tidak diubah. Catatan produk/tahun
yang dipakai: `data/sumber_terbuka.json`. Angka akurasi jalur GEE tidak berlaku untuk jalur terbuka; uji dengan
poligon uji. Jalur terbuka lebih lambat untuk wilayah luas. Server tanpa `gee_project` otomatis memilih sumber terbuka.

**Bahasa tampilan Indonesia / English (2026-10-13).** Tautan "English" / "Bahasa Indonesia" di kepala halaman
(disimpan di localStorage `bhumi_bahasa`). `web/i18n.js` menerjemahkan teks yang tampil (kamus persis + pola `{0}`,
per kalimat dan per butir daftar; MutationObserver untuk teks baru); angka ikut format bahasa. Teks sumber tetap
bahasa Indonesia; teks baru di app.js/server perlu ditambahkan ke `KAMUS` di `i18n.js`. Data pengguna (nilai RTRW,
nama berkas/wilayah) dan sebagian pesan galat server sengaja tidak diterjemahkan. Cek cakupan: pindai mode English
dengan Chrome headless (lihat Log 2026-10-13 di CLAUDE.md).

**Perkiraan kesesuaian tanpa poligon (2026-10-13).** Tahap ketiga proses klasifikasi (`engine/worldcover.py`)
mengunduh ESA WorldCover 10 m (v100 2020 / v200 2021, edisi terdekat tiap tahun peta; dipetakan ke 4 kelas) dan
membandingkannya dengan peta → `output/2_cek/kesesuaian_worldcover.json` (kesesuaian, kelas 3+4 digabung, kappa,
per kelas dua arah). Ditampilkan di Ringkasan bila belum ada poligon uji, dan di tab Akurasi di bawah akurasi
terukur, berlabel "belum terverifikasi". **Bukan akurasi**: WorldCover juga keliru (±75%) dan menyebut pekarangan
berpohon "pohon" (kelas 4 menurut kita). Uji: Sarbagita 2021 akurasi terukur 97,5% vs kesesuaian 78,2% (95,4% bila
3+4 digabung); Karawang 2022 68,8% vs 77,0% (79,4%). Tidak pernah menggagalkan proses.

**Metode sampel** (otomatis): ada poligon digitasi → **gabungan** (konsensus DW + LBS + poligon
`peran=latih`; akurasi hanya dari poligon `uji`; tanpa kolom `peran` dibagi otomatis 70/30 per
kelas per tahun). Tanpa poligon → **konsensus** (tanpa angka akurasi).

## Menjalankan

Klik ganda `Mulai_Dashboard.bat`, atau dari PowerShell di folder ini:

```
.\jalankan.bat server.py        # lalu buka http://127.0.0.1:8765
```

Sekali saja di laptop baru: login Earth Engine.

```
.\jalankan.bat -c "import ee; ee.Authenticate(auth_mode='localhost')"
```

ID project GEE diatur di `pengaturan.yaml`.

## Struktur

| Path | Isi |
|---|---|
| `server.py` | server HTTP lokal (pustaka standar) + API |
| `bhumilens_lokal.py`, `BhumiLens_Lokal.bat` | BhumiLens tanpa internet: tanya-jawab path berkas di jendela perintah, alur 7 langkah + laporan |
| `web/` | tampilan (HTML/CSS/JS, Leaflet dari CDN) |
| `web/panduan.js`, `web/panduan/` | halaman **Panduan** (9 video cara pakai + teks keterangan ID/EN `.vtt`, daftar di `daftar.json`) |
| `tools/rekam_panduan/` | perekam otomatis video panduan (Chrome headless + ffmpeg); lihat README di folder itu |
| `engine/proyek.py` | folder proyek per AoI: `proyek.yaml`, batas, grid tetap UTM 10 m |
| `engine/terbuka_unduh.py` | alternatif tanpa GEE: Sentinel-2 L2A, DEM, pengganti Dynamic World dari Planetary Computer |
| `engine/gee_unduh.py` | unduh citra/DEM/DW dari GEE (setara `Klasifikasi/gee/01–03.js`, terverifikasi identik) |
| `engine/klasifikasi.py` | adaptor: menjalankan `Klasifikasi/src` 01c → 02 → 03 → 06 dengan path proyek |
| `engine/hasil.py` | baca luas/akurasi, pemeriksaan otomatis (QC), tile peta |
| `engine/laporan.py` | laporan PDF (reportlab) & Excel (openpyxl) dari berkas hasil; `jalankan.bat engine\laporan.py <proyek> [klasifikasi\|proyeksi\|lengkap] [pdf\|xlsx] [id\|en]` |
| `engine/proyeksi.py` | proyeksi lahan terbangun: faktor → penghambat → model + uji blok → proyeksi skenario; pembaca RBI (zip gdb/shp, folder, gpkg) & RTRW |
| `engine/baca_citra.py` | pengenal & penyeragam citra untuk BhumiLens Lokal: paket Landsat/Sentinel-2 mentah, berkas tunggal, mozaik, sensor campuran |
| `engine/unggah.py` | menyiapkan AoI, LBS, poligon digitasi (bagi latih/uji), citra unggahan (templat band, grid, reproyeksi) |
| `proyek/<nama>_<tanggal>/` | satu folder per proyek: `data/` (unduhan GEE), `output/` (hasil), `unggahan/` |
| `.pylib/` | pustaka Python tambahan (earthengine-api, rasterio, scikit-learn, dll.) |

File kerja unduhan (`*.part.tif`) ditulis di `%LOCALAPPDATA%\BPN_Dashboard\unduh\` lalu dipindah
ke proyek setelah lengkap, karena folder ini disinkronkan Google Drive.

## Panduan video

Tautan **Panduan** di kepala halaman membuka 9 video singkat: mengenal tampilan,
proyek Sentinel-2 + gambar wilayah, batas wilayah (unggah berkas atau batas administrasi BIG), unggah citra sendiri,
poligon digitasi + templat latih/uji, proyeksi (BAU & LP2B dilindungi), unduh berkas, proyek tersimpan & bahasa,
uji akurasi (titik uji acak, titik verifikasi lapangan, hitung hasil). Diperbarui 2026-11-18. Teks keterangan tampil di bawah video (bahasa mengikuti
pilihan tampilan) dan bisa juga ditampilkan di atas video. Tautan langsung: `/?panduan=04_unggah_citra`.
Bila tampilan dashboard berubah, buat ulang videonya dengan `tools/rekam_panduan/`.

## Berbagi dengan rekan di jaringan yang sama

1. Pastikan `kata_sandi` di `pengaturan.yaml` terisi (wajib; server menolak berbagi tanpa sandi).
2. Klik ganda `Bagikan_Dashboard.bat`. Saat pertama kali, Windows Firewall akan bertanya: pilih
   **Private networks** lalu **Allow access**.
3. Kirim alamat yang tampil di jendela (mis. `http://192.168.x.x:8765`) dan kata sandinya ke rekan.
   Nama pengguna bebas diisi apa saja.
4. Tutup jendela untuk berhenti berbagi.

Catatan: semua proses memakai akun/kuota GEE dan laptop pemilik server; proyek rekan tersimpan di
`proyek/`. Sandi dikirim tanpa enkripsi (HTTP), jadi hanya untuk jaringan kantor/rumah yang tepercaya.

## Tanpa internet: BhumiLens Lokal (tanya-jawab)

Untuk komputer tanpa internet: klik ganda **`BhumiLens_Lokal.bat`** (`bhumilens_lokal.py`). Program bertanya
satu per satu dalam bahasa sehari-hari, misalnya "Masukkan path file citra tahun 2021 (musim kemarau)", lalu
menjalankan seluruh tahapan berurutan dengan mesin yang sama dengan dashboard (`engine/`, mode luring):

1. Sumber citra: path citra per tahun (satu atau dua musim, tahun 1984 ke atas); tahun target proyeksi.
   `engine/baca_citra.py` mengenali:
   - berkas tunggal GeoTIFF/JP2/IMG/ENVI/NITF, atau JPG/PNG dengan world file (kode EPSG ditanyakan bila tidak ada).
     Jenis citra (Sentinel-2, Landsat, PlanetScope, SPOT/Pleiades/CSRT, foto udara/drone) ditebak lalu dikonfirmasi;
     band dapat diatur sendiri untuk citra lain (mis. RapidEye 5 band);
   - unduhan mentah Landsat Collection 2 (TAR/folder/satu berkas band; Level-2 SR, atau Level-1 + MTL menjadi
     reflektan TOA) dan Sentinel-2 (ZIP/folder .SAFE L1C/L2A, termasuk offset baseline 04.00);
   - beberapa scene/ubin per tahun (digabung menjadi mozaik). ECW/MrSID ditolak dengan saran simpan ulang ke GeoTIFF.
   Citra berbeda sensor atau berkas majemuk diseragamkan menjadi GeoTIFF reflektan x10000 dengan band yang dimiliki
   semua tahun; resolusi kerja ditanyakan bila resolusi antar citra berbeda.
2. Wilayah: path batas (SHP/GPKG/GeoJSON/KML/ZIP) atau dikosongkan (wilayah = cakupan citra).
3. Data pendukung: folder DEM + peta acuan (sekali, diingat), LBS dan poligon digitasi (opsional).
4. Klasifikasi → 5. Hasil (luas, akurasi, letak berkas; tambah poligon digitasi + klasifikasi ulang, bahan digitasi)
   → 6. Proyeksi (RBI, RTRW dengan saran pemetaan zona otomatis, LP2B, ANN, faktor koreksi; semuanya opsional;
   pembanding Open Buildings dilewati karena memerlukan internet) → 7. Uji akurasi (titik uji acak, desain titik
   verifikasi lapangan, hitung hasil lapangan) → 8. Laporan PDF dan Excel.

Folder data pendukung disiapkan sekali di komputer yang terhubung internet, lalu disalin:

```
.\jalankan.bat tools\siapkan_data_luring.py D:\data_pendukung --provinsi Bali
```

Proyek tersimpan di folder `proyek/` yang sama dengan dashboard (bisa diganti dari menu), sehingga dapat dibuka
di kedua aplikasi. Program dapat ditutup kapan saja; pilih "Lanjutkan proyek yang sudah ada" untuk meneruskan.

## Tanpa dashboard (terminal)

```
.\jalankan.bat engine\proyek.py proyek\nama --aoi batas.gpkg --tahun 2016 2021 --gee-project <id>
.\jalankan.bat engine\gee_unduh.py proyek\nama
.\jalankan.bat engine\klasifikasi.py proyek\nama
.\jalankan.bat engine\proyeksi.py proyek\nama      # pengaturan di proyek\nama\proyeksi.yaml
```

## Masukan opsional

- **LBS**: juri sampel kelas 4. Tanpa LBS kelas 4 hanya dari Dynamic World (lemah untuk sawah).
- **Poligon digitasi — format bebas (2026-10-13)**: setelah diunggah, dashboard menampilkan kolom kandidat +
  nilai unik dan menebak padanan kelas (angka 1–4 atau nama: air/tambak, bangunan/permukiman, hutan/mangrove,
  sawah/semak, dll.; `unggah.info_poligon`, `KATA_KELAS`); pengguna memeriksa/mengubah per nilai, poligon
  tampil berwarna di peta, dan pemeriksaan otomatis memberi peringatan (kelas kosong, < 10/30 poligon,
  poligon < 100 m², di luar wilayah). Pemetaan dikirim sebagai `poligon_tahun: {th: {token, kolom, peta}}`.
  Templat siap pakai (ikut dalam paket "Unduh bahan digitasi" di langkah 4): `web/templat_poligon_digitasi.gpkg` dan `web/templat_poligon_digitasi_shp.zip`
  (Shapefile + .qml + PETUNJUK.txt), EPSG:4326, kolom `kelas` (ValueMap 1–4 + warna), `peran` (latih/uji/kosong = 70:30 otomatis),
  `catatan`. Dibuat ulang dengan `tools/buat_templat_poligon.py` (gaya diambil dari layer_styles gpkg).
  Langkah 7 = **Uji akurasi**: A titik uji acak dari citra (isian pelabel → `POST /api/proyek/<id>/titik_uji/hitung`, kunci titik uji
  otomatis jadi titik desain, padanan 5 m), B titik verifikasi lapangan, C hitung hasil lapangan; tab Akurasi hanya berisi tautan ke A.
- **Poligon digitasi (format baku)**: satu berkas per tahun citra (kolom `kelas` 1–4, opsional `peran` latih/uji;
  kolom `tahun` tidak wajib — bila ada dan berisi beberapa tahun, hanya baris tahun isian yang dipakai,
  bila hanya berisi tahun lain ditolak). Multipolygon (mis. keluaran SCP) dipecah jadi poligon tunggal;
  id = tahun×10000 + urutan. API lama (`poligon_uji`, satu berkas berkolom tahun) tetap diterima. Poligon `latih`
  ikut melatih model (opsi gabungan), poligon `uji` hanya untuk akurasi. Tanpa poligon, akurasi
  tidak dihitung.

## Proyeksi

Metode (keputusan 2026-10-12 di `Draft/Proyeksi`): hanya Veg. Tertutup/Kelas 4 → Terbangun, terbangun
permanen; laju Markov per wilayah (kolom `wilayah` batas proyek) × luas kelas asal; lokasi = regresi
logistik biner (utama) atau ANN MLP (pembanding), alokasi ranking satu langkah per periode; uji blok
spasial 2 km (FoM, Kappa simulasi, AUC, PA/UA, r sel 1 km vs tanpa perubahan & acak).

| Data | Selalu | Bila diunggah |
|---|---|---|
| Faktor | jarak ke terbangun, proporsi terbangun 510 m, kelas asal, lereng, elevasi | RBI: jarak jalan lokal & utama, pusat kab/kota, fasilitas umum |
| Penghambat mutlak | badan air, lereng ≥ 40% | RBI: sempadan pantai 100 m, sempadan sungai PP 38/2011; RTRW: kawasan lindung & RTH |
| Skenario | BAU (LBS hanya untuk rekap; skenario LBS_dilindungi dihapus 2026-11-18) | LP2B_dilindungi (LP2B unggahan atau KP2B RTRW) |
| Rekap | per wilayah | RBI: per kecamatan & desa (`ADMINISTRASIDESA_AR`); bila tidak ada, `batas_desa.gpkg` dari batas BIG langkah 2 |

Tanpa aturan perkotaan RTRW, sempadan sungai perkotaan memakai proksi proporsi terbangun 510 m ≥ 50%.
Pengaturan di `proyek/<id>/proyeksi.yaml`; hasil di `proyek/<id>/output/proyeksi/{1_hasil,2_cek,3_proses}`.

**Koreksi luas (2026-10-13).** `faktor_koreksi` (opsional, isian di langkah 6) mengalikan laju Markov; diisi
dari titik cek berlabel proyek itu sendiri (luas perubahan nyata ÷ luas perubahan peta), tidak dipukul rata
antarwilayah. Kosong = tanpa koreksi. Tahap `open_buildings` membandingkan perubahan → Terbangun di peta dengan
bangunan baru Google Open Buildings Temporal (2016–2023, unduh GEE, disimpan di `3_proses/`) dan memberi
peringatan bila rasio < 0,8; tahap ini tidak pernah menggagalkan proyeksi (alasan dicatat di
`open_buildings.json`). Demo Sarbagita: faktor 0,514 (349 titik cek, `Draft/Proyeksi/src/01c_koreksi_luas.py`),
Open Buildings 3.555 ha vs peta 5.632 ha (rasio 0,63).

**Uji kesetaraan (2026-10-12)** dengan peta `Klasifikasi/output/opsi_gabungan` + data Proyeksi: faktor,
penghambat, laju Markov, AUC/FoM/Kappa simulasi regresi logistik identik; luas proyeksi identik
(35.361 / 39.957 ha); lokasi terbangun baru sama 98–99% (LR) dan 73–88% (ANN, peka sampel latih).
Demo Sarbagita memakai RBI 2016, RBI 2022, RTRW Bali dari `Draft/Proyeksi/data` (hanya dibaca).

## Batasan yang diketahui

- Ambang konsensus & jendela musim disetel di Bali; AoI lain perlu diuji dengan poligon uji.
- Tema gelap saja (warna kelas divalidasi untuk buta warna pada permukaan gelap).
- Citra tanpa NIR/SWIR: saringan spektral sampel dilewati (juri DW + LBS saja); citra beda sensor
  antartahun memunculkan perubahan palsu.
- Unggahan file dialirkan ke `%LOCALAPPDATA%\BPN_Dashboard\unggahan_sementara\` (di luar Google Drive,
  yang menyisipkan `desktop.ini` ke setiap folder) lalu dipindah ke `proyek/<id>/unggahan/`
  (poligon diberi awalan `poligon_<tahun>_`). Bila pembuatan proyek gagal, folder proyek setengah jadi dihapus.
- Salinan peta untuk tile (dengan overview) disimpan di `%LOCALAPPDATA%\BPN_Dashboard\tampilan\`.
- AoI maksimal 2 juta ha per proyek.
- Proyeksi: satu pengundian blok uji (acak tetap 42); proyek dengan resolusi kerja < 10 m memerlukan
  memori besar (jarak & ketetanggaan dihitung di seluruh grid).
