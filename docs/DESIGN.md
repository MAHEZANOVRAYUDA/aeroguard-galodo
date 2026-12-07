# Spesifikasi Desain Teknis — AEROGUARD-GALODO

Dokumen ini merinci spesifikasi matematis, model AI/ML, komputasi geospasial, kontrak API, serta desain antarmuka *Offline Web-GIS Dashboard* yang harus dipenuhi selama implementasi.

---

## 1. Desain Lapisan 1 — Classical Computer Vision (OpenCV)

### 1.1 Kalibrasi Kamera Pinhole & *Undistortion*
- Parameter intrinsik disimpan pada `models/camera_intrinsics.json`:
  ```json
  {
    "camera_model": "DJI_Mini_4_Pro_4K_Wide",
    "image_width": 1920,
    "image_height": 1080,
    "camera_matrix": [[1420.0, 0.0, 960.0], [0.0, 1420.0, 540.0], [0.0, 0.0, 1.0]],
    "dist_coeffs": [-0.021, 0.008, 0.0, 0.0, 0.0],
    "sensor_hfov_deg": 82.1,
    "is_calibrated": false
  }
  ```
- Pada fase pengembangan di laptop (sebelum drone fisik tiba), digunakan nilai intrinsik nominal pabrikan (`is_calibrated: false`). Begitu drone tiba, skrip `edge/adapters/calibrate_camera.py` memproses 20 foto *chessboard* untuk memperbarui file JSON ini (`is_calibrated: true`).
- Peta *remap* (`cv2.initUndistortRectifyMap`) di-cache **1 kali saat startup** agar `cv2.remap` berjalan dengan overhead minimal.

### 1.2 Normalisasi Pencahayaan Tropis (CLAHE-LAB)
- Tujuan: menstabilkan kontras air berlumpur, tanah longsor basah, dan bayangan kanopi hutan Sumatera Barat tanpa menggeser spektrum warna.
- Algoritma:
  1. Konversi `BGR → LAB` (`cv2.cvtColor`).
  2. Terapkan `cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))` **hanya pada kanal `L`**.
  3. Gabungkan kembali `(L_clahe, A, B)` → konversi ke `RGB`.
- Dapat diaktifkan/nonaktifkan via flag konfigurasi (`ENABLE_CLAHE=true|false`) untuk kebutuhan eksperimen *Ablation Study*.

### 1.3 *Smart Keyframe Filter*
- Pengambilan sampel berbasis jarak GPS (default `MIN_GPS_STEP_METERS=8.0` atau interval waktu fallback `1.5 detik` jika drone melayang statis).
- Ketajaman diukur dengan $\sigma_{\text{blur}} = \text{Var}(\nabla^2 I_{\text{gray}})$. Frame dengan $\sigma_{\text{blur}} < 80.0$ dibuang secara otomatis; jika seluruh frame dalam satu segmen 3 detik berada di bawah ambang, pilih 1 frame dengan skor ketajaman tertinggi.

### 1.4 *Multi-Temporal Change Detection* (Mitigasi Pra-Bencana)
- Untuk misi yang memiliki `baseline_mission_id`:
  1. Cocokkan *keyframe* misi baru terhadap *keyframe* baseline terdekat secara geografis (radius GPS $\le 20\text{ m}$).
  2. Ekstrak fitur lokal menggunakan **AKAZE** (fallback **ORB** jika fitur < 50) + *Ratio Test* Lowe ($0.75$).
  3. Hitung matriks Homografi $H_{3\times 3}$ menggunakan **RANSAC** (`ransacReprojThreshold=5.0`). Minimal 15 *inliers* diperlukan agar penyelarasan dianggap valid; jika gagal, tandai `alignment_status="UNALIGNED"` (jangan mengarang hasil perubahan!).
  4. Lakukan *warp* masker segmentasi baseline ke bidang koordinat frame terbaru → hitung *delta mask*:
     - `NEW_LANDSLIDE`: kelas bukan longsor di $t_0$ berubah menjadi kelas `3` (Longsor) di $t_1$.
     - `FLOOD_EXPANSION`: kelas bukan air di $t_0$ berubah menjadi kelas `2` (Genangan/Galodo) di $t_1$.
     - `CHANNEL_BLOCKAGE`: kelas air normal di $t_0$ berubah menjadi kelas `4` (Debris/Kayu/Batu) di $t_1$.

---

## 2. Desain Lapisan 2 — AI/ML, Taksonomi Galodo & Optimasi Hailo

### 2.1 Taksonomi 6 Kelas Galodo Sumatera Barat

| Class ID | Nama Kelas | Kode Warna (HEX) | Prioritas Kebencanaan | Sumber Pemetaan Dataset Open-Source |
|---|---|---|---|---|
| `0` | `background` (Vegetasi / Lahan Aman) | `#64748B` (Transparan di peta) | Non-Bahaya | FloodNet: Grass/Tree/Background; RescueNet: Tree/Background |
| `1` | `normal_water` (Sungai / Kolam Normal) | `#0284C7` (Biru Langit) | Referensi Alur | FloodNet: Water (non-flooded); RescueNet: Water |
| `2` | `flood_galodo` (Genangan / Arus Lumpur Galodo) | `#EA580C` (Oranye Lumpur) | **Kritis (Tinggi)** | FloodNet: Flooded-Road/Water-Flood + Lokal Sumbar (air cokelat keruh) |
| `3` | `landslide_scar` (Longsor / Lereng Terbuka) | `#DC2626` (Merah Bata) | **Kritis (Tinggi)** | GVLM / UAV-Landslide + Lokal Sumbar (tebing terbuka/retakan) |
| `4` | `debris_blocked_road` (Material Kayu/Batu & Jalan Terblokir) | `#9333EA` (Ungu Waspada) | **Tinggi (Akses Putus)** | RescueNet: Road-Blocked / Debris + Lokal Sumbar |
| `5` | `affected_structure` (Bangunan / Infrastruktur Terdampak) | `#EAB308` (Kuning Bahaya) | **Kritis (Evakuasi)** | FloodNet: Building-Flooded; RescueNet: Building-Major/Total-Damage |

### 2.2 Pilihan Arsitektur Model (Terverifikasi Hailo Model Zoo)
1. **Model Produksi & Eksperimen 1 (Semantic Segmentation):** **`SegFormer-B0 (BatchNorm variant)`** atau **`DeepLabV3-MobileNetV2`** — resolusi input $512 \times 512$ (kompatibel penuh dengan Hailo Dataflow Compiler v3.x untuk Hailo-8/8L).
2. **Model Produksi & Eksperimen 2 (Instance/Fast Segmentation):** **`YOLOv8s-seg`** — resolusi input $640 \times 640$ (sangat matang untuk integrasi cepat di `PyHailoRT` maupun `ONNX Runtime`).
3. **Strategi *Drop-In* di Fase 1 (Laptop MVP):** Sebelum training khusus Galodo selesai di Colab, Fase 1 menggunakan `yolov8n-seg.onnx` pretrained (atau model ringan terlatih cepat 5 epoch) melalui `OnnxInferenceEngine` untuk memverifikasi seluruh pipa *end-to-end* dari video → GeoJSON → Web-GIS.

### 2.3 Desain Eksperimen Kuantisasi INT8 & Kalibrasi Confidence (ECE)
- **Kalibrasi PTQ (Post-Training Quantization):** 1.024 sampel citra representatif dari split validasi (mencakup variasi cerah, mendung, bayangan hutan, dan air berlumpur).
- **Fine-Tuning QAT (Quantization-Aware Training):** 15–20 epoch dengan *learning rate* kecil ($10^{-4}$, cosine annealing) untuk memulihkan degradasi mIoU pada kelas berbatas kabur (`flood_galodo` dan `landslide_scar`).
- **Kalibrasi Ketidakpastian (*Temperature Scaling*):** Optimasi skalar suhu $T > 0$ pada *logits* set validasi menggunakan L-BFGS untuk meminimalkan *Negative Log-Likelihood* (NLL):
  $$\hat{p}_i = \text{softmax}\!\left(\frac{z_i}{T}\right)$$
  Nilai $T$ disimpan di `models/model_manifest.json` dan diterapkan otomatis saat inferensi di Edge agar skor keyakinan yang dibaca petugas jujur ($\text{ECE} \le 0{,}08$).

---

## 3. Desain Lapisan 3 — GIS & *Direct Georeferencing*

### 3.1 Spesifikasi Parser `.SRT` DJI
Contoh blok standar `.SRT` DJI Mini 3 / Mini 4 Pro:
```text
1
00:00:00,000 --> 00:00:00,033
<font size="28">FrameCnt: 1, DiffTime: 33ms
2026-08-12 09:14:22.104
[iso: 100] [shutter: 1/500.0] [fnum: 1.7] [ev: 0] [color_md: default]
[latitude: -0.478215] [longitude: 100.341892] [rel_alt: 70.200 abs_alt: 412.500] </font>
```
- Parser `srt_parser.py` mengekstrak `frame_cnt`, `timestamp_sec`, `latitude`, `longitude`, `rel_alt`, `abs_alt` menggunakan regex toleran terhadap variasi format DJI Fly / DJI Mini / Mavic.
- **Prioritas Perhitungan $H_{\text{AGL}}$ (Tinggi di Atas Permukaan Tanah):**
  1. Jika `abs_alt` valid DAN koordinat berada di dalam cakupan raster **DEMNAS BIG**: $H_{\text{AGL}} = \text{abs\_alt} - Z_{\text{DEMNAS}}(\text{lat}, \text{lon})$.
  2. Jika `abs_alt` tidak tersedia atau di luar cakupan DEMNAS: gunakan `rel_alt` dari `.SRT` (tinggi relatif terhadap titik *take-off*) dan beri tanda `elevation_source="srt_rel_alt"`.

### 3.2 Rumus Proyeksi Piksel Nadir ($-90^\circ$) ke WGS84 (`EPSG:4326`)
Untuk piksel kontur $(u, v)$ pada frame berpusat optik $(c_x, c_y)$ dengan fokus $(f_x, f_y)$ dan arah *heading* drone $\psi$ (radian searah jarum jam dari Utara, dihitung dari vektor pergerakan titik GPS sebelumnya atau *Flight Log* `.TXT`):
1. Skala tanah (*Ground Sampling Distance*):
   $$\text{GSD}_x = \frac{H_{\text{AGL}}}{f_x}, \qquad \text{GSD}_y = \frac{H_{\text{AGL}}}{f_y}$$
2. Offset lokal dalam satuan meter pada bidang kamera:
   $$\Delta x_{\text{cam}} = (u - c_x) \cdot \text{GSD}_x, \qquad \Delta y_{\text{cam}} = (c_y - v) \cdot \text{GSD}_y$$
3. Rotasi ke arah Utara-Timur (ENU):
   $$\Delta E = \Delta x_{\text{cam}} \cos\psi + \Delta y_{\text{cam}} \sin\psi, \qquad \Delta N = -\Delta x_{\text{cam}} \sin\psi + \Delta y_{\text{cam}} \cos\psi$$
4. Konversi offset meter $(\Delta E, \Delta N)$ ke koordinat geografis $(\text{lat}, \text{lon})$ via proyeksi lokal UTM Zona 47S (`EPSG:32747` — zona resmi Sumatera Barat!) lalu transform balik ke `EPSG:4326` menggunakan `pyproj.Transformer` sehingga **perhitungan luas ($\text{m}^2$) dilakukan pada sistem proyeksi metrik (`EPSG:32747`) yang akurat**, bukan derajat!

### 3.3 Skema GeoJSON Baku (Kompatibel BPBD / QGIS / MapLibre)
```json
{
  "type": "FeatureCollection",
  "metadata": {
    "mission_id": "MSN-20260812-001",
    "location": "Koridor Lembah Anai, Sumatera Barat",
    "generated_at": "2026-08-12T09:20:15+07:00",
    "inference_backend": "onnx-cuda",
    "model_version": "galodo-seg-v1-int8",
    "disclaimer": "Indikasi AI — Memerlukan Verifikasi Operator"
  },
  "features": [
    {
      "type": "Feature",
      "id": "POLY-0001",
      "geometry": { "type": "Polygon", "coordinates": [[[100.3418, -0.4782], "..."]] },
      "properties": {
        "hazard_class": "flood_galodo",
        "confidence_cal": 0.87,
        "area_m2": 342.5,
        "intersects_road": true,
        "road_name": "Jalan Raya Padang - Bukittinggi",
        "frame_id": "FRM-0042",
        "review_status": "pending",
        "change_type": "FLOOD_EXPANSION"
      }
    }
  ]
}
```

---

## 4. Kontrak API Lokal (FastAPI + Pydantic v2 + RFC 7807)

Semua error mengembalikan struktur **RFC 7807 Problem Details** (`application/problem+json` dengan field `type`, `title`, `status`, `detail`, `instance`).

| Method & Endpoint | Fungsi | Catatan Penting |
|---|---|---|
| `GET /api/v1/system/health` | Status daemon Edge, backend aktif (`onnx`/`hailo`), suhu, RAM, sisa SSD, jumlah antrean `sync_queue` | Digunakan untuk badge `ONLINE / DEGRADED / OFFLINE` di header UI |
| `GET /api/v1/missions` | Daftar seluruh misi survei dengan ringkasan luas banjir, longsor, dan jumlah jalan terputus | Mendukung paginasi & filter status |
| `POST /api/v1/missions/simulate-ingest` | *(Khusus Mode Laptop/Lab)* Mengunggah pasangan video + `.SRT` (atau memicu file contoh lokal) ke antrean `WATCH_DIR` | Memungkinkan pengujian *end-to-end* langsung dari browser laptop |
| `GET /api/v1/missions/{id}/geojson` | Mengambil `FeatureCollection` GeoJSON seluruh poligon bahaya pada misi tersebut | Langsung dirender oleh MapLibre GL JS |
| `GET /api/v1/missions/{id}/keyframes` | Daftar keyframe tajam beserta URL gambar asli, gambar *overlay* masker, dan koordinat GPS | Mendukung klik poligon → tampilkan foto bukti udara |
| `POST /api/v1/polygons/{poly_id}/review` | Menyimpan verifikasi *Human-in-the-Loop* (`confirmed` / `rejected`, `corrected_class`, `note`, `is_hard_negative`) | Mendukung *Optimistic UI update* + ekspor otomatis paket *Active Learning* |
| `GET /api/v1/missions/{id}/report.pdf` | Mengunduh laporan situasi kebencanaan (**Sitrep PDF**) lengkap dengan ringkasan luas, koordinat, dan tabel jalan terputus | Dibuat 100% *offline* di backend (`WeasyPrint` / `ReportLab`) |
| `GET /api/v1/sync/queue` | Melihat daftar paket antrean *Store-and-Forward* SQLite beserta ukuran payload (< 50 KB) | Transparansi status sinkronisasi *blank-spot* |

---

## 5. Desain UI/UX Offline Web-GIS Dashboard (*Craftsman Standard*)

### 5.1 Identitas Visual & Aksesibilitas (WCAG 2.1 AA — *Zero AI-Slop*)
- **Tanpa klise AI:** Nol gradasi ungu-biru generik, nol bayangan hitam pekat, nol kartu dekoratif tanpa fungsi.
- **Palet Fungsional Kebencanaan (Kontras $\ge 4.5:1$):**
  - *Canvas / Surface:* Slate-950 (`#0B1220`) mode posko lapangan luar ruang atau Light High-Contrast (`#F8FAFC`) untuk keterbacaan di bawah sinar matahari terik (tersedia toggle tema **Sunlight / Posko**).
  - *Primary Action:* Deep Teal (`#0F766E`).
  - *Semantic Hazard Badges:* Lumpur/Galodo (`#EA580C`), Longsor (`#DC2626`), Jalan Putus (`#9333EA`), Terverifikasi Aman (`#15803D`).
- **Tata Letak *Map-First* Responsif (HP Android, Tablet, & Laptop):**
  - **70% Layar:** Kanvas peta interaktif **MapLibre GL JS** memuat *vector/raster tiles* Sumatera Barat **100% offline** (PMTiles/MBTiles), layer poligon GeoJSON dapat dicentang per kelas, penanda titik jalan putus, dan skala jarak metrik.
  - **30% Panel Samping / Bottom Sheet (di HP):** Ringkasan metrik misi (total $\text{m}^2$ banjir, $\text{m}^2$ longsor, titik jalan putus), daftar temuan terurut berdasarkan prioritas risiko, foto bukti frame saat poligon diklik, serta tombol verifikasi 1-ketuk (**Konfirmasi / Tolak / Koreksi Kelas**).
  - **Tab *Before-After*:** Slider geser (*split swipe*) untuk memeriksa secara visual hasil *Multi-Temporal Change Detection*.

### 5.2 Matriks 6 Status UI Wajib (Pada Setiap Panel Interaktif)
1. **Ideal State:** Peta memuat poligon lengkap dengan legenda warna jelas, foto bukti tajam, dan tombol aksi berhierarki tegas.
2. **Empty State:** Ilustrasi/pesan kontekstual *"Belum ada misi survei masuk — colokkan microSD drone ke Card Reader atau pilih video simulasi"* + CTA jelas.
3. **Loading State:** *Skeleton layout* proporsional menyerupai daftar misi & kartu metrik (bukan *spinner* polos) + *progress bar* tahap pipeline (*Extract → AI → Georef*).
4. **Error State:** Bahasa Indonesia yang tenang & humanis (*"Data elevasi DEMNAS di koordinat ini belum tersedia; sistem memakai ketinggian relatif drone"*), tombol **Coba Lagi**, dan detail kode error RFC 7807 tersembunyi dalam panel lipat.
5. **Overflow State:** Nama lokasi/jalan panjang (>100 karakter) ditangani rapi dengan *truncation* (`ellipsis`) + *tooltip* tanpa merusak layout peta di layar HP 360px.
6. **Optimistic State:** Saat operator menekan **"Konfirmasi Temuan"**, status badge langsung berubah seketika di UI sambil menyinkronkan ke SQLite di latar belakang—dan otomatis *rollback* dengan pesan jelas jika penyimpanan gagal.
