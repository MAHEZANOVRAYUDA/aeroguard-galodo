# AEROGUARD-GALODO — Offline-First Edge-AI & Web-GIS Pemetaan Cepat Bencana Sumatera Barat

Sistem pemetaan cepat banjir bandang (*Galodo*) dan tanah longsor berbasis UAV, **100% *offline-first***, hemat daya, dan siap *plug-and-play* pada **Raspberry Pi 5 + Hailo AI HAT+** maupun pengembangan/simulasi penuh di **Laptop Windows (ONNX Runtime)**.

---

## Arsitektur 4 Lapisan
1. **Lapisan 1 — Classical CV (`edge/adapters/cv_preprocess.py`, `edge/domain/change_detection.py`):** *Cached pinhole undistortion*, normalisasi **CLAHE-LAB** (`clipLimit=2.0, tileGridSize=(8,8)`), *Smart Keyframe Filter* (Laplacian variance), dan *Multi-Temporal Change Detection* (AKAZE/ORB + RANSAC Homography).
2. **Lapisan 2 — Edge-AI HAL (`edge/ports/inference_port.py`, `edge/adapters/inference_*.py`):** Abstraksi mesin segmentasi 6 kelas Galodo (`onnx`, `hailo`, `mock`) dengan *Temperature Scaling* terkalibrasi dari `models/model_manifest.json`.
3. **Lapisan 3 — Direct Georeferencing & GIS (`edge/domain/georef.py`, `edge/adapters/demnas_raster.py`, `edge/adapters/osm_roads.py`):** Parser `.SRT` DJI, proyeksi Nadir menggunakan raster **DEMNAS BIG** & **UTM 47S (`EPSG:32747`)**, overlay ruas jalan **OSM Sumatera Barat**, serta antrean *Store-and-Forward* SQLite WAL (`< 50 KB/payload`).
4. **Lapisan 4 — Offline Web-GIS Dashboard (`backend/app/`, `frontend/`):** FastAPI (Pydantic v2 + RFC 7807) yang sekaligus menyajikan *static bundle* React/TypeScript/MapLibre GL JS (`frontend/dist/`), *Before–After Swipe*, verifikasi *Human-in-the-Loop* (*Optimistic UI + rollback*), ekspor ZIP *Active Learning*, dan **Laporan Sitrep PDF Offline** (`ReportLab`).

---

## Menjalankan di Laptop Windows (Mode Simulasi & Demo Offline)
```powershell
# 1. Jalankan pengujian penuh Python & Frontend
.venv\Scripts\pytest.exe tests/ -v
cd frontend; npx vitest run; npm run build; cd ..

# 2. Jalankan server lokal Offline Web-GIS (menyajikan API + frontend/dist/)
.venv\Scripts\uvicorn.exe backend.app.main:app --host 127.0.0.1 --port 8000

# 3. Buka browser ke http://127.0.0.1:8000 lalu klik "Simulasi Lembah Anai"
```

### Benchmark SWaP-C (Laptop ONNX vs RPi 5 Hailo)
```powershell
.venv\Scripts\python.exe scripts\benchmark_edge.py --backend onnx --frames 50
```

---

## Pelatihan Model AI di Google Colab Pro (5 Notebook Siap *Run All*)
Buka secara berurutan di Google Colab Pro (`ml_colab/notebooks/`):
1. `01_dataset_prep_and_split.ipynb` — Remapping 6 kelas Galodo & **Location-Disjoint Split (70/15/15)**.
2. `02_train_baseline_floodnet_rescuenet.ipynb` — Pre-training `SegFormer-B0 (BN)` & `YOLOv8s-seg` + `Albumentations`.
3. `03_finetune_clahe_sumbar_galodo.ipynb` — Fine-tuning domain tropis + **Ablasi CLAHE-LAB vs Tanpa CLAHE**.
4. `04_ablation_ece_and_onnx_export.ipynb` — mIoU/F1, **Temperature Scaling (ECE)**, ekspor & verifikasi `galodo_seg.onnx` + `model_manifest.json`.
5. `05_hailo_dfc_int8_compile_and_eval.ipynb` — Kompilasi Hailo DFC INT8 **PTQ vs QAT** → `galodo_seg.hef`.

Salin hasil unduhan (`galodo_seg.onnx`, `galodo_seg.hef`, `model_manifest.json`) ke folder `models/` tanpa mengubah satu baris kode pun.

---

## Panduan *Plug-and-Play* 5 Langkah di Raspberry Pi 5 + Hailo AI HAT+
1. **Pasang Hardware & Aktifkan PCIe Gen 3:** Pasang Hailo AI HAT+ pada Raspberry Pi 5 (64-bit RPi OS Bookworm) dan pastikan `dtparam=pciex1_gen=3` aktif di `/boot/firmware/config.txt`.
2. **Clone Repositori & Salin Model:**
   ```bash
   git clone <URL_REPO_ANDA> ~/drone-ai && cd ~/drone-ai
   # Pastikan models/galodo_seg.hef dan models/model_manifest.json sudah berada di folder models/
   ```
3. **Jalankan Skrip Setup 1-Perintah (Idempoten):**
   ```bash
   sudo bash scripts/setup_rpi.sh
   ```
   Skrip ini otomatis memasang `.venv`, menyetel `.env` (`INFERENCE_BACKEND=hailo`), mengaktifkan Wi-Fi Access Point offline **`AEROGUARD-SUMBAR`** (`192.168.50.1`), memasang aturan *udev* USB 3.0 MicroSD auto-ingest, serta menjalankan layanan `systemd` `aeroguard-edge` & `aeroguard-api`.
4. **Verifikasi Hardware & Benchmark:**
   ```bash
   hailortcli fw-control identify
   .venv/bin/python scripts/benchmark_edge.py --backend hailo --frames 200
   ```
5. **Operasi Lapangan *Blank-Spot*:** Sambungkan HP/Tablet petugas ke Wi-Fi **`AEROGUARD-SUMBAR`**, buka **`http://192.168.50.1:8000`**, lalu colokkan MicroSD drone ke Card Reader USB 3.0 — peta poligon bahaya & Sitrep PDF langsung tersedia 100% offline.
