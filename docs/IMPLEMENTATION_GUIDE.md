# Panduan Implementasi Step-by-Step (Laptop & Colab Pro) — AEROGUARD-GALODO

Dokumen ini menjadi peta kerja praktis mengenai **apa saja yang bisa Anda kerjakan sekarang di Laptop (RTX 2050) + Google Colab Pro**, urutan pengerjaan yang terstruktur dan paralel, hingga **panduan *handoff* untuk membuka sesi chat AI baru** agar pengerjaan langsung tancap gas tanpa mengulang penjelasan dari awal.

---

## 1. Gambaran Besar Strategi 2-Track (Berjalan Terstruktur & Paralel)

```text
[TRACK 1 — FASE 1: DI LAPTOP WINDOWS (MINGGU 1–3)]
Bangun Software & GIS End-to-End MVP (pakai ONNX pretrained + Video/.SRT simulasi)
  ├─ Slice 1: Fondasi repo, config .env, SQLite WAL & Store-and-Forward Queue
  ├─ Slice 2: Parser .SRT DJI + Generator Video/SRT Uji + OpenCV CLAHE & Blur Filter
  ├─ Slice 3: Engine Direct Georeferencing (DEMNAS Sumbar + OSM Jalan -> GeoJSON)
  ├─ Slice 4: HAL InferenceEngine (ONNX + Mock + Stub Hailo) & Daemon main_edge.py
  ├─ Slice 5: Multi-Temporal Change Detection (AKAZE/ORB + RANSAC Homography)
  └─ Slice 6: FastAPI + React/MapLibre Offline Web-GIS + Verifikasi + PDF Sitrep
        │
        ▼  (Sistem 100% hidup & dapat didemokan di Laptop!)

[TRACK 2 — FASE 2: DI GOOGLE COLAB PRO (PARALEL / MINGGU 3–6)]
Bangun Kerangka Notebook AI Siap "Run All" & Ekspor Model Siap Pakai
  ├─ NB-01: Unduh Dataset Open-Source (FloodNet, RescueNet, UAV-Landslide) + Remap 6 Kelas + Location-Disjoint Split
  ├─ NB-02: Training Baseline Pre-Trained (SegFormer-B0 BN & YOLOv8s-seg) dengan Albumentations
  ├─ NB-03: Eksperimen Fine-Tuning Domain Tropis + Ablasi CLAHE-LAB vs Tanpa CLAHE
  ├─ NB-04: Evaluasi Metrik Ilmiah (mIoU, F1), Kalibrasi Confidence (ECE) & Ekspor ONNX
  └─ NB-05: Kompilasi Hailo DFC (.onnx -> .hef INT8 PTQ vs QAT) + Paket Artefak ke models/
        │
        ▼  (Salin models/galodo_seg.onnx & .hef ke Laptop -> Langsung Drop-In!)

[TRACK 3 — FASE 3: SAAT HARDWARE TIBA (PLUG-AND-PLAY LAPANGAN)]
  ├─ Jalankan scripts/setup_rpi.sh di Raspberry Pi 5 + Hailo AI HAT+
  ├─ Kalibrasi kamera drone nyata (chessboard) & kumpulkan 300–500 keyframe lokal Sumbar
  ├─ Run All NB-03..NB-05 di Colab dengan tambahan data lokal Sumbar -> update .hef
  └─ Uji Metrologi Terpal 4x4m, Uji Blank-Spot Hutan & Penulisan Artikel Jurnal
```

---

## 2. Apa Saja yang Bisa Langsung Dilakukan di Laptop SEKARANG?

### A. Pengumpulan Data Spasial Asli Sumatera Barat (100% Gratis, Bisa Hari Ini!)
Anda tidak perlu menunggu drone untuk mendapatkan peta dan kontur Sumatera Barat yang asli:
1. **DEMNAS BIG Sumatera Barat:**
   - Daftar/login gratis di `https://tanahair.indonesia.go.id/demnas/`.
   - Unduh ubin (*tile*) GeoTIFF area studi (misal koridor **Lembah Anai – Padang Panjang – Tanah Datar – Agam – Padang**).
   - Gabungkan dan potong sesuai *bounding box* area uji dengan `scripts/fetch_sumbar_gis.py` → simpan ke `gis_data/demnas/sumbar_corridor_demnas.tif`.
2. **Jaringan Jalan & Sungai OpenStreetMap (OSM) Sumatera Barat:**
   - Unduh ekstrak Sumatera dari Geofabrik (`https://download.geofabrik.de/asia/indonesia/sumatra.html`) atau ekspor langsung area Sumatera Barat via **QGIS QuickOSM** / Overpass API.
   - Simpan vektor jalan utama & sekunder ke `gis_data/osm/sumbar_roads.geojson` (ukuran ringan < 15 MB).
3. **Peta Dasar Offline (`PMTiles`):**
   - Buat/unduh paket ubin peta dasar Sumatera Barat (*zoom 8–16*) dalam format `.pmtiles` (1 file tunggal, langsung dibaca MapLibre GL JS tanpa server tile terpisah!) dan simpan di `gis_data/tiles/sumbar_offline.pmtiles`.
4. **Data Video Uji & `.SRT` Simulasi Realistis:**
   - Gunakan skrip `ml_colab/scripts/synthetic_srt_gen.py` untuk membuat file `.SRT` berformat persis **DJI Mini 4 Pro** melintasi koordinat nyata di koridor Lembah Anai / Sungai Batang Anai (`lat: -0.478, lon: 100.341, rel_alt: 70m`), dipasangkan dengan video drone contoh open-source (atau klip *sample* dari FloodNet/UAV publik).
   - Hasilnya: Anda bisa menguji **seluruh sistem dari ujung ke ujung di laptop** dengan koordinat dan elevasi DEMNAS Sumatera Barat yang sesungguhnya!

### B. Pengembangan Software End-to-End di Laptop (Mode Simulasi)
- Jalankan `main_edge.py` di terminal 1 (memantau `data/incoming/`).
- Jalankan `uvicorn backend.app.main:app --reload` di terminal 2.
- Jalankan `npm run dev` (atau buka langsung hasil `npm run build` di `http://localhost:8000`) di browser.
- Taruh pasangan file `test_lembah_anai.mp4` + `test_lembah_anai.srt` ke `data/incoming/` (atau unggah lewat tombol simulasi di dashboard) → dalam hitungan detik, poligon GeoJSON + estimasi luas $\text{m}^2$ + deteksi jalan terputus + foto bukti frame langsung muncul di peta offline Sumatera Barat!

### C. Kerangka Notebook Google Colab Pro (Siap *Run All* & Ekspor)
Seluruh eksperimen AI dirancang dalam **5 notebook independen** di `ml_colab/notebooks/` sehingga Anda cukup membuka Google Colab (terintegrasi Antigravity), memilih runtime GPU **L4/A100/T4**, dan menekan **Run All**:

| Urutan Notebook | Input | Proses Utama | Output Siap Pakai |
|---|---|---|---|
| `01_dataset_prep_and_split.ipynb` | FloodNet, RescueNet, UAV-Landslide (Kaggle/GitHub API) | Pemetaan seragam ke **6 kelas Galodo**, validasi masker, & **Location-Disjoint Split (70/15/15)** | Folder dataset terstandar di Google Drive (`galodo_dataset_v1/`) |
| `02_train_baseline_floodnet_rescuenet.ipynb` | `galodo_dataset_v1/` + `train_config.yaml` | Pre-training `YOLOv8s-seg` & `SegFormer-B0 (BN)` dengan augmentasi `Albumentations` tersinkronisasi | Bobot baseline (`baseline_best.pt`) + kurva training/mIoU |
| `03_finetune_clahe_sumbar_galodo.ipynb` | `baseline_best.pt` + data lokal (jika sudah ada) | **Ablasi CLAHE-LAB vs Tanpa CLAHE** & *fine-tuning* adaptasi domain tropis | Bobot final (`galodo_best.pt`) + tabel perbandingan CLAHE |
| `04_ablation_ece_and_onnx_export.ipynb` | `galodo_best.pt` + split validasi/uji | Hitung mIoU/F1 per kelas, optimasi **Temperature Scaling (ECE)**, ekspor & verifikasi `galodo_seg.onnx` | **`models/galodo_seg.onnx`** + **`models/model_manifest.json`** |
| `05_hailo_dfc_int8_compile_and_eval.ipynb` | `galodo_seg.onnx` + 1.024 citra kalibrasi | Kompilasi Hailo DFC (**INT8 PTQ vs QAT**) + evaluasi degradasi akurasi FP32 vs INT8 + ekspor `.hef` | **`models/galodo_seg.hef`** + tabel ablasi siap masuk jurnal |

> **Cara Pakai Hasil Ekspor:** Setelah `NB-04` dan `NB-05` selesai, unduh 3 file ringan (< 25 MB total) — `galodo_seg.onnx`, `galodo_seg.hef`, dan `model_manifest.json` — lalu salin ke folder `models/` di repositori laptop Anda. Restart `main_edge.py` → sistem langsung menggunakan model terlatih khusus Galodo tanpa mengubah satu baris kode pun!

---

## 3. Panduan *Handoff* Membuka Sesi Chat AI Baru

Agar sesi chat AI baru nanti langsung bekerja tajam, hemat token, dan tidak mengulang diskusi dari nol, gunakan **template prompt siap salin** berikut saat membuka percakapan baru di workspace `e:\LPPM\ProjectDosen\drone-ai`:

### Template Prompt untuk Memulai Fase 1 (Software & GIS MVP di Laptop)
```text
Saya melanjutkan proyek penelitian AEROGUARD-GALODO di workspace ini.
Tolong baca terlebih dahulu file berikut sebagai konteks utama sebelum menulis kode apa pun:
1. docs/ARCHITECTURE.md
2. docs/DESIGN.md
3. docs/TOOLS_AND_SETUP.md
4. tasks/plan.md
5. tasks/todo.md

Setelah membacanya, mulai eksekusi secara bertahap dan terverifikasi dari Task pertama yang belum dicentang di tasks/todo.md (Fase 1: MVP Software & GIS End-to-End di Laptop). Jalankan test/verifikasi di akhir setiap task dan perbarui centang di tasks/todo.md.
```

### Template Prompt untuk Memulai Fase 2 (Notebook Google Colab Pro — Paralel/Lanjutan)
```text
Saya masuk ke Fase 2 proyek AEROGUARD-GALODO (Pipeline Dataset, Training AI, Studi Ablasi & Ekspor ONNX/Hailo .hef untuk Google Colab Pro).
Tolong baca docs/DESIGN.md (Bab 2), docs/IMPLEMENTATION_GUIDE.md (Bagian 2.C), dan tasks/plan.md (Fase 2: Tasks 9–14).
Buatkan seluruh konfigurasi YAML, skrip helper ml_colab/scripts/, dan 5 notebook Jupyter di ml_colab/notebooks/ yang bersih, terstruktur, dan siap langsung saya klik "Run All" di Google Colab Pro.
```

### Aturan Disiplin Antar-Sesi
- Setiap selesai 1–2 task, minta agen menjalankan seluruh test (`pytest` / `npm test`) dan memperbarui status `[x]` di `tasks/todo.md`.
- Lakukan `git commit` atomik di setiap *Checkpoint* agar riwayat kerja aman dan mudah di-*rollback*.
- Gunakan slash command `/compact` jika satu sesi mulai panjang, atau buka sesi chat baru dan tempel ulang template prompt di atas — karena seluruh progres sudah tercatat rapi di `tasks/todo.md`.
