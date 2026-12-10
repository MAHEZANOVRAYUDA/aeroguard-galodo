"""Unit tests for Task 9: Galodo 6-class YAML configs, remapper, and location-disjoint split."""

from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np
import pytest
import yaml

from edge.domain.entities import HAZARD_CLASS_COLORS, HAZARD_CLASS_NAMES, HazardClass
from ml_colab.scripts.dataset_mapper import (
    DatasetSample,
    compute_class_weights,
    compute_pixel_distribution,
    export_split_manifest,
    infer_location_id,
    load_class_config,
    location_disjoint_split,
    remap_mask,
    verify_no_location_leakage,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
CLASSES_YAML = REPO_ROOT / "ml_colab" / "configs" / "classes_galodo.yaml"
TRAIN_YAML = REPO_ROOT / "ml_colab" / "configs" / "train_config.yaml"


def test_classes_yaml_matches_domain_entities_contract() -> None:
    """classes_galodo.yaml must stay 100% locked with edge/domain/entities.py."""
    config = load_class_config(CLASSES_YAML)
    classes = config["classes"]
    assert len(classes) == 6
    for hazard_cls in HazardClass:
        entry = classes[int(hazard_cls)]
        assert entry["name"] == HAZARD_CLASS_NAMES[hazard_cls]
        assert entry["color"].upper() == HAZARD_CLASS_COLORS[hazard_cls].upper()


def test_train_config_matches_edge_clahe_parameters() -> None:
    """train_config.yaml must use identical CLAHE-LAB params as edge/adapters/cv_preprocess.py."""
    raw = yaml.safe_load(TRAIN_YAML.read_text(encoding="utf-8"))
    prep = raw["preprocessing"]
    assert prep["clahe_clip_limit"] == pytest.approx(2.0)
    assert prep["clahe_tile_grid_size"] == [8, 8]
    assert prep["mean"] == [0.485, 0.456, 0.406]
    assert prep["std"] == [0.229, 0.224, 0.225]
    assert raw["split_ratios"]["train"] == pytest.approx(0.70)
    assert raw["split_ratios"]["val"] == pytest.approx(0.15)
    assert raw["split_ratios"]["test"] == pytest.approx(0.15)


def test_remap_mask_floodnet_to_6_galodo_classes() -> None:
    config = load_class_config(CLASSES_YAML)
    # FloodNet: 0=bg, 1=bldg-flooded(5), 2=bldg-ok(0), 3=road-flooded(2), 5=water(1), 6=tree(0), 8=pool(1)
    src = np.array(
        [
            [0, 1, 2, 3],
            [4, 5, 6, 8],
        ],
        dtype=np.uint8,
    )
    remapped = remap_mask(src, "floodnet", config)
    expected = np.array(
        [
            [0, 5, 0, 2],
            [0, 1, 0, 1],
        ],
        dtype=np.uint8,
    )
    assert remapped.dtype == np.uint8
    np.testing.assert_array_equal(remapped, expected)


def test_remap_mask_rescuenet_to_6_galodo_classes() -> None:
    config = load_class_config(CLASSES_YAML)
    # RescueNet: 1=water(1), 3/4/5=damaged bldg(5), 8=road-blocked(4), 9=tree(0)
    src = np.array(
        [
            [0, 1, 2, 3],
            [4, 5, 8, 9],
        ],
        dtype=np.uint8,
    )
    remapped = remap_mask(src, "rescuenet", config)
    expected = np.array(
        [
            [0, 1, 0, 5],
            [5, 5, 4, 0],
        ],
        dtype=np.uint8,
    )
    np.testing.assert_array_equal(remapped, expected)


def test_remap_mask_uav_landslide_binary_1_and_255() -> None:
    config = load_class_config(CLASSES_YAML)
    src = np.array([[0, 1], [255, 0]], dtype=np.uint8)
    remapped = remap_mask(src, "uav_landslide", config)
    expected = np.array([[0, 3], [3, 0]], dtype=np.uint8)
    np.testing.assert_array_equal(remapped, expected)


def test_remap_mask_unknown_index_non_strict_and_strict() -> None:
    config = load_class_config(CLASSES_YAML)
    src = np.array([[0, 99]], dtype=np.uint8)
    # Default non-strict maps unknown indices safely to background (0)
    remapped = remap_mask(src, "floodnet", config, strict=False)
    np.testing.assert_array_equal(remapped, np.array([[0, 0]], dtype=np.uint8))

    with pytest.raises(ValueError, match="Unknown class indices"):
        remap_mask(src, "floodnet", config, strict=True)


def test_location_disjoint_split_has_zero_overlap_and_is_deterministic() -> None:
    samples: list[DatasetSample] = []
    # Create 10 distinct locations with varying frame counts
    for loc_idx in range(10):
        loc_id = f"sumbar_corridor_{loc_idx:02d}"
        for frame_idx in range(4 + (loc_idx % 3)):
            samples.append(
                DatasetSample(
                    sample_id=f"{loc_id}_f{frame_idx:03d}",
                    source_dataset="sumbar_galodo_uav",
                    location_id=loc_id,
                    image_path=Path(f"img/{loc_id}_f{frame_idx:03d}.jpg"),
                    mask_path=Path(f"mask/{loc_id}_f{frame_idx:03d}.png"),
                )
            )

    splits_a = location_disjoint_split(samples, train_ratio=0.70, val_ratio=0.15, test_ratio=0.15, seed=42)
    splits_b = location_disjoint_split(samples, train_ratio=0.70, val_ratio=0.15, test_ratio=0.15, seed=42)

    # Non-empty splits
    assert len(splits_a["train"]) > 0
    assert len(splits_a["val"]) > 0
    assert len(splits_a["test"]) > 0

    # Total samples conserved
    total_out = sum(len(v) for v in splits_a.values())
    assert total_out == len(samples)

    # Zero location overlap across train/val/test
    verify_no_location_leakage(splits_a)
    train_locs = {s.location_id for s in splits_a["train"]}
    val_locs = {s.location_id for s in splits_a["val"]}
    test_locs = {s.location_id for s in splits_a["test"]}
    assert train_locs.isdisjoint(val_locs)
    assert train_locs.isdisjoint(test_locs)
    assert val_locs.isdisjoint(test_locs)

    # Deterministic given same seed
    assert [s.sample_id for s in splits_a["train"]] == [s.sample_id for s in splits_b["train"]]
    assert [s.sample_id for s in splits_a["val"]] == [s.sample_id for s in splits_b["val"]]
    assert [s.sample_id for s in splits_a["test"]] == [s.sample_id for s in splits_b["test"]]


def test_verify_no_location_leakage_raises_on_overlap() -> None:
    s1 = DatasetSample("a1", "floodnet", "loc_shared", Path("a1.jpg"), Path("a1.png"))
    s2 = DatasetSample("a2", "floodnet", "loc_shared", Path("a2.jpg"), Path("a2.png"))
    s3 = DatasetSample("b1", "floodnet", "loc_other", Path("b1.jpg"), Path("b1.png"))

    with pytest.raises(ValueError, match="Location leakage detected"):
        verify_no_location_leakage({"train": [s1], "val": [s2], "test": [s3]})


def test_location_disjoint_split_raises_on_too_few_locations() -> None:
    samples = [
        DatasetSample("a1", "floodnet", "loc_1", Path("a1.jpg"), Path("a1.png")),
        DatasetSample("a2", "floodnet", "loc_2", Path("a2.jpg"), Path("a2.png")),
    ]
    with pytest.raises(ValueError, match="At least 3 distinct locations"):
        location_disjoint_split(samples, train_ratio=0.70, val_ratio=0.15, test_ratio=0.15)


def test_infer_location_id_groups_same_mission_frames() -> None:
    loc1 = infer_location_id("lembah_anai_mission01_frame0001.jpg", "sumbar_galodo_uav")
    loc2 = infer_location_id("lembah_anai_mission01_frame0042.jpg", "sumbar_galodo_uav")
    loc3 = infer_location_id("agam_bukik_batabuah_frame0001.jpg", "sumbar_galodo_uav")
    assert loc1 == loc2
    assert loc1 != loc3


def test_compute_pixel_distribution_and_class_weights() -> None:
    mask1 = np.array([[0, 0, 0, 2], [0, 0, 3, 4]], dtype=np.uint8)
    mask2 = np.array([[0, 1, 2, 2], [0, 5, 5, 5]], dtype=np.uint8)
    dist = compute_pixel_distribution([mask1, mask2], num_classes=6)

    assert dist[0]["pixels"] == 7
    assert dist[1]["pixels"] == 1
    assert dist[2]["pixels"] == 3
    assert dist[3]["pixels"] == 1
    assert dist[4]["pixels"] == 1
    assert dist[5]["pixels"] == 3
    assert sum(v["ratio"] for v in dist.values()) == pytest.approx(1.0)

    weights = compute_class_weights(dist, max_weight=10.0)
    # Rarer classes (1, 3, 4) must receive higher weight than dominant class 0
    assert weights[3] > weights[0]
    assert all(0.0 < w <= 10.0 for w in weights.values())


def test_export_split_manifest_writes_remapped_masks_and_json(tmp_path: Path) -> None:
    config = load_class_config(CLASSES_YAML)
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()

    samples: list[DatasetSample] = []
    for idx, loc in enumerate(["loc_a", "loc_b", "loc_c", "loc_d"]):
        img_path = raw_dir / f"{loc}_01.png"
        mask_path = raw_dir / f"{loc}_01_mask.png"
        cv2.imwrite(str(img_path), np.full((16, 16, 3), 120, dtype=np.uint8))
        # FloodNet mask containing class 1 (building-flooded -> 5) and 3 (road-flooded -> 2)
        mask = np.zeros((16, 16), dtype=np.uint8)
        mask[:8, :8] = 1
        mask[8:, 8:] = 3
        cv2.imwrite(str(mask_path), mask)
        samples.append(
            DatasetSample(
                sample_id=f"{loc}_01",
                source_dataset="floodnet",
                location_id=loc,
                image_path=img_path,
                mask_path=mask_path,
            )
        )

    splits = location_disjoint_split(samples, train_ratio=0.50, val_ratio=0.25, test_ratio=0.25, seed=7)
    out_dir = tmp_path / "galodo_dataset_v1"
    summary = export_split_manifest(splits, out_dir, config)

    manifest_path = out_dir / "split_manifest.json"
    assert manifest_path.exists()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["num_classes"] == 6
    assert summary["total_samples"] == 4

    # Verify every exported mask only contains valid Galodo classes {0, 2, 5}
    for split_name in ("train", "val", "test"):
        mask_files = list((out_dir / split_name / "masks").glob("*.png"))
        assert len(mask_files) == len(splits[split_name])
        for mf in mask_files:
            exported_mask = cv2.imread(str(mf), cv2.IMREAD_GRAYSCALE)
            assert exported_mask is not None
            assert set(np.unique(exported_mask).tolist()).issubset({0, 2, 5})


def test_remap_mask_uav_landslide_thresholds_antialiased_grayscale() -> None:
    """Anti-aliased GVLM binary masks (0..255) must threshold >=128 to class 3, not collapse to 0."""
    config = load_class_config(CLASSES_YAML)
    src = np.array([[0, 50, 127], [128, 200, 255]], dtype=np.uint8)
    remapped = remap_mask(src, "uav_landslide", config, strict=False)
    expected = np.array([[0, 0, 0], [3, 3, 3]], dtype=np.uint8)
    np.testing.assert_array_equal(remapped, expected)


def test_export_split_manifest_computes_class_weights_from_train_only(tmp_path: Path) -> None:
    """val/test masks must never leak into pixel_distribution or recommended_class_weights."""
    config = load_class_config(CLASSES_YAML)
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()

    samples: list[DatasetSample] = []
    # 2 train locations (only class 0 & 2), 1 val location (heavy class 3), 1 test location (heavy class 4)
    specs = [
        ("loc_tr1", 2),
        ("loc_tr2", 2),
        ("loc_va1", 3),
        ("loc_te1", 4),
    ]
    for loc, src_cls in specs:
        img_path = raw_dir / f"{loc}.png"
        mask_path = raw_dir / f"{loc}_mask.png"
        cv2.imwrite(str(img_path), np.full((8, 8, 3), 100, dtype=np.uint8))
        mask = np.zeros((8, 8), dtype=np.uint8)
        if src_cls == 2:
            # FloodNet: 3 -> 2 (flood_galodo)
            mask[:, :] = 3
        elif src_cls == 3:
            # FloodNet: 1 -> 5 (affected_structure)
            mask[:, :] = 1
        elif src_cls == 4:
            # FloodNet: 5 -> 1 (normal_water)
            mask[:, :] = 5
        cv2.imwrite(str(mask_path), mask)
        samples.append(DatasetSample(loc, "floodnet", loc, img_path, mask_path))

    splits = {
        "train": samples[:2],
        "val": [samples[2]],
        "test": [samples[3]],
    }
    summary = export_split_manifest(splits, tmp_path / "out", config)
    dist = summary["pixel_distribution"]
    # Class 5 (val) and Class 1 (test) must have 0 pixels in train-only distribution
    assert dist["5"]["pixels"] == 0
    assert dist["1"]["pixels"] == 0
    assert dist["2"]["pixels"] > 0


def test_export_split_manifest_rejects_image_mask_dimension_mismatch(tmp_path: Path) -> None:
    config = load_class_config(CLASSES_YAML)
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    img_path = raw_dir / "a.png"
    mask_path = raw_dir / "a_mask.png"
    cv2.imwrite(str(img_path), np.zeros((16, 16, 3), dtype=np.uint8))
    cv2.imwrite(str(mask_path), np.zeros((8, 8), dtype=np.uint8))

    splits = {
        "train": [DatasetSample("a", "floodnet", "loc_a", img_path, mask_path)],
        "val": [],
        "test": [],
    }
    with pytest.raises(ValueError, match="dimension mismatch|shape"):
        export_split_manifest(splits, tmp_path / "out", config)


def test_infer_location_id_handles_numeric_stems_via_bucket() -> None:
    """Consecutive numeric drone frames (e.g. 10165.jpg, 10166.jpg) should group together, not leak."""
    loc1 = infer_location_id("10165.jpg", "floodnet")
    loc2 = infer_location_id("10166.jpg", "floodnet")
    loc3 = infer_location_id("20500.jpg", "floodnet")
    assert loc1 == loc2
    assert loc1 != loc3
