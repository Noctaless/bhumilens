// =============================================================================
// BhumiLens — klien (tanpa framework). Alur: 1 Wilayah -> 2 Sumber citra -> 3 Data pendukung
// -> 4 Jalankan -> 5 Baca hasil (panel bawah peta). Proyek tersimpan dibuka lewat #p=<id>.
// =============================================================================
const KELAS = {1: "Badan Air", 2: "Lahan Terbangun", 3: "Vegetasi Tertutup", 4: "Sawah & Vegetasi/Lahan Terbuka"};
const WARNA = {1: "#3987e5", 2: "#e66767", 3: "#1f9a1f", 4: "#e6a300"};
const KODE = [1, 2, 3, 4];
const DEFINISI = {1: "Sungai, danau, waduk, serta tambak dan empang.",
  2: "Bangunan, jalan, dan permukaan yang diperkeras.",
  3: "Hutan, mangrove, dan perkebunan monokultur bertajuk rapat (tidak termasuk pekarangan).",
  4: "Sawah pada semua fase, tegalan atau ladang, semak, rumput, tanah terbuka, pasir, serta pekarangan dan kebun campur di sekitar permukiman."};
const BAND = ["blue", "green", "red", "nir", "swir1", "swir2", "lain"];
const $ = id => document.getElementById(id);
const fmt = (v, d = 0) => v == null ? "–" : Number(v).toLocaleString(window.LOKAL || "id-ID", {maximumFractionDigits: d, minimumFractionDigits: d});
const ha = v => `${fmt(v)} ha`;
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
// Selang kepercayaan "84.8-91.7" -> "84,8–91,7%" (format Indonesia)
const ci = v => esc(String(v ?? "–").replace(/\./g, window.BAHASA === "en" ? "." : ",").replace("-", "–")) + (v ? "%" : "");
const sw = k => `<i class="sw" style="background:${WARNA[k]}"></i>`;
const S = {aoiMode: 1, aoi: null, big: null, lbs: null, pol: {}, baris: [], templat: {}, proyek: null, poll: null, cakup: {status: "kosong"}};

async function api(url, opt) {
  const r = await fetch(url, opt);
  const j = r.status === 204 ? null : await r.json().catch(() => null);
  if (!r.ok) throw new Error(j?.galat || r.statusText);
  return j;
}

// Unggah satu file (PUT, isi mentah) dengan progres -> {token, nama, jenis, info}
function unggahFile(file, onPct, jenis) {
  return new Promise((ok, gagal) => {
    const x = new XMLHttpRequest();
    x.open("PUT", "/api/berkas?nama=" + encodeURIComponent(file.name) + (jenis ? "&jenis=" + jenis : ""));
    x.upload.onprogress = e => e.lengthComputable && onPct?.(Math.round(100 * e.loaded / e.total));
    x.onload = () => { let j = {}; try { j = JSON.parse(x.responseText); } catch (e) {}
      x.status === 200 ? ok(j) : gagal(new Error(j.galat || x.statusText)); };
    x.onerror = () => gagal(new Error("Unggahan gagal."));
    x.send(file);
  });
}

// Tooltip bersama: elemen ber-data-tip
const tip = $("tooltip");
document.addEventListener("mousemove", e => {
  const t = e.target.closest?.("[data-tip]");
  if (!t) { tip.hidden = true; return; }
  tip.innerHTML = t.dataset.tip; tip.hidden = false;
  tip.style.left = Math.min(e.clientX + 14, innerWidth - tip.offsetWidth - 8) + "px";
  tip.style.top = (e.clientY + 14) + "px";
});

// -----------------------------------------------------------------------------
// Peta
// -----------------------------------------------------------------------------
const map = L.map("map", {zoomControl: true, worldCopyJump: true}).setView([-2.5, 118], 5);
const DASAR = {
  esri: L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}", {maxZoom: 19, attribution: "Esri World Imagery"}),
  osm: L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {maxZoom: 19, attribution: "&copy; OpenStreetMap"}),
};
DASAR.esri.addTo(map);
const drawn = new L.FeatureGroup().addTo(map);
const ctlDraw = new L.Control.Draw({draw: {polygon: {shapeOptions: {color: "#2ec4a6"}}, rectangle: {shapeOptions: {color: "#2ec4a6"}},
  polyline: false, circle: false, marker: false, circlemarker: false}, edit: {featureGroup: drawn}});
let lyAoi = null, lyHasil = null, lyJejak = null;
map.on(L.Draw.Event.CREATED, e => { drawn.addLayer(e.layer); infoGambar(); cekCakupan(); });
map.on(L.Draw.Event.DELETED, () => { infoGambar(); cekCakupan(); });
function tampilAoi(gj, fit = true) {
  if (lyAoi) map.removeLayer(lyAoi);
  lyAoi = L.geoJSON(gj, {style: {color: "#ffffff", weight: 2, fill: false, opacity: .9},
    onEachFeature: (f, l) => f.properties?.wilayah && l.bindTooltip(esc(f.properties.wilayah), {sticky: true})}).addTo(map);
  if (fit) map.fitBounds(lyAoi.getBounds());
}
document.querySelectorAll("[data-dasar]").forEach(b => b.onclick = () => {
  Object.values(DASAR).forEach(x => map.removeLayer(x));
  DASAR[b.dataset.dasar].addTo(map).bringToBack();
  document.querySelectorAll("[data-dasar]").forEach(x => x.classList.toggle("on", x === b));
});

// -----------------------------------------------------------------------------
// Kartu & langkah
// -----------------------------------------------------------------------------
function buka(id) {
  document.querySelectorAll("aside .card:not(#cProyek)").forEach(c => c.classList.toggle("closed", c.id !== id));
  langkah(+id.slice(1));
}
function langkah(n) {
  if (n) S.langkah = n;
  n = S.langkah || 1;
  if (!S.proyek) S.maksBaru = Math.max(S.maksBaru || 1, n);
  document.querySelectorAll("#steps [data-s]").forEach(s => {
    const k = +s.dataset.s;
    s.classList.toggle("on", k === n); s.classList.toggle("ok", k < n);
    s.classList.toggle("bisa", langkahTersedia(k));
  });
}
// Langkah yang sudah tercapai bisa diklik dari bar atas
function langkahTersedia(k) {
  const d = S.proyek;
  if (!d) return k <= Math.min(S.maksBaru || 1, 4);
  if (k <= 4) return true;                                    // 1-3 = ringkasan proyek, 4 = proses
  if (k === 5) return !!d.ada_hasil;
  if (k === 6) return !$("c6").hidden;
  if (k === 7) return !$("c7").hidden;
  return false;
}
document.querySelectorAll("#steps [data-s]").forEach(s => s.onclick = () => {
  const k = +s.dataset.s;
  if (!langkahTersedia(k)) return;
  if (k <= 3 && S.proyek) {                                   // proyek terbuka: kartu 1-3 diringkas di kartu proyek
    $("cProyek").scrollIntoView({behavior: "smooth", block: "start"}); langkah(k); return;
  }
  if (k === 5) {
    $("dock").classList.add("show"); $("dock").classList.remove("lipat"); $("bLipat").textContent = "▾";
    bukaTab("pK"); langkah(5); return;
  }
  buka("c" + k);
  $("c" + k).scrollIntoView({behavior: "smooth", block: "start"});
  if (k === 6 && !$("tabProy").hidden) bukaTab("pR");
  if (k === 7 && !$("tabVal").hidden) bukaTab("pV");
});
document.querySelectorAll("[data-tg]").forEach(h => h.onclick = () => buka(h.dataset.tg));
// "Lanjut" hanya pindah bila langkah saat ini lengkap; bila tidak, pesan galat tampil di kartu itu.
function cekLangkah1() {
  if (sumber() === "gee") {
    if (manualTahun()) {
      if (!document.querySelectorAll("#chTahun input:checked").length) return "Pilih sekurang-kurangnya satu tahun.";
      return null;
    }
    return hitungRencana().galat || null;
  }
  const br = S.baris.filter(Boolean);
  if (!br.length || br.some(b => !b.utama)) return "Unggah citra utama untuk setiap tahun.";
  if (br.some(b => b.tahun < 2016)) return "Tahun citra paling awal adalah 2016, karena Dynamic World sebagai acuan sampel latih tersedia sejak tahun tersebut.";
  if (new Set(br.map(b => b.tahun)).size !== br.length) return "Setiap tahun hanya boleh dimasukkan satu kali.";
  const dua = br.map(b => !!b.kedua);
  if (dua.some(x => x !== dua[0])) return "Citra musim kedua harus tersedia untuk semua tahun, atau tidak digunakan sama sekali.";
  const band = [...$("urutBand").querySelectorAll("select")].map(x => x.value).filter(b => b !== "lain");
  if (!band.length) return "Tetapkan sekurang-kurangnya satu band (red, green, blue, nir, dan seterusnya).";
  if (new Set(band).size !== band.length) return "Terdapat band yang ditetapkan lebih dari satu kali.";
  return null;
}
function cekLangkah2() {
  if (sumber() === "gee") {
    if (S.aoiMode === 1 && !S.aoi) return "Unggah berkas batas wilayah atau pilih opsi menggambar di peta.";
    if (S.aoiMode === 2 && !drawn.getLayers().length) return "Gambar sekurang-kurangnya satu wilayah di peta.";
    if (S.aoiMode === 4 && !S.big) return "Pilih wilayah administrasi, lalu klik Ambil batas.";
    return null;
  }
  if (S.cakup.status === "proses") return "Mohon tunggu, cakupan citra sedang dihitung.";
  if (S.cakup.status !== "ok") return S.cakup.pesan || "Cakupan citra belum tersedia.";
  return null;
}
document.querySelectorAll("[data-buka]").forEach(b => b.onclick = () => {
  const ke = b.dataset.buka;
  const [g, el] = ke === "c2" ? [cekLangkah1(), "e2"] : ke === "c3" ? [cekLangkah2(), "e1"] : [null, null];
  if (g) { $(el).textContent = "✕ " + g; return; }
  if (el) $(el).textContent = "";
  buka(ke); if (ke === "c4") rangkum();
});
$("bTentang").onclick = () => $("about").classList.add("show");
$("bTutup").onclick = () => $("about").classList.remove("show");
// Klik di latar gelap menutup jendela. Jangan "return false" (dulu lewat &&): nilai false dari onclick
// membatalkan aksi bawaan semua klik di dalamnya (details tidak terbuka, kotak centang batal).
$("about").onclick = e => { if (e.target.id === "about") $("about").classList.remove("show"); };

// ---- Unduh berkas pilihan: daftar per kelompok -> zip disusun di server (progres) -> unduhan browser ----
const ukuran = b => b < 1024 ** 2 ? `${fmt(b / 1024, 0)} KB` : b < 1024 ** 3 ? `${fmt(b / 1024 ** 2, 1)} MB` : `${fmt(b / 1024 ** 3, 2)} GB`;
const durasi = d => d == null ? "–" : d < 60 ? `${Math.max(1, Math.round(d))} detik` : d < 3600 ? `${Math.round(d / 60)} menit`
  : `${fmt(d / 3600, 1)} jam`;
const pukul = d => new Date(Date.now() + d * 1000).toLocaleTimeString(window.LOKAL || "id-ID", {hour: "2-digit", minute: "2-digit"});
const LAJU_SUSUN = 80 * 1024 ** 2;               // perkiraan awal kecepatan pengemasan di server (byte/detik)
const U = {grup: [], laju: null, job: null, poll: null};

async function ukurKecepatan() {                  // unduh 4 MB data acak -> kecepatan jaringan ke server
  try {
    const t0 = performance.now(), r = await fetch("/api/kecepatan?n=" + 4 * 1024 ** 2, {cache: "no-store"});
    const n = (await r.arrayBuffer()).byteLength, dt = (performance.now() - t0) / 1000;
    U.laju = n / Math.max(dt, 0.01);
  } catch (e) { U.laju = null; }
  hitungUnduh();
}

function pilihanUnduh() {
  return [...document.querySelectorAll("#udIsi input[data-path]:checked")].map(i => ({path: i.dataset.path, ukuran: +i.dataset.uk}));
}

function hitungUnduh() {
  document.querySelectorAll("#udIsi details").forEach(d => {          // status centang kelompok
    const semua = [...d.querySelectorAll("input[data-path]")], on = semua.filter(i => i.checked);
    const g = d.querySelector("input[data-grup]");
    g.checked = on.length === semua.length; g.indeterminate = on.length > 0 && on.length < semua.length;
  });
  if ($("udMulai").hidden) return;                 // jendela bahan digitasi: tanpa daftar pilihan berkas
  const p = pilihanUnduh(), total = p.reduce((s, b) => s + b.ukuran, 0);
  $("udMulai").disabled = !p.length || !!U.job;
  if (!p.length) { $("udTotal").innerHTML = "Belum ada berkas yang dipilih."; return; }
  const susun = total / LAJU_SUSUN, kirim = U.laju ? total / U.laju : null;
  $("udTotal").innerHTML = `<b>${p.length} berkas, ${ukuran(total)}</b>` +
    `<small>Perkiraan waktu: pengemasan ±${durasi(susun)}` +
    (kirim != null ? `, pengunduhan ±${durasi(kirim)} (kecepatan jaringan ±${ukuran(U.laju)}/detik). ` +
      `Perkiraan selesai sekitar pukul ${pukul(susun + kirim)}.` : ", pengunduhan sedang diukur…") + `</small>`;
}

async function bukaUnduh() {
  if (!S.proyek) return;
  $("unduh").classList.add("show");
  if (U.job) return;                              // pengemasan sebelumnya masih berjalan: tampilkan progresnya
  $("udProg").hidden = true; $("udTotal").innerHTML = ""; $("udMulai").hidden = false;
  $("udIsi").innerHTML = `<div class="hint">Memuat daftar berkas…</div>`;
  try {
    U.grup = (await api(`/api/proyek/${S.proyek.id}/berkas`)).grup;
  } catch (e) { $("udIsi").innerHTML = `<div class="err">✕ ${esc(e.message)}</div>`; return; }
  $("udIsi").innerHTML = U.grup.map(g => {
    const tot = g.berkas.reduce((s, b) => s + b.ukuran, 0);
    return `<details class="ud-grup"><summary><input type="checkbox" data-grup="${g.kunci}">
      <span class="j"><b>${esc(g.judul)}</b><small>${esc(g.keterangan)} ${g.berkas.length} berkas.</small></span>
      <span class="uk">${ukuran(tot)}</span></summary><div class="ud-berkas">` +
      g.berkas.map(b => `<label><input type="checkbox" data-path="${esc(b.path)}" data-uk="${b.ukuran}"${g.bawaan ? " checked" : ""}>
        <span>${esc(b.path)}</span><span class="uk">${ukuran(b.ukuran)}</span></label>`).join("") + `</div></details>`;
  }).join("") || `<div class="hint">Belum ada berkas yang dapat diunduh.</div>`;
  hitungUnduh();
  ukurKecepatan();
}

$("udIsi").addEventListener("click", e => {       // klik kotak centang kelompok tidak membuka/menutup daftar
  if (e.target.matches("summary input")) e.stopPropagation();
});
$("udIsi").addEventListener("change", e => {
  const g = e.target.dataset.grup;
  if (g) e.target.closest("details").querySelectorAll("input[data-path]").forEach(i => i.checked = e.target.checked);
  hitungUnduh();
});

async function mulaiUnduh() {
  const p = pilihanUnduh();
  if (!p.length) return;
  const grupDipilih = U.grup.filter(g => g.berkas.some(b => p.some(x => x.path === b.path))).map(g => g.kunci);
  $("udMulai").disabled = true; $("udProg").hidden = false; $("udBar").style.width = "0";
  $("udTeks").textContent = "Memulai pengemasan…";
  try {
    const r = await api(`/api/proyek/${S.proyek.id}/zip`, {method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({berkas: p.map(x => x.path), nama: grupDipilih.length === 1 ? grupDipilih[0] : "pilihan"})});
    U.job = r.job; pantauUnduh();
  } catch (e) { $("udTeks").innerHTML = `<span class="err">✕ ${esc(e.message)}</span>`; $("udMulai").disabled = false; }
}

async function pantauUnduh() {
  clearTimeout(U.poll);
  let s;
  try { s = await api(`/api/zip/${U.job}`); }
  catch (e) { $("udTeks").innerHTML = `<span class="err">✕ ${esc(e.message)}</span>`; U.job = null; hitungUnduh(); return; }
  const pct = 100 * s.byte_selesai / Math.max(s.byte_total, 1);
  $("udBar").style.width = pct.toFixed(1) + "%";
  if (s.status === "menyusun") {
    const kirim = U.laju ? s.byte_total / U.laju : null, sisa = s.perkiraan_sisa_detik;
    $("udTeks").textContent = `Mengemas ${ukuran(s.byte_selesai)} dari ${ukuran(s.byte_total)} (${fmt(pct, 0)}%)` +
      (sisa != null ? `, sisa pengemasan ±${durasi(sisa)}` : "") +
      (kirim != null && sisa != null ? `. Perkiraan unduhan selesai sekitar pukul ${pukul(sisa + kirim)}.` : ".") +
      (s.sekarang ? ` Sedang mengemas ${s.sekarang}.` : "");
    U.poll = setTimeout(pantauUnduh, 800); return;
  }
  const job = U.job; U.job = null;
  if (s.status === "gagal") { $("udTeks").innerHTML = `<span class="err">✕ Pengemasan gagal: ${esc(s.galat)}</span>`; hitungUnduh(); return; }
  const kirim = U.laju ? s.ukuran_zip / U.laju : null;
  $("udTeks").textContent = `Berkas .zip siap (${ukuran(s.ukuran_zip)}). Unduhan dimulai di browser` +
    (kirim != null ? `, perkiraan selesai ±${durasi(kirim)} lagi (sekitar pukul ${pukul(kirim)})` : "") +
    `. Progres dan sisa waktu juga terlihat di daftar unduhan browser (Ctrl+J). Berkas tersedia selama 3 jam.`;
  const a = document.createElement("a");
  a.href = `/unduh/zip/${job}`; a.download = s.nama_unduh; document.body.appendChild(a); a.click(); a.remove();
  hitungUnduh();
}

$("dl").onclick = bukaUnduh;

// ---- Unduh laporan (PDF / Excel) ----
function bukaLapor() {
  if (!S.proyek) return;
  const adaProy = !$("tabProy").hidden;
  for (const id of ["lapProy", "lapLengkap"]) {
    $(id).classList.toggle("mati", !adaProy); $(id).querySelector("input").disabled = !adaProy;
  }
  if (!adaProy) document.querySelector("input[name=lapBag][value=klasifikasi]").checked = true;
  $("lapCatat").hidden = adaProy; $("lapStatus").textContent = ""; $("lapMulai").disabled = false;
  $("lapor").classList.add("show");
}
async function mulaiLapor() {
  const bag = document.querySelector("input[name=lapBag]:checked").value, fmt = document.querySelector("input[name=lapFmt]:checked").value;
  $("lapMulai").disabled = true;
  $("lapStatus").textContent = "Menyusun laporan… biasanya 5–20 detik.";
  try {
    const r = await fetch(`/api/proyek/${S.proyek.id}/laporan?bagian=${bag}&format=${fmt}&bahasa=${window.BAHASA || "id"}`);
    if (!r.ok) { const j = await r.json().catch(() => null); throw new Error(j?.galat || r.statusText); }
    const blob = await r.blob();
    const nama = (r.headers.get("Content-Disposition") || "").match(/filename="([^"]+)"/)?.[1] || `laporan.${fmt}`;
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob); a.download = nama; document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 60000);
    $("lapStatus").textContent = `Laporan siap: ${nama} (${ukuran(blob.size)}). Salinannya juga tersimpan di folder output/laporan proyek.`;
  } catch (e) { $("lapStatus").innerHTML = `<span class="err">✕ ${esc(e.message)}</span>`; }
  $("lapMulai").disabled = false;
}
$("dlLap").onclick = bukaLapor;
$("lapMulai").onclick = mulaiLapor;
$("lapTutup").onclick = () => $("lapor").classList.remove("show");
$("lapor").onclick = e => { if (e.target.id === "lapor") $("lapor").classList.remove("show"); };
$("udMulai").onclick = mulaiUnduh;
$("udTutup").onclick = () => $("unduh").classList.remove("show");
$("unduh").onclick = e => { if (e.target.id === "unduh") $("unduh").classList.remove("show"); };

// ---- 2. Wilayah ----
// Sumber GEE: wilayah wajib (unggah/gambar) -> citra diambil mengikuti wilayah.
// Citra unggahan: wilayah = irisan data semua citra; batas unggah/gambar hanya memotong & merekap.
function setAoiMode(n) {
  S.aoiMode = n;
  [1, 2, 3, 4].forEach(i => { $("aoi" + i).hidden = i !== n; $("tA" + i).querySelector("input").checked = i === n; });
  if (n === 2) map.addControl(ctlDraw); else map.removeControl(ctlDraw);
  $("iAoi").textContent = ""; $("e1").textContent = "";
  if (lyAoi) { map.removeLayer(lyAoi); lyAoi = null; }
  if (n === 2) map.addLayer(drawn); else map.removeLayer(drawn);   // gambar hanya tampil di tab-nya
  if (n === 1 && S.aoi) infoAoi(S.aoi.info);
  if (n === 2) infoGambar();
  if (n === 4) { bigMulai(); if (S.big) infoBig(); }
  // Hanya SATU cara yang dipakai: tab aktif. Batas/gambar di tab lain disimpan tapi tidak dipakai.
  const lain = [n !== 1 && S.aoi && "Batas yang telah diunggah", n !== 2 && drawn.getLayers().length && "wilayah yang telah digambar", n !== 4 && S.big && "batas BIG yang telah diambil"].filter(Boolean);
  if (lain.length) $("e1").textContent = `ℹ ${lain.join(" dan ")} tidak digunakan pada pilihan ini. Data tersebut tetap tersimpan dan dapat digunakan kembali dengan memilih opsi semula.`;
  cekCakupan();
}
function tokenCitra() {
  return S.baris.filter(Boolean).flatMap(b => [b.utama, b.kedua]).filter(Boolean).map(x => x.token);
}
let nCek = 0;
async function cekCakupan() {
  if (lyJejak) { map.removeLayer(lyJejak); lyJejak = null; }
  $("iCakup").textContent = "";
  S.cakup = {status: "kosong"};
  if (sumber() !== "unggah") return;
  const citra = tokenCitra();
  if (!citra.length) {
    S.cakup = {status: "kosong", pesan: "Citra belum tersedia. Unggah citra terlebih dahulu pada langkah 1."};
    $("iCakup").className = "info warn"; $("iCakup").textContent = S.cakup.pesan; return;
  }
  S.cakup = {status: "proses"};
  const d = {citra};
  if (S.aoiMode === 1 && S.aoi) d.aoi = S.aoi.token;
  if (S.aoiMode === 4 && S.big) d.aoi = S.big.token;
  if (S.aoiMode === 2 && drawn.getLayers().length) d.aoi_geojson = drawn.toGeoJSON();
  const ke = ++nCek;
  $("iCakup").className = "info"; $("iCakup").textContent = "Menghitung cakupan citra…";
  try {
    const c = await api("/api/cakupan", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(d)});
    if (ke !== nCek) return;                               // sudah ada permintaan yang lebih baru
    lyJejak = L.layerGroup([
      ...c.jejak.map(j => L.geoJSON(j, {style: {color: "#f5b642", weight: 1.5, dashArray: "5 4", fill: false}})),
      L.geoJSON(c.bersama, {style: {color: "#2ec4a6", weight: 2, fillColor: "#2ec4a6", fillOpacity: S.aoiMode === 3 ? .18 : .06}}),
    ]).addTo(map);
    if (S.aoiMode === 3 || !lyAoi) map.fitBounds(L.geoJSON(c.bersama).getBounds());
    lyAoi?.bringToFront?.();
    if (!c.luas_bersama_ha) {
      S.cakup = {status: "gagal", pesan: "Citra antartahun tidak beririsan sehingga tidak ada area yang memiliki data pada semua tahun."};
      $("iCakup").className = "err"; $("iCakup").textContent = "✕ " + S.cakup.pesan; return;
    }
    S.cakup = {status: "ok", luas: c.luas_bersama_ha};
    let t = `Cakupan data seluruh citra (hijau): ${ha(c.luas_bersama_ha)}. Garis kuning menunjukkan jejak masing-masing citra.`;
    if (c.aoi_tertutup_pct != null) {
      const kurang = c.wilayah.filter(w => w.tertutup_pct < 99.5);
      t += ` Batas wilayah yang tercakup citra: ${fmt(c.aoi_tertutup_pct, 1)}%` + (kurang.length ? `; wilayah yang dipotong: ${kurang.map(w => `${w.wilayah} ${fmt(w.tertutup_pct, 0)}%`).join(", ")}.` : ".");
      if (c.aoi_tertutup_pct < 0.01) { $("iCakup").className = "err"; t = "✕ Batas wilayah sama sekali tidak tercakup oleh citra.";
        S.cakup = {status: "gagal", pesan: "Batas wilayah sama sekali tidak tercakup oleh citra."}; }
      else if (kurang.length) $("iCakup").className = "info warn";
    }
    $("iCakup").textContent = t;
  } catch (err) { if (ke === nCek) { S.cakup = {status: "gagal", pesan: err.message};
    $("iCakup").className = "err"; $("iCakup").textContent = err.message; } }
}
document.querySelectorAll("input[data-aoi]").forEach(b => b.onchange = () => setAoiMode(+b.dataset.aoi));
function infoAoi(i) {
  $("iAoi").textContent = `✓ ${i.n} wilayah · ${ha(i.luas_ha)} · UTM EPSG:${i.epsg}`;
  tampilAoi(i.geojson);
}
function infoGambar() {
  const n = drawn.getLayers().length;
  $("iAoi").textContent = n ? `✓ ${n} wilayah telah digambar` : "";
}
$("fAoi").onchange = async e => {
  const f = e.target.files[0]; if (!f) return;
  $("e1").textContent = ""; $("iAoi").textContent = "Mengunggah…";
  try { S.aoi = await unggahFile(f, p => $("iAoi").textContent = `Mengunggah… ${p}%`); infoAoi(S.aoi.info); cekCakupan();
    if (!$("nama").value) $("nama").value = f.name.replace(/\.[^.]+$/, ""); }
  catch (err) { S.aoi = null; $("iAoi").textContent = ""; $("e1").textContent = err.message; }
};

// ---- 2b. Batas administrasi BIG (khusus Indonesia) ----
// Provinsi -> kabupaten/kota (wajib) -> kecamatan -> desa (opsional). Batas diambil di server
// (engine/batas_big.py), disimpan seperti berkas unggahan, lalu dipakai sebagai AoI biasa.
const BIG = {prov: "", kab: new Set(), kec: new Set(), desa: new Set(), dKec: [], dDesa: [], siap: false, ke: 0};
const bigApi = (tingkat, induk) => api(`/api/big/daftar?tingkat=${tingkat}&induk=${encodeURIComponent(JSON.stringify(induk || {}))}`);
function bigCentang(el, items, kunci, label, terpilih, ubah) {
  el.innerHTML = (items.length > 10 ? `<input class="bigCari" placeholder="Cari…">` : "") +
    `<div class="bigIsi">${items.map(it => `<label class="bigOpsi"><input type="checkbox" value="${esc(kunci(it))}"${terpilih.has(kunci(it)) ? " checked" : ""}>${esc(label(it))}</label>`).join("")}</div>` +
    `<div class="bigAksi"><a class="lk" data-semua>Pilih semua</a> · <a class="lk" data-kosong>Kosongkan</a> · <span>${items.length} pilihan</span></div>`;
  const cari = el.querySelector(".bigCari");
  if (cari) cari.oninput = () => { const q = cari.value.toLowerCase();
    el.querySelectorAll("label.bigOpsi").forEach(l => l.hidden = !l.textContent.toLowerCase().includes(q)); };
  el.querySelectorAll("input[type=checkbox]").forEach(c => c.onchange = () => { c.checked ? terpilih.add(c.value) : terpilih.delete(c.value); ubah(); });
  el.querySelector("[data-semua]").onclick = () => { el.querySelectorAll("label.bigOpsi:not([hidden]) input").forEach(c => { c.checked = true; terpilih.add(c.value); }); ubah(); };
  el.querySelector("[data-kosong]").onclick = () => { el.querySelectorAll("input[type=checkbox]").forEach(c => c.checked = false); terpilih.clear(); ubah(); };
}
function bigBatal() {                                   // pilihan berubah: batas lama tidak berlaku lagi
  if (!S.big) return;
  S.big = null;
  if (S.aoiMode === 4) { if (lyAoi) { map.removeLayer(lyAoi); lyAoi = null; } $("iAoi").textContent = ""; cekCakupan(); }
}
function bigGalat(e) { $("e1").textContent = e.message; }
async function bigMulai() {
  if (BIG.siap) return;
  BIG.siap = true; $("bigUlang").hidden = true; $("e1").textContent = "";
  const t0 = Date.now(), tulis = () => $("bigProv").innerHTML = `<option value="">Memuat daftar provinsi… (${Math.round((Date.now() - t0) / 1000)} dtk)</option>`;
  tulis(); const jam = setInterval(tulis, 1000);
  try {
    const d = await bigApi("provinsi");
    $("bigProv").innerHTML = `<option value="">— pilih provinsi —</option>` + d.map(r => `<option>${esc(r.nama)}</option>`).join("");
  } catch (e) { BIG.siap = false; $("bigProv").innerHTML = `<option value="">Daftar provinsi gagal dimuat</option>`; $("bigUlang").hidden = false; bigGalat(e); }
  finally { clearInterval(jam); }
}
$("bigUlang").onclick = bigMulai;
$("bigProv").onchange = async () => {
  BIG.prov = $("bigProv").value; BIG.kab.clear(); BIG.kec.clear(); BIG.desa.clear(); bigBatal(); $("e1").textContent = "";
  ["bigKabW", "bigKecW", "bigDesaW", "bigSatW"].forEach(i => $(i).hidden = true);
  if (!BIG.prov) return;
  const ke = ++BIG.ke;
  $("bigKabW").hidden = false; $("bigKab").textContent = "Memuat…";
  try { const d = await bigApi("kabkota", {provinsi: BIG.prov}); if (ke !== BIG.ke) return;
    bigCentang($("bigKab"), d, r => r.nama, r => r.nama, BIG.kab, bigUbahKab); }
  catch (e) { $("bigKab").textContent = ""; bigGalat(e); }
};
async function bigUbahKab() {
  BIG.kec.clear(); BIG.desa.clear(); bigBatal(); $("e1").textContent = "";
  $("bigKecW").hidden = $("bigDesaW").hidden = true; $("bigSatW").hidden = !BIG.kab.size;
  if (!BIG.kab.size) return;
  const ke = ++BIG.ke;
  $("bigKecW").hidden = false; $("bigKec").textContent = "Memuat…";
  try { const d = await bigApi("kecamatan", {provinsi: BIG.prov, kabkota: [...BIG.kab]}); if (ke !== BIG.ke) return;
    BIG.dKec = d.filter(r => BIG.kab.has(r.kabkota));
    const banyak = BIG.kab.size > 1;
    bigCentang($("bigKec"), BIG.dKec, r => `${r.kabkota}|${r.nama}`, r => r.nama + (banyak ? ` (${r.kabkota})` : ""), BIG.kec, bigUbahKec); }
  catch (e) { $("bigKec").textContent = ""; bigGalat(e); }
}
async function bigUbahKec() {
  BIG.desa.clear(); bigBatal(); $("e1").textContent = "";
  $("bigDesaW").hidden = !BIG.kec.size;
  if (!BIG.kec.size) return;
  const ke = ++BIG.ke;
  $("bigDesa").textContent = "Memuat…";
  const kec = BIG.dKec.filter(r => BIG.kec.has(`${r.kabkota}|${r.nama}`));
  try { const d = await bigApi("desa", {provinsi: BIG.prov, kabkota: [...new Set(kec.map(r => r.kabkota))], kecamatan: [...new Set(kec.map(r => r.nama))]});
    if (ke !== BIG.ke) return;
    BIG.dDesa = d.filter(r => BIG.kec.has(`${r.kabkota}|${r.kecamatan}`));
    bigCentang($("bigDesa"), BIG.dDesa, r => `${r.kabkota}|${r.kecamatan}|${r.nama}`, r => `${r.nama} (${r.kecamatan})`, BIG.desa, bigBatal); }
  catch (e) { $("bigDesa").textContent = ""; bigGalat(e); }
}
$("bigSatuan").onchange = bigBatal;
function infoBig() {
  infoAoi(S.big.info);
  const st = Object.entries(S.big.status_desa || {}).map(([k, v]) => `${v} ${k}`).join(", ");
  $("iAoi").textContent += ` · ${S.big.n_desa} desa/kelurahan` + (st ? ` (status batas: ${st})` : "");
}
$("bBig").onclick = async () => {
  const pecah = s => s.split("|");
  const body = {provinsi: BIG.prov, kabkota: [...BIG.kab], satuan: $("bigSatuan").value,
    kecamatan: [...BIG.kec].map(k => { const [kabkota, nama] = pecah(k); return {kabkota, nama}; }),
    desa: [...BIG.desa].map(k => { const [kabkota, kecamatan, nama] = pecah(k); return {kabkota, kecamatan, nama}; })};
  if (!body.provinsi || !body.kabkota.length) { $("e1").textContent = "Pilih provinsi dan sekurang-kurangnya satu kabupaten/kota."; return; }
  $("e1").textContent = ""; $("iAoi").textContent = "Mengambil batas dari layanan BIG… (pengambilan pertama dapat memakan waktu beberapa menit)";
  $("bBig").disabled = true;
  try {
    S.big = await api("/api/big/batas", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
    if (S.aoiMode === 4) { infoBig(); cekCakupan(); }
    if (!$("nama").value) $("nama").value = (body.kabkota.length <= 3 ? body.kabkota.join(", ") : body.provinsi);
  } catch (e) { S.big = null; $("iAoi").textContent = ""; bigGalat(e); }
  finally { $("bBig").disabled = false; }
};

// ---- 1. Sumber citra ----
const sumber = () => document.querySelector("input[name=sumber]:checked").value;
function terapkanSumber() {
  const u = sumber() === "unggah";
  $("sGee").hidden = u; $("sUnggah").hidden = !u;
  $("tA3").hidden = !u;
  $("tanyaW").textContent = u ? "Bagian citra mana yang akan dianalisis?" : "Tentukan wilayah kajian. Citra Sentinel-2 akan diambil sesuai wilayah ini.";
  $("tA1b").textContent = u ? "Hanya di dalam batas wilayah (unggah berkas)" : "Unggah batas wilayah";
  $("tA1s").textContent = u ? "Misalnya batas kabupaten atau desa. Batas akan dipotong sesuai cakupan citra dan luas direkapitulasi per wilayah."
    : "Berkas batas wilayah, misalnya batas kabupaten. Luas direkapitulasi per wilayah.";
  $("tA2b").textContent = u ? "Hanya di dalam area yang digambar" : "Gambar di peta";
  $("tA2s").textContent = u ? "Gambar poligon atau persegi di peta; area akan dipotong sesuai cakupan citra." : "Gambar poligon atau persegi langsung di peta.";
  if (u && !S.baris.length) { tambahBaris(); terapkanTemplat(); }
  terapkanSumberData();
  setAoiMode(u ? 3 : (S.aoiMode === 3 ? 1 : S.aoiMode));
}
document.querySelectorAll("input[name=sumber]").forEach(r => r.onchange = terapkanSumber);
// Sumber data otomatis: Google Earth Engine (bawaan) atau sumber terbuka tanpa akun (Planetary Computer)
const NAMA_SUMBER = {gee: "Google Earth Engine", terbuka: "sumber terbuka (Planetary Computer)", luring: "data lokal server (tanpa internet)"};
// Status proses yang masih perlu dipantau: "antre" = menunggu worker di server (mode Docker)
const aktif = s => s === "berjalan" || s === "antre";
function terapkanSumberData() {
  if ($("sumberData").value === "luring") {                  // server tanpa internet: semua dari data lokal
    const L = S.luring || {}, kurang = [!L.dem && "data ketinggian lahan", !L.acuan && "peta acuan"].filter(Boolean);
    $("lblSumberData").textContent = "Tempat mengambil data pendukung (ketinggian lahan dan peta acuan)";
    $("iSumberData").innerHTML = "Server ini bekerja tanpa internet. Citra Anda tetap yang dipetakan; data ketinggian lahan dan peta acuan untuk melatih sistem dibaca dari data yang sudah disimpan di server."
      + (kurang.length ? ` <b>Data berikut belum disiapkan di server: ${kurang.join(" dan ")}. Hubungi pengelola server.</b>` : "");
    return;
  }
  const t = $("sumberData").value === "terbuka", u = sumber() === "unggah";
  // Citra milik pengguna: sumber ini hanya memasok DEM & acuan sampel latih (citra tetap milik pengguna)
  $("lblSumberData").textContent = u ? "Tempat mengambil data pendukung (ketinggian lahan dan peta acuan)" : "Tempat mengambil citra";
  $("iSumberData").innerHTML = u
    ? "Citra Anda tetap yang dipetakan. Dari sini hanya diambil data ketinggian lahan dan peta acuan untuk melatih sistem ("
      + (t ? "tanpa akun" : "memerlukan akun Google Earth Engine") + ")."
      + (!t && S.geeProject === null ? " <b>Akun Google Earth Engine belum diatur di server ini.</b>" : "")
    : t
    ? "Tanpa akun. Prosesnya lebih lambat untuk wilayah yang luas, dan caranya sedikit berbeda dari Google Earth Engine, sehingga sebaiknya ketepatannya diperiksa dengan poligon uji (langkah 4, setelah citra terunduh)."
    : "Cara yang sudah diuji ketepatannya. Memerlukan akun Google Earth Engine yang diatur di berkas pengaturan.yaml."
      + (S.geeProject === null ? " <b>Akun Google Earth Engine belum diatur di server ini.</b>" : "");
}
$("sumberData").onchange = terapkanSumberData;
const thIni = new Date().getFullYear();
$("chTahun").innerHTML = Array.from({length: thIni - 2016 + 1}, (_, i) => 2016 + i).map(t =>
  `<label><input type="checkbox" value="${t}" ${[2016, 2021].includes(t) ? "checked" : ""}>${t}</label>`).join("");

// ---- Tahun citra otomatis dari "proyeksi sampai tahun" + interval ----
// Citra satu tahun = komposit musim hujan (Nov tahun sebelumnya - Apr) + kemarau (Mei - Okt); tahun dianggap
// tersedia setelah 15 November (kemarau selesai + jeda masuk katalog). Sentinel-2 lengkap mulai 2016.
const TH_MIN = 2016, LANGKAH_MAKS = 6;
const thTersedia = (() => { const n = new Date(); return n.getMonth() > 10 || (n.getMonth() === 10 && n.getDate() >= 15) ? thIni : thIni - 1; })();
const manualTahun = () => $("pakaiManual").checked;
function tahunGee() {
  if (manualTahun()) return [...document.querySelectorAll("#chTahun input:checked")].map(x => +x.value);
  const r = hitungRencana();
  return r.galat ? [] : [r.awal, r.akhir];
}
// -> {awal, akhir, target, interval, langkah, tahap:[..], bergeser, uji} atau {galat}
function hitungRencana() {
  const T = +$("thTarget").value, I = +$("thInterval").value;
  let k = 1, akhir = T - I;
  if (akhir > thTersedia) { k = Math.ceil((T - thTersedia) / I); akhir = T - k * I; }
  const awal = akhir - I;
  if (awal < TH_MIN) {
    const paling = TH_MIN + 2 * I;
    return {galat: `Citra satelit untuk tahun ${awal} belum ada, karena citra Sentinel-2 baru tersedia mulai ${TH_MIN}. ` +
      `Dengan jarak ${I} tahun, tahun proyeksi paling awal adalah ${paling}. Pilih tahun proyeksi ${paling} atau sesudahnya.`};
  }
  if (k > LANGKAH_MAKS) return {galat: `Tahun ${T} terlalu jauh untuk jarak ${I} tahun (lebih dari ${LANGKAH_MAKS} tahap). Pilih tahun yang lebih dekat atau jarak yang lebih panjang.`};
  return {awal, akhir, target: T, interval: I, langkah: k, tahap: Array.from({length: k}, (_, i) => akhir + I * (i + 1)),
    bergeser: k > 1 && akhir < thTersedia, uji: T <= thTersedia};
}
function isiTarget() {
  const pilih = +$("thTarget").value || thTersedia + 5;
  $("thTarget").innerHTML = Array.from({length: thTersedia + 25 - (TH_MIN + 6) + 1}, (_, i) => TH_MIN + 6 + i).map(t =>
    `<option value="${t}" ${t === pilih ? "selected" : ""}>${t}${t <= thTersedia ? " (uji: citranya sudah ada)" : ""}</option>`).join("");
}
function tampilRencana() {
  const man = manualTahun();
  $("otoTahun").classList.toggle("redup", man);
  $("thTarget").disabled = $("thInterval").disabled = man;
  $("chTahun").classList.toggle("redup", !man);
  if (man) { $("iRencana").className = "info"; $("iRencana").textContent = "Tahun citra dipilih sendiri pada pengaturan lanjutan di bawah."; return; }
  const r = hitungRencana();
  if (r.galat) { $("iRencana").className = "err"; $("iRencana").textContent = "✕ " + r.galat; return; }
  const teks = [`Citra yang diambil otomatis: tahun ${r.awal} dan ${r.akhir} (musim kemarau dan musim hujan).`,
    `Perubahan ${r.awal}–${r.akhir} dipelajari, lalu diteruskan ke depan: ${[r.akhir, ...r.tahap].join(" → ")}.`];
  if (r.bergeser) teks.push(`Citra terbaru yang tersedia adalah tahun ${thTersedia}. Agar proyeksi tepat jatuh di ${r.target}, sistem memakai citra ${r.akhir} dan menghitungnya bertahap per ${r.interval} tahun.`);
  if (r.langkah > 1) teks.push("Makin jauh tahunnya, makin tidak pasti hasilnya. Gunakan sebagai gambaran arah pertumbuhan, bukan angka pasti.");
  if (r.uji) teks.push(`Citra tahun ${r.target} sudah ada, jadi hasil proyeksi ini dapat dibandingkan dengan peta nyata tahun tersebut untuk menguji ketepatannya.`);
  $("iRencana").className = "info"; $("iRencana").innerHTML = teks.map(esc).join("<br>");
}
isiTarget();
["thTarget", "thInterval", "pakaiManual"].forEach(id => $(id).onchange = () => { tampilRencana(); $("e2").textContent = ""; });
$("pakaiManual").addEventListener("change", () => { if (manualTahun()) $("dtManual").open = true; });
tampilRencana();
terapkanSumber();

function tambahBaris() {
  const i = S.baris.length, th = S.baris.length ? +S.baris[S.baris.length - 1].tahun + 5 : 2021;
  S.baris.push({tahun: th, utama: null, kedua: null});
  const el = document.createElement("div");
  el.className = "thn"; el.id = "br" + i;
  el.innerHTML = `<div class="kepala"><input type="number" value="${th}" min="2016" max="${thIni}"><span class="sp"></span>
      <button class="ghost kecil" title="Hapus">✕</button></div>
    <label>Citra utama (mis. kemarau)</label><input type="file" accept=".tif,.tiff" data-k="utama"><div class="info" data-i="utama"></div>
    <label>Citra musim kedua (opsional, mis. hujan)</label><input type="file" accept=".tif,.tiff" data-k="kedua"><div class="info" data-i="kedua"></div>`;
  el.querySelector("input[type=number]").onchange = e => S.baris[i].tahun = +e.target.value;
  el.querySelector("button").onclick = () => { S.baris[i] = null; el.remove(); cekCakupan(); };
  el.querySelectorAll("input[type=file]").forEach(inp => inp.onchange = async e => {
    const f = e.target.files[0], k = inp.dataset.k, info = el.querySelector(`[data-i=${k}]`); if (!f) return;
    info.className = "info"; info.textContent = "Mengunggah…";
    try {
      const r = await unggahFile(f, p => info.textContent = `Mengunggah… ${p}% (${fmt(f.size / 1048576, 0)} MB)`);
      S.baris[i][k] = r; const c = r.info;
      info.textContent = `✓ ${c.band} band · ${c.dtype} · ${fmt(c.res_m, c.res_m < 10 ? 2 : 0)} m · ${c.crs}`;
      citraBerubah(r);
    } catch (err) { S.baris[i][k] = null; info.className = "err"; info.textContent = err.message; }
  });
  $("baris").appendChild(el);
}
$("bTambahTahun").onclick = tambahBaris;

function citraBerubah(r) {
  const semua = S.baris.filter(Boolean).flatMap(b => [b.utama, b.kedua]).filter(Boolean);
  const pertama = semua[0].info;
  if (semua.length === 1 || r === semua[0]) {           // citra pertama menentukan templat & resolusi
    S.pvIdx = 0;
    terapkanJenis();
    const asli = pertama.res_m, opsi = [asli, 2, 5, 10, 30].filter((v, i) => i === 0 || v > asli * 1.2);
    const pilih = $("resolusi").value;                     // pertahankan pilihan pengguna bila masih tersedia
    $("resolusi").innerHTML = opsi.map((v, i) => `<option value="${i ? v : ""}">${i ? v + " m" : `Sesuai resolusi asli citra (${fmt(v, v < 10 ? 2 : 0)} m)`}</option>`).join("");
    if ([...$("resolusi").options].some(o => o.value === pilih)) $("resolusi").value = pilih;
  }
  const beda = semua.some(x => x.info.band !== pertama.band || Math.abs(x.info.res_m - pertama.res_m) > pertama.res_m * .2);
  $("iCitra").className = beda ? "info warn" : "info";
  $("iCitra").textContent = beda ? "⚠ Jumlah band atau resolusi berbeda antartahun. Hal ini menandakan perbedaan sensor yang dapat menimbulkan perubahan semu. Seluruh citra harus memiliki urutan band yang sama."
    : `${semua.length} citra telah diunggah.`;
  cekCakupan();
}
// Jumlah baris band = jumlah band FILE citra (bila sudah diunggah), selain itu = jumlah band templat.
// Band yang tidak disebut templat otomatis "(tidak digunakan)", bukan jatuh ke pilihan pertama.
function citraPertama() { return S.baris.filter(Boolean).flatMap(b => [b.utama, b.kedua]).filter(Boolean)[0] || null; }
function jumlahBandCitra() {
  const c = citraPertama();
  return c ? c.info.band : null;
}

// ---- Jenis citra untuk pengguna awam: tombol jenis -> templat; "Saya tidak tahu" = tebakan server ----
const NAMA_BAND_AWAM = {blue: "biru", green: "hijau", red: "merah", nir: "inframerah dekat", swir1: "inframerah gelombang pendek 1",
  swir2: "inframerah gelombang pendek 2", lain: "tidak digunakan"};
S.jenis = "auto";
function gambarJenis() {
  const kel = [["auto", {nama: "Saya tidak tahu", ket: "Sistem menebak jenis citra dari isi berkas."}], ...Object.entries(S.kelompok || {}),
    ["manual", {nama: "Lainnya", ket: "Jenis lain; urutan band diatur sendiri pada pengaturan lanjutan."}]];
  $("jenisCitra").innerHTML = kel.map(([k, g]) => `<button type="button" class="jc${S.jenis === k ? " on" : ""}" data-jc="${k}"><b>${esc(g.nama)}</b><small>${esc(g.ket)}</small></button>`).join("");
  $("jenisCitra").querySelectorAll("[data-jc]").forEach(b => b.onclick = () => {
    S.jenis = b.dataset.jc; S.pvIdx = 0; gambarJenis(); terapkanJenis();
    if (S.jenis === "manual") $("lanjutanBand").open = true;
  });
}
// Templat untuk kelompok terpilih: yang jumlah band-nya sama dengan berkas, bila tidak ada -> templat pertama kelompok
function templatKelompok(kel, n) {
  const daftar = Object.entries(S.templat).filter(([, t]) => t.kelompok === kel);
  return (daftar.find(([, t]) => t.band.length === n) || daftar[0] || [null])[0];
}
function terapkanJenis() {
  const c = citraPertama()?.info, n = c?.band;
  let pesan = "";
  if (S.jenis === "manual") {
    $("templat").value = "lainnya"; terapkanTemplat();
    pesan = "Atur urutan band dan skala pada pengaturan lanjutan di bawah.";
  } else if (S.jenis === "auto") {
    if (!c) { $("iDeteksi").className = "hint"; $("iDeteksi").textContent = "Unggah citra; jenisnya akan ditebak otomatis."; return; }
    $("templat").value = c.templat || "lainnya"; terapkanTemplat();
    if (c.band_tebakan) isiBand(n, c.band_tebakan);
    if (c.skala_tebakan != null) { $("skala").value = c.skala_tebakan; $("offset").value = c.offset_tebakan ?? 0; ketBand(); }
    const t = S.templat[c.templat];
    const yakin = {tinggi: "Hampir pasti citra ini", sedang: "Kemungkinan citra ini", rendah: "Tebakan kasar: citra ini mungkin"}[c.yakin] || "Citra ini";
    pesan = t ? [`${yakin} ${S.kelompok?.[t.kelompok]?.nama || t.nama}.`, c.alasan || ""]
      : [c.alasan || "Jenis citra tidak dikenali. Pilih jenis citra di atas, atau atur band sendiri pada pengaturan lanjutan."];
    if (!t && !c.band_tebakan) $("lanjutanBand").open = true;
  } else {
    const k = templatKelompok(S.jenis, n);
    $("templat").value = k || "lainnya"; terapkanTemplat();
    if (c && c.skala_tebakan != null && (c.dtype === "uint8" || c.skala_tebakan === 1)) { $("skala").value = c.skala_tebakan; $("offset").value = c.offset_tebakan ?? 0; ketBand(); }
    pesan = [`${S.kelompok?.[S.jenis]?.nama}: urutan band diisi otomatis.`];
    if (c && k && S.templat[k].band.length !== n)
      pesan.push(`⚠ Berkas Anda berisi ${n} band, tidak cocok dengan jenis ini (${S.templat[k].band.length} band). Periksa pilihan jenis citra, atau pilih "Saya tidak tahu".`);
  }
  tulisDeteksi([].concat(pesan, c ? [ringkasUrutan()] : []));
}
// Pesan deteksi ditulis per kalimat (satu <span> per kalimat) agar setiap kalimat dapat diterjemahkan i18n.js
function tulisDeteksi(kalimat) {
  const k = kalimat.filter(Boolean);
  $("iDeteksi").className = k.some(s => s.includes("⚠")) ? "info warn" : "info";
  $("iDeteksi").innerHTML = k.map(s => `<span>${esc(s)}</span>`).join(" ");
}
function urutanSaatIni() { return [...$("urutBand").querySelectorAll("select")].map(s => s.value); }
const NAMA_BAND_EN = {blue: "blue", green: "green", red: "red", nir: "near infrared", swir1: "shortwave infrared 1",
  swir2: "shortwave infrared 2"};
function ringkasUrutan() {
  const en = window.BAHASA === "en", u = urutanSaatIni();
  const pakai = u.map((b, i) => b !== "lain" ? `band ${i + 1} = ${(en ? NAMA_BAND_EN : NAMA_BAND_AWAM)[b]}` : null).filter(Boolean);
  return pakai.length ? `${en ? "Used" : "Dipakai"}: ${pakai.join(", ")}.` : "";
}
// Pratinjau warna: warna asli (merah-hijau-biru) dan inframerah (NIR-merah-hijau) dari citra pertama
function perbaruiPratinjau() {
  const c = citraPertama(), u = urutanSaatIni();
  const no = b => u.indexOf(b) + 1;
  if (!c || !no("red") || !no("green") || !no("blue")) { $("pratinjau").hidden = true; return; }
  $("pratinjau").hidden = false;
  const src = (r, g, b) => `/api/pratinjau_citra?token=${c.token}&rgb=${r},${g},${b}`;
  const a = src(no("red"), no("green"), no("blue"));
  if ($("pvAsli").getAttribute("src") !== a) { $("pvAsli").src = a; $("pvKet").textContent = "Memuat gambar…"; $("pvAsli").onload = () => $("pvKet").textContent = ""; }
  $("pvNirW").hidden = !no("nir");
  if (no("nir")) { const b = src(no("nir"), no("red"), no("green")); if ($("pvNir").getAttribute("src") !== b) $("pvNir").src = b; }
}
// Susunan lain: merah<->biru ditukar, lalu templat lain dengan jumlah band sama dengan berkas
function calonSusunan() {
  const n = jumlahBandCitra(), dasar = urutanSaatIni();
  const tukar = dasar.map(b => b === "red" ? "blue" : b === "blue" ? "red" : b);
  const calon = [{band: dasar, ket: "susunan awal"}, {band: tukar, ket: "merah dan biru ditukar"}];
  Object.entries(S.templat).filter(([, t]) => t.band.length === n).forEach(([k, t]) => calon.push({band: t.band, templat: k, ket: t.nama}));
  return calon.filter((x, i) => calon.findIndex(y => y.band.join() === x.band.join()) === i);
}
$("pvLain").onclick = () => {
  if (!S.pvCalon || S.pvIdx === 0) S.pvCalon = calonSusunan();
  const C = S.pvCalon;
  if (C.length < 2) { $("pvKet").textContent = "Tidak ada susunan lain yang cocok dengan jumlah band berkas ini. Atur band sendiri pada pengaturan lanjutan."; $("lanjutanBand").open = true; return; }
  S.pvIdx = ((S.pvIdx || 0) + 1) % C.length;
  const x = C[S.pvIdx];
  if (x.templat) { $("templat").value = x.templat; terapkanTemplat(); } else { isiBand(x.band.length, x.band); $("templat").value = "lainnya"; }
  tulisDeteksi([`Mencoba susunan ${S.pvIdx + 1} dari ${C.length} (${x.ket}).`, ringkasUrutan()]);
};
$("pvYa").onclick = () => { $("pvKet").textContent = "✓ Terima kasih. Susunan band ini yang akan dipakai."; };

function isiBand(n, isi) {
  $("urutBand").innerHTML = Array.from({length: n}, (_, i) => `<div class="urut"><span>Band ${i + 1}</span>
    <select data-b="${i}">${BAND.map(b => `<option value="${b}" ${(isi?.[i] ?? "lain") === b ? "selected" : ""}>${b === "lain" ? "(tidak digunakan)" : `${b} (${NAMA_BAND_AWAM[b]})`}</option>`).join("")}</select></div>`).join("");
  $("urutBand").querySelectorAll("select").forEach(s => s.onchange = () => { $("templat").value = "lainnya"; ketBand(); });
  $("atur").hidden = false;
  ketBand();
}
function ketBand() {
  const sel = [...$("urutBand").querySelectorAll("select")].map(s => s.value);
  const pakai = sel.filter(b => b !== "lain"), dobel = pakai.filter((b, i) => pakai.indexOf(b) !== i);
  const t = S.templat[$("templat").value], n = jumlahBandCitra();
  const pesan = [];
  if (n && t && t.band.length < n) pesan.push(`Citra memiliki ${n} band, sedangkan jenis citra ini menggunakan ${t.band.length} band; band ${t.band.length + 1}–${n} tidak digunakan.`);
  if (n && t && t.band.length > n) pesan.push(`⚠ Citra hanya memiliki ${n} band, sedangkan jenis citra ini memerlukan ${t.band.length} band. Pilih jenis citra lain atau atur urutan band secara manual.`);
  if (dobel.length) pesan.push(`⚠ Band yang ditetapkan lebih dari satu kali: ${[...new Set(dobel)].join(", ")}.`);
  if (!pakai.includes("nir")) pesan.push("Tanpa band inframerah dekat (NIR), tumbuhan lebih sulit dibedakan sehingga hasil peta kurang tepat.");
  $("iBand").textContent = pesan.join(" ");
  const sk = +$("skala").value;
  $("ringkasSkala").textContent = Math.abs(sk - 1 / 255) < 1e-6 ? "nilai 0–255 dibagi 255" : sk === 1e-4 && +$("offset").value === 0
    ? "nilai dibagi 10.000" : `× ${$("skala").value} + ${$("offset").value}`;
  perbaruiPratinjau();
}
function terapkanTemplat() {
  const t = S.templat[$("templat").value];
  const n = jumlahBandCitra() || (t ? t.band.length : $("urutBand").querySelectorAll("select").length || 3);
  if (!t) {                                                 // "lainnya": urutan & skala diatur sendiri
    if (jumlahBandCitra()) isiBand(jumlahBandCitra(), []);  // satu baris per band FILE, berapa pun jumlahnya
    else { $("urutBand").innerHTML = ""; $("atur").hidden = false;
      $("iBand").textContent = "Unggah citra terlebih dahulu. Jumlah baris band akan menyesuaikan jumlah band pada berkas."; }
    return;
  }
  $("skala").value = t.skala; $("offset").value = t.offset;
  isiBand(n, t.band);
}
$("templat").onchange = () => {                 // pilihan di daftar lengkap -> tombol jenis ikut
  const t = S.templat[$("templat").value];
  S.jenis = t ? t.kelompok : "manual"; S.pvIdx = 0; gambarJenis(); terapkanTemplat();
  tulisDeteksi([t ? t.nama : "", ringkasUrutan()]);
};
["skala", "offset"].forEach(id => $(id).oninput = () => { $("templat").value = "lainnya"; ketBand(); });

// ---- 3. Data pendukung ----
async function unggahPendukung(inp, kunci, info, teks) {
  const f = inp.files[0]; if (!f) { S[kunci] = null; info.textContent = ""; return; }
  info.className = "info"; info.textContent = "Mengunggah…"; $("e3").textContent = "";
  try { S[kunci] = await unggahFile(f, p => info.textContent = `Mengunggah… ${p}%`); info.textContent = teks(S[kunci].info); }
  catch (err) { S[kunci] = null; info.textContent = ""; $("e3").textContent = err.message; }
}
const sumberLbs = () => document.querySelector("input[name=lbs]:checked").value;
document.querySelectorAll("input[name=lbs]").forEach(r => r.onchange = () => {
  $("lbsUnggah").hidden = sumberLbs() !== "unggah";
  $("iLbs").textContent = sumberLbs() === "unggah" && S.lbs ? $("iLbs").textContent : "";
});
$("fLbs").onchange = e => unggahPendukung(e.target, "lbs", $("iLbs"), i => `✓ ${fmt(i.n)} poligon · ${ha(i.luas_ha)}`);

// Poligon digitasi: satu isian per tahun citra (bentuk poligon berbeda setiap tahun).
// Isian dibuat ulang setiap kali langkah 3 dibuka; unggahan tahun yang masih ada dipertahankan.
function tahunProyek() {
  const t = sumber() === "gee" ? tahunGee() : S.baris.filter(Boolean).map(b => +b.tahun);
  return [...new Set(t)].sort((a, b) => a - b);
}
// Pemetaan kolom/nilai -> kelas: berkas tidak wajib berkolom "kelas". Server mengirim kolom kandidat,
// nilai unik, dan saran (angka 1-4 atau nama kelas); pengguna cukup memeriksa dan mengubah bila perlu.
function aturanAwal(r) {
  const p = r.info.poligon;
  if (!p) return null;
  if (p.saran) return {kolom: p.saran.kolom, peta: {...p.saran.peta}};
  return {kolom: p.kolom[0]?.kolom || "", peta: {}};
}
function kolomInfo(r) { return r.info.poligon?.kolom.find(k => k.kolom === r.aturan?.kolom); }
function statusPol(r, t) {
  const i = r.info;
  if (!i.poligon) return teksPol(r, t);
  const th = i.tahun_ada || [];
  if (th.length && !th.includes(t)) return [`⚠ ${r.nama}: kolom tahun berisi ${th.join(", ")}, bukan ${t}. Periksa apakah berkas diunggah pada tahun yang benar.`, "err"];
  if (!i.poligon.kolom.length) return [`⚠ ${r.nama}: tidak ada kolom yang dapat dipakai sebagai kelas (setiap kolom berisi lebih dari 40 nilai berbeda). Tambahkan kolom kelas berisi 1–4, atau gunakan templat.`, "err"];
  const ki = kolomInfo(r);
  const n = ki ? ki.nilai.filter(x => +r.aturan.peta[x.v] > 0).reduce((s, x) => s + x.n, 0) : 0;
  if (!n) return [`⚠ ${r.nama}: pilih kolom kelas dan tentukan kelas untuk setiap nilai.`, "err"];
  return [`✓ ${r.nama} · ${fmt(n)} poligon dipakai${i.peran ? " · pembagian latih/uji mengikuti kolom peran" : " · dibagi otomatis: 70% latih dan 30% uji per kelas"}`, "info"];
}
// Pemeriksaan otomatis (bahasa awam) dari poligon yang sudah dipetakan
function cekPol(r) {
  const gj = r.info.poligon?.geojson, ki = kolomInfo(r), out = [];
  if (!ki) return out;
  const per = {1: 0, 2: 0, 3: 0, 4: 0};
  ki.nilai.forEach(x => { const k = +r.aturan.peta[x.v]; if (k > 0) per[k] += x.n; });
  const tdk = ki.nilai.filter(x => !(+r.aturan.peta[x.v] > 0)).reduce((s, x) => s + x.n, 0);
  KODE.forEach(k => {
    if (!per[k]) out.push(["peringatan", `${KELAS[k]}: tidak ada poligon. Akurasi kelas ini tidak dapat dihitung.`]);
    else if (per[k] < 10) out.push(["peringatan", `${KELAS[k]}: hanya ${per[k]} poligon, sehingga hanya ±${Math.max(1, Math.round(per[k] * .3))} poligon yang menguji kelas ini. Idealnya minimal 30 poligon per kelas.`]);
    else if (per[k] < 30) out.push(["info", `${KELAS[k]}: ${per[k]} poligon. Akurasi kelas ini sudah dapat dihitung, tetapi rentangnya masih lebar; idealnya minimal 30.`]);
  });
  if (tdk) out.push(["info", `${fmt(tdk)} poligon bernilai "(tidak dipakai)" dan diabaikan.`]);
  if (gj) {
    const kecil = gj.features.filter(f => f.properties.luas_m2 < 100 && +r.aturan.peta[f.properties[ki.kolom]] > 0).length;
    if (kecil) out.push(["peringatan", `${kecil} poligon lebih kecil dari satu piksel (100 m²) sehingga hampir tidak memberi informasi. Gambar poligon minimal ±20 × 20 m di area yang seragam.`]);
    const batas = lyAoi?.getBounds?.();
    if (batas?.isValid()) {
      const luar = gj.features.filter(f => +r.aturan.peta[f.properties[ki.kolom]] > 0 && !batas.contains(L.geoJSON(f).getBounds().getCenter())).length;
      if (luar) out.push(["peringatan", `${luar} poligon berada di luar wilayah kajian; poligon tersebut hanya dipakai untuk melatih model, tidak untuk menghitung akurasi.`]);
    }
  }
  return out;
}
let lyPol = null;
function pratinjauPol(r, zoom) {
  if (lyPol) { map.removeLayer(lyPol); lyPol = null; }
  const gj = r?.info.poligon?.geojson, ki = r && kolomInfo(r);
  if (!gj || !ki) return;
  lyPol = L.geoJSON(gj, {style: f => { const k = +r.aturan.peta[f.properties[ki.kolom]];
      return {color: k ? WARNA[k] : "#9aa7b4", weight: 2, fillColor: k ? WARNA[k] : "#9aa7b4", fillOpacity: k ? .55 : .15, dashArray: k ? null : "3 3"}; },
    onEachFeature: (f, l) => { const v = f.properties[ki.kolom], k = +r.aturan.peta[v];
      l.bindTooltip(`${esc(ki.kolom)} = ${esc(v)} → ${k ? `${k} ${KELAS[k]}` : "(tidak dipakai)"} · ${fmt(f.properties.luas_m2)} m²`); }}).addTo(map);
  if (zoom) map.fitBounds(lyPol.getBounds(), {maxZoom: 16});
}
function htmlPetaPol(r, t) {
  const p = r.info.poligon, ki = kolomInfo(r);
  const opsiKelas = v => [0, ...KODE].map(k => `<option value="${k}"${+r.aturan.peta[v] === k ? " selected" : ""}>${k ? `${k} ${KELAS[k]}` : "(tidak dipakai)"}</option>`).join("");
  const cek = cekPol(r);
  return `<div class="polmap">
    <label>Kolom yang berisi kelas</label>
    <select data-kol="${t}">${p.kolom.map(k => `<option value="${esc(k.kolom)}"${k.kolom === r.aturan.kolom ? " selected" : ""}>${esc(k.kolom)} (${k.nilai.length} nilai)</option>`).join("")}</select>
    ${ki ? `<table class="polnilai"><tr><th>Nilai di berkas</th><th>Poligon</th><th>Kelas</th></tr>${ki.nilai.map(x =>
      `<tr><td>${esc(x.v || "(kosong)")}</td><td>${fmt(x.n)}</td><td><select data-nilai="${t}" data-v="${esc(x.v)}">${opsiKelas(x.v)}</select></td></tr>`).join("")}</table>` : ""}
    <div class="hint">Nilai yang dikenali (angka 1–4 atau nama seperti air, bangunan, hutan, sawah) sudah diisi otomatis. Periksa dan ubah bila perlu; warna poligon di peta mengikuti pilihan ini.</div>
    ${cek.length ? `<ul class="polcek">${cek.map(([tk, m]) => `<li class="${tk}">${esc(m)}</li>`).join("")}</ul>` : ""}
    ${p.geojson ? `<button class="ghost kecil" data-lihat="${t}">Lihat poligon di peta</button>` : ""}
  </div>`;
}
function teksPol(r, t) {
  const i = r.info;
  if (!i.kelas) return [`⚠ ${r.nama}: kolom kelas wajib ada (huruf besar atau kecil tidak berpengaruh). Kolom yang ditemukan: ${i.kolom.join(", ") || "(tidak ada)"}. Bila salah satu kolom tersebut sebenarnya berisi kode kelas 1–4 (misalnya hasil dissolve per kelas), tambahkan kolom kelas di QGIS dengan nilai yang sama, lalu unggah ulang.`, "err"];
  const th = i.tahun_ada || [];
  if (th.length && !th.includes(t)) return [`⚠ ${r.nama}: kolom tahun berisi ${th.join(", ")}, bukan ${t}. Periksa apakah berkas diunggah pada tahun yang benar.`, "err"];
  const n = i.n_bagian > i.n ? `${fmt(i.n_bagian)} poligon (dari ${fmt(i.n)} fitur multipolygon)` : `${fmt(i.n)} poligon`;
  const ket = th.length > 1 ? ` · hanya poligon bertahun ${t} yang digunakan` : "";
  return [`✓ ${r.nama} · ${n} · kolom ${i.kolom_poligon.kelas}${ket} · ${i.peran ? "pembagian latih/uji mengikuti kolom peran" : "dibagi otomatis: 70% latih dan 30% uji per kelas"}`, "info"];
}
// w = wadah isian di kartu 4 proyek: poligon ditambahkan setelah citra proyek terunduh
function isiPolTahun(w) {
  const th = w.tahun, W = w.wadah, P = w.simpan;
  if (!th.length) { W.innerHTML = `<div class="hint">Tentukan tahun citra pada langkah 1 terlebih dahulu.</div>`; return; }
  W.innerHTML = th.map(t => `<div class="thn"><div class="kepala"><b>Tahun ${t}</b><span class="sp"></span>
      <button class="ghost kecil" data-hapus="${t}" title="Hapus poligon tahun ini" ${P[t] ? "" : "hidden"}>✕</button></div>
    <input type="file" accept=".gpkg,.geojson,.json,.zip" data-th="${t}"><div data-ip="${t}"></div></div>`).join("");
  const tulis = t => {
    const el = W.querySelector(`[data-ip="${t}"]`), r = P[t];
    if (!r) { el.className = "hint"; el.textContent = "Belum ada poligon untuk tahun ini."; }
    else {
      const [m, kls] = statusPol(r, t);
      el.className = "";
      el.innerHTML = `<div class="${kls}">${esc(m)}</div>` + (r.info.poligon && r.aturan ? htmlPetaPol(r, t) : "");
    }
    W.querySelector(`[data-hapus="${t}"]`).hidden = !r;
    w.ubah?.();
  };
  th.forEach(tulis);
  W.querySelectorAll("input[type=file]").forEach(inp => inp.onchange = async () => {
    const t = +inp.dataset.th, f = inp.files[0], el = W.querySelector(`[data-ip="${t}"]`); if (!f) return;
    el.className = "info"; el.textContent = "Mengunggah…"; w.err.textContent = "";
    try {
      P[t] = await unggahFile(f, p => el.textContent = `Mengunggah… ${p}%`, "poligon");
      P[t].aturan = aturanAwal(P[t]); tulis(t); pratinjauPol(P[t], true);
    }
    catch (err) { delete P[t]; tulis(t); w.err.textContent = err.message; }
    inp.value = "";
  });
  // Pemetaan: ganti kolom -> saran ulang untuk kolom itu; ganti kelas satu nilai -> perbarui pemeriksaan & peta
  W.onchange = e => {
    const el = e.target, t = +(el.dataset.kol || el.dataset.nilai), r = P[t];
    if (!r || !(el.dataset.kol || el.dataset.nilai)) return;
    if (el.dataset.kol) {
      const ki = r.info.poligon.kolom.find(k => k.kolom === el.value);
      r.aturan = {kolom: el.value, peta: Object.fromEntries(ki.nilai.map(x => [x.v, x.saran]))};
    } else r.aturan.peta[el.dataset.v] = +el.value;
    tulis(t); pratinjauPol(r, false);
  };
  W.onclick = e => { const t = e.target.dataset?.lihat; if (t) pratinjauPol(P[+t], true); };
  W.querySelectorAll("[data-hapus]").forEach(b => b.onclick = () => {
    const t = +b.dataset.hapus; delete P[t]; tulis(t); pratinjauPol(null); });
}
// ---- 4. Jalankan ----
function kumpulkan() {
  const d = {nama: $("nama").value.trim(), sumber_citra: sumber(), sumber_data: $("sumberData").value, lbs_sumber: sumberLbs(),
    lbs: sumberLbs() === "unggah" ? S.lbs?.token : null};
  if (sumberLbs() === "unggah" && !S.lbs) throw new Error("Langkah 3: unggah berkas LBS, atau pilih LBS Nasional.");
  const gee = d.sumber_citra === "gee";
  if (S.aoiMode === 1) { if (!S.aoi && gee) throw new Error("Langkah 2: unggah berkas batas wilayah."); if (S.aoi) d.aoi = S.aoi.token; }
  if (S.aoiMode === 4) { if (!S.big && gee) throw new Error("Langkah 2: pilih wilayah administrasi BIG, lalu klik Ambil batas.");
    if (S.big) { d.aoi = S.big.token; d.aoi_desa = S.big.token_desa; } }
  if (S.aoiMode === 2) {
    const fs = drawn.toGeoJSON().features; if (!fs.length && gee) throw new Error("Langkah 2: gambar wilayah di peta.");
    fs.forEach((f, i) => f.properties = {wilayah: `Wilayah ${i + 1}`});
    if (fs.length) d.aoi_geojson = {type: "FeatureCollection", features: fs};
  }
  if (gee) {
    if (manualTahun()) {
      d.tahun = tahunGee();
      if (!d.tahun.length) throw new Error("Langkah 1: pilih sekurang-kurangnya satu tahun.");
    } else {
      const r = hitungRencana();
      if (r.galat) throw new Error("Langkah 1: " + r.galat);
      d.tahun = [r.awal, r.akhir];
      d.rencana = {tahun_target: r.target, interval: r.interval};
    }
  } else {
    const br = S.baris.filter(Boolean);
    if (!br.length || br.some(b => !b.utama)) throw new Error("Langkah 1: setiap tahun wajib memiliki citra utama.");
    const dua = br.map(b => !!b.kedua);
    if (dua.some(x => x !== dua[0])) throw new Error("Langkah 1: citra musim kedua harus tersedia untuk semua tahun, atau tidak digunakan sama sekali.");
    if (new Set(br.map(b => b.tahun)).size !== br.length) throw new Error("Langkah 1: setiap tahun hanya boleh dimasukkan satu kali.");
    const band = [...$("urutBand").querySelectorAll("select")].map(s => s.value);
    const t = S.templat[$("templat").value];
    d.citra = {band, skala: +$("skala").value, offset: +$("offset").value, resolusi_m: $("resolusi").value ? +$("resolusi").value : null,
      sensor: t ? t.nama : "lainnya",
      berkas: Object.fromEntries(br.map(b => [b.tahun, dua[0] ? {kemarau: b.utama.token, hujan: b.kedua.token} : {utama: b.utama.token}]))};
  }
  return d;
}
function rangkum() {
  if (S.proyek) return;
  let d; try { d = kumpulkan(); $("e4").textContent = ""; } catch (e) { $("e4").textContent = e.message; }
  const th = d ? (d.tahun || Object.keys(d.citra?.berkas || {})).join(", ") : "–";
  $("rangkum").innerHTML = [
    ["Wilayah", sumber() === "unggah"
      ? "cakupan data citra" + (S.aoiMode === 1 && S.aoi ? `, dipotong menurut ${S.aoi.info.n} wilayah` : S.aoiMode === 4 && S.big ? `, dipotong menurut ${S.big.info.n} wilayah (batas BIG)` : S.aoiMode === 2 && drawn.getLayers().length ? `, dipotong menurut ${drawn.getLayers().length} wilayah yang digambar` : "")
      : S.aoiMode === 1 ? (S.aoi ? `${S.aoi.info.n} wilayah · ${ha(S.aoi.info.luas_ha)}` : "–")
      : S.aoiMode === 4 ? (S.big ? `${S.big.info.n} wilayah · ${ha(S.big.info.luas_ha)} (batas BIG)` : "–") : `${drawn.getLayers().length} wilayah yang digambar`],
    ["Citra", sumber() === "gee" ? `Sentinel-2 otomatis (${NAMA_SUMBER[$("sumberData").value]})` : (S.templat[$("templat").value]?.nama || "citra unggahan (pengaturan manual)")],
    [sumber() === "unggah" ? "Sumber data pendukung" : "Sumber data", NAMA_SUMBER[$("sumberData").value]],
    ["Tahun citra", th],
    ...(d?.rencana ? [["Proyeksi sampai", `${d.rencana.tahun_target} (bertahap per ${d.rencana.interval} tahun)`]] : []),
    ["LBS", sumberLbs() === "nasional" ? $("lbsNamaN").textContent : sumberLbs() === "unggah" ? (S.lbs ? "unggahan pengguna" : "belum diunggah") : "tidak digunakan"],
    ["Poligon digitasi", "ditambahkan setelah citra terunduh"],
  ].map(([a, b]) => `<div><span>${a}</span><span>${esc(b)}</span></div>`).join("");
}
$("bRun").onclick = async () => {
  $("e4").textContent = "";
  try {
    if (S.proyek) {                                       // jalankan ulang / lanjutkan
      await api(`/api/proyek/${S.proyek.id}/jalankan`, {method: "POST"}); return pantau(S.proyek.id);
    }
    const d = kumpulkan();
    $("bRun").disabled = true; $("pm").textContent = "Menyiapkan proyek dan menyelaraskan citra ke dalam satu grid…";
    const r = await api("/api/proyek", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(d)});
    await api(`/api/proyek/${r.id}/jalankan`, {method: "POST"});
    location.hash = "p=" + r.id;
  } catch (e) { $("e4").textContent = e.message; $("bRun").disabled = false; $("pm").textContent = "Proses belum dimulai."; }
};

// -----------------------------------------------------------------------------
// Proyek tersimpan: ringkasan, pemantauan proses, hasil
// -----------------------------------------------------------------------------
async function isiDaftar() {
  const d = await api("/api/proyek");
  $("pilihProyek").innerHTML = `<option value="">Buka proyek tersimpan…</option>` + d.map(p =>
    `<option value="${esc(p.id)}">${esc(p.nama)}${p.tahun ? " · " + p.tahun.join("/") : ""}</option>`).join("");
}
$("pilihProyek").onchange = e => e.target.value && (location.hash = "p=" + e.target.value);
$("bDemo").onclick = async () => {
  const a = await api("/api/pengaturan");
  if (!a.demo_proyek) return ($("e1").textContent = "Proyek contoh belum diatur (pengaturan.yaml: demo_proyek).");
  location.hash = "p=" + a.demo_proyek;
};
$("bBaru").onclick = () => { location.hash = ""; };

function modeBaru() {
  S.proyek = null; clearTimeout(S.poll); clearTimeout(S.poll2);
  S.prData = null; S.lapAktif = null; $("c6").hidden = true; $("tabProy").hidden = true; $("lyProy").hidden = true;
  S.maksBaru = 1; S.langkah = 1;
  $("c7").hidden = true; $("tabVal").hidden = true; VA.hasil = null; VA.dTampil = false; if (VA.ly) { map.removeLayer(VA.ly); VA.ly = null; } if (VA.lyD) { map.removeLayer(VA.lyD); VA.lyD = null; }
  $("cProyek").hidden = true; $("polProyek").hidden = true; PP.id = null;
  ["c1", "c2", "c3"].forEach(id => $(id).hidden = false);
  $("bRun").textContent = "Buat proyek dan jalankan"; $("bRun").disabled = false;
  $("pb").style.width = "0"; $("pm").textContent = "Proses belum dimulai."; $("tahapan").innerHTML = ""; $("lg").textContent = "";
  $("legend").classList.remove("show"); $("dock").classList.remove("show");
  if (lyHasil) { map.removeLayer(lyHasil); lyHasil = null; }
  if (lyAoi) { map.removeLayer(lyAoi); lyAoi = null; }
  if (lyJejak) { map.removeLayer(lyJejak); lyJejak = null; }
  $("pilihProyek").value = ""; buka("c1");
}

// ---- Poligon digitasi untuk proyek yang sudah ada: digambar di atas citra proyek, lalu klasifikasi diulang ----
const PP = {pol: {}, hapus: new Set(), id: null};
function polProyekSiap() {
  const ok = Object.entries(PP.pol).filter(([t, r]) => statusPol(r, +t)[1] !== "err");
  return {kirim: Object.fromEntries(ok.map(([t, r]) => [t, r.aturan ? {token: r.token, kolom: r.aturan.kolom, peta: r.aturan.peta} : r.token])),
    salah: Object.keys(PP.pol).length - ok.length};
}
function aturTombolPol() {
  const {kirim, salah} = polProyekSiap(), jalan = aktif(S.proyek?.proses?.status);
  $("bSimpanPol").disabled = jalan || salah > 0 || (!Object.keys(kirim).length && !PP.hapus.size);
  $("bSimpanPol").textContent = Object.keys(kirim).length || ![...PP.hapus].length
    ? "Simpan poligon dan jalankan ulang klasifikasi" : "Hapus poligon dan jalankan ulang klasifikasi";
}
function panelPolProyek(d) {
  const tampil = aktif(d.proses?.status) ? !!d.citra_lengkap : !!d.citra_ada;
  $("polProyek").hidden = !tampil;
  if (!tampil) return;
  if (PP.id !== d.id) { PP.pol = {}; PP.hapus = new Set(); PP.id = d.id; }
  const pol = d.poligon?.tahun || {}, jalan = aktif(d.proses?.status);
  $("polKet").innerHTML = jalan && !d.ada_hasil
    ? "Citra sudah terunduh. Unduh bahan digitasi sekarang dan mulai menggambar poligon di QGIS sambil menunggu peta pertama selesai. Poligon dapat diunggah setelah proses ini selesai."
    : !Object.keys(pol).length
    ? "Peta proyek ini dibuat tanpa poligon digitasi (metode konsensus), sehingga akurasinya belum terukur. Unduh bahan digitasi, gambar poligon di QGIS di atas citra yang sama dengan yang dipakai peta ini, lalu unggah di bawah. Citra tidak diunduh ulang, sehingga proses ulangnya jauh lebih cepat."
    : "Poligon yang diunggah untuk satu tahun menggantikan poligon tahun tersebut; poligon tahun lain tetap dipakai. Citra tidak diunduh ulang.";
  $("polAda").innerHTML = Object.entries(pol).map(([t, n]) => `<div class="pol-ada${PP.hapus.has(+t) ? " dihapus" : ""}">
      <span>Tahun ${t}: ${fmt(n.latih)} poligon latih, ${fmt(n.uji)} poligon uji</span><span class="sp"></span>
      <button class="ghost kecil" data-hapuspol="${t}"${jalan ? " disabled" : ""}>${PP.hapus.has(+t) ? "Batal hapus" : "Hapus"}</button></div>`).join("") +
    (d.poligon?.perlu_jalankan_ulang && !jalan ? `<div class="peringatan-basi">Poligon diperbarui setelah peta terakhir dibuat. Klik Jalankan ulang klasifikasi agar peta memakai poligon ini.</div>` : "");
  $("polAda").querySelectorAll("[data-hapuspol]").forEach(b => b.onclick = () => {
    const t = +b.dataset.hapuspol; PP.hapus.has(t) ? PP.hapus.delete(t) : PP.hapus.add(t); panelPolProyek(S.proyek); });
  $("bSimpanPol").hidden = jalan;                   // saat proses berjalan: hanya unduh bahan digitasi
  if (jalan) $("polTahunProyek").innerHTML = "";
  else isiPolTahun({wadah: $("polTahunProyek"), tahun: d.tahun, simpan: PP.pol, err: $("ePol"), ubah: aturTombolPol});
  aturTombolPol();
}
$("bSimpanPol").onclick = async () => {
  const {kirim} = polProyekSiap();
  $("ePol").textContent = ""; $("bSimpanPol").disabled = true;
  try {
    await api(`/api/proyek/${S.proyek.id}/poligon`, {method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({poligon_tahun: kirim, hapus: [...PP.hapus], jalankan: true})});
    PP.pol = {}; PP.hapus = new Set(); pratinjauPol(null);
    $("polAda").innerHTML = `<div class="info">Poligon tersimpan. Klasifikasi sedang dijalankan ulang tanpa mengunduh ulang citra.</div>`;
    $("polTahunProyek").innerHTML = "";
    pantau(S.proyek.id);
  } catch (e) { $("ePol").textContent = e.message; aturTombolPol(); }
};
$("bBahan").onclick = async () => {
  $("unduh").classList.add("show");
  if (U.job) return;
  $("udIsi").innerHTML = `<div class="hint">Bahan digitasi berisi citra warna asli setiap tahun dan musim (sama dengan citra yang dipakai peta), peta confidence, templat poligon, dan petunjuk singkat. Menyiapkan citra dapat memakan waktu beberapa menit untuk wilayah yang luas.</div>`;
  $("udTotal").innerHTML = ""; $("udMulai").disabled = true; $("udMulai").hidden = true;
  $("udProg").hidden = false; $("udBar").style.width = "0"; $("udTeks").textContent = "Menyiapkan bahan digitasi…";
  try { U.job = (await api(`/api/proyek/${S.proyek.id}/bahan_digitasi`, {method: "POST"})).job; pantauUnduh(); }
  catch (e) { $("udTeks").innerHTML = `<span class="err">✕ ${esc(e.message)}</span>`; }
};

async function bukaProyek(id) {
  clearTimeout(S.poll); clearTimeout(S.poll2);
  const d = await api(`/api/proyek/${encodeURIComponent(id)}`);
  if (S.proyek?.id !== d.id) { S.prData = null; S.lapAktif = null; S.prForm = null; $("tabProy").hidden = true; }
  S.proyek = d;
  if (lyJejak) { map.removeLayer(lyJejak); lyJejak = null; }
  $("pilihProyek").value = id;
  ["c1", "c2", "c3"].forEach(x => $(x).hidden = true);
  $("cProyek").hidden = false; $("pNama").textContent = d.nama;
  const c = d.citra;
  $("pRingkas").innerHTML = [
    ["Wilayah", `${d.wilayah.length} wilayah · ${ha(d.luas_aoi_ha)}`], ["Tahun", d.tahun.join(", ")],
    ["Citra", d.sumber_citra === "unggah" ? `${c?.sensor || "unggahan"} · ${c?.resolusi_m} m` : `Sentinel-2 otomatis (${NAMA_SUMBER[d.sumber_data] || NAMA_SUMBER.gee}) · 10 m`],
    ["Sumber data", NAMA_SUMBER[d.sumber_data] || NAMA_SUMBER.gee],
    ["Band", d.sumber_citra === "unggah" ? c.band.join(", ") : "blue–swir2 · musim kemarau dan hujan"],
    ["LBS", d.lbs ? (d.lbs_sumber || "ada") : "tidak digunakan"], ["Poligon digitasi", d.poligon_uji ? "ada" : "tidak ada"],
    ["Metode", d.metode === "gabungan" ? "Gabungan (konsensus dan poligon latih)" : "Konsensus"],
  ].map(([a, b]) => `<div><span>${a}</span><span>${esc(b)}</span></div>`).join("") +
    (d.poligon_uji ? "" : `<div><span></span><span><a href="#" id="kePol">Tambahkan poligon digitasi di langkah 4</a></span></div>`);
  $("kePol")?.addEventListener("click", e => { e.preventDefault(); buka("c4"); $("polProyek").scrollIntoView({behavior: "smooth"}); });
  $("rangkum").innerHTML = "";
  buka("c4");
  const aoi = await api(`/api/proyek/${d.id}/aoi`); tampilAoi(aoi);
  tampilProses(d); panelPolProyek(d);
  $("c6").hidden = !(d.ada_hasil && d.tahun.length >= 2);
  if (!$("c6").hidden) await muatProyeksiAman(d.id, true);
  if (d.ada_hasil) await tampilHasil(d); else { $("legend").classList.remove("show"); $("dock").classList.remove("show"); }
  await aktifkanValidasi(d);
  if (aktif(d.proses.status)) S.poll = setTimeout(() => pantau(d.id), 2500);
  if (!$("c6").hidden && !aktif(d.proses.status)) buka("c6");      // langkah berikutnya setelah klasifikasi
}

function tampilProses(d) {
  const pr = d.proses || {}, u = d.unduhan, k = d.klasifikasi;
  const label = {belum: "Proses belum dijalankan", antre: "Menunggu giliran diproses di server…", berjalan: pr.tahap === "unduh" ? (d.sumber_data === "luring" ? "Menyiapkan data pendukung dari data lokal server…" : d.sumber_data === "terbuka" ? "Mengunduh data dari sumber terbuka (Planetary Computer)…" : "Mengunduh data dari Google Earth Engine…") : pr.tahap === "pembanding" ? "Membandingkan peta dengan ESA WorldCover…" : "Menjalankan klasifikasi…",
    selesai: "Selesai", gagal: "Gagal: " + (pr.galat || ""), terhenti: "Proses terhenti karena server sempat dimatikan. Klik Lanjutkan untuk meneruskan."}[pr.status] || pr.status;
  let fu = 0, fk = 0, rinci = "";
  if (u) {
    const fs = Object.entries(u.file);
    fu = fs.reduce((a, [, f]) => a + (["selesai", "sudah ada"].includes(f.status) ? 1 : f.tile_total ? f.tile_selesai / f.tile_total : 0), 0) / Math.max(fs.length, 1);
    const jalan = fs.find(([, f]) => f.status === "mengunduh");
    if (jalan && pr.status === "berjalan") rinci = ` ${jalan[0]} (${jalan[1].tile_selesai} dari ${jalan[1].tile_total} tile)`;
  }
  if (k) { const ts = Object.values(k.tahap); fk = ts.filter(t => t.status === "selesai").length / ts.length; }
  const pct = pr.status === "selesai" ? 100 : Math.round(100 * (.6 * fu + .4 * fk));
  $("pb").style.width = pct + "%"; $("pm").textContent = `${label}${rinci} · ${pct}%`;
  const NAMA_TAHAP = {"01c": d.metode === "gabungan" ? "Penyusunan sampel latih (konsensus dan poligon latih)" : "Penyusunan sampel latih (konsensus)",
    "02": "Pelatihan model Random Forest", "03": "Klasifikasi dan perhitungan luas", "06": "Uji akurasi dengan poligon uji"};
  const STATUS = {menunggu: "menunggu", berjalan: "sedang berjalan", selesai: "selesai", gagal: "gagal"};
  $("tahapan").innerHTML = (k ? Object.entries(k.tahap).map(([kd, t]) => ({...t, nama: NAMA_TAHAP[kd] || t.nama})) : []).map(t => `<div class="tahap ${t.status === "selesai" ? "ok" : t.status === "berjalan" ? "jalan" : t.status === "gagal" ? "gagal" : ""}">
    <span>${esc(t.nama)}</span><span>${STATUS[t.status] || t.status}${t.detik != null ? " · " + t.detik + " detik" : ""}</span></div>`).join("");
  $("bRun").textContent = pr.status === "selesai" ? "Jalankan ulang klasifikasi" : pr.status === "belum" ? "Jalankan" : "Lanjutkan";
  $("bRun").disabled = aktif(pr.status);
  langkah(d.ada_hasil && !aktif(pr.status) ? 5 : 4);
}

async function pantau(id) {
  clearTimeout(S.poll);
  if (!S.proyek || S.proyek.id !== id) return;
  const d = await api(`/api/proyek/${id}`); S.proyek = d;
  tampilProses(d);
  if (!aktif(d.proses.status) || ($("polProyek").hidden && d.citra_lengkap)) panelPolProyek(d);
  else if (!$("polProyek").hidden) aturTombolPol();
  $("lg").textContent = (await api(`/api/proyek/${id}/log`)).log.split("\n").slice(-60).join("\n");
  if (aktif(d.proses.status)) S.poll = setTimeout(() => pantau(id), 2500);
  else {
    isiDaftar();
    $("c6").hidden = !(d.ada_hasil && d.tahun.length >= 2);
    if (!$("c6").hidden) await muatProyeksiAman(id, !S.prForm);
    if (d.ada_hasil) tampilHasil(d);
    await aktifkanValidasi(d);
  }
}

// Kartu 7 (verifikasi lapangan) tersedia begitu proyek punya peta hasil klasifikasi
async function aktifkanValidasi(d) {
  $("c7").hidden = !d.ada_hasil;
  if (d.ada_hasil) await muatValidasi(d.id).catch(e => $("e7").textContent = e.message);
  else { VA.hasil = null; panelValidasi(); }
  langkah();
}

// -----------------------------------------------------------------------------
// Hasil: lapisan peta + panel bawah
// -----------------------------------------------------------------------------
// Lapisan peta. Kunci "pr:<...>" = lapisan proyeksi; nama tile-nya bergantung pada skenario & algoritma terpilih.
const WARNA_BARU = ["#ff4d5a", "#ff9f1c", "#ffe14d", "#c58cff"];
const WARNA_HAMBAT = {mutlak: "#a3aebb", kp2b: "#2ec4a6", lbs: "#c9ef6b"};
// Lapisan skenario LP2B: LP2B unggahan, atau KP2B RTRW pada proyek lama / tanpa LP2B. Kolom lama di_KP2B_* tetap dibaca.
const LB = () => S.prData?.proyeksi?.label_lp2b || "KP2B";
const vLP = (x, awal) => x[awal + "LP2B_ha"] ?? x[awal + "KP2B_ha"];
const jumlahLP = rows => rows.reduce((s, r) => s + (vLP(r, "di_") || 0), 0);
const LEGENDA = {
  kelas: () => ["Kelas (arahkan kursor untuk definisi)", KODE.map(k => `<div class="it" data-tip="<b>${k}. ${KELAS[k]}</b><br>${DEFINISI[k]}">${sw(k)}${k}. ${KELAS[k]}</div>`).join("")],
  ubah: () => ["Perubahan (warna menunjukkan kelas tujuan)", KODE.map(k => `<div class="it">${sw(k)}→ ${KELAS[k]}</div>`).join("")],
  conf: () => ["Confidence (nilai ≥ 80 tidak ditampilkan)", `<div class="ramp"></div><div class="it" style="justify-content:space-between"><span>0 (rendah)</span><span>80</span></div>`],
  citra: () => ["Citra", `<div class="hint">Komposit warna asli (merah, hijau, biru).</div>`],
  prkelas: () => [`Proyeksi kelas · ${NAMA_SK[S.prSel.sk] || S.prSel.sk}`, LEGENDA.kelas()[1]],
  baru: () => { const P = S.prData.proyeksi; return [`Lahan terbangun baru · ${NAMA_SK[S.prSel.sk] || S.prSel.sk}`,
    `<div class="it"><i class="sw" style="background:#c4ccd6;opacity:.6"></i>Terbangun ${P.tahun_akhir} (peta)</div>` +
    P.tahun.map((t, i) => `<div class="it"><i class="sw" style="background:${WARNA_BARU[Math.min(i, 3)]}"></i>Menjadi terbangun ${P.tahun[i - 1] || P.tahun_akhir}–${t}</div>`).join("")]; },
  sesuai: () => ["Kesesuaian menjadi lahan terbangun", `<div class="ramp" style="background:linear-gradient(90deg,#1b0c41,#781c6d,#cf4446,#ed6925,#fbb61a,#fcffa4)"></div>
    <div class="it" style="justify-content:space-between"><span>rendah</span><span>tinggi</span></div>
    <div class="hint">Peluang relatif dari model (${esc(NAMA_ALG[S.prSel.alg])}) untuk Vegetasi Tertutup dan Kelas 4 pada kondisi ${S.prData.proyeksi.tahun_awal}. Yang dipakai hanya urutannya, bukan nilai mutlaknya.</div>`],
  hambat: () => ["Penghambat", `<div class="it"><i class="sw" style="background:${WARNA_HAMBAT.mutlak}"></i>Penghambat mutlak (semua skenario)</div>` +
    (S.prData.proyeksi.ada_kp2b ? `<div class="it"><i class="sw" style="background:${WARNA_HAMBAT.kp2b}"></i>${LB()} (skenario LP2B dilindungi)</div>` : "") +
    `<div class="hint">Rincian luas pada tab Proyeksi, bagian Faktor dan penghambat.</div>`],
};
function daftarLapisan(d) {
  const th = d.tahun.filter(t => d.peta[t]);
  const kl = [...th.map(t => [`klasifikasi_${t}`, `${t}`, "kelas"]),
    ...(th.length > 1 ? [["perubahan", `Perubahan ${th[0]}→${th[th.length - 1]}`, "ubah"]] : []),
    ...th.map(t => [`confidence_${t}`, `Confidence ${t}`, "conf"]),
    ...d.tahun.map(t => [`citra_${t}`, `Citra ${t}`, "citra"])];
  const P = S.prData?.proyeksi;
  const pr = P ? [...P.tahun.map(t => [`pr:${t}`, `${t}`, "prkelas"]), ["pr:baru", "Terbangun baru", "baru"],
    ["pr:sesuai", "Kesesuaian", "sesuai"], ["pr:hambat", "Penghambat", "hambat"]] : [];
  return {kl, pr};
}
function idTile(kunci) {
  if (!kunci.startsWith("pr:")) return kunci;
  const {alg, sk} = S.prSel, k = kunci.slice(3);
  return k === "baru" ? `baru_${alg}_${sk}` : k === "sesuai" ? `kesesuaian_${alg}` : k === "hambat" ? "penghambat" : `proyeksi_${alg}_${sk}_${k}`;
}
function setLapisan(kunci) {
  const d = S.proyek, {kl, pr} = daftarLapisan(d), l = [...kl, ...pr].find(x => x[0] === kunci);
  if (!l) return;
  S.lapAktif = kunci;
  if (lyHasil) map.removeLayer(lyHasil);
  lyHasil = L.tileLayer(`/tile/${d.id}/${idTile(kunci)}/{z}/{x}/{y}.png`, {maxZoom: 19, maxNativeZoom: 18, opacity: +$("op").value}).addTo(map);
  lyAoi?.bringToFront?.();
  const [j, isi] = LEGENDA[l[2]]();
  $("lgJudul").textContent = j; $("lgItems").innerHTML = isi;
  document.querySelectorAll("#lyBtns button").forEach(b => b.classList.toggle("on", b.dataset.l === kunci));
}
function gambarTombolLapisan() {
  const {kl, pr} = daftarLapisan(S.proyek);
  const tb = L => L.map(l => `<button data-l="${l[0]}">${esc(l[1])}</button>`).join("");
  $("lyBtns").innerHTML = `<div class="ly">${tb(kl)}</div>` + (pr.length ? `<div class="ly-judul">Proyeksi</div><div class="ly">${tb(pr)}</div>` : "");
  document.querySelectorAll("#lyBtns button").forEach(b => b.onclick = () => setLapisan(b.dataset.l));
  $("lyProy").hidden = !pr.length;
  if (pr.length) {
    const P = S.prData.proyeksi;
    $("selSk").innerHTML = P.skenario.map(s => `<option value="${s}">${esc(NAMA_SK[s] || s)}</option>`).join("");
    $("selAlg").innerHTML = P.algoritma.map(a => `<option value="${a}">${esc(NAMA_ALG[a])}</option>`).join("");
    $("selSk").value = S.prSel.sk; $("selAlg").value = S.prSel.alg; $("selAlg").hidden = P.algoritma.length < 2;
  }
  document.querySelectorAll("#lyBtns button").forEach(b => b.classList.toggle("on", b.dataset.l === S.lapAktif));
}

async function tampilHasil(d) {
  const th = d.tahun.filter(t => d.peta[t]);
  gambarTombolLapisan();
  $("legend").classList.add("show");
  setLapisan(S.lapAktif && [...daftarLapisan(d).kl, ...daftarLapisan(d).pr].some(l => l[0] === S.lapAktif) ? S.lapAktif : `klasifikasi_${th[th.length - 1]}`);
  const [s, a, wc] = await Promise.all([api(`/api/proyek/${d.id}/statistik`), api(`/api/proyek/${d.id}/akurasi`),
    api(`/api/proyek/${d.id}/kesesuaian`).catch(() => null)]);
  panelRingkasan(d, s, a, wc); panelAkurasi(a, wc); panelLuas(s); panelPerubahan(s); panelQC(d); panelProyeksi();
  $("dock").classList.add("show");
}
$("op").oninput = () => lyHasil?.setOpacity(+$("op").value);
document.querySelectorAll("#dock nav [data-p]").forEach(b => b.onclick = () => {
  document.querySelectorAll("#dock .pane").forEach(p => p.hidden = p.id !== b.dataset.p);
  document.querySelectorAll("#dock nav [data-p]").forEach(x => x.classList.toggle("on", x === b));
  $("dock").classList.remove("lipat"); $("bLipat").textContent = "▾";
});
$("bLipat").onclick = () => { const l = $("dock").classList.toggle("lipat"); $("bLipat").textContent = l ? "▴" : "▾"; };
// Panel kiri (langkah) & kanan (lapisan/legenda) bisa diciutkan; pilihan diingat di browser ini
function aturPanel(sisi, ciut) {
  document.body.classList.toggle(`${sisi}-ciut`, ciut);
  const b = $(sisi === "kiri" ? "pgKiri" : "pgKanan"), nama = sisi === "kiri" ? "panel langkah" : "panel lapisan";
  b.textContent = (sisi === "kiri") === ciut ? "›" : "‹";
  b.title = (ciut ? "Tampilkan " : "Ciutkan ") + nama;
  try { localStorage.setItem(`bhumi_${sisi}_ciut`, ciut ? "1" : ""); } catch (e) { /* tanpa storage */ }
  setTimeout(() => map.invalidateSize(), 50);
}
["kiri", "kanan"].forEach(s => {
  $(s === "kiri" ? "pgKiri" : "pgKanan").onclick = () => aturPanel(s, !document.body.classList.contains(`${s}-ciut`));
  let ciut = false; try { ciut = localStorage.getItem(`bhumi_${s}_ciut`) === "1"; } catch (e) { /* tanpa storage */ }
  aturPanel(s, ciut);
});
map.on("click", async e => {
  if (!S.proyek?.ada_hasil) return;
  const v = await api(`/api/proyek/${S.proyek.id}/titik?lon=${e.latlng.lng}&lat=${e.latlng.lat}`);
  const T = v.tahun || v, P = v.proyeksi;
  const b = Object.entries(T).map(([t, r]) => `<tr><td>${t}</td><td>${r.kelas ? sw(r.kelas) + " " + esc(r.nama_kelas) : "–"}</td><td>${r.confidence ?? "–"}</td></tr>`).join("");
  let pr = "";
  if (b && P && Object.keys(P.skenario).length) {
    pr = `<div style="margin-top:6px"><b>Proyeksi</b> <span class="hint">(${esc(NAMA_ALG[P.algoritma])})</span></div><table>` +
      Object.entries(P.skenario).map(([sk, th]) => `<tr><td>${esc(NAMA_SK[sk] || sk)}</td><td>${th ? `${sw(2)} jadi terbangun ${th}` : "tidak berubah"}</td></tr>`).join("") +
      (P.kesesuaian != null ? `<tr><td>Kesesuaian</td><td>${P.kesesuaian} dari 100</td></tr>` : "") +
      (P.penghambat?.length ? `<tr><td>Penghambat</td><td>${esc(P.penghambat.join(", "))}</td></tr>` : "") + `</table>`;
  }
  L.popup().setLatLng(e.latlng).setContent(b ? `<table><tr><th>Tahun</th><th>Kelas</th><th>Conf.</th></tr>${b}</table>${pr}` : "Titik berada di luar wilayah kajian.").openOn(map);
});

function pilTahun(T, aktif, fn) {
  const id = "pl" + Math.random().toString(36).slice(2, 7);
  setTimeout(() => document.querySelectorAll(`#${id} button`).forEach(b => b.onclick = () => {
    document.querySelectorAll(`#${id} button`).forEach(x => x.classList.toggle("on", x === b)); fn(b.dataset.t);
  }));
  return `<span class="pil" id="${id}">${T.map(t => `<button data-t="${t}" class="${t == aktif ? "on" : ""}">${t}</button>`).join("")}</span>`;
}
function daftarQC(qc) {
  if (!qc?.length) return `<ul class="qc"><li><span class="ikon baik">✓</span><div><div class="tg">Baik</div>Tidak terdapat peringatan.</div></li></ul>`;
  const ik = {info: "i", peringatan: "!", kritis: "×"}, ur = {kritis: 0, peringatan: 1, info: 2};
  return `<ul class="qc">${[...qc].sort((a, b) => ur[a.tingkat] - ur[b.tingkat]).map(q =>
    `<li><span class="ikon ${q.tingkat}">${ik[q.tingkat]}</span><div><div class="tg">${q.tingkat}</div>${esc(q.pesan)}</div></li>`).join("")}</ul>`;
}

function panelRingkasan(d, s, a, wc) {
  const T = s.tahun.map(String), t0 = T[0], t1 = T[T.length - 1];
  const luas = KODE.map(k => { const v = s.luas[t1][k], dl = v - s.luas[t0][k];
    return `<div class="kpi"><div class="l">${sw(k)}${KELAS[k]}</div><b>${ha(v)}</b>
      <div class="d">${fmt(100 * v / s.total[t1], 1)}% wilayah ${t1}${t0 !== t1 ? ` · ${dl >= 0 ? "+" : "−"}${fmt(Math.abs(dl))} ha dibanding ${t0}` : ""}</div></div>`; }).join("");
  const akr = a ? Object.entries(a).map(([th, x]) => `<div class="kpi"><div class="l">Akurasi ${th}</div><b>${fmt(x.ringkasan["OA_mayoritas_%"], 1)}%</b>
      <div class="d">Kappa ${fmt(x.ringkasan.Kappa_mayoritas, 2)} · CI95 ${ci(x.ringkasan.OA_mayoritas_CI95)} · ${fmt(x.ringkasan.n_poligon)} poligon uji</div></div>`).join("")
    : wcAda(wc) ? Object.entries(wc.tahun).map(([th, x]) => `<div class="kpi perkiraan"><div class="l">Perkiraan kesesuaian ${th} <span class="tag-k">belum terverifikasi</span></div>
        <b>${fmt(x.kesesuaian_pct, 1)}%</b><div class="d">sama dengan ESA WorldCover ${x.tahun_worldcover} (${fmt(x.kesesuaian_kelas_3_4_digabung_pct, 1)}% bila kelas 3 dan 4 digabung); bukan akurasi. Unggah poligon uji untuk akurasi terukur.</div></div>`).join("")
    : `<div class="kpi"><div class="l">Akurasi</div><b>–</b><div class="d">poligon uji belum tersedia</div></div>`;
  const nq = (d.qc || []).filter(q => q.tingkat !== "info").length;
  $("pK").innerHTML = `<div class="kpis">${luas}</div><div class="kpis" style="margin-top:10px">${akr}
    <div class="kpi"><div class="l">Pemeriksaan mutu otomatis</div><b>${nq ? nq + " peringatan" : "Baik"}</b><div class="d">rincian pada tab Pemeriksaan mutu</div></div></div>
    <div class="hint">Metode: ${d.metode === "gabungan" ? "gabungan (sampel konsensus Dynamic World dan LBS ditambah poligon latih); akurasi dihitung hanya dari poligon uji yang tidak digunakan untuk melatih model" : `konsensus (Dynamic World${d.lbs ? " dan LBS" : ""}); poligon uji tidak tersedia`}.</div>`;
}

const wcAda = wc => wc && wc.tahun && Object.keys(wc.tahun).length;
function htmlKesesuaian(wc, adaAkurasi) {
  if (!wcAda(wc)) return wc?.galat ? `<div class="hint" style="margin-top:14px">Perkiraan kesesuaian dengan ESA WorldCover tidak tersedia: ${esc(wc.galat)}</div>` : "";
  const T = Object.keys(wc.tahun);
  const isi = T.map(t => { const x = wc.tahun[t];
    const baris = x.per_kelas.map(r => `<tr><td>${sw(r.kode)} ${KELAS[r.kode]}</td><td>${fmt(r.porsi_peta_pct, 1)}</td><td>${fmt(r.porsi_worldcover_pct, 1)}</td>
      <td>${r.sama_menurut_peta_pct == null ? "–" : fmt(r.sama_menurut_peta_pct, 1)}</td><td>${r.sama_menurut_worldcover_pct == null ? "–" : fmt(r.sama_menurut_worldcover_pct, 1)}</td></tr>`).join("");
    return `<div class="kpis">
        <div class="kpi perkiraan"><div class="l">Kesesuaian ${t} <span class="tag-k">perkiraan</span></div><b>${fmt(x.kesesuaian_pct, 1)}%</b><div class="d">dengan ESA WorldCover ${x.tahun_worldcover}${x.selisih_tahun ? ` (selisih ${x.selisih_tahun} tahun)` : ""}</div></div>
        <div class="kpi perkiraan"><div class="l">Kelas 3 dan 4 digabung</div><b>${fmt(x.kesesuaian_kelas_3_4_digabung_pct, 1)}%</b><div class="d">mengabaikan beda definisi kebun campur dan pekarangan</div></div>
        <div class="kpi perkiraan"><div class="l">Kappa terhadap WorldCover</div><b>${x.kappa == null ? "–" : fmt(x.kappa, 2)}</b><div class="d">${fmt(x.n_piksel)} piksel dibandingkan</div></div></div>
      <table style="margin-top:8px"><tr><th>Kelas</th><th>Porsi di peta (%)</th><th>Porsi di WorldCover (%)</th><th>Peta → sama dengan WorldCover (%)</th><th>WorldCover → sama dengan peta (%)</th></tr>${baris}</table>`; });
  const pil = T.length > 1 ? `<span class="pil">${T.map((t, i) => `<button class="${i === T.length - 1 ? "on" : ""}" data-wcpil="${t}">${t}</button>`).join("")}</span>` : "";
  return `<div style="margin-top:${adaAkurasi ? 22 : 0}px"><b>Perkiraan kesesuaian dengan ESA WorldCover</b>${pil} <span class="tag-k">belum terverifikasi</span>
    <div class="hint">Angka ini <b>bukan akurasi</b>: menunjukkan seberapa sama peta dengan peta global ESA WorldCover 10 m, yang juga memiliki kesalahan (akurasi global ±75%). WorldCover memasukkan pekarangan dan kebun campur berpohon ke kelas pohon, sedangkan BhumiLens memasukkannya ke kelas 4, sehingga kesesuaian kelas 3 dan 4 cenderung lebih rendah dari kenyataan. Akurasi terukur hanya diperoleh dari poligon uji.</div>
    ${wc.catatan ? `<div class="hint"><b>${esc(wc.catatan)}</b></div>` : ""}
    ${T.map((t, i) => `<div class="wc-th" data-wc="${t}"${i === T.length - 1 ? "" : " hidden"}>${isi[i]}</div>`).join("")}</div>`;
}
function pasangPilWc() {
  document.querySelectorAll("[data-wcpil]").forEach(b => b.onclick = () => {
    document.querySelectorAll("[data-wcpil]").forEach(x => x.classList.toggle("on", x === b));
    document.querySelectorAll("[data-wc]").forEach(x => x.hidden = x.dataset.wc !== b.dataset.wcpil);
  });
}
function panelAkurasi(a, wc) {
  if (!a) { $("pA").innerHTML = `<div class="kosong">Akurasi terukur belum tersedia karena proyek ini tidak memiliki poligon uji. Tambahkan poligon digitasi di langkah 4 untuk mengukurnya.</div>`
      + htmlKesesuaian(wc, false) + tautanTitikUji(); pasangPilWc(); muatTitikUji(); return; }
  const T = Object.keys(a);
  const gambar = t => {
    const x = a[t], R = x.ringkasan, M = x.matriks, mx = Math.max(...M.flat()) || 1;
    const pu = x.kelas.map(r => `<tr><td>${sw(r.kode)} ${KELAS[r.kode]}</td><td>${r.n}</td><td>${fmt(r.PA, 1)}</td><td>${fmt(r.UA, 1)}</td></tr>`).join("");
    const cm = M.map((r, i) => `<tr><td>${sw(KODE[i])} ${KELAS[KODE[i]]}</td>${r.map((v, j) => {
      const bg = i === j ? `rgba(46,196,166,${(.12 + .5 * v / mx).toFixed(2)})` : v > 0 ? `rgba(239,111,108,${(.15 + .55 * v / mx).toFixed(2)})` : "transparent";
      return `<td class="hm" style="background:${bg}" data-tip="Acuan ${KELAS[KODE[i]]}<br>Peta ${KELAS[KODE[j]]}<br><b>${fmt(v)} poligon</b>">${fmt(v)}</td>`; }).join("")}</tr>`).join("");
    $("akrIsi").innerHTML = `<div class="kpis">
        <div class="kpi"><div class="l">Overall Accuracy ${t}</div><b>${fmt(R["OA_mayoritas_%"], 1)}%</b><div class="d">CI95 ${ci(R.OA_mayoritas_CI95)}</div></div>
        <div class="kpi"><div class="l">Kappa</div><b>${fmt(R.Kappa_mayoritas, 2)}</b><div class="d">${R.Kappa_mayoritas >= .8 ? "≥ 0,80 (target tercapai)" : "< 0,80 (di bawah target)"}</div></div>
        <div class="kpi"><div class="l">Poligon uji</div><b>${fmt(R.n_poligon)}</b><div class="d">tidak digunakan untuk melatih model</div></div></div>
      <div class="dua"><div><h5>Per kelas (%)</h5><table><tr><th>Kelas</th><th>n</th><th>Producer's</th><th>User's</th></tr>${pu}</table>
          <div class="hint">Producer's Accuracy rendah berarti kelas tersebut sering tidak terpetakan; User's Accuracy rendah berarti peta sering keliru menetapkan kelas tersebut.</div></div>
        <div><h5>Confusion matrix (jumlah poligon)</h5><table><tr><th>Acuan ↓ / Peta →</th>${KODE.map(k => `<th>${sw(k)}</th>`).join("")}</tr>${cm}</table>
          <div class="hint">Sel diagonal (hijau) menunjukkan klasifikasi benar; sel lain (merah) menunjukkan kesalahan klasifikasi.</div></div></div>`;
  };
  $("pA").innerHTML = `<div><b>Akurasi peta</b>${pilTahun(T, T[T.length - 1], gambar)}
    <span class="hint"> · bersifat indikatif karena poligon uji bukan sampel acak (tanpa koreksi luas)</span></div><div id="akrIsi" style="margin-top:10px"></div>`
    + htmlKesesuaian(wc, true) + tautanTitikUji();
  gambar(T[T.length - 1]); pasangPilWc(); muatTitikUji();
}

// Titik uji acak (akurasi resmi berbobot luas): langkah 7 bagian A -> dilabeli dari citra -> dihitung di bagian yang sama
const TU = {info: null};
function tautanTitikUji() {
  return `<div class="hint" style="margin-top:16px">Ingin akurasi resmi berbobot luas? <a class="lk" style="color:var(--ac)" onclick="keTitikUji()">Buat titik uji acak di langkah 7 →</a></div>`;
}
function keTitikUji() { buka("c7"); const d = $("tuDet"); if (d) { d.open = true; d.scrollIntoView({behavior: "smooth", block: "start"}); } }
async function muatTitikUji() {
  if (!S.proyek) return;
  const id = S.proyek.id;
  try { TU.info = await api(`/api/proyek/${id}/titik_uji`); } catch (e) { return; }
  if (S.proyek?.id === id) gambarTitikUji();
}
function gambarTitikUji() {
  const box = $("tuBox");
  const r = TU.info || {tahun: []}, H = r.hasil, A = H?.atur || {}, id = S.proyek.id, buka_ = $("tuDet")?.open;
  const un = f => `<a href="/unduh/${id}/titik_uji_akurasi/${f}" download>${esc(f)}</a>`;
  const kecil = "width:90px;display:inline-block";
  box.innerHTML = `<details id="tuDet"${buka_ ? " open" : ""}><summary><b>A. Titik uji acak dari citra (tanpa ke lapangan)</b>${H ? ` <span class="hint">· ${fmt(H.n)} titik, peta ${H.atur.tahun}</span>` : ""}</summary>
    <div class="hint" style="margin-top:4px"><span>Poligon uji cenderung digambar di lokasi yang mudah, sehingga akurasinya bersifat indikatif.</span> <span>Untuk angka resmi, buat titik acak per kelas peta, minta pelabel menentukan kelas sebenarnya dari citra resolusi tinggi tanpa melihat peta, lalu hitung akurasi berbobot luas (Olofsson dkk. 2014).</span></div>
    <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:flex-end;margin-top:6px">
      <div><label>Peta</label><select id="tuT" style="${kecil}">${r.tahun.map(t => `<option${t === (A.tahun || r.tahun[r.tahun.length - 1]) ? " selected" : ""}>${t}</option>`).join("")}</select></div>
      <div><label>Titik per kelas</label><input id="tuN" type="number" min="1" max="1000" value="${A.titik_per_kelas || 50}" style="${kecil}"></div>
      <div><label>Jarak min. (m)</label><input id="tuJ" type="number" min="0" step="10" value="${A.jarak_min_m ?? 100}" style="${kecil}"></div>
      <div><label>Angka pengacak</label><input id="tuA" type="number" value="${A.acak || 42}" style="${kecil}"></div>
      <button id="bTU" class="ghost kecil">${H ? "Buat ulang titik uji" : "Buat titik uji"}</button></div>
    <div id="tuMsg" class="hint"></div>
    ${H ? `<div class="info">✓ ${fmt(H.n)} titik dari peta ${H.atur.tahun}</div>
      <table style="max-width:520px;margin-top:6px"><tr><th>Kelas peta</th><th>Luas (ha)</th><th>Titik</th><th>1 titik mewakili (ha)</th></tr>${H.rekap.map(x =>
        `<tr><td>${sw(x.kelas)} ${KELAS[x.kelas]}</td><td>${fmt(x.luas_ha)}</td><td>${x.titik}</td><td>${fmt(x.ha_per_titik, 1)}</td></tr>`).join("")}</table>
      <ol class="hint" style="margin-top:8px">
        <li><b>Untuk pelabel</b> (tanpa kelas peta): ${un("titik_uji.kml")} (buka di Google Earth Pro) dan ${un("isian_pelabel.xlsx")}. Pelabel mengisi kolom <code>kelas_acuan</code> (1–4, 0 = tidak dapat ditentukan).</li>
        <li><b>Untuk analis saja</b>: ${un("kunci_titik_uji.xlsx")} (kelas peta dan bobot luas; jangan dibagikan ke pelabel).</li>
        <li>Setelah dilabeli, unggah isian yang sudah diisi di bawah ini lalu klik Hitung akurasi. Kunci titik uji dipakai otomatis sebagai bobot luas.</li></ol>
      <label>Isian pelabel yang sudah diisi (.xlsx)</label><input type="file" id="fTU" accept=".xlsx,.xls,.csv">
      <button id="bTUHitung" style="margin-top:8px">Hitung akurasi</button>
      <div class="hint">Hasil tampil di tab Verifikasi lapangan dan menggantikan hasil hitungan sebelumnya (termasuk hasil verifikasi lapangan); berkas lapangan dapat diunggah lagi di bagian C bila diperlukan.</div>
      <div id="tuHMsg" class="hint"></div>` : ""}</details>`;
  $("bTU").onclick = buatTitikUji;
  if ($("bTUHitung")) $("bTUHitung").onclick = hitungTitikUji;
}
async function buatTitikUji() {
  const body = {tahun: +$("tuT").value, titik_per_kelas: +$("tuN").value, jarak_min_m: +$("tuJ").value, acak: +$("tuA").value};
  $("tuMsg").textContent = "Mengundi titik…"; $("bTU").disabled = true;
  try { TU.info = await api(`/api/proyek/${S.proyek.id}/titik_uji`, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)}); gambarTitikUji(); }
  catch (e) { $("tuMsg").textContent = e.message; $("bTU").disabled = false; }
}

async function hitungTitikUji() {
  const f = $("fTU").files[0];
  if (!f) return ($("tuHMsg").textContent = "Pilih berkas isian pelabel terlebih dahulu.");
  $("bTUHitung").disabled = true;
  try {
    const up = await unggahFile(f, p => $("tuHMsg").textContent = `Mengunggah… ${p}%`, "lapangan");
    $("tuHMsg").textContent = "Menghitung…";
    const r = await api(`/api/proyek/${S.proyek.id}/titik_uji/hitung`, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({tabel: up.token})});
    VA.info = r; VA.hasil = {...r.hasil, peta_kunci: `klasifikasi_${TU.info.hasil.atur.tahun}`, proyeksi_kunci: "", posisi: "desain", batas_m: 5};
    VA.berkas = {};
    for (const [k, v] of Object.entries(r.berkas || {})) VA.berkas[k] = {tetap: true, nama: v.nama, info: v.info};
    formValidasi(); panelValidasi(); bukaTab("pV"); tampilTitikValidasi(true);
    $("tuHMsg").textContent = `Selesai: ${fmt(r.hasil.n_dipakai)} titik dihitung. Lihat tab Verifikasi lapangan.`;
  } catch (e) { $("tuHMsg").textContent = e.message; }
  $("bTUHitung").disabled = false;
}

function panelLuas(s) {
  const T = s.tahun.map(String), mx = Math.max(...T.flatMap(t => KODE.map(k => s.luas[t][k])));
  const bar = KODE.map(k => `<div class="b"><div class="nm">${sw(k)}${KELAS[k]}</div><div class="t">${T.map((t, i) => {
    const v = s.luas[t][k], warna = i === T.length - 1 ? WARNA[k] : `color-mix(in srgb, ${WARNA[k]} 45%, #16212c)`;
    return `<i style="width:${75 * v / mx}%;background:${warna}" data-tip="<b>${KELAS[k]}</b><br>${t}: ${ha(v)}"><span>${t}: ${fmt(v)} ha</span></i>`; }).join("")}</div></div>`).join("");
  let wil = "";
  if (s.wilayah) wil = `<div style="margin-top:14px"><b>Komposisi per wilayah</b><span id="plW"></span>
    <div class="leg">${KODE.map(k => `<span>${sw(k)}${KELAS[k]}</span>`).join("")}</div><div class="bars" id="wilBar"></div><div id="wilTab" style="margin-top:8px"></div></div>`;
  $("pL").innerHTML = `<div class="leg"><span>Batang pudar: ${T.slice(0, -1).join(", ") || "–"}</span><span>Batang pekat: ${T[T.length - 1]}</span></div><div class="bars">${bar}</div>${wil}`;
  if (s.wilayah) {
    const g = t => {
      const W = Object.entries(s.wilayah);
      $("wilBar").innerHTML = W.map(([w, x]) => { const tot = KODE.reduce((a, k) => a + x[t][k], 0) || 1;
        return `<div class="b"><div class="nm">${esc(w)}</div><div class="stack">${KODE.map(k => x[t][k] > 0 ? `<span style="width:${100 * x[t][k] / tot}%;background:${WARNA[k]}"
          data-tip="<b>${esc(w)}</b> ${t}<br>${KELAS[k]}: ${ha(x[t][k])} (${fmt(100 * x[t][k] / tot, 1)}%)"></span>` : "").join("")}</div></div>`; }).join("");
      $("wilTab").innerHTML = `<table><tr><th>Wilayah (${t}, ha)</th>${KODE.map(k => `<th>${KELAS[k]}</th>`).join("")}</tr>${W.map(([w, x]) =>
        `<tr><td>${esc(w)}</td>${KODE.map(k => `<td>${fmt(x[t][k])}</td>`).join("")}</tr>`).join("")}</table>`;
    };
    $("plW").outerHTML = pilTahun(T, T[T.length - 1], g); g(T[T.length - 1]);
  }
}

function panelPerubahan(s) {
  if (!s.perubahan) { $("pP").innerHTML = `<div class="kosong">Analisis perubahan memerlukan sekurang-kurangnya dua tahun.</div>`; return; }
  const T = s.tahun.map(String), t0 = T[0], t1 = T[T.length - 1];
  const dl = KODE.map(k => s.luas[t1][k] - s.luas[t0][k]), mx = Math.max(...dl.map(Math.abs)) || 1;
  const neto = KODE.map((k, i) => { const w = 90 * Math.abs(dl[i]) / mx, lb = `${dl[i] >= 0 ? "+" : "−"}${fmt(Math.abs(dl[i]))} ha`;
    const b = `<div class="b" style="width:${w}%;background:${WARNA[k]}" data-tip="<b>${KELAS[k]}</b><br>${t0}→${t1}: ${lb}"></div>`;
    return `<div class="dv"><div class="nm" style="display:flex;gap:6px;align-items:center">${sw(k)}${KELAS[k]}</div>
      <div class="ki">${dl[i] < 0 ? `<span class="lb">${lb}</span>${b}` : ""}</div><div class="ka">${dl[i] >= 0 ? b + `<span class="lb">${lb}</span>` : ""}</div></div>`; }).join("");
  const M = s.perubahan.matriks, off = M.flatMap((r, i) => r.filter((_, j) => i !== j)), mo = Math.max(...off) || 1;
  const ubah = off.reduce((a, b) => a + b, 0), tot = M.flat().reduce((a, b) => a + b, 0);
  const tab = `<table><tr><th>${t0} ↓ / ${t1} →</th>${KODE.map(k => `<th>${sw(k)}</th>`).join("")}<th>Total</th></tr>${M.map((r, i) =>
    `<tr><td>${sw(KODE[i])} ${KELAS[KODE[i]]}</td>${r.map((v, j) => `<td class="hm" style="background:${i === j ? "#22313f" : `rgba(57,135,229,${(.08 + .75 * Math.sqrt(v / mo)).toFixed(2)})`}"
      data-tip="${KELAS[KODE[i]]} → ${KELAS[KODE[j]]}<br><b>${ha(v)}</b>">${fmt(v)}</td>`).join("")}<td>${fmt(r.reduce((a, b) => a + b, 0))}</td></tr>`).join("")}</table>`;
  $("pP").innerHTML = `<div class="dua" style="margin-top:0"><div><h5>Perubahan neto ${t0} → ${t1}</h5>${neto}
      <div class="hint">Total area yang berubah kelas: ${ha(ubah)} (${fmt(100 * ubah / tot, 1)}% wilayah kajian).</div></div>
    <div><h5>Matriks perubahan (ha)</h5>${tab}<div class="hint">Baris menunjukkan kelas tahun ${t0} dan kolom menunjukkan kelas tahun ${t1}. Sel diagonal menunjukkan area yang tidak berubah.</div></div></div>`;
}

function panelQC(d) { $("pQ").innerHTML = daftarQC(d.qc); }

// -----------------------------------------------------------------------------
// Proyeksi (langkah 6): pengaturan, unggah RBI/RTRW, pemetaan RTRW, proses, panel hasil
// -----------------------------------------------------------------------------
const NAMA_SK = {BAU: "BAU (tren berlanjut)", LP2B_dilindungi: "LP2B dilindungi", LBS_dilindungi: "LBS dilindungi"};
const NAMA_ALG = {logistik: "Regresi logistik", ann: "ANN (MLP)"};
const KATEGORI = {lindung: "Lindung", kp2b: "KP2B", perkotaan: "Perkotaan"};
const SLOT = ["rbi", "rbi_proyeksi", "rtrw", "lp2b"];
const kunciAt = (k, v) => k + "\u0001" + v;
S.prSel = {alg: "logistik", sk: "BAU"}; S.prSub = "hasil";

async function muatProyeksi(id, isiForm) {
  const d = await api(`/api/proyek/${id}/proyeksi`);
  if (!S.proyek || S.proyek.id !== id) return;
  S.prData = d;
  if (d.proyeksi) {
    if (!d.proyeksi.skenario.includes(S.prSel.sk)) S.prSel.sk = "BAU";
    if (!d.proyeksi.algoritma.includes(S.prSel.alg)) S.prSel.alg = d.proyeksi.algoritma[0];
  }
  if (isiForm || !S.prForm) isiFormProyeksi(d);
  tampilProsesProy(d);
  if (aktif(d.proses?.status)) { clearTimeout(S.poll2); S.poll2 = setTimeout(() => pantauProy(id), 3000); }
}

// Gagal memuat proyeksi tidak boleh menggagalkan tampilan klasifikasi (mis. server versi lama belum dinyalakan ulang).
async function muatProyeksiAman(id, isiForm) {
  try { $("e6").textContent = ""; await muatProyeksi(id, isiForm); }
  catch (e) {
    S.prData = null;
    if (!S.prForm) isiFormProyeksi({pengaturan: {}});      // formulir tetap tampil (tahun, isian unggah)
    $("e6").textContent = "✕ Data proyeksi tidak dapat dimuat: " + e.message +
      (/tidak dikenal/.test(e.message) ? ". Server kemungkinan masih versi lama; jalankan ulang server dashboard." : "");
  }
}

function isiFormProyeksi(d) {
  const c = d.pengaturan || {}, T = S.proyek.tahun, id = S.proyek.id;
  S.prForm = {rbi: null, rbi_proyeksi: null, rtrw: null, lp2b: null, kol: null,
    aturan: {lindung: new Set(), kp2b: new Set(), perkotaan: new Set()}};
  $("prT0").innerHTML = T.slice(0, -1).map(t => `<option>${t}</option>`).join("");
  $("prT1").innerHTML = T.slice(1).map(t => `<option>${t}</option>`).join("");
  $("prT0").value = c.tahun_awal ?? T[T.length - 2]; $("prT1").value = c.tahun_akhir ?? T[T.length - 1];
  // Hanya dua tahun peta -> periode kalibrasi tidak bisa dipilih; tampilkan sebagai teks
  $("prPeriodePilih").hidden = T.length < 3;
  $("prPeriodeTetap").textContent = T.length < 3 ? `${T[0]} → ${T[1]} (proyek ini hanya memiliki dua tahun peta)` : "";
  $("prPeriodeTetap").hidden = T.length >= 3;
  isiLangkah(c.langkah || 2); $("prAnn").checked = (c.algoritma || []).includes("ann");
  $("prFk").value = c.faktor_koreksi ?? ""; $("prFkSumber").value = c.faktor_koreksi_sumber || "";
  SLOT.forEach(k => { if (c[k]) S.prForm[k] = {tetap: true, nama: String(c[k]).split(/[\\/]/).pop(), info: null}; });
  Object.keys(KATEGORI).forEach(j => (c.rtrw_aturan?.[j] || []).forEach(([a, b]) => S.prForm.aturan[j].add(kunciAt(a, b))));
  SLOT.forEach(gambarSlot); gambarAturan(); tahunProy(); ringkasProy();
  // isi berkas tersimpan (layer RBI, kolom RTRW) dibaca di latar; formulir tetap bisa dipakai
  SLOT.filter(k => S.prForm[k]).forEach(k => api(`/api/proyek/${id}/proyeksi/data?kunci=${k}`)
    .then(r => { const x = S.prForm?.[k]; if (x?.tetap && S.proyek?.id === id) { x.info = r.info; gambarSlot(k); if (k === "rtrw") gambarAturan(); ringkasProy(); } })
    .catch(e => { const x = S.prForm?.[k]; if (x) { x.galat = e.message; gambarSlot(k); } }));
}

function ketSlot(k, r) {
  if (r.galat) return "⚠ " + r.galat;
  if (!r.info) return "Memeriksa isi berkas…";
  if (k === "lp2b") return `${fmt(r.info.n)} poligon, ${fmt(r.info.luas_ha)} ha. Seluruh poligon dikunci pada skenario LP2B dilindungi.`;
  if (k === "rtrw") return `${fmt(r.info.n)} poligon dari ${r.info.lapisan?.length || 1} lapisan` +
    (r.info.lapisan?.length > 1 ? ` (${r.info.lapisan.join(", ")}, digabung)` : "") + `. Tandai nilai kawasan pada tabel di bawah.`;
  const d = r.info.dikenali, guna = [...new Set(Object.values(d).map(x => x.kegunaan))];
  const jl = d.JALAN_LN_25K?.jumlah, pm = d.PEMERINTAHAN_PT_25K?.jumlah;
  return `${Object.keys(d).length} layer dikenali (${guna.join("; ")}).` +
    (jl ? ` Jalan utama ${fmt(jl["jalan utama"])} ruas, jalan lokal ${fmt(jl["jalan lokal"])} ruas.` : "") +
    (pm ? ` Kantor pusat kabupaten/kota: ${fmt(pm["pusat kabupaten/kota"])}.` : "") +
    (r.info.tidak_ada.length ? ` Tidak ditemukan: ${r.info.tidak_ada.join(", ")}.` : "") +
    (r.info.peringatan?.length ? " ⚠ " + r.info.peringatan.join(" ") : "");
}
function gambarSlot(k) {
  const el = $("prSlot_" + k), r = S.prForm[k];
  const isian = `<input type="file" accept=".zip,.gpkg,.geojson,.json"${r ? " hidden" : ""}><div class="info"></div>`;
  if (!r) {
    el.innerHTML = isian;
    pasangUnggah(k, el);
    return;
  }
  el.innerHTML = `<div class="ada"><span>✓ ${esc(r.nama)}${r.tetap ? " (tersimpan di proyek)" : ""}<br><small class="hint">${esc(ketSlot(k, r))}</small></span>
    <button class="ghost kecil" data-a="ganti" title="Unggah berkas lain sebagai pengganti">Ganti</button>
    <button class="ghost kecil" data-a="hapus" title="Hapus dari pengaturan proyeksi">✕</button></div>${isian}`;
  pasangUnggah(k, el);
  el.querySelector("[data-a=ganti]").onclick = () => el.querySelector("input[type=file]").click();
  el.querySelector("[data-a=hapus]").onclick = () => {
    S.prForm[k] = null;
    if (k === "rtrw") { Object.values(S.prForm.aturan).forEach(s => s.clear()); gambarAturan(); }
    gambarSlot(k); ringkasProy();
  };
}
// Unggah berkas ke isian (baru, atau mengganti berkas yang tersimpan); pratinjau dibaca server.
function pasangUnggah(k, el) {
  const inp = el.querySelector("input[type=file]"), info = el.querySelector(".info");
  inp.onchange = async () => {
    const f = inp.files[0]; if (!f) return;
    info.className = "info"; $("e6").textContent = "";
    try {
      const u = await unggahFile(f, p => info.textContent = p < 100 ? `Mengunggah… ${p}% (${fmt(f.size / 1048576, 0)} MB)` : "Memeriksa isi berkas…", k === "rtrw" || k === "lp2b" ? k : "rbi");
      S.prForm[k] = {token: u.token, nama: u.nama, info: u.info};
      if (k === "rtrw") {                                   // saran otomatis dari nama kawasan
        Object.entries(S.prForm.aturan).forEach(([j, s]) => { s.clear(); (u.info.saran[j] || []).forEach(([a, b]) => s.add(kunciAt(a, b))); });
        S.prForm.kol = null; gambarAturan();
      }
      gambarSlot(k); ringkasProy();
    } catch (e) { info.className = "err"; info.textContent = e.message; inp.value = ""; }
  };
}

// Pemetaan RTRW: satu kolom ditampilkan; pilihan pada semua kolom digabung (poligon cocok bila memenuhi salah satu).
function gambarAturan() {
  const r = S.prForm.rtrw, el = $("prAturan");
  if (!r?.info?.kolom) { el.hidden = true; el.innerHTML = ""; return; }
  el.hidden = false;
  const K = r.info.kolom, A = S.prForm.aturan;
  if (!K.some(x => x.nama === S.prForm.kol)) {
    const skor = n => Object.values(A).reduce((s, set) => s + [...set].filter(x => x.startsWith(n + "\u0001")).length, 0);
    S.prForm.kol = (K.find(x => x.nama.toUpperCase() === "NAMOBJ") || [...K].sort((a, b) => skor(b.nama) - skor(a.nama))[0]).nama;
  }
  const kol = K.find(x => x.nama === S.prForm.kol);
  el.innerHTML = `<label>Kolom RTRW yang ditampilkan</label><select id="prKol">${K.map(x => `<option ${x.nama === kol.nama ? "selected" : ""}>${esc(x.nama)}</option>`).join("")}</select>
    <div class="aturan-wrap"><table class="aturan"><tr><th>Nilai</th><th>Poligon</th>${Object.values(KATEGORI).map(n => `<th>${n}</th>`).join("")}</tr>
    ${kol.nilai.map(([v, n], i) => `<tr><td>${esc(v)}</td><td class="n">${fmt(n)}</td>${Object.keys(KATEGORI).map(j =>
      `<td><input type="checkbox" data-j="${j}" data-i="${i}" ${A[j].has(kunciAt(kol.nama, v)) ? "checked" : ""}></td>`).join("")}</tr>`).join("")}</table></div>
    <div class="hint">Centang awal adalah saran otomatis berdasarkan nama kawasan; periksa dan sesuaikan. <b>Lindung</b> menjadi penghambat mutlak, <b>KP2B</b> dikunci pada skenario LP2B dilindungi bila LP2B tidak diunggah, dan <b>Perkotaan</b> menentukan lebar sempadan sungai (10–15 m, di luar perkotaan 50 m).</div>
    <div id="prAturanRingkas" class="ringkas"></div>`;
  $("prKol").onchange = e => { S.prForm.kol = e.target.value; gambarAturan(); };
  el.querySelectorAll("input[type=checkbox]").forEach(cb => cb.onchange = () => {
    const s = A[cb.dataset.j], kv = kunciAt(kol.nama, kol.nilai[+cb.dataset.i][0]);
    cb.checked ? s.add(kv) : s.delete(kv); ringkasAturan(); ringkasProy();
  });
  ringkasAturan();
}
function ringkasAturan() {
  const A = S.prForm.aturan;
  $("prAturanRingkas").innerHTML = Object.entries(KATEGORI).map(([j, nm]) => `<div><span>${nm} (${A[j].size})</span><span class="terpilih">${
    [...A[j]].map(x => `<span>${esc(x.replace("\u0001", " = "))}</span>`).join("") || "belum ada"}</span></div>`).join("");
}

// "Proyeksi sampai tahun": nilai = jumlah langkah; satu langkah = panjang periode kalibrasi.
function isiLangkah(pilih) {
  const t0 = +$("prT0").value, t1 = +$("prT1").value, d = t1 - t0;
  pilih = pilih || +$("prLangkah").value || 2;
  if (!(d > 0)) { $("prLangkah").innerHTML = ""; return; }
  $("prLangkah").innerHTML = [1, 2, 3, 4, 5, 6].map(k => `<option value="${k}" ${k === pilih ? "selected" : ""}>${t1 + d * k}${k > 1 ? ` (bertahap: ${Array.from({length: k}, (_, i) => t1 + d * (i + 1)).join(", ")})` : ""}</option>`).join("");
}
function tahunProy() {
  const t0 = +$("prT0").value, t1 = +$("prT1").value, n = +$("prLangkah").value;
  if (!(t1 > t0)) { $("prTahun").className = "err"; $("prTahun").textContent = "✕ Tahun awal kalibrasi harus lebih kecil dari tahun akhir."; return null; }
  const d = t1 - t0, th = Array.from({length: n}, (_, i) => t1 + d * (i + 1));
  $("prTahun").className = "hint";
  $("prTahun").textContent = `Proyeksi dihitung bertahap per ${d} tahun (sama dengan periode kalibrasi): ${[t1, ...th].join(" → ")}. ` +
    `Setiap tahap memakai hasil tahap sebelumnya sebagai kondisi awal, dengan laju perubahan ${t0}–${t1}. Makin jauh tahunnya, makin besar ketidakpastiannya.`;
  return th;
}
["prT0", "prT1"].forEach(id => $(id).onchange = () => { isiLangkah(); tahunProy(); ringkasProy(); });
$("prLangkah").onchange = () => { tahunProy(); ringkasProy(); };
$("prAnn").onchange = () => ringkasProy();
$("prFk").oninput = () => ringkasProy();

function ringkasProy() {
  if (!S.prForm) return;
  const F = S.prForm, A = F.aturan, rtrw = !!F.rtrw, rbi = !!F.rbi;
  const hambat = ["badan air", "lereng ≥ 40%"].concat(rbi ? ["sempadan pantai dan sungai"] : [], rtrw && A.lindung.size ? ["kawasan lindung RTRW"] : []);
  const sk = ["BAU"].concat(F.lp2b ? ["LP2B dilindungi (LP2B unggahan)"] : rtrw && A.kp2b.size ? ["LP2B dilindungi (KP2B RTRW)"] : []);
  $("prRingkas").innerHTML = [
    ["Periode kalibrasi", `${$("prT0").value} → ${$("prT1").value}`],
    ["Tahun proyeksi", (tahunProy() || ["–"]).join(", ")],
    ["Faktor pendorong", "jarak ke terbangun, proporsi terbangun sekitar, kelas asal, lereng, elevasi" + (rbi ? ", jarak ke jalan lokal dan utama, pusat kabupaten/kota, fasilitas umum" : "")],
    ["Penghambat mutlak", hambat.join(", ")],
    ["Skenario", sk.join(", ")],
    ["Penentu lokasi", "Regresi logistik" + ($("prAnn").checked ? " dan ANN (pembanding)" : "")],
    ["Koreksi luas", $("prFk").value ? `laju Markov peta × ${fmt(+$("prFk").value, 3)}` : "tanpa koreksi (laju dari peta apa adanya)"],
    ["Rekap per desa", rbi ? "ya, apabila RBI memuat batas desa" + (S.proyek?.batas_desa_big ? " (bila tidak, batas desa BIG)" : "")
      : S.proyek?.batas_desa_big ? "ya, dari batas desa BIG (langkah 2)" : "tidak (RBI tidak diunggah)"],
  ].map(([a, b]) => `<div><span>${a}</span><span>${esc(b)}</span></div>`).join("") +
    (rtrw && !Object.values(A).some(s => s.size) ? `<div class="err">Belum ada nilai RTRW yang ditandai, sehingga RTRW tidak berpengaruh.</div>` : "");
}

$("bProy").onclick = async () => {
  $("e6").textContent = "";
  const F = S.prForm;
  if (!tahunProy()) return;
  if (F.rbi_proyeksi && !F.rbi) return ($("e6").textContent = "✕ RBI terbaru hanya dipakai bersama RBI kondisi tahun awal kalibrasi.");
  if (SLOT.some(k => F[k] && !F[k].tetap && !F[k].token)) return ($("e6").textContent = "✕ Masih ada berkas yang sedang diunggah.");
  const fk = $("prFk").value.trim();
  if (fk && !(+fk > 0 && +fk <= 2)) return ($("e6").textContent = "✕ Faktor koreksi luas harus di antara 0 dan 2, atau dikosongkan.");
  const nilai = k => F[k] ? (F[k].tetap ? "tetap" : F[k].token) : null;
  const body = {tahun_awal: +$("prT0").value, tahun_akhir: +$("prT1").value, langkah: +$("prLangkah").value,
    algoritma: $("prAnn").checked ? ["logistik", "ann"] : ["logistik"], rbi: nilai("rbi"), rbi_proyeksi: nilai("rbi_proyeksi"), rtrw: nilai("rtrw"), lp2b: nilai("lp2b"),
    rtrw_aturan: Object.fromEntries(Object.entries(F.aturan).map(([j, s]) => [j, [...s].map(x => x.split("\u0001"))])),
    faktor_koreksi: fk ? +fk : null, faktor_koreksi_sumber: $("prFkSumber").value.trim()};
  $("bProy").disabled = true;
  try {
    await api(`/api/proyek/${S.proyek.id}/proyeksi`, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
    SLOT.forEach(k => { if (F[k] && !F[k].tetap) { F[k].tetap = true; delete F[k].token; gambarSlot(k); } });
    $("lg2").textContent = "";
    await muatProyeksi(S.proyek.id, false);
  } catch (e) { $("e6").textContent = "✕ " + e.message; $("bProy").disabled = false; }
};

function tampilProsesProy(d) {
  const pr = d.proses || {}, st = d.status, ts = st ? Object.values(st.tahap) : [];
  const pct = pr.status === "selesai" ? 100 : ts.length ? Math.round(100 * ts.filter(t => t.status === "selesai").length / ts.length) : 0;
  $("pb2").style.width = pct + "%";
  $("pm2").textContent = ({belum: "Proyeksi belum dijalankan.", antre: "Menunggu giliran diproses di server…", berjalan: `Menjalankan proyeksi… ${pct}%`, selesai: `Proyeksi selesai (${st?.mulai || ""}).`,
    gagal: "Gagal: " + (pr.galat || st?.galat || "lihat catatan proses."), terhenti: "Proses terhenti karena server sempat dimatikan. Jalankan ulang proyeksi."})[pr.status] || "";
  const STATUS = {menunggu: "menunggu", berjalan: "sedang berjalan", selesai: "selesai", gagal: "gagal"};
  $("tahapan2").innerHTML = ts.map(t => `<div class="tahap ${t.status === "selesai" ? "ok" : t.status === "berjalan" ? "jalan" : t.status === "gagal" ? "gagal" : ""}">
    <span>${esc(t.nama)}</span><span>${STATUS[t.status] || t.status}${t.detik != null ? " · " + t.detik + " detik" : ""}</span></div>`).join("") +
    (d.basi ? `<div class="peringatan-basi">Peta klasifikasi diperbarui setelah proyeksi ini dibuat. Jalankan ulang proyeksi agar hasilnya sesuai.</div>` : "") +
    (d.galat_pengaturan ? `<div class="err">${esc(d.galat_pengaturan)}</div>` : "");
  $("bProy").disabled = aktif(pr.status);
  $("bProy").textContent = d.proyeksi ? "Jalankan ulang proyeksi" : "Jalankan proyeksi";
  if (d.proyeksi && !aktif(pr.status)) langkah(6);
}

async function pantauProy(id) {
  clearTimeout(S.poll2);
  if (!S.proyek || S.proyek.id !== id) return;
  const d = await api(`/api/proyek/${id}/proyeksi`); S.prData = d;
  tampilProsesProy(d);
  $("lg2").textContent = (await api(`/api/proyek/${id}/log?jenis=proyeksi`)).log.split("\n").slice(-60).join("\n");
  if (aktif(d.proses?.status)) { S.poll2 = setTimeout(() => pantauProy(id), 3000); return; }
  if (d.proyeksi) {
    S.proyek = await api(`/api/proyek/${id}`);
    if (d.proses?.status === "selesai") S.lapAktif = "pr:baru";
    await tampilHasil(S.proyek);
    await aktifkanValidasi(S.proyek);                       // pilihan proyeksi di kartu 7 ikut diperbarui
    if (d.proses?.status === "selesai") bukaTab("pR");
  }
}

function bukaTab(id) { document.querySelector(`#dock nav [data-p="${id}"]`)?.click(); }
function pilih(opsi, aktif, fn) {                         // pil generik: opsi = [[nilai, label], ...]
  const id = "pl" + Math.random().toString(36).slice(2, 7);
  setTimeout(() => document.querySelectorAll(`#${id} button`).forEach(b => b.onclick = () => fn(b.dataset.v)));
  return `<span class="pil" id="${id}">${opsi.map(([v, l]) => `<button data-v="${esc(v)}" class="${v === aktif ? "on" : ""}">${esc(l)}</button>`).join("")}</span>`;
}
function gantiPilihan(kunci, v) {
  S.prSel[kunci] = v;
  $("selSk").value = S.prSel.sk; $("selAlg").value = S.prSel.alg;
  panelProyeksi();
  if (S.lapAktif?.startsWith("pr:")) setLapisan(S.lapAktif);
}
$("selSk").onchange = e => gantiPilihan("sk", e.target.value);
$("selAlg").onchange = e => gantiPilihan("alg", e.target.value);

const jumlah = (rows, k) => rows.reduce((a, r) => a + (r[k] || 0), 0);
function panelProyeksi() {
  const D = S.prData, P = D?.proyeksi;
  $("tabProy").hidden = !P;
  if (!P) { $("pR").innerHTML = ""; return; }
  const sub = S.prSub;
  const kepala = `<div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center">
    ${pilih([["hasil", "Hasil"], ["validasi", "Validasi model"], ["faktor", "Faktor dan penghambat"]], sub, v => { S.prSub = v; panelProyeksi(); })}
    ${sub === "hasil" ? `<span class="hint" style="margin-left:10px">Skenario</span>${pilih(P.skenario.map(s => [s, NAMA_SK[s] || s]), S.prSel.sk, v => gantiPilihan("sk", v))}` : ""}
    ${sub === "hasil" && P.algoritma.length > 1 ? `<span class="hint" style="margin-left:10px">Penentu lokasi</span>${pilih(P.algoritma.map(a => [a, NAMA_ALG[a]]), S.prSel.alg, v => gantiPilihan("alg", v))}` : ""}
    ${D.basi ? `<span class="peringatan-basi" style="margin:0 0 0 auto">Peta klasifikasi telah diperbarui; jalankan ulang proyeksi.</span>` : ""}</div>`;
  const isi = sub === "hasil" ? catatanLuasProy(D) + isiHasilProy(P) : sub === "validasi" ? isiValidasiProy(D) : isiFaktorProy(D);
  $("pR").innerHTML = kepala + `<div style="margin-top:10px">${isi}</div>`;
}

// Status koreksi luas di atas hasil: faktor yang dipakai, atau peringatan Open Buildings bila belum dikoreksi
function catatanLuasProy(D) {
  const P = D.proyeksi, O = D.open_buildings;
  if (P.faktor_koreksi) return `<div class="info" style="margin:0 0 8px">Luas sudah dikoreksi: laju Markov peta × ${fmt(P.faktor_koreksi, 3)}${
    P.faktor_koreksi_sumber ? ` (${esc(P.faktor_koreksi_sumber)})` : ""}.</div>`;
  if (O?.tersedia && O.tingkat === "peringatan") return `<div class="peringatan-basi" style="margin:0 0 8px">Tanpa koreksi luas. ${esc(O.pesan)}
    Rincian pada bagian Validasi model.</div>`;
  return "";
}

function isiHasilProy(P) {
  const {alg, sk} = S.prSel, R = P.hasil[alg], af = R.alih_fungsi.filter(r => r.skenario === sk);
  const W = R.wilayah[sk], tot = W.find(w => w.wilayah === "Seluruh wilayah") || {}, akhir = P.tahun[P.tahun.length - 1];
  const t1 = P.tahun_akhir, bgnAwal = R.luas_kelas[`${t1} (peta)`]["2"];
  const kpi = [`<div class="kpi"><div class="l">${sw(2)}Lahan terbangun ${t1} (peta)</div><b>${ha(bgnAwal)}</b><div class="d">titik awal proyeksi</div></div>`,
    ...af.map(r => `<div class="kpi"><div class="l">${sw(2)}Lahan terbangun ${r.tahun}</div><b>${ha(r.terbangun_total_ha)}</b>
      <div class="d">+${fmt(r.terbangun_baru_ha)} ha pada ${r.periode}</div></div>`)];
  if (P.ada_lbs) kpi.push(`<div class="kpi"><div class="l">LBS menjadi terbangun s.d. ${akhir}</div><b>${ha(jumlah(af, "di_LBS_ha"))}</b>
      <div class="d">${tot.pct_LBS_terancam != null ? fmt(tot.pct_LBS_terancam, 1) + "% dari " : "dari "}${fmt(tot.LBS_ha)} ha LBS di wilayah kajian</div></div>`);
  if (P.ada_kp2b) kpi.push(`<div class="kpi"><div class="l">${LB()} menjadi terbangun s.d. ${akhir}</div><b>${ha(jumlahLP(af))}</b>
      <div class="d">dari ${fmt(vLP(tot, ""))} ha ${LB() === "LP2B" ? "LP2B" : "KP2B RTRW"}</div></div>`);
  // perbandingan skenario (algoritma terpilih)
  const banding = `<h5>Perbandingan skenario (${esc(NAMA_ALG[alg])}, ${t1}–${akhir})</h5><table><tr><th>Skenario</th><th>Terbangun baru (ha)</th>
    ${P.ada_lbs ? "<th>Di LBS (ha)</th>" : ""}${P.ada_kp2b ? `<th>Di ${LB()} (ha)</th>` : ""}</tr>${P.skenario.map(s => {
      const x = R.alih_fungsi.filter(r => r.skenario === s);
      return `<tr class="${s === sk ? "utama" : ""}"><td>${esc(NAMA_SK[s] || s)}</td><td>${fmt(jumlah(x, "terbangun_baru_ha"))}</td>
        ${P.ada_lbs ? `<td>${fmt(jumlah(x, "di_LBS_ha"))}</td>` : ""}${P.ada_kp2b ? `<td>${fmt(jumlahLP(x))}</td>` : ""}</tr>`; }).join("")}</table>
    <div class="hint">Jatah luas sama di semua skenario; perlindungan memindahkan pertumbuhan ke lokasi lain, bukan menguranginya.</div>`;
  // per wilayah
  const kolTh = P.tahun.map(t => `baru_${t}_ha`);
  const wil = `<h5>Per wilayah (${esc(NAMA_SK[sk] || sk)})</h5><table><tr><th>Wilayah</th><th>Terbangun ${t1}</th>${P.tahun.map(t => `<th>Baru s.d. ${t}</th>`).join("")}
    ${P.ada_lbs ? "<th>Di LBS</th><th>% LBS</th>" : ""}${P.ada_kp2b ? `<th>Di ${LB()}</th>` : ""}</tr>${W.map(w => `<tr class="${w.wilayah === "Seluruh wilayah" ? "utama" : ""}">
    <td>${esc(w.wilayah)}</td><td>${fmt(w[`terbangun_${t1}_ha`])}</td>${kolTh.map(k => `<td>${fmt(w[k])}</td>`).join("")}
    ${P.ada_lbs ? `<td>${fmt(w.baru_di_LBS_ha)}</td><td>${fmt(w.pct_LBS_terancam, 1)}</td>` : ""}${P.ada_kp2b ? `<td>${fmt(vLP(w, "baru_di_"))}</td>` : ""}</tr>`).join("")}</table>
    <div class="hint">"Baru s.d." = luas yang menjadi terbangun pada langkah tersebut (ha). % LBS = porsi LBS wilayah yang diproyeksikan menjadi terbangun.</div>`;
  // kecamatan & desa
  let desa = "";
  if (R.kecamatan?.[sk]) {
    const urut = P.ada_lbs ? "baru_di_LBS_ha" : "baru_total_ha";
    const tb = (rows, nama) => `<table><tr><th>${nama}</th><th>Baru (ha)</th>${P.ada_lbs ? "<th>Di LBS (ha)</th><th>LBS (ha)</th>" : ""}</tr>${rows.slice(0, 10).map(r =>
      `<tr><td>${esc(nama === "Desa" ? `${r.desa} (${r.kecamatan})` : `${r.kecamatan}${r.kabkota ? " · " + r.kabkota : ""}`)}</td><td>${fmt(r.baru_total_ha)}</td>
      ${P.ada_lbs ? `<td>${fmt(r.baru_di_LBS_ha)}</td><td>${fmt(r.LBS_ha)}</td>` : ""}</tr>`).join("")}</table>`;
    desa = `<div class="dua"><div><h5>10 kecamatan teratas (${P.ada_lbs ? "LBS menjadi terbangun" : "terbangun baru"})</h5>${tb(R.kecamatan[sk], "Kecamatan")}</div>
      <div><h5>10 desa teratas</h5>${tb(R.desa[sk], "Desa")}</div></div><div class="hint">Diurutkan menurut ${urut === "baru_di_LBS_ha" ? "luas LBS yang diproyeksikan menjadi terbangun" : "luas terbangun baru"}; daftar lengkap di rekap_proyeksi (unduh hasil).</div>`;
  }
  let alg2 = "";
  if (P.banding_algoritma) {
    const [a1, a2] = P.algoritma, b = P.banding_algoritma.filter(r => r.skenario === sk);
    const lbs = a => jumlah(P.hasil[a].alih_fungsi.filter(r => r.skenario === sk), "di_LBS_ha");
    alg2 = `<h5 style="margin-top:12px">Regresi logistik dibanding ANN (${esc(NAMA_SK[sk] || sk)})</h5><table><tr><th>Tahun</th><th>Lokasi terbangun baru yang sama</th></tr>
      ${b.map(r => `<tr><td>${r.tahun}</td><td>${fmt(r.pct_lokasi_sama, 1)}%</td></tr>`).join("")}</table>
      <div class="hint">Luas sama (dari Markov), lokasi dapat berbeda.${P.ada_lbs ? ` LBS menjadi terbangun: ${NAMA_ALG[a1]} ${fmt(lbs(a1))} ha, ${NAMA_ALG[a2]} ${fmt(lbs(a2))} ha; laporkan sebagai rentang ketidakpastian model.` : ""}</div>`;
  }
  const sens = R.sensitivitas ? `<div class="hint">Uji sensitivitas jalan: ${fmt(R.sensitivitas.pct_lokasi_sama, 1)}% lokasi terbangun baru ${P.tahun[0]} sama bila jalan lokal memakai RBI kalibrasi alih-alih RBI terbaru.</div>` : "";
  return `<div class="kpis">${kpi.join("")}</div><div class="dua">${`<div>${banding}${alg2}</div><div>${wil}</div>`}</div>${desa}${sens}
    <div class="hint">Asumsi: laju perubahan ${P.tahun_awal}–${P.tahun_akhir} berlanjut; hanya Vegetasi Tertutup dan Kelas 4 yang dapat menjadi lahan terbangun. Tampilkan lapisan "Terbangun baru" di peta untuk melihat lokasinya.</div>`;
}

function isiValidasiProy(D) {
  const M = D.model;
  if (!M) return `<div class="kosong">Ringkasan model belum tersedia.</div>`;
  const f = (v, d = 3) => v == null ? "–" : fmt(v, d);
  const uji = M.uji.length ? `<table><tr><th>Model</th><th>FoM</th><th>Kappa simulasi</th><th>AUC</th><th>Producer's</th><th>User's</th><th>r sel 1 km</th></tr>${M.uji.map(r =>
    `<tr class="${r.model.startsWith("Pembanding") ? "nol" : r.varian === "lengkap" && r.algoritma === "logistik" ? "utama" : ""}"><td>${esc(r.model)}</td><td>${f(r.FoM)}</td>
    <td>${f(r.Kappa_simulasi)}</td><td>${f(r.AUC)}</td><td>${f(r.PA, 2)}</td><td>${f(r.UA, 2)}</td><td>${f(r.r_sel_1km, 2)}</td></tr>`).join("")}</table>`
    : `<div class="kosong">Uji blok spasial tidak dapat dihitung (blok ujian tidak memuat perubahan).</div>`;
  const laju = `<table><tr><th>Wilayah</th><th>Kelas asal</th><th>Laju per periode</th><th>Luas kelas asal (ha)</th><th>Menjadi terbangun (ha)</th></tr>${M.laju.map(r =>
    `<tr><td>${esc(r.wilayah)}</td><td>${esc(r.kelas_asal)}</td><td>${fmt(100 * r.laju_per_periode, 2)}%</td><td>${fmt(r.luas_kelas_asal_ha)}</td><td>${fmt(r.jadi_terbangun_ha)}</td></tr>`).join("")}</table>`;
  return `<div class="dua" style="margin-top:0"><div><h5>Uji simulasi pada blok spasial yang tidak dipakai belajar</h5>${uji}
      <div class="hint"><b>FoM</b> (Figure of Merit) = benar berubah ÷ (benar + terlewat + salah alarm), 0–1. <b>Kappa simulasi</b> menilai kesepakatan perubahan di atas kebetulan; model tanpa perubahan bernilai 0. <b>AUC</b> = kemampuan membedakan piksel yang berubah dan tidak (0,5 = acak). <b>r sel 1 km</b> = korelasi jumlah perubahan per sel 1 km. Baris hijau = model utama; baris abu-abu = pembanding.</div>
      ${M.selisih_jumlah_pct != null ? `<div class="hint">Selisih jatah luas Markov terhadap perubahan nyata di blok ujian: ${M.selisih_jumlah_pct >= 0 ? "+" : "−"}${fmt(Math.abs(M.selisih_jumlah_pct), 1)}%.</div>` : ""}</div>
    <div><h5>Laju Markov (berapa luas)</h5>${laju}<div class="hint">Laju = porsi kelas asal yang menjadi lahan terbangun selama periode kalibrasi${
      D.proyeksi?.faktor_koreksi ? `; saat proyeksi dikali faktor koreksi luas ${fmt(D.proyeksi.faktor_koreksi, 3)}` : ""}; dipakai sama untuk setiap langkah proyeksi.</div></div></div>
    ${isiOpenBuildings(D)}
    <ul class="hint">${M.catatan.map(c => `<li>${esc(c)}</li>`).join("")}</ul>`;
}

// Pembanding Open Buildings Temporal: apakah luas perubahan menjadi terbangun di peta masuk akal
function isiOpenBuildings(D) {
  const O = D.open_buildings;
  if (!O) return "";
  const judul = `<h5 style="margin-top:12px">Pembanding luas perubahan: Google Open Buildings Temporal</h5>`;
  if (!O.tersedia) return judul + `<div class="hint">Tidak dihitung: ${esc(O.alasan || "data tidak tersedia")}.</div>`;
  const fk = D.proyeksi?.faktor_koreksi;
  const kelas = O.tingkat === "peringatan" && !fk ? "peringatan-basi" : "info";
  const pesan = fk && O.tingkat === "peringatan"
    ? `Bangunan baru menurut Open Buildings sekitar ${fmt(100 * O.rasio_ob_peta, 0)}% dari perubahan menjadi lahan terbangun di peta. Faktor koreksi luas ${fmt(fk, 3)} dari titik cek sudah diterapkan pada proyeksi.`
    : O.pesan;
  const pct = v => v == null ? "–" : fmt(v, 0) + "%";
  return judul + `<div class="${kelas}" style="margin:0 0 6px">${esc(pesan)}</div>
    <table><tr><th>Wilayah</th><th>Perubahan menjadi terbangun di peta (ha)</th><th>Bangunan baru Open Buildings (ha)</th><th>Rasio</th>
      <th>Perubahan peta didukung</th><th>Bangunan baru tertangkap peta</th></tr>
      ${[{...O, wilayah: "Seluruh wilayah"}, ...O.wilayah].map((r, i) => `<tr class="${i === 0 ? "utama" : ""}"><td>${esc(r.wilayah)}</td>
        <td>${fmt(r.perubahan_peta_ha)}</td><td>${fmt(r.bangunan_baru_ob_ha)}</td><td>${r.rasio_ob_peta == null ? "–" : fmt(r.rasio_ob_peta, 2)}</td>
        <td>${pct(r.pct_perubahan_peta_didukung_ob)}</td><td>${pct(r.pct_bangunan_baru_ob_tertangkap_peta)}</td></tr>`).join("")}</table>
    <div class="hint">Open Buildings ${O.tahun_ob.join("–")}, cakupan ${fmt(O.cakupan_pct, 0)}% wilayah. Rasio di bawah 1 berarti peta mencatat perubahan lebih luas daripada bangunan baru yang terdeteksi.
      Petunjuk saja: faktor koreksi luas sebaiknya diukur dengan titik cek berlabel, bukan diambil dari rasio ini.</div>
    <ul class="hint">${O.catatan.map(c => `<li>${esc(c)}</li>`).join("")}</ul>`;
}

function isiFaktorProy(D) {
  const M = D.model, F = D.faktor, H = D.penghambat;
  let ko = "";
  if (M?.koefisien?.length) {
    const mx = Math.max(...M.koefisien.map(k => Math.abs(k.b_terstandar))) || 1;
    ko = `<h5>Koefisien regresi logistik (terstandar)</h5>${M.koefisien.map(k => `<div class="batang" data-tip="<b>${esc(k.label)}</b><br>b terstandar ${fmt(k.b_terstandar, 3)} · odds ratio per 1 SD ${fmt(k.odds_ratio_per_1_SD, 2)}<br>${esc(k.contoh_pengaruh)}">
      <span>${esc(k.label)}</span><span><i class="${k.b_terstandar < 0 ? "neg" : ""}" style="width:${Math.max(2, 100 * Math.abs(k.b_terstandar) / mx)}%"></i></span><span class="v">${fmt(k.b_terstandar, 2)}</span></div>`).join("")}
      <div class="hint">Merah = negatif (makin kecil nilai faktor, makin mungkin menjadi terbangun; untuk jarak berarti makin dekat makin mungkin). Hijau = positif. Panjang batang = besar pengaruh per 1 simpangan baku. Arahkan kursor untuk contoh perubahan odds.</div>`;
  }
  let pi = "";
  for (const [alg, v] of Object.entries(M?.kepentingan || {})) {
    const E = Object.entries(v).sort((a, b) => b[1] - a[1]), mx = Math.max(...E.map(e => e[1]), 1e-9);
    pi += `<h5 style="margin-top:10px">Permutation importance · ${esc(alg)}</h5>${E.map(([f, x]) => `<div class="batang"><span>${esc(M.label_faktor[f] || f)}</span>
      <span><i style="width:${Math.max(1, 100 * Math.max(x, 0) / mx)}%;background:var(--ac2)"></i></span><span class="v">${fmt(x, 3)}</span></div>`).join("")}`;
  }
  if (pi) pi += `<div class="hint">Penurunan AUC di blok ujian bila faktor diacak; berlaku untuk kedua penentu lokasi sehingga peran faktor dapat dibandingkan.</div>`;
  const hb = H ? `<h5>Penghambat</h5><table><tr><th>Penghambat</th><th>Luas (ha)</th><th>% wilayah</th><th>% kandidat terkunci</th></tr>${H.lapis.map(r =>
    `<tr class="${r.kode === "M" ? "utama" : ""}" data-tip="${esc(r.sumber || "")}"><td>${esc(r.penghambat)}${r.jenis !== "mutlak" ? ` <span class="hint">(${esc(r.jenis)})</span>` : ""}</td><td>${fmt(r.luas_ha)}</td>
    <td>${fmt(r.pct_wilayah, 1)}</td><td>${fmt(r.pct_kandidat_terkunci, 1)}</td></tr>`).join("")}</table>
    <div class="hint">Kandidat = Vegetasi Tertutup dan Kelas 4 yang dapat berubah menjadi terbangun. Arahkan kursor ke baris untuk sumber data.</div>` : "";
  const skr = F ? `<h5 style="margin-top:10px">Skrining faktor (AUC satu faktor)</h5><table><tr><th>Faktor</th><th>Sumber</th><th>AUC</th><th>Median berubah</th><th>Median tidak berubah</th></tr>${F.faktor.map(r =>
    `<tr><td>${esc(r.label)}</td><td style="text-align:left">${esc(r.sumber)}</td><td>${fmt(r.AUC, 3)}</td><td>${fmt(r.median_berubah, 2)}</td><td>${fmt(r.median_tidak_berubah, 2)}</td></tr>`).join("")}</table>
    <div class="hint">AUC 0,5 = tidak membedakan; di bawah 0,5 = makin kecil nilai makin mungkin berubah. Kandidat ${fmt(F.kandidat_ha)} ha, menjadi terbangun ${fmt(F.berubah_ha)} ha selama periode kalibrasi.</div>` : "";
  const cat = [...(F?.catatan || []), ...(H?.catatan || [])];
  return `<div class="dua" style="margin-top:0"><div>${ko}${pi}</div><div>${hb}${skr}</div></div>
    ${cat.length ? `<h5 style="margin-top:10px">Data yang tidak dipakai</h5><ul class="hint">${cat.map(c => `<li>${esc(c)}</li>`).join("")}</ul>` : ""}`;
}

// -----------------------------------------------------------------------------
// Mulai
// -----------------------------------------------------------------------------
// -----------------------------------------------------------------------------
// Langkah 7: Verifikasi lapangan (tabel/GeoJSON ekspor aplikasi lapangan + foto + titik desain opsional)
// -----------------------------------------------------------------------------
const VA = {berkas: {}, info: null, hasil: null, ly: null};
const HASIL_PR = {"benar berubah": "#2ec4a6", "terlewat": "#f2c14e", "salah prediksi": "#ef6f6c", "benar tetap": "#9aa4b2", "bangunan lama (tidak dinilai)": "#8e6cc9"};

async function muatValidasi(id) {
  const r = await api(`/api/proyek/${id}/validasi`);
  if (!S.proyek || S.proyek.id !== id) return;
  if (VA.idProyek !== id) {                                  // ganti proyek: lapisan titik desain proyek lama dibuang
    VA.idProyek = id; VA.dTampil = false;
    if (VA.lyD) { map.removeLayer(VA.lyD); VA.lyD = null; }
  }
  VA.info = r; VA.hasil = r.hasil;
  VA.berkas = {};
  for (const [k, v] of Object.entries(r.berkas || {})) VA.berkas[k] = {tetap: true, nama: v.nama, info: v.info};
  formValidasi(); panelValidasi();
}

function pilihKolom(id, kolom, nilai, kosong) {
  return `<select id="${id}">${kosong ? `<option value="">(${kosong})</option>` : ""}${kolom.map(c =>
    `<option value="${esc(c)}"${c === nilai ? " selected" : ""}>${esc(c)}</option>`).join("")}</select>`;
}

function formValidasi() {
  const o = VA.info?.opsi || {peta: [], proyeksi: []}, b = VA.berkas, t = b.tabel?.info;
  const lama = VA.hasil || {};
  const slot = (k, judul, ket, accept) => `<label>${judul}</label><div class="hint" style="margin-top:0">${ket}</div>
    ${b[k] ? `<div class="info">✓ ${esc(b[k].nama)}${k === "foto" ? ` · ${fmt(b[k].info?.n_foto)} foto` : ["peta", "proyeksi", "awal"].includes(k) ? "" : b[k].info ? ` · ${fmt(b[k].info.n_baris)} baris` : ""}${
      k === "desain" && b[k].info?.tebakan?.luas_sel && b[k].info?.tebakan?.sel ? " · bobot dihitung per sel" : ""}
      <button class="ghost kecil" data-vhapus="${k}" title="Hapus">✕</button></div>` : ""}
    <input type="file" data-vunggah="${k}" accept="${accept}"><div class="hint" id="vPct_${k}"></div>`;
  let h = blokDesain() + `<h4 class="sub-judul" style="margin-top:16px">C. Hitung akurasi dari hasil verifikasi lapangan</h4>` + slot("tabel", "Hasil verifikasi lapangan", "GeoJSON ekspor aplikasi lapangan (misalnya SIPETIK), Excel, atau CSV. Satu baris atau titik = satu lokasi, dengan kelas 1–4 dan koordinat.", ".geojson,.json,.xlsx,.xls,.csv,.gpkg");
  if (t) {
    const tb = t.tebakan, kl = lama.kolom || {}, K = t.kolom, ambil = k => kl[k] && K.includes(kl[k]) ? kl[k] : tb[k];
    h += `${t.lembar.length > 1 ? `<label>Lembar</label><select id="vSheet">${t.lembar.map(s => `<option${s === t.sheet ? " selected" : ""}>${esc(s)}</option>`).join("")}</select>` : ""}
      <div class="row"><div><label>Kolom kelas (1–4)</label>${pilihKolom("vKelas", K, ambil("kelas"))}</div>
        <div><label>Kode titik</label>${pilihKolom("vKode", K, ambil("kode"), "nomor urut")}</div></div>
      <div class="row"><div><label>Lintang</label>${pilihKolom("vLat", K, ambil("lintang"))}</div>
        <div><label>Bujur</label>${pilihKolom("vLon", K, ambil("bujur"))}</div></div>
      <div class="row"><div><label>Bobot (opsional)</label>${pilihKolom("vBobot", K, ambil("bobot"), "tanpa bobot")}</div>
        <div><label>Tanggal (opsional)</label>${pilihKolom("vTgl", K, ambil("tanggal"), "tidak ada")}</div></div>
      <div class="row"><div><label>Bangunan lama (opsional)</label>${pilihKolom("vLama", K, ambil("bangunan_lama"), "tidak ada")}</div><div></div></div>
      <div class="hint">Bangunan lama = titik Terbangun di lapangan yang ternyata sudah ada sebelum tahun awal proyeksi (hasil cek citra), tetapi terlewat peta awal. Isi kolom: ya/1 untuk bangunan lama. Titik ini tidak dinilai dalam validasi proyeksi karena kesalahannya ada pada peta awal, bukan pada proyeksi.</div>
      <label>Abaikan rekaman sebelum tanggal (opsional)</label><input type="date" id="vTglMulai" value="${esc(lama.tanggal_mulai || "")}">
      <div class="hint">${fmt(t.n_berkelas)} dari ${fmt(t.n_baris)} baris berisi kelas 1–4. Kelas berupa teks seperti "3 - Vegetasi Tertutup" dibaca otomatis.</div>`;
  }
  h += slot("foto", "Foto lapangan (opsional)", "Satu berkas .zip. Foto dipasangkan dengan titik melalui kode titik pada nama foto, misalnya bidang-&lt;NO_URUT&gt;_1.jpg, lalu tampil saat titik di peta diklik.", ".zip");
  h += slot("desain", "Titik desain (opsional)", "Daftar titik rencana (kode, lintang, bujur, dan bobot bila ada). Setiap rekaman dipasangkan dengan titik desain terdekat secara satu-satu, sehingga nomor rekaman yang tertukar tidak berpengaruh.", ".xlsx,.xls,.csv,.geojson,.json,.gpkg");
  if (b.desain) h += `<div class="row"><div><label>Jarak padanan maks. (m)</label><input id="vBatas" type="number" min="5" step="5" value="${lama.batas_m || 100}"></div>
      <div><label>Kelas dibaca di</label><select id="vPosisi"><option value="desain">posisi titik desain</option><option value="rekaman"${lama.posisi === "rekaman" ? " selected" : ""}>posisi rekaman</option></select></div></div>
      ${b.desain.info?.lembar?.length > 1 ? `<label>Lembar titik desain</label><select id="vDSheet">${b.desain.info.lembar.map(s => `<option${s === (lama.desain_sheet || b.desain.info.sheet) ? " selected" : ""}>${esc(s)}</option>`).join("")}</select>` : ""}`;
  const optPeta = [...o.peta.map(x => [x.kunci, x.label]), ["unggah", "Unggah peta lain (GeoTIFF)…"], ["", "(tidak diuji)"]];
  const pPeta = lama.peta_kunci ?? (o.peta.length ? o.peta[o.peta.length - 1].kunci : "");
  h += `<label>Peta yang diuji</label><select id="vPeta">${optPeta.map(([v, l]) => `<option value="${v}"${v === pPeta ? " selected" : ""}>${esc(l)}</option>`).join("")}</select>
    <div id="vPetaUnggah" ${pPeta === "unggah" ? "" : "hidden"}>${slot("peta", "Peta klasifikasi unggahan", "GeoTIFF band 1 = kelas 1–4, misalnya peta tahun yang sama dengan kegiatan lapangan.", ".tif,.tiff")}</div>`;
  const prDef = lama.proyeksi_kunci ?? (o.proyeksi.find(x => x.algoritma === "logistik" && x.skenario === "BAU")?.kunci || "");
  h += `<label>Proyeksi yang diuji</label><select id="vProy"><option value="">(tidak diuji)</option>${o.proyeksi.map(x =>
      `<option value="${x.kunci}"${x.kunci === prDef ? " selected" : ""}>${esc(`${NAMA_SK[x.skenario] || x.skenario} ${x.tahun} · ${NAMA_ALG[x.algoritma] || x.algoritma}`)}</option>`).join("")}
      <option value="unggah"${prDef === "unggah" ? " selected" : ""}>Unggah proyeksi lain (GeoTIFF)…</option></select>
    <div id="vProyHint" class="hint" ${prDef === "unggah" ? "hidden" : ""}>${o.tahun_awal_proyeksi ? `Perubahan dinilai terhadap peta ${o.tahun_awal_proyeksi} (awal proyeksi): titik yang belum terbangun pada ${o.tahun_awal_proyeksi} dan Terbangun di lapangan = berubah nyata.` : ""}</div>
    <div id="vProyUnggah" ${prDef === "unggah" ? "" : "hidden"}>
      <div class="hint">Untuk menguji proyeksi yang dibuat di luar dashboard (misalnya proyeksi resmi). Kedua peta berupa GeoTIFF band 1 = kelas 1–4.</div>
      ${slot("proyeksi", "Peta proyeksi", "Peta hasil proyeksi untuk tahun kegiatan lapangan.", ".tif,.tiff")}
      ${slot("awal", "Peta awal proyeksi", "Peta klasifikasi tahun awal yang menjadi titik tolak proyeksi; titik yang belum terbangun di peta ini yang dinilai.", ".tif,.tiff")}
      <div class="row"><div><label>Tahun peta awal</label><input id="vAwalTh" type="number" min="1980" max="2100" value="${esc(lama.awal_tahun || "")}"></div>
        <div><label>Tahun proyeksi</label><input id="vProyTh" type="number" min="1980" max="2100" value="${esc(lama.proyeksi_tahun || "")}"></div></div></div>`;
  $("vaForm").innerHTML = h;
  $("bDesain").onclick = buatDesain;
  $("vdB").onchange = () => { $("vdRowAkar").hidden = $("vdB").value === "sama"; $("vdRowSama").hidden = $("vdB").value !== "sama"; };
  $("vdTampil").onchange = () => { VA.dTampil = $("vdTampil").checked; tampilTitikDesain(false); };
  document.querySelectorAll("[data-vunggah]").forEach(i => i.onchange = () => unggahValidasi(i));
  document.querySelectorAll("[data-vhapus]").forEach(x => x.onclick = () => { delete VA.berkas[x.dataset.vhapus]; formValidasi(); });
  $("vPeta").onchange = () => { $("vPetaUnggah").hidden = $("vPeta").value !== "unggah"; };
  $("vProy").onchange = () => { const u = $("vProy").value === "unggah"; $("vProyUnggah").hidden = !u; $("vProyHint").hidden = u; };
}

// A. Buat titik verifikasi lapangan (acak berstrata) -> berkas tim + titik desain proyek
const NAMA_STRATA = {T1: "Terbangun tetap", T2: "Diprediksi jadi terbangun", K1: "Sawah LBS", K2: "Kelas 4 bukan LBS", V: "Vegetasi tertutup"};
function blokDesain() {
  const D = VA.info?.desain_titik || {}, H = D.hasil, A = H?.atur || {}, o = VA.info?.opsi || {proyeksi: []}, id = S.proyek.id;
  const prDef = A.proyeksi || o.proyeksi.filter(x => x.algoritma === "logistik" && x.skenario === "BAU").sort((a, b) => a.tahun - b.tahun)[0]?.kunci || "";
  const unduh = f => `<a href="/unduh/${id}/validasi_lapangan/desain_titik/${f}" download>${esc(f)}</a>`;
  let h = `<details id="vdBox"${H ? "" : " open"}><summary><b>B. Buat titik verifikasi lapangan</b>${H ? ` <span class="hint">· ${fmt(H.n_utama)} utama + ${fmt(H.n_cadangan)} cadangan</span>` : ""}</summary>
    <div class="hint" style="margin-top:4px">Titik diundi acak per strata (terbangun tetap, diprediksi jadi terbangun, sawah LBS, Kelas 4 bukan LBS, vegetasi tertutup) di setiap wilayah. Jumlah titik per strata sama; bobot luas tiap titik dicatat di kunci desain dan otomatis dipakai saat hasil lapangan diolah (bagian C).</div>
    <label>Pembagian titik antarstrata</label><select id="vdB">
      <option value="akar_luas"${(A.pembagian || "akar_luas") === "akar_luas" ? " selected" : ""}>Sebanding akar luas strata (disarankan)</option>
      <option value="sama"${A.pembagian === "sama" ? " selected" : ""}>Sama rata tiap strata</option></select>
    <div class="row" id="vdRowAkar"${A.pembagian === "sama" ? " hidden" : ""}><div><label>Titik utama per wilayah</label><input id="vdW" type="number" min="1" max="2000" value="${A.titik_per_wilayah || 75}"></div>
      <div><label>Minimum per strata</label><input id="vdM" type="number" min="0" max="500" value="${A.min_per_strata ?? 8}"></div></div>
    <div class="row" id="vdRowSama"${A.pembagian === "sama" ? "" : " hidden"}><div><label>Titik utama per strata</label><input id="vdN" type="number" min="1" max="500" value="${A.titik_per_strata || 15}"></div><div></div></div>
    <div class="hint">Akar luas: strata luas mendapat lebih banyak titik, tetapi strata kecil yang penting (mis. diprediksi jadi terbangun) tetap kebagian minimal sejumlah titik.</div>
    <div class="row"><div><label>Titik cadangan (%)</label><input id="vdC" type="number" min="0" max="100" value="${Math.round(100 * (A.porsi_cadangan ?? 0.2))}"></div><div></div></div>
    <div class="row"><div><label>Jarak antartitik min. (m)</label><input id="vdJ" type="number" min="0" step="10" value="${A.jarak_min_m ?? 100}"></div>
      <div><label>Jarak maks. dari jalan (m)</label><input id="vdR" type="number" min="0" step="50" value="${D.jalan_tersedia ? (A.jarak_jalan_m ?? 300) : ""}"${D.jalan_tersedia ? "" : ` disabled placeholder="perlu RBI"`}></div></div>
    ${D.jalan_tersedia ? "" : `<div class="hint">Syarat jarak ke jalan memerlukan RBI yang diunggah di langkah 6 (Proyeksi).</div>`}
    ${o.proyeksi.length ? `<label>Proyeksi pembentuk strata</label><select id="vdP">${o.proyeksi.map(x =>
      `<option value="${x.kunci}"${x.kunci === prDef ? " selected" : ""}>${esc(`${NAMA_SK[x.skenario] || x.skenario} ${x.tahun} · ${NAMA_ALG[x.algoritma] || x.algoritma}`)}</option>`).join("")}</select>`
      : `<div class="hint">Proyek belum punya proyeksi: strata dibentuk dari peta klasifikasi terakhir saja (tanpa strata "diprediksi jadi terbangun").</div>`}
    <div class="row"><div><label>Angka pengacak</label><input id="vdA" type="number" value="${A.acak || 2026}"></div><div></div></div>
    <button id="bDesain" class="ghost" style="margin-top:10px">${H ? "Buat ulang titik verifikasi" : "Buat titik verifikasi"}</button><div id="vdMsg" class="hint"></div>`;
  if (H) {
    const R = H.rekap.filter(r => r.utama > 0);
    h += `<div class="info">✓ ${fmt(H.n_utama)} titik utama + ${fmt(H.n_cadangan)} cadangan · peta ${H.tahun_awal}</div>
      <div class="hint"><b>Untuk tim lapangan</b> (tanpa strata): ${unduh("titik_validasi_lapangan.kml")} · ${unduh("titik_validasi_lapangan_shp.zip")} · ${unduh("isian_validasi_lapangan.xlsx")}<br>
      <b>Untuk analis saja</b> (strata &amp; bobot, jangan dibagikan): ${unduh("kunci_desain_titik_validasi.xlsx")}</div>
      <label class="hint"><input type="checkbox" id="vdTampil"${VA.dTampil ? " checked" : ""}> Tampilkan titik desain di peta</label>
      <details><summary class="hint">Rincian per strata</summary><table style="font-size:11.5px"><tr><th>Wilayah</th><th>Strata</th><th>Luas (ha)</th><th>Utama</th><th>Cad.</th><th>ha/titik</th></tr>${R.map(r =>
        `<tr><td>${esc(r.wilayah)}</td><td>${esc(NAMA_STRATA[r.strata] || r.strata)}</td><td>${fmt(r.luas_ha)}</td><td>${r.utama}</td><td>${r.cadangan}</td><td>${fmt(r.ha_per_titik, 1)}</td></tr>`).join("")}</table></details>
      <ul class="hint">${H.catatan.map(c => `<li>${esc(c)}</li>`).join("")}</ul>`;
  } else h += `<input type="checkbox" id="vdTampil" hidden>`;
  return h + `</details>`;
}

async function buatDesain() {
  const v = id => $(id) && $(id).value !== "" ? +$(id).value : null;
  const body = {pembagian: $("vdB").value, titik_per_wilayah: v("vdW"), min_per_strata: v("vdM"),
    titik_per_strata: v("vdN"), porsi_cadangan: (v("vdC") ?? 20) / 100, jarak_min_m: v("vdJ"),
    jarak_jalan_m: $("vdR")?.disabled ? null : v("vdR"), acak: v("vdA"), proyeksi: $("vdP")?.value || null};
  $("e7").textContent = ""; $("vdMsg").textContent = "Mengundi titik…"; $("bDesain").disabled = true;
  try {
    const r = await api(`/api/proyek/${S.proyek.id}/validasi/desain`, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
    VA.info = r;
    VA.berkas = {};
    for (const [k, x] of Object.entries(r.berkas || {})) VA.berkas[k] = {tetap: true, nama: x.nama, info: x.info};
    VA.dTampil = true; formValidasi(); $("vdBox").open = true; tampilTitikDesain(true);
  } catch (e) { $("e7").textContent = e.message; $("vdMsg").textContent = ""; $("bDesain").disabled = false; }
}

function tampilTitikDesain(fit) {
  if (VA.lyD) { map.removeLayer(VA.lyD); VA.lyD = null; }
  const T = VA.info?.desain_titik?.hasil?.titik;
  if (!T?.length || !$("vdTampil")?.checked) return;
  VA.lyD = L.layerGroup(T.map(t => L.circleMarker([t.lintang, t.bujur], {radius: 5, color: "#111", weight: 1,
      fillColor: t.jenis === "utama" ? "#ffffff" : "#9aa4b2", fillOpacity: .95})
    .bindPopup(`<b>${esc(t.kode_titik)}</b> · ${esc(t.jenis)}<br>${esc(t.wilayah)} · ${esc(NAMA_STRATA[t.strata] || t.strata)}`))).addTo(map);
  if (fit) map.fitBounds(L.latLngBounds(T.map(t => [t.lintang, t.bujur])).pad(0.05));
}

async function unggahValidasi(inp) {
  const k = inp.dataset.vunggah, f = inp.files[0];
  if (!f) return;
  $("e7").textContent = "";
  try {
    const r = await unggahFile(f, p => $(`vPct_${k}`).textContent = `Mengunggah ${p}%…`, {tabel: "lapangan", desain: "desain", foto: "foto", peta: "peta_uji", proyeksi: "peta_uji", awal: "peta_uji"}[k]);
    VA.berkas[k] = {token: r.token, nama: r.nama, info: r.info};
    const pilihPeta = $("vPeta")?.value, pilihProy = $("vProy")?.value, thA = $("vAwalTh")?.value, thP = $("vProyTh")?.value;
    formValidasi();
    if (pilihPeta) $("vPeta").value = pilihPeta, $("vPetaUnggah").hidden = pilihPeta !== "unggah";
    if (pilihProy != null) { $("vProy").value = pilihProy; $("vProy").onchange(); $("vAwalTh").value = thA || ""; $("vProyTh").value = thP || ""; }
  } catch (e) { $("e7").textContent = e.message; $(`vPct_${k}`).textContent = ""; }
}

$("bVal").onclick = async () => {
  if (!S.proyek) return;
  const b = VA.berkas, ref = k => b[k] ? (b[k].tetap ? "tetap" : b[k].token) : null;
  if (!b.tabel) return ($("e7").textContent = "Unggah hasil verifikasi lapangan terlebih dahulu.");
  const peta = $("vPeta").value;
  if (peta === "unggah" && !b.peta) return ($("e7").textContent = "Unggah peta yang akan diuji, atau pilih peta proyek.");
  const proy = $("vProy").value;
  if (proy === "unggah" && !(b.proyeksi && b.awal)) return ($("e7").textContent = "Unggah peta proyeksi dan peta awal proyeksinya, atau pilih proyeksi proyek.");
  const body = {tabel: ref("tabel"), foto: ref("foto"), desain: ref("desain"), peta_tif: peta === "unggah" ? ref("peta") : null,
    proyeksi_tif: proy === "unggah" ? ref("proyeksi") : null, awal_tif: proy === "unggah" ? ref("awal") : null,
    proyeksi_tahun: proy === "unggah" ? $("vProyTh").value || null : null, awal_tahun: proy === "unggah" ? $("vAwalTh").value || null : null,
    sheet: $("vSheet")?.value, kolom: {kelas: $("vKelas").value, lintang: $("vLat").value, bujur: $("vLon").value,
      kode: $("vKode").value || null, bobot: $("vBobot").value || null, tanggal: $("vTgl").value || null, bangunan_lama: $("vLama").value || null},
    tanggal_mulai: $("vTglMulai").value || null, desain_sheet: $("vDSheet")?.value, posisi: $("vPosisi")?.value || "desain",
    batas_m: +($("vBatas")?.value || 100), peta: peta || null, proyeksi: proy || null};
  $("e7").textContent = ""; $("vaMsg").textContent = "Menghitung…"; $("bVal").disabled = true;
  try {
    const r = await api(`/api/proyek/${S.proyek.id}/validasi`, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
    VA.info = r; VA.hasil = {...r.hasil, peta_kunci: peta, proyeksi_kunci: body.proyeksi, tanggal_mulai: body.tanggal_mulai,
      posisi: body.posisi, batas_m: body.batas_m, desain_sheet: body.desain_sheet, proyeksi_tahun: body.proyeksi_tahun, awal_tahun: body.awal_tahun};
    VA.berkas = {};
    for (const [k, v] of Object.entries(r.berkas || {})) VA.berkas[k] = {tetap: true, nama: v.nama, info: v.info};
    formValidasi(); panelValidasi(); bukaTab("pV"); tampilTitikValidasi(true);
    $("vaMsg").textContent = `Selesai: ${fmt(r.hasil.n_dipakai)} titik dihitung.`;
  } catch (e) { $("e7").textContent = e.message; $("vaMsg").textContent = ""; }
  $("bVal").disabled = false;
};

function popupTitik(t) {
  const kls = k => k ? `${sw(k)} ${esc(KELAS[k])}` : "–";
  const foto = (t.foto || []).map(f => `<a href="/api/proyek/${S.proyek.id}/foto?f=${encodeURIComponent(f)}" target="_blank">
    <img src="/api/proyek/${S.proyek.id}/foto?f=${encodeURIComponent(f)}" style="width:220px;display:block;margin-top:6px;border-radius:4px"></a>`).join("");
  return `<b>Titik ${esc(t.kode)}</b>${t.kode_desain ? ` · desain ${esc(t.kode_desain)} (${fmt(t.jarak_desain_m)} m)` : ""}<table>
    <tr><td>Lapangan</td><td>${kls(t.lapangan)}</td></tr>
    ${t.peta != null ? `<tr><td>Peta</td><td>${kls(t.peta)} ${t.peta === t.lapangan ? "✓" : "✗"}</td></tr>` : ""}
    ${t.awal != null ? `<tr><td>Peta awal proyeksi</td><td>${kls(t.awal)}</td></tr><tr><td>Proyeksi</td><td>${kls(t.proyeksi)}</td></tr>` : ""}
    ${t.hasil_proyeksi ? `<tr><td>Hasil proyeksi</td><td>${esc(t.hasil_proyeksi)}</td></tr>` : ""}
    ${VA.hasil?.berbobot ? `<tr><td>Bobot</td><td>${fmt(t.bobot, 2)}</td></tr>` : ""}</table>${foto}`;
}

function tampilTitikValidasi(fit) {
  if (VA.ly) { map.removeLayer(VA.ly); VA.ly = null; }
  const T = VA.hasil?.titik;
  if (!T?.length || !$("vLy")?.checked) return;
  const mode = $("vWarna")?.value || "peta";
  VA.ly = L.layerGroup(T.map(t => {
    const c = mode === "proyeksi" ? (HASIL_PR[t.hasil_proyeksi] || "#555") : mode === "lapangan" ? WARNA[t.lapangan]
      : t.peta ? (t.peta === t.lapangan ? "#2ec4a6" : "#ef6f6c") : "#555";
    return L.circleMarker([t.lintang, t.bujur], {radius: 6, color: "#111", weight: 1, fillColor: c, fillOpacity: .95})
      .bindPopup(() => popupTitik(t), {maxWidth: 260});
  })).addTo(map);
  if (fit) map.fitBounds(L.latLngBounds(T.map(t => [t.lintang, t.bujur])).pad(0.1));
}

function panelValidasi() {
  const H = VA.hasil;
  $("tabVal").hidden = !H;
  if (!H) { $("pV").innerHTML = ""; if (VA.ly) { map.removeLayer(VA.ly); VA.ly = null; } return; }
  const A = H.peta, P = H.proyeksi, f3 = v => v == null ? "–" : fmt(v, 3);
  let h = `<div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center"><b>Verifikasi lapangan</b>
    <span class="hint">${esc(H.berkas)} · ${fmt(H.n_dipakai)} titik · ${H.berbobot ? `berbobot (${esc(H.bobot_kolom)})` : "tanpa bobot (setiap titik setara)"}</span>
    <label class="hint" style="margin-left:auto"><input type="checkbox" id="vLy" checked> Titik di peta</label>
    <select id="vWarna" style="width:auto;padding:3px 6px;font-size:12px"><option value="peta">Warna: peta benar/salah</option>${P ? `<option value="proyeksi">Warna: hasil proyeksi</option>` : ""}<option value="lapangan">Warna: kelas lapangan</option></select>
    <a class="ghost kecil" style="width:auto;padding:4px 10px;font-size:12px;border:1px solid var(--line);border-radius:6px;color:inherit;text-decoration:none" href="/unduh/${S.proyek.id}/validasi_lapangan/hasil_validasi_lapangan.xlsx">Unduh Excel</a></div>`;
  if (A) {
    const M = A.matriks_n, mx = Math.max(...M.flat()) || 1;
    const pu = A.kelas.map(r => `<tr><td>${sw(r.kode)} ${KELAS[r.kode]}</td><td>${r.n}</td><td>${r.PA == null ? "–" : fmt(r.PA, 1)}</td><td>${r.UA == null ? "–" : fmt(r.UA, 1)}</td></tr>`).join("");
    const cm = M.map((r, i) => `<tr><td>${sw(KODE[i])} ${KELAS[KODE[i]]}</td>${r.map((v, j) => {
      const bg = i === j ? `rgba(46,196,166,${(.12 + .5 * v / mx).toFixed(2)})` : v > 0 ? `rgba(239,111,108,${(.15 + .55 * v / mx).toFixed(2)})` : "transparent";
      return `<td class="hm" style="background:${bg}">${fmt(v)}</td>`; }).join("")}</tr>`).join("");
    h += `<h5 style="margin-top:12px">a) Akurasi ${esc(A.label)} terhadap kondisi lapangan</h5><div class="kpis">
      <div class="kpi"><div class="l">Overall Accuracy</div><b>${fmt(A.OA, 1)}%</b><div class="d">CI95 ${fmt(A.OA_CI95[0], 1)}–${fmt(A.OA_CI95[1], 1)}%</div></div>
      <div class="kpi"><div class="l">Kappa</div><b>${fmt(A.Kappa, 2)}</b><div class="d">${A.Kappa >= .8 ? "≥ 0,80" : "< 0,80"}</div></div>
      <div class="kpi"><div class="l">Titik</div><b>${fmt(A.n)}</b><div class="d">${H.berbobot ? "dibobot luas" : "setiap titik setara"}</div></div></div>
      <div class="dua"><div><h5>Per kelas (%)</h5><table><tr><th>Kelas</th><th>n</th><th>Producer's</th><th>User's</th></tr>${pu}</table>
        <div class="hint">Producer's Accuracy: dari kondisi lapangan kelas itu, berapa persen terpetakan benar. User's Accuracy: dari yang dipetakan kelas itu, berapa persen benar di lapangan.</div></div>
      <div><h5>Confusion matrix (jumlah titik)</h5><table><tr><th>Lapangan ↓ / Peta →</th>${KODE.map(k => `<th>${sw(k)}</th>`).join("")}</tr>${cm}</table></div></div>`;
  }
  if (P) {
    const J = P.jumlah, W = P.bobot, sat = H.berbobot ? " (bobot)" : "";
    const thAwal = P.tahun_awal || "awal";
    h += `<h5 style="margin-top:14px">b) Validasi proyeksi ${P.unggah ? `unggahan (${esc(P.skenario)}${P.tahun ? `, ${P.tahun}` : ""})` : `${esc(NAMA_SK[P.skenario] || P.skenario)} ${P.tahun} (${esc(NAMA_ALG[P.algoritma] || P.algoritma)})`} dari peta ${thAwal}</h5>
      <div class="kpis"><div class="kpi"><div class="l">Figure of Merit</div><b>${f3(P.FoM)}</b><div class="d">benar ÷ (benar + terlewat + salah prediksi)</div></div>
      <div class="kpi"><div class="l">Presisi</div><b>${f3(P.presisi)}</b><div class="d">prediksi berubah yang benar</div></div>
      <div class="kpi"><div class="l">Kelengkapan</div><b>${f3(P.kelengkapan)}</b><div class="d">perubahan nyata yang tertebak</div></div></div>
      <table style="max-width:560px"><tr><th>Hasil</th><th>Titik</th>${H.berbobot ? "<th>Bobot</th>" : ""}</tr>${Object.keys(J).map(k =>
        `<tr><td><i class="sw" style="background:${HASIL_PR[k]}"></i> ${esc(k)}</td><td>${fmt(J[k])}</td>${H.berbobot ? `<td>${fmt(W[k], 1)}</td>` : ""}</tr>`).join("")}</table>
      <div class="hint">Dinilai pada ${fmt(P.n_titik)} titik yang belum terbangun pada peta ${thAwal}${P.n_bangunan_lama ? `, tidak termasuk ${fmt(P.n_bangunan_lama)} titik bangunan lama` : ""}. Berubah nyata = Terbangun di lapangan; berubah menurut proyeksi = Terbangun pada peta proyeksi${sat}.</div>`;
  }
  if (H.catatan?.length) h += `<ul class="hint">${H.catatan.map(c => `<li>${esc(c)}</li>`).join("")}</ul>`;
  $("pV").innerHTML = h;
  $("vLy").onchange = () => tampilTitikValidasi(false);
  $("vWarna").onchange = () => tampilTitikValidasi(false);
  tampilTitikValidasi(false);
}

async function rute() {
  const m = location.hash.match(/p=([\w.\-]+)/);
  if (m) { try { await bukaProyek(m[1]); } catch (e) { modeBaru(); $("e1").textContent = "Proyek tidak ditemukan: " + e.message; } }
  else modeBaru();
}
addEventListener("hashchange", rute);
(async () => {
  S.templat = await api("/api/templat");
  S.kelompok = await api("/api/kelompok_citra"); gambarJenis(); terapkanJenis();
  const atur = await api("/api/pengaturan");
  S.geeProject = atur.gee_project || null;
  S.luring = atur.luring?.aktif ? atur.luring : null;
  if (S.luring) {                                            // server tanpa internet: hanya citra unggahan + data lokal
    $("sumberData").innerHTML = `<option value="luring">Data lokal server (tanpa internet)</option>`;
    const g = document.querySelector("input[name=sumber][value=gee]");
    g.disabled = true; g.closest("label").title = "Tidak tersedia: server ini bekerja tanpa internet.";
    g.closest("label").querySelector("small").textContent = "Tidak tersedia di server ini karena server bekerja tanpa internet. Gunakan citra milik Anda sendiri.";
    document.querySelector("input[name=sumber][value=unggah]").checked = true;
    terapkanSumber();
  } else if (!S.geeProject) $("sumberData").value = "terbuka";       // server tanpa ID GEE -> sumber terbuka
  terapkanSumberData();
  if (atur.lbs_nasional) {
    $("lbsNamaN").textContent = atur.lbs_nasional.label;
    $("lbsKetN").textContent = (atur.lbs_nasional.keterangan || "") + " Tidak perlu mengunggah berkas; LBS dipotong otomatis sesuai wilayah kajian.";
  } else {                                                 // LBS nasional belum diatur di server
    $("rLbsN").hidden = true; document.querySelector("input[name=lbs][value=unggah]").checked = true; $("lbsUnggah").hidden = false;
  }
  $("templat").innerHTML = Object.entries(S.templat).map(([k, t]) => `<option value="${k}">${esc(t.nama)}</option>`).join("")
    + `<option value="lainnya">Lainnya (pengaturan manual)</option>`;
  await isiDaftar();
  rute();
})();
