"""
=====================================================================================
ANTREAN.PY — WORKER DRAMATIQ UNTUK MODE SERVER (DOCKER)
=====================================================================================
Di laptop, proses berat (unduh citra -> klasifikasi -> pembanding, dan proyeksi) dijalankan
thread di dalam server.py. Di server (BHUMI_ANTREAN=1), backend hanya menulis status 'antre'
lalu mengirim pesan ke Redis; worker ini mengambil pesan dan menjalankan tahap yang SAMA
(server._jalankan_latar -> subprocess engine/*.py), menulis status & log ke folder proyek
di penyimpanan bersama.

Menjalankan worker (dari folder Dashboard, di dalam container):
    dramatiq antrean --processes 1 --threads 2

Variabel lingkungan:
    BHUMI_REDIS      alamat broker (bawaan redis://redis:6379/0)
    BHUMI_PROYEK     folder proyek (penyimpanan bersama backend & worker)
=====================================================================================
"""
import os

import dramatiq
from dramatiq.brokers.redis import RedisBroker

if os.environ.get("BHUMI_REDIS") == "stub":         # uji tanpa Redis (pesan disimpan di memori)
    from dramatiq.brokers.stub import StubBroker
    dramatiq.set_broker(StubBroker())
else:
    dramatiq.set_broker(RedisBroker(url=os.environ.get("BHUMI_REDIS", "redis://redis:6379/0")))

# Satu proses bisa berjam-jam (wilayah luas): batas waktu 24 jam, tanpa ulang otomatis
# (mengulang setengah jalan akan menimpa berkas yang sedang ditulis; pengguna menekan Jalankan lagi).
BATAS_MS = 24 * 3600 * 1000


@dramatiq.actor(queue_name="bhumilens", max_retries=0, time_limit=BATAS_MS)
def jalankan_proses(pid, jenis="klasifikasi"):
    import server                       # impor di sini: worker memuat engine hanya saat ada tugas
    p = server._proyek(pid)
    server._jalankan_latar(p, jenis)
