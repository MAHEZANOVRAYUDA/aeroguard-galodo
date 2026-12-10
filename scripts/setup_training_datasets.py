"""Setup, verify, and download ready-to-train datasets for AEROGUARD-GALODO Colab Notebooks 01-05.

Creates the exact directory layout expected by `ml_colab/notebooks/01_dataset_prep_and_split.ipynb`:
    data/training_datasets/AEROGUARD_GALODO/
      raw_datasets/
        floodnet/{images, masks}
        rescuenet/{images, masks}
        uav_landslide/{images, masks}
        sumbar_galodo_uav/{images, masks}
      galodo_dataset_v1/
      checkpoints/
      exports/
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

DEFAULT_TRAINING_ROOT = PROJECT_ROOT / "data" / "training_datasets" / "AEROGUARD_GALODO"
DATASET_SUBDIRS = ("floodnet", "rescuenet", "uav_landslide", "sumbar_galodo_uav")
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".tif", ".tiff"}
MASK_EXTS = {".png", ".tif", ".tiff"}

GUIDE_MD = """# Panduan Dataset Training AEROGUARD-GALODO (Siap Google Colab Pro)

Struktur folder di direktori ini **100% identik** dengan `DRIVE_ROOT = /content/drive/MyDrive/AEROGUARD_GALODO` yang dibaca otomatis oleh Notebook `01_dataset_prep_and_split.ipynb` sampai `05_hailo_dfc_int8_compile_and_eval.ipynb`.

## Struktur Folder
```text
AEROGUARD_GALODO/
├── raw_datasets/
│   ├── floodnet/          # FloodNet Supervised v1.0 (10 kelas -> 6 kelas Galodo)
│   │   ├── images/
│   │   └── masks/
│   ├── rescuenet/         # RescueNet UAV Post-Disaster (11 kelas -> 6 kelas Galodo)
│   │   ├── images/
│   │   └── masks/
│   ├── uav_landslide/     # GVLM / Bijie UAV Landslide (biner 0/255 -> kelas 3 landslide_scar)
│   │   ├── images/
│   │   └── masks/
│   └── sumbar_galodo_uav/ # Data lokal Sumbar / ekspor Active Learning ZIP (6 kelas)
│       ├── images/
│       └── masks/
├── galodo_dataset_v1/     # Diisi otomatis oleh Notebook 01 (split_manifest.json + masker 0..5)
├── checkpoints/           # Diisi otomatis oleh Notebook 02 & 03 (baseline_best.pt, finetuned_best.pt)
└── exports/               # Diisi otomatis oleh Notebook 04 & 05 (galodo_seg.onnx, galodo_seg.hef, model_manifest.json)
```

## Sumber Resmi Gratis (Open-Source — Slug Terverifikasi)
1. **FloodNet Supervised Segmentation (BinaLab):**
   - GitHub Resmi: https://github.com/BinaLab/FloodNet-Supervised_v1.0
   - Kaggle Terverifikasi (~2,1 GB): `kaggle datasets download -d catashiro31/floodnet-dataset-for-segmentation-fixed-mask`
2. **RescueNet (BinaLab — DJI Mavic Pro Post-Disaster):**
   - GitHub Resmi: https://github.com/BinaLab/RescueNet-A-High-Resolution-Post-Disaster-UAV-Dataset-for-Semantic-Segmentation
   - Kaggle Ringkas (~2,2 GB): `kaggle datasets download -d royzhao2004/rescuenet-val`
   - Kaggle Penuh (~22,4 GB): `kaggle datasets download -d yaroslavchyrko/rescuenet`
3. **GVLM Landslide (Global VHR Landslide Mapping):**
   - GitHub Resmi: https://github.com/zxk688/GVLM
   - HuggingFace Publik (tanpa login): https://huggingface.co/datasets/ericyu/GVLM_Cropped_256
4. **Sumbar-Galodo-UAV (Lokal + Active Learning):**
   - Ekstrak hasil ekspor `active_learning_*.zip` dari Web-GIS (folder `images/` & `masks/`), lalu salin ke `raw_datasets/sumbar_galodo_uav/`.

## Cara Menjalankan di Google Colab Pro (Tinggal Run All!)
1. Di Google Colab, buka ikon kunci **Secrets (🔑)** di sidebar kiri → tambahkan secret bernama **`KAGGLE_API_TOKEN`** berisi token `KGAT_...` Anda *(jangan pernah menulis token langsung di kode atau Git!)*.
2. Buka `ml_colab/notebooks/01_dataset_prep_and_split.ipynb` di Colab Pro → klik **Run All** (FloodNet, RescueNet, & GVLM otomatis terunduh langsung server-to-server ke Google Drive Anda dalam ~2–4 menit!).
3. Lanjutkan **Run All** berurutan `02` → `03` → `04` (→ `05` untuk `.hef`).
4. Salin `exports/galodo_seg.onnx` dan `exports/model_manifest.json` ke folder `models/` di laptop, lalu verifikasi:
   ```powershell
   .venv\\Scripts\\python.exe scripts\\verify_colab_bundle.py
   ```
"""


def init_dataset_structure(root: Path = DEFAULT_TRAINING_ROOT) -> Path:
    """Create the exact Colab Drive directory skeleton and guide."""
    raw_root = root / "raw_datasets"
    for ds in DATASET_SUBDIRS:
        (raw_root / ds / "images").mkdir(parents=True, exist_ok=True)
        (raw_root / ds / "masks").mkdir(parents=True, exist_ok=True)
    for sub in ("galodo_dataset_v1", "checkpoints", "exports"):
        (root / sub).mkdir(parents=True, exist_ok=True)
    (root / "DATASET_GUIDE.md").write_text(GUIDE_MD, encoding="utf-8")
    return root


def _normalize_stem(stem: str) -> str:
    for suf in ("_lab", "_mask", "_gt", "_label"):
        if stem.lower().endswith(suf):
            return stem[: -len(suf)]
    return stem


def verify_dataset_folders(root: Path = DEFAULT_TRAINING_ROOT) -> dict[str, int]:
    """Audit paired (image, mask) readiness across all 4 expected dataset folders."""
    raw_root = root / "raw_datasets"
    counts: dict[str, int] = {}
    print(f"=== Audit Kesiapan Dataset Training: {raw_root} ===")
    total_pairs = 0
    for ds in DATASET_SUBDIRS:
        ds_dir = raw_root / ds
        if not ds_dir.exists():
            counts[ds] = 0
            print(f"  - {ds:20s}: BELUM ADA FOLDER")
            continue
        imgs = [
            p
            for p in ds_dir.rglob("*")
            if p.is_file()
            and p.suffix.lower() in IMAGE_EXTS
            and "mask" not in p.parent.name.lower()
            and "lab" not in p.parent.name.lower()
        ]
        masks = [
            p
            for p in ds_dir.rglob("*")
            if p.is_file()
            and p.suffix.lower() in MASK_EXTS
            and (
                "mask" in p.parent.name.lower()
                or "lab" in p.parent.name.lower()
                or p.stem.lower().endswith(("_lab", "_mask", "_gt"))
            )
        ]
        mask_map = {_normalize_stem(p.stem): p for p in masks}
        paired = sum(1 for img in imgs if img.stem in mask_map)
        counts[ds] = paired
        total_pairs += paired
        status = "SIAP" if paired > 0 else "KOSONG (siap diisi)"
        print(f"  - {ds:20s}: {paired:5d} pasangan (img={len(imgs)}, mask={len(masks)}) [{status}]")
    print(f"Total pasangan citra-masker siap training: {total_pairs}")
    return counts


def download_from_kaggle(
    root: Path = DEFAULT_TRAINING_ROOT,
    *,
    full_rescuenet: bool = False,
) -> None:
    """Download verified FloodNet & RescueNet from Kaggle using KAGGLE_API_TOKEN / access_token."""
    kaggle_exe = shutil.which("kaggle")
    if not kaggle_exe:
        raise RuntimeError(
            "CLI 'kaggle' belum terpasang. Jalankan `pip install kaggle` dan simpan token di `~/.kaggle/access_token`."
        )
    raw_root = root / "raw_datasets"
    targets = [
        ("catashiro31/floodnet-dataset-for-segmentation-fixed-mask", raw_root / "floodnet"),
        (
            "yaroslavchyrko/rescuenet" if full_rescuenet else "royzhao2004/rescuenet-val",
            raw_root / "rescuenet",
        ),
    ]
    for slug, dst in targets:
        dst.mkdir(parents=True, exist_ok=True)
        print(f"Mengunduh {slug} -> {dst} ...")
        subprocess.run(
            [kaggle_exe, "datasets", "download", "-d", slug, "-p", str(dst), "--unzip"],
            check=True,
        )


def download_gvlm_hf_sample(
    root: Path = DEFAULT_TRAINING_ROOT,
    *,
    max_pairs: int = 30,
) -> int:
    """Download public open-source GVLM Landslide post-event image+mask pairs from HuggingFace."""
    dst_img = root / "raw_datasets" / "uav_landslide" / "images"
    dst_msk = root / "raw_datasets" / "uav_landslide" / "masks"
    dst_img.mkdir(parents=True, exist_ok=True)
    dst_msk.mkdir(parents=True, exist_ok=True)

    downloaded = 0
    offset = 0
    page_size = min(100, max_pairs)
    while downloaded < max_pairs:
        length = min(page_size, max_pairs - downloaded)
        api_url = (
            "https://datasets-server.huggingface.co/rows"
            f"?dataset=ericyu/GVLM_Cropped_256&config=default&split=train&offset={offset}&length={length}"
        )
        req = urllib.request.Request(api_url, headers={"User-Agent": "AEROGUARD-GALODO/1.0"})
        payload = json.loads(urllib.request.urlopen(req, timeout=25).read().decode("utf-8"))
        rows = payload.get("rows") or []
        if not rows:
            break
        for item in rows:
            if downloaded >= max_pairs:
                break
            row_idx = int(item.get("row_idx", offset + downloaded))
            row = item.get("row") or {}
            img_info = row.get("imageB") or row.get("imageA")
            lbl_info = row.get("label")
            if not isinstance(img_info, dict) or not isinstance(lbl_info, dict):
                continue
            img_url = img_info.get("src")
            lbl_url = lbl_info.get("src")
            if not img_url or not lbl_url:
                continue

            stem = f"gvlm_landslide_{row_idx:05d}"
            out_img = dst_img / f"{stem}.jpg"
            out_msk = dst_msk / f"{stem}_mask.png"
            if not out_img.exists():
                with urllib.request.urlopen(
                    urllib.request.Request(img_url, headers={"User-Agent": "AEROGUARD-GALODO/1.0"}),
                    timeout=20,
                ) as resp:
                    out_img.write_bytes(resp.read())
            if not out_msk.exists():
                with urllib.request.urlopen(
                    urllib.request.Request(lbl_url, headers={"User-Agent": "AEROGUARD-GALODO/1.0"}),
                    timeout=20,
                ) as resp:
                    out_msk.write_bytes(resp.read())
            downloaded += 1
        offset += len(rows)

    print(f"Berhasil mengunduh {downloaded} pasangan nyata GVLM Landslide -> {dst_img.parent}")
    return downloaded


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Siapkan & verifikasi struktur folder dataset training AEROGUARD-GALODO."
    )
    parser.add_argument("--root", type=Path, default=DEFAULT_TRAINING_ROOT)
    parser.add_argument("--init", action="store_true", help="Buat struktur folder dataset siap Colab.")
    parser.add_argument("--verify", action="store_true", help="Audit jumlah pasangan citra & masker.")
    parser.add_argument(
        "--download-kaggle",
        action="store_true",
        help="Unduh FloodNet & RescueNet via Kaggle CLI (butuh ~/.kaggle/kaggle.json).",
    )
    parser.add_argument(
        "--download-gvlm-sample",
        type=int,
        default=0,
        help="Unduh N pasangan sampel nyata GVLM Landslide dari HuggingFace (tanpa login).",
    )
    args = parser.parse_args()

    init_dataset_structure(args.root)
    if args.download_kaggle:
        download_from_kaggle(args.root)
    if args.download_gvlm_sample > 0:
        download_gvlm_hf_sample(args.root, max_pairs=args.download_gvlm_sample)
    if args.verify or not (args.download_kaggle or args.download_gvlm_sample):
        verify_dataset_folders(args.root)


if __name__ == "__main__":
    main()
