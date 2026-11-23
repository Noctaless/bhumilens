// =============================================================================
// BhumiLens — bahasa tampilan (Indonesia / English)
// -----------------------------------------------------------------------------
// Teks sumber ditulis dalam bahasa Indonesia (app.js, index.html, pesan server). Pada mode English,
// setiap teks yang tampil di layar dicocokkan dengan KAMUS lalu diganti:
//   - entri tanpa {0} = cocok persis (spasi berlebih diabaikan);
//   - entri dengan {0}, {1}, ... = pola; bagian {n} menangkap isi apa pun (angka, nama) dan isi itu
//     ikut diterjemahkan bila ada di kamus (mis. nama kelas di dalam kalimat).
// Teks baru (perubahan halaman, tooltip, pesan server) diterjemahkan otomatis lewat MutationObserver.
// Teks yang tidak ada di kamus tetap tampil dalam bahasa Indonesia.
// Pilihan bahasa disimpan di localStorage ("bhumi_bahasa"); angka ikut format bahasa (1.234,5 / 1,234.5).
// =============================================================================
(function () {
  let LANG = "id";
  try { LANG = localStorage.getItem("bhumi_bahasa") === "en" ? "en" : "id"; } catch (e) { /* tanpa storage: Indonesia */ }
  window.BAHASA = LANG;
  window.LOKAL = LANG === "en" ? "en-US" : "id-ID";
  document.documentElement.lang = LANG;

  const KAMUS = [
    // ---- langkah 7: verifikasi lapangan (2026-11-11) ----
    ["Verifikasi lapangan", "Field validation"], ["Hitung verifikasi", "Compute validation"], ["Menghitung…", "Computing…"],
    ["Selesai: {0} titik dihitung.", "Done: {0} points computed."],
    ["Membandingkan kelas tutupan lahan hasil kegiatan lapangan dengan peta klasifikasi dan peta proyeksi.", "Compares land cover classes recorded in the field with the classification map and the projection map."],
    ["Hasilnya berupa akurasi peta (Overall Accuracy, Kappa, Producer's dan User's Accuracy) serta ketepatan proyeksi (Figure of Merit, presisi, kelengkapan).", "Results are map accuracy (Overall Accuracy, Kappa, Producer's and User's Accuracy) and projection performance (Figure of Merit, precision, completeness)."],
    ["Hasil verifikasi lapangan", "Field validation results"],
    ["GeoJSON ekspor aplikasi lapangan (misalnya SIPETIK), Excel, atau CSV.", "GeoJSON exported from the field app (e.g. SIPETIK), Excel, or CSV."],
    ["Satu baris atau titik = satu lokasi, dengan kelas 1–4 dan koordinat.", "One row or point = one location, with class 1–4 and coordinates."],
    ["Lembar", "Sheet"], ["Kolom kelas (1–4)", "Class column (1–4)"], ["Kode titik", "Point code"], ["(nomor urut)", "(row number)"],
    ["Lintang", "Latitude"], ["Bujur", "Longitude"], ["Bobot (opsional)", "Weight (optional)"], ["(tanpa bobot)", "(no weight)"],
    ["Tanggal (opsional)", "Date (optional)"], ["(tidak ada)", "(none)"],
    ["Abaikan rekaman sebelum tanggal (opsional)", "Ignore records before date (optional)"],
    ["{0} dari {1} baris berisi kelas 1–4.", "{0} of {1} rows contain class 1–4."],
    ["Kelas berupa teks seperti \"3 - Vegetasi Tertutup\" dibaca otomatis.", "Text classes such as \"3 - Vegetasi Tertutup\" are read automatically."],
    ["Foto lapangan (opsional)", "Field photos (optional)"],
    ["Satu berkas .zip.", "A single .zip file."],
    ["Foto dipasangkan dengan titik melalui kode titik pada nama foto, misalnya bidang-<NO_URUT>_1.jpg, lalu tampil saat titik di peta diklik.", "Photos are matched to points through the point code in the file name, e.g. bidang-<NO_URUT>_1.jpg, and shown when a point on the map is clicked."],
    ["Titik desain (opsional)", "Design points (optional)"],
    ["Daftar titik rencana (kode, lintang, bujur, dan bobot bila ada).", "List of planned points (code, latitude, longitude, and weight if available)."],
    ["Setiap rekaman dipasangkan dengan titik desain terdekat secara satu-satu, sehingga nomor rekaman yang tertukar tidak berpengaruh.", "Each record is matched one-to-one to the nearest design point, so swapped record numbers do not matter."],
    ["Jarak padanan maks. (m)", "Max. matching distance (m)"], ["Kelas dibaca di", "Read class at"],
    ["posisi titik desain", "design point position"], ["posisi rekaman", "recorded position"], ["Lembar titik desain", "Design points sheet"],
    ["Peta yang diuji", "Map to validate"], ["Unggah peta lain (GeoTIFF)…", "Upload another map (GeoTIFF)…"], ["(tidak diuji)", "(not validated)"],
    ["Peta klasifikasi unggahan", "Uploaded classification map"], ["Peta klasifikasi {0}", "Classification map {0}"],
    ["GeoTIFF band 1 = kelas 1–4, misalnya peta tahun yang sama dengan kegiatan lapangan.", "GeoTIFF band 1 = class 1–4, e.g. a map of the same year as the field campaign."],
    ["Proyeksi yang diuji", "Projection to validate"],
    ["Unggah proyeksi lain (GeoTIFF)…", "Upload another projection (GeoTIFF)…"],
    ["Untuk menguji proyeksi yang dibuat di luar dashboard (misalnya proyeksi resmi). Kedua peta berupa GeoTIFF band 1 = kelas 1–4.", "To validate a projection made outside the dashboard (e.g. an official projection). Both maps are GeoTIFF band 1 = class 1–4."],
    ["Peta proyeksi", "Projection map"], ["Peta hasil proyeksi untuk tahun kegiatan lapangan.", "Projection map for the year of the field campaign."],
    ["Peta awal proyeksi", "Projection start map"],
    ["Peta klasifikasi tahun awal yang menjadi titik tolak proyeksi; titik yang belum terbangun di peta ini yang dinilai.", "Classification map of the start year the projection starts from; points not built-up in this map are assessed."],
    ["Tahun peta awal", "Start map year"], ["Tahun proyeksi", "Projection year"],
    ["Bangunan lama (opsional)", "Old building (optional)"],
    ["Bangunan lama = titik Terbangun di lapangan yang ternyata sudah ada sebelum tahun awal proyeksi (hasil cek citra), tetapi terlewat peta awal. Isi kolom: ya/1 untuk bangunan lama. Titik ini tidak dinilai dalam validasi proyeksi karena kesalahannya ada pada peta awal, bukan pada proyeksi.", "Old building = a point Built-up in the field that already existed before the projection start year (from imagery checks) but was missed by the start map. Column value: yes/1 for old buildings. These points are not assessed in projection validation because the error lies in the start map, not in the projection."],
    ["Unggah peta proyeksi dan peta awal proyeksinya, atau pilih proyeksi proyek.", "Upload the projection map and its start map, or choose a project projection."],
    ["bangunan lama (tidak dinilai)", "old building (not assessed)"],
    ["Dinilai pada {0} titik yang belum terbangun pada peta {1}, tidak termasuk {2} titik bangunan lama.", "Assessed on {0} points not built-up in the {1} map, excluding {2} old-building points."],
    ["Perubahan dinilai terhadap peta {0} (awal proyeksi): titik yang belum terbangun pada {1} dan Terbangun di lapangan = berubah nyata.", "Change is assessed against the {0} map (projection start): points not built-up in {1} and Built-up in the field = actual change."],
    ["Unggah hasil verifikasi lapangan terlebih dahulu.", "Upload the field validation results first."],
    ["Unggah peta yang akan diuji, atau pilih peta proyek.", "Upload the map to validate, or choose a project map."],
    ["Titik di peta", "Points on map"], ["Warna: peta benar/salah", "Colour: map correct/wrong"], ["Warna: hasil proyeksi", "Colour: projection outcome"],
    ["Warna: kelas lapangan", "Colour: field class"], ["Unduh Excel", "Download Excel"],
    ["a) Akurasi {0} terhadap kondisi lapangan", "a) Accuracy of {0} against field conditions"],
    ["Titik", "Points"], ["dibobot luas", "area-weighted"], ["setiap titik setara", "each point equal"],
    ["tanpa bobot (setiap titik setara)", "unweighted (each point equal)"], ["berbobot ({0})", "weighted ({0})"],
    ["Producer's Accuracy: dari kondisi lapangan kelas itu, berapa persen terpetakan benar.", "Producer's Accuracy: of the field locations of that class, the percentage mapped correctly."],
    ["User's Accuracy: dari yang dipetakan kelas itu, berapa persen benar di lapangan.", "User's Accuracy: of the locations mapped as that class, the percentage correct in the field."],
    ["Confusion matrix (jumlah titik)", "Confusion matrix (number of points)"], ["Lapangan ↓ / Peta →", "Field ↓ / Map →"],
    ["b) Validasi proyeksi {0} {1} ({2}) dari peta {3}", "b) Validation of projection {0} {1} ({2}) from the {3} map"],
    ["benar ÷ (benar + terlewat + salah prediksi)", "hits ÷ (hits + misses + false predictions)"],
    ["Presisi", "Precision"], ["prediksi berubah yang benar", "predicted changes that are correct"],
    ["Kelengkapan", "Completeness"], ["perubahan nyata yang tertebak", "actual changes captured"],
    ["benar berubah", "correct change"], ["terlewat", "missed"], ["salah prediksi", "false prediction"], ["benar tetap", "correct no-change"],
    ["sudah terbangun (tidak dinilai)", "already built-up (not assessed)"], ["Bobot", "Weight"],
    ["Dinilai pada {0} titik yang belum terbangun pada peta {1}.", "Assessed on {0} points not built-up in the {1} map."],
    ["Lapangan", "Field"], ["Peta", "Map"], ["Peta awal proyeksi", "Projection start map"], ["Hasil proyeksi", "Projection outcome"],
    ["Titik {0}", "Point {0}"],
    ["B. Buat titik verifikasi lapangan", "B. Create field validation points"], ["C. Hitung akurasi dari hasil verifikasi lapangan", "C. Compute accuracy from field validation results"],
    ["Uji akurasi", "Accuracy"], ["Uji akurasi dan verifikasi lapangan", "Accuracy assessment and field validation"],
    ["A. Titik uji acak dari citra (tanpa ke lapangan)", "A. Random test points from imagery (no field visit)"],
    ["· {0} titik, peta {1}", "· {0} points, {1} map"],
    ["Ingin akurasi resmi berbobot luas?", "Need an official area-weighted accuracy?"], ["Buat titik uji acak di langkah 7 →", "Create random test points in step 7 →"],
    ["Setelah dilabeli, unggah isian yang sudah diisi di bawah ini lalu klik Hitung akurasi. Kunci titik uji dipakai otomatis sebagai bobot luas.", "Once labelled, upload the filled-in sheet below and click Compute accuracy. The test-point key is used automatically for area weights."],
    ["Isian pelabel yang sudah diisi (.xlsx)", "Filled-in labeller sheet (.xlsx)"], ["Hitung akurasi", "Compute accuracy"],
    ["Hasil tampil di tab Verifikasi lapangan dan menggantikan hasil hitungan sebelumnya (termasuk hasil verifikasi lapangan); berkas lapangan dapat diunggah lagi di bagian C bila diperlukan.", "Results appear in the Field validation tab and replace the previous results (including field validation); field files can be uploaded again in part C if needed."],
    ["Pilih berkas isian pelabel terlebih dahulu.", "Choose the labeller sheet first."],
    ["Selesai: {0} titik dihitung. Lihat tab Verifikasi lapangan.", "Done: {0} points computed. See the Field validation tab."],
    ["Buat titik uji terlebih dahulu.", "Create the test points first."], ["Unggah isian pelabel yang sudah diisi.", "Upload the filled-in labeller sheet."],
    ["Kolom kelas_acuan belum berisi angka 1–4. Isi kelas setiap titik lalu unggah lagi.", "The kelas_acuan column has no values 1–4 yet. Fill in each point's class and upload again."],
    ["Mengukur akurasi peta secara resmi (berbobot luas) dengan dua cara: A, titik uji acak yang dilabeli dari citra resolusi tinggi tanpa ke lapangan; atau B, titik verifikasi lapangan yang dikunjungi tim, lalu hasilnya dihitung di C. Hasilnya berupa akurasi peta (Overall Accuracy, Kappa, Producer's dan User's Accuracy) serta, untuk data lapangan, ketepatan proyeksi (Figure of Merit, presisi, kelengkapan).",
     "Measures official (area-weighted) map accuracy in two ways: A, random test points labelled from high-resolution imagery without a field visit; or B, field validation points visited by a team, with the results computed in C. Results are map accuracy (Overall Accuracy, Kappa, Producer's and User's Accuracy) and, for field data, projection performance (Figure of Merit, precision, completeness)."],
    ["Unduh templat poligon latih dan uji:", "Download the training and test polygon template:"], ["Shapefile (.zip)", "Shapefile (.zip)"], ["GeoPackage (.gpkg)", "GeoPackage (.gpkg)"],
    ["Unduh templat di atas lalu buka di QGIS (untuk Shapefile, ekstrak dulu zip-nya lalu buka berkas .shp).", "Download the template above and open it in QGIS (for the Shapefile, unzip it first and open the .shp file)."],
    ["Isi kolom", "Fill in the"], ["bila Anda ingin menentukan sendiri poligon uji (sebaiknya di lokasi berbeda dari poligon latih); biarkan kosong agar dibagi otomatis.", "column if you want to choose the test polygons yourself (preferably in different places from the training polygons); leave it empty to split automatically."],
    ["Simpan, lalu unggah pada isian tahun yang sesuai: .gpkg langsung, atau Shapefile yang di-zip kembali (semua berkas .shp, .shx, .dbf, .prj). Untuk tahun lain, salin templat dan ulangi.", "Save, then upload it in the matching year slot: the .gpkg as is, or the Shapefile zipped again (all .shp, .shx, .dbf, .prj files). For other years, copy the template and repeat."],
    ["Titik diundi acak per strata (terbangun tetap, diprediksi jadi terbangun, sawah LBS, Kelas 4 bukan LBS, vegetasi tertutup) di setiap wilayah.",
     "Points are drawn at random per stratum (stable built-up, predicted to become built-up, LBS paddy, Class 4 outside LBS, closed vegetation) in each area."],
    ["Jumlah titik per strata sama; bobot luas tiap titik dicatat di kunci desain dan otomatis dipakai saat hasil lapangan diolah (bagian B).",
     "Each stratum gets the same number of points; each point's area weight is stored in the design key and used automatically when field results are processed (part B)."],
    ["Titik utama per strata", "Main points per stratum"], ["Pembagian titik antarstrata", "Allocation across strata"],
    ["Sebanding akar luas strata (disarankan)", "Proportional to the square root of stratum area (recommended)"], ["Sama rata tiap strata", "Equal per stratum"],
    ["Titik utama per wilayah", "Main points per area"], ["Minimum per strata", "Minimum per stratum"],
    ["Akar luas: strata luas mendapat lebih banyak titik, tetapi strata kecil yang penting (mis. diprediksi jadi terbangun) tetap kebagian minimal sejumlah titik.",
     "Square root of area: larger strata get more points, while small but important strata (e.g. predicted to become built-up) still get a minimum number."], ["Titik cadangan (%)", "Reserve points (%)"],
    ["Jarak antartitik min. (m)", "Min. distance between points (m)"], ["Jarak maks. dari jalan (m)", "Max. distance from road (m)"],
    ["Syarat jarak ke jalan memerlukan RBI yang diunggah di langkah 6 (Proyeksi).", "The road-distance condition requires RBI uploaded in step 6 (Projection)."],
    ["Proyeksi pembentuk strata", "Projection used for strata"], ["Angka pengacak", "Random seed"],
    ["Buat titik verifikasi", "Create validation points"], ["Buat ulang titik verifikasi", "Recreate validation points"], ["Mengundi titik…", "Drawing points…"],
    ["Untuk tim lapangan", "For field teams"], ["(tanpa strata):", "(without strata):"], ["Untuk analis saja", "For analysts only"],
    ["Tampilkan titik desain di peta", "Show design points on map"], ["Rincian per strata", "Details per stratum"],
    ["Terbangun tetap", "Stable built-up"], ["Diprediksi jadi terbangun", "Predicted to become built-up"], ["Sawah LBS", "LBS paddy"],
    ["Kelas 4 bukan LBS", "Class 4 outside LBS"], ["Vegetasi tertutup", "Closed vegetation"],
    [" · bobot dihitung per sel", " · weights computed per cell"],
    ["Titik uji acak untuk akurasi resmi (berbobot luas)", "Random test points for official accuracy (area-weighted)"],
    ["Poligon uji cenderung digambar di lokasi yang mudah, sehingga akurasinya bersifat indikatif.", "Test polygons tend to be drawn in easy locations, so their accuracy is indicative."],
    ["Untuk angka resmi, buat titik acak per kelas peta, minta pelabel menentukan kelas sebenarnya dari citra resolusi tinggi tanpa melihat peta, lalu hitung akurasi berbobot luas (Olofsson dkk. 2014).",
     "For official figures, create random points per map class, have labellers determine the true class from high-resolution imagery without seeing the map, then compute area-weighted accuracy (Olofsson et al. 2014)."],
    ["✓ {0} titik dari peta {1}", "✓ {0} points from the {1} map"], [". Pelabel mengisi kolom", ". The labeller fills in the"],
    ["(1–4, 0 = tidak dapat ditentukan).", "column (1–4, 0 = cannot be determined)."], ["Untuk analis saja", "For analysts only"],
    ["(kelas peta dan bobot luas; jangan dibagikan ke pelabel).", "(map classes and area weights; do not share with labellers)."],
    ["Kolom kelas (1–4) dan peran (latih = melatih model, uji = hanya mengukur akurasi, kosong = dibagi otomatis 70:30) sudah berupa pilihan, dan warna kelas sudah diatur saat dibuka di QGIS.",
     "The kelas (class, 1–4) and peran (role: latih = trains the model, uji = measures accuracy only, empty = split 70:30 automatically) columns are ready-made choices, and class colours are set when opened in QGIS."],
    ["Titik per kelas", "Points per class"], ["Jarak min. (m)", "Min. distance (m)"], ["Buat titik uji", "Create test points"],
    ["Buat ulang titik uji", "Recreate test points"], ["Kelas peta", "Map class"], ["1 titik mewakili (ha)", "1 point represents (ha)"],
    ["Untuk pelabel", "For labellers"], ["(tanpa kelas peta):", "(without map class):"], ["(buka di Google Earth Pro) dan", "(open in Google Earth Pro) and"],
    // ---- kelas, istilah inti ----
    ["Badan Air", "Water Body"], ["Lahan Terbangun", "Built-up Land"], ["Vegetasi Tertutup", "Closed Vegetation"],
    ["Sawah & Vegetasi/Lahan Terbuka", "Paddy & Open Vegetation/Land"], ["Sawah dan Vegetasi/Lahan Terbuka", "Paddy and Open Vegetation/Land"],
    ["Kelas 4", "Class 4"], ["Kelas", "Class"], ["Kode", "Code"], ["Cakupan", "Coverage"],
    ["Sungai, danau, waduk, serta tambak dan empang.", "Rivers, lakes, reservoirs, and fish or shrimp ponds."],
    ["Bangunan, jalan, dan permukaan yang diperkeras.", "Buildings, roads, and paved surfaces."],
    ["Hutan, mangrove, dan perkebunan monokultur bertajuk rapat (tidak termasuk pekarangan).", "Forest, mangrove, and dense-canopy monoculture plantations (excluding home gardens)."],
    ["Sawah pada semua fase (tergenang, vegetatif, panen, bera), tegalan atau ladang, semak, rumput, tanah terbuka, pasir, serta pekarangan dan kebun campur di sekitar permukiman.",
     "Paddy fields in every phase (flooded, vegetative, harvested, fallow), dry fields, shrubs, grass, bare soil, sand, and home gardens or mixed gardens around settlements."],

    // ---- kepala halaman & langkah ----
    ["Prototipe", "Prototype"], ["Klasifikasi tutupan lahan dan proyeksi pertumbuhan lahan terbangun dari berbagai jenis citra satelit.",
     "Land cover classification and built-up growth projection from many kinds of satellite imagery."],
    ["Tentang metode", "About the method"], ["Buka proyek tersimpan…", "Open a saved project…"], ["Buka proyek yang tersimpan", "Open a saved project"],
    ["Lihat contoh: Sarbagita", "View example: Sarbagita"], ["Sumber citra", "Imagery source"], ["Wilayah", "Area"],
    ["Data pendukung (opsional)", "Supporting data (optional)"], ["Jalankan", "Run"], ["Hasil", "Results"], ["Proyeksi", "Projection"],
    ["Proyek", "Project"], ["+ Proyek baru", "+ New project"], ["Nama proyek", "Project name"], ["Contoh: Kabupaten Klungkung", "Example: Klungkung Regency"],
    // ---- sumber data otomatis: GEE atau sumber terbuka (2026-11-16) ----
    ["Sentinel-2 otomatis", "Sentinel-2, automatic"],
    ["Direkomendasikan. Citra diambil sesuai wilayah yang ditentukan pada langkah 2, berupa komposit musim kemarau dan musim hujan dengan resolusi 10 m serta penyaringan awan.",
     "Recommended. Imagery is retrieved for the area set in step 2 as dry-season and wet-season composites at 10 m resolution with cloud filtering."],
    ["Sumber data otomatis", "Automatic data source"], ["Google Earth Engine (direkomendasikan)", "Google Earth Engine (recommended)"],
    ["Sumber terbuka tanpa akun (Microsoft Planetary Computer)", "Open source without an account (Microsoft Planetary Computer)"],
    ["Tanpa akun: Sentinel-2 L2A dengan penyaringan awan SCL, Copernicus DEM, serta Esri Land Cover dan ESA WorldCover sebagai acuan sampel latih (pengganti Dynamic World).",
     "No account needed: Sentinel-2 L2A with SCL cloud filtering, Copernicus DEM, and Esri Land Cover plus ESA WorldCover as the training sample reference (replacing Dynamic World)."],
    ["Proses lebih lambat untuk wilayah luas, dan metodenya berbeda dari jalur Google Earth Engine, sehingga akurasi perlu diuji dengan poligon uji.",
     "Processing is slower for large areas, and the method differs from the Google Earth Engine route, so accuracy must be tested with test polygons."],
    ["Sentinel-2 L1C dengan penyaringan awan Cloud Score+, Copernicus DEM, dan Dynamic World sebagai acuan sampel latih.",
     "Sentinel-2 L1C with Cloud Score+ cloud filtering, Copernicus DEM, and Dynamic World as the training sample reference."],
    ["Metode ini yang telah diuji akurasinya.", "This is the method whose accuracy has been tested."],
    ["Memerlukan ID project Google Earth Engine di pengaturan.yaml.", "Requires a Google Earth Engine project ID in pengaturan.yaml."],
    ["ID project belum diatur di server ini.", "The project ID is not set on this server."],
    ["Data elevasi (DEM) dan acuan pemilihan sampel latih tetap diambil otomatis dari sumber data yang dipilih di atas dan diselaraskan dengan grid citra ini.",
     "Elevation data (DEM) and the training sample reference are still retrieved automatically from the data source selected above and aligned to this image grid."],
    ["Bila dipilih sumber data terbuka (tanpa akun Google Earth Engine), citra diambil dari Sentinel-2 L2A Microsoft Planetary Computer dengan penyaringan awan SCL.",
     "If the open data source is selected (no Google Earth Engine account), imagery comes from Microsoft Planetary Computer Sentinel-2 L2A with SCL cloud filtering."],
    ["Pada sumber data terbuka, Dynamic World digantikan oleh kesepakatan dua peta global: Esri Land Cover tahunan dan ESA WorldCover.",
     "With the open data source, Dynamic World is replaced by the agreement of two global maps: annual Esri Land Cover and ESA WorldCover."],
    ["Sumber data", "Data source"], ["sumber terbuka (Planetary Computer)", "open source (Planetary Computer)"],
    ["Sentinel-2 otomatis ({0})", "Sentinel-2, automatic ({0})"], ["Sentinel-2 otomatis ({0}) · 10 m", "Sentinel-2, automatic ({0}) · 10 m"],
    ["Mengunduh data dari sumber terbuka (Planetary Computer)…", "Downloading data from the open source (Planetary Computer)…"],
    ["Proyek ini memakai sumber data terbuka: ESA WorldCover ikut menjadi juri sampel latih, sehingga kesesuaian ini TIDAK independen dan cenderung lebih tinggi dari kenyataan.",
     "This project uses the open data source: ESA WorldCover also serves as a training sample reference, so this agreement is NOT independent and tends to be higher than reality."],
    ["Citra yang akan diklasifikasi", "Imagery to classify"],["Sentinel-2 otomatis dari Google Earth Engine", "Sentinel-2, automatic from Google Earth Engine"],
    ["Direkomendasikan. Citra diambil sesuai wilayah yang ditentukan pada langkah 2, berupa komposit musim kemarau dan musim hujan dengan resolusi 10 m serta penyaringan awan (Cloud Score+).",
     "Recommended. Imagery is fetched for the area set in step 2 as dry-season and wet-season composites at 10 m with cloud filtering (Cloud Score+)."],
    ["Citra milik pengguna", "Your own imagery"],
    ["Berkas GeoTIFF dari berbagai sensor, antara lain Sentinel, Landsat, PlanetScope, SPOT, foto udara, dan drone RGB. Wilayah analisis mengikuti cakupan citra.",
     "GeoTIFF files from many sensors, such as Sentinel, Landsat, PlanetScope, SPOT, aerial photos, and RGB drones. The analysis area follows the image coverage."],
    ["Tahun", "Year"], ["Pilih dua tahun atau lebih untuk analisis perubahan. Data tersedia mulai tahun 2016.", "Choose two or more years to analyse change. Data are available from 2016."],
    ["+ Tambah tahun", "+ Add year"], ["Jenis citra (menentukan urutan band dan skala nilai piksel)", "Image type (sets the band order and pixel value scale)"],
    ["Urutan band pada berkas", "Band order in the file"], ["Pengaturan lanjutan: konversi nilai piksel (", "Advanced settings: pixel value conversion ("],
    ["Skala", "Scale"],
    ["Skala dan offset mengonversi nilai piksel pada berkas menjadi reflektan (0–1) yang digunakan model, dengan rumus: reflektan = nilai piksel × skala + offset. Nilai ini terisi otomatis sesuai jenis citra. Ubah hanya apabila citra menggunakan satuan lain; rujuk metadata atau dokumentasi penyedia citra.",
     "Scale and offset convert the file's pixel values into reflectance (0–1) used by the model: reflectance = pixel value × scale + offset. They are filled in automatically for the image type. Change them only if the image uses other units; see the provider's metadata or documentation."],
    ["Resolusi kerja", "Working resolution"], ["Sesuai resolusi asli citra", "Native image resolution"],
    ["Resolusi yang lebih kasar mempercepat proses dan memperkecil ukuran data. Pilihan akan disesuaikan setelah citra diunggah.",
     "A coarser resolution speeds up processing and reduces data size. Options are adjusted after the imagery is uploaded."],
    ["Data elevasi (DEM) dan Dynamic World (acuan pemilihan sampel latih) tetap diambil otomatis dari Google Earth Engine dan diselaraskan dengan grid citra ini.",
     "Elevation (DEM) and Dynamic World (used to select training samples) are still fetched automatically from Google Earth Engine and aligned to this image grid."],
    ["Lanjut", "Next"], ["Citra utama (mis. kemarau)", "Main image (e.g. dry season)"], ["Citra musim kedua (opsional, mis. hujan)", "Second-season image (optional, e.g. wet season)"],
    ["Band {0}", "Band {0}"], ["(tidak digunakan)", "(not used)"], ["Lainnya (pengaturan manual)", "Other (manual settings)"],
    ["{0} citra telah diunggah.", "{0} images uploaded."],
    ["Citra memiliki {0} band, sedangkan jenis citra ini menggunakan {1} band; band {2}–{3} tidak digunakan.", "The image has {0} bands, while this image type uses {1}; bands {2}–{3} are not used."],
    ["⚠ Citra hanya memiliki {0} band, sedangkan jenis citra ini memerlukan {1} band. Pilih jenis citra lain atau atur urutan band secara manual.",
     "⚠ The image has only {0} bands, but this image type needs {1}. Choose another image type or set the band order manually."],
    ["⚠ Band yang ditetapkan lebih dari satu kali: {0}.", "⚠ Bands assigned more than once: {0}."],

    // ---- wilayah ----
    ["Seluruh cakupan citra yang diunggah", "The whole extent of the uploaded imagery"],
    ["Tidak memerlukan berkas batas. Wilayah analisis adalah bagian citra yang memiliki data pada semua tahun, ditampilkan dengan warna hijau pada peta.",
     "No boundary file needed. The analysis area is the part of the imagery with data in every year, shown in green on the map."],
    ["Unggah batas wilayah", "Upload a boundary"], ["Gambar di peta", "Draw on the map"],
    ["Format yang diterima: GeoPackage, GeoJSON, KML, atau shapefile dalam berkas .zip. Setiap fitur mewakili satu wilayah, misalnya satu kabupaten. Sistem koordinat apa pun dapat digunakan; pemrosesan dilakukan dalam UTM.",
     "Accepted formats: GeoPackage, GeoJSON, KML, or a shapefile in a .zip. Each feature is one area, such as one regency. Any coordinate system works; processing is done in UTM."],
    ["Gunakan ikon poligon atau persegi di kiri atas peta. Setiap bentuk yang digambar mewakili satu wilayah.", "Use the polygon or rectangle icon at the top left of the map. Each drawn shape is one area."],
    // batas administrasi BIG (2026-11-18); pola khusus harus sebelum pola umum "✓ {0} wilayah ..."
    ["Pilih batas administrasi (BIG)", "Choose an administrative boundary (BIG)"],
    ["Batas resmi Badan Informasi Geospasial, khusus wilayah Indonesia. Tidak perlu menyiapkan berkas; memerlukan koneksi internet.",
     "Official boundaries from the Indonesian Geospatial Information Agency (BIG), Indonesia only. No file needed; requires an internet connection."],
    ["Provinsi", "Province"], ["Kabupaten/kota", "Regency/city"], ["Memuat daftar provinsi…", "Loading provinces…"],
    ["— pilih provinsi —", "— choose a province —"], ["Daftar provinsi gagal dimuat", "Could not load provinces"], ["Coba lagi", "Retry"],
    ["Memuat daftar provinsi… ({0} dtk)", "Loading provinces… ({0} s)"],
    ["Sumber citra Sentinel-2 dan data pendukung", "Source of Sentinel-2 imagery and supporting data"],
    ["Sumber data pendukung (elevasi dan acuan sampel latih)", "Source of supporting data (elevation and training-sample reference)"],
    ["Sumber data pendukung", "Supporting data source"],
    ["Citra Anda tetap menjadi citra yang diklasifikasi. Dari sumber ini hanya diambil data elevasi (Copernicus DEM) dan acuan pemilihan sampel latih (Esri Land Cover dan ESA WorldCover, tanpa akun), lalu diselaraskan dengan grid citra Anda.",
     "Your imagery is still the imagery that gets classified. Only elevation (Copernicus DEM) and the training-sample reference (Esri Land Cover and ESA WorldCover, no account) are taken from this source, aligned to your imagery grid."],
    ["Citra Anda tetap menjadi citra yang diklasifikasi. Dari sumber ini hanya diambil data elevasi (Copernicus DEM) dan acuan pemilihan sampel latih (Dynamic World, memerlukan ID project Google Earth Engine), lalu diselaraskan dengan grid citra Anda.",
     "Your imagery is still the imagery that gets classified. Only elevation (Copernicus DEM) and the training-sample reference (Dynamic World, requires a Google Earth Engine project ID) are taken from this source, aligned to your imagery grid."],
    ["Kecamatan (opsional; kosongkan untuk seluruh kabupaten/kota)", "District (optional; leave empty for the whole regency/city)"],
    ["Desa/kelurahan (opsional; kosongkan untuk seluruh kecamatan)", "Village (optional; leave empty for the whole district)"],
    ["Satuan rekapitulasi", "Summary unit"], ["Per kabupaten/kota (disarankan)", "Per regency/city (recommended)"],
    ["Per kecamatan", "Per district"], ["Per desa/kelurahan", "Per village"], ["Satu wilayah (seluruh pilihan digabung)", "One area (all selections merged)"],
    ["Luas direkapitulasi dan laju pertumbuhan proyeksi dihitung per satuan ini. Satuan yang terlalu kecil (desa) membuat laju kurang stabil. Rekap per desa dan kecamatan tetap tersedia pada hasil proyeksi.",
     "Areas are summarised and projection growth rates are computed per this unit. Very small units (villages) make rates less stable. Village and district summaries remain available in the projection results."],
    ["Ambil batas", "Get boundary"],
    ["Sumber: layanan batas wilayah BIG (geoservices.big.go.id). Batas yang pernah diambil disimpan di komputer ini sehingga pemakaian berikutnya lebih cepat.",
     "Source: BIG boundary service (geoservices.big.go.id). Boundaries already fetched are cached on this computer, so later use is faster."],
    ["Cari…", "Search…"], ["Memuat…", "Loading…"], ["Pilih semua", "Select all"], ["Kosongkan", "Clear"], ["{0} pilihan", "{0} options"],
    ["Pilih provinsi dan sekurang-kurangnya satu kabupaten/kota.", "Choose a province and at least one regency/city."],
    ["Mengambil batas dari layanan BIG… (pengambilan pertama dapat memakan waktu beberapa menit)", "Fetching boundaries from the BIG service… (the first fetch may take a few minutes)"],
    ["Pilih wilayah administrasi, lalu klik Ambil batas.", "Choose an administrative area, then click Get boundary."],
    ["Langkah 2: pilih wilayah administrasi BIG, lalu klik Ambil batas.", "Step 2: choose a BIG administrative area, then click Get boundary."],
    ["batas BIG yang telah diambil", "the fetched BIG boundary"],
    ["✓ {0} wilayah · {1} · UTM EPSG:{2} · {3} desa/kelurahan (status batas: {4})", "✓ {0} areas · {1} · UTM EPSG:{2} · {3} villages (boundary status: {4})"],
    ["✓ {0} wilayah · {1} · UTM EPSG:{2} · {3} desa/kelurahan", "✓ {0} areas · {1} · UTM EPSG:{2} · {3} villages"],
    ["{0} wilayah · {1} (batas BIG)", "{0} areas · {1} (BIG boundary)"], [", dipotong menurut {0} wilayah (batas BIG)", ", clipped to {0} areas (BIG boundary)"],
    ["ya, dari batas desa BIG (langkah 2)", "yes, from the BIG village boundaries (step 2)"],
    ["ya, apabila RBI memuat batas desa (bila tidak, batas desa BIG)", "yes, if the RBI includes village boundaries (otherwise the BIG village boundaries)"],
    ["Layanan batas administrasi BIG (geoservices.big.go.id) tidak merespons. Coba lagi beberapa saat, atau gunakan opsi unggah berkas batas atau gambar di peta. (Rincian: {0})",
     "The BIG boundary service (geoservices.big.go.id) is not responding. Try again shortly, or upload a boundary file or draw on the map instead. (Details: {0})"],
    ["Wilayah terpilih seluas {0} ha melebihi batas {1} ha. Pilih lebih sedikit kabupaten/kota, lalu buat proyek terpisah untuk sisanya.",
     "The selected area of {0} ha exceeds the {1} ha limit. Choose fewer regencies/cities and create separate projects for the rest."],
    ["Tidak ada desa/kelurahan yang cocok dengan pilihan ini.", "No villages match this selection."],
    // bentuk tunggal (harus sebelum pola {0} wilayah)
    ["✓ 1 wilayah · {0} · UTM EPSG:{1}", "✓ 1 area · {0} · UTM EPSG:{1}"], ["✓ 1 wilayah telah digambar", "✓ 1 area drawn"],
    ["1 wilayah yang digambar", "1 drawn area"], [", dipotong menurut 1 wilayah", ", clipped to 1 area"], ["1 wilayah · {0}", "1 area · {0}"],
    // nama jenis citra (engine/unggah.py TEMPLAT)
    ["Sentinel-2 (ekspor GEE, 6 band B2-B3-B4-B8-B11-B12, x10000)", "Sentinel-2 (GEE export, 6 bands B2-B3-B4-B8-B11-B12, x10000)"],
    ["Sentinel-2 4 band 10 m (B2-B3-B4-B8, x10000)", "Sentinel-2 4 bands 10 m (B2-B3-B4-B8, x10000)"],
    ["PlanetScope 4 band SR (B-G-R-NIR, x10000)", "PlanetScope 4 bands SR (B-G-R-NIR, x10000)"],
    ["RGB 8-bit (foto udara, drone, CSRT warna asli)", "RGB 8-bit (aerial photo, drone, true-colour CSRT)"],
    ["RGB + NIR 8-bit (mis. SPOT/CSRT multispektral 8-bit)", "RGB + NIR 8-bit (e.g. SPOT/CSRT 8-bit multispectral)"],
    ["✓ {0} wilayah · {1} · UTM EPSG:{2}", "✓ {0} areas · {1} · UTM EPSG:{2}"], ["✓ {0} wilayah telah digambar", "✓ {0} areas drawn"],
    ["{0} wilayah yang digambar", "{0} drawn areas"], [", dipotong menurut {0} wilayah", ", clipped to {0} areas"],
    [", dipotong menurut {0} wilayah yang digambar", ", clipped to {0} drawn areas"],
    ["Batas wilayah sama sekali tidak tercakup oleh citra.", "The boundary is not covered by the imagery at all."],
    ["Batas wilayah yang tercakup citra: {0}%", "Share of the boundary covered by imagery: {0}%"],
    ["Cakupan data seluruh citra (hijau): {0}. Garis kuning menunjukkan jejak masing-masing citra.", "Data coverage of all images (green): {0}. Yellow lines show each image footprint."],
    // per kalimat: pesan cakupan dirangkai (cakupan + jejak + batas tercakup/wilayah yang dipotong)
    ["Cakupan data seluruh citra (hijau): {0}.", "Data coverage of all images (green): {0}."],
    ["Garis kuning menunjukkan jejak masing-masing citra.", "Yellow lines show each image footprint."],
    ["Batas wilayah yang tercakup citra: {0}%; wilayah yang dipotong: {1}.", "Share of the boundary covered by imagery: {0}%; clipped areas: {1}."],
    ["Batas yang telah diunggah", "the uploaded boundary"], ["wilayah yang telah digambar", "the drawn area"],
    ["Batas yang telah diunggah dan wilayah yang telah digambar", "the uploaded boundary and the drawn area"],

    // ---- data pendukung & poligon ----
    ["LBS (Lahan Baku Sawah)", "LBS (baseline paddy field map)"],
    ["Digunakan sebagai acuan sampel kelas sawah. Tanpa LBS, sampel sawah hanya berasal dari Dynamic World sehingga hasilnya kurang akurat.",
     "Used as the reference for paddy-field samples. Without LBS, paddy samples come only from Dynamic World and the result is less accurate."],
    ["LBS Nasional 2024", "National LBS 2024"], ["(bawaan)", "(default)"],
    ["Tidak perlu mengunggah berkas; LBS dipotong otomatis sesuai wilayah kajian.", "No upload needed; LBS is clipped to the study area automatically."],
    ["Unggah LBS lain", "Upload another LBS"], ["Misalnya LBS versi terbaru atau hasil pemutakhiran daerah.", "For example a newer LBS version or a regional update."],
    ["Tanpa LBS", "No LBS"], ["Sampel sawah hanya dari Dynamic World.", "Paddy samples only from Dynamic World."],
    ["Poligon digitasi manual (opsional, satu berkas per tahun)", "Manually digitised polygons (optional, one file per year)"],
    ["Setiap tahun memiliki poligon digitasinya sendiri, sehingga tersedia satu isian untuk setiap tahun citra. Format berkas bebas: setelah diunggah, Anda cukup memilih kolom yang berisi kelas dan memeriksa padanan setiap nilainya (misalnya \"Sawah\" → kelas 4). Sebagian poligon (±70%) digunakan untuk melatih model sehingga peta menjadi lebih tepat; sisanya (±30%)",
     "Each year has its own digitised polygons, so there is one slot per image year. Any file format works: after uploading, just choose the column that holds the class and check what each value maps to (e.g. \"Sawah\" → class 4). Part of the polygons (±70%) trains the model so the map becomes more accurate; the rest (±30%)"],
    ["hanya", "is"], ["digunakan untuk mengukur akurasi.", "used only to measure accuracy."],
    ["Belum punya poligon? Cara menyiapkannya", "No polygons yet? How to prepare them"],
    ["Unduh templat poligon (.gpkg)", "Download the polygon template (.gpkg)"], ["lalu buka di QGIS. Kolom", "and open it in QGIS. The"],
    ["sudah berupa pilihan 1–4 dan warnanya sudah diatur.", "column is already a 1–4 drop-down and the colours are set."],
    ["Tampilkan citra resolusi tinggi sebagai acuan (Google Satellite atau Esri World Imagery) pada tahun yang sama dengan citra.",
     "Show high-resolution imagery as reference (Google Satellite or Esri World Imagery) from the same year as the imagery."],
    ["Aktifkan mode edit, lalu gambar poligon kecil (±20 × 20 m sampai 1 ha) di area yang", "Turn on editing and draw small polygons (±20 × 20 m up to 1 ha) over"],
    ["seragam", "uniform"], [": satu poligon hanya berisi satu kelas.", " areas: one polygon holds one class only."],
    ["Sebar poligon ke seluruh wilayah kajian, minimal 30 poligon per kelas. Jangan menumpuk di satu lokasi yang mudah.",
     "Spread polygons across the whole study area, at least 30 per class. Do not cluster them in one easy spot."],
    ["Simpan, lalu unggah berkas .gpkg tersebut pada isian tahun yang sesuai. Untuk tahun lain, salin templat dan ulangi.",
     "Save, then upload the .gpkg in the matching year slot. For other years, copy the template and repeat."],
    ["Definisi kode kelas 1–4", "Class code definitions 1–4"],
    ["Tentukan tahun citra pada langkah 1 terlebih dahulu.", "Set the image years in step 1 first."],
    ["Tahun {0}", "Year {0}"], ["Hapus poligon tahun ini", "Remove polygons for this year"], ["Belum ada poligon untuk tahun ini.", "No polygons for this year yet."],
    ["Mengunggah…", "Uploading…"], ["Mengunggah… {0}%", "Uploading… {0}%"], ["Memeriksa isi berkas…", "Checking the file…"],
    ["Kolom yang berisi kelas", "Column holding the class"], ["{0} ({1} nilai)", "{0} ({1} values)"],
    ["Nilai di berkas", "Value in file"], ["Poligon", "Polygons"], ["(kosong)", "(empty)"], ["(tidak dipakai)", "(not used)"],
    ["Nilai yang dikenali (angka 1–4 atau nama seperti air, bangunan, hutan, sawah) sudah diisi otomatis. Periksa dan ubah bila perlu; warna poligon di peta mengikuti pilihan ini.",
     "Recognised values (numbers 1–4 or names such as water, building, forest, paddy) are filled in automatically. Check and change them if needed; polygon colours on the map follow this choice."],
    ["Lihat poligon di peta", "Show polygons on the map"],
    ["{0}: tidak ada poligon. Akurasi kelas ini tidak dapat dihitung.", "{0}: no polygons. Accuracy for this class cannot be computed."],
    ["{0}: hanya {1} poligon, sehingga hanya ±{2} poligon yang menguji kelas ini. Idealnya minimal 30 poligon per kelas.",
     "{0}: only {1} polygons, so only ±{2} polygons test this class. Ideally at least 30 polygons per class."],
    ["{0}: {1} poligon. Akurasi kelas ini sudah dapat dihitung, tetapi rentangnya masih lebar; idealnya minimal 30.",
     "{0}: {1} polygons. Accuracy for this class can be computed, but its range is still wide; ideally at least 30."],
    ["{0} poligon bernilai \"(tidak dipakai)\" dan diabaikan.", "{0} polygons marked \"(not used)\" are ignored."],
    ["{0} poligon lebih kecil dari satu piksel (100 m²) sehingga hampir tidak memberi informasi. Gambar poligon minimal ±20 × 20 m di area yang seragam.",
     "{0} polygons are smaller than one pixel (100 m²) and carry almost no information. Draw polygons of at least ±20 × 20 m over uniform areas."],
    ["{0} poligon berada di luar wilayah kajian; poligon tersebut hanya dipakai untuk melatih model, tidak untuk menghitung akurasi.",
     "{0} polygons lie outside the study area; they are used only for training, not for accuracy."],
    ["✓ {0} · {1} poligon dipakai · dibagi otomatis: 70% latih dan 30% uji per kelas", "✓ {0} · {1} polygons used · split automatically: 70% training and 30% test per class"],
    ["✓ {0} · {1} poligon dipakai · pembagian latih/uji mengikuti kolom peran", "✓ {0} · {1} polygons used · training/test split follows the role column"],
    ["⚠ {0}: pilih kolom kelas dan tentukan kelas untuk setiap nilai.", "⚠ {0}: choose the class column and set a class for each value."],
    ["⚠ {0}: kolom tahun berisi {1}, bukan {2}. Periksa apakah berkas diunggah pada tahun yang benar.", "⚠ {0}: the year column contains {1}, not {2}. Check that the file is in the right year slot."],
    ["⚠ {0}: tidak ada kolom yang dapat dipakai sebagai kelas (setiap kolom berisi lebih dari 40 nilai berbeda). Tambahkan kolom kelas berisi 1–4, atau gunakan templat.",
     "⚠ {0}: no column can serve as the class (each has more than 40 distinct values). Add a class column with 1–4, or use the template."],
    ["Langkah 3: berkas poligon digitasi tahun {0} belum sesuai; ganti atau hapus berkasnya.", "Step 3: the digitised polygon file for {0} is not valid yet; replace or remove it."],
    ["Langkah 3: unggah berkas LBS, atau pilih LBS Nasional.", "Step 3: upload an LBS file, or choose the national LBS."],
    ["Langkah 2: unggah berkas batas wilayah.", "Step 2: upload a boundary file."], ["Langkah 2: gambar wilayah di peta.", "Step 2: draw the area on the map."],

    // ---- jalankan ----
    ["Buat proyek dan jalankan", "Create project and run"], ["Proses belum dimulai.", "Not started yet."], ["Catatan proses (log)", "Process log"],
    ["Proses belum dijalankan", "Not run yet"], ["Mengunduh data dari Google Earth Engine…", "Downloading data from Google Earth Engine…"],
    ["Menjalankan klasifikasi…", "Running classification…"], ["Membandingkan peta dengan ESA WorldCover…", "Comparing the map with ESA WorldCover…"],
    ["Selesai", "Done"], ["Gagal: {0}", "Failed: {0}"], ["Proses terhenti karena server sempat dimatikan. Klik Lanjutkan untuk meneruskan.", "The process stopped because the server was shut down. Click Continue to resume."],
    ["Lanjutkan", "Continue"], ["Jalankan ulang", "Run again"],
    ["menunggu", "waiting"], ["sedang berjalan", "running"], ["selesai", "done"], ["gagal", "failed"], ["{0} · {1} detik", "{0} · {1} s"],
    ["Penyusunan sampel latih (konsensus dan poligon latih)", "Building training samples (consensus and training polygons)"],
    ["Penyusunan sampel latih (konsensus)", "Building training samples (consensus)"], ["Pelatihan model Random Forest", "Training the Random Forest model"],
    ["Klasifikasi dan perhitungan luas", "Classification and area calculation"], ["Uji akurasi dengan poligon uji", "Accuracy test with test polygons"],

    // ---- peta & legenda ----
    ["Kelas (arahkan kursor untuk definisi)", "Classes (hover for definitions)"], ["Perubahan (warna menunjukkan kelas tujuan)", "Change (colour shows the target class)"],
    ["Confidence (nilai ≥ 80 tidak ditampilkan)", "Confidence (values ≥ 80 hidden)"], ["0 (rendah)", "0 (low)"], ["Citra", "Imagery"],
    ["Komposit warna asli (merah, hijau, biru).", "True-colour composite (red, green, blue)."], ["Citra {0}", "Imagery {0}"], ["Perubahan {0}→{1}", "Change {0}→{1}"],
    ["Proyeksi kelas · {0}", "Projected classes · {0}"], ["Lahan terbangun baru · {0}", "New built-up land · {0}"],
    ["Terbangun {0} (peta)", "Built-up {0} (map)"], ["Menjadi terbangun {0}–{1}", "Becomes built-up {0}–{1}"],
    ["Kesesuaian menjadi lahan terbangun", "Suitability for built-up land"], ["rendah", "low"], ["tinggi", "high"],
    ["Peluang relatif dari model ({0}) untuk Vegetasi Tertutup dan Kelas 4 pada kondisi {1}. Yang dipakai hanya urutannya, bukan nilai mutlaknya.",
     "Relative probability from the model ({0}) for Closed Vegetation and Class 4 under {1} conditions. Only the ranking is used, not the absolute value."],
    ["Penghambat", "Constraints"], ["Penghambat mutlak (semua skenario)", "Absolute constraints (all scenarios)"],
    ["KP2B (skenario KP2B dilindungi)", "KP2B (KP2B protected scenario)"],
    ["KP2B (skenario LP2B dilindungi)", "KP2B (LP2B protected scenario)"], ["LP2B (skenario LP2B dilindungi)", "LP2B (LP2B protected scenario)"],
    ["LP2B (opsional)", "LP2B (optional)"],
    ["Poligon LP2B atau usulan LP2B (.zip berisi shapefile, .gpkg, atau .geojson). Seluruh poligon dianggap LP2B dan dikunci pada skenario LP2B dilindungi. Jika diunggah, KP2B dari RTRW tidak dipakai untuk skenario tersebut.",
     "LP2B or proposed LP2B polygons (.zip with shapefiles, a .gpkg, or a .geojson). All polygons are treated as LP2B and locked in the LP2B protected scenario. If uploaded, RTRW KP2B is not used for that scenario."],
    ["{0} poligon, {1} ha. Seluruh poligon dikunci pada skenario LP2B dilindungi.", "{0} polygons, {1} ha. All polygons are locked in the LP2B protected scenario."],
    ["LP2B dilindungi (LP2B unggahan)", "LP2B protected (uploaded LP2B)"], ["LP2B dilindungi (KP2B RTRW)", "LP2B protected (RTRW KP2B)"],
    ["LP2B menjadi terbangun s.d. {0}", "LP2B becoming built-up by {0}"], ["dari {0} ha LP2B", "of {0} ha LP2B"],
    ["Di LP2B (ha)", "In LP2B (ha)"], ["Di LP2B", "In LP2B"], ["LBS (skenario LBS dilindungi)", "LBS (LBS protected scenario)"],
    ["Rincian luas pada tab Proyeksi, bagian Faktor dan penghambat.", "Area details in the Projection tab, Factors and constraints section."],
    ["Transparansi", "Opacity"], ["Peta latar", "Basemap"], ["Satelit", "Satellite"],
    ["Klik pada peta untuk melihat kelas, confidence, dan hasil proyeksi di titik tersebut.", "Click the map to see the class, confidence, and projection at that point."],
    ["Skenario", "Scenario"], ["Penentu lokasi", "Location model"], ["Ciutkan panel", "Collapse panel"], ["Proyeksi {0}", "Projection {0}"],
    ["Terbangun baru", "New built-up"], ["Kesesuaian", "Suitability"], ["PROYEKSI", "PROJECTION"],

    // ---- panel hasil ----
    ["Ringkasan", "Summary"], ["Akurasi", "Accuracy"], ["Luas", "Area"], ["Perubahan", "Change"], ["Pemeriksaan mutu", "Quality checks"],
    ["Unduh berkas…", "Download files…"], ["{0}% wilayah {1} · {2} ha dibanding {3}", "{0}% of area {1} · {2} ha vs {3}"], ["{0}% wilayah {1}", "{0}% of area {1}"],
    ["Akurasi {0}", "Accuracy {0}"], ["Kappa {0} · CI95 {1} · {2} poligon uji", "Kappa {0} · CI95 {1} · {2} test polygons"],
    ["poligon uji belum tersedia", "no test polygons yet"], ["Pemeriksaan mutu otomatis", "Automatic quality checks"],
    ["{0} peringatan", "{0} warning(s)"], ["LBS (unggahan)", "LBS (upload)"], ["Area citra", "Image area"], ["unggahan", "upload"], ["Baik", "Good"], ["rincian pada tab Pemeriksaan mutu", "details in the Quality checks tab"],
    ["Metode: gabungan (sampel konsensus Dynamic World dan LBS ditambah poligon latih); akurasi dihitung hanya dari poligon uji yang tidak digunakan untuk melatih model.",
     "Method: combined (Dynamic World and LBS consensus samples plus training polygons); accuracy is computed only from test polygons not used for training."],
    ["Metode: konsensus (Dynamic World dan LBS); poligon uji tidak tersedia.", "Method: consensus (Dynamic World and LBS); no test polygons."],
    ["Metode: konsensus (Dynamic World); poligon uji tidak tersedia.", "Method: consensus (Dynamic World); no test polygons."],
    ["Perkiraan kesesuaian {0}", "Estimated agreement {0}"], ["belum terverifikasi", "not verified"], ["perkiraan", "estimate"],
    ["sama dengan ESA WorldCover {0} ({1}% bila kelas 3 dan 4 digabung); bukan akurasi. Unggah poligon uji untuk akurasi terukur.",
     "agrees with ESA WorldCover {0} ({1}% with classes 3 and 4 merged); not accuracy. Upload test polygons for measured accuracy."],
    ["Akurasi peta", "Map accuracy"], ["· bersifat indikatif karena poligon uji bukan sampel acak (tanpa koreksi luas)", "· indicative, because test polygons are not a random sample (no area correction)"],
    ["Overall Accuracy {0}", "Overall Accuracy {0}"], ["CI95 {0}", "CI95 {0}"], ["≥ 0,80 (target tercapai)", "≥ 0.80 (target met)"], ["< 0,80 (di bawah target)", "< 0.80 (below target)"],
    ["Poligon uji", "Test polygons"], ["tidak digunakan untuk melatih model", "not used to train the model"], ["Per kelas (%)", "Per class (%)"],
    ["Producer's Accuracy rendah berarti kelas tersebut sering tidak terpetakan; User's Accuracy rendah berarti peta sering keliru menetapkan kelas tersebut.",
     "Low Producer's Accuracy means the class is often missed; low User's Accuracy means the map often assigns that class wrongly."],
    ["Confusion matrix (jumlah poligon)", "Confusion matrix (number of polygons)"], ["Acuan ↓ / Peta →", "Reference ↓ / Map →"],
    ["Sel diagonal (hijau) menunjukkan klasifikasi benar; sel lain (merah) menunjukkan kesalahan klasifikasi.", "Diagonal cells (green) are correct; other cells (red) are misclassifications."],
    ["Acuan {0}", "Reference {0}"], ["Peta {0}", "Map {0}"], ["{0} poligon", "{0} polygons"],
    ["Akurasi terukur belum tersedia karena proyek ini tidak memiliki poligon uji. Unggah poligon digitasi manual (langkah 3) untuk mengukurnya.",
     "Measured accuracy is not available because this project has no test polygons. Upload manually digitised polygons (step 3) to measure it."],
    ["Perkiraan kesesuaian dengan ESA WorldCover", "Estimated agreement with ESA WorldCover"],
    ["Angka ini", "This figure is"], ["bukan akurasi", "not accuracy"],
    [": menunjukkan seberapa sama peta dengan peta global ESA WorldCover 10 m, yang juga memiliki kesalahan (akurasi global ±75%). WorldCover memasukkan pekarangan dan kebun campur berpohon ke kelas pohon, sedangkan BhumiLens memasukkannya ke kelas 4, sehingga kesesuaian kelas 3 dan 4 cenderung lebih rendah dari kenyataan. Akurasi terukur hanya diperoleh dari poligon uji.",
     ": it shows how similar the map is to the global ESA WorldCover 10 m map, which has its own errors (global accuracy ±75%). WorldCover puts tree-covered home gardens and mixed gardens into the tree class, whereas BhumiLens puts them in class 4, so agreement for classes 3 and 4 tends to understate reality. Measured accuracy comes only from test polygons."],
    ["Kesesuaian {0}", "Agreement {0}"], ["dengan ESA WorldCover {0}", "with ESA WorldCover {0}"], ["dengan ESA WorldCover {0} (selisih {1} tahun)", "with ESA WorldCover {0} ({1}-year gap)"],
    ["Kelas 3 dan 4 digabung", "Classes 3 and 4 merged"], ["mengabaikan beda definisi kebun campur dan pekarangan", "ignores the definition gap for mixed and home gardens"],
    ["Kappa terhadap WorldCover", "Kappa against WorldCover"], ["{0} piksel dibandingkan", "{0} pixels compared"],
    ["Porsi di peta (%)", "Share in map (%)"], ["Porsi di WorldCover (%)", "Share in WorldCover (%)"],
    ["Peta → sama dengan WorldCover (%)", "Map → same as WorldCover (%)"], ["WorldCover → sama dengan peta (%)", "WorldCover → same as map (%)"],
    ["Perkiraan kesesuaian dengan ESA WorldCover tidak tersedia: {0}", "Estimated agreement with ESA WorldCover is not available: {0}"],
    ["Batang pudar: {0}", "Faded bars: {0}"], ["Batang pekat: {0}", "Solid bars: {0}"], ["{0}: {1} ha", "{0}: {1} ha"],
    ["Komposisi per wilayah", "Composition per area"], ["Wilayah ({0}, ha)", "Area ({0}, ha)"], ["Seluruh wilayah", "Whole area"],
    ["Analisis perubahan memerlukan sekurang-kurangnya dua tahun.", "Change analysis needs at least two years."],
    ["Perubahan neto {0} → {1}", "Net change {0} → {1}"], ["Matriks perubahan (ha)", "Change matrix (ha)"],
    ["Baris menunjukkan kelas tahun {0} dan kolom menunjukkan kelas tahun {1}. Sel diagonal menunjukkan area yang tidak berubah.",
     "Rows are the {0} classes and columns are the {1} classes. Diagonal cells are unchanged areas."],
    ["Total area yang berubah kelas: {0} ({1}% wilayah kajian).", "Total area that changed class: {0} ({1}% of the study area)."],
    ["{0} ↓ / {1} →", "{0} ↓ / {1} →"], ["Tidak terdapat peringatan.", "No warnings."], ["Tutup", "Close"],

    // ---- unduh ----
    ["Unduh berkas proyek", "Download project files"],
    ["Pilih berkas yang ingin diunduh. Semua berkas pilihan dikemas dalam satu berkas .zip. Berkas besar, misalnya citra, memerlukan waktu lebih lama.",
     "Choose the files to download. All selected files are packed into one .zip. Large files such as imagery take longer."],
    ["Siapkan unduhan", "Prepare download"], ["Memuat daftar berkas…", "Loading file list…"], ["Belum ada berkas yang dapat diunduh.", "No files to download yet."],
    ["Belum ada berkas yang dipilih.", "No files selected."], ["{0} berkas, {1}", "{0} files, {1}"], ["{0} {1} berkas.", "{0} {1} files."],
    
    
    ["Perkiraan selesai sekitar pukul {0}.", "Expected to finish around {0}."], [", pengunduhan sedang diukur…", ", measuring download speed…"],
    
    
    ["Sedang mengemas {0}.", "Packing {0}."],
    
    
    
    ["✕ Pengemasan gagal: {0}", "✕ Packing failed: {0}"], ["Pilih minimal satu berkas.", "Choose at least one file."],
    ["{0} detik", "{0} s"], ["{0} menit", "{0} min"], ["{0} jam", "{0} h"],
    ["Hasil klasifikasi", "Classification results"], ["Peta kelas per tahun, luas, dan akurasi.", "Class maps per year, areas, and accuracy."],
    ["Pemeriksaan klasifikasi", "Classification checks"], ["Peta confidence, sampel latih, dan uji poligon.", "Confidence maps, training samples, and polygon tests."],
    ["Proses klasifikasi", "Classification process"], ["Model Random Forest, tabel sampel latih, dan cross validation.", "Random Forest model, training sample table, and cross validation."],
    ["Hasil proyeksi", "Projection results"], ["Peta proyeksi per skenario dan tahun serta rekapitulasinya.", "Projection maps per scenario and year, with summaries."],
    ["Pemeriksaan proyeksi", "Projection checks"], ["Peta kesesuaian, penghambat, dan faktor pendorong.", "Suitability, constraint, and driver maps."],
    ["Proses proyeksi", "Projection process"], ["Model, faktor, dan data Open Buildings.", "Models, factors, and Open Buildings data."],
    ["Citra satelit", "Satellite imagery"], ["Komposit citra per tahun dan musim.", "Image composites per year and season."],
    ["Data pendukung GEE", "GEE supporting data"], ["DEM, lereng, Dynamic World, dan ESA WorldCover.", "DEM, slope, Dynamic World, and ESA WorldCover."],
    ["Batas dan data unggahan", "Boundaries and uploads"], ["Batas wilayah kajian, LBS, poligon digitasi, RBI, RTRW, dan pengaturan proyek.", "Study-area boundary, LBS, digitised polygons, RBI, RTRW, and project settings."],
    ["Catatan proses", "Process logs"], ["Log unduhan, klasifikasi, dan proyeksi.", "Download, classification, and projection logs."],

    // ---- pemeriksaan mutu (pesan server) ----
    ["Data LBS tidak tersedia. Sampel kelas sawah hanya berasal dari Dynamic World sehingga pemetaan sawah kurang akurat. Unggah LBS apabila tersedia.",
     "No LBS data. Paddy samples come only from Dynamic World, so paddy mapping is less accurate. Upload LBS if available."],
    ["Poligon uji belum tersedia sehingga akurasi peta belum dapat dihitung. Hasil cross validation pada folder 3_proses bukan merupakan akurasi peta.",
     "No test polygons yet, so map accuracy cannot be computed. Cross-validation results in the 3_proses folder are not map accuracy."],
    ["Wilayah kajian seluas {0} ha; pengunduhan data dari Google Earth Engine dapat memerlukan waktu beberapa jam.", "The study area covers {0} ha; downloading from Google Earth Engine may take several hours."],
    ["Citra {0} ({1}): {2}% wilayah kajian tidak memiliki data, akibat tutupan awan atau tidak adanya akuisisi.", "Imagery {0} ({1}): {2}% of the study area has no data because of cloud cover or missing acquisitions."],
    ["Dynamic World {0}: {1}% wilayah kajian diamati kurang dari tiga kali (median {2} kali); sampel konsensus tidak diambil pada area tersebut.",
     "Dynamic World {0}: {1}% of the study area was observed fewer than three times (median {2}); no consensus samples are taken there."],
    ["Peta {0}: {1}% piksel memiliki confidence di bawah 60. Periksa area tersebut pada lapisan confidence.", "Map {0}: {1}% of pixels have confidence below 60. Check those areas on the confidence layer."],
    ["Sampel {0} tahun {1} hanya berjumlah {2} piksel (kurang dari 300).", "{0} samples for {1}: only {2} pixels (fewer than 300)."],
    ["Kelas {0} tidak dipetakan karena sampel latihnya terlalu sedikit ({1} piksel dari {2} lokasi). Area kelas ini akan masuk ke kelas lain; perluas wilayah kajian atau unggah poligon digitasi untuk kelas tersebut.",
     "Class {0} is not mapped because it has too few training samples ({1} pixels from {2} locations). Its area will fall into other classes; enlarge the study area or upload digitised polygons for that class."],
    ["Sebanyak {0}% wilayah kajian berubah kelas pada periode {1}–{2}. Angka ini tergolong besar; sebagian kemungkinan merupakan perubahan semu akibat perbedaan kondisi citra.",
     "{0}% of the study area changed class in {1}–{2}. This is large; part of it is probably spurious change from differing image conditions."],
    ["Badan Air (di dalam wilayah kajian)", "Water Body (inside the study area)"], ["Badan Air (di luar wilayah kajian)", "Water Body (outside the study area)"],
    ["Lahan Terbangun (Dynamic World)", "Built-up Land (Dynamic World)"], ["Vegetasi Tertutup (Dynamic World)", "Closed Vegetation (Dynamic World)"],
    ["Sawah dan Vegetasi/Lahan Terbuka (di dalam LBS)", "Paddy and Open Vegetation/Land (inside LBS)"],
    ["Sawah dan Vegetasi/Lahan Terbuka (di luar LBS, Dynamic World)", "Paddy and Open Vegetation/Land (outside LBS, Dynamic World)"],
    ["Poligon digitasi (latih)", "Digitised polygons (training)"],

    // ---- proyeksi: kartu pengaturan ----
    ["Proyeksi lahan terbangun", "Built-up land projection"],
    ["Memproyeksikan pertumbuhan Lahan Terbangun dari tren dua peta klasifikasi. Luas pertumbuhan dihitung dengan laju rantai Markov per wilayah, sedangkan lokasinya ditentukan oleh model peluang dari faktor pendorong. Lahan terbangun dianggap permanen dan hanya Vegetasi Tertutup serta Kelas 4 yang dapat berubah menjadi lahan terbangun.",
     "Projects Built-up Land growth from the trend between two classification maps. The amount of growth comes from Markov chain rates per area, and its location from a probability model of driving factors. Built-up land is treated as permanent, and only Closed Vegetation and Class 4 can become built-up."],
    ["Periode kalibrasi (tren yang dilanjutkan ke masa depan)", "Calibration period (trend carried into the future)"], ["Tahun awal", "Start year"], ["Tahun akhir", "End year"],
    ["{0} → {1} (proyek ini hanya memiliki dua tahun peta)", "{0} → {1} (this project has only two map years)"],
    ["Proyeksi sampai tahun", "Project up to"], ["{0} (bertahap: {1})", "{0} (in steps: {1})"],
    ["Proyeksi dihitung bertahap per {0} tahun (sama dengan periode kalibrasi): {1}.", "The projection runs in {0}-year steps (same as the calibration period): {1}."],
    ["Setiap tahap memakai hasil tahap sebelumnya sebagai kondisi awal, dengan laju perubahan {0}–{1}. Makin jauh tahunnya, makin besar ketidakpastiannya.",
     "Each step starts from the previous step's result, using the {0}–{1} change rate. The further ahead, the greater the uncertainty."],
    ["Regresi logistik biner", "Binary logistic regression"], ["(model utama)", "(main model)"], ["Koefisien setiap faktor dapat dibaca dan dijelaskan.", "Each factor's coefficient can be read and explained."],
    ["ANN (MLP) sebagai pembanding", "ANN (MLP) as a comparison"],
    ["Dilatih dengan data, faktor, dan jatah luas yang sama. Hasilnya ditampilkan sebagai rentang ketidakpastian model. Waktu proses bertambah beberapa menit.",
     "Trained with the same data, factors, and area quota. Results are shown as a model uncertainty range. Adds a few minutes of processing."],
    ["Faktor koreksi luas (opsional)", "Area correction factor (optional)"],
    ["Peta perubahan dapat memuat perubahan palsu, sehingga laju Markov terlalu tinggi. Bila Anda sudah mengukur luas perubahan nyata dengan titik cek berlabel, isi faktor = luas perubahan nyata ÷ luas perubahan menjadi lahan terbangun di peta (misalnya 0,51). Faktor ini khas untuk wilayah dan periode proyek ini; jangan memakai angka dari wilayah lain. Kosongkan bila tanpa koreksi. Pembanding Open Buildings pada tab Validasi model memberi petunjuk apakah koreksi diperlukan.",
     "Change maps can contain false change, which inflates the Markov rate. If you have measured the real change area with labelled check points, enter factor = real change area ÷ mapped change to built-up (e.g. 0.51). The factor is specific to this project's area and period; do not reuse a figure from elsewhere. Leave empty for no correction. The Open Buildings comparison in the Model validation tab hints whether a correction is needed."],
    ["tanpa koreksi", "no correction"], ["Sumber, misalnya 349 titik cek, CI95 0,23–0,80", "Source, e.g. 349 check points, CI95 0.23–0.80"],
    ["RBI 1:25.000 kondisi tahun awal kalibrasi (opsional)", "RBI 1:25,000 for the calibration start year (optional)"],
    ["Berkas .zip berisi File Geodatabase (.gdb) atau shapefile RBI (boleh beberapa folder per kabupaten), atau .gpkg. Menambah faktor jarak ke jalan, pusat kabupaten/kota, dan fasilitas umum; penghambat sempadan pantai dan sungai; serta rekapitulasi per desa.",
     "A .zip with an RBI File Geodatabase (.gdb) or shapefiles (several folders per regency are fine), or a .gpkg. Adds distance to roads, regency/city centres, and public facilities; coastal and river buffer constraints; and per-village summaries."],
    ["RBI terbaru untuk jalan saat proyeksi (opsional)", "Latest RBI for roads during projection (optional)"],
    ["Jika diunggah, jarak ke jalan pada langkah proyeksi dihitung dari RBI ini (kondisi jaringan jalan terbaru). Jika tidak, jalan dari RBI di atas tetap dipakai.",
     "If uploaded, road distance during projection is computed from this RBI (latest road network). Otherwise the roads from the RBI above are used."],
    ["RTRW pola ruang (opsional)", "RTRW spatial plan (optional)"],
    ["Berkas .zip berisi shapefile, .gpkg, atau .geojson. Setelah diunggah, tandai nilai yang termasuk kawasan lindung (penghambat mutlak), KP2B (skenario LP2B dilindungi bila LP2B tidak diunggah), dan kawasan perkotaan (lebar sempadan sungai).",
     "A .zip with shapefiles, a .gpkg, or a .geojson. After uploading, mark the values that are protected areas (absolute constraint), KP2B (LP2B protected scenario when no LP2B is uploaded), and urban areas (river buffer width)."],
    ["Yang akan digunakan", "What will be used"], ["Jalankan proyeksi", "Run projection"], ["Proyeksi belum dijalankan.", "Projection not run yet."],
    ["Catatan proses proyeksi (log)", "Projection log"], ["Menjalankan proyeksi… {0}%", "Running projection… {0}%"], ["Proyeksi selesai ({0}).", "Projection finished ({0})."],
    ["Faktor pendorong", "Driving factors"], ["Penghambat (lokasi yang tidak boleh terbangun)", "Constraints (locations that cannot be built up)"],
    ["Model dan uji blok spasial", "Model and spatial block test"], ["Pembanding Open Buildings (luas perubahan)", "Open Buildings comparison (change area)"],
    ["Proyeksi dan rekapitulasi", "Projection and summaries"],
    ["Hapus", "Remove"], ["Hapus dari pengaturan proyeksi", "Remove from the projection settings"], ["Ganti", "Replace"],
    ["Unggah berkas lain sebagai pengganti", "Upload another file instead"], ["sudah ada", "already present"], ["tidak ada", "none"],
    ["{0} layer dikenali ({1}).", "{0} layers recognised ({1})."], ["Tidak ditemukan: {0}.", "Not found: {0}."],
    ["Jalan utama {0} ruas, jalan lokal {1} ruas.", "Main roads {0} segments, local roads {1} segments."],
    ["Kantor pusat kabupaten/kota: {0}.", "Regency/city head offices: {0}."], ["{0} poligon dari {1} lapisan", "{0} polygons from {1} layers"],
    ["Kolom RTRW yang ditampilkan", "RTRW column shown"], [". Tandai nilai kawasan pada tabel di bawah.", ". Mark the zone values in the table below."],
    ["Centang awal adalah saran otomatis berdasarkan nama kawasan; periksa dan sesuaikan.", "Initial ticks are automatic suggestions from zone names; check and adjust them."],
    ["Lindung", "Protected"], ["Perkotaan", "Urban"], ["menjadi penghambat mutlak,", "becomes an absolute constraint,"],
    ["dilindungi pada skenario KP2B dilindungi, dan", "is protected in the KP2B protected scenario, and"],
    ["dikunci pada skenario LP2B dilindungi bila LP2B tidak diunggah, dan", "is locked in the LP2B protected scenario when no LP2B is uploaded, and"],
    ["menentukan lebar sempadan sungai (10–15 m, di luar perkotaan 50 m).", "sets the river buffer width (10–15 m; 50 m outside urban areas)."],
    ["Belum ada nilai RTRW yang ditandai, sehingga RTRW tidak berpengaruh.", "No RTRW values are marked yet, so RTRW has no effect."],
    ["Peta kalibrasi", "Calibration maps"], ["Periode kalibrasi", "Calibration period"], ["Laju per periode", "Rate per period"],
    ["laju Markov peta × {0}", "map Markov rate × {0}"], ["titik awal proyeksi", "projection start"],
    ["; dipakai sama untuk setiap langkah proyeksi.", "; applied equally to every projection step."],
    ["Peta klasifikasi diperbarui setelah proyeksi ini dibuat. Jalankan ulang proyeksi agar hasilnya sesuai.", "The classification map was updated after this projection. Run the projection again to match."],
    ["✕ Data proyeksi tidak dapat dimuat:", "✕ Projection data could not be loaded:"],
    ["ℹ {0} tidak digunakan pada pilihan ini. Data tersebut tetap tersimpan dan dapat digunakan kembali dengan memilih opsi semula.",
     "ℹ Not used with this choice: {0}. The data stay saved and can be used again by choosing the original option."],

    // ---- proyeksi: tab hasil ----
    ["Validasi model", "Model validation"], ["Faktor dan penghambat", "Factors and constraints"],
    ["BAU (tren berlanjut)", "BAU (trend continues)"], ["KP2B dilindungi", "KP2B protected"], ["LP2B dilindungi", "LP2B protected"], ["LBS dilindungi", "LBS protected"],
    ["Regresi logistik", "Logistic regression"],
    ["Asumsi: laju perubahan {0}–{1} berlanjut; hanya Vegetasi Tertutup dan Kelas 4 yang dapat menjadi lahan terbangun. Tampilkan lapisan \"Terbangun baru\" di peta untuk melihat lokasinya.",
     "Assumption: the {0}–{1} change rate continues; only Closed Vegetation and Class 4 can become built-up. Show the \"New built-up\" layer on the map to see the locations."],
    ["Terbangun {0}", "Built-up {0}"], ["+{0} ha pada {1}", "+{0} ha in {1}"], ["Terbangun baru (ha)", "New built-up (ha)"],
    ["LBS menjadi terbangun s.d. {0}", "LBS becoming built-up by {0}"], ["KP2B menjadi terbangun s.d. {0}", "KP2B becoming built-up by {0}"],
    ["{0}% dari {1} ha LBS di wilayah kajian", "{0}% of {1} ha LBS in the study area"], ["dari {0} ha LBS di wilayah kajian", "of {0} ha LBS in the study area"],
    ["dari {0} ha KP2B RTRW", "of {0} ha RTRW KP2B"],
    ["Luas sudah dikoreksi: laju Markov peta × {0}", "Area corrected: map Markov rate × {0}"],
    ["Tanpa koreksi luas. {0} Rincian pada bagian Validasi model.", "No area correction. {0} Details in the Model validation section."],
    ["Bangunan baru menurut Open Buildings sekitar {0}% dari perubahan menjadi lahan terbangun di peta. Faktor koreksi luas {1} dari titik cek sudah diterapkan pada proyeksi.",
     "New buildings according to Open Buildings are about {0}% of the mapped change to built-up. An area correction factor of {1} from check points has been applied."],
    ["Bangunan baru menurut Open Buildings hanya sekitar {0}% dari perubahan menjadi lahan terbangun di peta. Peta kemungkinan melebihkan perubahan sekitar {1} kali, sehingga luas proyeksi cenderung batas atas. Ukur faktor koreksi luas dengan titik cek berlabel, lalu isi di pengaturan proyeksi.",
     "New buildings according to Open Buildings are only about {0}% of the mapped change to built-up. The map probably overstates change about {1} times, so projected areas are an upper bound. Measure an area correction factor with labelled check points and enter it in the projection settings."],
    ["Bangunan baru menurut Open Buildings sekitar {0} kali perubahan di peta; peta mungkin melewatkan sebagian perubahan. Open Buildings juga dapat menghitung pemadatan bangunan di lahan yang sudah terbangun.",
     "New buildings according to Open Buildings are about {0} times the mapped change; the map may miss some change. Open Buildings can also count densification on land that is already built-up."],
    ["Luas bangunan baru menurut Open Buildings sejalan dengan perubahan di peta (sekitar {0}%).", "New building area according to Open Buildings is consistent with the mapped change (about {0}%)."],
    ["Peta tidak memuat perubahan menjadi lahan terbangun; perbandingan tidak dapat dihitung.", "The map has no change to built-up land; the comparison cannot be computed."],
    ["Jatah luas sama di semua skenario; perlindungan memindahkan pertumbuhan ke lokasi lain, bukan menguranginya.", "The area quota is the same in every scenario; protection moves growth elsewhere rather than reducing it."],
    ["Perbandingan skenario ({0}, {1}–{2})", "Scenario comparison ({0}, {1}–{2})"], ["Di LBS", "In LBS"], ["Di KP2B", "In KP2B"],
    ["Di LBS (ha)", "In LBS (ha)"], ["Di KP2B (ha)", "In KP2B (ha)"], ["Baru (ha)", "New (ha)"], ["Baru s.d.", "New by"], ["Baru s.d. {0}", "New by {0}"],
    ["% LBS", "% LBS"], ["LBS (ha)", "LBS (ha)"], ["Per wilayah ({0})", "Per area ({0})"],
    ["\"Baru s.d.\" = luas yang menjadi terbangun pada langkah tersebut (ha). % LBS = porsi LBS wilayah yang diproyeksikan menjadi terbangun.",
     "\"New by\" = area that becomes built-up in that step (ha). % LBS = share of the area's LBS projected to become built-up."],
    ["10 kecamatan teratas ({0})", "Top 10 districts ({0})"], ["LBS menjadi terbangun", "LBS becoming built-up"], ["terbangun baru", "new built-up"],
    ["10 desa teratas", "Top 10 villages"], ["Kecamatan", "District"], ["Desa", "Village"],
    ["Diurutkan menurut luas LBS yang diproyeksikan menjadi terbangun; daftar lengkap di rekap_proyeksi (unduh hasil).", "Sorted by LBS area projected to become built-up; the full list is in rekap_proyeksi (download results)."],
    ["Diurutkan menurut luas terbangun baru; daftar lengkap di rekap_proyeksi (unduh hasil).", "Sorted by new built-up area; the full list is in rekap_proyeksi (download results)."],
    ["Regresi logistik dibanding ANN ({0})", "Logistic regression vs ANN ({0})"], ["Lokasi terbangun baru yang sama", "Same new built-up locations"],
    ["Luas sama (dari Markov), lokasi dapat berbeda.", "Same area (from Markov), locations may differ."],
    ["Uji sensitivitas jalan: {0}% lokasi terbangun baru {1} sama bila jalan lokal memakai RBI kalibrasi alih-alih RBI terbaru.",
     "Road sensitivity test: {0}% of new built-up locations in {1} are the same when local roads use the calibration RBI instead of the latest RBI."],
    ["Uji simulasi pada blok spasial yang tidak dipakai belajar", "Simulation test on spatial blocks not used for training"],
    ["(Figure of Merit) = benar berubah ÷ (benar + terlewat + salah alarm), 0–1.", "(Figure of Merit) = correct change ÷ (correct + missed + false alarm), 0–1."],
    ["= kemampuan membedakan piksel yang berubah dan tidak (0,5 = acak).", "= ability to separate changed from unchanged pixels (0.5 = random)."],
    ["menilai kesepakatan perubahan di atas kebetulan; model tanpa perubahan bernilai 0.", "rates change agreement beyond chance; a no-change model scores 0."],
    ["= korelasi jumlah perubahan per sel 1 km. Baris hijau = model utama; baris abu-abu = pembanding.", "= correlation of change amounts per 1 km cell. Green row = main model; grey rows = baselines."],
    ["Uji blok spasial tidak dapat dihitung (blok ujian tidak memuat perubahan).", "The spatial block test cannot be computed (test blocks contain no change)."],
    ["Tanpa perubahan", "No change"], ["Lokasi acak", "Random location"], ["Model", "Model"],
    ["Pembanding luas perubahan: Google Open Buildings Temporal", "Change area comparison: Google Open Buildings Temporal"],
    ["Perubahan menjadi terbangun di peta (ha)", "Mapped change to built-up (ha)"], ["Bangunan baru Open Buildings (ha)", "New buildings, Open Buildings (ha)"],
    ["Perubahan peta didukung", "Mapped change supported"], ["Bangunan baru tertangkap peta", "New buildings captured by the map"],
    ["Open Buildings {0}, cakupan {1}% wilayah. Rasio di bawah 1 berarti peta mencatat perubahan lebih luas daripada bangunan baru yang terdeteksi. Petunjuk saja: faktor koreksi luas sebaiknya diukur dengan titik cek berlabel, bukan diambil dari rasio ini.",
     "Open Buildings {0}, covering {1}% of the area. A ratio below 1 means the map records more change than the new buildings detected. Indicative only: the area correction factor should be measured with labelled check points, not taken from this ratio."],
    ["Tidak dihitung: {0}.", "Not computed: {0}."], ["data tidak tersedia", "data not available"],
    ["Laju Markov (berapa luas)", "Markov rate (how much)"], ["Kelas asal", "Source class"], ["Luas kelas asal (ha)", "Source class area (ha)"],
    ["Menjadi terbangun (ha)", "Becomes built-up (ha)"],
    ["Laju = porsi kelas asal yang menjadi lahan terbangun selama periode kalibrasi", "Rate = share of the source class that became built-up during the calibration period"],
    ["Koefisien regresi logistik (terstandar)", "Logistic regression coefficients (standardised)"],
    ["Merah = negatif (makin kecil nilai faktor, makin mungkin menjadi terbangun; untuk jarak berarti makin dekat makin mungkin). Hijau = positif. Panjang batang = besar pengaruh per 1 simpangan baku. Arahkan kursor untuk contoh perubahan odds.",
     "Red = negative (the smaller the factor, the more likely to become built-up; for distance, closer is more likely). Green = positive. Bar length = effect size per 1 standard deviation. Hover for example odds changes."],
    ["b terstandar {0} · odds ratio per 1 SD {1}", "standardised b {0} · odds ratio per 1 SD {1}"],
    ["Permutation importance · {0}", "Permutation importance · {0}"],
    ["Penurunan AUC di blok ujian bila faktor diacak; berlaku untuk kedua penentu lokasi sehingga peran faktor dapat dibandingkan.",
     "Drop in AUC on test blocks when a factor is shuffled; applies to both location models so factor roles can be compared."],
    ["Skrining faktor (AUC satu faktor)", "Factor screening (single-factor AUC)"], ["Median berubah", "Median changed"], ["Median tidak berubah", "Median unchanged"],
    ["AUC 0,5 = tidak membedakan; di bawah 0,5 = makin kecil nilai makin mungkin berubah. Kandidat {0} ha, menjadi terbangun {1} ha selama periode kalibrasi.",
     "AUC 0.5 = no separation; below 0.5 = smaller values are more likely to change. Candidates {0} ha, becoming built-up {1} ha during the calibration period."],
    ["% wilayah", "% of area"], ["% kandidat terkunci", "% of candidates locked"],
    ["Kandidat = Vegetasi Tertutup dan Kelas 4 yang dapat berubah menjadi terbangun. Arahkan kursor ke baris untuk sumber data.", "Candidates = Closed Vegetation and Class 4 that can become built-up. Hover over a row for the data source."],
    ["Ringkasan model belum tersedia.", "Model summary not available yet."],
    ["Jarak ke lahan terbangun", "Distance to built-up land"], ["Proporsi lahan terbangun di sekitar (jendela 510 m)", "Share of built-up land nearby (510 m window)"],
    ["Kelas asal Vegetasi Tertutup (dibanding Kelas 4)", "Source class Closed Vegetation (vs Class 4)"], ["Kemiringan lereng", "Slope"], ["Elevasi", "Elevation"],
    ["Jarak ke jalan lokal", "Distance to local roads"], ["Jarak ke jalan arteri dan kolektor", "Distance to arterial and collector roads"],
    ["Jarak ke pusat kabupaten/kota", "Distance to regency/city centre"], ["Jarak ke fasilitas umum", "Distance to public facilities"],
    ["{0} dari 100", "{0} of 100"], ["tidak berubah", "unchanged"],

    // ---- modal Tentang ----
    ["BhumiLens adalah perangkat klasifikasi tutupan lahan ke dalam empat kelas (Badan Air, Lahan Terbangun, Vegetasi Tertutup, serta Sawah dan Vegetasi/Lahan Terbuka) untuk wilayah mana pun di Indonesia, menggunakan citra yang diambil otomatis maupun citra milik pengguna.",
     "BhumiLens classifies land cover into four classes (Water Body, Built-up Land, Closed Vegetation, and Paddy and Open Vegetation/Land) for any area in Indonesia, using automatically fetched imagery or your own imagery."],
    ["Kelas tutupan lahan", "Land cover classes"], ["Alur metode", "Method workflow"],
    [": Sentinel-2 L1C (harmonized) dari Google Earth Engine dengan penyaringan awan Cloud Score+ dan komposit median musim kemarau serta musim hujan, atau citra unggahan pengguna dengan urutan band dan skala yang disesuaikan menurut jenis citra. Data elevasi dan lereng diambil dari Copernicus DEM.",
     ": Sentinel-2 L1C (harmonized) from Google Earth Engine with Cloud Score+ cloud filtering and dry- and wet-season median composites, or user-uploaded imagery with band order and scale set by image type. Elevation and slope come from the Copernicus DEM."],
    ["Sampel latih otomatis (konsensus)", "Automatic training samples (consensus)"],
    [": piksel dipilih apabila Dynamic World menunjukkan kelas yang sama dengan tingkat keyakinan tinggi sepanjang tahun, LBS menunjukkan sawah, dan indeks NDVI/MNDWI (apabila band tersedia) mendukung.",
     ": pixels are chosen where Dynamic World shows the same class with high confidence all year, LBS shows paddy, and NDVI/MNDWI (when bands exist) agree."],
    ["Metode gabungan", "Combined method"],
    [": apabila tersedia poligon digitasi manual, sebagian poligon turut melatih model, sedangkan sisanya disisihkan khusus untuk pengujian.",
     ": when manually digitised polygons exist, part of them also trains the model and the rest is set aside for testing only."],
    ["Klasifikasi", "Classification"],
    [": Random Forest dengan jumlah pohon yang ditentukan dari kurva galat OOB, menggunakan fitur reflektan, indeks spektral, tekstur, antarmusim, dan DEM, kemudian dihaluskan dengan filter mayoritas 3×3.",
     ": Random Forest with the number of trees set from the OOB error curve, using reflectance, spectral indices, texture, inter-season, and DEM features, then smoothed with a 3×3 majority filter."],
    ["Validasi", "Validation"],
    [": menggunakan poligon uji yang tidak pernah dipakai untuk melatih model, dengan ukuran Overall Accuracy, Kappa, Producer's Accuracy, User's Accuracy, dan selang kepercayaan 95% (bootstrap per poligon).",
     ": uses test polygons never used for training, measuring Overall Accuracy, Kappa, Producer's Accuracy, User's Accuracy, and 95% confidence intervals (bootstrap per polygon)."],
    [": dua peta klasifikasi. Lahan terbangun dianggap permanen; piksel terbangun pada peta awal yang berubah menjadi kelas lain dianggap salah klasifikasi peta awal. Hanya perubahan Vegetasi Tertutup dan Kelas 4 menjadi lahan terbangun yang dimodelkan.",
     ": two classification maps. Built-up land is permanent; built-up pixels in the first map that change to another class are treated as errors in the first map. Only Closed Vegetation and Class 4 becoming built-up is modelled."],
    ["Berapa luas", "How much"],
    [": laju rantai Markov per wilayah (porsi setiap kelas asal yang menjadi lahan terbangun dalam satu periode kalibrasi) dikalikan luas kelas asal pada awal setiap langkah.",
     ": Markov chain rate per area (share of each source class that became built-up in one calibration period) times the source class area at the start of each step."],
    ["Di mana", "Where"],
    [": regresi logistik biner (model utama) atau ANN (pembanding) dari faktor pendorong: jarak ke lahan terbangun, proporsi lahan terbangun di sekitar, kelas asal, lereng, elevasi, serta jarak ke jalan, pusat kabupaten/kota, dan fasilitas umum apabila RBI tersedia. Jatah luas diberikan kepada piksel berpeluang tertinggi yang tidak terkena penghambat.",
     ": binary logistic regression (main model) or ANN (comparison) from driving factors: distance to built-up land, share of built-up land nearby, source class, slope, elevation, and distance to roads, regency/city centres, and public facilities when RBI is available. The area quota goes to the highest-probability pixels that are not constrained."],
    ["Penghambat dan skenario", "Constraints and scenarios"],
    [": penghambat mutlak berupa badan air, lereng ≥ 40%, serta sempadan pantai, sempadan sungai, dan kawasan lindung RTRW apabila datanya tersedia. Skenario BAU hanya memakai penghambat mutlak; skenario LP2B dilindungi menambahkan LP2B (atau KP2B RTRW bila LP2B tidak diunggah) sebagai penghambat dengan jatah luas yang sama. LBS tidak menghambat; LBS dipakai untuk merekap luas sawah yang diproyeksikan menjadi lahan terbangun.",
     ": absolute constraints are water bodies, slopes ≥ 40%, and coastal buffers, river buffers, and RTRW protected areas when data exist. The BAU scenario uses absolute constraints only; the LP2B protected scenario adds LP2B (or RTRW KP2B when no LP2B is uploaded) as a constraint with the same area quota. LBS is not a constraint; it is used to summarise the paddy area projected to become built-up."],
    [": penghambat mutlak berupa badan air, lereng ≥ 40%, serta sempadan pantai, sempadan sungai, dan kawasan lindung RTRW apabila datanya tersedia. Skenario BAU hanya memakai penghambat mutlak; skenario KP2B dilindungi dan LBS dilindungi menambahkan KP2B atau LBS sebagai penghambat dengan jatah luas yang sama.",
     ": absolute constraints are water bodies, slopes ≥ 40%, and coastal buffers, river buffers, and RTRW protected areas when data exist. The BAU scenario uses absolute constraints only; the KP2B protected and LBS protected scenarios add KP2B or LBS as constraints with the same area quota."],
    [": simulasi periode kalibrasi pada blok spasial 2 km yang tidak dipakai untuk belajar, dengan ukuran Figure of Merit, Kappa simulasi, AUC, Producer's/User's Accuracy perubahan, dan korelasi jumlah perubahan per sel 1 km, dibandingkan dengan model tanpa perubahan dan lokasi acak.",
     ": simulation of the calibration period on 2 km spatial blocks not used for training, measured with Figure of Merit, simulation Kappa, AUC, change Producer's/User's Accuracy, and correlation of change per 1 km cell, compared with no-change and random-location models."],
    ["Catatan", "Notes"],
    ["Tanpa poligon uji, angka akurasi tidak ditampilkan. Hasil cross validation model hanya menunjukkan kesesuaian dengan acuan sampel dan bukan merupakan akurasi peta. Proyeksi mengasumsikan laju periode kalibrasi berlanjut; hasilnya adalah gambaran tren, bukan kepastian.",
     "Without test polygons, no accuracy figure is shown. Model cross-validation only shows agreement with the sample reference and is not map accuracy. Projections assume the calibration-period rate continues; they show a trend, not a certainty."],
    ["Prototipe untuk keperluan analisis SIG. Bukan produk resmi Kementerian ATR/BPN.", "Prototype for GIS analysis. Not an official product of the Ministry of ATR/BPN."],
    ["Kappa simulasi", "Simulation Kappa"],

    // ---- tambahan dari pemindaian layar mode English ----
    ["Bagian citra mana yang akan dianalisis?", "Which part of the imagery should be analysed?"],
    ["Tentukan wilayah kajian. Citra Sentinel-2 akan diambil sesuai wilayah ini.", "Define the study area. Sentinel-2 imagery will be fetched for this area."],
    ["Hanya di dalam batas wilayah (unggah berkas)", "Only inside a boundary (upload a file)"],
    ["Misalnya batas kabupaten atau desa. Batas akan dipotong sesuai cakupan citra dan luas direkapitulasi per wilayah.", "For example regency or village boundaries. They are clipped to the image coverage and areas are summarised per unit."],
    ["Berkas batas wilayah, misalnya batas kabupaten. Luas direkapitulasi per wilayah.", "A boundary file, for example regency boundaries. Areas are summarised per unit."],
    ["Hanya di dalam area yang digambar", "Only inside the drawn area"], ["Gambar poligon atau persegi di peta; area akan dipotong sesuai cakupan citra.", "Draw polygons or rectangles on the map; the area is clipped to the image coverage."],
    ["Gambar poligon atau persegi langsung di peta.", "Draw polygons or rectangles directly on the map."],
    ["Citra belum tersedia. Unggah citra terlebih dahulu pada langkah 1.", "No imagery yet. Upload imagery in step 1 first."],
    ["cakupan data citra", "image data coverage"], ["Sentinel-2 otomatis (Google Earth Engine)", "Sentinel-2, automatic (Google Earth Engine)"],
    ["Sentinel-2 otomatis (Google Earth Engine) · 10 m", "Sentinel-2, automatic (Google Earth Engine) · 10 m"], ["citra unggahan (pengaturan manual)", "uploaded imagery (manual settings)"],
    ["unggahan pengguna", "user upload"], ["belum diunggah", "not uploaded yet"], ["tidak digunakan", "not used"], ["tahun {0}", "year {0}"],
    ["Poligon digitasi", "Digitised polygons"], ["Metode", "Method"], ["Band", "Bands"], ["ada", "yes"], ["ya, apabila RBI memuat batas desa", "yes, if the RBI includes village boundaries"],
    ["tidak (RBI tidak diunggah)", "no (RBI not uploaded)"], ["Rekap per desa", "Per-village summary"], ["Tahun proyeksi", "Projection years"],
    ["Gabungan (konsensus dan poligon latih)", "Combined (consensus and training polygons)"], ["Konsensus (akurasi tidak tersedia)", "Consensus (no accuracy available)"], ["Konsensus", "Consensus"],
    ["blue–swir2 · musim kemarau dan hujan", "blue–swir2 · dry and wet seasons"], ["{0} wilayah · {1}", "{0} areas · {1}"],
    ["Jalankan ulang klasifikasi", "Run classification again"], ["Jalankan ulang proyeksi", "Run projection again"], ["Selesai · {0}%", "Done · {0}%"],
    ["Proyek baru", "New project"], ["Proyek baru · {0}", "New project · {0}"], ["✓ {0} (tersimpan di proyek)", "✓ {0} (saved in project)"],
    ["Lahan Baku Sawah nasional tahun 2024 (Kementerian ATR/BPN), skala 1:10.000, total 7.384.341 ha.", "National baseline paddy field map 2024 (Ministry of ATR/BPN), 1:10,000 scale, 7,384,341 ha in total."],
    ["Tandai nilai kawasan pada tabel di bawah.", "Mark the zone values in the table below."],
    ["{0} layer dikenali ({1})", "{0} layers recognised ({1})"], ["Jalan utama {0} ruas, jalan lokal {1} ruas", "Main roads {0} segments, local roads {1} segments"],
    ["faktor jarak jalan", "road distance factor"], ["faktor jarak pusat kabupaten/kota", "regency/city centre distance factor"], ["faktor jarak fasilitas umum", "public facility distance factor"],
    ["penghambat sempadan pantai", "coastal buffer constraint"], ["penghambat sempadan sungai", "river buffer constraint"],
    ["penghambat badan air dan sempadan sungai", "water body and river buffer constraint"], ["penghambat badan air", "water body constraint"], ["rekap per desa dan kecamatan", "per-village and per-district summary"],
    ["(skenario LBS_dilindungi)", "(LBS protected scenario)"], ["acuan rekap (bukan penghambat)", "summary reference (not a constraint)"], ["(skenario LP2B_dilindungi)", "(LP2B protected scenario)"], ["(mutlak)", "(absolute)"],
    ["Faktor", "Factors"], ["Luas (ha)", "Area (ha)"], ["Koreksi luas", "Area correction"], ["tanpa koreksi (laju dari peta apa adanya)", "no correction (rate from the map as is)"],
    ["Penghambat mutlak", "Absolute constraints"], ["Faktor pendorong", "Driving factors"],
    ["badan air", "water bodies"], ["lereng ≥ 40%", "slope ≥ 40%"], ["sempadan pantai dan sungai", "coastal and river buffers"], ["kawasan lindung RTRW", "RTRW protected areas"],
    ["jarak ke terbangun", "distance to built-up"], ["proporsi terbangun sekitar", "nearby built-up share"], ["kelas asal", "source class"], ["lereng", "slope"], ["elevasi", "elevation"],
    ["jarak ke jalan lokal dan utama", "distance to local and main roads"], ["pusat kabupaten/kota", "regency/city centres"], ["fasilitas umum", "public facilities"],
    ["Regresi logistik dan ANN (pembanding)", "Logistic regression and ANN (comparison)"],
    ["Badan air", "Water bodies"], ["Kawasan lindung dan RTH (RTRW)", "Protected areas and green open space (RTRW)"], ["Sempadan pantai {0} m", "Coastal buffer {0} m"],
    ["Sempadan sungai", "River buffer"], ["Lereng >= {0}%", "Slope >= {0}%"], ["KP2B (RTRW)", "KP2B (RTRW)"], ["LP2B", "LP2B"], ["SEMUA PENGHAMBAT MUTLAK", "ALL ABSOLUTE CONSTRAINTS"],
    ["Lahan terbangun {0} (peta)", "Built-up land {0} (map)"], ["Lahan terbangun {0}", "Built-up land {0}"],
    ["Laju = porsi kelas asal yang menjadi lahan terbangun selama periode kalibrasi; saat proyeksi dikali faktor koreksi luas {0}; dipakai sama untuk setiap langkah proyeksi.",
     "Rate = share of the source class that became built-up during the calibration period; multiplied by the area correction factor {0} when projecting; applied equally to every projection step."],
    ["Luas sama (dari Markov), lokasi dapat berbeda. LBS menjadi terbangun: Regresi logistik {0} ha, ANN (MLP) {1} ha; laporkan sebagai rentang ketidakpastian model.",
     "Same area (from Markov), locations may differ. LBS becoming built-up: logistic regression {0} ha, ANN (MLP) {1} ha; report as a model uncertainty range."],
    ["LBS menjadi terbangun: Regresi logistik {0} ha, ANN (MLP) {1} ha; laporkan sebagai rentang ketidakpastian model.",
     "LBS becoming built-up: logistic regression {0} ha, ANN (MLP) {1} ha; report as a model uncertainty range."],
    ["Bangunan baru = kenaikan building_presence ≥ 0,2 di luar lahan terbangun peta {0}", "New buildings = building_presence increase ≥ 0.2 outside the built-up land of the {0} map"],
    ["Didukung = piksel perubahan peta dengan kenaikan building_presence ≥ 0,05", "Supported = mapped change pixels with a building_presence increase ≥ 0.05"],
    ["Open Buildings hanya mendeteksi bangunan (jalan, perkerasan, dan lahan yang baru dibuka tidak); angka ini petunjuk, bukan pengganti titik cek berlabel",
     "Open Buildings detects buildings only (not roads, paving, or newly cleared land); this is a hint, not a substitute for labelled check points"],
    ["FoM = benar / (benar + terlewat + salah alarm); Kappa simulasi (van Vliet 2011): 0 = setara tanpa perubahan", "FoM = correct / (correct + missed + false alarm); simulation Kappa (van Vliet 2011): 0 = same as no change"],
    ["Jatah luas blok ujian = laju Markov blok latih x luas kelas asal di blok ujian (per wilayah)", "Test-block area quota = training-block Markov rate x source class area in the test blocks (per area)"],
    ["Peluang model tidak terkalibrasi (sampel latih tidak seimbang); yang dipakai hanya urutan (ranking) untuk alokasi", "Model probabilities are not calibrated (unbalanced training sample); only the ranking is used for allocation"],
    ["Periode kalibrasi {0}-{1} ({2} tahun); hanya Veg. Tertutup / Kelas 4 -> Terbangun yang dimodelkan; Terbangun permanen", "Calibration period {0}-{1} ({2} years); only Closed Veg. / Class 4 -> Built-up is modelled; built-up is permanent"],
    ["Uji: blok spasial 2 km, 50% blok untuk belajar; ukuran dihitung hanya di blok ujian (satu pengundian blok, acak tetap {0})", "Test: 2 km spatial blocks, 50% of blocks for training; metrics computed on test blocks only (one block draw, fixed seed {0})"],
    ["Selisih jatah luas Markov terhadap perubahan nyata di blok ujian: {0}%.", "Difference between the Markov area quota and actual change in the test blocks: {0}%."],
    ["Pembanding: lokasi acak", "Baseline: random location"], ["Pembanding: tanpa perubahan", "Baseline: no change"],
    ["Hanya jarak ke terbangun | Regresi logistik biner", "Distance to built-up only | Binary logistic regression"], ["Model lengkap | Regresi logistik biner", "Full model | Binary logistic regression"],
    ["Hanya jarak ke terbangun | ANN (MLP)", "Distance to built-up only | ANN (MLP)"], ["Model lengkap | ANN (MLP)", "Full model | ANN (MLP)"],
    ["Kawasan lindung RTRW tidak dipakai (RTRW tidak diunggah atau nilai kawasan lindung belum dipilih).", "RTRW protected areas not used (RTRW not uploaded or no protected values chosen)."],
    ["Garis pantai tidak ada di RBI wilayah ini; sempadan pantai tidak dipakai.", "No coastline in this area's RBI; coastal buffer not used."],
    ["Sempadan pantai dan sungai tidak dipakai karena RBI tidak diunggah.", "Coastal and river buffers not used because no RBI was uploaded."],
    ["Sungai tidak ada di RBI wilayah ini; sempadan sungai tidak dipakai.", "No rivers in this area's RBI; river buffer not used."],
    ["KP2B tidak tersedia (RTRW tidak diunggah atau nilai KP2B belum dipilih); skenario LP2B_dilindungi tidak dibuat.", "KP2B not available (RTRW not uploaded or no KP2B values chosen); the LP2B protected scenario is not created."],
    ["LP2B tidak tersedia (LP2B tidak diunggah dan KP2B RTRW tidak dipilih); skenario LP2B_dilindungi tidak dibuat.", "LP2B not available (no LP2B uploaded and no RTRW KP2B chosen); the LP2B protected scenario is not created."],
    ["Skenario LP2B_dilindungi memakai LP2B unggahan; nilai KP2B pada RTRW tidak dipakai.", "The LP2B protected scenario uses the uploaded LP2B; RTRW KP2B values are not used."],
    // unduhan: kalimat dirangkai -> dipecah per kalimat oleh mesin
    ["{0} berkas.", "{0} files."], ["Perkiraan waktu: pengemasan ±{0}, pengunduhan ±{1} (kecepatan jaringan ±{2}/detik).", "Estimated time: packing ±{0}, download ±{1} (network speed ±{2}/s)."],
    ["Memulai pengemasan…", "Starting to pack…"],
    ["Perkiraan waktu: pengemasan ±{0}, pengunduhan sedang diukur…", "Estimated time: packing ±{0}, measuring download speed…"],
    ["Mengemas {0} dari {1} ({2}%), sisa pengemasan ±{3}.", "Packing {0} of {1} ({2}%), packing time left ±{3}."], ["Mengemas {0} dari {1} ({2}%).", "Packing {0} of {1} ({2}%)."],
    ["Perkiraan unduhan selesai sekitar pukul {0}.", "Download expected to finish around {0}."], ["Berkas .zip siap ({0}).", "The .zip is ready ({0})."],
    ["Unduhan dimulai di browser, perkiraan selesai ±{0} lagi (sekitar pukul {1}).", "The download starts in your browser and should finish in ±{0} (around {1})."],
    ["Unduhan dimulai di browser.", "The download starts in your browser."],
    ["Progres dan sisa waktu juga terlihat di daftar unduhan browser (Ctrl+J).", "Progress and time left also appear in your browser's downloads list (Ctrl+J)."],
    ["Berkas tersedia selama 3 jam.", "The file is kept for 3 hours."],
    ["Setiap tahap memakai hasil tahap sebelumnya sebagai kondisi awal, dengan laju perubahan {0}–{1}.", "Each step starts from the previous step's result, using the {0}–{1} change rate."],
    ["Makin jauh tahunnya, makin besar ketidakpastiannya.", "The further ahead, the greater the uncertainty."],
    // ---- unduh laporan PDF/Excel (2026-11-18) ----
    ["Unduh laporan…", "Download report…"], ["Unduh laporan", "Download report"], ["Isi laporan", "Report contents"], ["Format", "Format"],
    ["Laporan disusun otomatis dari hasil proyek: tabel luas, matriks perubahan, peta, confusion matrix, Overall Accuracy, Kappa, Producer's dan User's Accuracy, hasil proyeksi, serta validasi model, lengkap dengan penjelasan cara membacanya. Bahasa laporan mengikuti bahasa tampilan.",
     "The report is generated automatically from the project results: area tables, change matrix, maps, confusion matrix, Overall Accuracy, Kappa, Producer's and User's Accuracy, projection results and model validation, each with an explanation of how to read it. The report language follows the display language."],
    ["Klasifikasi", "Classification"], ["Luas, perubahan, peta, dan akurasi.", "Area, change, maps and accuracy."],
    ["Skenario, alih fungsi, rekap wilayah, dan validasi model.", "Scenarios, conversion, regional summary and model validation."],
    ["Lengkap", "Complete"], ["Klasifikasi dan proyeksi dalam satu laporan.", "Classification and projection in one report."],
    ["Proyeksi belum dijalankan pada proyek ini, sehingga hanya laporan klasifikasi yang tersedia.", "The projection has not been run for this project, so only the classification report is available."],
    ["Siap dibaca dan dicetak; tabel panjang dipotong.", "Ready to read and print; long tables are truncated."],
    ["Satu sheet per tabel, angka dapat diolah lagi.", "One sheet per table; numbers can be processed further."],
    ["Menyusun laporan… biasanya 5–20 detik.", "Building the report… usually 5–20 seconds."],
    ["Laporan siap: {0} ({1}). Salinannya juga tersimpan di folder output/laporan proyek.", "Report ready: {0} ({1}). A copy is also saved in the project's output/laporan folder."],
    ["Belum ada hasil klasifikasi untuk dilaporkan.", "There are no classification results to report yet."],
  ];
  // label kelas bernomor/panah (legenda, tabel) -> entri persis, bukan pola umum
  const NAMA_KELAS = [["Badan Air", "Water Body"], ["Lahan Terbangun", "Built-up Land"], ["Vegetasi Tertutup", "Closed Vegetation"], ["Sawah & Vegetasi/Lahan Terbuka", "Paddy & Open Vegetation/Land"]];
  NAMA_KELAS.forEach(([id, en], i) => KAMUS.push([`${i + 1}. ${id}`, `${i + 1}. ${en}`], [`→ ${id}`, `→ ${en}`], [`${i + 1} ${id}`, `${i + 1} ${en}`]));

  // ---- mesin penerjemah ----
  const norm = s => s.replace(/\s+/g, " ").trim();
  const reEsc = s => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const EXACT = new Map(), POLA = [];
  for (const [id, en] of KAMUS) {
    if (/\{\d\}/.test(id)) {
      const urut = [];
      const re = "^" + norm(id).split(/(\{\d\})/).map(p => /^\{\d\}$/.test(p) ? (urut.push(+p[1]), "(.+?)") : reEsc(p)).join("") + "$";
      const panjang = id.replace(/\{\d\}/g, "").length;
      // pola dengan teks tetap pendek (mis. "Peta {0}") hanya boleh menangkap isi pendek, agar tidak
      // "menelan" kalimat panjang yang kebetulan berawalan sama
      POLA.push({re: new RegExp(re), en, urut, panjang, maksIsi: panjang < 14 ? 30 : Infinity});
    } else EXACT.set(norm(id), en);
  }
  POLA.sort((a, b) => b.panjang - a.panjang);          // pola paling spesifik dicoba lebih dulu
  // Isi tangkapan: diterjemahkan bila ada di kamus; daftar "a; b" / "a, b" per butir
  function isi(v, dalam) {
    const t = v.length <= 40 ? tr(v, dalam + 1) : EXACT.get(norm(v));
    if (t != null) return t;
    for (const sep of ["; ", ", "]) {
      if (v.includes(sep)) { const b = v.split(sep).map(x => EXACT.get(norm(x))); if (b.every(x => x != null)) return b.join(sep); }
    }
    return v;
  }
  function tr(s, dalam = 0) {
    const n = norm(s);
    if (!n || dalam > 3) return null;
    if (EXACT.has(n)) return EXACT.get(n);
    for (const p of POLA) {
      const m = n.match(p.re);
      // isi tangkapan tidak boleh memuat batas kalimat (pola awalan tidak boleh menelan kalimat berikutnya)
      if (m && m.slice(1).every(x => x.length <= p.maksIsi && !/[.!?]\s+[A-Z]/.test(x)))
        return p.en.replace(/\{(\d)\}/g, (_, i) => isi(m[p.urut.indexOf(+i) + 1] ?? "", dalam));
    }
    if (/\.$/.test(n) && !/\.\.$/.test(n)) {               // kamus tanpa titik akhir
      const t = tr(n.slice(0, -1), dalam + 1);
      if (t != null) return t.replace(/\.?$/, ".");
    }
    if (dalam === 0) {
      // kalimat yang dirangkai dalam satu teks: terjemahkan per kalimat, lalu per butir daftar
      const kal = n.split(/(?<=[.!?])\s+(?=[A-Z0-9±"(])/);
      if (kal.length > 1) {
        const t = kal.map(k => tr(k, 1));
        if (t.some(x => x != null)) return t.map((x, i) => x ?? kal[i]).join(" ");
      }
      for (const sep of ["; ", ", "]) {
        if (n.includes(sep)) { const b = n.split(sep).map(x => EXACT.get(norm(x))); if (b.every(x => x != null)) return b.join(sep); }
      }
    }
    return null;
  }
  window.tr = s => (LANG === "en" ? tr(s) ?? s : s);

  const LEWATI = new Set(["SCRIPT", "STYLE", "PRE", "TEXTAREA", "CODE"]);
  function terjemahNode(node) {
    if (node.nodeType === 3) {
      const v = node.nodeValue, p = node.parentNode;
      if (!v.trim() || !p || LEWATI.has(p.nodeName)) return;
      const t = tr(v);
      if (t != null && t !== norm(v)) node.nodeValue = (/^\s/.test(v) ? " " : "") + t + (/\s$/.test(v) ? " " : "");
      return;
    }
    if (node.nodeType !== 1 || LEWATI.has(node.nodeName)) return;
    for (const a of ["title", "placeholder"]) {
      const v = node.getAttribute(a);
      if (v) { const t = tr(v); if (t != null && t !== v) node.setAttribute(a, t); }
    }
    for (const c of node.childNodes) terjemahNode(c);
  }

  // Pemilih bahasa di ujung kanan kepala halaman, terpisah dari tautan lain: [bendera ID | bendera EN].
  // Bendera berupa SVG (emoji bendera tidak tampil di Windows).
  const BENDERA = {
    id: '<svg viewBox="0 0 3 2" preserveAspectRatio="none" aria-hidden="true"><rect width="3" height="1" fill="#ce1126"/><rect y="1" width="3" height="1" fill="#fff"/></svg>',
    en: '<svg viewBox="0 0 60 30" preserveAspectRatio="xMidYMid slice" aria-hidden="true"><clipPath id="bdrT"><path d="M30,15h30v15zv15h-30zh-30v-15zv-15h30z"/></clipPath>' +
      '<rect width="60" height="30" fill="#012169"/><path d="M0,0 60,30M60,0 0,30" stroke="#fff" stroke-width="6"/>' +
      '<path d="M0,0 60,30M60,0 0,30" clip-path="url(#bdrT)" stroke="#c8102e" stroke-width="4"/>' +
      '<path d="M30,0v30M0,15h60" stroke="#fff" stroke-width="10"/><path d="M30,0v30M0,15h60" stroke="#c8102e" stroke-width="6"/></svg>',
  };
  function tombolBahasa() {
    const h = document.querySelector("header");
    if (!h || document.getElementById("bBahasa")) return;
    const g = document.createElement("div");
    g.className = "bahasa"; g.id = "bBahasa"; g.setAttribute("role", "group");
    g.setAttribute("aria-label", LANG === "en" ? "Display language" : "Bahasa tampilan");
    g.innerHTML = [["id", "ID", "Bahasa Indonesia"], ["en", "EN", "English"]].map(([k, kode, nama]) =>
      `<button type="button" data-lang="${k}" class="${k === LANG ? "on" : ""}" aria-pressed="${k === LANG}" title="${nama}">${BENDERA[k]}<span>${kode}</span></button>`).join("");
    g.onclick = e => {
      const k = e.target.closest("button")?.dataset.lang;
      if (!k || k === LANG) return;
      try { localStorage.setItem("bhumi_bahasa", k); } catch (err) { /* abaikan */ }
      location.reload();
    };
    h.appendChild(g);
  }

  function mulai() {
    tombolBahasa();
    if (LANG !== "en") return;
    terjemahNode(document.body);
    new MutationObserver(ms => {
      for (const m of ms) {
        if (m.type === "characterData") terjemahNode(m.target);
        else if (m.type === "attributes") terjemahNode(m.target);
        else m.addedNodes.forEach(terjemahNode);
      }
    }).observe(document.body, {childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ["title", "placeholder"]});
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", mulai); else mulai();
})();
