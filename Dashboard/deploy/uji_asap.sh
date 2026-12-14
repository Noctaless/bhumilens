#!/usr/bin/env bash
# Uji asap (smoke test) setelah `docker compose up -d --build` di folder deploy/.
# Memeriksa: frontend menyajikan halaman, backend sehat & terhubung Redis, kata sandi berlaku,
# unggahan vektor, dan pesan antrean diterima worker (proyek kecil, sumber terbuka, berhenti
# di tahap unduh bila server tanpa internet; yang diuji hanya alur antrean).
set -euo pipefail
URL=${URL:-http://127.0.0.1:3005}
SANDI=${BHUMI_KATA_SANDI:?isi BHUMI_KATA_SANDI}
A=(-u "uji:${SANDI}")
gagal() { echo "GAGAL: $*"; docker compose logs --tail 80; exit 1; }

for i in $(seq 1 60); do
  curl -sS --fail-with-body "$URL/api/sehat" >/dev/null && break
  sleep 2
done
echo "== sehat";            curl -sS --fail-with-body "$URL/api/sehat" | tee /dev/stderr | grep -q '"redis": true' || gagal "backend/redis"
echo "== halaman";          curl -sS --fail-with-body "$URL/" | grep -qi "<html" || gagal "frontend"
echo "== tanpa sandi 401";  [ "$(curl -s -o /dev/null -w '%{http_code}' "$URL/api/proyek")" = 401 ] || gagal "kata sandi"
echo "== daftar proyek";    curl -sS --fail-with-body "${A[@]}" "$URL/api/proyek" | grep -q '^\[' || gagal "daftar proyek"
echo "== templat";          curl -sS --fail-with-body "${A[@]}" "$URL/api/templat" >/dev/null || gagal "templat"

echo "== unggah batas"
GJ='{"type":"FeatureCollection","features":[{"type":"Feature","properties":{},"geometry":{"type":"Polygon","coordinates":[[[115.20,-8.60],[115.21,-8.60],[115.21,-8.61],[115.20,-8.61],[115.20,-8.60]]]}}]}'
R=$(curl -sS --fail-with-body "${A[@]}" -X PUT --data-binary "$GJ" -H 'Content-Type: application/octet-stream' "$URL/api/berkas?nama=uji.geojson") || gagal "unggah"
TOKEN=$(echo "$R" | python3 -c 'import json,sys; print(json.load(sys.stdin)["token"])')
echo "token $TOKEN"

echo "== buat proyek"
R=$(curl -sS --fail-with-body "${A[@]}" -X POST -H 'Content-Type: application/json' \
  -d "{\"nama\":\"uji_asap\",\"tahun\":[2024],\"aoi\":\"$TOKEN\",\"sumber_citra\":\"gee\",\"sumber_data\":\"terbuka\",\"lbs_sumber\":\"tidak\"}" \
  "$URL/api/proyek") || gagal "buat proyek"
echo "$R" | head -c 300; echo
PID=$(echo "$R" | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')

echo "== jalankan ($PID)"
curl -sS --fail-with-body "${A[@]}" -X POST "$URL/api/proyek/$PID/jalankan" || gagal "jalankan"
for i in $(seq 1 30); do
  S=$(curl -sS --fail-with-body "${A[@]}" "$URL/api/proyek/$PID" | python3 -c 'import json,sys; print(json.load(sys.stdin)["proses"]["status"])')
  echo "status: $S"
  [ "$S" != antre ] && break
  sleep 2
done
[ "$S" = berjalan ] || [ "$S" = selesai ] || [ "$S" = gagal ] || gagal "worker tidak mengambil tugas (status $S)"
echo "== log worker"; curl -sS --fail-with-body "${A[@]}" "$URL/api/proyek/$PID/log" | head -c 600; echo
echo "UJI ASAP LOLOS (status worker: $S)"
