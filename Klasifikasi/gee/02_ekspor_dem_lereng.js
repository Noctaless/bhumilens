/*
=====================================================================================
02_EKSPOR_DEM_LERENG.JS — DEM & LERENG (Google Earth Engine)
=====================================================================================
Cara pakai : salin seluruh isi file ini ke code.earthengine.google.com -> Run
             -> tab "Tasks" -> klik RUN pada tugas ekspor.
Hasil      : Google Drive, folder FOLDER_DRIVE:
               dem_lereng.tif   (2 band: elevasi, lereng)  -> data/citra/
             Satu file untuk semua tahun (DEM tidak berubah antartahun).

Band dem_lereng.tif (Int16, nodata -32768):
  1 elevasi        meter (Copernicus GLO-30)
  2 lereng_x10     lereng dalam DERAJAT x 10 (mis. 85 = 8,5 derajat)

Kontrak grid SAMA dengan 01_ekspor_citra_s2.js: AoI, EPSG:32750, crsTransform
[10,0,500000,0,-10,10000000] -> semua file bertumpuk piksel demi piksel.
(Dulu bagian dari 02_ekspor_fitur_fenologi.js; fenologi dibuang 2026-10-07 karena
kelas sawah digabung -> skema 4 kelas.)
=====================================================================================
*/

// =============================================================================
// BAGIAN 1: Pengaturan
// =============================================================================
var FOLDER_DRIVE = 'BPN_klasifikasi_rf_4kelas';

var AOI = ee.Geometry.Polygon(
  [[[114.9053, -8.8592], [115.3810, -8.8592], [115.3810, -8.2303], [114.9053, -8.2303], [114.9053, -8.8592]]],
  null, false);
var CRS = 'EPSG:32750';
var CRS_TRANSFORM = [10, 0, 500000, 0, -10, 10000000];

// =============================================================================
// BAGIAN 2: DEM & lereng (Copernicus GLO-30, ±30 m -> bilinear ke grid 10 m)
// =============================================================================
var demCol = ee.ImageCollection('COPERNICUS/DEM/GLO30').filterBounds(AOI).select('DEM');
var proyDem = demCol.first().projection();
var dem = demCol.mosaic().setDefaultProjection(proyDem).rename('elevasi');
var lereng = ee.Terrain.slope(dem).rename('lereng_x10');      // derajat, dihitung di resolusi asli
var demLereng = ee.Image.cat([dem.round(), lereng.multiply(10).round()])
  .resample('bilinear').toInt16().unmask(-32768).clip(AOI);

// =============================================================================
// BAGIAN 3: Tampilan & ekspor
// =============================================================================
Map.centerObject(AOI, 10);
Map.addLayer(demLereng.select('lereng_x10'), {min: 0, max: 400, palette: ['ffffcc', 'fd8d3c', '800026']}, 'Lereng (x10 derajat)');
Export.image.toDrive({
  image: demLereng, description: 'dem_lereng', fileNamePrefix: 'dem_lereng',
  folder: FOLDER_DRIVE, region: AOI, crs: CRS, crsTransform: CRS_TRANSFORM,
  maxPixels: 1e10, fileFormat: 'GeoTIFF', formatOptions: {cloudOptimized: true, noData: -32768}
});
