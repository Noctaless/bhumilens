/*
=====================================================================================
01_EKSPOR_CITRA_S2.JS — EKSPOR KOMPOSIT SENTINEL-2 PER TAHUN & MUSIM (Google Earth Engine)
=====================================================================================
Cara pakai : salin seluruh isi file ini ke code.earthengine.google.com -> Run
             -> tab "Tasks" (kanan atas) -> klik RUN pada tiap tugas ekspor.
Hasil      : Google Drive, folder FOLDER_DRIVE, untuk setiap tahun & musim:
               citra_<tahun>_kemarau.tif, citra_<tahun>_hujan.tif   (masuk ke data/citra/)
               qc_obs_<tahun>_<musim>.tif                          (cek kualitas, opsional)

Kenapa dua musim? Sawah hijau mirip vegetasi tertutup di satu komposit. Dengan
komposit hujan, pipeline Python menghitung fitur antarmusim (rentang NDVI, MNDWI
maksimum) = jejak siklus tanam & genangan, membantu memisahkan kelas 4 (sawah &
vegetasi/lahan terbuka) dari kelas 3 (vegetasi tertutup).
Di src/config.py, aktifkan baris "hujan" pada CITRA untuk SEMUA tahun.

Kontrak dengan pipeline (src/config.py):
  - 6 band berurutan: blue, green, red, nir, swir1, swir2  (S2: B2, B3, B4, B8, B11, B12)
  - nilai = reflektan x 10000 (uint16)  -> SKALA = 0.0001, OFFSET = 0
  - 0 di semua band = tidak ada data     -> NODATA_CITRA = 0
  - UTM 50S (EPSG:32750), 10 m, grid & batas SAMA PERSIS untuk semua tahun

Kenapa S2 L1C (bukan L2A)? L2A untuk Indonesia baru ada ±akhir 2018. Supaya 2016,
2021, dan 2026 sebanding, SEMUA tahun memakai L1C (reflektan puncak atmosfer).
Koleksi "HARMONIZED" sudah menyamakan nilai sebelum & sesudah perubahan
baseline ESA 2022, jadi aman dipakai juga untuk 2026 nanti.
=====================================================================================
*/

// =============================================================================
// BAGIAN 1: Pengaturan (ubah di sini saja)
// =============================================================================
// Tahun yang diekspor: interval 5 tahun (keputusan rapat 2026-10-07); 2026 menyusul.
var TAHUN = [2026];   // 2016 & 2021 sudah diekspor (data/citra/2016-2021/)

// Jendela musim Bali. Jendela yang SAMA dipakai untuk semua tahun.
// Format tanggal: [geser tahun, '-BB-HH']. Contoh untuk tahun 2021:
//   kemarau = 1 Mei 2021 s.d. 31 Okt 2021
//   hujan   = 1 Nov 2020 s.d. 30 Apr 2021  (musim hujan yang berakhir di tahun itu)
// Tanggal akhir tidak ikut (filterDate). "isi" = jendela 12 bulan pengisi lubang.
var DAFTAR_MUSIM = ['kemarau', 'hujan'];
var MUSIM = {
  kemarau: {awal: [0, '-05-01'], akhir: [0, '-11-01'], isiAwal: [0, '-01-01'], isiAkhir: [1, '-01-01']},
  hujan:   {awal: [-1, '-11-01'], akhir: [0, '-05-01'], isiAwal: [-1, '-11-01'], isiAkhir: [0, '-11-01']}
};
// Catatan: hujan 2016 = Nov 2015-Apr 2016, saat itu baru S2A dengan akuisisi di
// Indonesia masih jarang -> periksa qc_obs (band "sumber") sebelum dipakai.

// Pengisi lubang: piksel yang tidak punya satu pun pengamatan bersih di jendela
// musim diisi dari median 12 bulan di sekitarnya (jendela "isi" di atas). Piksel
// yang diisi ditandai sumber = 2 di qc_obs; untuk musim hujan, piksel ini kehilangan
// sinyal musiman (nilainya mendekati rata-rata setahun).
var ISI_LUBANG = true;

var CS_AMBANG = 0.60;                // Cloud Score+ cs_cdf >= 0,60 dianggap bersih (0,5-0,65 lazim)
var FOLDER_DRIVE = 'BPN_klasifikasi_rf_4kelas';

// AoI = kotak batas 4 kab/kota Sarbagita dari RBI (ADMINISTRASIKABKOTA_AR: Badung,
// Kota Denpasar, Gianyar, Tabanan) = 114,9153-115,3710 BT; 8,8492-8,2403 LS
// (sama dengan batas Sarbagita_2020.tif), DIPERLEBAR 0,01 derajat (±1,1 km) tiap
// sisi supaya tepi wilayah tidak terpotong grid UTM dan filter tetangga (tekstur,
// mayoritas 3x3) tidak kehabisan piksel di tepi. Pemotongan ke batas administrasi
// dilakukan di QGIS memakai batas RBI (lebih resmi daripada batas GAUL di GEE).
// Koordinat di bawah SUDAH diperlebar 0,01 derajat (bujur 114,9053-115,3810; lintang -8,8592 s.d. -8,2303).
var AOI = ee.Geometry.Polygon(
  [[[114.9053, -8.8592], [115.3810, -8.8592], [115.3810, -8.2303], [114.9053, -8.2303], [114.9053, -8.8592]]],
  null, false);

// Grid tetap: UTM 50S, 10 m, titik asal kelipatan 10 m. Sama dengan grid asli
// Sentinel-2 -> band 10 m tidak di-resample sama sekali, dan semua tahun pasti bertumpuk.
var CRS = 'EPSG:32750';
var CRS_TRANSFORM = [10, 0, 500000, 0, -10, 10000000];

var BAND_S2 = ['B2', 'B3', 'B4', 'B8', 'B11', 'B12'];
var NAMA    = ['blue', 'green', 'red', 'nir', 'swir1', 'swir2'];

// =============================================================================
// BAGIAN 2: Koleksi citra + masker awan Cloud Score+
// =============================================================================
var S2 = ee.ImageCollection('COPERNICUS/S2_HARMONIZED');
var CSPLUS = ee.ImageCollection('GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED');

// Ambil citra di AoI & rentang tanggal, buang awan/bayangan per piksel.
function koleksiBersih(awal, akhir) {
  return S2.filterBounds(AOI)
    .filterDate(awal, akhir)
    .filter(ee.Filter.lt('CLOUDY_PIXEL_PERCENTAGE', 90))
    .linkCollection(CSPLUS, ['cs_cdf'])
    .map(function (img) {
      var bersih = img.select('cs_cdf').gte(CS_AMBANG);
      // B11/B12 aslinya 20 m -> bilinear saat dibawa ke grid 10 m
      return img.select(BAND_S2, NAMA).resample('bilinear').updateMask(bersih);
    });
}

// =============================================================================
// BAGIAN 3: Komposit median per tahun & musim
// =============================================================================
// Median per piksel dari semua pengamatan bersih -> sisa awan tipis, bayangan,
// dan genangan sesaat tertekan. Mengembalikan citra 6 band + band QC.
function tgl(th, t) { return (th + t[0]) + t[1]; }     // [geser tahun, '-BB-HH'] -> 'YYYY-BB-HH'

function kompositMusim(th, m) {
  var w = MUSIM[m];
  var utama = koleksiBersih(tgl(th, w.awal), tgl(th, w.akhir));
  var med = utama.median();
  var nObs = utama.select('blue').count().unmask(0);

  // sumber: 1 = jendela musim, 2 = pengisi 12 bulan, 0 = tetap kosong
  var sumber = nObs.gt(0).multiply(1);
  if (ISI_LUBANG) {
    var setahun = koleksiBersih(tgl(th, w.isiAwal), tgl(th, w.isiAkhir)).median();
    sumber = sumber.where(nObs.eq(0).and(setahun.select('blue').mask()), 2);
    med = med.unmask(setahun);
  }

  var citra = med.clamp(1, 65535).round().toUint16()   // 0 dicadangkan untuk "kosong"
    .unmask(0).clip(AOI);
  var qc = nObs.min(255).rename('n_obs').addBands(sumber.rename('sumber'))
    .toUint8().clip(AOI);
  return {citra: citra, qc: qc, nScene: utama.size()};
}

// =============================================================================
// BAGIAN 4: Tampilkan, cetak ringkasan QC, dan buat tugas ekspor
// =============================================================================
Map.centerObject(AOI, 10);
// Untuk melihat kota dari dekat: Map.setCenter(115.215, -8.67, 13);   // Denpasar-Kuta
// Tampilan saja (tidak memengaruhi ekspor). Rentang per band disesuaikan supaya
// terbangun tidak "tenggelam": vegetasi = hijau terang, terbangun = ungu/merah muda
// keabu-abuan, tanah terbuka = jingga/coklat, air = biru tua/hitam.
var visNatural = {bands: ['red', 'green', 'blue'], min: [700, 600, 800], max: [2000, 1800, 1800], gamma: 1.2};
var visSemu = {bands: ['swir1', 'nir', 'red'], min: [800, 1000, 500], max: [3200, 4200, 2000]};

TAHUN.forEach(function (th) {
 DAFTAR_MUSIM.forEach(function (m) {
  var k = kompositMusim(th, m);
  var nama = th + '_' + m;
  var tampilAwal = (m === DAFTAR_MUSIM[0]);           // hanya musim pertama yang langsung tampil

  var tampil = k.citra.updateMask(k.citra.select('blue').gt(0));
  Map.addLayer(tampil, visSemu, 'Warna semu 11-8-4 ' + nama, false);
  Map.addLayer(tampil, visNatural, 'Natural ' + nama, tampilAwal);
  // Cek cepat terbangun: NDBI = (SWIR1 - NIR)/(SWIR1 + NIR). Terbangun/tanah terbuka
  // cenderung > 0 (merah), vegetasi < 0 (hijau), air sangat negatif.
  Map.addLayer(tampil.normalizedDifference(['swir1', 'nir']),
               {min: -0.4, max: 0.2, palette: ['006400', 'ffffbf', 'd7191c']}, 'NDBI ' + nama, false);
  // Cek cepat genangan sawah: MNDWI = (green - SWIR1)/(green + SWIR1). Di musim hujan
  // petak sawah yang tergenang tampak biru (> 0), di kemarau umumnya tidak.
  Map.addLayer(tampil.normalizedDifference(['green', 'swir1']),
               {min: -0.5, max: 0.3, palette: ['8c510a', 'f6e8c3', '2166ac']}, 'MNDWI ' + nama, false);
  Map.addLayer(k.qc.select('n_obs'), {min: 0, max: 15, palette: ['red', 'yellow', 'green']},
               'Jumlah pengamatan bersih ' + nama, false);

  // Ringkasan cepat pada skala 100 m (hanya untuk dicetak, tidak memengaruhi ekspor)
  var luasSumber = k.qc.select('sumber').reduceRegion({
    reducer: ee.Reducer.frequencyHistogram(), geometry: AOI, scale: 100, maxPixels: 1e9});
  var nObsStat = k.qc.select('n_obs').reduceRegion({
    reducer: ee.Reducer.percentile([5, 50, 95]), geometry: AOI, scale: 100, maxPixels: 1e9});
  print('=== ' + nama + ' (' + tgl(th, MUSIM[m].awal) + ' s.d. sebelum ' + tgl(th, MUSIM[m].akhir) + ') ===');
  print('Jumlah scene di jendela musim:', k.nScene);
  print('Sumber piksel (1=jendela musim, 2=pengisi 12 bulan, 0=kosong), jumlah piksel 100 m:', luasSumber);
  print('Pengamatan bersih per piksel (persentil 5/50/95):', nObsStat);

  Export.image.toDrive({
    image: k.citra, description: 'citra_' + nama, fileNamePrefix: 'citra_' + nama,
    folder: FOLDER_DRIVE, region: AOI, crs: CRS, crsTransform: CRS_TRANSFORM,
    maxPixels: 1e10, fileFormat: 'GeoTIFF',
    formatOptions: {cloudOptimized: true, noData: 0}
  });
  Export.image.toDrive({
    image: k.qc, description: 'qc_obs_' + nama, fileNamePrefix: 'qc_obs_' + nama,
    folder: FOLDER_DRIVE, region: AOI, crs: CRS, crsTransform: CRS_TRANSFORM,
    maxPixels: 1e10, fileFormat: 'GeoTIFF'
  });
 });
});
