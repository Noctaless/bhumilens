// =============================================================================
// BhumiLens — Panduan video (cara pakai dashboard)
// -----------------------------------------------------------------------------
// Daftar video dibaca dari panduan/daftar.json. Setiap video direkam dua kali: tampilan dan teks
// keterangan bahasa Indonesia (<id>.id.mp4/.vtt) dan Inggris (<id>.en.mp4/.vtt); yang diputar mengikuti
// pilihan bahasa tampilan.
// Video dibuat ulang dengan perekam otomatis (Chrome headless + ffmpeg) bila tampilan berubah.
// Halaman dibuka lewat tautan "Panduan" di kepala halaman atau alamat ?panduan[=<id video>].
// Sengaja tidak memakai #hash karena #hash dipakai untuk membuka proyek.
// =============================================================================
(function () {
  const EN = window.BAHASA === "en";
  const T = EN
    ? {link: "Guide", judul: "Video guide", sub: "Short videos on how to use BhumiLens. Captions appear below the video.",
       tutup: "Close", bab: "Sections", teksVideo: "Show captions on the video", lanjut: "Next video", sebelum: "Previous",
       gagal: "The video list could not be loaded.", detik: "s", menit: "min"}
    : {link: "Panduan", judul: "Panduan video", sub: "Video singkat cara memakai BhumiLens. Teks keterangan tampil di bawah video.",
       tutup: "Tutup", bab: "Bagian video", teksVideo: "Tampilkan teks di atas video", lanjut: "Video berikutnya", sebelum: "Sebelumnya",
       gagal: "Daftar video tidak dapat dimuat.", detik: "dtk", menit: "mnt"};
  const L = EN ? "en" : "id";
  const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const jam = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
  const lama = s => s < 60 ? `${Math.round(s)} ${T.detik}` : `${Math.floor(s / 60)} ${T.menit} ${Math.round(s % 60)} ${T.detik}`;
  let daftar = null, aktif = -1;

  const el = document.createElement("div");
  el.id = "panduan"; el.setAttribute("role", "dialog"); el.setAttribute("aria-label", T.judul);
  el.innerHTML = `<div class="pd-kepala"><div><h2>${T.judul}</h2><span class="hint">${T.sub}</span></div>
      <div class="sp"></div><button class="ghost" id="pdTutup">${T.tutup}</button></div>
    <div class="pd-isi"><nav class="pd-daftar" id="pdDaftar"></nav>
      <section class="pd-main" id="pdMain">
        <h3 id="pdJudul"></h3><p class="hint" id="pdRingkas"></p>
        <div class="pd-video"><video id="pdVideo" controls preload="metadata" playsinline></video></div>
        <div class="pd-teks" id="pdTeks" aria-live="polite"></div>
        <label class="pd-opsi"><input type="checkbox" id="pdTampil"> ${T.teksVideo}</label>
        <h4>${T.bab}</h4><ol class="pd-bab" id="pdBab"></ol>
        <div class="pd-nav"><button class="ghost" id="pdSebelum">← ${T.sebelum}</button><button id="pdLanjut">${T.lanjut} →</button></div>
      </section></div>`;
  document.body.appendChild(el);
  const $ = id => document.getElementById(id), vid = $("pdVideo");

  // Tautan di kepala halaman (sebelum "Tentang metode")
  const a = document.createElement("a");
  a.className = "lk tb"; a.id = "bPanduan"; a.href = "?panduan"; a.title = T.judul;
  a.innerHTML = `<svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="6.6" fill="none" stroke="currentColor" stroke-width="1.5"/><path d="M6.6 5.4v5.2L10.8 8z" fill="currentColor"/></svg><span>${T.link}</span>`;
  a.onclick = e => { e.preventDefault(); buka(); };
  const ref = document.getElementById("bTentang");
  ref.parentNode.insertBefore(a, ref);

  async function muat() {
    if (daftar) return true;
    try { daftar = (await (await fetch("panduan/daftar.json", {cache: "no-cache"})).json()).video; return true; }
    catch (e) { $("pdDaftar").innerHTML = `<div class="err">✕ ${T.gagal}</div>`; return false; }
  }
  async function buka(id) {
    el.classList.add("show"); document.body.classList.add("pd-buka");
    if (!(await muat())) return;
    $("pdDaftar").innerHTML = daftar.map((v, i) => `<button class="pd-kartu" data-i="${i}">
        <span class="no">${i + 1}</span><span class="j"><b>${esc(v.judul[L])}</b><small>${esc(v.ringkas[L])}</small></span>
        <span class="dur">${jam(v.durasi[L])}</span></button>`).join("");
    const i = Math.max(0, daftar.findIndex(v => v.id === id));
    pilih(id || aktif < 0 ? i : aktif, false);
  }
  function tutup() {
    vid.pause(); el.classList.remove("show"); document.body.classList.remove("pd-buka");
    if (typeof map !== "undefined") map.invalidateSize();        // peta Leaflet sempat disembunyikan
    if (new URLSearchParams(location.search).has("panduan")) history.replaceState(null, "", location.pathname + location.hash);
  }
  function pilih(i, putar = true) {
    aktif = i; const v = daftar[i];
    document.querySelectorAll(".pd-kartu").forEach(k => k.classList.toggle("on", +k.dataset.i === i));
    $("pdJudul").textContent = `${i + 1}. ${v.judul[L]}`;
    $("pdRingkas").textContent = `${v.ringkas[L]} (${lama(v.durasi[L])})`;
    vid.innerHTML = `<source src="panduan/${v.id}.${L}.mp4" type="video/mp4">
      <track kind="subtitles" srclang="${L}" label="${EN ? "English" : "Indonesia"}" src="panduan/${v.id}.${L}.vtt" default>`;
    vid.load();
    const tr = vid.textTracks[0];
    if (tr) { tr.mode = $("pdTampil").checked ? "showing" : "hidden"; tr.oncuechange = () => tampilTeks(tr); }
    $("pdTeks").textContent = "";
    $("pdBab").innerHTML = v.bab[L].map(b => `<li><button data-t="${b.t}"><span class="t">${jam(b.t)}</span>${esc(b.teks)}</button></li>`).join("");
    $("pdSebelum").disabled = i === 0; $("pdLanjut").disabled = i === daftar.length - 1;
    if (putar) vid.play().catch(() => {});
  }
  function tampilTeks(tr) {
    const c = tr.activeCues && tr.activeCues[0];
    if (c) $("pdTeks").textContent = c.text;
  }
  vid.addEventListener("timeupdate", () => {
    const v = daftar?.[aktif]; if (!v) return;
    let k = -1; v.bab[L].forEach((b, j) => { if (vid.currentTime >= b.t - 0.05) k = j; });
    document.querySelectorAll("#pdBab button").forEach((b, j) => b.classList.toggle("on", j === k));
  });
  $("pdDaftar").onclick = e => { const k = e.target.closest(".pd-kartu"); if (k) pilih(+k.dataset.i); };
  $("pdBab").onclick = e => { const b = e.target.closest("button[data-t]"); if (b) { vid.currentTime = +b.dataset.t; vid.play().catch(() => {}); } };
  $("pdTampil").onchange = () => { const tr = vid.textTracks[0]; if (tr) tr.mode = $("pdTampil").checked ? "showing" : "hidden"; };
  $("pdSebelum").onclick = () => aktif > 0 && pilih(aktif - 1);
  $("pdLanjut").onclick = () => aktif < daftar.length - 1 && pilih(aktif + 1);
  $("pdTutup").onclick = tutup;
  document.addEventListener("keydown", e => { if (e.key === "Escape" && el.classList.contains("show")) tutup(); });

  const q = new URLSearchParams(location.search);
  if (q.has("panduan")) buka(q.get("panduan") || undefined);
})();
