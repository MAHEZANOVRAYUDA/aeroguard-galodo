# Implementation Plan: AEROGUARD-GALODO (Offline-First Edge-AI & GIS System)

## Overview
Rencana ini memecah pengembangan sistem **AEROGUARD-GALODO** menjadi **18 tugas atomik teriris vertikal** (berukuran S/M) yang dapat dikerjakan secara terstruktur dan paralel di **Laptop Windows (Core i5 Gen 11 + RTX 2050)** serta **Google Colab Pro**, sehingga 85–90% sistem sudah hidup, teruji *end-to-end*, dan siap *plug-and-play* ke **Raspberry Pi 5 + Hailo AI HAT+ + Drone Ready-to-Fly** saat perangkat keras tiba.

Seluruh spesifikasi arsitektur, rumus matematis, kontrak API, dan token UI merujuk pada [ARCHITECTURE.md](../docs/ARCHITECTURE.md), [DESIGN.md](../docs/DESIGN.md), [TOOLS_AND_SETUP.md](../docs/TOOLS_AND_SETUP.md), dan [IMPLEMENTATION_GUIDE.md](../docs/IMPLEMENTATION_GUIDE.md).

---

## Architecture Decisions
1. **Hexagonal Hardware Abstraction Layer (HAL):** Mesin inferensi dibungkus oleh `BaseInferenceEngine` (`onnx` untuk Laptop, `hailo` untuk RPi 5, `mock` untuk CI/test) sehingga perpindahan dari Laptop ke Raspberry Pi cukup mengubah 1 baris `.env`.
2. **Pemisahan 2-Layanan di Edge:** `edge/main_edge.py` berjalan *headless* (< 200 MB RAM) terpisah dari server FastAPI (`backend/app/main.py`) yang juga menyajikan *static bundle* React/MapLibre (`frontend/dist/`).
3. **Proyeksi Metrik Akurat (UTM 47S — `EPSG:32747`):** Perhitungan luas ($\text{m}^2$) dan geometri poligon dilakukan pada sistem proyeksi metrik resmi Sumatera Barat (`EPSG:32747`) sebelum dikonversi ke `EPSG:4326` GeoJSON.
4. **Komputasi Terpisah Laptop vs Google Colab Pro:** Laptop menjalankan pengembangan software, simulasi ONNX, dan pengujian GIS; Google Colab Pro menjalankan seluruh pelatihan PyTorch, ablasi CLAHE/QAT, dan kompilasi Hailo `.hef` melalui 5 notebook siap **Run All**.
5. **Jalur Eksekusi Vertikal (Fase 1 Software/GIS MVP → Fase 2 Colab AI Pipeline):** Sistem *end-to-end* dibuktikan hidup lebih dulu menggunakan ONNX *pretrained* + `.SRT` simulasi Sumbar, lalu model hasil training Colab tinggal disubstitusi (*drop-in*) ke `models/`.

---

## Dependency Graph

```text
Task 1 (Repo, Config, .gitignore, SQLite WAL)
  ├── Task 2 (Parser .SRT DJI + Generator Video/SRT Uji Sumbar)
  │     └── Task 3 (OpenCV Preprocess: Undistort, CLAHE-LAB, Blur & Keyframe)
  │           ├── Task 4 (Direct Georeferencing: DEMNAS + UTM 47S -> GeoJSON + OSM Roads)
  │           │     └── Task 6 (Edge Daemon main_edge.py + Auto-Ingest Watcher + E2E Test)
  │           └── Task 5 (HAL InferenceEngine: Mock + ONNX + Hailo Adapter Stub) ──┘
  │                 └── Task 7 (FastAPI Local API + RFC 7807 + Mission/GeoJSON Endpoints)
  │                       └── Task 8 (React + Vite + MapLibre Offline Web-GIS MVP + 6 UI States)
  │                             ├── Task 15 (Multi-Temporal Change Detection + Before-After Swipe)
  │                             ├── Task 16 (Human-in-the-Loop Review, Active Learning & PDF Sitrep)
  │                             └── Task 17 (RPi 5 Plug-and-Play Script, systemd & Stress Benchmark)
  │
  └── [PARALEL SETELAH TASK 1 & KONTRAK 6 KELAS TERKUNCI]
      Task 9 (Colab Config YAML, Class Remapper & Location-Disjoint Split — NB-01)
        └── Task 10 (Colab Pre-Training Baseline FloodNet/RescueNet — NB-02)
              └── Task 11 (Colab Fine-Tuning & Ablasi CLAHE-LAB — NB-03)
                    └── Task 12 (Colab Evaluasi mIoU/F1, Kalibrasi ECE & Ekspor ONNX — NB-04)
                          └── Task 13 (Colab Hailo DFC Kompilasi INT8 PTQ vs QAT -> .hef — NB-05)
                                └── Task 14 (Drop-In Integrasi Model Galodo ke Laptop & Uji Regresi)

[SETELAH HARDWARE FISIK TIBA]
Task 17 + Task 14 ──> Task 18 (Aktivasi RPi 5 + Hailo, Kalibrasi Drone & Uji Metrologi 4x4m)
```

---

## Detailed Vertical Task Breakdown

### FASE 1 — Software & GIS End-to-End MVP di Laptop (Prioritas Pertama)

#### Task 1: Inisialisasi Struktur Monorepo, Config Fail-Fast & SQLite Store-and-Forward
**Description:** Membangun kerangka folder monorepo sesuai `ARCHITECTURE.md`, `.gitignore` standar Edge AI (`!models/*.hef`, `!models/*.onnx`), `.env.example`, validator konfigurasi `pydantic-settings` (`edge/config.py`), entitas domain inti (`edge/domain/entities.py`), serta lapisan SQLite WAL + antrean *Store-and-Forward* (`edge/adapters/sqlite_repo.py`).
**Acceptance criteria:**
- [x] Seluruh folder dasar (`edge/`, `backend/`, `frontend/`, `ml_colab/`, `models/`, `gis_data/`, `scripts/`, `tests/`) dan `.gitignore` sesuai standar Edge AI tersedia.
- [x] `edge/config.py` gagal cepat (*fail-fast*) dengan pesan jelas bila konfigurasi wajib tidak valid.
- [x] `sqlite_repo.py` menginisialisasi 7 tabel dalam mode `WAL` dan lolos uji tulis-baca-flush antrean `sync_queue` (< 50 KB/payload).
**Verification:**
- [x] Tests pass: `pytest tests/unit/test_sqlite_queue.py -v`
- [x] Manual check: Verifikasi file `.gitignore` tidak memblokir `models/test.hef` dan `models/test.onnx` (`git check-ignore`).
**Dependencies:** None
**Files likely touched:**
- `.gitignore`, `.env.example`, `edge/config.py`, `edge/domain/entities.py`, `edge/adapters/sqlite_repo.py`, `tests/unit/test_sqlite_queue.py`
**Estimated scope:** Medium (5–6 files)

---

#### Task 2: Parser Telemetri `.SRT` DJI & Generator Data Uji Simulasi Sumatera Barat
**Description:** Membangun parser toleran untuk file `.SRT` DJI (Mini 3 / Mini 4 Pro / Mavic) yang mengekstrak `timestamp_sec`, `lat`, `lon`, `rel_alt`, `abs_alt`, serta menghitung *heading* antar titik GPS. Dilengkapi skrip generator video sintetis + `.SRT` realistis melintasi koordinat koridor Lembah Anai, Sumatera Barat untuk pengujian lokal.
**Acceptance criteria:**
- [x] `srt_parser.py` mem-parsing format standar DJI Fly (termasuk tag `<font>` dan variasi bracket `[latitude: ...]`) dengan akurasi 100% dan menangani blok korup secara aman tanpa *crash*.
- [x] Skrip `ml_colab/scripts/synthetic_srt_gen.py` mampu menghasilkan pasangan file `sample_lembah_anai.mp4` + `.srt` (durasi 10 detik, koordinat Sumbar) secara deterministik.
- [x] Perhitungan *heading* ($\psi$) antar koordinat GPS tervalidasi oleh *unit test*.
**Verification:**
- [x] Tests pass: `pytest tests/unit/test_srt_parser.py -v`
- [x] Manual check: Jalankan generator dan pastikan output `.srt` terbaca kembali oleh `srt_parser.py`.
**Dependencies:** Task 1
**Files likely touched:**
- `edge/adapters/srt_parser.py`, `ml_colab/scripts/synthetic_srt_gen.py`, `tests/unit/test_srt_parser.py`
**Estimated scope:** Small (3 files)

---

#### Task 3: Pipeline Pra-Pemrosesan OpenCV (Undistort, CLAHE-LAB & Smart Keyframe Filter)
**Description:** Mengimplementasikan modul `edge/adapters/cv_preprocess.py` beserta file intrinsik nominal `models/camera_intrinsics.json` untuk melakukan *pinhole undistortion* dengan peta *remap* ter-cache, normalisasi **CLAHE pada kanal L (CIELAB)** yang dapat di-toggle via flag, serta penyaringan frame buram berbasis *Laplacian Variance* dan langkah jarak GPS.
**Acceptance criteria:**
- [x] Fungsi `undistort()` menggunakan cache peta remap (tidak menghitung ulang `initUndistortRectifyMap` tiap frame).
- [x] Fungsi `apply_clahe_lab()` hanya memodifikasi kanal `L` dan mempertahankan dimensi `(H, W, 3)` RGB; dapat dinonaktifkan untuk kebutuhan ablasi.
- [x] Filter keyframe otomatis membuang frame buram ($\text{Var}(\nabla^2 I) < \tau$) dan memilih frame tajam saat seluruh jendela di bawah ambang.
**Verification:**
- [x] Tests pass: `pytest tests/unit/test_clahe_blur.py -v`
- [x] Manual check: Bandingkan waktu proses 10 frame (harus < 50 ms/frame di CPU laptop).
**Dependencies:** Task 1, Task 2
**Files likely touched:**
- `edge/adapters/cv_preprocess.py`, `models/camera_intrinsics.json`, `tests/unit/test_clahe_blur.py`
**Estimated scope:** Small (3 files)

---

### Checkpoint 1 — Pondasi Data & Visi Komputer (Setelah Tasks 1–3)
- [x] `pytest tests/unit/ -v` hijau 100%.
- [x] Video & `.SRT` simulasi Sumatera Barat berhasil diekstrak menjadi keyframe tajam + koordinat GPS.
- [x] Commit git atomik: `feat(edge): foundation sqlite wal, dji srt parser, and opencv preprocessing`.

---

#### Task 4: Engine *Direct Georeferencing* (DEMNAS + UTM 47S → GeoJSON) & Overlay Jalan OSM
**Description:** Membangun logika domain `edge/domain/georef.py`, pembaca raster **DEMNAS BIG** (`edge/adapters/demnas_raster.py` dengan fallback elegan ke `rel_alt`), dan detektor perpotongan jaringan jalan **OSM Sumatera Barat** (`edge/adapters/osm_roads.py`) plus utilitas penyiapan data spasial Sumbar (`scripts/fetch_sumbar_gis.py`).
**Acceptance criteria:**
- [x] Proyeksi piksel Nadir ($-90^\circ$) menghasilkan koordinat WGS84 (`EPSG:4326`) dan luas metrik akurat menggunakan proyeksi UTM Zona 47S (`EPSG:32747`).
- [x] Uji metrologi sintetis: kotak piksel simulasi $4\text{m}\times 4\text{m}$ pada $H_{\text{AGL}} = 70\text{m}$ menghasilkan luas terhitung dalam toleransi galat $< 1\%$.
- [x] Poligon yang memotong geometri jalan OSM otomatis ditandai `intersects_road=True` beserta nama ruas jalannya, dan output memenuhi skema `GeoJSON FeatureCollection` di `DESIGN.md`.
**Verification:**
- [x] Tests pass: `pytest tests/unit/test_georef.py -v`
- [x] Manual check: Buka hasil file `.geojson` uji di QGIS / geojson.io dan pastikan jatuh tepat di koridor Lembah Anai, Sumatera Barat.
**Dependencies:** Task 1, Task 3
**Files likely touched:**
- `edge/ports/spatial_port.py`, `edge/domain/georef.py`, `edge/adapters/demnas_raster.py`, `edge/adapters/osm_roads.py`, `scripts/fetch_sumbar_gis.py`, `tests/unit/test_georef.py`
**Estimated scope:** Medium (5–6 files)

---

#### Task 5: Hardware Abstraction Layer (HAL) — ONNX, Mock & Hailo Adapter + Manifest
**Description:** Mengimplementasikan `BaseInferenceEngine`, `OnnxInferenceEngine` (CUDA/CPU untuk laptop + dukungan *Temperature Scaling* dari `models/model_manifest.json`), `HailoInferenceEngine` (`PyHailoRT` siap pakai di RPi 5 dengan *graceful degradation* ke CPU jika NPU gagal), `MockInferenceEngine`, dan `InferenceFactory`.
**Acceptance criteria:**
- [x] Pergantian `INFERENCE_BACKEND=mock|onnx|hailo` di `.env` menukar engine secara transparan tanpa mengubah kode pemanggil.
- [x] `OnnxInferenceEngine` berhasil memuat model ONNX segmentasi ringan (pretrained sementara untuk MVP) dan mengembalikan `SegmentationOutput` dengan `class_mask` (0..5), `confidence_map` terkalibrasi, dan `inference_ms`.
- [x] `HailoInferenceEngine` lulus *static import guard* di Windows (tidak error saat `hailo_platform` belum terinstal di laptop) dan memiliki *fallback* aman.
**Verification:**
- [x] Tests pass: `pytest tests/unit/test_inference_hal.py -v`
- [x] Manual check: Uji inferensi 1 gambar menggunakan `INFERENCE_BACKEND=onnx` di laptop dan catat latensi ms.
**Dependencies:** Task 1
**Files likely touched:**
- `edge/ports/inference_port.py`, `edge/adapters/inference_onnx.py`, `edge/adapters/inference_hailo.py`, `edge/adapters/inference_mock.py`, `edge/adapters/factory.py`, `models/model_manifest.json`, `tests/unit/test_inference_hal.py`
**Estimated scope:** Medium (6 files)

---

#### Task 6: Standalone Edge Inference Daemon (`main_edge.py`) & *Auto-Ingest Watcher*
**Description:** Merakit seluruh Lapisan 1–3 ke dalam daemon *headless* `edge/main_edge.py` dan `edge/adapters/ingest_watcher.py` yang memantau `WATCH_DIR`, menjalankan pipeline penuh (idempotensi SHA-256 → keyframe → CLAHE → HAL inferensi → proyeksi GeoJSON → overlay jalan → simpan SQLite & antrean *Store-and-Forward*), serta mencatat telemetri RAM/CPU/SSD.
**Acceptance criteria:**
- [x] Menaruh pasangan `sample.mp4` + `sample.srt` ke `data/incoming/` otomatis memicu pemrosesan penuh sampai status misi `COMPLETED` dan poligon GeoJSON + *overlay image* tersimpan.
- [x] Memasukkan file yang sama kedua kalinya dilewati secara idempoten (tidak ada data ganda di SQLite).
- [x] Jejak memori proses `main_edge.py` terukur dan dicatat (target operasional < 200 MB pada mode Edge).
**Verification:**
- [x] Tests pass: `pytest tests/integration/test_pipeline_e2e.py -v`
- [x] Manual check: Jalankan `python edge/main_edge.py --once` pada video simulasi Sumbar dan periksa baris baru di `data/aeroguard.db`.
**Dependencies:** Task 3, Task 4, Task 5
**Files likely touched:**
- `edge/adapters/ingest_watcher.py`, `edge/main_edge.py`, `tests/integration/test_pipeline_e2e.py`
**Estimated scope:** Medium (3–4 files)

---

### Checkpoint 2 — Pipeline Edge End-to-End Hidup (Setelah Tasks 4–6)
- [x] Seluruh *unit* & *integration test* Edge lulus (`pytest tests/ -v`).
- [x] Video + `.SRT` simulasi mengalir otomatis menjadi GeoJSON + entri antrean offline SQLite di Laptop.
- [x] Commit git atomik: `feat(edge): georeferencing engine, inference HAL, and standalone edge daemon`.

---

#### Task 7: Local Offline Web-GIS API (FastAPI + Pydantic v2 + RFC 7807)
**Description:** Membangun layanan API lokal di `backend/app/` yang membaca database SQLite (mode WAL), menyediakan endpoint `/api/v1/system/health`, `/api/v1/missions`, `/api/v1/missions/{id}/geojson`, `/api/v1/missions/{id}/keyframes`, `/api/v1/missions/simulate-ingest`, `/api/v1/sync/queue`, menyajikan gambar *overlay* & *static frontend*, serta menerapkan amplop error **RFC 7807**.
**Acceptance criteria:**
- [x] Seluruh endpoint tervalidasi ketat oleh skema Pydantic v2 (nol `Any` tidak tervalidasi) dan mengembalikan `application/problem+json` (RFC 7807) pada status 400/404/422/500.
- [x] Endpoint `/api/v1/missions/{id}/geojson` mengembalikan `FeatureCollection` valid lengkap dengan disclaimer verifikasi operator.
- [x] Endpoint `/api/v1/missions/simulate-ingest` memungkinkan pemicuan misi uji langsung dari UI Laptop.
**Verification:**
- [x] Tests pass: `pytest tests/integration/test_api_contracts.py -v`
- [x] Manual check: Jalankan `uvicorn backend.app.main:app --port 8000` dan buka `http://127.0.0.1:8000/docs`.
**Dependencies:** Task 6
**Files likely touched:**
- `backend/app/main.py`, `backend/app/schemas.py`, `backend/app/routers/missions.py`, `backend/app/routers/system.py`, `tests/integration/test_api_contracts.py`
**Estimated scope:** Medium (5 files)

---

#### Task 8: Offline Web-GIS Dashboard MVP (React + Vite + Tailwind + MapLibre GL JS)
**Description:** Membangun antarmuka *Map-First* di `frontend/` dengan arsitektur Feature-Sliced Design ringan: kanvas **MapLibre GL JS** (mendukung PMTiles offline Sumatera Barat + fallback grid offline), layer poligon GeoJSON berwarna per 6 kelas Galodo, penanda jalan terputus, panel ringkasan misi + foto bukti udara, tombol simulasi ingest, toggle tema Sunlight/Posko, dan **6 UI States Matrix** lengkap.
**Acceptance criteria:**
- [x] `npm run build` menghasilkan *static bundle* ringan di `frontend/dist/` yang langsung tersaji oleh FastAPI di `http://127.0.0.1:8000/` tanpa memerlukan server Node.js saat produksi/RPi.
- [x] Seluruh 6 UI States (*Ideal, Empty, Loading Skeleton, Error RFC 7807, Overflow truncation, Optimistic*) terimplementasi dan diuji pada viewport mobile (360px) dan desktop.
- [x] Klik poligon di peta menampilkan detail luas ($\text{m}^2$), confidence terkalibrasi, nama jalan terdampak, dan gambar *overlay* udara.
**Verification:**
- [x] Build succeeds: `cd frontend; npm run build`
- [x] Tests pass: `cd frontend; npm run test -- --run`
- [x] Manual check: Buka `http://127.0.0.1:8000`, unggah video simulasi Sumbar, dan verifikasi peta poligon muncul mulus tanpa akses internet.
**Dependencies:** Task 7
**Files likely touched:**
- `frontend/package.json`, `frontend/vite.config.ts`, `frontend/src/app/*`, `frontend/src/pages/MissionMapPage.tsx`, `frontend/src/features/map/*`, `frontend/src/shared/api/client.ts`
**Estimated scope:** Medium-Large (pecah commit internal: scaffold → map+panel → build integrasi FastAPI)

---

### Checkpoint 3 — Fase 1 MVP End-to-End Siap Demo ke Dosen! (Setelah Tasks 7–8)
- [x] Seluruh test Python & Frontend lulus; `frontend/dist/` terpasang dan tersaji oleh FastAPI.
- [x] Demo lengkap berjalan mulus di Laptop Windows dalam mode *airplane/offline* (video simulasi → poligon GeoJSON Sumbar tampil di Web-GIS).
- [x] Commit git atomik: `feat(webgis): fastapi local api and offline maplibre react dashboard mvp`.

---

### FASE 2 — Pipeline Dataset, Eksperimen Model & Ekspor (Google Colab Pro — Dapat Berjalan Paralel)

#### Task 9: Konfigurasi Dataset Galodo, Skrip Pemetaan 6 Kelas & Notebook `01_dataset_prep_and_split.ipynb`
**Description:** Menyusun `ml_colab/configs/classes_galodo.yaml`, `ml_colab/configs/train_config.yaml`, helper `ml_colab/scripts/dataset_mapper.py`, serta **Notebook 01** siap *Run All* di Google Colab Pro untuk mengunduh dataset open-source gratis (**FloodNet, RescueNet, UAV-Landslide**), menyelaraskan label ke 6 kelas Galodo, dan menerapkan **Location-Disjoint Split (70/15/15)** anti *data leakage*.
**Acceptance criteria:**
- [x] `dataset_mapper.py` lulus *unit test* untuk pemetaan indeks kelas dan jaminan tidak ada overlap ID lokasi/misi antara `train`, `val`, dan `test`.
- [x] Notebook `01_dataset_prep_and_split.ipynb` bersih, terdokumentasi per sel, mem-mount Google Drive, dan menghasilkan ringkasan distribusi piksel per kelas.
**Verification:**
- [x] Tests pass: `pytest tests/unit/test_dataset_mapper.py -v`
- [x] Manual check: Validasi sintaks JSON notebook (`python -m json.tool`).
**Dependencies:** Task 1 (dapat berjalan paralel dengan Tasks 4–8!)
**Files likely touched:**
- `ml_colab/configs/classes_galodo.yaml`, `ml_colab/configs/train_config.yaml`, `ml_colab/scripts/dataset_mapper.py`, `ml_colab/notebooks/01_dataset_prep_and_split.ipynb`, `tests/unit/test_dataset_mapper.py`
**Estimated scope:** Medium (5 files)

---

#### Task 10: Notebook Pre-Training Baseline (`02_train_baseline_floodnet_rescuenet.ipynb`)
**Description:** Membangun **Notebook 02** siap *Run All* di Google Colab Pro (GPU L4/T4/A100) yang melatih model utama **`YOLOv8s-seg`** dan **`SegFormer-B0 (BN)`** pada dataset terstandar dengan augmentasi `Albumentations` tersinkronisasi, *mixed precision* (`AMP`), checkpoint otomatis ke Google Drive, dan pencatatan kurva loss/mIoU per epoch.
**Acceptance criteria:**
- [x] Notebook mendukung pemilihan model (`model_arch = "yolov8s-seg" | "segformer-b0-bn"`) dari `train_config.yaml`.
- [x] Augmentasi citra dan masker berjalan dalam *lockstep* (`Albumentations`) dan menampilkan grid visualisasi sampel augmentasi sebelum training dimulai.
- [x] Menyimpan checkpoint terbaik (`baseline_best.pt`) dan log CSV metrik otomatis ke Google Drive agar aman jika sesi Colab terputus.
**Verification:**
- [x] Manual check: Validasi sintaks notebook + *dry-run* 1 batch di Colab / fungsi helper lokal.
**Dependencies:** Task 9
**Files likely touched:**
- `ml_colab/notebooks/02_train_baseline_floodnet_rescuenet.ipynb`
**Estimated scope:** Small (1–2 files)

---

#### Task 11: Notebook Fine-Tuning Domain Tropis & Studi Ablasi CLAHE (`03_finetune_clahe_sumbar_galodo.ipynb`)
**Description:** Membangun **Notebook 03** siap *Run All* untuk melakukan *fine-tuning* dari bobot baseline (mendukung penambahan folder dataset lokal `Sumbar-Galodo-UAV` dari ekspor CVAT/Label Studio saat sudah tersedia) serta menjalankan **Ablasi 1: Tanpa CLAHE vs Dengan CLAHE-LAB** secara terukur.
**Acceptance criteria:**
- [x] Notebook otomatis mendeteksi apakah folder data lokal Sumbar sudah diisi; jika belum, tetap bisa menjalankan eksperimen ablasi CLAHE-LAB pada subset uji cuaca gelap/mendung.
- [x] Menghasilkan tabel komparasi CSV & grafik batang mIoU dan F1 per kelas (Tanpa CLAHE vs Dengan CLAHE-LAB) siap masuk naskah jurnal.
**Verification:**
- [x] Manual check: Verifikasi skrip pra-pemrosesan CLAHE di Notebook 03 identik parameter-nya (`clipLimit=2.0, tileGridSize=(8,8)`) dengan `edge/adapters/cv_preprocess.py` (mencegah *train-serve skew*!).
**Dependencies:** Task 3, Task 10
**Files likely touched:**
- `ml_colab/notebooks/03_finetune_clahe_sumbar_galodo.ipynb`
**Estimated scope:** Small (1–2 files)

---

#### Task 12: Evaluasi Metrik Ilmiah, Kalibrasi Confidence (ECE) & Ekspor ONNX (`04_ablation_ece_and_onnx_export.ipynb`)
**Description:** Membangun helper `ml_colab/scripts/calibration_ece.py` dan **Notebook 04** untuk menghitung matriks kebingungan, mIoU/F1 per kelas, optimasi **Temperature Scaling** (*Expected Calibration Error* sebelum vs sesudah kalibrasi), ekspor model ke **`models/galodo_seg.onnx`** (opset stabil untuk ONNX Runtime & Hailo DFC), dan generasi otomatis `models/model_manifest.json`.
**Acceptance criteria:**
- [x] `calibration_ece.py` lolos *unit test* perhitungan ECE dan penurunan NLL via Temperature Scaling.
- [x] Notebook memverifikasi kesamaan output PyTorch FP32 vs ONNX (`np.allclose` dalam toleransi $10^{-3}$) sebelum menyimpannya sebagai artefak siap unduh.
- [x] Menghasilkan `model_manifest.json` lengkap berisi suhu kalibrasi $T$, ukuran input, normalisasi, dan versi model.
**Verification:**
- [x] Tests pass: `pytest tests/unit/test_calibration_ece.py -v`
- [x] Manual check: Pastikan file `galodo_seg.onnx` hasil ekspor berukuran < 25 MB.
**Dependencies:** Task 11
**Files likely touched:**
- `ml_colab/scripts/calibration_ece.py`, `ml_colab/notebooks/04_ablation_ece_and_onnx_export.ipynb`, `tests/unit/test_calibration_ece.py`
**Estimated scope:** Small (3 files)

---

#### Task 13: Notebook Kompilasi Hailo DFC INT8 PTQ vs QAT (`05_hailo_dfc_int8_compile_and_eval.ipynb`)
**Description:** Membangun **Notebook 05** (Linux x86_64 di Colab / WSL2) yang menuntun langkah kompilasi `.onnx` → `.har` → **`.hef`** melalui **Hailo Dataflow Compiler (DFC v3.x)** untuk target `hailo8` (26 TOPS) dan `hailo8l` (13 TOPS), menggunakan 1.024 citra kalibrasi representatif, serta membandingkan akurasi emulator **FP32 vs INT8 PTQ vs INT8 QAT** guna menghasilkan tabel ablasi publikasi.
**Acceptance criteria:**
- [x] Menyertakan skrip persiapan 1.024 citra kalibrasi otomatis dari split validasi.
- [x] Mendukung pemilihan target chip (`hw_arch = "hailo8" | "hailo8l"`) sesuai AI HAT+ yang dibeli di Shopee.
- [x] Mengemas bundel artefak final (`galodo_seg.onnx`, `galodo_seg.hef`, `model_manifest.json`, dan tabel CSV ablasi) ke 1 folder siap unduh ke laptop.
**Verification:**
- [x] Manual check: Verifikasi alur perintah Hailo DFC (`hailo parser onnx` → `hailo optimize` → `hailo compiler`) dan *output artifact checklist*.
**Dependencies:** Task 12
**Files likely touched:**
- `ml_colab/notebooks/05_hailo_dfc_int8_compile_and_eval.ipynb`
**Estimated scope:** Small (1–2 files)

---

#### Task 14: Integrasi *Drop-In* Model Terlatih Galodo ke Laptop & Uji Regresi
**Description:** Menempatkan `galodo_seg.onnx` dan `model_manifest.json` hasil ekspor Colab ke folder `models/` di Laptop, memverifikasi deteksi 6 kelas Galodo pada video uji, dan memastikan seluruh tes integrasi *end-to-end* tetap lulus tanpa perubahan kode aplikasi.
**Acceptance criteria:**
- [x] `main_edge.py` memuat model baru secara otomatis hanya lewat `models/model_manifest.json` dan `INFERENCE_BACKEND=onnx`.
- [x] Video uji menghasilkan poligon 6 kelas Galodo terkalibrasi (bukan lagi kelas generik pretrained) dan tampil rapi di Offline Web-GIS Dashboard.
**Verification:**
- [x] Tests pass: `pytest tests/ -v`
- [x] Manual check: Bandingkan output visual overlay sebelum vs sesudah substitusi model.
**Dependencies:** Task 8, Task 12
**Files likely touched:**
- `models/galodo_seg.onnx`, `models/model_manifest.json`, `tests/integration/test_pipeline_e2e.py`
**Estimated scope:** Small (2–3 files)

---

### Checkpoint 4 — Otak AI Galodo Terlatih & Terintegrasi (Setelah Tasks 9–14)
- [ ] Seluruh 5 notebook Colab tereksekusi bersih, tabel ablasi CLAHE + ECE + PTQ/QAT tercatat.
- [ ] Model `galodo_seg.onnx` (dan `.hef`) sudah masuk `models/` (< 25 MB, ter-whitelist di Git) dan aktif di Laptop MVP.
- [ ] Commit git atomik: `feat(ml): colab training pipeline, ablation notebooks, and galodo onnx/hef artifacts`.

---

### FASE 3 — Fitur Kebencanaan Lanjutan & Kesiapan *Plug-and-Play* Raspberry Pi 5

#### Task 15: *Multi-Temporal Change Detection* (Homography) & Panel *Before-After Swipe* di UI
**Description:** Mengimplementasikan `edge/domain/change_detection.py` (`AKAZE/ORB + RANSAC Homography` antar misi berkala pada koordinat GPS terdekat) beserta endpoint API perubahan dan komponen slider *Before-After* di `frontend/` untuk fase mitigasi pra-bencana.
**Acceptance criteria:**
- [x] Dua misi pada lokasi sama dengan pergeseran sudut/posisi kecil berhasil diselaraskan ($H_{3\times3}$, inliers $\ge 15$) dan menghasilkan poligon delta (`NEW_LANDSLIDE`, `FLOOD_EXPANSION`, `CHANNEL_BLOCKAGE`).
- [x] Bila fitur tidak mencukupi, sistem jujur mengembalikan status `UNALIGNED` (tidak mengarang peta perubahan).
- [x] Panel *Before-After Swipe* di Web-GIS bekerja mulus di layar sentuh HP maupun mouse desktop.
**Verification:**
- [x] Tests pass: `pytest tests/unit/test_homography.py -v` & `cd frontend; npm run test -- --run`
- [x] Build succeeds: `cd frontend; npm run build`
**Dependencies:** Task 8
**Files likely touched:**
- `edge/domain/change_detection.py`, `backend/app/routers/missions.py`, `frontend/src/pages/BeforeAfterPage.tsx`, `tests/unit/test_homography.py`
**Estimated scope:** Medium (4 files)

---

#### Task 16: Verifikasi *Human-in-the-Loop*, Ekspor *Active Learning* & Laporan PDF Sitrep Offline
**Description:** Menyelesaikan endpoint verifikasi operator (`POST /api/v1/polygons/{id}/review`) dengan *Optimistic UI update* di React, pengemasan otomatis frame `is_hard_negative` untuk siklus *Active Learning* lokal, serta generator **Laporan Sitrep PDF** *offline* (`ReportLab`) berisi peta/ringkasan luas terdampak dan daftar jalan terputus.
**Acceptance criteria:**
- [x] Operator dapat mengonfirmasi/menolak/mengoreksi kelas poligon dengan respons UI instan (*optimistic*) dan rollback aman jika request gagal.
- [x] Tombol ekspor *Active Learning* menghasilkan arsip ZIP berisi frame + metadata koreksi siap diimpor ke CVAT/Label Studio.
- [x] `GET /api/v1/missions/{id}/report.pdf` menghasilkan dokumen PDF valid (< 2 detik) secara 100% offline.
**Verification:**
- [x] Tests pass: `pytest tests/integration/test_reviews_and_pdf.py -v`
- [x] Manual check: Unduh dan buka PDF Sitrep dari browser dalam kondisi internet dimatikan.
**Dependencies:** Task 8
**Files likely touched:**
- `backend/app/routers/reviews.py`, `backend/app/routers/reports.py`, `backend/app/services/pdf_report.py`, `frontend/src/features/review/*`, `tests/integration/test_reviews_and_pdf.py`
**Estimated scope:** Medium (5 files)

---

#### Task 17: Paket *Plug-and-Play* Raspberry Pi 5 (`setup_rpi.sh`, `systemd`, Wi-Fi AP & Stress Test Harness)
**Description:** Membuat skrip deployment 1-perintah `scripts/setup_rpi.sh`, file unit `systemd` terpisah (`aeroguard-edge.service` & `aeroguard-api.service`), konfigurasi *Wi-Fi Access Point* (`AEROGUARD-SUMBAR`), skrip *udev* auto-mount USB 3.0 MicroSD, serta skrip *benchmark* SWaP-C (mencatat P50/P95/P99 latency, FPS, RAM, dan suhu ke CSV).
**Acceptance criteria:**
- [ ] `scripts/setup_rpi.sh` lolos validasi sintaks (`bash -n` / `shellcheck`) dan bersifat idempoten.
- [ ] Skrip benchmark `scripts/benchmark_edge.py` berjalan di laptop (`onnx`) maupun RPi (`hailo`) dengan format output CSV identik untuk tabel perbandingan jurnal.
- [ ] Panduan *plug-and-play* 5-langkah diverifikasi lengkap pada `README.md`.
**Verification:**
- [ ] Manual check: Jalankan `python scripts/benchmark_edge.py --backend onnx --frames 50` di laptop dan verifikasi file CSV hasil benchmark terbentuk.
**Dependencies:** Task 6, Task 14, Task 16
**Files likely touched:**
- `scripts/setup_rpi.sh`, `scripts/benchmark_edge.py`, `scripts/systemd/aeroguard-edge.service`, `scripts/systemd/aeroguard-api.service`, `README.md`
**Estimated scope:** Medium (5 files)

---

### Checkpoint 5 — Sistem 100% Siap *Plug-and-Play* Sebelum Belanja/Tiba Hardware (Setelah Tasks 15–17)
- [ ] Seluruh *unit test*, *integration test*, dan *frontend build* hijau 100%.
- [ ] Seluruh sistem (daemon, API, Web-GIS offline, Change Detection, PDF Sitrep, Notebook Colab) terintegrasi penuh di Laptop.
- [ ] Commit git atomik: `feat(deploy): change detection, active learning pdf sitrep, and rpi5 plug-and-play scripts`.

---

### FASE 4 — Aktivasi Hardware Fisik & Validasi Lapangan (Setelah Alat dari Shopee Tiba)

#### Task 18: Deployment Fisik RPi 5 + Hailo, Kalibrasi Kamera Drone, Data Lokal & Uji Metrologi $4\text{m}\times 4\text{m}$
**Description:** Menjalankan `scripts/setup_rpi.sh` pada Raspberry Pi 5 + Hailo AI HAT+, memverifikasi inferensi `models/galodo_seg.hef` nyata, mengkalibrasi lensa drone (*chessboard*), mengambil 300–500 keyframe lokal Sumatera Barat untuk *re-run* Notebook 03–05 di Colab, lalu mengeksekusi **Uji Metrologi Target Terpal $4\text{m}\times 4\text{m}$** (40m/70m/100m) dan **Uji Medan Blank-Spot 6 Jam**.
**Acceptance criteria:**
- [ ] `hailortcli fw-control identify` hijau dan `main_edge.py` berjalan dengan `INFERENCE_BACKEND=hailo` (RAM < 200 MB, latensi P95 $\le 50\text{ ms}$, suhu $< 75^\circ\text{C}$).
- [ ] Galat metrologi lapangan pada Nadir 70m memenuhi target KPI ($\text{MAPE luas} \le 10\%$, $\text{RMSE posisi} \le 5\text{ m}$).
- [ ] Uji *blank-spot* tanpa PLN & tanpa internet membuktikan operasi baterai $\ge 6\text{ jam}$ dan sinkronisasi antrean SQLite pulih 100% saat kembali ke area bersinyal.
**Verification:**
- [ ] Benchmark nyata: `python scripts/benchmark_edge.py --backend hailo --frames 200`
- [ ] Manual check: Verifikasi seluruh tabel hasil eksperimen (Ablasi CLAHE, PTQ vs QAT, ECE, Metrologi, SWaP-C) siap masuk draf jurnal & laporan Monev LPPM.
**Dependencies:** Task 17 + Pengadaan Hardware Fisik Shopee
**Files likely touched:**
- `models/camera_intrinsics.json`, `models/galodo_seg.hef`, `models/model_manifest.json`
**Estimated scope:** Field Deployment & Validation

---

## Parallelization Opportunities
- **Aman Dikerjakan Paralel:** Setelah **Task 1** selesai (kontrak 6 kelas & struktur repo terkunci), **Fase 2 (Tasks 9–13: Notebook Colab Pro)** dapat dikerjakan paralel dengan **Tasks 4–8 (Software & Web-GIS Laptop)**—misalnya menjalankan training Colab di latar belakang sembari menulis kode FastAPI/React di laptop.
- **Harus Berurutan:** `Task 1 → Task 2 → Task 3 → Task 4 → Task 6 → Task 7 → Task 8` (rantai ketergantungan skema SQLite → Georef → Daemon → API → UI).

---

## Risks and Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| *Train-Serve Skew* antara pra-pemrosesan Colab vs Laptop/RPi | High | Gunakan parameter identik (`CLAHE clipLimit=2.0, tile=8x8`, normalisasi di `model_manifest.json`) dan uji silang 1 gambar referensi |
| Versi Hailo Dataflow Compiler tidak cocok dengan driver RPi OS | High | Kunci cabang **Hailo Model Zoo v2.x + DFC v3.x** khusus arsitektur Hailo-8/8L; siapkan *fallback* ONNX CPU di `HailoInferenceEngine` |
| File DEMNAS / PMTiles Sumatera Barat terlalu besar untuk Git | Medium | Ignore `gis_data/` di `.gitignore` dan sediakan skrip reproduktif `scripts/fetch_sumbar_gis.py` untuk memotong hanya koridor studi |
| RTX 2050 laptop kehabisan VRAM saat training lokal | Medium | Pindahkan 100% pelatihan berat & QAT ke **Google Colab Pro**; Laptop hanya menjalankan inferensi uji ONNX ringan |
| Ketidakcocokan format `.SRT` antar versi firmware DJI | Medium | Terapkan regex toleran di `srt_parser.py` dengan test suite multi-format DJI + fallback `rel_alt` bila `abs_alt` absen |

---

## Open Questions (Untuk Diverifikasi Saat Eksekusi)
- Koridor wilayah uji spesifik pertama di Sumatera Barat untuk pemotongan ubin DEMNAS & PMTiles (misalnya **Koridor Lembah Anai – Padang Panjang – Agam**, atau area sekitar kampus Anda)? *(Default sementara pada Task 4 adalah Koridor Lembah Anai – Padang, dapat diubah mudah lewat parameter bounding box di `scripts/fetch_sumbar_gis.py`).*
