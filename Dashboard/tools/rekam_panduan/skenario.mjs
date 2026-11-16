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
    await r.cap("Urutan langkah kerja ditampilkan di bawah judul: sumber citra, wilayah, data pendukung, jalankan, hasil, dan proyeksi.",
      "The workflow steps appear under the title: imagery source, area, supporting data, run, results, and projection.");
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
    await r.cap("Pilih Sentinel-2 otomatis dari Google Earth Engine. Citra diambil sendiri oleh sistem, sehingga Anda tidak perlu mengunggah citra.",
      "Choose Sentinel-2 from Google Earth Engine. The system fetches the imagery, so there is nothing to upload.");
    await r.sorot('label.radio:has(input[value="gee"])', 3200);
    await r.cap("Pilih tahun yang akan diklasifikasi. Dua tahun atau lebih diperlukan untuk melihat perubahan dan membuat proyeksi.",
      "Pick the years to classify. Two or more years are needed to see change and to make a projection.");
    await r.sorotNyala("#chTahun");
    await r.klik(await r.teks("#chTahun", "2019", "label"), {jeda: 700});
    await r.klik(await r.teks("#chTahun", "2019", "label"), {jeda: 700});
    await r.sorotMati();
    await r.klik(lanjut("c1"), {jeda: 900});
    await r.bab("Langkah 2: Menggambar wilayah", "Step 2: Drawing the area");
    await r.cap("Tentukan wilayah kajian. Pilih Gambar di peta.", "Set the study area. Choose Draw on the map.");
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
    await r.cap("Sistem koordinat apa pun dapat dipakai; pemrosesan dilakukan dalam UTM. Klik Lanjut untuk ke langkah berikutnya.",
      "Any coordinate system works; processing is done in UTM. Click Next to continue.");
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
    await r.cap("Jenis citra dikenali otomatis dan menentukan urutan band serta skala nilai piksel. Periksa urutan band; ubah bila berbeda dengan berkas Anda.",
      "The image type is detected automatically and sets the band order and pixel scale. Check the band order and change it if your file differs.");
    await r.sorot("#templat", 2200);
    await r.sorot("#urutBand", 3200);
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

  async "05_poligon_digitasi"(r) {
    await r.buka("", "document.querySelector('#chTahun input')");
    await r.ketik("#nama", "Sarbagita"); await r.klik(lanjut("c1"), {jeda: 200, ms: 1});
    await r.unggah("#fAoi", D("batas_sarbagita.gpkg"), 200);
    await r.tunggu("document.querySelector('#iAoi').textContent.startsWith('✓')", 30000);
    await r.klik(lanjut("c2"), {jeda: 300, ms: 1}); await r.tiles(); await r.js("__tut.hide(); document.querySelector('aside').scrollTop = 0");
    await sleep(400);
    await r.mulai();
    await r.bab("Poligon digitasi", "Digitised polygons");
    await r.cap("Poligon digitasi manual membuat peta lebih tepat dan memungkinkan akurasi diukur. Isiannya ada di langkah 3, satu isian untuk setiap tahun citra.",
      "Manually digitised polygons make the map more accurate and allow accuracy to be measured. They are added in step 3, one slot per image year.");
    await r.sorot("#polTahun", 3200);
    await r.cap("Belum punya poligon? Buka bagian ini untuk mengunduh templat QGIS dan membaca cara menyiapkannya.",
      "No polygons yet? Open this section to download a QGIS template and read how to prepare them.");
    await r.klik("#c3 details.defkelas summary", {jeda: 600});
    await r.sorot("ol.langkah-pol", 4200);
    await r.klik("#c3 details.defkelas summary", {jeda: 400});
    await r.bab("Mengunggah dan mencocokkan kelas", "Uploading and matching classes");
    await r.cap("Unggah berkas poligon tahun 2021 pada isiannya. Format berkas bebas: GeoPackage, GeoJSON, atau shapefile dalam .zip.",
      "Upload the 2021 polygon file in its slot. Any format works: GeoPackage, GeoJSON, or a zipped shapefile.");
    await r.unggah('#polTahun input[data-th="2021"]', D(`poligon_digitasi_2021_${r.lang}.gpkg`), 300);
    await r.tunggu(`document.querySelector('[data-ip="2021"] .polmap')`, 60000); await r.tiles(); await sleep(800);
    await r.cap("Poligon tampil di peta dengan warna kelasnya. Pilih kolom yang berisi kelas; di sini kolom Lahan.",
      "The polygons appear on the map in their class colours. Choose the column that holds the class; here it is LandCover.");
    await r.sorot('[data-ip="2021"] select[data-kol]', 2600);
    await r.cap("Nilai yang dikenali, seperti Air, Bangunan, Hutan, dan Sawah, langsung dipadankan dengan kelas 1–4. Nilai lain seperti Awan otomatis tidak dipakai.",
      "Recognised values such as Water, Settlement, Forest, and Paddy are matched to classes 1–4 automatically. Other values, such as Cloud, are left out.");
    await r.sorot('[data-ip="2021"] table.polnilai', 4500);
    await r.cap("Padanan setiap nilai dapat diubah bila perlu; warna poligon di peta ikut berubah.",
      "You can change the match for any value if needed; the polygon colours on the map update too.");
    const selAwan = `[data-ip="2021"] select[data-v="${r.L("Awan", "Cloud")}"]`;
    await r.pilih(selAwan, "4", 1500); await r.pilih(selAwan, "0", 900);
    await r.cap("Pemeriksaan otomatis memberi peringatan, misalnya bila jumlah poligon sebuah kelas kurang dari 30.",
      "Automatic checks warn you, for example when a class has fewer than 30 polygons.");
    await r.sorot('[data-ip="2021"] .polmap', 3200);
    await r.bab("Tahun lain dan pembagian latih/uji", "Other years and the train/test split");
    await r.cap("Ulangi untuk tahun 2016. Poligon dibagi otomatis: sekitar 70% melatih model, sekitar 30% hanya dipakai untuk mengukur akurasi.",
      "Repeat for 2016. Polygons are split automatically: about 70% train the model and about 30% are used only to measure accuracy.");
    await r.unggah('#polTahun input[data-th="2016"]', D(`poligon_digitasi_2016_${r.lang}.gpkg`), 300);
    await r.tunggu(`document.querySelector('[data-ip="2016"] .polmap')`, 60000); await r.tiles(); await sleep(600);
    await r.sorot('[data-ip="2016"] > div:first-child', 3000);
    await r.klik(lanjut("c3"), {jeda: 800});
    await r.cap("Pada ringkasan, metode berubah menjadi Gabungan: sampel otomatis ditambah poligon latih Anda.",
      "In the summary, the method becomes Combined: automatic samples plus your training polygons.");
    await r.sorot("#rangkum", 3800);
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
    await r.cap("Hasilnya ada di tab Proyeksi: luas lahan terbangun per tahun dan dampaknya terhadap LBS serta KP2B.",
      "Results are in the Projection tab: built-up area per year and the impact on LBS and KP2B.");
    await r.klik("#tabProy", {jeda: 2800});
    await r.cap("Di peta, pilih lapisan proyeksi 2031 atau Terbangun baru.", "On the map, choose the 2031 projection layer or New built-up.");
    await r.klik("#lyBtns button[data-l=\"pr:2031\"]", {jeda: 300}); await r.tiles(90000); await sleep(1500);
    await r.klik("#lyBtns button[data-l=\"pr:baru\"]", {jeda: 300}); await r.tiles(90000); await sleep(1800);
    await r.cap("Ganti skenario untuk membandingkan: BAU (tren berlanjut), KP2B dilindungi, atau LBS dilindungi.",
      "Switch scenarios to compare: BAU (trend continues), KP2B protected, or LBS protected.");
    await r.pilih("#selSk", "LBS_dilindungi", 300); await r.tiles(90000); await sleep(2000);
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
