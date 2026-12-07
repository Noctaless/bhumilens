// Skenario video panduan BhumiLens. Jalankan: node skenario.mjs [nama ...]
import path from "node:path";
import { bukaBrowser, Rekaman, SCR, BASE, sleep } from "./lib.mjs";

const D = f => path.join(SCR, "data_contoh", f);
const DEMO = "#p=sarbagita_2016_2021";
const siapDemo = "document.querySelector('#dock.show') && document.querySelector('#tabProy') && !document.querySelector('#tabProy').hidden";
const lanjut = k => `#${k} .bd > div:last-child button[data-buka]`;

const SKENARIO = {
  async "01_mengenal"(r) {
    await r.buka("", "document.querySelector('#bDemo')");
    await r.mulai();
    await r.bab("Tampilan utama", "Main screen");
    await r.cap("BhumiLens terdiri atas panel langkah kerja di sebelah kiri dan peta di sebelah kanan.",
      "BhumiLens has a step-by-step panel on the left and a map on the right.");
    await r.sorot("aside", 2200, -2);
    await r.cap("Urutan langkah kerja ditampilkan di bawah judul: sumber citra, wilayah, data pendukung, jalankan, hasil, proyeksi, dan uji akurasi.",
      "The workflow steps appear under the title: imagery source, area, supporting data, run, results, projection, and accuracy.");
    await r.sorot("#steps", 3000, -2);
    await r.bab("Membuka contoh", "Opening the example");
    await r.cap("Untuk melihat contoh hasil yang sudah selesai, klik Lihat contoh: Sarbagita.",
      "To see a finished example, click View example: Sarbagita.");
    await r.klik("#bDemo", {jeda: 300});
    await r.tunggu(siapDemo, 90000); await r.tiles(90000); await sleep(1200);
    await r.bab("Lapisan peta", "Map layers");
    await r.cap("Panel di kanan atas berisi lapisan peta: klasifikasi per tahun, perubahan, confidence, citra, dan hasil proyeksi.",
      "The top-right panel lists the map layers: classification per year, change, confidence, imagery, and projection results.");
    await r.sorot("#lyBtns", 3000);
    await r.cap("Klik 2016 untuk menampilkan peta klasifikasi tahun 2016.", "Click 2016 to show the 2016 classification map.");
    await r.klik("#lyBtns button[data-l=\"klasifikasi_2016\"]", {jeda: 300}); await r.tiles(); await sleep(1200);
    await r.cap("Lapisan Perubahan 2016→2021 menampilkan lokasi yang berganti kelas.", "The Change 2016→2021 layer shows where the class changed.");
    await r.klik("#lyBtns button[data-l=\"perubahan\"]", {jeda: 300}); await r.tiles(); await sleep(1500);
    await r.cap("Geser Transparansi untuk membandingkan peta dengan citra satelit di bawahnya.",
      "Drag Opacity to compare the map with the satellite imagery underneath.");
    await r.geser("#op", 0.25, 1300); await sleep(700); await r.geser("#op", 0.85, 1000); await sleep(500);
    await r.klik("#lyBtns button[data-l=\"klasifikasi_2021\"]", {jeda: 300}); await r.tiles();
    await r.bab("Klik di peta", "Clicking the map");
    await r.cap("Tombol ▾ menciutkan panel hasil sehingga peta terlihat lebih luas.", "The ▾ button collapses the results panel so more of the map is visible.");
    await r.klik("#bLipat", {jeda: 800});
    await r.terbang(-8.62, 115.19, 13, 1800);
    await r.cap("Klik di mana saja pada peta untuk melihat kelas, confidence, dan hasil proyeksi di titik tersebut.",
      "Click anywhere on the map to see the class, confidence, and projection result at that point.");
    await r.klikPeta(-8.615, 115.175); await r.tunggu("document.querySelector('.leaflet-popup')", 20000); await sleep(3800);
    await r.klikPeta(-8.64, 115.215); await sleep(3500); await r.js("map.closePopup(), 0");
    await r.klik("#bLipat", {jeda: 800});
    await r.bab("Panel hasil", "Results panel");
    await r.cap("Tab Ringkasan berisi luas setiap kelas dan selisihnya dibanding tahun sebelumnya.",
      "The Summary tab shows the area of each class and its change from the earlier year.");
    await r.sorot("#pK", 2600, 0);
    await r.cap("Tab Akurasi berisi Overall Accuracy, Kappa, serta akurasi tiap kelas dari poligon uji.",
      "The Accuracy tab shows Overall Accuracy, Kappa, and per-class accuracy from the test polygons.");
    await r.klik('#dock nav [data-p="pA"]', {jeda: 2800});
    await r.cap("Tab Luas berisi rekap luas per wilayah, sedangkan tab Perubahan berisi matriks perubahan antartahun.",
      "The Area tab summarises area per region, and the Change tab shows the change matrix between years.");
    await r.klik('#dock nav [data-p="pL"]', {jeda: 2200});
    await r.klik('#dock nav [data-p="pP"]', {jeda: 2400});
    await r.cap("Tab Pemeriksaan mutu berisi peringatan otomatis yang perlu diperhatikan sebelum hasil dipakai.",
      "The Quality checks tab lists automatic warnings to review before using the results.");
    await r.klik('#dock nav [data-p="pQ"]', {jeda: 3000});
    await r.klik('#dock nav [data-p="pK"]', {jeda: 400});
    return r.selesai();
  },

  async "02_proyek_gee"(r) {
    await r.buka("", "document.querySelector('#chTahun input')");
    await r.mulai();
    await r.bab("Langkah 1: Sumber citra", "Step 1: Imagery source");
    await r.cap("Untuk membuat proyek baru, isi nama proyek terlebih dahulu.", "To create a new project, first enter a project name.");
    await r.ketik("#nama", "Denpasar Utara");
    await r.cap("Pilih Citra satelit otomatis (Sentinel-2). Citra diambil sendiri oleh sistem, sehingga Anda tidak perlu menyiapkan citra.",
      "Choose Automatic satellite imagery (Sentinel-2). The system fetches the imagery, so there is nothing to prepare.");
    await r.sorot('label.radio:has(input[value="gee"])', 3200);
    await r.cap("Cukup tentukan sampai tahun berapa proyeksi dibuat dan jarak antartahunnya. Jarak 5 tahun disarankan.",
      "Just choose the year to project to and the interval between years. A 5-year interval is recommended.");
    await r.sorotNyala("#otoTahun .row");
    await r.pilih("#thTarget", "2036", 1200);
    await r.pilih("#thTarget", "2031", 900);
    await r.sorotMati();
    await r.cap("Sistem menghitung sendiri tahun citra yang diunduh. Untuk proyeksi 2031 dengan jarak 5 tahun, citra yang diambil adalah 2021 dan 2026.",
      "The system works out which image years to download. For a 2031 projection with a 5-year interval, it fetches 2021 and 2026.");
    await r.sorot("#iRencana", 3800);
    await r.cap("Catatan di bawahnya menjelaskan dengan bahasa sederhana mengapa jarak 5 tahun disarankan.",
      "The note below explains in plain language why a 5-year interval is recommended.");
    await r.sorot(".catatan-awam", 3600);
    await r.cap("Bila ingin memilih tahun citra sendiri, buka Pengaturan lanjutan di bawahnya.",
      "To choose the image years yourself, open the advanced settings below.");
    await r.sorot("#dtManual", 2600);
    await r.cap("Tempat mengambil citra: Google Earth Engine (disarankan, perlu akun) atau sumber terbuka tanpa akun dari Microsoft Planetary Computer.",
      "Where imagery is taken from: Google Earth Engine (recommended, needs an account) or an open source with no account from Microsoft Planetary Computer.");
    await r.sorot("#sumberData", 3600);
    await r.klik(lanjut("c1"), {jeda: 900});
    await r.bab("Langkah 2: Menggambar wilayah", "Step 2: Drawing the area");
    await r.cap("Wilayah kajian dapat diunggah, dipilih dari batas administrasi BIG, atau digambar. Di sini pilih Gambar di peta.",
      "The study area can be uploaded, chosen from BIG administrative boundaries, or drawn. Here, choose Draw on the map.");
    await r.klik("#tA2", {jeda: 600});
    await r.terbang(-8.625, 115.205, 13, 2000);
    await r.cap("Klik ikon poligon di kiri atas peta, lalu klik sudut-sudut wilayah satu per satu.",
      "Click the polygon icon at the top left of the map, then click the corners of the area one by one.");
    await r.klik(".leaflet-draw-draw-polygon", {jeda: 700});
    const titik = [[-8.598, 115.172], [-8.594, 115.232], [-8.628, 115.243], [-8.652, 115.214], [-8.640, 115.175]];
    for (const [la, lo] of titik) { await r.klikPeta(la, lo, 650); await sleep(250); }
    await r.cap("Klik titik pertama untuk menutup poligon. Setiap bentuk yang digambar menjadi satu wilayah.",
      "Click the first point to close the polygon. Each shape you draw becomes one area.");
    await r.klikPeta(...titik[0], 700); await sleep(900);
    await r.sorot("#iAoi", 1800);
    await r.klik(lanjut("c2"), {jeda: 900});
    await r.bab("Langkah 3: Data pendukung", "Step 3: Supporting data");
    await r.cap("LBS Nasional 2024 dipakai otomatis sebagai acuan kelas sawah. Anda juga dapat mengunggah LBS lain atau tidak memakai LBS.",
      "The national paddy-field baseline (LBS 2024) is used automatically for the paddy class. You can also upload another LBS or use none.");
    await r.sorot("#rLbsN", 3800);
    await r.cap("Poligon digitasi bersifat opsional; caranya dijelaskan pada video tersendiri.",
      "Digitised polygons are optional; they are covered in a separate video.");
    await r.sorot("#polTahun", 2400);
    await r.klik(lanjut("c3"), {jeda: 900});
    await r.bab("Langkah 4: Jalankan", "Step 4: Run");
    await r.cap("Periksa ringkasan proyek sebelum dijalankan.", "Review the project summary before running it.");
    await r.sorot("#rangkum", 3000);
    await r.cap("Klik Buat proyek dan jalankan. Citra diunduh dari Google Earth Engine lalu diklasifikasi; lamanya beberapa menit sampai puluhan menit, tergantung luas wilayah.",
      "Click Create project and run. Imagery is downloaded from Google Earth Engine and classified; it takes a few minutes to tens of minutes depending on the area size.");
    await r.ke("#bRun"); await r.sorot("#bRun", 4800);
    await r.bab("Setelah proses selesai", "When processing finishes");
    await r.cap("Kemajuan tampil pada bilah proses. Setelah selesai, setiap tahap ditandai ✓ dan hasilnya langsung tampil di peta. Contoh: proyek Karawang.",
      "Progress is shown in the progress bar. When finished, each stage is marked ✓ and the results appear on the map. Example: the Karawang project.");
    await r.js("location.hash = 'p=karawang_2026-10-13'");
    await r.tunggu("document.querySelector('#dock.show')", 60000); await r.tiles(60000);
    await r.sorot("#c4 .bd", 4500, 0);
    return r.selesai();
  },

  async "03_unggah_batas"(r) {
    await r.buka("", "document.querySelector('#chTahun input')");
    await r.mulai();
    await r.bab("Unggah batas wilayah", "Upload an area boundary");
    await r.cap("Selain digambar, wilayah kajian dapat berasal dari berkas batas, misalnya batas kabupaten.",
      "Instead of drawing, the study area can come from a boundary file, such as regency boundaries.");
    await r.ketik("#nama", "Sarbagita");
    await r.klik(lanjut("c1"), {jeda: 800});
    await r.cap("Pada langkah 2, pilih Unggah batas wilayah lalu pilih berkasnya. Format yang diterima: GeoPackage, GeoJSON, KML, atau shapefile dalam .zip.",
      "In step 2, choose Upload a boundary and select the file. Accepted formats: GeoPackage, GeoJSON, KML, or a zipped shapefile.");
    await r.sorot("#tA1", 2200);
    await r.unggah("#fAoi", D("batas_sarbagita.gpkg"), 300);
    await r.tunggu("document.querySelector('#iAoi').textContent.startsWith('✓')", 30000); await r.tiles(); await sleep(800);
    await r.cap("Batas tampil di peta. Setiap fitur menjadi satu wilayah; jumlah wilayah, luas, dan zona UTM ditampilkan di bawah isian.",
      "The boundary appears on the map. Each feature becomes one area; the number of areas, total size, and UTM zone are shown below.");
    await r.sorot("#iAoi", 2600);
    await r.cap("Arahkan kursor ke wilayah untuk melihat namanya. Luas hasil klasifikasi nanti direkap per wilayah ini.",
      "Hover over an area to see its name. Classification results will be summarised per area.");
    for (const [la, lo] of [[-8.45, 115.08], [-8.62, 115.21], [-8.47, 115.30]]) {
      const [x, y] = await r.petaXY(la, lo); await r.keXY(x, y, 800); await sleep(1500);
    }
    await r.cap("Sistem koordinat apa pun dapat dipakai; pemrosesan dilakukan dalam UTM.",
      "Any coordinate system works; processing is done in UTM.");
    await sleep(1500);
    await r.bab("Batas administrasi BIG", "BIG administrative boundaries");
    await r.cap("Tanpa berkas pun bisa: pilih Pilih batas administrasi (BIG). Batas resmi Badan Informasi Geospasial diambil langsung dari internet, khusus wilayah Indonesia.",
      "No file needed: choose Choose an administrative boundary (BIG). Official boundaries from the Indonesian Geospatial Information Agency are fetched from the internet, for Indonesia only.");
    await r.klik("#tA4", {jeda: 600});
    await r.tunggu("document.querySelectorAll('#bigProv option').length > 2", 60000); await sleep(500);
    await r.cap("Pilih provinsi, lalu centang satu atau beberapa kabupaten/kota.", "Choose a province, then tick one or more regencies/cities.");
    await r.pilih("#bigProv", "Bali", 300);
    await r.tunggu("document.querySelector('#bigKab input[type=checkbox]')", 60000); await sleep(400);
    for (const k of ["Badung", "Kota Denpasar"]) {     // daftar punya guliran sendiri: gulir pilihan ke tampilan dulu
      await r.js(`document.querySelector('#bigKab input[value="${k}"]').closest('label').scrollIntoView({behavior: "smooth", block: "nearest"})`);
      await sleep(600);
      await r.klik(`#bigKab input[value="${k}"]`, {jeda: 500});
    }
    await r.tunggu(`[...document.querySelectorAll('#bigKab input:checked')].map(c => c.value).sort().join() === 'Badung,Kota Denpasar'`, 5000);
    await r.tunggu("document.querySelector('#bigKec input[type=checkbox]')", 60000); await sleep(400);
    await r.cap("Kecamatan dan desa bersifat opsional. Kosongkan untuk mengambil seluruh kabupaten/kota; kotak Cari membantu bila daftarnya panjang.",
      "Districts and villages are optional. Leave them empty to take the whole regency/city; the Search box helps with long lists.");
    await r.sorot("#bigKecW", 3000);
    await r.cap("Satuan rekapitulasi menentukan pembagian wilayah untuk rekap luas dan laju proyeksi. Per kabupaten/kota disarankan.",
      "The summary unit sets how areas are split for area summaries and projection rates. Per regency/city is recommended.");
    await r.sorot("#bigSatuan", 2800);
    await r.cap("Klik Ambil batas. Batas tampil di peta bersama jumlah desa dan status batasnya; batas yang pernah diambil disimpan agar berikutnya lebih cepat.",
      "Click Get boundary. The boundary appears on the map with the number of villages and their boundary status; fetched boundaries are cached for next time.");
    await r.klik("#bBig", {jeda: 300});
    await r.tunggu("S.big && document.querySelector('#iAoi').textContent.startsWith('✓')", 120000); await r.tiles(); await sleep(800);
    await r.sorot("#iAoi", 3600);
    await r.cap("Klik Lanjut untuk ke langkah berikutnya.", "Click Next to continue.");
    await r.klik(lanjut("c2"), {jeda: 1500});
    return r.selesai();
  },

  async "04_unggah_citra"(r) {
    await r.buka("", "document.querySelector('#chTahun input')");
    await r.mulai();
    await r.bab("Memilih citra sendiri", "Using your own imagery");
    await r.cap("Untuk memakai citra sendiri, isi nama proyek lalu pilih Citra milik pengguna.", "To use your own imagery, enter a project name and choose Your own imagery.");
    await r.ketik("#nama", "Citra Denpasar");
    await r.klik('label.radio:has(input[value="unggah"])', {jeda: 900});
    await r.bab("Mengunggah citra per tahun", "Uploading imagery per year");
    await r.cap("Setiap baris mewakili satu tahun. Isi tahunnya, lalu unggah berkas GeoTIFF citra utama (misalnya komposit musim kemarau).",
      "Each row is one year. Enter the year, then upload the main GeoTIFF (for example a dry-season composite).");
    await r.ketik("#br0 input[type=number]", "2016");
    await r.js(`document.querySelector("#br0 input[type=number]").dispatchEvent(new Event("change", {bubbles: true}))`);
    await r.unggah('#br0 input[data-k="utama"]', D("citra_denpasar_2016_kemarau.tif"), 300);
    await r.tunggu(`document.querySelector('#br0 [data-i="utama"]').textContent.startsWith('✓')`, 60000); await sleep(600);
    await r.cap("Setelah terunggah, jumlah band, tipe data, resolusi, dan sistem koordinat citra ditampilkan.",
      "Once uploaded, the band count, data type, resolution, and coordinate system are shown.");
    await r.sorot('#br0 [data-i="utama"]', 2600);
    await r.cap("Klik + Tambah tahun untuk tahun berikutnya, lalu unggah citranya. Citra musim kedua (misalnya musim hujan) bersifat opsional.",
      "Click + Add year for the next year and upload its image. A second-season image (for example wet season) is optional.");
    await r.klik("#bTambahTahun", {jeda: 600});
    await r.unggah('#br1 input[data-k="utama"]', D("citra_denpasar_2021_kemarau.tif"), 300);
    await r.tunggu(`document.querySelector('#br1 [data-i="utama"]').textContent.startsWith('✓')`, 60000); await sleep(600);
    await r.bab("Jenis citra dan band", "Image type and bands");
    await r.cap("Pilih jenis citra sesuai asalnya. Bila tidak tahu, pilih Saya tidak tahu: sistem menebak jenis citra dari isi berkas.",
      "Choose the image type by its source. If unsure, choose I don't know: the system guesses the type from the file.");
    await r.sorot("#jenisCitra", 3400);
    await r.cap("Hasil tebakan, alasannya, dan susunan band yang dipakai ditampilkan di bawahnya.",
      "The guess, the reason for it, and the band order used are shown below.");
    await r.sorot("#iDeteksi", 3600);
    await r.tunggu("document.querySelector('#pvAsli').complete && document.querySelector('#pvAsli').naturalWidth > 0", 60000);
    await r.cap("Periksa pratinjau warna asli: sawah dan pepohonan tampak hijau, atap dan jalan abu-abu atau cokelat, laut biru gelap.",
      "Check the true-colour preview: rice fields and trees look green, roofs and roads grey or brown, the sea dark blue.");
    await r.sorot("#pratinjau", 4200);
    await r.cap("Bila warnanya tampak aneh, klik Belum, coba susunan lain. Sistem mencoba susunan band lain sampai warnanya wajar.",
      "If the colours look odd, click No, try another band order. The system tries other band orders until the colours look natural.");
    await r.klik("#pvLain", {jeda: 2600});
    await r.klik("#pvLain", {jeda: 2200});
    await r.klik("#pvYa", {jeda: 1200});
    await r.cap("Pengguna yang paham band citra tetap dapat mengatur urutan band dan skala sendiri di Pengaturan lanjutan.",
      "Users familiar with image bands can still set the band order and scale themselves in the advanced settings.");
    await r.sorot("#lanjutanBand", 2600);
    await r.cap("Resolusi kerja dapat dibuat lebih kasar untuk mempercepat proses.", "The working resolution can be made coarser to speed up processing.");
    await r.sorot("#resolusi", 2200);
    await r.klik(lanjut("c1"), {jeda: 600});
    await r.bab("Wilayah: seluruh cakupan citra", "Area: the full image extent");
    await r.tunggu("S.cakup.status === 'ok'", 60000); await r.tiles(); await sleep(500);
    await r.cap("Secara bawaan seluruh cakupan citra dianalisis. Garis kuning adalah jejak tiap citra; area hijau adalah bagian yang memiliki data pada semua tahun.",
      "By default the whole image extent is analysed. Yellow lines are each image's footprint; the green area has data in every year.");
    await r.sorot("#tA3", 2000); await r.sorot("#iCakup", 3000);
    await r.bab("Wilayah: potong dengan batas", "Area: clip to a boundary");
    await r.cap("Untuk menganalisis bagian tertentu saja, pilih Hanya di dalam batas wilayah lalu unggah berkas batas.",
      "To analyse only part of the image, choose Only inside a boundary (upload a file) and upload a boundary file.");
    await r.klik("#tA1", {jeda: 500});
    await r.unggah("#fAoi", D("batas_kota_denpasar.gpkg"), 300);
    await r.tunggu("S.aoi && S.cakup.status === 'ok'", 60000); await r.tiles(); await sleep(500);
    await r.cap("Batas dipotong sesuai cakupan citra. Persentase batas yang tertutup citra ditampilkan di bawahnya.",
      "The boundary is clipped to the image extent, and the share of the boundary covered by imagery is shown below.");
    await r.sorot("#iCakup", 3200);
    await r.bab("Wilayah: gambar area", "Area: draw an area");
    await r.cap("Anda juga dapat menggambar area: pilih Hanya di dalam area yang digambar, klik ikon persegi, lalu seret di peta.",
      "You can also draw the area: choose Only inside the drawn area, click the rectangle icon, then drag on the map.");
    await r.klik("#tA2", {jeda: 700});
    await r.klik(".leaflet-draw-draw-rectangle", {jeda: 600});
    const [x0, y0] = await r.petaXY(-8.635, 115.195), [x1, y1] = await r.petaXY(-8.685, 115.245);
    await r.seret(x0, y0, x1, y1, 1400);
    await r.tunggu("drawn.getLayers().length && S.cakup.status === 'ok'", 60000); await sleep(800);
    await r.sorot("#iAoi", 1500);
    await r.cap("Hanya satu pilihan yang dipakai, yaitu pilihan yang sedang aktif. Klik Lanjut untuk ke data pendukung.",
      "Only the active option is used. Click Next to go on to supporting data.");
    await r.klik(lanjut("c2"), {jeda: 1500});
    return r.selesai();
  },

  // Sejak 2026-12-01 poligon diunggah di panel langkah 4 setelah citra proyek terunduh.
  // Butuh server dengan BHUMI_PROYEK = folder proyek rekaman (salinan Sarbagita tanpa poligon, lihat README).
  async "05_poligon_digitasi"(r) {
    const PP = '#polTahunProyek';
    await r.buka("#p=sarbagita_poligon", "document.querySelector('#dock.show') && !document.querySelector('#polProyek').hidden");
    await r.tiles(90000);
    await r.js("document.querySelector('#dock').classList.remove('show'); document.querySelector('aside').scrollTop = 0"); await sleep(300);
    await r.mulai();
    await r.bab("Poligon digitasi", "Digitised polygons");
    await r.cap("Poligon digitasi manual membuat peta lebih tepat dan memungkinkan akurasi diukur. Poligon ditambahkan di langkah 4, setelah citra proyek selesai diunduh.",
      "Manually digitised polygons make the map more accurate and allow accuracy to be measured. They are added in step 4, once the project imagery has been downloaded.");
    await r.sorot("#kePol", 2500);
    await r.klik("#kePol", {jeda: 900});
    await r.tunggu("!document.querySelector('#c4').classList.contains('closed')", 5000);
    await r.sorot("#polProyek", 3000);
    await r.cap("Peta proyek ini dibuat tanpa poligon, sehingga akurasinya belum terukur. Poligon digambar di atas citra yang sama dengan yang dipakai peta.",
      "This project's map was made without polygons, so its accuracy has not been measured. Polygons are drawn on the same imagery used for the map.");
    await r.sorot("#polKet", 3500);
    await r.bab("Bahan digitasi", "Digitising kit");
    await r.cap("Klik Unduh bahan digitasi. Isinya citra warna asli setiap tahun dan musim, peta confidence, templat poligon, dan petunjuk singkat, dalam satu berkas .zip.",
      "Click Download digitising kit. It contains true-colour imagery for each year and season, confidence maps, a polygon template, and short instructions, in one .zip file.");
    await r.klik("#bBahan", {jeda: 300});
    await r.tunggu("document.querySelector('#unduh.show') && !document.querySelector('#udProg').hidden", 10000);
    await r.sorot("#unduh .box", 4500);
    await r.cap("Untuk wilayah luas, penyiapan dapat memakan beberapa menit. Jendela ini boleh ditutup; unduhan dimulai otomatis begitu berkas siap.",
      "For large areas, preparation can take a few minutes. You can close this window; the download starts automatically when the file is ready.");
    await sleep(2500);
    await r.klik("#udTutup", {jeda: 600});
    await r.cap("Langkah menggambar poligon di QGIS dijelaskan di bagian ini. Utamakan lokasi bernilai confidence rendah dan lokasi yang terlihat salah pada peta.",
      "This section explains how to draw the polygons in QGIS. Focus on low-confidence locations and places that look wrong on the map.");
    await r.klik("#polProyek details.defkelas summary", {jeda: 600});
    await r.sorot("#polProyek ol.langkah-pol", 5000);
    await r.klik("#polProyek details.defkelas summary", {jeda: 400});
    await r.bab("Mengunggah dan mencocokkan kelas", "Uploading and matching classes");
    await r.cap("Unggah berkas poligon tahun 2021 pada isiannya. Format berkas bebas: GeoPackage, GeoJSON, atau shapefile dalam .zip.",
      "Upload the 2021 polygon file in its slot. Any format works: GeoPackage, GeoJSON, or a zipped shapefile.");
    await r.unggah(`${PP} input[data-th="2021"]`, D(`poligon_digitasi_2021_${r.lang}.gpkg`), 300);
    await r.tunggu(`document.querySelector('${PP} [data-ip="2021"] .polmap')`, 60000); await r.tiles(); await sleep(800);
    await r.cap("Poligon tampil di peta dengan warna kelasnya. Pilih kolom yang berisi kelas; di sini kolom Lahan.",
      "The polygons appear on the map in their class colours. Choose the column that holds the class; here it is LandCover.");
    await r.sorot(`${PP} [data-ip="2021"] select[data-kol]`, 2600);
    await r.cap("Nilai yang dikenali, seperti Air, Bangunan, Hutan, dan Sawah, langsung dipadankan dengan kelas 1–4. Nilai lain seperti Awan otomatis tidak dipakai.",
      "Recognised values such as Water, Settlement, Forest, and Paddy are matched to classes 1–4 automatically. Other values, such as Cloud, are left out.");
    await r.sorot(`${PP} [data-ip="2021"] table.polnilai`, 4500);
    await r.cap("Padanan setiap nilai dapat diubah bila perlu; warna poligon di peta ikut berubah.",
      "You can change the match for any value if needed; the polygon colours on the map update too.");
    const selAwan = `${PP} [data-ip="2021"] select[data-v="${r.L("Awan", "Cloud")}"]`;
    await r.pilih(selAwan, "4", 1500); await r.pilih(selAwan, "0", 900);
    await r.cap("Pemeriksaan otomatis memberi peringatan, misalnya bila jumlah poligon sebuah kelas kurang dari 30.",
      "Automatic checks warn you, for example when a class has fewer than 30 polygons.");
    await r.sorot(`${PP} [data-ip="2021"] .polmap`, 3200);
    await r.bab("Tahun lain dan menjalankan ulang", "Other years and re-running");
    await r.cap("Ulangi untuk tahun 2016. Bila kolom peran kosong, poligon dibagi otomatis: sekitar 70% melatih model, sekitar 30% hanya dipakai untuk mengukur akurasi.",
      "Repeat for 2016. If the role column is empty, polygons are split automatically: about 70% train the model and about 30% are used only to measure accuracy.");
    await r.unggah(`${PP} input[data-th="2016"]`, D(`poligon_digitasi_2016_${r.lang}.gpkg`), 300);
    await r.tunggu(`document.querySelector('${PP} [data-ip="2016"] .polmap')`, 60000); await r.tiles(); await sleep(600);
    await r.sorot(`${PP} [data-ip="2016"] > div:first-child`, 3000);
    await r.cap("Klik Simpan poligon dan jalankan ulang klasifikasi. Citra tidak diunduh ulang, sehingga prosesnya jauh lebih cepat. Metode menjadi Gabungan dan akurasi peta dapat diukur.",
      "Click Save polygons and re-run the classification. Imagery is not downloaded again, so it is much faster. The method becomes Combined and map accuracy can be measured.");
    await r.sorot("#bSimpanPol", 5000);
    return r.selesai();
  },

  async "06_proyeksi"(r) {
    await r.buka(DEMO, siapDemo); await r.tiles(90000);
    await r.js("document.querySelector('aside').scrollTop = 0"); await sleep(300);
    await r.mulai();
    await r.bab("Pengaturan proyeksi", "Projection settings");
    await r.cap("Setelah klasifikasi dua tahun atau lebih selesai, kartu 6 Proyeksi lahan terbangun muncul di panel kiri.",
      "Once two or more years are classified, card 6 Built-up land projection appears in the left panel.");
    await r.sorot("#c6 > h3", 2600);
    await r.cap("Periode kalibrasi adalah tren yang dilanjutkan ke masa depan. Pilih sampai tahun berapa proyeksi dibuat.",
      "The calibration period is the trend carried forward. Choose the year the projection should reach.");
    await r.sorot("#prPeriodeTetap", 2200);
    await r.pilih("#prLangkah", await r.js("document.querySelector('#prLangkah').value"), 300); await r.sorot("#prLangkah", 1800);
    await r.cap("Regresi logistik selalu dipakai sebagai model utama; ANN dapat dicentang sebagai pembanding.",
      "Logistic regression is always the main model; ANN can be ticked as a comparison.");
    await r.sorot('label.radio:has(#prAnn)', 2600);
    await r.cap("Faktor koreksi luas diisi bila luas perubahan nyata sudah diukur dengan titik cek berlabel; kosongkan bila belum.",
      "Fill in the area correction factor if real change has been measured with labelled check points; leave it empty otherwise.");
    await r.sorot("#prFk", 3000);
    await r.cap("RBI dan RTRW bersifat opsional. RBI menambah faktor jarak ke jalan dan fasilitas; RTRW menandai kawasan lindung, KP2B, dan kawasan perkotaan.",
      "RBI and RTRW are optional. RBI adds distance-to-roads and facility factors; RTRW marks protected areas, KP2B, and urban areas.");
    await r.sorot("#prSlot_rbi", 1800); await r.sorot("#prSlot_rtrw", 2000);
    if (await r.js("!document.querySelector('#prAturan').hidden")) {
      await r.cap("Setelah RTRW diunggah, tandai nilai kolom yang termasuk kawasan lindung, KP2B, dan perkotaan. Saran awal diisi otomatis.",
        "After uploading RTRW, mark which values are protected areas, KP2B, and urban. Initial suggestions are filled in for you.");
      await r.sorot("#prAturan", 3600);
    }
    await r.cap("Klik Jalankan proyeksi. Prosesnya beberapa menit; kemajuan tampil pada bilah di bawahnya.",
      "Click Run projection. It takes a few minutes; progress appears in the bar below.");
    await r.sorot("#bProy", 3000);
    await r.bab("Hasil proyeksi", "Projection results");
    await r.cap("Hasilnya ada di tab Proyeksi: luas lahan terbangun per tahun dan dampaknya terhadap LBS serta LP2B.",
      "Results are in the Projection tab: built-up area per year and the impact on LBS and LP2B.");
    await r.klik("#tabProy", {jeda: 2800});
    await r.cap("Di peta, pilih lapisan proyeksi 2031 atau Terbangun baru.", "On the map, choose the 2031 projection layer or New built-up.");
    await r.klik("#lyBtns button[data-l=\"pr:2031\"]", {jeda: 300}); await r.tiles(90000); await sleep(1500);
    await r.klik("#lyBtns button[data-l=\"pr:baru\"]", {jeda: 300}); await r.tiles(90000); await sleep(1800);
    await r.cap("Ganti skenario untuk membandingkan: BAU (tren berlanjut) atau LP2B dilindungi, yaitu LP2B tidak boleh terbangun dengan jatah luas yang sama.",
      "Switch scenarios to compare: BAU (trend continues) or LP2B protected, where LP2B cannot be built on and the same area is allocated elsewhere.");
    await r.pilih("#selSk", "LP2B_dilindungi", 300); await r.tiles(90000); await sleep(2000);
    await r.pilih("#selSk", "BAU", 300); await r.tiles(90000); await sleep(800);
    await r.cap("Validasi model menunjukkan seberapa baik model menebak perubahan pada blok uji, dibandingkan dengan model tanpa perubahan dan lokasi acak.",
      "Model validation shows how well the model predicts change on test blocks, compared with a no-change model and random locations.");
    await r.klik('#pR button[data-v="validasi"]', {jeda: 3400});
    await r.cap("Faktor dan penghambat berisi pengaruh setiap faktor pendorong serta luas wilayah yang tidak boleh terbangun.",
      "Factors and constraints shows the effect of each driving factor and the area that cannot be built on.");
    await r.klik('#pR button[data-v="faktor"]', {jeda: 3400});
    await r.klik('#pR button[data-v="hasil"]', {jeda: 500});
    return r.selesai();
  },

  async "07_unduh"(r) {
    await r.buka(DEMO, siapDemo); await r.tiles(90000);
    await r.mulai();
    await r.bab("Membuka jendela unduh", "Opening the download window");
    await r.cap("Untuk mengunduh hasil, klik Unduh berkas… di panel hasil.", "To download results, click Download files… in the results panel.");
    await r.klik("#dl", {jeda: 300});
    await r.tunggu("document.querySelector('#udIsi .ud-grup')", 30000); await sleep(1200);
    await r.cap("Berkas dikelompokkan. Hasil klasifikasi dan hasil proyeksi sudah dicentang secara bawaan.",
      "Files are grouped. Classification results and projection results are ticked by default.");
    const grup = async k => `#udIsi details:nth-of-type(${await r.js(`U.grup.findIndex(g => g.kunci === ${JSON.stringify(k)}) + 1`)}) > summary`;
    await r.sorot(await grup("klasifikasi"), 1700); await r.sorot(await grup("proyeksi"), 1700);
    await r.bab("Memilih berkas", "Choosing files");
    await r.cap("Klik nama kelompok untuk melihat isinya dan memilih berkas satu per satu.", "Click a group name to see its contents and pick files one by one.");
    await r.klik("#udIsi details:nth-of-type(1) > summary .j", {jeda: 900, dx: 0.3});
    await r.sorot("#udIsi details:nth-of-type(1) .ud-berkas", 2600);
    await r.klik("#udIsi details:nth-of-type(1) .ud-berkas label:last-child input", {jeda: 700});
    await r.klik("#udIsi details:nth-of-type(1) .ud-berkas label:last-child input", {jeda: 500});
    await r.klik("#udIsi details:nth-of-type(1) > summary .j", {jeda: 600, dx: 0.3});
    await r.cap("Centang kelompok lain bila perlu, misalnya citra. Jumlah berkas, ukuran, dan perkiraan waktu unduhan tampil di bawah.",
      "Tick other groups if needed, such as the imagery. The file count, size, and estimated download time appear below.");
    const citra = await r.js(`U.grup.findIndex(g => g.kunci === "citra") + 1`);
    const kotakCitra = `#udIsi details:nth-of-type(${citra || 3}) > summary input`;
    await r.klik(kotakCitra, {jeda: 900}); await r.sorot("#udTotal", 3000);
    await r.klik(kotakCitra, {jeda: 900}); await r.sorot("#udTotal", 1800);
    await r.bab("Mengemas dan mengunduh", "Packaging and downloading");
    await r.cap("Klik Siapkan unduhan. Server mengemas berkas pilihan menjadi satu .zip, lalu unduhan dimulai otomatis di browser.",
      "Click Prepare download. The server packs the chosen files into one .zip, then the download starts automatically in the browser.");
    await r.klik("#udMulai", {jeda: 300});
    await r.tunggu("!U.job && !document.querySelector('#udProg').hidden && document.querySelector('#udTeks').textContent.includes('.zip')", 120000); await sleep(400);
    await r.sorot("#udProg", 4500);
    await r.cap("Berkas .zip tersedia selama 3 jam. Klik Tutup untuk kembali ke peta.", "The .zip stays available for 3 hours. Click Close to return to the map.");
    await r.klik("#udTutup", {jeda: 1200});
    return r.selesai();
  },

  async "08_proyek_tersimpan"(r) {
    await r.buka("", "document.querySelector('#pilihProyek option[value=\"karawang_2026-10-13\"]')");
    await r.mulai();
    await r.bab("Membuka proyek tersimpan", "Opening a saved project");
    await r.cap("Setiap proyek tersimpan otomatis. Untuk membukanya lagi, pilih dari daftar Buka proyek tersimpan.",
      "Every project is saved automatically. To reopen one, choose it from the Open a saved project list.");
    await r.pilih("#pilihProyek", "karawang_2026-10-13", 300);
    await r.tunggu("document.querySelector('#dock.show')", 60000); await r.tiles(60000); await sleep(1500);
    await r.cap("Ringkasan proyek tampil di kiri atas. Klik + Proyek baru untuk memulai proyek lain.",
      "The project summary is shown at the top left. Click + New project to start another one.");
    await r.sorot("#cProyek", 2600);
    await r.klik("#bBaru", {jeda: 1500});
    await r.bab("Tentang metode", "About the method");
    await r.cap("Klik Tentang metode untuk membaca definisi kelas dan ringkasan metode klasifikasi serta proyeksi.",
      "Click About the method to read the class definitions and a summary of the classification and projection methods.");
    await r.klik("#bTentang", {jeda: 1200});
    await r.gulir("#about .box", 500, 1200); await sleep(1200); await r.gulir("#about .box", 600, 1200); await sleep(1000);
    await r.klik("#bTutup", {jeda: 800});
    await r.bab("Bahasa tampilan", "Display language");
    const lain = r.L("en", "id");
    await r.cap("Tampilan juga tersedia dalam bahasa Inggris. Klik bendera EN di ujung kanan atas halaman.",
      "The interface is also available in Indonesian. Click the ID flag at the top right of the page.");
    await r.sorot("#bBahasa", 1400);
    await r.klik(`#bBahasa button[data-lang="${lain}"]`, {jeda: 300});
    await r.tunggu(`document.readyState === "complete" && window.BAHASA === "${lain}" && window.__tut`, 30000); await r.tiles(); await sleep(2200);
    await r.cap("Klik bendera ID untuk kembali. Pilihan bahasa diingat oleh browser.",
      "Click the EN flag to switch back. The browser remembers your choice.");
    await r.klik(`#bBahasa button[data-lang="${r.lang}"]`, {jeda: 300});
    await r.tunggu(`document.readyState === "complete" && window.BAHASA === "${r.lang}" && window.__tut`, 30000); await r.tiles(); await sleep(1500);
    return r.selesai();
  },

  async "09_uji_akurasi"(r) {
    await r.buka(DEMO, siapDemo); await r.tiles(90000);
    await r.js("document.querySelector('aside').scrollTop = 0"); await sleep(300);
    await r.mulai();
    await r.bab("Akurasi indikatif dan akurasi resmi", "Indicative and official accuracy");
    await r.cap("Tab Akurasi menampilkan akurasi dari poligon uji. Karena poligon cenderung digambar di lokasi yang mudah, angkanya bersifat indikatif.",
      "The Accuracy tab shows accuracy from test polygons. Because polygons tend to be drawn in easy places, the figures are indicative.");
    await r.klik('#dock nav [data-p="pA"]', {jeda: 2600});
    await r.cap("Untuk akurasi resmi berbobot luas, klik tautan Buat titik uji acak di langkah 7.",
      "For an official area-weighted accuracy, click the Create random test points in step 7 link.");
    await r.klik('#pA a[onclick^="keTitikUji"]', {jeda: 1500});
    await r.bab("A. Titik uji acak dari citra", "A. Random test points from imagery");
    await r.cap("Bagian A mengundi titik acak per kelas peta. Pilih peta, jumlah titik per kelas, dan jarak minimum, lalu klik Buat titik uji.",
      "Part A draws random points per map class. Choose the map, points per class, and minimum distance, then click Create test points.");
    await r.sorot("#tuDet div:has(> #bTU)", 3800);
    if (await r.js("!!document.querySelector('#tuDet table')")) {
      await r.cap("Tabel menunjukkan luas setiap kelas dan berapa hektare yang diwakili satu titik; inilah dasar bobot luas.",
        "The table shows each class's area and how many hectares one point represents; this is the basis of the area weights.");
      await r.sorot("#tuDet table", 3400);
      await r.cap("Bagikan KML dan isian kepada pelabel tanpa kelas peta. Pelabel menentukan kelas setiap titik dari citra resolusi tinggi.",
        "Give the KML and sheet to the labeller without the map classes. The labeller sets each point's class from high-resolution imagery.");
      await r.sorot("#tuDet ol", 4200);
      await r.cap("Setelah dilabeli, unggah isian yang sudah diisi lalu klik Hitung akurasi. Kunci titik uji dipakai otomatis untuk bobot luas.",
        "Once labelled, upload the filled-in sheet and click Compute accuracy. The test-point key is used automatically for the area weights.");
      await r.sorot("#fTU", 1800); await r.sorot("#bTUHitung", 2400);
    }
    await r.klik("#tuDet > summary", {jeda: 500});
    await r.bab("B. Titik verifikasi lapangan", "B. Field validation points");
    await r.cap("Bagian B membuat titik untuk tim lapangan, diundi per strata: terbangun tetap, diprediksi jadi terbangun, sawah LBS, Kelas 4 bukan LBS, dan vegetasi tertutup.",
      "Part B creates points for field teams, drawn per stratum: stable built-up, predicted to become built-up, LBS paddy, non-LBS Class 4, and closed vegetation.");
    await r.js("document.querySelector('#vdBox').open = true, 0"); await sleep(400);
    await r.sorot("#vdBox", 4200);
    if (await r.js("!!document.querySelector('#vdBox .info')")) {
      await r.cap("Hasilnya berupa KML, Shapefile, dan isian untuk tim, serta kunci desain berisi strata dan bobot untuk analis saja. Titik ini otomatis menjadi titik desain proyek.",
        "The output is a KML, Shapefile, and sheet for the team, plus a design key with strata and weights for the analyst only. These points automatically become the project's design points.");
      await r.sorot("#vdBox .info + .hint", 4200);
    }
    await r.js("document.querySelector('#vdBox').open = false, 0"); await sleep(300);
    await r.bab("C. Hitung hasil lapangan", "C. Compute field results");
    await r.cap("Di bagian C, unggah ekspor aplikasi lapangan (GeoJSON SIPETIK, Excel, atau CSV), periksa kolomnya, pilih peta dan proyeksi yang diuji, lalu klik Hitung verifikasi.",
      "In part C, upload the field app export (SIPETIK GeoJSON, Excel, or CSV), check the columns, choose the map and projection to test, then click Compute validation.");
    await r.sorot("#vaForm h4", 1600); await r.sorot("#bVal", 2600);
    await r.cap("Hasilnya tampil di tab Verifikasi lapangan: akurasi peta berbobot luas serta ketepatan proyeksi (Figure of Merit). Klik titik di peta untuk melihat foto lapangannya.",
      "Results appear in the Field validation tab: area-weighted map accuracy and projection performance (Figure of Merit). Click a point on the map to see its field photo.");
    await r.klik("#tabVal", {jeda: 300}); await r.tiles(90000); await sleep(3800);
    return r.selesai();
  },
};

const arg = process.argv.slice(2);
const BAHASA = arg.filter(a => a.startsWith("--lang=")).flatMap(a => a.slice(7).split(",")).filter(Boolean);
const pilih = arg.filter(a => !a.startsWith("--"));
for (const lang of BAHASA.length ? BAHASA : ["id", "en"]) {
  const {c, tutup} = await bukaBrowser(lang);
  try {
    for (const [nama, fn] of Object.entries(SKENARIO)) {
      if (pilih.length && !pilih.includes(nama)) continue;
      console.log("rekam", nama, lang);
      await c.send("Page.navigate", {url: BASE + "panduan/daftar.json"}); await sleep(500);
      await c.send("Runtime.evaluate", {expression: `try{localStorage.clear(); localStorage.setItem("bhumi_bahasa", "${lang}")}catch(e){}`});
      await fn(new Rekaman(c, nama, lang));
    }
  } finally { tutup(); await sleep(1000); }
}
