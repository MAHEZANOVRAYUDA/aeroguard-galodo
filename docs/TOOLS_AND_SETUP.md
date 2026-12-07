# Panduan Alat, Lingkungan Komputasi & Setup — AEROGUARD-GALODO

Dokumen ini merinci seluruh perangkat lunak (*100% gratis & open-source*), pembagian beban komputasi antara **Laptop Windows (i5 Gen 11 + RTX 2050)**, **Google Colab Pro (Google AI Pro Plan)**, dan **Raspberry Pi 5 + Hailo AI HAT+**, serta panduan instalasi siap pakai.

---

## 1. Matriks Pembagian Beban Komputasi

| Tugas Kerja | Lingkungan Utama | Alasan Rekayasa |
|---|---|---|
| **Pengembangan kode Edge, GIS, API & React Web-GIS** | **Laptop Windows 11** (Core i5 Gen 11, RTX 2050) | Respons instan, pengujian lokal cepat, nol pemakaian kuota komputasi cloud |
| **Simulasi Pipeline *End-to-End* (Video + `.SRT` → GeoJSON)** | **Laptop Windows 11** (`ONNX Runtime` CUDA/CPU) | Membuktikan arsitektur *plug-and-play* tanpa menunggu perangkat keras tiba |
| **Pengolahan Data Spasial Awal (Potong DEMNAS & OSM Sumbar)** | **Laptop Windows 11** (Python `rasterio`/`geopandas` + QGIS) | Hanya dilakukan 1 kali untuk wilayah Sumatera Barat, hasil disimpan offline di `gis_data/` |
| **Unduh Dataset Besar, Training PyTorch, Fine-Tuning & Ablasi** | **Google Colab Pro** (GPU L4 / T4 / A100 via Antigravity) | Pelatihan `SegFormer-B0` & `YOLOv8s-seg` + QAT butuh VRAM 12–24 GB agar cepat & bebas OOM |
| **Kompilasi Model `.onnx` → `.hef` (Hailo Dataflow Compiler)** | **Google Colab (Linux x86_64)** atau **WSL2 Ubuntu** di Laptop | Hailo DFC membutuhkan OS Linux x86_64; kompilasi & simulasi INT8 tidak memerlukan chip Hailo fisik |
| **Eksekusi Lapangan *Offline-First* & Uji Metrologi Nyata** | **Raspberry Pi 5 (8GB) + Hailo AI HAT+ (IP65 Box)** | Daya ultra-rendah (~12–18W), baterai 6–10 jam tanpa PLN, Wi-Fi Hotspot mandiri di hutan |

---

## 2. Daftar Lengkap Tools & Library (100% Free & Open-Source)

### A. Edge Daemon & Computer Vision (`edge/requirements-edge.txt`)
| Paket | Versi Disarankan | Fungsi |
|---|---|---|
| `python` | `3.11.x` | Runtime stabil (kompatibel penuh dengan `onnxruntime`, `rasterio`, dan `PyHailoRT` di RPi OS) |
| `opencv-python-headless` | `>=4.10.0` | Kalibrasi pinhole, CLAHE-LAB, Laplacian blur filter, AKAZE/ORB + RANSAC Homography (tanpa bloat GUI) |
| `numpy` | `>=1.26,<2.1` | Operasi matriks masker & kalibrasi confidence |
| `onnxruntime` / `onnxruntime-gpu` | `>=1.19.0` | Backend inferensi lokal di Laptop RTX 2050 / CPU (HAL Mode `onnx`) |
| `rasterio` + `pyproj` + `shapely` | `>=1.3.10` / `>=3.6` / `>=2.0` | Pembaca elevasi DEMNAS, proyeksi UTM Zona 47S (`EPSG:32747`) → WGS84 GeoJSON, & overlay jalan OSM |
| `pydantic-settings` | `>=2.5.0` | Validasi konfigurasi `.env` secara *fail-fast* |
| `watchdog` | `>=5.0.0` | Deteksi otomatis file video + `.SRT` masuk (folder simulasi laptop / USB Card Reader RPi) |
| `psutil` | `>=6.0.0` | Pemantauan RAM (< 200 MB), suhu CPU, dan sisa kapasitas SSD |

### B. Local Offline Web-GIS API (`backend/requirements-api.txt`)
| Paket | Versi Disarankan | Fungsi |
|---|---|---|
| `fastapi` + `uvicorn[standard]` | `>=0.115.0` | Server API lokal + penyaji *static bundle* React (`frontend/dist/`) |
| `pydantic` | `>=2.9.0` | Validasi skema request/response + amplop error **RFC 7807** |
| `reportlab` | `>=4.2.0` | Generator laporan situasi kebencanaan (**Sitrep PDF**) 100% *offline* (ringan di ARM64 RPi) |
| `python-multipart` | `>=0.0.12` | Upload simulasi video/`.SRT` di mode pengembangan laptop |
| `pytest` + `httpx` | `>=8.3.0` | Unit & integration test otomatis (*Testing Trophy*) |

### C. Frontend Offline Web-GIS (`frontend/package.json`)
| Paket | Fungsi |
|---|---|
| **Node.js 20 LTS** + **Vite 5/6** | Build tool ultra-cepat menghasilkan static HTML/JS/CSS ringan di `frontend/dist/` *(hanya butuh di Laptop, TIDAK diinstall di Raspberry Pi)* |
| **React 18/19 + TypeScript (strict)** | Arsitektur komponen modular (*Feature-Sliced Design*) tanpa `any` |
| **Tailwind CSS** + **Radix UI Primitives** | Styling token terkalibrasi + aksesibilitas WCAG 2.1 AA |
| **MapLibre GL JS** + **pmtiles** | Render peta vektor/raster Sumatera Barat **100% offline** + overlay poligon GeoJSON super mulus di HP/Tablet |
| **Lucide React** | Ikon vektor bersih dan ringan |
| **Vitest** + **React Testing Library** | Pengujian komponen & 6 UI States |

### D. Pelatihan AI, Anotasi & GIS Pendukung
| Tool | Lingkungan | Fungsi |
|---|---|---|
| **PyTorch + TorchVision + Ultralytics + `segmentation-models-pytorch`** | Google Colab Pro | Pelatihan `SegFormer-B0 (BN)`, `DeepLabV3-MobileNetV2`, & `YOLOv8s-seg` |
| **Albumentations** | Google Colab Pro | Augmentasi citra & masker poligon secara tersinkronisasi (*lockstep*) |
| **Hailo Dataflow Compiler (DFC v3.x)** | Google Colab (Linux) / WSL2 Ubuntu | Kompilasi `.onnx` → `.hef` INT8 (PTQ & QAT) khusus Hailo-8/8L |
| **CVAT / Label Studio** | Laptop (Docker) atau web gratis | Anotasi poligon 6 kelas Galodo pada 300–500 *keyframe* lokal Sumbar |
| **QGIS (Gratis)** | Laptop Windows | Verifikasi visual potongan raster DEMNAS, overlay jalan OSM, dan hasil GeoJSON |

---

## 3. Panduan Setup Cepat di Laptop Windows (Sekarang)

### Langkah 1 — Siapkan Virtual Environment Python
Jalankan di PowerShell pada folder root `E:\LPPM\ProjectDosen\drone-ai`:
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r edge\requirements-edge.txt
pip install -r backend\requirements-api.txt
```
*(Tips RTX 2050: jika ingin akselerasi CUDA di laptop, ganti `onnxruntime` dengan `onnxruntime-gpu` setelah CUDA/cuDNN terpasang, atau tetap pakai `onnxruntime` CPU untuk kompatibilitas instan tanpa repot driver karena inferensi keyframe uji tetap sangat cepat).*

### Langkah 2 — Siapkan Frontend (Node.js)
```powershell
cd frontend
npm install
npm run dev      # Mode pengembangan dengan hot-reload
npm run build    # Menghasilkan folder frontend\dist\ siap saji di FastAPI & RPi 5
```

### Langkah 3 — Siapkan File Konfigurasi `.env`
Salin `.env.example` menjadi `.env`:
```ini
# === MODE RUNTIME ===
APP_ENV=laptop_dev                       # laptop_dev | rpi_field
INFERENCE_BACKEND=onnx                   # onnx | hailo | mock

# === PATH MODEL & KONFIGURASI ===
MODEL_PATH=models/galodo_seg.onnx        # Ubah ke models/galodo_seg.hef di RPi 5
MODEL_MANIFEST_PATH=models/model_manifest.json
CAMERA_INTRINSICS_PATH=models/camera_intrinsics.json

# === PREPROCESSING & KEYFRAME ===
ENABLE_CLAHE=true
BLUR_VARIANCE_THRESHOLD=80.0
MIN_GPS_STEP_METERS=8.0

# === DATA SPASIAL OFFLINE (SUMATERA BARAT) ===
DEMNAS_RASTER_PATH=gis_data/demnas/sumbar_corridor_demnas.tif
OSM_ROADS_PATH=gis_data/osm/sumbar_roads.geojson
OFFLINE_TILES_PATH=gis_data/tiles/sumbar_offline.pmtiles

# === PENYIMPANAN & WATCHER ===
WATCH_DIR=data/incoming                  # Ubah ke /media/sdcard di RPi 5
STORAGE_DIR=data/storage
SQLITE_DB_PATH=data/aeroguard.db

# === JARINGAN & SINKRONISASI ===
API_HOST=127.0.0.1                       # Ubah ke 0.0.0.0 (Wi-Fi AP) di RPi 5
API_PORT=8000
REMOTE_SYNC_URL=                         # Kosongkan jika murni offline; isi endpoint BPBD/Lab jika tersedia
```

### Langkah 4 — Standar `.gitignore` Proyek Edge AI
Pastikan `.gitignore` di root proyek memuat aturan berikut agar repositori tetap ramping dan siap `git clone` langsung ke Raspberry Pi 5:
```gitignore
# Lingkungan & rahasia
.env
.venv/
__pycache__/
node_modules/
*.db
*.db-wal
*.db-shm

# Data besar & video mentah
data/
gis_data/raw/
ml_colab/datasets/
*.MP4
*.MOV
*.avi

# Abaikan checkpoint pelatihan besar
*.pt
*.pth
*.ckpt
*.safetensors

# WHITELIST eksplisit model Edge terkompilasi ringan (< 25 MB)
!models/model_manifest.json
!models/camera_intrinsics.json
!models/*.hef
!models/*.onnx
```

---

## 4. Kesiapan *Plug-and-Play* Saat Raspberry Pi 5 + Hailo Tiba

Ketika perangkat keras sudah dibeli dari Shopee, tidak ada satu baris pun logika bisnis yang perlu diubah. Skrip `scripts/setup_rpi.sh` akan mengotomasi seluruh konfigurasi di Raspberry Pi OS 64-bit:
1. Mengaktifkan PCIe Gen 3 (`/boot/firmware/config.txt`: `dtparam=pciex1_gen=3`) dan memasang paket resmi `sudo apt install hailo-all`.
2. Memverifikasi NPU dengan `hailortcli fw-control identify`.
3. Melakukan `git clone` repositori proyek (termasuk `models/galodo_seg.hef` dan `frontend/dist/`).
4. Menyalin potongan `gis_data/` (DEMNAS, OSM, PMTiles Sumbar) ke SSD eksternal `/mnt/aeroguard/gis_data`.
5. Mengonfigurasi `.env` dengan `INFERENCE_BACKEND=hailo`, `MODEL_PATH=models/galodo_seg.hef`, dan `WATCH_DIR=/media/sdcard`.
6. Mengaktifkan dua layanan `systemd` terpisah (`aeroguard-edge.service` untuk `main_edge.py` dan `aeroguard-api.service` untuk FastAPI) serta mode Wi-Fi Access Point (`AEROGUARD-SUMBAR`).
