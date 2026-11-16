/*
=====================================================================================
03_EKSPOR_DYNAMIC_WORLD.JS — RANGKUMAN DYNAMIC WORLD PER TAHUN (Google Earth Engine)
=====================================================================================
Cara pakai : salin seluruh isi file ini ke code.earthengine.google.com -> Run
             -> tab "Tasks" -> klik RUN pada tiap tugas ekspor.
Hasil      : Google Drive, folder FOLDER_DRIVE:
               dw_2016.tif, dw_2021.tif   -> taruh di data/referensi/dynamic_world/

Apa itu Dynamic World (DW)? Peta tutupan lahan 10 m buatan Google & WRI, dibuat
otomatis (deep learning) dari SETIAP citra Sentinel-2 L1C sejak Juni 2015. Tiap
citra punya peluang 9 kelas + label. Di sini semua citra dalam satu tahun
dirangkum per piksel.

Gunanya di project ini: salah satu "juri" untuk memilih SAMPEL LATIH otomatis
(opsi "konsensus"): piksel diambil hanya bila DW, PL KLHK, dll. sepakat dan stabil.
DW BUKAN data uji (DW juga hasil model, bisa salah, mis. kebun campur sering
dianggap "trees").

Jendela per tahun = 1 Nov tahun sebelumnya s.d. 31 Okt tahun itu (= gabungan
jendela musim hujan + kemarau di 01_ekspor_citra_s2.js).

Pemetaan 9 kelas DW -> 4 kelas kita:
   0 water -> 1 Badan Air         6 built -> 2 Lahan Terbangun     1 trees -> 3 Vegetasi Tertutup
   2 grass, 3 flooded_vegetation, 4 crops, 5 shrub_and_scrub, 7 bare -> 4 Sawah & Veg./Lahan Terbuka
   8 snow_and_ice -> 0 (tidak dipakai)

Band dw_<tahun>.tif (uint8, nodata 255, grid SAMA dengan citra: EPSG:32750 10 m):
   1-9   p_water ... p_snow_and_ice   rata-rata peluang setahun x100 (0-100)
   10    label9_modus      label DW (0-8) yang paling sering muncul setahun
   11    kelas4_peluang    kelas 1-4 dari peluang rata-rata yang dijumlahkan per kelompok
   12    kelas4_p          peluang rata-rata kelas 4-kelompok pemenang x100
   13    kelas4_modus      kelas 1-4 yang paling sering muncul (label per citra dipetakan dulu)
   14    kelas4_konsisten  % pengamatan yang labelnya = kelas4_modus (stabilitas setahun)
   15    n_obs             jumlah citra DW yang mengamati piksel itu (maks 254)
=====================================================================================
*/

// =============================================================================
// BAGIAN 1: Pengaturan (sama dengan 01_ekspor_citra_s2.js)
// =============================================================================
var TAHUN = [2026];   // 2016 & 2021 sudah diekspor (data/citra/2016-2021/)
var FOLDER_DRIVE = 'BPN_klasifikasi_rf_4kelas';
var AOI = ee.Geometry.Polygon(
  [[[114.9053, -8.8592], [115.3810, -8.8592], [115.3810, -8.2303], [114.9053, -8.2303], [114.9053, -8.8592]]],
  null, false);
var CRS = 'EPSG:32750';
var CRS_TRANSFORM = [10, 0, 500000, 0, -10, 10000000];

var KELAS_DW = ['water', 'trees', 'grass', 'flooded_vegetation', 'crops',
                'shrub_and_scrub', 'built', 'bare', 'snow_and_ice'];
var DW_KE_4 = [1, 3, 4, 4, 4, 4, 2, 4, 0];        // urutan sesuai KELAS_DW (label 0..8)

// =============================================================================
// BAGIAN 2: Rangkuman setahun per piksel
// =============================================================================
var DW = ee.ImageCollection('GOOGLE/DYNAMICWORLD/V1');

function rangkum(th) {
  var col = DW.filterBounds(AOI).filterDate((th - 1) + '-11-01', th + '-11-01');
  var prob = col.select(KELAS_DW).mean();                         // peluang rata-rata 0..1
  var label9 = col.select('label').reduce(ee.Reducer.mode()).rename('label9_modus');
  var nObs = col.select('label').count().rename('n_obs');

  // 4 kelompok dari peluang rata-rata (air, terbangun, vegetasi tertutup, kelas 4)
  var p4 = ee.Image.cat([
    prob.select('water'),
    prob.select('built'),
    prob.select('trees'),
    prob.select(['grass', 'flooded_vegetation', 'crops', 'shrub_and_scrub', 'bare']).reduce(ee.Reducer.sum())
  ]).rename(['k1', 'k2', 'k3', 'k4']);
  var p4arr = p4.toArray();
  var kelas4Peluang = p4arr.arrayArgmax().arrayGet([0]).add(1).rename('kelas4_peluang');
  var kelas4P = p4arr.arrayReduce(ee.Reducer.max(), [0]).arrayGet([0]).rename('kelas4_p');

  // Label tiap citra dipetakan ke 4 kelas -> modus & konsistensi setahun
  var lab4 = col.select('label').map(function (img) {
    return img.remap([0, 1, 2, 3, 4, 5, 6, 7, 8], DW_KE_4).selfMask().rename('k');
  });
  var kelas4Modus = lab4.reduce(ee.Reducer.mode()).rename('kelas4_modus');
  var kons = lab4.map(function (img) { return img.eq(kelas4Modus); }).mean()
    .multiply(100).rename('kelas4_konsisten');

  var hasil = ee.Image.cat([
    prob.multiply(100).round().rename(KELAS_DW.map(function (k) { return 'p_' + k; })),
    label9, kelas4Peluang, kelas4P.multiply(100).round(), kelas4Modus, kons.round(), nObs.min(254)
  ]).toUint8().unmask(255).clip(AOI);
  return {img: hasil, nCitra: col.size()};
}

// =============================================================================
// BAGIAN 3: Tampilan, ringkasan, ekspor
// =============================================================================
Map.centerObject(AOI, 10);
var pal4 = ['1e6ee6', 'dc2828', '146428', 'e6c85a'];             // warna sama dengan config.WARNA

TAHUN.forEach(function (th) {
  var r = rangkum(th);
  var tampil = r.img.updateMask(r.img.select('n_obs').neq(255));
  Map.addLayer(tampil.select('kelas4_peluang'), {min: 1, max: 4, palette: pal4}, 'DW 4 kelas (peluang) ' + th, th === TAHUN[TAHUN.length - 1]);
  Map.addLayer(tampil.select('kelas4_modus'), {min: 1, max: 4, palette: pal4}, 'DW 4 kelas (modus) ' + th, false);
  Map.addLayer(tampil.select('kelas4_konsisten'), {min: 40, max: 100, palette: ['red', 'yellow', 'green']}, 'DW konsistensi % ' + th, false);
  Map.addLayer(tampil.select('n_obs'), {min: 0, max: 60, palette: ['red', 'yellow', 'green']}, 'DW jumlah pengamatan ' + th, false);

  print('=== Dynamic World ' + th + ' (' + (th - 1) + '-11-01 s.d. ' + th + '-10-31) ===');
  print('Jumlah citra DW:', r.nCitra);
  print('Pengamatan per piksel (persentil 5/50/95, skala 100 m):', r.img.select('n_obs').reduceRegion({
    reducer: ee.Reducer.percentile([5, 50, 95]), geometry: AOI, scale: 100, maxPixels: 1e9}));
  print('Komposisi kelas4_peluang (jumlah piksel 100 m):', r.img.select('kelas4_peluang').reduceRegion({
    reducer: ee.Reducer.frequencyHistogram(), geometry: AOI, scale: 100, maxPixels: 1e9}));

  Export.image.toDrive({
    image: r.img, description: 'dw_' + th, fileNamePrefix: 'dw_' + th,
    folder: FOLDER_DRIVE, region: AOI, crs: CRS, crsTransform: CRS_TRANSFORM,
    maxPixels: 1e10, fileFormat: 'GeoTIFF', formatOptions: {cloudOptimized: true, noData: 255}
  });
});
