"""Drop-in verification script for Stage 2 Colab-exported Galodo ONNX/HEF model bundles."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from edge.adapters.inference_onnx import OnnxInferenceEngine
from edge.ports.inference_port import load_model_manifest


def verify_bundle(
    model_path: Path = Path("models/galodo_seg.onnx"),
    manifest_path: Path = Path("models/model_manifest.json"),
    *,
    allow_mvp_stub: bool = False,
) -> int:
    if not manifest_path.exists():
        print(f"[ERROR] Manifest tidak ditemukan: {manifest_path}")
        return 1
    if not model_path.exists():
        print(f"[ERROR] Model ONNX tidak ditemukan: {model_path}")
        return 1

    manifest = load_model_manifest(manifest_path)
    size_bytes = model_path.stat().st_size
    size_mb = size_bytes / (1024 * 1024)

    print(f"Model version : {manifest.model_version}")
    print(f"Architecture  : {manifest.architecture}")
    print(f"Input shape   : 1x3x{manifest.input_height}x{manifest.input_width} ({manifest.input_layout})")
    print(f"Temperature T : {manifest.temperature}")
    print(f"File size     : {size_bytes:,} bytes ({size_mb:.2f} MB)")

    if size_bytes < 10_000:
        msg = (
            "Model aktif masih merupakan MVP stub (< 10 KB). "
            "Jalankan NB-01..04 di Google Colab Pro lalu salin hasil ke models/."
        )
        if not allow_mvp_stub:
            print(f"[WARN] {msg}")
            return 2
        print(f"[INFO] {msg}")

    if size_mb >= 25.0:
        print(f"[ERROR] Ukuran model ({size_mb:.2f} MB) melebihi batas Edge 25 MB!")
        return 1

    engine = OnnxInferenceEngine(model_path=model_path, manifest=manifest, prefer_cuda=False)
    engine.load()
    dummy_rgb = np.random.default_rng(42).integers(0, 255, size=(360, 640, 3), dtype=np.uint8)
    out = engine.predict(dummy_rgb)
    print(
        f"[OK] Inferensi ONNX sukses ({out.backend_name}): "
        f"mask={out.class_mask.shape}, unique_classes={np.unique(out.class_mask).tolist()}, "
        f"latency={out.inference_ms:.2f} ms"
    )
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify Stage 2 drop-in Galodo model bundle.")
    parser.add_argument("--model", type=Path, default=Path("models/galodo_seg.onnx"))
    parser.add_argument("--manifest", type=Path, default=Path("models/model_manifest.json"))
    parser.add_argument(
        "--allow-mvp-stub",
        action="store_true",
        help="Return exit code 0 even when the 274-byte MVP stub is still active.",
    )
    args = parser.parse_args()
    raise SystemExit(
        verify_bundle(args.model, args.manifest, allow_mvp_stub=args.allow_mvp_stub)
    )


if __name__ == "__main__":
    main()
