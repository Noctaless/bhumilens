"""
=====================================================================================
01C_SAMPEL_KONSENSUS.PY — SAMPEL LATIH OTOMATIS DARI KESEPAKATAN DYNAMIC WORLD + LBS
=====================================================================================
Apa yang dilakukan? (opsi "konsensus"; pengganti 01_ekstrak_sampel.py / 01b)
    Dynamic World (DW) dan LBS berperan sebagai "juri" yang menunjuk piksel contoh.
    Masukan model tetap murni nilai citra + DEM (fitur yang sama dengan opsi lain).
      1. Per tahun, piksel diberi label bila juri sepakat (ambang di config.KONSENSUS):
           1 Badan Air   : DW air (band 11 = 13), yakin & konsisten, MNDWI kemarau > 0
           2 Terbangun   : DW terbangun, syarat lebih ketat, NDVI kemarau rendah, di luar LBS
           3 Veg.Tertutup: DW pohon, yakin & konsisten, NDVI kemarau tinggi, di luar LBS
           (saringan NDVI/MNDWI dilewati bila citra tidak punya band NIR/SWIR; "kemarau" =
            musim pertama bila tidak ada musim bernama kemarau)
           4 Kelas 4     : (a) di dalam LBS bagian "sampel" & DW bukan air/terbangun
                           (b) di luar LBS & DW kelompok kelas 4 (rumput/semak/tanaman/tanah)
         Sub-sumber diambil berimbang: kelas 4 = separuh (a), separuh (b); air = separuh
         di dalam AoI, separuh di luar (laut tidak mendominasi).
      2. Sampel diambil PER TAHUN (tidak harus stabil antartahun): hutan 2016 dilatih
         dengan contoh hutan 2016 sendiri.
      3. Sebaran & format sama dengan 01b (blok 1 km, maks MAKS_PER_BLOK per blok,
         SAMPEL_PER_KELAS per kelas per tahun) -> 02..06 dipakai tanpa perubahan.

Opsi "gabungan" (set SUMBER_SAMPEL=gabungan): sama seperti di atas + piksel di dalam poligon
    digitasi berperan "latih" (kolom peran di POLIGON_UJI), diberi bobot GABUNGAN_PORSI_POLIGON
    per kelas per tahun. Poligon "uji" tidak disentuh -> akurasi (06) hanya dari poligon uji.

Output (folder output/opsi_konsensus/ atau output/opsi_gabungan/):
    sampel_konsensus_<tahun>.tif   label juri (0 = tidak dipakai), untuk dicek di QGIS
    lbs_pembagian.gpkg             poligon LBS + kolom peran (sampel / uji)
    sampel_latih.csv               piksel terpilih + fitur (masukan 02_latih_rf.py)
    sampel_latih_titik.gpkg        titik sampel terpilih (cek visual)
    rekap_sampel_konsensus.csv     luas lolos juri & jumlah sampel per sub-sumber per tahun
Cara: set SUMBER_SAMPEL=konsensus  lalu  jalankan.bat src\\01c_sampel_konsensus.py
=====================================================================================
"""
from config import *
import numpy as np, pandas as pd, geopandas as gpd, rasterio
from rasterio.features import rasterize
from features import fitur_potongan, buka_tahun, tutup, nama_fitur, ada_dem

if SUMBER_SAMPEL not in ("konsensus", "gabungan"):
    raise SystemExit(f"SUMBER_SAMPEL = '{SUMBER_SAMPEL}'. Jalankan dulu:  set SUMBER_SAMPEL=konsensus  (atau gabungan)")
GABUNGAN = SUMBER_SAMPEL == "gabungan"
if GABUNGAN:
    # Opsi gabungan: sampel konsensus + poligon digitasi berperan "latih" (poligon "uji" tidak disentuh)
    PL = gpd.read_file(POLIGON_UJI)
    if KOLOM_PERAN not in PL.columns:
        raise SystemExit(f"Opsi gabungan butuh kolom '{KOLOM_PERAN}' (latih/uji) di {POLIGON_UJI.name} "
                         "(tools/siapkan_poligon_digitasi.py --latih_pembanding ...)")
    PL = PL[PL[KOLOM_PERAN] == "latih"]
    print(f"opsi gabungan: {len(PL)} poligon latih ditambahkan (porsi {GABUNGAN_PORSI_POLIGON:.0%} per kelas per tahun)")
kurang = [str(f) for f in [*DW.values(), LBS] if not f.exists()]
if kurang:
    raise SystemExit("File belum ada:\n  " + "\n  ".join(kurang))
rng = np.random.default_rng(SEED)
NAMA = nama_fitur()
TAHUN = tahun_list()
A = KONSENSUS
print(f"fitur: {len(NAMA)} | DEM: {'ADA' if ada_dem() else 'tidak ada'}")

# Sub-sumber (kode internal) -> kelas akhir, dan porsi kuota kelasnya
SUB = {11: ("Badan Air - dalam AoI", 1, .5), 12: ("Badan Air - luar AoI", 1, .5),
       2: ("Terbangun (DW)", 2, 1.), 3: ("Vegetasi Tertutup (DW)", 3, 1.),
       41: ("Kelas 4 - dalam LBS", 4, .5), 42: ("Kelas 4 - luar LBS (DW)", 4, .5)}
SUB_POLIGON = 9                                        # kode sub-sumber poligon digitasi (opsi gabungan)
NAMA_SUB = {k: v[0] for k, v in SUB.items()} | {SUB_POLIGON: "Poligon digitasi (latih)"}

# =============================================================================
# BAGIAN 1: Raster bantu (AoI, LBS dibagi dua)
# =============================================================================
# Komposit acuan untuk saringan spektral: musim "kemarau" bila ada, selain itu musim pertama
# (citra satu musim / unggahan pengguna)
MUSIM_INDEKS = {th: ("kemarau" if "kemarau" in CITRA[th] else next(iter(CITRA[th]))) for th in TAHUN}
ref = rasterio.open(CITRA[TAHUN[0]][MUSIM_INDEKS[TAHUN[0]]])
H, W, TR, CRS = ref.height, ref.width, ref.transform, ref.crs
aoi = (rasterize(((g, 1) for g in gpd.read_file(BATAS_AOI).to_crs(CRS).geometry), (H, W), transform=TR, dtype="uint8")
       .astype(bool) if BATAS_AOI.exists() else np.ones((H, W), bool))
lbs = gpd.read_file(LBS, layer=LBS_LAYER).to_crs(CRS)
lbs["geometry"] = lbs.geometry.make_valid()
lbs["peran"] = np.where(rng.random(len(lbs)) < LBS_PORSI_SAMPEL, "sampel", "uji")
lbs[["WADMKK", "LUASHA", "peran", "geometry"]].to_file(CEK / "lbs_pembagian.gpkg", driver="GPKG")
lbs_semua = rasterize(((g, 1) for g in lbs.geometry), (H, W), transform=TR, dtype="uint8").astype(bool)
lbs_sampel = rasterize(((g, 1) for g in lbs.geometry[lbs.peran == "sampel"]), (H, W), transform=TR,
                       dtype="uint8").astype(bool)
print(f"LBS: {len(lbs):,} poligon -> {(lbs.peran == 'sampel').sum():,} untuk sampel, {(lbs.peran == 'uji').sum():,} disimpan untuk uji")
# Saringan spektral hanya dipakai bila band-nya ada. Citra tanpa NIR (mis. RGB foto udara/drone)
# atau tanpa SWIR (mis. PlanetScope) -> saringan itu dilewati, juri = DW + LBS saja (lebih longgar).
ADA_NDVI = {"red", "nir"} <= set(BAND)
ADA_MNDWI = {"green", "swir1"} <= set(BAND)
if not (ADA_NDVI and ADA_MNDWI):
    print(f"[PERINGATAN] band {BAND}: saringan {'NDVI ' if not ADA_NDVI else ''}"
          f"{'MNDWI ' if not ADA_MNDWI else ''}dilewati -> sampel hanya dari kesepakatan DW + LBS")


def indeks_kemarau(th):
    """-> (NDVI, MNDWI, piksel valid) dari komposit acuan; indeks = None bila band tidak ada."""
    with rasterio.open(CITRA[th][MUSIM_INDEKS[th]]) as s:
        baca = lambda b: s.read(BAND.index(b) + 1).astype("f4")
        with np.errstate(divide="ignore", invalid="ignore"):
            ndvi = (lambda n, r: (n - r) / (n + r))(baca("nir"), baca("red")) if ADA_NDVI else None
            mndwi = (lambda g, w: (g - w) / (g + w))(baca("green"), baca("swir1")) if ADA_MNDWI else None
        valid = np.isfinite(ndvi) if ndvi is not None else (s.read(1) != NODATA_CITRA)
    return ndvi, mndwi, valid


def saring(indeks, syarat):
    """Syarat spektral; True (tidak menyaring) bila indeksnya tidak tersedia."""
    return syarat(indeks) if indeks is not None else True


# =============================================================================
# BAGIAN 2: Label juri per tahun
# =============================================================================
label, rekap = {}, []
for th in TAHUN:
    with rasterio.open(DW[th]) as s:
        if (s.width, s.height, s.transform) != (W, H, TR):
            raise SystemExit(f"Grid {DW[th].name} beda dengan citra")
        lab9, k4p, p, k4m, kons, nobs = (s.read(i) for i in range(10, 16))
    ndvi, mndwi, valid = indeks_kemarau(th)
    ok = (nobs != 255) & (nobs >= A["nobs_min"]) & valid
    sepakat = ok & (k4p == k4m)
    yakin = lambda kls, pm, km: sepakat & (k4p == kls) & (p >= pm) & (kons >= km)

    air = yakin(1, A["air_p"], A["air_kons"]) & saring(mndwi, lambda x: x > A["air_mndwi_min"])
    bgn = yakin(2, A["bgn_p"], A["bgn_kons"]) & saring(ndvi, lambda x: x < A["bgn_ndvi_maks"]) & ~lbs_semua
    veg = yakin(3, A["veg_p"], A["veg_kons"]) & saring(ndvi, lambda x: x > A["veg_ndvi_min"]) & ~lbs_semua
    k4a = ok & lbs_sampel & ~np.isin(k4p, [1, 2]) & ~np.isin(k4m, [1, 2])
    k4b = yakin(4, A["k4_p"], A["k4_kons"]) & ~lbs_semua

    lab = np.zeros((H, W), np.uint8)
    for kode, m in [(11, air & aoi), (12, air & ~aoi), (2, bgn), (3, veg), (41, k4a), (42, k4b)]:
        lab[m] = kode
    label[th] = lab
    akhir = np.zeros_like(lab)
    for kode, (_, k, _) in SUB.items():
        akhir[lab == kode] = k
    prof = ref.profile | dict(count=1, dtype="uint8", nodata=0, compress="lzw", tiled=True, blockxsize=256, blockysize=256)
    prof.pop("photometric", None)
    with rasterio.open(CEK / f"sampel_konsensus_{th}.tif", "w", **prof) as o:
        o.write(akhir, 1); o.write_colormap(1, WARNA)
    area = luas_piksel_ha_baris(ref)
    for kode, (nm, k, _) in SUB.items():
        rekap.append({"tahun": th, "sub": kode, "sumber": nm, "kelas": k, "lolos_juri_ha": round(luas_ha(lab == kode, area), 1)})
    print(f"{th}: lolos juri (ha) " + ", ".join(f"{SUB[r['sub']][0]} {r['lolos_juri_ha']:,.0f}" for r in rekap if r["tahun"] == th))

# =============================================================================
# BAGIAN 3: Ambil sampel tersebar per sub-sumber + baca fitur (sama dengan 01b)
# =============================================================================
tabel = []
for th in TAHUN:
    ds = buka_tahun(th)
    flat = label[th].ravel()
    idx = np.flatnonzero(flat)
    idx = idx[rng.permutation(len(idx))]
    sub = flat[idx]
    rows, cols = np.divmod(idx, W)
    blok = (rows // BLOK_PX) * (W // BLOK_PX + 1) + cols // BLOK_PX
    keep = pd.DataFrame({"s": sub, "b": blok}).groupby(["s", "b"]).cumcount().values < MAKS_PER_BLOK
    sub, rows, cols, blok = sub[keep], rows[keep], cols[keep], blok[keep]
    kuota = np.array([int(SAMPEL_PER_KELAS * SUB[s][2]) for s in sub])
    keep = pd.Series(sub).groupby(sub).cumcount().values < kuota
    sub, rows, cols, blok = sub[keep], rows[keep], cols[keep], blok[keep]
    kls = np.array([SUB[s][1] for s in sub])
    idp = np.array([f"blok{b}" for b in blok], dtype=object)

    if GABUNGAN:
        # Piksel di dalam poligon latih tahun ini. Karena jumlahnya kecil, tiap piksel diulang
        # sehingga porsinya = GABUNGAN_PORSI_POLIGON dari sampel kelas itu (setara bobot).
        G = PL[PL[KOLOM_TAHUN] == th].to_crs(CRS).reset_index(drop=True)
        gk, _ = kikis_tepi(G.geometry)
        lid = rasterize(((g, i + 1) for i, g in enumerate(gk)), (H, W), transform=TR, dtype="int32")
        pr, pc = np.nonzero(lid)
        pi = lid[pr, pc] - 1
        pk, pid = G[KOLOM_KELAS].values[pi].astype(int), G[KOLOM_ID].values[pi]
        ulang = np.ones(len(pk), int)
        for k in CLASSES:
            nk, mk = (kls == k).sum(), (pk == k).sum()
            if mk:
                ulang[pk == k] = max(1, round(GABUNGAN_PORSI_POLIGON / (1 - GABUNGAN_PORSI_POLIGON) * nk / mk))
        rows = np.concatenate([rows, np.repeat(pr, ulang)]); cols = np.concatenate([cols, np.repeat(pc, ulang)])
        sub = np.concatenate([sub, np.full(ulang.sum(), SUB_POLIGON)])
        kls = np.concatenate([kls, np.repeat(pk, ulang)])
        idp = np.concatenate([idp, np.repeat(np.array([f"pol{i}" for i in pid], dtype=object), ulang)])
        rekap.append({"tahun": th, "sub": SUB_POLIGON, "sumber": NAMA_SUB[SUB_POLIGON], "kelas": 0,
                      "lolos_juri_ha": round(len(pk) * abs(TR.a * TR.e) / 1e4, 1)})
        print(f"  {th}: poligon latih {len(G)} -> {len(pk)} piksel unik, diulang -> {ulang.sum()} sampel "
              f"(ulang per kelas: { {k: int(ulang[pk == k][0]) for k in CLASSES if (pk == k).any()} })")

    X = np.full((len(sub), len(NAMA)), np.nan, np.float32)
    ok = np.zeros(len(sub), bool)
    for r0 in range(0, H, BARIS_PER_POTONGAN):
        n = min(BARIS_PER_POTONGAN, H - r0)
        sel = np.flatnonzero((rows >= r0) & (rows < r0 + n))
        if len(sel) == 0:
            continue
        F, valid = fitur_potongan(ds, r0, n)
        X[sel] = F[:, rows[sel] - r0, cols[sel]].T
        ok[sel] = valid[rows[sel] - r0, cols[sel]]
        print(f"  {th}: baris {r0 + n}/{H}", end="\r")
    tutup(ds)
    xs, ys = rasterio.transform.xy(TR, rows[ok], cols[ok])
    df = pd.DataFrame(X[ok], columns=NAMA)
    df.insert(0, "baris", rows[ok]); df.insert(1, "kolom", cols[ok])
    df.insert(0, "tahun", th)
    df.insert(0, "kelas", kls[ok])
    df.insert(0, "id_poligon", idp[ok])
    df["sub"] = sub[ok]
    df["_x"], df["_y"] = xs, ys
    tabel.append(df)
    for r in (x for x in rekap if x["tahun"] == th):
        m = df["sub"] == r["sub"]
        r["n_sampel"], r["n_blok"] = int(m.sum()), int(df.loc[m, "id_poligon"].nunique())
    print()

# =============================================================================
# BAGIAN 4: Simpan
# =============================================================================
S = pd.concat(tabel, ignore_index=True)
gpd.GeoDataFrame(S[["id_poligon", "kelas", "tahun"]].assign(nama_kelas=S.kelas.map(CLASSES), sumber=S["sub"].map(NAMA_SUB)),
                 geometry=gpd.points_from_xy(S._x, S._y), crs=CRS).to_file(CEK / "sampel_latih_titik.gpkg", driver="GPKG")
S.drop(columns=["_x", "_y", "sub"]).to_csv(PROSES / "sampel_latih.csv", index=False)
R = pd.DataFrame(rekap)
R.to_csv(PROSES / "rekap_sampel_konsensus.csv", index=False, encoding="utf-8-sig")
print(R.to_string(index=False))
print("\nTotal sampel per kelas per tahun:")
print(S.groupby(["tahun", "kelas"]).size().unstack().rename(columns=CLASSES).to_string())
kurang = R[R.n_sampel < 300]
if len(kurang):
    print("[PERINGATAN] sub-sumber dengan sampel < 300 piksel:")
    print(kurang[["tahun", "sumber", "lolos_juri_ha", "n_sampel"]].to_string(index=False))
