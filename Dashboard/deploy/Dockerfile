# =============================================================================
# Image backend + worker BhumiLens (satu image, perintah berbeda di docker-compose.yml)
# Konteks build = akar repo (berisi Dashboard/ dan Klasifikasi/):
#   docker build -f Dashboard/deploy/Dockerfile -t bhumilens-app .
# =============================================================================
FROM python:3.12-slim-bookworm

# fonts-liberation: pengganti Arial untuk laporan PDF (≥, ±, –)
RUN apt-get update \
 && apt-get install -y --no-install-recommends fonts-liberation libexpat1 curl \
 && rm -rf /var/lib/apt/lists/*

COPY Dashboard/deploy/requirements-server.txt /tmp/requirements-server.txt
RUN pip install --no-cache-dir -r /tmp/requirements-server.txt

# Kode: Dashboard (server, engine, web) + Klasifikasi/src (dipakai engine/klasifikasi.py apa adanya)
WORKDIR /app
COPY Klasifikasi/src /app/Klasifikasi/src
COPY Dashboard /app/Dashboard
RUN rm -rf /app/Dashboard/deploy /app/Dashboard/proyek /app/Dashboard/pengaturan.yaml \
 && useradd --create-home --uid 1000 bhumi \
 && mkdir -p /data/proyek /data/lokal \
 && chown -R bhumi:bhumi /data

# /data = penyimpanan bersama backend & worker (Linux Storage Server Pusdatin)
ENV BHUMI_PROYEK=/data/proyek \
    LOCALAPPDATA=/data/lokal \
    BHUMI_ANTREAN=1 \
    BHUMI_SAJIKAN_WEB=0 \
    MPLBACKEND=Agg \
    PYTHONUTF8=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

USER bhumi
WORKDIR /app/Dashboard
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s \
  CMD curl -fs http://127.0.0.1:8000/api/sehat || exit 1
# --workers 1 wajib (status penyusunan zip unduhan disimpan di memori proses)
CMD ["uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--proxy-headers", "--forwarded-allow-ips", "*"]
