// Menyusun web/panduan/daftar.json dari hasil rekaman + judul/ringkasan
import fs from "node:fs"; import path from "node:path";
import { SCR } from "./lib.mjs";
const OUT = path.resolve(import.meta.dirname, "../../web/panduan");
const HASIL = path.join(SCR, "rekam", "hasil");
const J = {
  "01_mengenal": ["Mengenal tampilan dan membaca hasil", "Getting to know the screen and reading results",
    "Membuka proyek contoh, berganti lapisan peta, mengklik peta, dan membaca tab hasil.", "Open the example project, switch map layers, click the map, and read the results tabs."],
  "02_proyek_gee": ["Membuat proyek dengan Sentinel-2 otomatis", "Creating a project with automatic Sentinel-2",
    "Memilih tahun, menggambar wilayah kajian di peta, lalu menjalankan klasifikasi.", "Pick years, draw the study area on the map, then run the classification."],
  "03_unggah_batas": ["Batas wilayah: unggah berkas atau batas BIG", "Area boundary: upload a file or use BIG boundaries",
    "Memakai berkas batas (GeoPackage, GeoJSON, KML, shapefile .zip), atau memilih provinsi, kabupaten/kota, kecamatan, dan desa dari batas administrasi BIG.",
    "Use a boundary file (GeoPackage, GeoJSON, KML, zipped shapefile), or pick a province, regency/city, district, and village from BIG administrative boundaries."],
  "04_unggah_citra": ["Mengunggah citra sendiri", "Uploading your own imagery",
    "Mengunggah GeoTIFF per tahun, memeriksa urutan band, lalu memilih cakupan: seluruh citra, batas, atau area yang digambar.", "Upload a GeoTIFF per year, check the band order, then choose the extent: whole image, boundary, or a drawn area."],
  "05_poligon_digitasi": ["Menambahkan poligon digitasi", "Adding digitised polygons",
    "Mengunduh templat poligon latih/uji (Shapefile atau GeoPackage), mengunggah poligon per tahun, dan mencocokkan nilai kolom dengan kelas 1–4.",
    "Download the training/test polygon template (Shapefile or GeoPackage), upload polygons per year, and match column values to classes 1–4."],
  "06_proyeksi": ["Menjalankan dan membaca proyeksi", "Running and reading the projection",
    "Pengaturan proyeksi lahan terbangun, skenario, validasi model, serta faktor dan penghambat.", "Built-up projection settings, scenarios, model validation, and factors and constraints."],
  "07_unduh": ["Mengunduh berkas hasil", "Downloading result files",
    "Memilih kelompok atau berkas tertentu, melihat perkiraan waktu, lalu mengunduh .zip.", "Choose groups or individual files, check the time estimate, and download the .zip."],
  "08_proyek_tersimpan": ["Proyek tersimpan, metode, dan bahasa", "Saved projects, method, and language",
    "Membuka kembali proyek, membaca Tentang metode, dan mengganti bahasa tampilan.", "Reopen a project, read About the method, and switch the display language."],
  "09_uji_akurasi": ["Uji akurasi dan verifikasi lapangan", "Accuracy assessment and field validation",
    "Membuat titik uji acak untuk dilabeli dari citra, membuat titik verifikasi lapangan, lalu menghitung akurasi berbobot luas.",
    "Create random test points to label from imagery, create field validation points, then compute area-weighted accuracy."],
};
fs.mkdirSync(OUT, {recursive: true});
// video versi lama satu bahasa (<id>.mp4, tanpa kode bahasa) dibuang; .vtt lama tertimpa nama yang sama
for (const f of fs.readdirSync(OUT)) if (f.endsWith(".mp4") && !/\.(id|en)\.mp4$/.test(f)) fs.rmSync(path.join(OUT, f));
const daftar = [];
for (const [id, [ji, je, ri, re]] of Object.entries(J)) {
  const durasi = {}, bab = {};
  for (const lg of ["id", "en"]) {               // video per bahasa: UI dan keterangan sama bahasanya
    const m = JSON.parse(fs.readFileSync(path.join(HASIL, `${id}.${lg}.json`), "utf8"));
    for (const ext of [".mp4", ".vtt"]) fs.copyFileSync(path.join(HASIL, `${id}.${lg}${ext}`), path.join(OUT, `${id}.${lg}${ext}`));
    durasi[lg] = m.durasi; bab[lg] = m.bab;
  }
  daftar.push({id, judul: {id: ji, en: je}, ringkas: {id: ri, en: re}, durasi, bab});
}
fs.writeFileSync(path.join(OUT, "daftar.json"), JSON.stringify({dibuat: new Date().toISOString().slice(0, 10), video: daftar}, null, 1));
console.log(daftar.map(d => `${d.id} id ${d.durasi.id}s, en ${d.durasi.en}s`).join("\n"));
