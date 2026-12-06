"""Cross-platform SWaP-C Edge Inference Benchmark Harness (Laptop ONNX vs RPi 5 Hailo).

Records P50/P95/P99 latency (ms), throughput (FPS), peak process RAM (MB),
and CPU temperature (when available on Linux/RPi) into a publication-ready CSV.
"""

from __future__ import annotations

import argparse
import csv
import platform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import numpy as np
import psutil

from edge.adapters.factory import create_inference_engine
from edge.config import EdgeSettings


def _read_cpu_temp_c() -> float | None:
    thermal_file = Path("/sys/class/thermal/thermal_zone0/temp")
    if thermal_file.exists():
        try:
            return round(float(thermal_file.read_text(encoding="utf-8").strip()) / 1000.0, 2)
        except (ValueError, OSError):
            return None
    return None


def run_benchmark(
    *,
    backend: str,
    frames: int,
    warmup: int = 5,
    model_path: Path | None = None,
    manifest_path: Path = Path("models/model_manifest.json"),
    output_csv: Path = Path("data/benchmark_results.csv"),
) -> dict[str, object]:
    resolved_model = model_path
    if resolved_model is None:
        resolved_model = (
            Path("models/galodo_seg.hef") if backend == "hailo" else Path("models/galodo_seg.onnx")
        )

    settings = EdgeSettings(
        _env_file=None,
        app_env="laptop_dev" if platform.system() == "Windows" else "rpi_field",
        inference_backend=backend,  # type: ignore[arg-type]
        model_path=resolved_model,
        model_manifest_path=manifest_path,
    )
    engine = create_inference_engine(settings)

    rng = np.random.default_rng(42)
    sample_rgb = rng.integers(0, 255, size=(512, 512, 3), dtype=np.uint8)

    # Warmup frames
    for _ in range(max(warmup, 1)):
        engine.predict(sample_rgb)

    process = psutil.Process()
    latencies_ms: list[float] = []
    peak_ram_mb = 0.0

    t_start = time.perf_counter()
    for _ in range(frames):
        out = engine.predict(sample_rgb)
        latencies_ms.append(float(out.inference_ms))
        rss_mb = process.memory_info().rss / (1024 * 1024)
        if rss_mb > peak_ram_mb:
            peak_ram_mb = rss_mb
    total_sec = time.perf_counter() - t_start

    arr = np.asarray(latencies_ms, dtype=np.float64)
    health_info = engine.health()
    active_backend = (
        health_info.get("backend", backend)
        if isinstance(health_info, dict)
        else getattr(health_info, "backend", backend)
    )
    engine_status = (
        health_info.get("status", "UNKNOWN")
        if isinstance(health_info, dict)
        else getattr(health_info, "status", "UNKNOWN")
    )
    row: dict[str, object] = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "platform": f"{platform.system()}-{platform.machine()}",
        "requested_backend": backend,
        "active_backend": active_backend,
        "engine_status": engine_status,
        "frames": frames,
        "p50_ms": round(float(np.percentile(arr, 50)), 3),
        "p95_ms": round(float(np.percentile(arr, 95)), 3),
        "p99_ms": round(float(np.percentile(arr, 99)), 3),
        "mean_ms": round(float(np.mean(arr)), 3),
        "fps": round(float(frames / max(total_sec, 1e-6)), 2),
        "peak_ram_mb": round(peak_ram_mb, 2),
        "cpu_temp_c": _read_cpu_temp_c(),
    }

    output_csv.parent.mkdir(parents=True, exist_ok=True)
    write_header = not output_csv.exists()
    with output_csv.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(row.keys()))
        if write_header:
            writer.writeheader()
        writer.writerow(row)

    return row


def main() -> None:
    parser = argparse.ArgumentParser(description="AEROGUARD-GALODO Edge SWaP-C Benchmark Harness")
    parser.add_argument("--backend", choices=["onnx", "hailo", "mock"], default="onnx")
    parser.add_argument("--frames", type=int, default=50)
    parser.add_argument("--warmup", type=int, default=5)
    parser.add_argument("--model-path", type=Path, default=None)
    parser.add_argument("--output", type=Path, default=Path("data/benchmark_results.csv"))
    args = parser.parse_args()

    result = run_benchmark(
        backend=args.backend,
        frames=args.frames,
        warmup=args.warmup,
        model_path=args.model_path,
        output_csv=args.output,
    )
    print("=== HASIL BENCHMARK SWaP-C AEROGUARD-GALODO ===")
    for k, v in result.items():
        print(f"  {k:20s}: {v}")
    print(f"CSV tersimpan di: {args.output}")


if __name__ == "__main__":
    main()
