# Arsitektur Sistem — AEROGUARD-GALODO

Dokumen ini merupakan referensi arsitektur tunggal (*Single Source of Truth*) untuk pengembangan perangkat lunak, pipeline AI/ML, pemrosesan GIS, dan kesiapan *plug-and-play* ke perangkat Edge **Raspberry Pi 5 + Hailo AI HAT+** pada proyek **AEROGUARD-GALODO**.

---

## 1. Prinsip Arsitektur Utama

1. **Hardware-Agnostic via Hexagonal / Clean Architecture:** Logika inti (OpenCV, georeferencing `.SRT`/DEMNAS, proyeksi GeoJSON, antrean SQLite, dan Web-GIS) tidak pernah bergantung langsung pada pustaka hardware spesifik. Mesin inferensi dibungkus di balik *Port/Interface* (`BaseInferenceEngine`) sehingga kode yang dikembangkan dan diuji di **Laptop Windows (RTX 2050 + ONNX Runtime)** dapat langsung berjalan di **Raspberry Pi 5 + Hailo NPU (`PyHailoRT`)** hanya dengan mengubah 1 baris konfigurasi `.env`.
2. **Desentralisasi Edge Daemon vs Web Server:** Proses inferensi AI & pemrosesan video (`main_edge.py`) berjalan terpisah sebagai daemon *headless* dengan jejak **RAM < 200 MB**, tidak digabung dengan server web atau antarmuka grafis, dan memiliki mekanisme *graceful degradation* jika NPU gagal diinisialisasi.
3. **Offline-First & Zero-Data-Loss:** Seluruh peta dasar (MBTiles/PMTiles Sumatera Barat), data elevasi (DEMNAS BIG), jaringan jalan (OSM), dan antrean sinkronisasi (**SQLite Store-and-Forward**) disimpan lokal. Sistem tetap 100% fungsional di hutan/lembah tanpa internet maupun listrik PLN.
4. **100% Free, Open-Source & Self-Hostable:** Tidak ada ketergantungan layanan berbayar, SaaS pihak ketiga, atau cloud API tertutup pada jalur operasional.

---

## 2. Topologi Komputasi 3-Lingkungan

```text
┌──────────────────────────────────────────────────────────────────────────────┐
│  1. GOOGLE COLAB (Google AI Pro Plan — GPU L4 / A100 / T4)                  │
│  • Unduh & pra-olah dataset open-source (FloodNet, RescueNet, UAV-Landslide) │
│  • Pelatihan & fine-tuning PyTorch (SegFormer-B0 BN, YOLOv8s-seg)            │
│  • Studi Ablasi (CLAHE vs non-CLAHE, PTQ vs QAT INT8, Kalibrasi ECE)         │
│  • Ekspor model siap pakai: models/galodo_seg.onnx & models/galodo_seg.hef   │
└────────────────────────────────────┬─────────────────────────────────────────┘
                                     │ Artefak Model (< 25 MB via Git / Drive)
                                     ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│  2. LAPTOP PENGEMBANGAN (Windows 11 — Core i5 Gen 11, RTX 2050) — SEKARANG   │
│  • Pengembangan & uji end-to-end seluruh software (Python + React/MapLibre)  │
│  • Simulasi input: Folder watch lokal (video uji + file .SRT DJI simulasi)   │
│  • Backend Inferensi: ONNX Runtime (CUDA / CPU) melalui HAL yang identik     │
│  • Build statis frontend (dist/) & pengujian otomatis (Pytest + Vitest)      │
└────────────────────────────────────┬─────────────────────────────────────────┘
                                     │ git clone + ubah .env (Plug-and-Play)
                                     ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│  3. PORTABLE EDGE-AI FIELD BOX (RPi 5 8GB + Hailo AI HAT+ + IP65) — LAPANGAN │
│  • Input Primer: Auto-Ingest USB 3.0 MicroSD Card Reader (Zero-Drop)         │
│  • Backend Inferensi: PyHailoRT (.hef INT8) via PCIe Gen 3                   │
│  • Jaringan: Wi-Fi Access Point mandiri (SSID: AEROGUARD-SUMBAR)             │
│  • Klien: HP Android / Tablet / Laptop petugas -> Offline Web-GIS Dashboard  │
│  • Sinkronisasi Tertunda: SQLite Store-and-Forward (< 50 KB/insiden)         │
└──────────────────────────────────────────────────────────────────────────────┘
```

---

## 3. Struktur Direktori Monorepo

Struktur ini dirancang agar memisahkan dengan tegas kode domain, adaptor hardware, API, frontend, eksperimen Colab, dan data spasial:

```text
drone-ai/
├── .env.example                     # Template konfigurasi (INFERENCE_BACKEND=onnx|hailo|cpu)
├── .gitignore                       # Standar Edge AI: whitelist !models/*.hef & !models/*.onnx
├── README.md                        # Ringkasan proyek & cara cepat menjalankan
├── docs/                            # Dokumentasi rekayasa & riset (folder ini)
│   ├── ARCHITECTURE.md
│   ├── DESIGN.md
│   ├── TOOLS_AND_SETUP.md
│   └── IMPLEMENTATION_GUIDE.md
├── tasks/                           # Rencana kerja vertikal & pelacakan lintas sesi
│   ├── plan.md
│   └── todo.md
├── models/                          # Model biner siap pakai (< 25 MB di-whitelist di Git)
│   ├── .gitkeep
│   ├── galodo_seg.onnx              # Model runtime Laptop Lab (ONNX Runtime)
│   ├── galodo_seg.hef               # Model terkompilasi Hailo-8/8L (Raspberry Pi 5)
│   └── model_manifest.json          # Metadata versi model, kelas, threshold, kalibrasi T
├── gis_data/                        # Data spasial lokal Sumatera Barat (di-ignore jika besar)
│   ├── demnas/                      # Potongan raster DEMNAS Sumbar (.tif)
│   ├── osm/                         # Vektor jalan & sungai Sumbar (.gpkg / .geojson)
│   └── tiles/                       # Peta dasar offline Sumbar (.pmtiles / .mbtiles)
├── edge/                            # Layanan 1: Standalone Edge Inference Daemon (< 200 MB RAM)
│   ├── main_edge.py                 # Entrypoint daemon headless (systemd / CLI lokal)
│   ├── config.py                    # Validasi environment via Pydantic Settings (fail-fast)
│   ├── domain/                      # Pure Domain Entities & Use Cases (tanpa dependensi HW/Web)
│   │   ├── entities.py              # Mission, Keyframe, SegmentationResult, HazardPolygon
│   │   ├── georef.py                # Perhitungan GSD, proyeksi Nadir, luas m², GeoJSON builder
│   │   └── change_detection.py      # Homography alignment (ORB/AKAZE + RANSAC) & diff mask
│   ├── ports/                       # Kontrak/Interface abstrak (Hexagonal Ports)
│   │   ├── inference_port.py        # Abstract BaseInferenceEngine
│   │   ├── storage_port.py          # Abstract MissionRepository & SyncQueuePort
│   │   └── spatial_port.py          # Abstract DemElevationPort & RoadNetworkPort
│   ├── adapters/                    # Implementasi konkret (bisa ditukar tanpa ubah domain)
│   │   ├── inference_onnx.py        # Adaptor Laptop Lab (onnxruntime CPU/CUDA)
│   │   ├── inference_hailo.py       # Adaptor Raspberry Pi 5 (PyHailoRT .hef zero-copy)
│   │   ├── inference_mock.py        # Adaptor deterministik untuk unit testing cepat
│   │   ├── cv_preprocess.py         # Pinhole undistort, CLAHE-LAB, Laplacian blur filter
│   │   ├── srt_parser.py            # Parser metadata .SRT DJI & Flight Log .TXT
│   │   ├── demnas_raster.py         # Pembaca elevasi DEMNAS via rasterio
│   │   ├── osm_roads.py             # Spatial intersection jalan terputus via Shapely
│   │   ├── sqlite_repo.py           # Penyimpanan misi, deteksi, & SQLite Store-and-Forward
│   │   └── ingest_watcher.py        # Watcher folder lokal (laptop) / USB microSD (RPi 5)
│   └── requirements-edge.txt        # Dependensi minimal daemon Edge
├── backend/                         # Layanan 2: Local Offline Web-GIS API (FastAPI)
│   ├── app/
│   │   ├── main.py                  # FastAPI app + menyajikan static frontend/dist/
│   │   ├── schemas.py               # Kontrak Pydantic v2 + RFC 7807 Problem Details
│   │   ├── routers/
│   │   │   ├── missions.py          # Daftar misi, detail, GeoJSON poligon, change map
│   │   │   ├── reviews.py           # Verifikasi Human-in-the-Loop & export Active Learning
│   │   │   ├── reports.py           # Generator laporan PDF Sitrep offline
│   │   │   └── system.py            # Status kesehatan Pi/Hailo/SSD/antrean SQLite
│   │   └── services/
│   │       ├── pdf_report.py        # Render laporan PDF kebencanaan terstruktur
│   │       └── sync_worker.py       # Pengirim paket antrean SQLite saat sinyal tersedia
│   └── requirements-api.txt
├── frontend/                        # Layanan 3: Offline Web-GIS Dashboard (React + Vite)
│   ├── package.json
│   ├── vite.config.ts
│   ├── src/                         # Feature-Sliced Design (FSD) ringan
│   │   ├── app/                     # Router, providers, design tokens (OKLCH/Tailwind)
│   │   ├── pages/                   # MissionMapPage, BeforeAfterPage, SystemHealthPage
│   │   ├── features/                # MapLayerControl, ReviewPanel, MissionUploadSim, ReportExport
│   │   ├── entities/                # Tipe TypeScript Mission, GeoJSON, ReviewStatus
│   │   └── shared/                  # API client, UI primitives (Radix), 6 UI States components
│   └── dist/                        # Hasil build statis (disajikan langsung oleh FastAPI di Pi)
├── ml_colab/                        # Pipeline Pelatihan & Eksperimen Google Colab Pro
│   ├── configs/
│   │   ├── classes_galodo.yaml      # Definisi 6 kelas Galodo Sumbar + color map
│   │   └── train_config.yaml        # Hyperparameter, augmentasi, split lokasi
│   ├── notebooks/                   # 5 Notebook modular siap "Run All" di Google Colab Pro
│   │   ├── 01_dataset_prep_and_split.ipynb
│   │   ├── 02_train_baseline_floodnet_rescuenet.ipynb
│   │   ├── 03_finetune_clahe_sumbar_galodo.ipynb
│   │   ├── 04_ablation_ece_and_onnx_export.ipynb
│   │   └── 05_hailo_dfc_int8_compile_and_eval.ipynb
│   └── scripts/                     # Modul helper Python reusable untuk Colab & laptop
│       ├── dataset_mapper.py
│       ├── calibration_ece.py
│       └── synthetic_srt_gen.py     # Generator video/SRT uji untuk simulasi di laptop
├── scripts/                         # Utilitas setup & operasional
│   ├── setup_laptop.ps1             # Otomasi setup venv & dependensi Windows
│   ├── setup_rpi.sh                 # Otomasi setup RPi 5 + Hailo + Wi-Fi AP + systemd
│   └── fetch_sumbar_gis.py          # Panduan & utilitas potongan DEMNAS + OSM Sumbar
└── tests/                           # Testing Trophy (Pytest Unit & Integration)
    ├── unit/
    │   ├── test_srt_parser.py
    │   ├── test_georef.py
    │   ├── test_clahe_blur.py
    │   ├── test_homography.py
    │   └── test_sqlite_queue.py
    └── integration/
        ├── test_pipeline_e2e.py
        └── test_api_contracts.py
```

---

## 4. Pola Hardware Abstraction Layer (HAL) untuk *Plug-and-Play*

Kontrak inti pada `edge/ports/inference_port.py` mengisolasi perbedaan antara Laptop dan Raspberry Pi 5:

```python
from abc import ABC, abstractmethod
from dataclasses import dataclass
import numpy as np

@dataclass(frozen=True)
class SegmentationOutput:
    class_mask: np.ndarray        # (H, W) uint8 berisi ID kelas 0..5
    confidence_map: np.ndarray    # (H, W) float32 terkalibrasi (Temperature Scaling)
    inference_ms: float           # Latensi murni inferensi (ms)
    backend_name: str             # "onnx-cuda" | "onnx-cpu" | "hailo-8" | "hailo-8l"

class BaseInferenceEngine(ABC):
    @abstractmethod
    def load(self) -> None:
        """Muat model ke memori/NPU dan lakukan 1x warmup."""

    @abstractmethod
    def predict(self, rgb_frame: np.ndarray) -> SegmentationOutput:
        """Jalankan inferensi pada frame RGB ter-undistort dan ter-CLAHE."""

    @abstractmethod
    def health(self) -> dict:
        """Kembalikan status backend, suhu (jika NPU), dan memori."""
```

**Mekanisme Switch Tanpa Ubah Kode (`edge/adapters/factory.py`):**
- `INFERENCE_BACKEND=onnx` → Memuat `OnnxInferenceEngine` (otomatis memilih `CUDAExecutionProvider` pada RTX 2050 jika tersedia, lalu *fallback* bersih ke `CPUExecutionProvider`).
- `INFERENCE_BACKEND=hailo` → Memuat `HailoInferenceEngine` (`PyHailoRT` membaca `models/galodo_seg.hef`). Jika inisialisasi NPU gagal di lapangan, otomatis *graceful degradation* ke `OnnxInferenceEngine` (CPU) dengan status `DEGRADED` agar misi tidak gagal total.
- `INFERENCE_BACKEND=mock` → Memuat `MockInferenceEngine` untuk pengujian CI/CD dan *unit test* tanpa file model besar.

---

## 5. Skema Database SQLite (*Single Source of Truth* & *Store-and-Forward*)

Database tunggal `data/aeroguard.db` menggunakan mode **WAL (`PRAGMA journal_mode=WAL`)** agar aman dibaca serentak oleh FastAPI saat `main_edge.py` sedang menulis hasil inferensi, serta tahan korupsi saat daya terputus.

| Tabel | Kolom Utama | Fungsi |
|---|---|---|
| `missions` | `mission_id (PK)`, `name`, `location_name`, `flight_mode (nadir/oblique)`, `recorded_at`, `ingested_at`, `status`, `total_flood_m2`, `total_landslide_m2`, `blocked_roads_count`, `baseline_mission_id (FK nullable)` | Menyimpan ringkasan tiap penerbangan survei dan referensi misi sebelumnya untuk *Change Detection* |
| `media_files` | `file_id (PK)`, `mission_id (FK)`, `video_path`, `srt_path`, `sha256`, `duration_sec`, `resolution`, `processed_frames` | Integritas arsip video asli (idempotensi: mencegah file microSD yang sama diproses dua kali) |
| `keyframes` | `frame_id (PK)`, `mission_id (FK)`, `timestamp_sec`, `lat`, `lon`, `alt_msl`, `alt_agl`, `heading_deg`, `blur_score`, `raw_img_path`, `overlay_img_path`, `inference_ms` | Kaitan 1-ke-1 antara frame visual tajam dan telemetri GPS `.SRT` |
| `spatial_polygons` | `poly_id (PK)`, `mission_id (FK)`, `frame_id (FK)`, `hazard_class`, `confidence_cal`, `area_m2`, `centroid_lat`, `centroid_lon`, `geojson_text`, `intersects_road (bool)`, `road_name`, `review_status (pending/confirmed/rejected)` | Hasil proyeksi poligon geospasial siap tampil di MapLibre GL JS |
| `operator_reviews` | `review_id (PK)`, `poly_id (FK)`, `verdict`, `corrected_class`, `operator_note`, `is_hard_negative (bool)`, `reviewed_at` | Log verifikasi *Human-in-the-Loop* dan sumber antrean *Active Learning* |
| `sync_queue` | `id (PK)`, `topic`, `payload_json`, `payload_size_bytes`, `status (pending/sent/failed)`, `retry_count`, `created_at`, `sent_at` | **Antrean Store-and-Forward Offline** (< 50 KB per payload) untuk sinkronisasi ke BPBD/server kampus saat sinyal tersedia |
| `system_telemetry` | `id (PK)`, `recorded_at`, `cpu_temp_c`, `npu_temp_c`, `ram_used_mb`, `ssd_free_gb`, `battery_pct`, `network_state (offline/lan/online)` | Pencatatan kesehatan lapangan & bukti *stress test* eksperimen |

---

## 6. Alur Data *End-to-End* (Pipeline Deterministik)

1. **Ingest & Idempotensi:** `ingest_watcher.py` mendeteksi pasangan file `*.MP4` + `*.SRT` pada `WATCH_DIR`, menghitung hash SHA-256 (mencegah duplikasi), dan membuat entri misi berstatus `PROCESSING`.
2. **Ekstraksi & Pra-Pemrosesan CV:** `srt_parser.py` memetakan koordinat GPS tiap detik → `cv_preprocess.py` mengekstrak *keyframe* berdasarkan jarak perpindahan (misal tiap 10 meter) → membuang frame buram (*Laplacian Variance*) → *undistort* lensa → normalisasi **CLAHE-LAB**.
3. **Inferensi Segmentasi (HAL):** Frame diteruskan ke `BaseInferenceEngine.predict()` → menghasilkan `class_mask` (0..5) dan `confidence_map` terkalibrasi.
4. **Proyeksi Geospasial & Change Detection:** `georef.py` membaca elevasi tanah dari **DEMNAS** (`H_AGL = alt_msl - dem_elev`) → menghitung GSD ($\text{m/px}$) → mengubah kontur masker menjadi poligon WGS84 (**GeoJSON**) + luas ($\text{m}^2$) → `osm_roads.py` mengecek perpotongan dengan jalan **OSM Sumbar**. Jika `baseline_mission_id` tersedia, `change_detection.py` menjalankan *Homography Alignment* untuk menghasilkan poligon perubahan (*delta mask*).
5. **Persistensi & Antrean Offline:** Hasil disimpan ke SQLite (`WAL mode`) dan paket ringkasan insiden (< 50 KB) dimasukkan ke `sync_queue` dengan status `pending`.
6. **Penyajian & Verifikasi Operator:** FastAPI menyajikan GeoJSON + *overlay image* ke React/MapLibre Dashboard. Petugas memverifikasi temuan di layar HP/Tablet dan dapat mengunduh **Laporan Sitrep PDF** secara *offline*.

---

## 7. Standar Keamanan, Konfigurasi & Manajemen Git

- **Validasi Lingkungan (*Fail-Fast*):** Seluruh parameter konfigurasi dibaca melalui `pydantic-settings` pada saat startup; aplikasi langsung gagal secara informatif jika path model, direktori DEMNAS, atau parameter kritis hilang.
- **Keamanan Jaringan Lokal:** Pada mode posko lapangan, FastAPI hanya mengikat antarmuka lokal/Wi-Fi AP (`192.168.50.1:8000`), menerapkan *strict CORS* origin lokal, validasi input Pydantic tanpa `any`, parameterized SQL queries (nol SQLi), serta *security headers* dasar.
- **Aturan `.gitignore` Khusus Edge AI:**
  - **Whitelist eksplisit:** `!models/*.hef`, `!models/*.onnx`, `!models/model_manifest.json` (selama ukuran model terkompilasi < 25 MB agar RPi 5 langsung bisa inferensi pasca `git clone`).
  - **Ignore ketat:** `*.pt`, `*.pth`, `*.ckpt`, `*.db`, `*.db-wal`, `*.MP4`, `*.MOV`, `.env`, `gis_data/raw/`, `ml_colab/datasets/`, `node_modules/`.
