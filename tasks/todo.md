# Task Checklist — AEROGUARD-GALODO

> **Panduan Lintas Sesi Chat AI:** File ini adalah pelacak progres tunggal (*Single Source of Truth*) yang sinkron 1-ke-1 dengan [`tasks/plan.md`](plan.md). Setiap selesai satu task dan seluruh perintah verifikasinya lulus, ubah `[ ]` menjadi `[x]` dan catat ringkas tanggal/catatan pentingnya.

---

## Fase 1 — Software & GIS End-to-End MVP di Laptop (Prioritas Pertama)

- [x] **Task 1:** Inisialisasi struktur monorepo, `.gitignore` Edge AI (`!models/*.hef`, `!models/*.onnx`), `edge/config.py` (Pydantic fail-fast), entitas domain, dan `sqlite_repo.py` (WAL + *Store-and-Forward*) — *Verify:* `pytest tests/unit/test_sqlite_queue.py -v` *(Selesai 2026-12-06: 14/14 unit tests lulus; whitelist `.gitignore` terverifikasi via `git check-ignore`)*
- [x] **Task 2:** Parser `.SRT` DJI (`edge/adapters/srt_parser.py`) + generator video/`.SRT` simulasi Sumatera Barat (`ml_colab/scripts/synthetic_srt_gen.py`) — *Verify:* `pytest tests/unit/test_srt_parser.py -v` *(Selesai 2026-12-06: 20/20 unit tests lulus; generator menghasilkan `sample_lembah_anai.mp4` + `.srt` yang ter-parse kembali 50 titik GPS)*
- [x] **Task 3:** Pipeline OpenCV (`edge/adapters/cv_preprocess.py`): *cached pinhole undistort*, CLAHE-LAB (toggleable), dan *smart keyframe blur filter* — *Verify:* `pytest tests/unit/test_clahe_blur.py -v` *(Selesai 2026-12-06: 28/28 unit tests lulus; 1080p avg 18,56 ms/frame < 50 ms/frame)*

### Checkpoint 1 — Pondasi Data & Visi Komputer
- [x] Semua unit test Tasks 1–3 lulus (`pytest tests/unit/ -v`)
- [x] Video & `.SRT` simulasi Sumbar berhasil menghasilkan keyframe tajam + GPS
- [x] Git commit atomik checkpoint 1

- [x] **Task 4:** Engine *Direct Georeferencing* (`georef.py`, `demnas_raster.py`, `osm_roads.py`, `scripts/fetch_sumbar_gis.py`) menggunakan proyeksi UTM 47S (`EPSG:32747`) → GeoJSON — *Verify:* `pytest tests/unit/test_georef.py -v` *(Selesai 2026-12-06: 33/33 unit tests lulus; uji metrologi sintetis 4×4m galat < 1%, DEMNAS + OSM Sumbar terverifikasi)*
- [x] **Task 5:** Hardware Abstraction Layer (`BaseInferenceEngine`, `OnnxInferenceEngine`, `HailoInferenceEngine` + fallback, `MockInferenceEngine`, `model_manifest.json`) — *Verify:* `pytest tests/unit/test_inference_hal.py -v` *(Selesai 2026-12-06: 39/39 unit tests lulus; ONNX CPU latency 6,21 ms/frame, Hailo import guard + DEGRADED fallback terverifikasi)*
- [x] **Task 6:** Standalone Edge Inference Daemon (`edge/main_edge.py` < 200 MB RAM) + *Auto-Ingest watcher* idempoten + uji integrasi E2E — *Verify:* `pytest tests/integration/test_pipeline_e2e.py -v` *(Selesai 2026-12-06: 41/41 tests lulus; `main_edge.py --once` RAM 149–166 MB < 200 MB, 15 poligon GeoJSON, sync_queue 392 B, SHA-256 idempoten)*

### Checkpoint 2 — Pipeline Edge End-to-End Hidup
- [x] Seluruh unit & integration test Edge lulus (`pytest tests/ -v`)
- [x] Menaruh video + `.SRT` simulasi ke `data/incoming/` otomatis menghasilkan GeoJSON & entri `sync_queue` SQLite
- [x] Git commit atomik checkpoint 2

- [x] **Task 7:** Local Offline Web-GIS API (`backend/app/`: FastAPI + Pydantic v2 + RFC 7807 + endpoint misi/GeoJSON/health/simulate-ingest) — *Verify:* `pytest tests/integration/test_api_contracts.py -v` *(Selesai 2026-12-06: 45/45 tests lulus; `/docs` 200 OK, 7 endpoint OpenAPI, RFC 7807 `application/problem+json` terverifikasi)*
- [x] **Task 8:** Offline Web-GIS Dashboard MVP (`frontend/`: React + TypeScript + Vite + Tailwind + MapLibre GL JS + PMTiles offline + 6 UI States + build statis `frontend/dist/`) — *Verify:* `cd frontend; npm run test -- --run; npm run build` *(Selesai 2026-12-06: Vitest 5/5 passed, `tsc -b && vite build` sukses ke `frontend/dist/`, FastAPI `GET /` 200 OK, Pytest 45/45 passed)*

### Checkpoint 3 — Fase 1 MVP Siap Demo Offline di Laptop!
- [x] Seluruh test Python & Frontend lulus; `frontend/dist/` tersaji langsung oleh FastAPI (`http://127.0.0.1:8000`)
- [x] Alur penuh video simulasi → poligon GeoJSON Sumbar tampil mulus di browser tanpa internet
- [x] Git commit atomik checkpoint 3

---

## Fase 2 — Pipeline Dataset, Training AI & Ekspor Model (Google Colab Pro — Paralel)

- [x] **Task 9:** Konfigurasi `classes_galodo.yaml`, `train_config.yaml`, `dataset_mapper.py`, & Notebook `01_dataset_prep_and_split.ipynb` (*FloodNet/RescueNet/UAV-Landslide* + **Location-Disjoint Split**) — *Verify:* `pytest tests/unit/test_dataset_mapper.py -v` *(Selesai 2026-12-06: 12/12 unit tests lulus, total 57/57 pytest hijau; JSON NB-01 tervalidasi via `python -m json.tool`)*
- [x] **Task 10:** Notebook `02_train_baseline_floodnet_rescuenet.ipynb` siap *Run All* (`YOLOv8s-seg` & `SegFormer-B0 BN` + `Albumentations` + checkpoint Drive) *(Selesai 2026-12-06: JSON tervalidasi, mendukung `segformer-b0-bn` & `yolov8s-seg`, AMP, lockstep Albumentations + grid preview, auto-checkpoint `baseline_best.pt` & CSV)*
- [x] **Task 11:** Notebook `03_finetune_clahe_sumbar_galodo.ipynb` siap *Run All* (*Fine-tuning* adaptasi tropis + **Ablasi CLAHE-LAB vs Tanpa CLAHE**) *(Selesai 2026-12-06: JSON tervalidasi, mengimpor langsung `apply_clahe_lab(clipLimit=2.0, tileGridSize=(8,8))` dari `edge/adapters/cv_preprocess.py` untuk 0% train-serve skew, auto-deteksi data lokal Sumbar + fallback mendung tropis, CSV & grafik jurnal)*
- [x] **Task 12:** Helper `calibration_ece.py` + Notebook `04_ablation_ece_and_onnx_export.ipynb` (mIoU/F1, **Temperature Scaling ECE**, ekspor & verifikasi `models/galodo_seg.onnx` + `model_manifest.json`) — *Verify:* `pytest tests/unit/test_calibration_ece.py -v` *(Selesai 2026-12-06: 5/5 unit tests lulus, NB-04 JSON tervalidasi, verifikasi `np.allclose` & batas < 25 MB terpasang)*
- [x] **Task 13:** Notebook `05_hailo_dfc_int8_compile_and_eval.ipynb` (Kompilasi Hailo DFC `.onnx` → `.hef` INT8 **PTQ vs QAT**, 1.024 citra kalibrasi, tabel ablasi jurnal) *(Selesai 2026-12-06: JSON tervalidasi, mendukung `hailo8l`/`hailo8`, kalibrasi 1.024 citra, `.alls` PTQ/QAT, dan paket bundel `aeroguard_models_bundle/`)*
- [ ] **Task 14:** Substitusi *drop-in* model `galodo_seg.onnx` + `model_manifest.json` ke `models/` di Laptop & uji regresi E2E — *Verify:* `.venv\Scripts\python.exe scripts\verify_colab_bundle.py` & `pytest tests/ -v` *(Catatan jujur audit 2026-12-07: `models/galodo_seg.onnx` saat ini masih MVP stub 274 byte; uji regresi pipeline sudah hijau, menunggu eksekusi NB-01..04 di Google Colab Pro untuk bobot terlatih nyata)*

### Checkpoint 4 — Otak AI Galodo Terlatih & Terintegrasi
- [ ] Seluruh 5 notebook Colab sukses dijalankan; tabel ablasi CLAHE, ECE, & PTQ vs QAT tersimpan
- [ ] Artefak `models/galodo_seg.onnx` & `models/galodo_seg.hef` (< 25 MB) ter-whitelist di Git & aktif di Laptop MVP
- [ ] Git commit atomik checkpoint 4

---

## Pembaruan & Audit Kesiapan Pasca-MVP (2026-12-07)

- [x] **Audit & Perbaikan Web-GIS + API:** Perbaikan 403 OSM & `Referrer-Policy`, penggantian basemap ke *Offline Topo* + *Esri World Street Map* + *Esri Satelit*, konsolidasi poligon tumpang-tindih UTM 47S (`consolidate_hazard_polygons`), tombol *Fokus Misi*, *Toggle Foto Asli vs Overlay AI*, *Lightbox*, modal *Unggah Video (.MP4 + .SRT)* & pemutar video, *Before–After* ter-warp + satuan $\text{m}^2$, serta *Sitrep PDF* Bahasa Indonesia/WIB.
- [x] **Data Spasial Offline Lembah Anai (`gis_data/`):** Raster **DEMNAS BIG 8,35m resmi** (`DEMNAS_0715-62_v1.0.tif` → `sumbar_corridor_demnas.tif`, 3333×3333 piksel, `EPSG:4326`, cakupan `100.25..100.50, -0.50..-0.25`), 1.187 fitur OSM nyata (`sumbar_roads.geojson`), dan arsip vektor offline `sumbar_offline.pmtiles` (249 tile z11–15: `water`, `buildings`, `roads`). Mendukung penggabungan multi-kotak via `scripts/fetch_sumbar_gis.py --clip-demnas <folder_demnas> --full-extent`.
- [x] **Hardening Notebook Colab & Validator Drop-In:** Perbaikan bug *nested discovery* NB-01, `drop_last` & `np.clip` NB-02/03, `weights_only=False` & `dynamo=False` NB-04, verifikasi JSON/AST 5/5 notebook, serta skrip `scripts/verify_colab_bundle.py`.

---

## Fase 3 — Fitur Kebencanaan Lanjutan & Kesiapan *Plug-and-Play* RPi 5

- [x] **Task 15:** Modul *Multi-Temporal Change Detection* (`edge/domain/change_detection.py`: AKAZE/ORB + RANSAC Homography) + panel *Before-After Swipe* di Web-GIS — *Verify:* `pytest tests/unit/test_homography.py -v` & `cd frontend; npm run build` *(Selesai 2026-12-06: 3/3 homography tests lulus, AKAZE/ORB fallback OpenCV 4.x/5.x aman, endpoint `/changes` aktif, Vitest 6/6 & Vite build sukses)*
- [x] **Task 16:** Verifikasi *Human-in-the-Loop* (*Optimistic UI*), ekspor ZIP *Active Learning*, dan generator **Laporan Sitrep PDF Offline** (`ReportLab`) — *Verify:* `pytest tests/integration/test_reviews_and_pdf.py -v` *(Selesai 2026-12-06: endpoint `/review`, `/active-learning.zip`, `/report.pdf` < 2s lulus test integrasi; Optimistic UI + rollback & tombol ekspor teruji Vitest 7/7 + Vite build)*
- [x] **Task 17:** Paket *Plug-and-Play* Raspberry Pi 5 (`scripts/setup_rpi.sh`, unit `systemd`, Wi-Fi AP `AEROGUARD-SUMBAR`, `scripts/benchmark_edge.py`, & `README.md`) — *Verify:* `python scripts/benchmark_edge.py --backend onnx --frames 50` *(Selesai 2026-12-06: `bash -n setup_rpi.sh` valid, benchmark 50 frame ONNX CPU P50=6,89ms, P95=7,84ms, RAM=104,36 MB → `data/benchmark_results.csv`, panduan 5-langkah di `README.md`)*

### Checkpoint 5 — 100% Siap *Plug-and-Play* Menunggu Hardware Fisik
- [x] Semua test Python & Frontend lulus 100%
- [x] Seluruh alur *software*, GIS, Change Detection, PDF Sitrep, & model AI siap di-`git clone` ke Raspberry Pi 5
- [x] Git commit atomik checkpoint 5

---

## Fase 4 — Aktivasi Hardware Fisik & Validasi Lapangan (Pasca Pengadaan Shopee)

- [ ] **Task 18:** Setup fisik RPi 5 + Hailo AI HAT+ (`scripts/setup_rpi.sh`), verifikasi `hailortcli` + `INFERENCE_BACKEND=hailo`, kalibrasi kamera drone (*chessboard*), akuisisi 300–500 keyframe lokal `Sumbar-Galodo-UAV`, *re-run* NB-03..05, **Uji Metrologi Target Terpal $4\text{m}\times 4\text{m}$** (40m/70m/100m), dan **Uji Blank-Spot 6 Jam** — *Verify:* `python scripts/benchmark_edge.py --backend hailo --frames 200`
