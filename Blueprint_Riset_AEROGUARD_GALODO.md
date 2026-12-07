# AEROGUARD-GALODO
## Blueprint Penelitian & Desain Sistem Pemantauan Cerdas Mitigasi dan *Rapid Assessment* Bencana Banjir, Longsor, dan Galodo (Sumatera Barat) Berbasis Drone Ready-to-Fly dan *Portable Edge-AI Field Box*

| Identitas Dokumen | Keterangan |
|---|---|
| **Nama Sistem** | **AEROGUARD-GALODO** (*Autonomous Edge-AI Rapid Observation & Georeferenced Assessment for Disaster Mitigation*) |
| **Fokus Bencana & Wilayah** | Banjir, Tanah Longsor, dan **Galodo (Banjir Bandang & Aliran Debris)** — Karakteristik Topografi Sumatera Barat |
| **Usulan Judul Ilmiah (ID)** | *Rancang Bangun Sistem Pemetaan Spasial Cepat dan Deteksi Perubahan Bencana Galodo Berbasis Drone dan Akselerator Edge-AI (Hailo NPU) Tanpa Ketergantungan Internet* |
| **Usulan Judul Ilmiah (EN)** | *Offline-First Direct Georeferencing and Quantization-Aware Edge Semantic Segmentation for Compound Flash Flood and Landslide (Galodo) Monitoring Using Consumer UAV and Hailo NPU* |
| **Platform Arsitektur** | Drone Ready-to-Fly (DJI Mini 4 Pro / Mini 3) + *Portable Edge-AI Field Box* IP65 (Raspberry Pi 5 8GB + Hailo AI HAT+ + SSD 1TB + Baterai PD 27W) + Offline Web-GIS |
| **Target Luaran** | (1) Prototipe Lapangan Siap Uji & Monev LPPM; (2) Artikel Jurnal Ilmiah Bereputasi (Sinta 1–2 / Scopus); (3) Mini-Dataset Lokal *Sumbar-Galodo-UAV* |
| **Durasi & Skema Anggaran** | 6 Bulan (24 Minggu) \| Estimasi Pengadaan Shopee: Paket Efisien Rp14,5–17,5 Juta atau Paket Ideal Rp20,5–24,5 Juta |

---

## BAB 1. Ringkasan Eksekutif & Nilai Tambah Strategis

### 1.1 Ringkasan Eksekutif & Filosofi Desain
**AEROGUARD-GALODO** adalah rancangan sistem pemantauan kebencanaan terapan yang mengintegrasikan wahana udara tanpa awak (*consumer Ready-to-Fly UAV*) dengan unit komputasi **Edge AI portabel mandiri** berbasis Raspberry Pi 5 dan akselerator neural **Hailo NPU**. Sistem ini dirancang khusus untuk menjawab tantangan nyata mitigasi pra-bencana dan pemetaan cepat pasca-kejadian (*rapid assessment*) bencana banjir, longsor, dan **Galodo (banjir bandang bermuatan debris)** di wilayah berbukit dan lembah Sumatera Barat.

Secara konvensional, pemantauan udara menggunakan drone masih bertumpu pada dua pendekatan yang sama-sama memiliki keterbatasan operasional di medan bencana:
1. **Pendekatan Pengamatan Manual:** Drone hanya menghasilkan rekaman video mentah yang harus ditonton secara manual selama puluhan menit oleh operator, tanpa koordinat spasial terukur dan tanpa perhitungan luas area terdampak.
2. **Pendekatan Pemrosesan *Cloud* atau Fotogrametri Workstation:** Membutuhkan koneksi internet berkecepatan tinggi untuk mengunggah file video bergiga-giga atau komputer *workstation* berdaya listrik tinggi (200–400W) dengan waktu pemrosesan fotogrametri (*Pix4D/Agisoft*) berjam-jam—keduanya gagal beroperasi saat listrik PLN dan jaringan seluler padam di lokasi bencana.

**AEROGUARD-GALODO** memecahkan kebuntuan tersebut melalui paradigma ***Offline-First Portable Edge AI***: seluruh komputasi visi komputer, segmentasi berbasis NPU Hailo, proyeksi koordinat geospasial ke DEM lokal, hingga penyajian peta interaktif dijalankan langsung di dalam sebuah kotak lapangan tahan cuaca (IP65) berdaya rendah (~12–18W, baterai 6–10 jam) **tanpa internet, tanpa listrik PLN, dan tanpa ketergantungan laptop**.

### 1.2 Komparasi Strategis: Pendekatan Konvensional vs AEROGUARD-GALODO

| Dimensi Pembanding | Drone Konsumen Konvensional | Sistem Fotogrametri PC / Cloud AI | **AEROGUARD-GALODO (Edge-AI Field System)** |
|---|---|---|---|
| **Keluaran Utama** | File video mentah (wajib ditonton manual puluhan menit) | Peta ortofoto statis (butuh waktu proses berjam-jam) | **Peta Spasial GeoJSON Offline**, luas terdampak ($\text{m}^2$/Ha), titik akses jalan putus, & laporan PDF Sitrep |
| **Kebutuhan Internet & PLN** | Tidak butuh saat rekam, namun analisis terhambat | Wajib internet stabil (*Cloud*) atau listrik PLN/genset 200–400W | **0% Internet & 0% PLN** (baterai 150–300 Wh tahan 6–10 jam, Wi-Fi Hotspot lokal sendiri) |
| **Waktu dari Mendarat ke Peta** | Tidak menghasilkan peta spasial | 1–4 jam (transfer + *Structure-from-Motion*) | **1–3 menit** via *Auto-Ingest USB 3.0 MicroSD* langsung di lapangan |
| **Kemampuan Mitigasi** | Dokumentasi visual subjektif | Memerlukan pemrosesan ulang penuh tiap misi | **Multi-Temporal Change Detection** (penyelarasan *Homography* lereng & alur sungai berkala) |
| **Nilai Kebaruan Ilmiah** | Tidak ada | Metode komersial standar | **Tinggi**: Optimasi Kuantisasi INT8 Hailo + Direct Georeferencing `.SRT`/DEMNAS + Adaptasi Domain Galodo Tropis |

---

## BAB 2. Latar Belakang, Urgensi Galodo Sumatera Barat & Celah Penelitian

### 2.1 Karakteristik Unik Bencana Galodo di Sumatera Barat
Sumatera Barat merupakan wilayah dengan tingkat kerawanan hidrometeorologi ekstrem di Indonesia. Fenomena **Galodo** (banjir bandang bermuatan material lumpur pekat, batu besar, dan batang kayu dari lereng curam/gunung api menuju lembah dan permukiman) bersifat **bencana majemuk (*compound multi-hazard*)**:
- **Fase Hulu (Mitigasi Pra-Bencana):** Longsoran tebing, retakan tanah (*ground fissures*), dan penumpukan material kayu/batu yang menyumbat alur sungai (*landslide damming*) sering menjadi tanda bahaya awal sebelum bendungan alami jebol menjadi Galodo.
- **Fase Hilir (*Rapid Assessment* Pasca-Kejadian):** Aliran lumpur cokelat pekat, genangan permukiman, dan terputusnya akses jalan/jembatan di koridor lembah terjadi sangat cepat sementara **listrik PLN dan jaringan seluler (4G/LTE) padam total**.

### 2.2 Celah Penelitian (*Research Gaps* 2024–2026)
Berdasarkan pemetaan literatur mutakhir di bidang *UAV Remote Sensing*, *Computer Vision*, dan *Edge AI* (2024–2026), penelitian ini mengisi **empat celah ilmiah spesifik**:

1. **Gap 1 — Degradasi Kuantisasi INT8 pada Segmentasi Topografi Tropis di NPU Berdaya Rendah:** Modul Raspberry Pi AI HAT+ (Hailo-8/8L) mewajibkan kompilasi model ke format **INT8 (`.hef`)**. Berbeda dengan objek diskrit (kendaraan/manusia), air banjir berlumpur dan lereng longsor memiliki batas kabur dan kontras rendah. Kajian komparatif degradasi akurasi *Post-Training Quantization* (PTQ) vs *Quantization-Aware Training* (QAT) serta kalibrasi kepercayaan (*Expected Calibration Error*) pada Hailo NPU untuk lanskap tropis Indonesia masih sangat minim.
2. **Gap 2 — *Zero-GCP Direct Georeferencing* Cepat di Perangkat Edge:** Mayoritas riset pemetaan drone mengandalkan RTK mahal atau pemrosesan *Structure-from-Motion* (SfM) di PC berat. Penggabungan telemetri `.SRT`/Flight Log drone konsumen dengan **DEMNAS Indonesia offline** melalui proyeksi Nadir langsung di Raspberry Pi 5 untuk menghasilkan poligon GeoJSON dalam hitungan menit merupakan terobosan praktis sekaligus matematis.
3. **Gap 3 — *Domain Shift* Dataset Global vs Lanskap Galodo Tropis:** Model yang dilatih pada dataset publik luar negeri (*FloodNet* AS / *RescueNet*) mengalami penurunan performa tajam saat diuji pada air sungai cokelat pekat, material kayu/batu, kanopi hutan hujan, dan atap seng permukiman Sumatera Barat.
4. **Gap 4 — *Adaptive Offline Triage* pada Zona *Blank-Spot* Bencana:** Pendekatan konvensional gagal saat sinyal seluler putus. Diperlukan mekanisme pemilahan cerdas di Edge (*Smart Triage*) yang menyaring 95% frame video aman dan menyimpan paket anomali super-ringan (<50 KB GeoJSON + bukti *crop*) ke dalam antrean persisten SQLite (*Store-and-Forward*).

### 2.3 Rumusan Masalah & Tujuan Penelitian
**Rumusan Masalah:**
1. Bagaimana merancang arsitektur *Portable Edge-AI Field Box* berbasis Raspberry Pi 5 dan akselerator Hailo yang dapat beroperasi mandiri (*offline-first*, tanpa internet, tanpa listrik PLN) dan aman digunakan oleh operator pemula drone?
2. Bagaimana pengaruh pra-pemrosesan optik adaptif (CLAHE-LAB) serta optimasi kuantisasi INT8 (PTQ vs QAT) terhadap akurasi segmentasi ($\text{mIoU}$, $\text{F1}$), kalibrasi skor (*ECE*), dan efisiensi daya ($\text{FPS/Watt}$) pada citra banjir, longsor, dan galodo tropis?
3. Seberapa tinggi tingkat akurasi spasial (galat luas $\text{MAPE}$ dan galat posisi $\text{RMSE}$) metode *Direct Georeferencing* berbasis protokol Nadir ($-90^\circ$), telemetri drone, dan DEMNAS offline dibandingkan pengukuran *ground-truth* lapangan?

**Tujuan Penelitian:**
- Menghasilkan prototipe lapangan **AEROGUARD-GALODO** yang tangguh, portabel, dan siap dioperasikan di wilayah rawan bencana Sumatera Barat.
- Membuktikan secara empiris keunggulan metodologi hibrida **Classical CV + Edge DL (Hailo INT8) + Direct Georeferencing + Offline GIS** melalui studi ablasi (*ablation study*) dan uji metrologi lapangan.
- Menyediakan fondasi dataset lokal (*Sumbar-Galodo-UAV*) dan arsitektur terbuka (*100% open-source*) yang berkelanjutan untuk integrasi dengan BPBD/Dashboard GIS Kebencanaan daerah.

---

## BAB 3. Arsitektur Sistem Operasional Lapangan (*Offline-First*)

![Arsitektur Operasional Lapangan AEROGUARD-GALODO](assets/fig1_arsitektur_lapangan.png)

### 3.1 Rasionalisasi Pemisahan Unit Udara dan Unit Komputasi Darat
Secara rekayasa penerbangan (*SWaP-C: Size, Weight, Power, and Cost*), membawa beban tambahan berupa Raspberry Pi 5 + Hailo AI HAT+ + pendingin + baterai BEC (~350–450 gram) di atas drone rakitan (*custom* Pixhawk/ArduPilot) menimbulkan risiko tinggi bagi tim peneliti non-aerospace: waktu penelitian tersita pada kalibrasi PID mekanik, getaran bodi menurunkan ketajaman citra, durasi terbang menyusut drastis, serta risiko *crash* tinggi. Sementara itu, drone konsumen pabrikan tidak dirancang membawa muatan eksternal di atas rangka utamanya.

Pemisahan arsitektur menjadi **Unit Udara (Drone Ready-to-Fly komersial)** dan **Unit Darat (*Portable Edge-AI Field Box* IP65)** memberikan empat keunggulan operasional fundamental:
- **Minim Risiko Crash:** Drone pabrikan dilengkapi gimbal 3-axis stabil, GPS/GLONASS presisi, sensor anti-tabrak (*obstacle avoidance*), dan fitur *Return-to-Home* otomatis.
- **Kualitas Citra Maksimal:** Video 4K/1080p bebas getaran (*jello effect*) sangat krusial untuk ketajaman segmentasi piksel dan presisi perhitungan luas.
- **Daya Tahan Operasi Lapangan:** Baterai drone 100% dialokasikan untuk durasi terbang (25–35 menit/baterai), sementara Field Box beroperasi 6–10 jam penuh memakai baterai darat.
- **Kemandirian Tanpa Laptop & Tanpa Internet:** Field Box memancarkan Wi-Fi Hotspot sendiri (`AEROGUARD-SUMBAR`) sehingga petugas di hutan/posko cukup membuka peta hasil analisis melalui browser **HP Android atau Tablet**.

### 3.2 Realita Operasional di Hutan & Lembah Sumatera Barat
1. **Jangkauan & Komunikasi Drone (Bukan Wi-Fi Raspberry Pi):**
   Komunikasi antara drone dan remote menggunakan protokol radio jarak jauh pabrikan (**DJI OcuSync O4 / O3**, dual-band 2.4/5.8 GHz). Meskipun spesifikasi terbuka mencapai 10–20 km, **realita operasional aman di lembah berbukit & hutan lebat Sumatera Barat adalah 1–3 km** (mengikuti kaidah *Visual Line of Sight* / VLOS dan batas ketinggian 120m AGL sesuai regulasi penerbangan Indonesia).
2. **Jalur Transfer Data Lapangan (*Zero-Drop Auto-Ingest MicroSD*):**
   Setelah survei udara selesai dan drone mendarat, pilot mencabut kartu microSD drone dan mencolokkannya ke *USB 3.0 Card Reader* di sisi Field Box. Daemon Python otomatis mendeteksi kartu masuk, menyalin video + file `.SRT`, menyaring *keyframe* tajam, menjalankan inferensi Hailo NPU, memproyeksikan poligon ke DEMNAS, dan menampilkan peta GeoJSON di HP petugas dalam waktu **1–3 menit**. Jalur ini **100% bebas putus sinyal, bebas kompresi video, dan tidak memerlukan remote mahal ber-HDMI** (remote kelas menengah seperti DJI RC 2 tidak memiliki port HDMI bawaan resmi).
3. **Catu Daya di Tengah Hutan (Tanpa Colokan Listrik PLN):**
   Total daya kerja Raspberry Pi 5 (8GB) + Hailo AI HAT+ + SSD + kipas aktif saat inferensi berat adalah **12–18 Watt** (kebutuhan puncak input **USB-C PD 5V/5A atau 27W asli**). Menggunakan **Portable Power Station mini 150–300 Wh** (atau baterai LiFePO4 12V 15Ah + konverter PD 5V/5A teruji), Field Box sanggup menyala **6–10 jam non-stop di hutan** dan sekaligus menjadi sumber pengisian ulang baterai drone dan HP petugas.
4. **Ketahanan Gangguan (*Failure Modes*):**
   - *Internet Mati (Blank-Spot):* **100% fungsional.** Pemrosesan AI, pemetaan GeoJSON, peta dasar offline Sumatera Barat, dan ekspor laporan PDF berjalan normal via Wi-Fi Hotspot lokal. Hasil tersimpan di antrean SQLite berstatus `SYNC_PENDING` dan otomatis terkirim (<50 KB per insiden) saat perangkat kembali mendapatkan sinyal seluler di kota/posko utama.
   - *Baterai Field Box Kritis (<15%):* Skrip pengawas daya memicu *graceful shutdown* otomatis agar database SQLite dan SSD tidak rusak (*corrupt*).

---

## BAB 4. Metodologi Ilmiah 4-Lapisan

![Pipeline Metodologi Ilmiah 4-Lapisan AEROGUARD-GALODO](assets/fig2_pipeline_metodologi_4layer.png)

Sistem ini menggabungkan **Classical Computer Vision, Edge Deep Learning, Geospasial, dan Resilient Edge Software** secara terstruktur.

### 4.1 Lapisan 1 — Classical Computer Vision (OpenCV Deterministik)
Prinsip rekayasa visi komputer: *jangan membebani jaringan saraf tiruan untuk pekerjaan optik dan geometri yang dapat diselesaikan secara deterministik dan lebih cepat oleh OpenCV.*
1. **Kalibrasi Kamera Pinhole & *Undistortion*:** Sebelum survei lapangan, kamera drone dikalibrasi menggunakan papan catur (*chessboard*) untuk memperoleh matriks intrinsik $K = [f_x, f_y, c_x, c_y]$ dan koefisien distorsi lensa $(k_1, k_2, p_1, p_2, k_3)$ menggunakan `cv2.calibrateCamera`. Saat runtime, frame dikoreksi dengan `cv2.remap` agar bentuk poligon di tepi frame tidak melengkung.
2. **Normalisasi Pencahayaan Tropis (CLAHE-LAB):** Cuaca mendung, bayangan bukit, dan pantulan hujan sering mengacaukan model AI. Frame dikonversi ke ruang warna **CIELAB**, lalu diterapkan **CLAHE** (*Contrast Limited Adaptive Histogram Equalization*) khusus pada kanal Luminance ($L$) saja sehingga kontras tekstur air lumpur dan tanah longsor tetap terjaga tanpa merusak informasi warna asli ($a, b$).
3. **Smart Keyframe Extraction:** Video 30 fps dari drone yang terbang lambat mengandung >90% informasi berulang. Sistem mengambil sampel periodik (misal 1–2 frame/detik berdasarkan jarak perpindahan GPS di `.SRT`) dan menyaring frame buram menggunakan ambang batas *Laplacian Variance* ($\text{Var}(\nabla^2 I) < \tau_{\text{blur}}$).
4. **Multi-Temporal Change Detection (Fase Mitigasi Pra-Bencana):** Untuk membandingkan video survei rutin minggu/bulan sebelumnya vs terbaru pada lereng atau alur sungai yang sama (meski posisi terbang sedikit bergeser), digunakan penyelarasan geometris berbasis fitur lokal (**ORB/AKAZE + BFMatcher + RANSAC Homography Matrix** $H_{3\times3}$). Setelah kedua citra sejajar (*warped*), peta perbedaan (*difference mask*) antara segmentasi waktu $t_0$ dan $t_1$ langsung menandai area tanah terbuka baru, penyempitan alur sungai, atau pergeseran tutupan vegetasi.

### 4.2 Lapisan 2 — Edge Deep Learning pada Hailo-8/8L NPU (`.hef` INT8)
Berbeda dari deteksi objek kotak (*bounding box*) yang tidak akurat mengukur luas genangan/longsor yang bentuknya tidak beraturan, sistem menggunakan **Segmentasi Piksel (*Semantic / Instance Segmentation*)**.

* **Pemilihan Arsitektur Terverifikasi Hailo Model Zoo (v2.x / DFC v3.x):**
  1. **Model Utama — `SegFormer-B0 (BN)` atau `DeepLabV3-MobileNetV2` / `U-Net-MobileNetV2`:** Dirancang untuk *semantic segmentation* permukaan kontinyu (air keruh/banjir, lumpur/material galodo, tanah longsor terbuka, jalan, bangunan, vegetasi).
  2. **Model Pembanding/Instans — `YOLOv8s-seg` / `YOLOv8n-seg`:** Didukung secara native dengan pipeline Python/GStreamer matang di `hailo-rpi5-examples`, sangat efektif untuk menandai objek diskrit seperti segmen jalan terblokir, bangunan terdampak, dan tumpukan kayu/debris.
* **Taksonomi Kelas Khusus Galodo Sumatera Barat (6 Kelas Inti):**
  `0: Background/Lainnya` | `1: Air Normal (Sungai/Kolam)` | `2: Genangan Banjir / Arus Lumpur Galodo` | `3: Tanah Longsor / Lereng Terbuka` | `4: Debris Material (Batu/Kayu) & Jalan Terblokir` | `5: Bangunan / Infrastruktur Terdampak`.
* **Alur Kompilasi & Riset Kuantisasi INT8 (Kontribusi Ilmiah Utama):**
  Model dilatih pada GPU Laptop Lab / Google Colab (PyTorch FP32) → diekspor ke ONNX → dikompilasi di Linux/WSL2 menggunakan **Hailo Dataflow Compiler (DFC)** menjadi file biner `.hef` (<25 MB). Dalam penelitian ini dilakukan studi perbandingan ketat antara:
  - **FP32 Baseline** (di PC Lab)
  - **INT8 PTQ (*Post-Training Quantization*)** menggunakan 1.024 citra kalibrasi representatif dari dataset Sumbar + FloodNet
  - **INT8 QAT (*Quantization-Aware Training*)** untuk memulihkan akurasi batas kabur (*fuzzy boundary*) pada air berlumpur dan longsor basah
  - **Confidence Calibration (*Temperature Scaling*)** untuk menurunkan *Expected Calibration Error (ECE)* agar skor keyakinan yang tampil ke petugas benar-benar mencerminkan probabilitas aktual.

### 4.3 Lapisan 3 — *Direct Georeferencing* & Analitik Spasial (GIS Offline)
Agar hasil AI bukan sekadar gambar berwarna melainkan **data geospasial terukur**, diterapkan proyeksi koordinat deterministik:

1. **Protokol Penerbangan Terstandar Nadir ($-90^\circ$):**
   Karena file `.SRT` bawaan drone DJI konsumen merekam GPS *(Latitude, Longitude)* dan *Altitude* per frame namun tidak selalu menyimpan sudut kemiringan gimbal secara konsisten pada semua versi firmware, penelitian menetapkan **SOP Survei Pemetaan Nadir** (kamera menghadap tegak lurus $-90^\circ$ ke permukaan tanah, arah utara/heading terbaca dari pergerakan GPS atau *Flight Log* `.TXT`).
2. **Perhitungan Skala Lapangan (*Ground Sampling Distance* — GSD):**
   Dengan tinggi terbang relatif terhadap permukaan tanah $H_{\text{AGL}} = Z_{\text{drone}} - Z_{\text{DEMNAS}}(\text{lat}, \text{lon})$ (mengambil elevasi dasar dari file raster **DEMNAS BIG** yang disimpan lokal di SSD Raspberry Pi) dan panjang fokus terkalibrasi $f_x, f_y$ (dalam piksel):
   $$\text{GSD}_x = \frac{H_{\text{AGL}}}{f_x} \quad (\text{meter/piksel}), \qquad \text{Luas Area Terdampak} = N_{\text{piksel\_kelas}} \times \text{GSD}_x \times \text{GSD}_y \quad (\text{m}^2)$$
3. **Proyeksi Poligon & Overlay Akses Jalan (OSM Offline):**
   Kontur masker segmentasi (`cv2.findContours`) dikonversi menjadi poligon vektor koordinat WGS84 (`EPSG:4326`) menggunakan pustaka `Shapely` + `PyProj` → diekspor menjadi **GeoJSON** → dilakukan operasi spasial *intersection* dengan jaringan jalan **OpenStreetMap (OSM) Sumatera Barat** yang tersimpan lokal untuk menandai secara otomatis **titik koordinat jalan yang tertutup genangan atau material longsor**.

### 4.4 Lapisan 4 — Arsitektur Perangkat Lunak & Standar Edge AI
Sesuai prinsip *Clean Architecture* dan standar rekayasa Edge AI, perangkat lunak pada Raspberry Pi 5 **dipisahkan secara tegas menjadi 2 layanan independen**:
1. **Standalone Edge Inference Daemon (`main_edge.py`):**
   - Berjalan *headless* sebagai layanan `systemd` dengan penggunaan **RAM < 200 MB** (terpisah dari server web).
   - Memantau port USB (`udev`/watcher) untuk *Auto-Ingest microSD*, menjalankan OpenCV + `PyHailoRT` (`.hef` dengan *zero-copy*), proyeksi GeoJSON, serta menulis metadata & payload ringkas (<50 KB) ke **SQLite Store-and-Forward Queue**.
   - Memiliki *graceful degradation*: jika inisialisasi NPU gagal, daemon mencatat error dan otomatis turun ke mode pemrosesan CPU frekuensi rendah agar misi lapangan tidak gagal total.
2. **Offline Field Web-GIS Dashboard (FastAPI + MapLibre/Leaflet):**
   - Menyajikan API lokal dengan validasi skema ketat (**Pydantic**) dan format error standar (**RFC 7807**).
   - Menampilkan peta dasar offline Sumatera Barat (**MBTiles/PMTiles**), layer poligon GeoJSON hasil AI, panel perbandingan citra *before-after*, status kesehatan perangkat (suhu Pi/Hailo, sisa SSD, kapasitas baterai, status antrean `ONLINE/OFFLINE/SYNC_PENDING`), tombol verifikasi **Human-in-the-Loop** (Konfirmasi / Koreksi / Abaikan), serta ekspor laporan insiden PDF.
   - Frame yang dikoreksi operator otomatis ditandai untuk siklus **Active Learning** pelatihan ulang model di lab.
3. **Standar Manajemen Repositori Git:**
   - File model biner terkompilasi khusus Hailo berukuran ringan (`models/*.hef`, <25 MB) **di-whitelist secara eksplisit di `.gitignore`** (`!models/*.hef`) agar Raspberry Pi dapat langsung melakukan `git clone` dan menjalankan inferensi tanpa menginstal compiler berat.
   - File *checkpoint* pelatihan besar (`*.pt`, `*.onnx`, `*.pth`), database runtime (`*.db`), dan file video mentah tetap di-ignore.

---

## BAB 5. Strategi Dataset 100% Open-Source Gratis & Protokol Kurasi Lokal

Untuk mengatasi kelangkaan data sekaligus menghindari *domain shift*, digunakan pendekatan **Two-Stage Transfer Learning & Local Domain Adaptation**:

### 5.1 Katalog Dataset & Data Spasial Open-Source (Gratis)

| Nama Dataset / Sumber | Modalitas | Lisensi & Akses | Peran dalam Penelitian |
|---|---|---|---|
| **FloodNet** *(Rahnemoonfar et al., IEEE Access)* | Citra **UAV (Drone) RGB** resolusi tinggi | Open-Source Gratis (GitHub / Kaggle) | **Pre-training & Benchmark** kelas air banjir, jalan terendam, bangunan terdampak |
| **RescueNet** *(Rahnemoonfar et al., Nature Scientific Data)* | Citra **UAV (DJI Mavic Pro) RGB** | Open-Source Gratis (GitHub BinaLab / Figshare) | **Pre-training** deteksi kerusakan infrastruktur, debris, dan jalan terblokir |
| **GVLM / UAV-Landslide Datasets** *(Roboflow / Open Remote Sensing)* | Citra resolusi sangat tinggi area longsor | Open-Source Gratis (CC / Akademik) | **Pre-training** segmentasi area lereng longsor terbuka (*landslide scar*). *(Catatan: Dataset satelit Bijie/Landslide4Sense hanya dijadikan pembanding/referensi literatur karena beda skala optik dengan drone)* |
| **Mini-Dataset Lokal `Sumbar-Galodo-UAV`** *(Kurasi Tim)* | **300–500 Keyframe UAV lokal Sumbar** (sungai, tebing curam, jalan/permukiman, simulasi genangan/tanah terbuka) | Milik Penelitian (Rencana rilis terbuka untuk publikasi) | **Fine-tuning Adaptasi Domain Tropis** + Pengujian Lapangan nyata Sumatera Barat |
| **DEMNAS BIG Indonesia** | Digital Elevation Model (resolusi ~8,3 m) | Gratis Resmi (`tanahair.indonesia.go.id`) | Data elevasi tanah *offline* untuk perhitungan $H_{\text{AGL}}$ dan kemiringan lereng Sumbar |
| **OpenStreetMap (OSM) Sumatera Barat** | Data vektor jalan, jembatan, sungai, bangunan | Gratis (ODbL via Geofabrik / QuickOSM) | Peta dasar *offline* (PMTiles/MBTiles) dan analisis *overlay* jalan terputus |

### 5.2 Protokol Hygiene Dataset & Anti-*Data Leakage* (Wajib untuk Publikasi)
1. **Anotasi Poligon Terstandar:** Gunakan **CVAT** atau **Label Studio** (100% open-source/self-hostable) dengan panduan pelabelan tertulis agar antar-anotator konsisten membedakan air sungai normal vs genangan lumpur/galodo.
2. **Larangan Pembagian Acak Per-Frame (*Location/Mission-Disjoint Split*):** Pembagian `Train (70%) / Validation (15%) / Test (15%)` **WAJIB dipisah berdasarkan lokasi dan hari penerbangan**, bukan acak dari satu video yang sama! Ini menjamin evaluasi bebas *data leakage* dan membuktikan kemampuan generalisasi model pada lokasi baru.
3. **Augmentasi Tersinkronisasi (`Albumentations`):** Transformasi acak (*Horizontal/Vertical Flip*, *RandomBrightnessContrast*, *ColorJitter* simulasi mendung/air keruh, *ShiftScaleRotate*, *MotionBlur*) diterapkan serentak pada citra dan *segmentation mask* dalam *lockstep*.

---

## BAB 6. Spesifikasi Lengkap Perangkat Keras & Panduan Belanja Shopee

Seluruh komponen dipilih berdasarkan prinsip **ketersediaan tinggi di Shopee Indonesia**, **kemudahan bagi pemula drone**, **keandalan di medan hutan tanpa listrik**, serta **kesesuaian anggaran hibah LPPM**.

### 6.1 Tabel Komponen Inti & Spesifikasi Wajib Cek (Anti Salah Beli di Shopee)

| No | Komponen | Spesifikasi Teknis Wajib (Harus Dicek di Deskripsi Toko) | Kata Kunci Pencarian Shopee | Estimasi Harga Pasar* |
|---|---|---|---|---|
| **1** | **Single Board Computer** | **Raspberry Pi 5 — RAM 8 GB (Original UK/Element14)**, memiliki slot PCIe 2.0/3.0 FFC, USB 3.0, Dual-Band Wi-Fi | `Raspberry Pi 5 8GB Original` | Rp1.550.000 – Rp1.850.000 |
| **2** | **Akselerator AI (NPU)** | **Opsi Ideal:** *Raspberry Pi AI HAT+ 26 TOPS (Hailo-8)*<br>**Opsi Hemat:** *Raspberry Pi AI Kit / AI HAT+ 13 TOPS (Hailo-8L)* *(sudah termasuk kabel pita PCIe & standoff)* | `Raspberry Pi AI HAT+ 26 TOPS` atau `Raspberry Pi AI Kit Hailo 13 TOPS` | **26 TOPS:** Rp3.100.000 – Rp4.200.000<br>**13 TOPS:** Rp1.400.000 – Rp2.200.000 |
| **3** | **Pendingin Aktif** | **Official Raspberry Pi 5 Active Cooler** (heatsink aluminium + kipas PWM menempel di PCB, tidak menghalangi AI HAT+ di atasnya) | `Official Raspberry Pi 5 Active Cooler` | Rp120.000 – Rp180.000 |
| **4** | **Penyimpanan Utama** | **SSD Eksternal USB 3.2 Gen 2 (1 TB)** (misal SanDisk Extreme / Samsung T7 / Enclosure NVMe UGREEN + SSD NVMe 1TB) + MicroSD SanDisk Extreme 64GB khusus OS | `SSD Eksternal 1TB USB 3.2` + `MicroSD 64GB A2` | Rp1.300.000 – Rp1.700.000 |
| **5** | **Power Supply Lab** | **Official Raspberry Pi 27W USB-C Power Supply (5.1V / 5A PD)** — *Wajib asli 5A agar PCIe Hailo & SSD tidak disconnect* | `Official Raspberry Pi 5 Power Supply 27W 5V 5A` | Rp250.000 – Rp350.000 |
| **6** | **Catu Daya Lapangan (Hutan)** | **Portable Power Station 150–300 Wh** yang memiliki output **USB-C PD minimal 45W/65W/100W** (atau output 12V + modul step-down DC-DC PD 5V/5A 27W teruji) + kabel USB-C E-Marker 5A | `Portable Power Station 200Wh USB-C PD` + `Kabel USB C 100W 5A E-Marker` | Rp1.200.000 – Rp2.200.000 |
| **7** | **Drone Siap Terbang (RTF)** | **Opsi Ideal:** **DJI Mini 4 Pro Fly More Combo (RC 2)** — *Omnidirectional Obstacle Sensing (aman pemula!), OcuSync O4, Video 4K + `.SRT`, 3 baterai*<br>**Opsi Hemat:** **DJI Mini 3 Fly More Combo** — *Gimbal 3-axis stabil, `.SRT`, 3 baterai* | `DJI Mini 4 Pro Fly More Combo Garansi TAM` atau `DJI Mini 3 Fly More Combo` | **Mini 4 Pro FMC:** Rp12.500.000 – Rp14.200.000<br>**Mini 3 FMC:** Rp7.800.000 – Rp9.800.000 |
| **8** | **MicroSD Drone & Reader** | 2x **MicroSD 128GB V30 / U3 / A2** (SanDisk Extreme / Samsung PRO Plus) + **Card Reader USB 3.0 UGREEN/Baseus** untuk *Auto-Ingest* | `SanDisk Extreme 128GB V30` + `UGREEN Card Reader USB 3.0` | Rp350.000 – Rp480.000 |
| **9** | **Casing Lapangan IP65 & Aksesori** | **Waterproof Hard Case (gaya Pelican ukuran ~35x28x15 cm)** + busa potong + kipas DC 5V lubang ventilasi berpelindung + kabel HDMI-micro (opsional debug lab) + terpal target uji $4\text{m}\times 4\text{m}$ | `Hard Case Waterproof Pelican Busa` + `Terpal 4x4m` | Rp450.000 – Rp750.000 |

*\*Catatan Pengadaan: Kisaran harga di atas mengacu pada pantauan pasar Shopee Indonesia tahun 2025–2026 dan dapat berubah mengikuti kurs, promo toko, serta garansi resmi (TAM/resmi distributor). Wajib meminta penawaran ulang/cek tautan aktual sebelum pencairan RAB.*

### 6.2 Perbandingan 2 Skenario Paket Anggaran

| Skenario Paket | Konfigurasi Utama | Estimasi Total Anggaran | Keunggulan & Catatan Pemilihan |
|---|---|---|---|
| **Paket A — Efisien / Hemat** | DJI Mini 3 Fly More + RPi 5 8GB + **AI HAT+ 13 TOPS** + SSD 1TB + Power Station 150Wh + Hard Case IP65 | **± Rp14.500.000 – Rp17.500.000** | Sudah 100% cukup untuk menjalankan seluruh metodologi riset & publikasi jurnal. Catatan: DJI Mini 3 tidak punya sensor anti-tabrak samping/belakang, sehingga pilot pemula wajib lebih berhati-hati saat terbang dekat pepohonan. |
| **Paket B — Ideal (Direkomendasikan)** | **DJI Mini 4 Pro Fly More (RC 2)** + RPi 5 8GB + **AI HAT+ 26 TOPS (Hailo-8)** + SSD 1TB + Power Station 200–300Wh + Hard Case IP65 | **± Rp20.500.000 – Rp24.500.000** | **Paling aman bagi pemula** (sensor anti-tabrak 360°), remote sudah punya layar terang sendiri (tidak rebutan HP), dan NPU 26 TOPS sanggup menjalankan 2 model AI serentak (*segmentasi + deteksi debris*) dengan ruang riset jauh lebih luas. |

### 6.3 Jebakan Umum Belanja Online yang Wajib Dihindari
1. **Jangan membeli Powerbank HP biasa (5V/3A) untuk Raspberry Pi 5:** Tegangan akan turun (*brownout*) saat Hailo NPU dan SSD aktif bersamaan, menyebabkan sistem restart mendadak. Pastikan dukungan profil **USB-C PD 5V/5A (27W)** atau gunakan regulator buck 12V→5.1V/5A khusus dari output DC 12V Power Station.
2. **Jangan membeli Raspberry Pi 4:** Pi 4 **tidak memiliki slot PCIe** sehingga tidak bisa dipasangi Raspberry Pi AI HAT+ (Hailo).
3. **Pastikan membeli Drone dengan Garansi Resmi (misal TAM/Official Store) dan Paket *Fly More Combo* (3 baterai):** Satu baterai hanya cukup ~25 menit efektif di angin pegunungan; penelitian lapangan mutlak memerlukan minimal 3 baterai + *charging hub*.
4. **Jangan membeli *HDMI Capture Card*:** Dengan jalur *Auto-Ingest microSD USB 3.0*, komponen tersebut tidak diperlukan.

---

## BAB 7. Desain Eksperimen, Validasi Metrologi & Metrik Ilmiah

Agar hasil penelitian kuat secara metodologi dan memenuhi standar reviewer jurnal bereputasi (Sinta 1–2 / Scopus), seluruh pengujian dikelompokkan menjadi **3 protokol eksperimen terukur**:

### 7.1 Studi Ablasi AI & Kuantisasi Edge (Lab Experiment)
1. **Ablasi Pra-Pemrosesan Optik:** Membandingkan performa model **Tanpa CLAHE** vs **Dengan CLAHE-LAB** pada subset citra mendung, berbayangan hutan, dan hujan gerimis.
2. **Ablasi Kuantisasi Hailo NPU:** Membandingkan **PyTorch FP32 (Laptop Lab)** vs **Hailo INT8 PTQ (`.hef`)** vs **Hailo INT8 QAT (`.hef`)** pada arsitektur `SegFormer-B0 BN` dan `YOLOv8s-seg`.
3. **Benchmark Efisiensi Perangkat Keras (SWaP-C):** Membandingkan **CPU Raspberry Pi 5 saja** vs **Raspberry Pi 5 + Hailo AI HAT+** vs **Laptop Lab GPU**.

### 7.2 Validasi Metrologi Spasial Dunia Nyata (*Ground-Truth Field Validation*)
Menjawab standar validasi ilmiah bahwa akurasi piksel saja belum membuktikan presisi peta dunia nyata:
- **Skenario Uji Aman Terkontrol:** Di area terbuka (lapangan kampus/pinggir aliran sungai yang aman dan berizin), letakkan **3 target referensi visual berdimensi pasti** (misal terpal berukuran $4\text{m} \times 4\text{m} = 16\text{m}^2$, $6\text{m} \times 4\text{m} = 24\text{m}^2$, dan garis penanda 10 meter) yang koordinat pusatnya dicatat dengan GPS geodetik/rata-rata waypoint GPS.
- Drone diterbangkan sesuai **SOP Nadir ($-90^\circ$)** pada 3 variasi ketinggian: **40m, 70m, dan 100m AGL**.
- Sistem menghitung luas poligon dan koordinat pusat target secara otomatis melalui pipeline `.SRT` + DEMNAS → dibandingkan dengan ukuran meteran sebenarnya untuk menghitung **Galat Luas ($\text{MAPE } \%$)** dan **Galat Posisi ($\text{RMSE meter}$)**.

### 7.3 Uji Ketahanan Lapangan (*Blank-Spot & Thermal Stress Test*)
- Mengoperasikan *Portable Edge-AI Field Box* di luar ruangan menggunakan baterai (tanpa PLN, tanpa internet) selama minimal **2–3 jam pemrosesan berulang**.
- Mencatat kurva suhu SoC Raspberry Pi 5 dan chip Hailo (°C), konsumsi daya rata-rata (Watt melalui USB-C power meter), persentase *frame drop*, serta memverifikasi antrean *Store-and-Forward* SQLite ketika koneksi seluler dimatikan lalu dinyalakan kembali.

### 7.4 Tabel Target KPI Keberhasilan Penelitian

| Kategori | Metrik Ilmiah | Target Keberhasilan Minimum |
|---|---|---|
| **Akurasi Segmentasi AI** | Mean Intersection over Union ($\text{mIoU}$) pada dataset uji lokal | $\ge 0{,}75$ (kelas air/lumpur & longsor) |
| **Retensi Kuantisasi INT8** | Selisih $\text{mIoU}$ antara FP32 vs Hailo INT8 (`.hef`) | Penurunan $\le 3\%$ (via kalibrasi/QAT) |
| **Kalibrasi Skor** | Expected Calibration Error ($\text{ECE}$) | $\le 0{,}08$ |
| **Kecepatan & Efisiensi Edge** | Latensi inferensi P95 & rasio energi | $\le 50\text{ ms/frame}$ ($\ge 20\text{ FPS}$), efisiensi > 3× CPU Pi |
| **Kecepatan *End-to-End* Lapangan** | Waktu dari colok microSD (video 5 menit) → Peta GeoJSON tampil | $\le 3\text{ menit}$ |
| **Akurasi Spasial Metrologi** | Galat pengukuran luas ($\text{MAPE}$) & posisi ($\text{RMSE}$) pada Nadir 70m | $\text{MAPE} \le 10\%$, $\text{RMSE} \le 5\text{ meter}$ |
| **Ketahanan Lapangan** | Operasi baterai tanpa internet & tanpa PLN, RAM daemon `main_edge.py` | $\ge 6\text{ jam}$ operasi, RAM daemon $< 200\text{ MB}$, suhu $< 75^\circ\text{C}$ |

---

## BAB 8. Peta Jalan (*Roadmap*) & Langkah-Langkah Kerja Detail (24 Minggu)

![Peta Jalan Penelitian & Implementasi 6 Bulan](assets/fig3_roadmap_riset_6bulan.png)

### Fase 1 — Pengadaan Alat, Perakitan Field Box & Latihan Terbang Aman (Minggu 1–4)
1. Finalisasi RAB dan pemesanan komponen di Shopee sesuai Paket A atau B (verifikasi keaslian garansi & spesifikasi PD 5V/5A).
2. Instalasi **Raspberry Pi OS 64-bit**, pemasangan *Active Cooler*, pemasangan *Hailo AI HAT+* melalui konektor PCIe, pengaktifan `pcie_gen=3` di `config.txt`, serta instalasi driver `hailo-all` (`hailortcli fw-control identify` harus terdeteksi hijau).
3. Konfigurasi SSD 1TB sebagai mount penyimpanan permanen (`/mnt/aeroguard`) dan pengaturan Raspberry Pi 5 sebagai **Wi-Fi Access Point otomatis** (`AEROGUARD-SUMBAR`).
4. Perakitan seluruh komponen ke dalam *Hard Case IP65* bersama Power Station/baterai, diikuti uji daya & termal 2 jam.
5. Latihan penerbangan dasar drone oleh tim di lapangan terbuka bebas hambatan: prosedur *take-off/landing*, *Return-to-Home*, aktivasi fitur **Video Captions (`.SRT`)**, kalibrasi kamera *chessboard* OpenCV, serta pembiasaan terbang pola survei **Nadir ($-90^\circ$)**.

### Fase 2 — Akuisisi Data Spasial, Dataset Open-Source & Kurasi Lokal Sumbar (Minggu 4–9)
1. Mengunduh dataset open-source gratis (**FloodNet**, **RescueNet**, **UAV-Landslide/GVLM**) dan menyatukan pemetaan label ke 6 kelas standar Galodo.
2. Mengunduh raster **DEMNAS BIG Sumatera Barat** dan vektor jalan/sungai **OSM Sumatera Barat**, lalu mengonversinya menjadi peta offline (**PMTiles/MBTiles**) di SSD Raspberry Pi.
3. Mengambil rekaman udara legal dan aman di 4–6 titik representatif Sumatera Barat (aliran sungai, tebing lereng rawan, jalan/permukiman, serta variasi cuaca cerah dan mendung) untuk mengekstrak **300–500 keyframe lokal**.
4. Melakukan anotasi poligon menggunakan **CVAT / Label Studio** dan membagi dataset dengan aturan ketat **Location-Disjoint Split** (70/15/15).

### Fase 3 — Pelatihan Model, Kompilasi Hailo `.hef` & Studi Ablasi (Minggu 8–13)
1. Menyiapkan lingkungan pelatihan di Laptop Lab (atau Google Colab/Kaggle) dengan PyTorch + `Albumentations`.
2. Tahap 1 (*Pre-training*): Melatih `SegFormer-B0 (BN)` dan `YOLOv8s-seg` pada gabungan dataset open-source (FloodNet/RescueNet/Landslide).
3. Tahap 2 (*Domain Adaptation*): Melakukan *fine-tuning* pada dataset lokal `Sumbar-Galodo-UAV` dengan dan tanpa pra-pemrosesan **CLAHE-LAB**.
4. Ekspor model ke ONNX, lalu menjalankan **Hailo Dataflow Compiler (DFC v3.x)** di Ubuntu/WSL2 Laptop Lab untuk kompilasi ke `.hef` (bandingkan **PTQ** vs **QAT**), lalu lakukan *Temperature Scaling* untuk kalibrasi confidence.
5. Catat seluruh tabel hasil ablasi ($\text{mIoU}$, $\text{F1}$, $\text{ECE}$, ukuran model, FPS, latensi P50/P95/P99).

### Fase 4 — Pengembangan Perangkat Lunak Edge Daemon & Offline Web-GIS (Minggu 11–16)
1. Mengembangkan `main_edge.py` (daemon *headless* <200 MB RAM): deteksi otomatis microSD masuk → ekstraksi keyframe tajam + CLAHE-LAB → inferensi Hailo via `PyHailoRT` → parsing `.SRT` + proyeksi GSD/DEMNAS → ekspor GeoJSON + analisis *overlay* jalan putus OSM → tulis ke **SQLite Store-and-Forward Queue**.
2. Mengimplementasikan modul **Multi-Temporal Change Detection** (penyelarasan *Homography* ORB/AKAZE + RANSAC terhadap citra baseline historis).
3. Membangun **Offline Field Web-GIS Dashboard** (FastAPI + MapLibre/Leaflet + MBTiles Sumbar) yang responsif di layar HP Android/Tablet, lengkap dengan verifikasi *Human-in-the-Loop*, ekspor laporan PDF Sitrep, dan manajemen *Active Learning*.
4. Pengujian unit (*Pytest*) pada parser `.SRT`, perhitungan GSD/luas, dan antrean offline SQLite.

### Fase 5 — Uji Lapangan Terkontrol, Validasi Metrologi & Stress Test (Minggu 16–20)
1. Melaksanakan **Uji Metrologi Target Terpal $4\text{m}\times 4\text{m}$** pada ketinggian 40m, 70m, dan 100m untuk memvalidasi galat luas ($\text{MAPE}$) dan posisi ($\text{RMSE}$).
2. Melaksanakan **Simulasi *Multi-Temporal Change Detection*** (terbang hari ke-1 kondisi normal vs hari ke-2 dengan perubahan objek/permukaan buatan di lereng/lapangan uji).
3. Melaksanakan **Uji Medan *Blank-Spot*** di lokasi tanpa sinyal seluler dan tanpa listrik PLN (mengukur durasi baterai, kecepatan *Auto-Ingest*, kestabilan Wi-Fi Hotspot, serta pemulihan sinkronisasi SQLite saat kembali ke area bersinyal).

### Fase 6 — Analisis Akhir, Penulisan Publikasi Ilmiah & Serah Terima Monev (Minggu 20–24)
1. Mengolah seluruh data kuantitatif (tabel ablasi, kurva latensi/daya, peta GeoJSON hasil lapangan) menjadi grafik siap publikasi.
2. Menyusun draf naskah artikel ilmiah untuk target **Jurnal Sinta 1–2 atau Prosiding/Jurnal Scopus (IEEE / MDPI Remote Sensing / Sensors / IJGI)**.
3. Pengemasan repositori kode bersih (whitelist `models/*.hef`, dokumentasi instalasi 1-perintah) serta persiapan demo langsung **Portable Edge-AI Field Box** untuk monitoring dan evaluasi (Monev) hibah LPPM / sidang penelitian.

---

## BAB 9. Manajemen Risiko, Regulasi Penerbangan, Etika & Keberlanjutan

### 9.1 Kepatuhan Regulasi Penerbangan UAV (Indonesia)
- **Aturan Dasar (PM Perhubungan RI No. 37 Tahun 2020 / CASR Part 107):**
  - Batas ketinggian terbang maksimum **120 meter (400 kaki) AGL** tanpa izin khusus AirNav.
  - Wajib mempertahankan **VLOS (*Visual Line of Sight*)** — drone selalu terlihat mata pilot atau pengamat (*spotter*).
  - Dilarang keras terbang di **Zona KKOP Bandara** (khususnya radius keselamatan Bandara Internasional Minangkabau / BIM) dan area militer/objek vital tanpa izin resmi.
  - Dilarang menerbangkan drone di atas kerumunan padat atau saat hujan deras/angin kencang/bencana aktif yang membahayakan keselamatan pilot maupun operasi helikopter SAR.

### 9.2 Etika, Privasi & Batasan Keputusan AI
- **AI sebagai Alat Bantu (*Decision Support*), Bukan Penentu Tunggal:** Setiap keluaran diberi label `"Indikasi AI — Perlu Verifikasi Operator"` sebelum diteruskan ke pihak berwenang.
- **Privasi Data:** Video mentah yang memuat warga/permukiman sensitif disimpan terenkripsi/terbatas di SSD lokal; pada publikasi ilmiah atau rilis dataset terbuka, dilakukan *blurring* otomatis pada wajah manusia dan plat kendaraan.

### 9.3 Peta Keberlanjutan (*Sustainability Roadmap*) Pasca-Penelitian
Agar alat terus memberi manfaat nyata secara operasional setelah masa penelitian berakhir:
1. **Integrasi Ekosistem GIS Kebencanaan Daerah:** Karena output menggunakan format terbuka **GeoJSON** dan antrean sinkronisasi standar REST/MQTT, data dari *Field Box* dapat langsung diintegrasikan ke **Dashboard GIS Kebencanaan Provinsi Sumatera Barat / BPBD**.
2. **Ekspansi Fase 2 (Multimodal IoT Fusion):** Arsitektur SQLite + MQTT pada Raspberry Pi 5 sudah siap menerima masukan sensor lapangan berbiaya rendah (node ESP32 curah hujan, tinggi muka air ultrasonik, dan kelembapan tanah via LoRa) untuk memicu rekomendasi jadwal penerbangan drone secara proaktif saat curah hujan hulu melewati ambang batas siaga Galodo.
3. **Siklus *Active Learning* Berkelanjutan:** Setiap misi pemantauan baru dan koreksi operator terus memperkaya dataset `Sumbar-Galodo-UAV`, sehingga akurasi model meningkat setiap musim hujan tanpa perlu mengganti perangkat keras.

---

## BAB 10. Referensi Ilmiah & Sumber Teknis Utama

1. **Rahnemoonfar, M., Chowdhury, T., Sarkar, A., Varshney, D., Yari, M., & Murphy, R. R. (2021).** *FloodNet: A High Resolution Aerial Imagery Dataset for Post Flood Scene Understanding.* IEEE Access, 9, 89644–89654.
2. **Rahnemoonfar, M., Chowdhury, T., & Murphy, R. (2023).** *RescueNet: A High Resolution UAV Semantic Segmentation Dataset for Natural Disaster Damage Assessment.* Nature Scientific Data, 10, 913.
3. **Ghorbanzadeh, O., Xu, Y., Ghamisi, P., Kopp, M., & Kreil, D. (2022).** *Landslide4Sense: Reference Benchmark Data and Deep Learning Models for Landslide Detection.* IEEE Transactions on Geoscience and Remote Sensing, 60.
4. **Xie, E., Wang, W., Yu, Z., Anandkumar, A., Alvarez, J. M., & Luo, P. (2021).** *SegFormer: Simple and Efficient Design for Semantic Segmentation with Transformers.* NeurIPS 2021.
5. **Badan Informasi Geospasial (BIG).** *DEMNAS (Digital Elevation Model Nasional Indonesia).* Portal Tanah Air Indonesia: `https://tanahair.indonesia.go.id/demnas/`
6. **Raspberry Pi Foundation.** *Raspberry Pi 5 & Raspberry Pi AI HAT+ (Hailo-8 / Hailo-8L) Official Documentation.* `https://www.raspberrypi.com/documentation/accessories/ai-hat-plus.html`
7. **Hailo Technologies.** *Hailo Dataflow Compiler (DFC) & Hailo Model Zoo v2.x Documentation.* `https://github.com/hailo-ai/hailo_model_zoo`
8. **Kementerian Perhubungan Republik Indonesia.** *Peraturan Menteri Perhubungan tentang Pengoperasian Sistem Pesawat Udara Tanpa Awak (CASR Part 107 / PM 37 Tahun 2020).*
