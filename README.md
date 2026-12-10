# AEROGUARD-GALODO

**Autonomous Edge-AI Rapid Observation & Georeferenced Assessment for Disaster Mitigation**  
*Sistem Pemetaan Spasial Cepat & Deteksi Perubahan Bencana Banjir Bandang (Galodo) dan Tanah Longsor Sumatera Barat Berbasis Drone Konsumen dan Portable Edge-AI Field Box — 100% Offline-First, Open-Source, dan Siap Plug-and-Play.*

---

## Daftar Isi
1. [Siapa, Apa, dan Mengapa (Ringkasan Eksekutif)](#1-siapa-apa-dan-mengapa-ringkasan-eksekutif)
2. [Permasalahan & Celah Penelitian (Research Gaps)](#2-permasalahan--celah-penelitian-research-gaps)
3. [Penelitian Terdahulu & Posisi Kebaruan](#3-penelitian-terdahulu--posisi-kebaruan)
4. [Solusi & Komparasi Operasional](#4-solusi--komparasi-operasional)
5. [Metodologi Ilmiah 4-Lapisan](#5-metodologi-ilmiah-4-lapisan)
6. [Data, Dataset, & Protokol Anti-Data Leakage](#6-data-dataset--protokol-anti-data-leakage)
7. [Arsitektur Perangkat Lunak & Tech Stack](#7-arsitektur-perangkat-lunak--tech-stack)
8. [Struktur Direktori Monorepo](#8-struktur-direktori-monorepo)
9. [Cara Penggunaan (Laptop, Google Colab Pro, & Raspberry Pi 5)](#9-cara-penggunaan-laptop-google-colab-pro--raspberry-pi-5)
10. [Target Kinerja Ilmiah (KPI) & Status Kesiapan Saat Ini](#10-target-kinerja-ilmiah-kpi--status-kesiapan-saat-ini)
11. [Referensi Utama & Dokumen Terkait](#11-referensi-utama--dokumen-terkait)

---

## 1. Siapa, Apa, dan Mengapa (Ringkasan Eksekutif)

- **Apa itu AEROGUARD-GALODO?**  
  AEROGUARD-GALODO adalah sistem pemantauan dan pemetaan cepat (*rapid assessment*) kebencanaan berbasis **UAV (Drone Ready-to-Fly)** dan **Portable Edge-AI Field Box** (Raspberry Pi 5 + akselerator neural Hailo NPU) yang menghasilkan peta vektor poligon bahaya **GeoJSON**, estimasi luas terdampak ($\text{m}^2$/Ha), deteksi ruas jalan terputus, perbandingan multi-temporal (*Before–After*), dan **Laporan Sitrep PDF** secara **100% offline** tanpa koneksi internet maupun listrik PLN.
- **Siapa penggunanya?**  
  - **Operator Lapangan / Tim Reaksi Cepat (TRC BPBD / Relawan SAR / TNI-Polri):** Membuka peta bahaya langsung melalui Wi-Fi lokal (`AEROGUARD-SUMBAR`) di HP Android/Tablet dalam 1–3 menit setelah drone mendarat, melakukan verifikasi *Human-in-the-Loop* (HITL), dan mengunduh Sitrep PDF.
  - **Tim Peneliti / Dosen / Mahasiswa (AI, GIS, Kebencanaan):** Melakukan studi ablasi kuantisasi INT8 (PTQ vs QAT), pra-pemrosesan CLAHE-LAB, kalibrasi kepercayaan (*ECE Temperature Scaling*), serta validasi metrologi georeferencing.
  - **Pembuat Kebijakan / Pusat Komando Posko:** Menerima sinkronisasi data ringkas (`< 50 KB`/misi via antrean *Store-and-Forward* SQLite) saat sinyal seluler kembali tersedia.
- **Mengapa proyek ini dibuat?**  
  Sumatera Barat memiliki topografi lembah curam, gunung api aktif, dan curah hujan tinggi yang memicu **Galodo** (banjir bandang bermuatan lumpur pekat, batu besar, dan batang kayu) serta tanah longsor. Saat bencana terjadi di koridor seperti Lembah Anai, Agam, Tanah Datar, atau Pesisir Selatan, **listrik PLN dan jaringan seluler (4G/LTE) sering padam total**, sehingga sistem *Cloud AI* dan *workstation* fotogrametri berat tidak dapat digunakan pada jam-jam emas (*golden hours*) tanggap darurat.

---

## 2. Permasalahan & Celah Penelitian (*Research Gaps*)

Pendekatan pemetaan drone konvensional menghadapi dua kebuntuan di lapangan:
1. **Pengamatan Video Manual:** Rekaman drone harus ditonton manual puluhan menit tanpa koordinat geospasial dan tanpa perhitungan luas terdampak terukur.
2. **Cloud AI / Fotogrametri PC:** Membutuhkan unggahan video bergiga-giga ke internet atau komputer berdaya 200–400W dengan proses *Structure-from-Motion* (*Pix4D/Agisoft*) selama 1–4 jam.

Dari tinjauan literatur 2024–2026, proyek ini menjawab **4 celah ilmiah spesifik**:
1. **Degradasi Kuantisasi INT8 pada Lanskap Tropis:** Kompilasi model ke Hailo NPU (`.hef` INT8) dapat menurunkan akurasi pada batas kabur (*fuzzy boundary*) air lumpur galodo dan lereng basah; diperlukan studi komparatif **PTQ vs QAT** dan kalibrasi **Expected Calibration Error (ECE)**.
2. ***Zero-GCP Direct Georeferencing* di Perangkat Edge:** Menggabungkan telemetri `.SRT` drone konsumen + raster lokal **DEMNAS BIG** + proyeksi metrik **UTM 47S (`EPSG:32747`)** langsung di Raspberry Pi 5 tanpa *Ground Control Point* (GCP) fisik atau RTK mahal.
3. ***Domain Shift* Dataset Global vs Lanskap Sumatera Barat:** Model yang dilatih pada dataset publik luar negeri (*FloodNet* / *RescueNet*) mengalami penurunan performa pada sungai cokelat pekat, kanopi hutan hujan tropis, dan atap seng lokal; diatasi lewat *Two-Stage Transfer Learning* + normalisasi optik **CLAHE-LAB**.
4. **Ketahanan Operasi *Blank-Spot*:** Diperlukan mekanisme pemilahan cerdas di Edge (*Smart Keyframe Filter*), antrean persisten **SQLite WAL Store-and-Forward** (`< 50 KB`/payload), dan peta dasar vektor/hillshade **100% offline**.

---

## 3. Penelitian Terdahulu & Posisi Kebaruan

| Kajian / Dataset / Sistem | Fokus Utama | Keterbatasan di Medan Bencana Sumbar | Posisi Kebaruan **AEROGUARD-GALODO** |
|---|---|---|---|
| **FloodNet** *(Rahnemoonfar et al., IEEE Access 2021)* | Segmentasi semantik citra UAV pasca-banjir (10 kelas, AS) | Tidak mencakup longsor tropis, material galodo (kayu/batu), maupun eksekusi NPU *offline*. | Digunakan sebagai basis *pre-training* dan dipetakan ke taksonomi 6 kelas bencana majemuk Galodo. |
| **RescueNet** *(Rahnemoonfar et al., Nature Sci. Data 2023)* | Segmentasi kerusakan bangunan & jalan terblokir (UAV) | Model dijalankan di GPU server/PC (*FP32*), belum terintegrasi *direct georeferencing* offline. | Dipadukan dengan *FloodNet* + *GVLM* lalu dikompilasi ke Hailo INT8 (`.hef`) + proyeksi UTM 47S. |
| **Landslide4Sense / GVLM** *(Ghorbanzadeh et al., IEEE TGRS 2022; zxk688/GVLM)* | Deteksi area longsor citra resolusi tinggi / satelit | Beda skala optik (satelit vs UAV ketinggian rendah) dan tidak menghitung luas/overlay jalan lokal. | Digunakan untuk *pre-training* kelas `landslide_scar` dan diadaptasi ke skenario UAV lokal Sumbar. |
| **SegFormer** *(Xie et al., NeurIPS 2021)* & **DeepLabV3+ / YOLOv8-seg** | Arsitektur segmentasi efisien | Belum terkalibrasi probabilitasnya (*ECE*) untuk keputusan cepat operator di lapangan. | Dilengkapi *Temperature Scaling* (ECE), studi ablasi CLAHE-LAB, dan *Human-in-the-Loop Active Learning*. |

---

## 4. Solusi & Komparasi Operasional

AEROGUARD-GALODO memisahkan **Unit Udara** (*Drone Ready-to-Fly* komersial DJI Mini 3 / Mini 4 Pro) dan **Unit Darat** (*Portable Edge-AI Field Box* IP65 berdaya 12–18W dengan baterai 6–10 jam).

| Dimensi Pembanding | Drone Konsumen Konvensional | Fotogrametri PC / Cloud AI | **AEROGUARD-GALODO (Edge-AI Field Box)** |
|---|---|---|---|
| **Keluaran Utama** | Video mentah (ditonton manual) | Ortofoto statis (butuh 1–4 jam) | **GeoJSON Offline**, luas terdampak ($\text{m}^2$/Ha), jalan putus OSM, **Before–After**, & **Sitrep PDF** |
| **Kebutuhan Internet & PLN** | Tidak butuh saat rekam | Wajib internet stabil atau listrik 200–400W | **0% Internet & 0% PLN** (Wi-Fi AP `AEROGUARD-SUMBAR` + baterai PD) |
| **Waktu Mendarat → Peta** | Tidak menghasilkan peta spasial | 1–4 jam | **1–3 menit** via *Auto-Ingest USB 3.0 MicroSD* |
| **Mitigasi Multi-Temporal** | Visual subjektif | Proses ulang penuh tiap survei | Penyelarasan otomatis **AKAZE/ORB + RANSAC Homography** |

---

## 5. Metodologi Ilmiah 4-Lapisan

### Lapisan 1 — Classical Computer Vision (`edge/adapters/cv_preprocess.py`, `edge/domain/change_detection.py`)
1. **Pinhole Undistortion Ter-Cache:** Koreksi distorsi lensa $(k_1, k_2, p_1, p_2, k_3)$ menggunakan `cv2.initUndistortRectifyMap` + `cv2.remap` dengan parameter intrinsik `models/camera_intrinsics.json`.
2. **Normalisasi Pencahayaan Tropis (CLAHE-LAB):** Konversi BGR → CIELAB, menerapkan *Contrast Limited Adaptive Histogram Equalization* (`clipLimit=2.0`, `tileGridSize=(8,8)`) **hanya pada kanal Luminance ($L$)** agar kontras lumpur dan tebing basah meningkat tanpa merusak warna ($a, b$).
3. **Smart Keyframe Filter:** Menyaring frame buram berbasis *Laplacian Variance* ($\text{Var}(\nabla^2 I) < \tau_{\text{blur}}$) dan langkah jarak GPS sehingga >90% frame redundan dibuang sebelum inferensi NPU.
4. **Multi-Temporal Change Detection:** Penyelarasan citra survei historis ($t_0$) vs terbaru ($t_1$) menggunakan **AKAZE/ORB + BFMatcher + RANSAC Homography ($H_{3\times3}$)** untuk mendeteksi perluasan genangan atau longsor baru dalam satuan $\text{m}^2$.

### Lapisan 2 — Edge Deep Learning & HAL (`edge/ports/inference_port.py`, `edge/adapters/inference_*.py`)
- **Hardware Abstraction Layer (HAL):** Pola *Hexagonal Port* (`BaseInferenceEngine`) memungkinkan pertukaran backend **tanpa mengubah kode pemanggil** cukup lewat 1 baris `.env` (`INFERENCE_BACKEND=onnx|hailo|mock`):
  - `onnx`: Laptop Windows/Linux (`onnxruntime` CPU/CUDA).
  - `hailo`: Raspberry Pi 5 + Hailo AI HAT+ (`PyHailoRT`, `.hef` INT8, *graceful degradation* ke CPU jika NPU gagal).
  - `mock`: Mode deterministik untuk unit testing & CI.
- **Taksonomi 6 Kelas Galodo (`ml_colab/configs/classes_galodo.yaml`):**
  `0: background` (Vegetasi/Lahan Aman) · `1: normal_water` (Sungai/Kolam Normal) · `2: flood_galodo` (Genangan/Arus Lumpur Galodo) · `3: landslide_scar` (Longsor/Lereng Terbuka) · `4: debris_blocked_road` (Material Kayu/Batu & Jalan Terblokir) · `5: affected_structure` (Bangunan/Infrastruktur Terdampak).
- **Kalibrasi Probabilitas (*Temperature Scaling*):** Logit dibagi parameter suhu $T$ (`model_manifest.json`) sebelum *softmax* guna menekan *Expected Calibration Error* ($\text{ECE} \le 0.08$).

### Lapisan 3 — Direct Georeferencing & GIS Offline (`edge/domain/georef.py`, `edge/adapters/demnas_raster.py`, `edge/adapters/osm_roads.py`)
1. **Parser `.SRT` DJI:** Mengekstrak `timestamp_sec`, `lat`, `lon`, `rel_alt`, `abs_alt`, serta *heading* ($\psi$) antar titik GPS.
2. **Proyeksi Metrik Nadir ($-90^\circ$) + DEMNAS + UTM 47S (`EPSG:32747`):**
   $$H_{\text{AGL}} = Z_{\text{drone}} - Z_{\text{DEMNAS}}(\text{lat}, \text{lon}), \qquad \text{GSD}_x = \frac{H_{\text{AGL}}}{f_x}, \qquad \text{Luas} = N_{\text{piksel}} \times \text{GSD}_x \times \text{GSD}_y \ (\text{m}^2)$$
3. **Konsolidasi Poligon & Overlay OSM:** Kontur masker disederhanakan, poligon tumpang-tindih antarkeyframe digabungkan dalam UTM 47S (`STRtree`), lalu diuji perpotongannya (`intersects_road`) terhadap jaringan jalan & sungai **OpenStreetMap Sumatera Barat**, sebelum disimpan ke **SQLite WAL Store-and-Forward** (`< 50 KB`/payload).

### Lapisan 4 — Offline Web-GIS Dashboard (`backend/app/`, `frontend/`)
- **Backend FastAPI:** Kontrak Pydantic v2 ketat (`extra="forbid"`), error standar **RFC 7807** (`application/problem+json`), tile *hillshade* DEMNAS dengan *disk + RAM cache* (`ETag`/304), proteksi opsional PIN Operator (`HttpOnly; SameSite=Strict` cookie + *rate limiting*), dan generator **Sitrep PDF** offline (`ReportLab`).
- **Frontend React + MapLibre GL JS:** *Feature-Sliced Design* (FSD), 3 mode peta (*Offline Topo* PMTiles+DEMNAS, *Peta Jalan*, *Satelit*), 6 UI States Matrix, *Before–After Swipe*, verifikasi **Human-in-the-Loop** (*Optimistic UI* + pintasan keyboard `↑/↓`, `C`, `R`), dan ekspor **ZIP Active Learning** / GeoJSON / CSV.

---

## 6. Data, Dataset, & Protokol Anti-Data Leakage

### Dataset Pelatihan AI (`ml_colab/`)
| Dataset | Sumber | Peran | Pemetaan ke 6 Kelas Galodo |
|---|---|---|---|
| **FloodNet Supervised v1.0** | BinaLab (GitHub / Kaggle) | Pre-training air banjir, jalan terendam, bangunan terdampak | 10 kelas → `0, 1, 2, 5` |
| **RescueNet** | BinaLab (Nature Sci. Data) | Pre-training kerusakan bangunan & jalan terblokir debris | 11 kelas → `0, 1, 4, 5` |
| **GVLM / UAV-Landslide** | GitHub `zxk688/GVLM` / HuggingFace | Pre-training area lereng longsor terbuka | Biner (`>= 128`) → `3 (landslide_scar)` |
| **Sumbar-Galodo-UAV** | Kurasi Lokal + Ekspor Active Learning | Fine-tuning domain tropis Sumatera Barat & validasi lapangan | 6 kelas langsung (`0..5`) |

> **Protokol Anti-Data Leakage (`Location-Disjoint Split`):** Pembagian `Train (70%) / Validation (15%) / Test (15%)` dilakukan berdasarkan `location_id` (lokasi/misi penerbangan), **bukan acak per-frame**, sehingga tidak ada kebocoran frame video yang sama antara data latih dan uji.

### Data Geospasial Offline Sumatera Barat (`gis_data/`)
- **DEMNAS & DEM Mosaic (`gis_data/demnas/sumbar_corridor_demnas.tif`):** Gabungan raster **DEMNAS BIG 8,35m** (koridor Lembah Anai) + mosaic Copernicus 30m DEM se-Sumatera Barat.
- **Vektor Jalan & Sungai (`gis_data/osm/sumbar_roads.geojson`):** 7.242 ruas jalan arteri dan alur sungai OSM Sumatera Barat untuk analisis akses terputus.
- **Offline Vector Tiles (`gis_data/tiles/sumbar_offline.pmtiles`):** 1.955 tile vektor offline (`water`, `buildings`, `roads`) untuk rendering cepat di lapangan.

---

## 7. Arsitektur Perangkat Lunak & Tech Stack

| Lapisan | Teknologi & Pustaka Utama |
|---|---|
| **Edge Daemon & CV** | Python 3.12, OpenCV (`cv2`), NumPy, Pydantic Settings, SQLite3 (WAL mode), `psutil` |
| **Geospasial (GIS)** | `rasterio`, `shapely` (`STRtree`), `pyproj` (`EPSG:32747` ↔ `EPSG:4326`) |
| **AI Inference & Training** | ONNX Runtime (`onnxruntime`), `PyHailoRT` (`.hef`), PyTorch, `Albumentations`, `segmentation_models_pytorch`, Hailo DFC |
| **Backend API & Laporan** | FastAPI, Uvicorn, Pydantic v2 (`extra="forbid"`), ReportLab (PDF Sitrep) |
| **Frontend Web-GIS** | React 18, TypeScript, Vite, Tailwind CSS, MapLibre GL JS, PMTiles, Zod, Lucide Icons |
| **Testing & Quality Gate** | Pytest (89+ tests), Vitest + React Testing Library, ESLint (`jsx-a11y`, `react-hooks`), TypeScript `tsc --noEmit` |

---

## 8. Struktur Direktori Monorepo

```text
drone-ai/
├── .env.example                 # Konfigurasi environment (INFERENCE_BACKEND, OPERATOR_PIN, dll.)
├── .gitignore                   # Standar Edge AI: whitelist !models/*.onnx & !models/*.hef (< 25 MB)
├── README.md                    # Pedoman lengkap proyek (dokumen ini)
├── docs/                        # ARCHITECTURE.md, DESIGN.md, IMPLEMENTATION_GUIDE.md, TOOLS_AND_SETUP.md
├── tasks/                       # plan.md & todo.md (pelacakan implementasi vertikal)
├── models/                      # model_manifest.json, camera_intrinsics.json, galodo_seg.onnx / .hef
├── gis_data/                    # demnas/*.tif, osm/sumbar_roads.geojson, tiles/sumbar_offline.pmtiles
├── edge/                        # Layanan 1: Standalone Edge Daemon (Hexagonal Architecture)
│   ├── main_edge.py             # Entrypoint daemon headless (< 200 MB RAM)
│   ├── config.py                # Validasi Pydantic Settings (fail-fast)
│   ├── domain/                  # entities.py, georef.py, change_detection.py
│   ├── ports/                   # inference_port.py, spatial_port.py, storage_port.py
│   └── adapters/                # inference_{onnx,hailo,mock}.py, cv_preprocess.py, srt_parser.py, sqlite_repo.py
├── backend/                     # Layanan 2: Local Offline Web-GIS API (FastAPI)
│   └── app/                     # main.py, dependencies.py, schemas.py, routers/, services/
├── frontend/                    # Layanan 3: Offline Web-GIS Dashboard (React + Vite + MapLibre)
│   ├── src/                     # app/, pages/, features/, entities/, shared/
│   └── dist/                    # Bundle statis siap saji dari FastAPI
├── ml_colab/                    # Pipeline Training & Ablasi Google Colab Pro (NB-01..05)
│   ├── configs/                 # classes_galodo.yaml, train_config.yaml
│   ├── scripts/                 # dataset_mapper.py, calibration_ece.py, synthetic_srt_gen.py
│   └── notebooks/               # 01_dataset_prep.. sampai 05_hailo_dfc_int8_compile_and_eval.ipynb
├── scripts/                     # fetch_sumbar_gis.py, setup_training_datasets.py, verify_colab_bundle.py, setup_rpi.sh, benchmark_edge.py
└── tests/                       # unit/ & integration/ (89+ tests)
```

---

## 9. Cara Penggunaan (Laptop, Google Colab Pro, & Raspberry Pi 5)

### A. Menjalankan di Laptop Windows (Simulasi & Demo Offline)
```powershell
# 1. Aktifkan virtual environment & jalankan seluruh test Python
.venv\Scripts\pytest.exe tests/ -v

# 2. Jalankan lint, typecheck, unit test, & build frontend
cd frontend
npm run lint -- --max-warnings=0
npx tsc --noEmit
npx vitest run
npm run build
cd ..

# 3. Jalankan server Offline Web-GIS (API + frontend/dist/)
.venv\Scripts\uvicorn.exe backend.app.main:app --host 127.0.0.1 --port 8000
```
Buka **`http://127.0.0.1:8000`** di browser, lalu klik **"Simulasi Lembah Anai"** atau **"Unggah Video"** (`.MP4` + `.SRT`) untuk melihat peta poligon bahaya, *Before–After Swipe*, dan mengunduh **Sitrep PDF**.

Untuk mengukur benchmark inferensi ONNX lokal:
```powershell
.venv\Scripts\python.exe scripts\benchmark_edge.py --backend onnx --frames 50
```

### B. Pelatihan Model AI di Google Colab Pro (`NB-01..05`)
> **Catatan Penting:** Laptop dengan GPU 4 GB VRAM (RTX 2050) & 8 GB RAM tidak disarankan untuk *full training* + kompilasi Hailo DFC (`.hef` hanya berjalan di Linux x86_64). Jalankan seluruh pipeline training di **Google Colab Pro (L4/A100)** (~1,5–2,5 jam total):

1. Siapkan struktur folder dataset lokal/Drive (opsional untuk unduh sampel lokal):
   ```powershell
   .venv\Scripts\python.exe scripts\setup_training_datasets.py --init --download-gvlm-sample --verify
   ```
2. Di Google Colab Pro, tambahkan **Secrets (🔑)** bernama `KAGGLE_API_TOKEN` berisi token Kaggle Anda.
3. Buka dan jalankan **Run All** secara berurutan di folder `ml_colab/notebooks/`:
   - `01_dataset_prep_and_split.ipynb` — Unduh & remap dataset ke 6 kelas + *Location-Disjoint Split (70/15/15)*.
   - `02_train_baseline_floodnet_rescuenet.ipynb` — Pre-training `DeepLabV3+-MobileNetV2` / `SegFormer-B0 BN` / `YOLOv8s-seg` + `Albumentations`.
   - `03_finetune_clahe_sumbar_galodo.ipynb` — Fine-tuning adaptasi tropis + **Ablasi CLAHE-LAB vs Non-CLAHE**.
   - `04_ablation_ece_and_onnx_export.ipynb` — Evaluasi mIoU/F1, **Temperature Scaling (ECE)**, & ekspor `galodo_seg.onnx` + `model_manifest.json`.
   - `05_hailo_dfc_int8_compile_and_eval.ipynb` — Kompilasi Hailo DFC INT8 **PTQ vs QAT** → `galodo_seg.hef`.
4. Salin `galodo_seg.onnx`, `galodo_seg.hef`, dan `model_manifest.json` ke folder `models/`, lalu verifikasi di laptop:
   ```powershell
   .venv\Scripts\python.exe scripts\verify_colab_bundle.py
   ```

### C. Panduan *Plug-and-Play* 5 Langkah di Raspberry Pi 5 + Hailo AI HAT+
1. **Hardware & PCIe Gen 3:** Pasang Hailo AI HAT+ pada Raspberry Pi 5 (64-bit RPi OS Bookworm) dan aktifkan `dtparam=pciex1_gen=3` di `/boot/firmware/config.txt`.
2. **Clone Repositori & Pastikan Model Tersedia:**
   ```bash
   git clone https://github.com/MAHEZANOVRAYUDA/aeroguard-galodo.git ~/drone-ai && cd ~/drone-ai
   # Pastikan models/galodo_seg.hef dan models/model_manifest.json sudah terpasang
   ```
3. **Setup Otomatis 1-Perintah (Idempoten):**
   ```bash
   sudo bash scripts/setup_rpi.sh
   ```
   Skrip ini memasang `.venv`, mengatur `.env` (`INFERENCE_BACKEND=hailo` + `OPERATOR_PIN` wajib di mode lapangan), mengaktifkan Wi-Fi Access Point **`AEROGUARD-SUMBAR`** (`192.168.50.1`), memasang aturan *udev* USB 3.0 MicroSD auto-ingest, serta menjalankan layanan `systemd` `aeroguard-edge` & `aeroguard-api`.
4. **Verifikasi Hardware & Benchmark:**
   ```bash
   hailortcli fw-control identify
   .venv/bin/python scripts/benchmark_edge.py --backend hailo --frames 200
   ```
5. **Operasi Lapangan *Blank-Spot*:** Hubungkan HP/Tablet ke Wi-Fi **`AEROGUARD-SUMBAR`**, buka **`http://192.168.50.1:8000`**, lalu colokkan MicroSD drone ke Card Reader USB 3.0.

---

## 10. Target Kinerja Ilmiah (KPI) & Status Kesiapan Saat Ini

| Kategori | Metrik / Status | Target KPI | Status Saat Ini |
|---|---|---|---|
| **Software, GIS, & Web-GIS** | Pytest, Vitest, ESLint, Vite Build | 100% lulus, 0 warning | **Siap** (Seluruh test backend & frontend hijau, *Offline Topo* dengan disk tile cache) |
| **Akurasi Segmentasi AI** | $\text{mIoU}$ pada dataset uji lokal | $\ge 0.75$ | **Menunggu Training Colab** (`models/galodo_seg.onnx` saat ini masih MVP stub 274 B) |
| **Retensi Kuantisasi INT8** | Penurunan $\text{mIoU}$ FP32 → `.hef` INT8 | $\le 3\%$ | **Menunggu NB-05 Colab** |
| **Kalibrasi Skor** | Expected Calibration Error ($\text{ECE}$) | $\le 0.08$ | **Pipeline siap** (`calibration_ece.py` teruji) |
| **Akurasi Spasial Metrologi** | Uji Target Terpal $4\text{m}\times 4\text{m}$ (70m AGL) | $\text{MAPE} \le 10\%$, $\text{RMSE} \le 5\text{m}$ | **Simulasi sintetis `< 1%`**; uji lapangan nyata menunggu hardware RPi 5 & drone |
| **Ketahanan Edge Daemon** | RAM `main_edge.py` & latensi inferensi | RAM `< 200 MB`, $\le 50\text{ ms/frame}$ | **Terverifikasi di Laptop** (RAM 149–166 MB, ONNX CPU ~6–7 ms/frame) |

---

## 11. Referensi Utama & Dokumen Terkait
- Arsitektur Teknis: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)
- Spesifikasi API & UI/UX: [`docs/DESIGN.md`](docs/DESIGN.md)
- Panduan Implementasi & Tools: [`docs/IMPLEMENTATION_GUIDE.md`](docs/IMPLEMENTATION_GUIDE.md), [`docs/TOOLS_AND_SETUP.md`](docs/TOOLS_AND_SETUP.md)
- Blueprint Penelitian Lengkap: [`Blueprint_Riset_AEROGUARD_GALODO.md`](Blueprint_Riset_AEROGUARD_GALODO.md)
- Rencana Kerja Vertikal: [`tasks/plan.md`](tasks/plan.md) & [`tasks/todo.md`](tasks/todo.md)
