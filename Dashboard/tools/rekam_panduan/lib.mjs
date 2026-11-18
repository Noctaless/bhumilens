// Pustaka perekam video panduan: Chrome headless via CDP + overlay kursor/klik/sorotan + perakitan video ffmpeg.
// Folder kerja (data contoh, frame, profil Chrome, hasil) = %LOCALAPPDATA%\BPN_Dashboard\rekam_panduan
// (di luar Google Drive). Lihat README.md di folder ini.
import { spawn, execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

export const SCR = process.env.REKAM_DIR || path.join(process.env.LOCALAPPDATA, "BPN_Dashboard", "rekam_panduan");
fs.mkdirSync(path.join(SCR, "rekam"), {recursive: true});
const CHROME = "C:/Program Files/Google/Chrome/Application/chrome.exe";
const FFMPEG = process.env.FFMPEG || "C:/Users/ASUS/AppData/Local/Microsoft/WinGet/Packages/Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe/ffmpeg-9.0.2-full_build/bin/ffmpeg.exe";
const PORT_DBG = 9333;
const CPS = 16;                                        // kecepatan baca keterangan (huruf/detik)
export const BASE = `http://127.0.0.1:${process.env.BHUMI_PORT || 8799}/`;
export const W = 1440, H = 900, DPR = 4 / 3;
export const sleep = ms => new Promise(r => setTimeout(r, ms));

const OVERLAY = `(() => {
  if (window.__tut) return;
  const css = \`#__cur{position:fixed;left:0;top:0;z-index:2147483647;pointer-events:none;transform:translate(-80px,-80px)}
  #__cur svg{display:block;filter:drop-shadow(0 1px 2px rgba(0,0,0,.7))}
  .__rip{position:fixed;z-index:2147483646;pointer-events:none;width:36px;height:36px;margin:-18px 0 0 -18px;border-radius:50%;
    border:3px solid #f5b642;background:rgba(245,182,66,.25);animation:__r .55s ease-out forwards}
  @keyframes __r{from{transform:scale(.3);opacity:1}to{transform:scale(1.5);opacity:0}}
  .__ring{position:fixed;z-index:2147483645;pointer-events:none;border:3px solid #f5b642;border-radius:10px;
    box-shadow:0 0 0 2px rgba(0,0,0,.35),0 0 22px rgba(245,182,66,.65);opacity:0;transition:opacity .3s}
  .__ring.on{opacity:1}\`;
  let x = -80, y = -80, cur, ring;
  const siap = () => {
    if (cur) return;
    const st = document.createElement("style"); st.textContent = css; document.head.appendChild(st);
    cur = document.createElement("div"); cur.id = "__cur";
    cur.innerHTML = '<svg width="26" height="26" viewBox="0 0 24 24"><path d="M4 2l15 9-7 1.5L8.5 20z" fill="#fff" stroke="#111" stroke-width="1.4" stroke-linejoin="round"/></svg>';
    document.body.appendChild(cur);
    ring = document.createElement("div"); ring.className = "__ring"; document.body.appendChild(ring);
  };
  document.readyState === "loading" ? document.addEventListener("DOMContentLoaded", siap) : siap();
  const ease = t => t < .5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
  window.__tut = {
    pos: () => [x, y],
    set(nx, ny) { siap(); x = nx; y = ny; cur.style.transform = \`translate(\${x - 4}px,\${y - 2}px)\`; },
    move(nx, ny, ms) {
      siap(); const x0 = x < -50 ? nx - 200 : x, y0 = y < -50 ? ny + 120 : y, t0 = performance.now();
      return new Promise(ok => { const f = now => { const t = Math.min(1, (now - t0) / ms), e = ease(t);
        this.set(x0 + (nx - x0) * e, y0 + (ny - y0) * e); t < 1 ? requestAnimationFrame(f) : ok(); }; requestAnimationFrame(f); });
    },
    rip(px, py) { const r = document.createElement("div"); r.className = "__rip"; r.style.left = px + "px"; r.style.top = py + "px";
      document.body.appendChild(r); setTimeout(() => r.remove(), 700); },
    ring(sel, pad = 4) { siap(); const el = typeof sel === "string" ? document.querySelector(sel) : sel;
      if (!el) { ring.classList.remove("on"); return; } const b = el.getBoundingClientRect();
      Object.assign(ring.style, {left: b.left - pad + "px", top: b.top - pad + "px", width: b.width + 2 * pad + "px", height: b.height + 2 * pad + "px"});
      ring.classList.add("on"); },
    unring() { ring && ring.classList.remove("on"); },
    hide() { this.set(-80, -80); },
    tilesReady() { const im = [...document.querySelectorAll("img.leaflet-tile")]; return im.every(i => i.complete); },
  };
})();`;

class CDP {
  constructor(ws) { this.ws = ws; this.id = 0; this.wait = new Map(); this.on = {};
    ws.onmessage = e => { const m = JSON.parse(e.data);
      if (m.id && this.wait.has(m.id)) { const [ok, no] = this.wait.get(m.id); this.wait.delete(m.id); m.error ? no(new Error(JSON.stringify(m.error))) : ok(m.result); }
      else if (m.method && this.on[m.method]) this.on[m.method](m.params); }; }
  send(method, params = {}) { const id = ++this.id; this.ws.send(JSON.stringify({id, method, params}));
    return new Promise((ok, no) => this.wait.set(id, [ok, no])); }
}

export async function bukaBrowser(lang = "id") {          // bahasa Chrome = teks bawaan (tombol pilih berkas)
  const prof = path.join(SCR, "rekam", "profil_chrome");
  fs.rmSync(prof, {recursive: true, force: true});
  const pr = spawn(CHROME, ["--headless=new", `--remote-debugging-port=${PORT_DBG}`, `--user-data-dir=${prof}`,
    `--window-size=${W},${H}`, "--hide-scrollbars", "--no-first-run", "--no-default-browser-check", "--disable-extensions",
    "--force-color-profile=srgb", `--lang=${lang === "en" ? "en-US" : "id-ID"}`, "about:blank"], {stdio: "ignore"});
  for (let i = 0; i < 50; i++) { try { await fetch(`http://127.0.0.1:${PORT_DBG}/json/version`); break; } catch { await sleep(200); } }
  const t = (await (await fetch(`http://127.0.0.1:${PORT_DBG}/json/list`)).json()).find(x => x.type === "page");
  const ws = new WebSocket(t.webSocketDebuggerUrl);
  await new Promise(r => ws.onopen = r);
  const c = new CDP(ws);
  const sandi = fs.readFileSync(path.resolve(import.meta.dirname, "../../pengaturan.yaml"), "utf8");
  const pw = (sandi.match(/^kata_sandi:\s*"?([^"#\r\n]+?)"?\s*(#.*)?$/m) || [])[1] || "";
  // galat JavaScript halaman selama rekaman -> konsol + rekam/galat_js.log (sekaligus uji UI)
  const fGalat = path.join(SCR, "rekam", "galat_js.log");
  const catat = t => { console.log("  ! galat halaman:", t); fs.appendFileSync(fGalat, `${new Date().toISOString()} [${lang}] ${t}\n`); };
  c.on["Runtime.exceptionThrown"] = p => catat(p.exceptionDetails?.exception?.description || p.exceptionDetails?.text);
  c.on["Runtime.consoleAPICalled"] = p => { if (p.type === "error") catat(p.args.map(a => a.value ?? a.description).join(" ")); };
  await c.send("Page.enable"); await c.send("Runtime.enable"); await c.send("Network.enable"); await c.send("DOM.enable");
  await c.send("Network.setExtraHTTPHeaders", {headers: {Authorization: "Basic " + Buffer.from("rekam:" + pw).toString("base64")}});
  await c.send("Emulation.setDeviceMetricsOverride", {width: W, height: H, deviceScaleFactor: DPR, mobile: false});
  await c.send("Page.addScriptToEvaluateOnNewDocument", {source: OVERLAY});
  const unduh = path.join(SCR, "rekam", "unduhan"); fs.mkdirSync(unduh, {recursive: true});
  await c.send("Browser.setDownloadBehavior", {behavior: "allow", downloadPath: unduh}).catch(() => {});
  return {c, tutup: () => { try { pr.kill(); } catch {} }};
}

// ---------------------------------------------------------------------------------------------
// Sesi rekaman satu video
// ---------------------------------------------------------------------------------------------
export class Rekaman {
  constructor(c, nama, lang = "id") { this.c = c; this.nama = nama; this.lang = lang; this.frames = []; this.cues = []; this.t0 = null;
    this.dir = path.join(SCR, "rekam", "frame", `${nama}_${lang}`); fs.rmSync(this.dir, {recursive: true, force: true}); fs.mkdirSync(this.dir, {recursive: true}); }
  async js(expr, awaitPromise = true) {
    const r = await this.c.send("Runtime.evaluate", {expression: expr, awaitPromise, returnByValue: true});
    if (r.exceptionDetails) throw new Error("JS: " + (r.exceptionDetails.exception?.description || r.exceptionDetails.text) + "\n" + expr.slice(0, 200));
    return r.result.value;
  }
  async buka(url, siap = "true") {
    await this.c.send("Page.navigate", {url: BASE + url});
    await sleep(800); await this.tunggu("document.readyState === 'complete'");
    await this.tunggu(siap, 60000); await this.tunggu("window.__tut && __tut.tilesReady()", 60000); await sleep(600);
  }
  async tunggu(expr, ms = 30000) {
    const t = Date.now();
    while (Date.now() - t < ms) { try { if (await this.js(`!!(${expr})`)) return; } catch {} await sleep(150); }
    throw new Error(`[${this.nama}] menunggu terlalu lama: ${expr}`);
  }
  async tiles(ms = 60000) { await sleep(300); await this.tunggu("__tut.tilesReady()", ms); await sleep(400); }
  async mulai() {
    let n = 0;
    this.c.on["Page.screencastFrame"] = async p => {
      const t = Date.now(); const f = path.join(this.dir, `f${String(n++).padStart(5, "0")}.jpg`);
      fs.writeFileSync(f, Buffer.from(p.data, "base64")); this.frames.push([t, f]);
      this.c.send("Page.screencastFrameAck", {sessionId: p.sessionId}).catch(() => {});
    };
    await this.c.send("Page.startScreencast", {format: "jpeg", quality: 92, maxWidth: W * DPR, maxHeight: H * DPR, everyNthFrame: 1});
    await this.js("__tut.set(-80,-80)");
    // pancing satu frame awal
    await this.js("document.body.style.outline='0px solid transparent'; void document.body.offsetWidth");
    for (let i = 0; i < 40 && !this.frames.length; i++) await sleep(50);
    this.t0 = this.frames.length ? this.frames[0][0] : Date.now();
  }
  now() { return (Date.now() - this.t0) / 1000; }
  // keterangan (teks Indonesia & Inggris) mulai sekarang sampai keterangan berikutnya
  // teks sesuai bahasa rekaman (UI dan keterangan video mengikuti bahasa yang sama)
  L(id, en) { return this.lang === "en" ? en : id; }
  // Keterangan ditahan minimal sesuai kecepatan baca (CPS huruf/detik, 2,5-10 dtk) sebelum keterangan berikutnya
  // atau akhir video, agar kalimat panjang sempat terbaca (dulu bisa hanya 2-3 dtk untuk 100+ huruf).
  async tahanCap() {
    if (this.capT == null) return;
    const sisa = Math.min(10, Math.max(2.5, this.capLen / CPS)) - (this.now() - this.capT);
    if (sisa > 0) await sleep(sisa * 1000);
  }
  async cap(id, en, jeda = 0) {
    await this.tahanCap();
    this.cues.push({t: this.now(), id, en}); this.capT = this.now(); this.capLen = (this.lang === "en" ? en : id).length;
    if (jeda) await sleep(jeda);
  }
  async bab(id, en) { this.cues.push({t: this.now(), bab: true, id, en}); }
  async kotak(sel) {
    return this.js(`(() => { const el = document.querySelector(${JSON.stringify(sel)}); if (!el) return null;
      const b = el.getBoundingClientRect(); return [b.left, b.top, b.width, b.height]; })()`);
  }
  async lihat(sel) {        // gulir elemen ke tengah panel bila di luar layar
    const ok = await this.js(`(() => { const el = document.querySelector(${JSON.stringify(sel)}); if (!el) return false;
      const b = el.getBoundingClientRect(); if (b.top < 100 || b.bottom > innerHeight - 20) { el.scrollIntoView({behavior: "smooth", block: "center"}); return "gulir"; } return true; })()`);
    if (!ok) throw new Error(`[${this.nama}] elemen tidak ada: ${sel}`);
    if (ok === "gulir") await sleep(700);
  }
  async ke(sel, ms = 700, dx = 0.5, dy = 0.5) {
    await this.lihat(sel); const [l, t, w, h] = await this.kotak(sel);
    const x = l + w * dx, y = t + h * dy; await this.js(`__tut.move(${x},${y},${ms})`);
    await this.c.send("Input.dispatchMouseEvent", {type: "mouseMoved", x, y}); return [x, y];
  }
  async keXY(x, y, ms = 700) { await this.js(`__tut.move(${x},${y},${ms})`); await this.c.send("Input.dispatchMouseEvent", {type: "mouseMoved", x, y}); }
  async klikXY(x, y) {
    await this.js(`__tut.rip(${x},${y})`);
    await this.c.send("Input.dispatchMouseEvent", {type: "mousePressed", x, y, button: "left", clickCount: 1});
    await sleep(60);
    await this.c.send("Input.dispatchMouseEvent", {type: "mouseReleased", x, y, button: "left", clickCount: 1});
  }
  async klik(sel, {ms = 700, jeda = 600, dx = 0.5, dy = 0.5} = {}) { const [x, y] = await this.ke(sel, ms, dx, dy); await sleep(120); await this.klikXY(x, y); await sleep(jeda); }
  async ketik(sel, teks, cps = 14) {
    await this.klik(sel, {jeda: 200});
    await this.js(`(() => { const el = document.querySelector(${JSON.stringify(sel)}); el.select?.(); })()`);
    for (const ch of teks) { await this.c.send("Input.insertText", {text: ch}); await sleep(1000 / cps); }
    await sleep(300);
  }
  async pilih(sel, nilai, jeda = 700) {         // <select>: popup asli tidak terekam headless -> set nilai + change
    await this.klik(sel, {jeda: 250});
    await this.js(`(() => { const el = document.querySelector(${JSON.stringify(sel)}); el.value = ${JSON.stringify(String(nilai))};
      el.dispatchEvent(new Event("input", {bubbles: true})); el.dispatchEvent(new Event("change", {bubbles: true})); el.blur(); })()`);
    await sleep(jeda);
  }
  async unggah(sel, berkas, jeda = 400) {
    await this.klik(sel, {jeda: 300, dx: 0.18});
    const doc = await this.c.send("DOM.getDocument", {depth: 1});
    const q = await this.c.send("DOM.querySelector", {nodeId: doc.root.nodeId, selector: sel});
    await this.c.send("DOM.setFileInputFiles", {nodeId: q.nodeId, files: [].concat(berkas)});
    await sleep(jeda);
  }
  async sorot(sel, ms = 1500, pad = 4) { await this.lihat(sel); await this.js(`__tut.ring(${JSON.stringify(sel)}, ${pad})`); await sleep(ms); await this.js("__tut.unring()"); }
  async sorotNyala(sel, pad = 4) { await this.lihat(sel); await this.js(`__tut.ring(${JSON.stringify(sel)}, ${pad})`); }
  async sorotMati() { await this.js("__tut.unring()"); }
  async gulir(sel, dy, ms = 700) { await this.js(`document.querySelector(${JSON.stringify(sel)}).scrollBy({top: ${dy}, behavior: "smooth"})`); await sleep(ms); }

  // elemen dalam 'dalam' yang teksnya persis 'teks' -> selector unik
  async teks(dalam, teks, tag = '*') {
    const id = 't' + Math.random().toString(36).slice(2, 8);
    const ok = await this.js();
    if (!ok) throw new Error('[' + this.nama + '] teks tidak ada: ' + teks);
    return '[data-tut="' + id + '"]';
  }
  async petaXY(lat, lng) {
    return this.js();
  }
  async klikPeta(lat, lng, ms = 600) { const [x, y] = await this.petaXY(lat, lng); await this.keXY(x, y, ms); await sleep(100); await this.klikXY(x, y); await sleep(350); }
  async geser(sel, nilai, ms = 1200) {          // slider: kursor ikut bergerak sambil nilai berubah
    const [l, t, w, h] = await this.kotak(sel);
    const v0 = +(await this.js());
    const xv = v => l + 8 + (w - 16) * v;
    await this.keXY(xv(v0), t + h / 2, 500); await this.js();
    const n = Math.round(ms / 40);
    for (let i = 1; i <= n; i++) { const v = v0 + (nilai - v0) * i / n;
      await this.js();
      await sleep(40); }
  }
  async seret(x0, y0, x1, y1, ms = 1000) {
    await this.keXY(x0, y0, 600); await this.js();
    await this.c.send('Input.dispatchMouseEvent', {type: 'mousePressed', x: x0, y: y0, button: 'left', clickCount: 1});
    const n = Math.round(ms / 40);
    for (let i = 1; i <= n; i++) { const x = x0 + (x1 - x0) * i / n, y = y0 + (y1 - y0) * i / n;
      await this.js(); await this.c.send('Input.dispatchMouseEvent', {type: 'mouseMoved', x, y, button: 'left', buttons: 1}); await sleep(40); }
    await this.c.send('Input.dispatchMouseEvent', {type: 'mouseReleased', x: x1, y: y1, button: 'left', clickCount: 1});
  }
  async terbang(lat, lng, z, ms = 1500) { await this.js(); await sleep(ms + 300); await this.tiles(); }
  // elemen di dalam 'dalam' yang teksnya persis 'teks' -> selector unik
  async teks(dalam, teks, tag = "*") {
    const id = "t" + Math.random().toString(36).slice(2, 8);
    const ok = await this.js(`(() => { const el = [...document.querySelectorAll(${JSON.stringify(dalam + " " + tag)})].find(e => e.textContent.trim() === ${JSON.stringify(teks)});
      if (!el) return false; el.dataset.tut = "${id}"; return true; })()`);
    if (!ok) throw new Error(`[${this.nama}] teks tidak ada: ${teks}`);
    return `[data-tut="${id}"]`;
  }
  async petaXY(lat, lng) {
    return this.js(`(() => { const p = map.latLngToContainerPoint([${lat}, ${lng}]), b = document.getElementById("map").getBoundingClientRect();
      return [b.left + p.x, b.top + p.y]; })()`);
  }
  async klikPeta(lat, lng, ms = 600) { const [x, y] = await this.petaXY(lat, lng); await this.keXY(x, y, ms); await sleep(100); await this.klikXY(x, y); await sleep(350); }
  async geser(sel, nilai, ms = 1200) {          // slider: kursor ikut bergerak sambil nilai berubah
    const [l, t, w, h] = await this.kotak(sel);
    const v0 = +(await this.js(`document.querySelector(${JSON.stringify(sel)}).value`));
    const xv = v => l + 8 + (w - 16) * v, y = t + h / 2;
    await this.keXY(xv(v0), y, 500); await this.js(`__tut.rip(${xv(v0)}, ${y})`);
    const n = Math.round(ms / 40);
    for (let i = 1; i <= n; i++) { const v = v0 + (nilai - v0) * i / n;
      await this.js(`(() => { const el = document.querySelector(${JSON.stringify(sel)}); el.value = ${v}; el.dispatchEvent(new Event("input", {bubbles: true})); __tut.set(${xv(v)}, ${y}); })()`);
      await sleep(40); }
  }
  async seret(x0, y0, x1, y1, ms = 1000) {
    await this.keXY(x0, y0, 600); await this.js(`__tut.rip(${x0}, ${y0})`);
    await this.c.send("Input.dispatchMouseEvent", {type: "mousePressed", x: x0, y: y0, button: "left", clickCount: 1});
    const n = Math.round(ms / 40);
    for (let i = 1; i <= n; i++) { const x = x0 + (x1 - x0) * i / n, y = y0 + (y1 - y0) * i / n;
      await this.js(`__tut.set(${x}, ${y})`); await this.c.send("Input.dispatchMouseEvent", {type: "mouseMoved", x, y, button: "left", buttons: 1}); await sleep(40); }
    await this.c.send("Input.dispatchMouseEvent", {type: "mouseReleased", x: x1, y: y1, button: "left", clickCount: 1});
  }
  async terbang(lat, lng, z, ms = 1500) { await this.js(`map.flyTo([${lat}, ${lng}], ${z}, {duration: ${ms / 1000}}), 0`); await sleep(ms + 300); await this.tiles(); }
  async selesai(ekor = 1200) {
    await this.tahanCap(); await sleep(ekor); await this.c.send("Page.stopScreencast"); delete this.c.on["Page.screencastFrame"];
    const akhir = this.now(); await sleep(300); return this.rakit(akhir);
  }
  rakit(akhir) {
    const out = path.join(SCR, "rekam", "hasil"); fs.mkdirSync(out, {recursive: true});
    const fr = this.frames.filter(f => fs.existsSync(f[1]));
    const lines = ["ffconcat version 1.0"];
    fr.forEach(([t, f], i) => { const t1 = i + 1 < fr.length ? fr[i + 1][0] : this.t0 + akhir * 1000;
      lines.push(`file '${f.replace(/\\/g, "/")}'`, `duration ${Math.max(0.001, (t1 - t) / 1000).toFixed(3)}`); });
    lines.push(`file '${fr.at(-1)[1].replace(/\\/g, "/")}'`);
    const lst = path.join(this.dir, "daftar.txt"); fs.writeFileSync(lst, lines.join("\n"));
    const mp4 = path.join(out, `${this.nama}.${this.lang}.mp4`);
    execFileSync(FFMPEG, ["-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
      "-vf", "fps=30,scale=1920:1200:flags=lanczos,format=yuv420p", "-c:v", "libx264", "-preset", "slow", "-crf", "24",
      "-tune", "stillimage", "-movflags", "+faststart", "-an", mp4]);
    // keterangan -> VTT (id & en) + bab
    const cues = this.cues.filter(c => !c.bab), bab = this.cues.filter(c => c.bab);
    const ts = s => { const ms = Math.round(s * 1000), h = Math.floor(ms / 3600000), m = Math.floor(ms / 60000) % 60, d = Math.floor(ms / 1000) % 60;
      return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:${String(d).padStart(2, "0")}.${String(ms % 1000).padStart(3, "0")}`; };
    for (const lg of [this.lang]) {
      const v = ["WEBVTT", ""]; cues.forEach((c, i) => { const t1 = i + 1 < cues.length ? cues[i + 1].t : akhir;
        v.push(String(i + 1), `${ts(c.t)} --> ${ts(Math.max(c.t + 0.5, t1))}`, c[lg], ""); });
      fs.writeFileSync(path.join(out, `${this.nama}.${lg}.vtt`), v.join("\n"));
    }
    const meta = {nama: this.nama, lang: this.lang, durasi: Math.round(akhir * 10) / 10, bab: bab.map(b => ({t: Math.round(b.t * 10) / 10, teks: b[this.lang]}))};
    fs.writeFileSync(path.join(out, `${this.nama}.${this.lang}.json`), JSON.stringify(meta, null, 1));
    console.log(`  ${this.nama} [${this.lang}]: ${fr.length} frame, ${akhir.toFixed(1)} dtk, ${(fs.statSync(mp4).size / 1048576).toFixed(1)} MB`);
    return meta;
  }
}
