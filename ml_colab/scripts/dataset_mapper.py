"""Dataset 6-class Galodo remapper and Location-Disjoint splitter for Google Colab Pro.

Ensures zero data leakage across train/val/test splits by grouping frames by
location/mission ID before splitting, and aligns all open-source disaster datasets
(FloodNet, RescueNet, UAV-Landslide/GVLM, Sumbar-Galodo-UAV) to the canonical
6-class taxonomy defined in `ml_colab/configs/classes_galodo.yaml`.
"""

from __future__ import annotations

import json
import random
import re
import shutil
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Sequence

import cv2
import numpy as np
import yaml


@dataclass(frozen=True)
class DatasetSample:
    """Single image-mask pair with source dataset and location/mission group ID."""

    sample_id: str
    source_dataset: str
    location_id: str
    image_path: Path
    mask_path: Path


def load_class_config(config_path: Path | str) -> dict[str, Any]:
    """Load and validate the canonical 6-class Galodo YAML configuration."""
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"Class config not found: {path}")

    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("Invalid YAML structure: expected mapping at root")

    num_classes = int(raw.get("num_classes", 0))
    classes = raw.get("classes", {})
    if num_classes != 6 or len(classes) != 6:
        raise ValueError(f"Expected exactly 6 Galodo classes, got num_classes={num_classes}, len={len(classes)}")

    # Normalize integer keys
    normalized_classes = {int(k): v for k, v in classes.items()}
    if set(normalized_classes.keys()) != {0, 1, 2, 3, 4, 5}:
        raise ValueError(f"Class IDs must be 0..5, got {sorted(normalized_classes.keys())}")

    raw["classes"] = normalized_classes
    mappings = raw.get("dataset_mappings", {})
    normalized_mappings: dict[str, dict[str, Any]] = {}
    for ds_name, ds_cfg in mappings.items():
        ds_map = {int(k): int(v) for k, v in ds_cfg.get("map", {}).items()}
        for target_id in ds_map.values():
            if target_id < 0 or target_id >= num_classes:
                raise ValueError(f"Dataset '{ds_name}' maps to out-of-range target class {target_id}")
        normalized_mappings[str(ds_name)] = {**ds_cfg, "map": ds_map}
    raw["dataset_mappings"] = normalized_mappings
    return raw


def build_lut(source_dataset: str, config: dict[str, Any]) -> tuple[np.ndarray, set[int]]:
    """Build a 256-entry uint8 lookup table for fast vectorized mask remapping."""
    mappings = config.get("dataset_mappings", {})
    if source_dataset not in mappings:
        available = ", ".join(sorted(mappings.keys()))
        raise KeyError(f"Unknown source_dataset '{source_dataset}'. Available: {available}")

    ds_map: dict[int, int] = mappings[source_dataset]["map"]
    lut = np.zeros(256, dtype=np.uint8)
    known_indices: set[int] = set()
    for src_idx, dst_idx in ds_map.items():
        if 0 <= src_idx <= 255:
            lut[src_idx] = np.uint8(dst_idx)
            known_indices.add(int(src_idx))
    return lut, known_indices


def remap_mask(
    mask: np.ndarray,
    source_dataset: str,
    config: dict[str, Any],
    *,
    strict: bool = False,
) -> np.ndarray:
    """Remap a 2D integer mask from a source dataset into canonical 6-class Galodo indices (0..5)."""
    if mask.ndim != 2:
        raise ValueError(f"Expected 2D grayscale segmentation mask, got shape {mask.shape}")

    ds_cfg = config.get("dataset_mappings", {}).get(source_dataset, {})
    lut, known_indices = build_lut(source_dataset, config)
    mask_u8 = mask.astype(np.uint8, copy=False)

    if strict:
        unique_vals = set(int(v) for v in np.unique(mask_u8))
        unknown = sorted(unique_vals - known_indices)
        if unknown:
            raise ValueError(
                f"Unknown class indices {unknown} in dataset '{source_dataset}' "
                f"(known: {sorted(known_indices)})"
            )

    binary_threshold = ds_cfg.get("binary_threshold")
    if binary_threshold is not None and not strict:
        pos_cls = np.uint8(ds_cfg.get("positive_class", 1))
        return np.where((mask_u8 == 1) | (mask_u8 >= int(binary_threshold)), pos_cls, np.uint8(0))

    return lut[mask_u8]


_FRAME_SUFFIX_RE = re.compile(
    r"(?:[_-]?(?:frame|frm|img|tile|patch|seq|f)\d+|[_-]\d{3,6})$",
    flags=re.IGNORECASE,
)


def infer_location_id(
    filename: str,
    source_dataset: str,
    *,
    explicit_group: str | None = None,
) -> str:
    """Derive a deterministic location/mission group ID to prevent temporal/spatial leakage.

    If `explicit_group` is provided (e.g., from folder name or GPS cluster), it takes precedence.
    Otherwise strips trailing frame/tile numbering so consecutive frames from the same flight stay together.
    """
    if explicit_group and explicit_group.strip():
        clean = explicit_group.strip().lower().replace(" ", "_")
        return f"{source_dataset}::{clean}"

    stem = Path(filename).stem.lower()
    # Strip common mask suffixes first
    for suffix in ("_lab", "_mask", "_gt", "_label"):
        if stem.endswith(suffix):
            stem = stem[: -len(suffix)]
            break

    base = _FRAME_SUFFIX_RE.sub("", stem).strip("_-")
    if not base:
        base = stem
    if base.isdigit():
        base = f"seq_{int(base) // 100}"
    return f"{source_dataset}::{base}"


def verify_no_location_leakage(splits: dict[str, Sequence[DatasetSample]]) -> None:
    """Assert that zero `location_id` values overlap between any pair of splits."""
    seen: dict[str, str] = {}
    for split_name, samples in splits.items():
        for sample in samples:
            prev_split = seen.get(sample.location_id)
            if prev_split is not None and prev_split != split_name:
                raise ValueError(
                    f"Location leakage detected: location_id='{sample.location_id}' "
                    f"appears in both '{prev_split}' and '{split_name}'"
                )
            seen[sample.location_id] = split_name


def location_disjoint_split(
    samples: Sequence[DatasetSample],
    *,
    train_ratio: float = 0.70,
    val_ratio: float = 0.15,
    test_ratio: float = 0.15,
    seed: int = 42,
) -> dict[str, list[DatasetSample]]:
    """Split samples into train/val/test with strict Location-Disjoint grouping.

    All samples sharing the same `location_id` are assigned atomically to a single split,
    preventing near-duplicate drone frames from leaking across train, val, and test.
    """
    ratio_sum = train_ratio + val_ratio + test_ratio
    if abs(ratio_sum - 1.0) > 1e-6:
        raise ValueError(f"Split ratios must sum to 1.0, got {ratio_sum:.6f}")
    if min(train_ratio, val_ratio, test_ratio) < 0.0:
        raise ValueError("Split ratios must be non-negative")

    grouped: dict[str, list[DatasetSample]] = defaultdict(list)
    for sample in samples:
        grouped[sample.location_id].append(sample)

    active_splits = [
        name
        for name, ratio in (("train", train_ratio), ("val", val_ratio), ("test", test_ratio))
        if ratio > 0.0
    ]
    if len(grouped) < len(active_splits):
        raise ValueError(
            f"At least {len(active_splits)} distinct locations are required for "
            f"splits {active_splits}, got {len(grouped)}"
        )

    # Sort keys first for cross-platform determinism, then shuffle with seeded RNG
    location_ids = sorted(grouped.keys())
    rng = random.Random(seed)
    rng.shuffle(location_ids)

    total_samples = len(samples)
    targets = {
        "train": total_samples * train_ratio,
        "val": total_samples * val_ratio,
        "test": total_samples * test_ratio,
    }
    counts = {"train": 0, "val": 0, "test": 0}
    splits: dict[str, list[DatasetSample]] = {"train": [], "val": [], "test": []}

    # Seed each active split with 1 location first so no requested split is ever empty
    for split_name in active_splits:
        loc_id = location_ids.pop()
        loc_samples = grouped[loc_id]
        splits[split_name].extend(loc_samples)
        counts[split_name] += len(loc_samples)

    # Greedily assign remaining location groups to whichever split has the largest proportional deficit
    for loc_id in location_ids:
        loc_samples = grouped[loc_id]
        best_split = max(
            active_splits,
            key=lambda name: (targets[name] - counts[name]) / max(targets[name], 1.0),
        )
        splits[best_split].extend(loc_samples)
        counts[best_split] += len(loc_samples)

    # Sort samples inside each split for deterministic manifest ordering
    for split_name in splits:
        splits[split_name].sort(key=lambda s: (s.location_id, s.sample_id))

    verify_no_location_leakage(splits)
    return splits


def compute_pixel_distribution(
    masks: Iterable[np.ndarray],
    *,
    num_classes: int = 6,
) -> dict[int, dict[str, int | float]]:
    """Compute per-class pixel counts and ratios across a collection of remapped masks."""
    counts = np.zeros(num_classes, dtype=np.int64)
    for mask in masks:
        binc = np.bincount(mask.ravel(), minlength=num_classes)
        counts += binc[:num_classes]

    total = int(counts.sum())
    result: dict[int, dict[str, int | float]] = {}
    for cls_id in range(num_classes):
        px = int(counts[cls_id])
        ratio = float(px / total) if total > 0 else 0.0
        result[cls_id] = {
            "pixels": px,
            "ratio": ratio,
            "percent": round(ratio * 100.0, 4),
        }
    return result


def compute_class_weights(
    pixel_dist: dict[int, dict[str, int | float]],
    *,
    max_weight: float = 10.0,
) -> dict[int, float]:
    """Compute median-frequency balancing weights for imbalanced disaster classes."""
    positive_ratios = [float(v["ratio"]) for v in pixel_dist.values() if float(v["ratio"]) > 0.0]
    if not positive_ratios:
        return {cls_id: 1.0 for cls_id in pixel_dist}

    median_freq = float(np.median(positive_ratios))
    weights: dict[int, float] = {}
    for cls_id, stats in pixel_dist.items():
        ratio = float(stats["ratio"])
        if ratio <= 0.0:
            weights[cls_id] = float(max_weight)
        else:
            raw_weight = median_freq / ratio
            weights[cls_id] = round(float(min(max(raw_weight, 0.1), max_weight)), 4)
    return weights


def export_split_manifest(
    splits: dict[str, Sequence[DatasetSample]],
    output_dir: Path | str,
    config: dict[str, Any],
    *,
    strict_remap: bool = False,
) -> dict[str, Any]:
    """Export remapped masks + images into `output_dir/{train,val,test}/{images,masks}` and write manifest JSON."""
    verify_no_location_leakage(splits)
    out_root = Path(output_dir)
    out_root.mkdir(parents=True, exist_ok=True)

    num_classes = int(config["num_classes"])
    train_pixel_counts = np.zeros(num_classes, dtype=np.int64)
    manifest_splits: dict[str, list[dict[str, str]]] = {}
    split_counts: dict[str, int] = {}
    split_locations: dict[str, list[str]] = {}

    for split_name, samples in splits.items():
        img_out_dir = out_root / split_name / "images"
        mask_out_dir = out_root / split_name / "masks"
        img_out_dir.mkdir(parents=True, exist_ok=True)
        mask_out_dir.mkdir(parents=True, exist_ok=True)

        entries: list[dict[str, str]] = []
        locs: set[str] = set()

        for sample in samples:
            raw_img = cv2.imread(str(sample.image_path), cv2.IMREAD_COLOR)
            if raw_img is None:
                raise FileNotFoundError(f"Could not read image file: {sample.image_path}")
            raw_mask = cv2.imread(str(sample.mask_path), cv2.IMREAD_UNCHANGED)
            if raw_mask is None:
                raise FileNotFoundError(f"Could not read mask file: {sample.mask_path}")
            if raw_img.shape[:2] != raw_mask.shape[:2]:
                raise ValueError(
                    f"Image-mask dimension mismatch for '{sample.sample_id}': "
                    f"image={raw_img.shape[:2]}, mask={raw_mask.shape[:2]}"
                )
            if raw_mask.ndim == 3:
                # Safely unwrap grayscale-saved-as-RGB; fail fast on color-coded RGB masks to prevent silent corruption
                if (
                    np.array_equal(raw_mask[:, :, 0], raw_mask[:, :, 1])
                    and np.array_equal(raw_mask[:, :, 0], raw_mask[:, :, 2])
                ):
                    raw_mask = raw_mask[:, :, 0]
                else:
                    raise ValueError(
                        f"Mask '{sample.mask_path}' appears to be RGB color-coded (channels differ). "
                        "Convert RGB palette masks to single-channel class-index PNG before remapping."
                    )

            remapped = remap_mask(raw_mask, sample.source_dataset, config, strict=strict_remap)
            if split_name == "train":
                binc = np.bincount(remapped.ravel(), minlength=num_classes)
                train_pixel_counts += binc[:num_classes]

            img_ext = sample.image_path.suffix or ".png"
            dst_img = img_out_dir / f"{sample.sample_id}{img_ext}"
            dst_mask = mask_out_dir / f"{sample.sample_id}.png"

            shutil.copy2(sample.image_path, dst_img)
            cv2.imwrite(str(dst_mask), remapped)

            locs.add(sample.location_id)
            entries.append(
                {
                    "sample_id": sample.sample_id,
                    "source_dataset": sample.source_dataset,
                    "location_id": sample.location_id,
                    "image": str(dst_img.relative_to(out_root).as_posix()),
                    "mask": str(dst_mask.relative_to(out_root).as_posix()),
                }
            )

        manifest_splits[split_name] = entries
        split_counts[split_name] = len(entries)
        split_locations[split_name] = sorted(locs)

    total_train_px = int(train_pixel_counts.sum())
    pixel_dist: dict[int, dict[str, int | float]] = {}
    for cls_id in range(num_classes):
        px = int(train_pixel_counts[cls_id])
        ratio = float(px / total_train_px) if total_train_px > 0 else 0.0
        pixel_dist[cls_id] = {
            "pixels": px,
            "ratio": ratio,
            "percent": round(ratio * 100.0, 4),
        }
    class_weights = compute_class_weights(pixel_dist)

    summary: dict[str, Any] = {
        "version": config.get("version", "1.0"),
        "num_classes": num_classes,
        "classes": {str(k): v["name"] for k, v in config["classes"].items()},
        "total_samples": sum(split_counts.values()),
        "split_counts": split_counts,
        "split_location_counts": {k: len(v) for k, v in split_locations.items()},
        "pixel_distribution": {str(k): v for k, v in pixel_dist.items()},
        "recommended_class_weights": {str(k): v for k, v in class_weights.items()},
        "splits": manifest_splits,
    }

    manifest_path = out_root / "split_manifest.json"
    manifest_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary
