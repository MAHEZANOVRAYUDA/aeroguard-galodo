"""Unit tests for Task 15: Multi-Temporal Change Detection (AKAZE/ORB + RANSAC Homography)."""

from __future__ import annotations

import cv2
import numpy as np

from edge.domain.change_detection import (
    align_and_detect_changes,
    match_closest_keyframes,
)
from edge.domain.entities import HazardClass


def _make_textured_scene(width: int = 320, height: int = 240, seed: int = 42) -> np.ndarray:
    """Create a synthetic textured aerial terrain image with crisp corners for AKAZE/ORB."""
    rng = np.random.default_rng(seed)
    img = rng.integers(50, 90, size=(height, width, 3), dtype=np.uint8)
    # Draw distinct geometric landmarks (houses, boulders, road crossings, trees)
    for i in range(40):
        x = int(rng.integers(20, width - 30))
        y = int(rng.integers(20, height - 30))
        w = int(rng.integers(8, 22))
        h = int(rng.integers(8, 22))
        color = tuple(int(c) for c in rng.integers(120, 250, size=3))
        cv2.rectangle(img, (x, y), (x + w, y + h), color, -1)
        cv2.rectangle(img, (x, y), (x + w, y + h), (20, 20, 20), 1)
    for i in range(25):
        cx = int(rng.integers(15, width - 15))
        cy = int(rng.integers(15, height - 15))
        r = int(rng.integers(4, 12))
        cv2.circle(img, (cx, cy), r, (240, 220, 180), -1)
        cv2.circle(img, (cx, cy), r, (10, 10, 10), 1)
    return img


def test_align_and_detect_changes_aligns_shifted_scene_and_detects_three_deltas() -> None:
    img_t0 = _make_textured_scene(320, 240, seed=7)
    h, w = img_t0.shape[:2]

    # Small realistic drone drift: 3 degrees rotation + (8px, -6px) translation
    rot = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), 3.0, 1.0)
    rot[0, 2] += 8.0
    rot[1, 2] -= 6.0
    img_t1 = cv2.warpAffine(img_t0, rot, (w, h), borderMode=cv2.BORDER_REFLECT)

    # Baseline mask t0: normal_water channel in the middle, background elsewhere
    mask_t0 = np.zeros((h, w), dtype=np.uint8)
    mask_t0[100:140, 100:180] = int(HazardClass.NORMAL_WATER)

    # Warp t0 mask to t1 geometry, then inject 3 new hazard changes
    mask_t1 = cv2.warpAffine(mask_t0, rot, (w, h), flags=cv2.INTER_NEAREST)
    # 1. NEW_LANDSLIDE: background -> landslide_scar (3)
    mask_t1[30:70, 40:80] = int(HazardClass.LANDSLIDE_SCAR)
    # 2. FLOOD_EXPANSION: background -> flood_galodo (2)
    mask_t1[160:200, 180:230] = int(HazardClass.FLOOD_GALODO)
    # 3. CHANNEL_BLOCKAGE: normal_water (1) -> debris_blocked_road (4)
    mask_t1[105:130, 120:155] = int(HazardClass.DEBRIS_BLOCKED_ROAD)

    result = align_and_detect_changes(img_t0, mask_t0, img_t1, mask_t1, min_inliers=15)

    assert result.alignment_status == "ALIGNED"
    assert result.inliers >= 15
    assert result.homography is not None
    assert result.homography.shape == (3, 3)

    delta_types = {d.change_type for d in result.deltas}
    assert "NEW_LANDSLIDE" in delta_types
    assert "FLOOD_EXPANSION" in delta_types
    assert "CHANNEL_BLOCKAGE" in delta_types
    for delta in result.deltas:
        assert delta.pixel_count >= 50


def test_align_and_detect_changes_returns_honest_unaligned_on_featureless_images() -> None:
    blank_t0 = np.full((240, 320, 3), 128, dtype=np.uint8)
    blank_t1 = np.full((240, 320, 3), 130, dtype=np.uint8)
    mask_t0 = np.zeros((240, 320), dtype=np.uint8)
    mask_t1 = np.full((240, 320), int(HazardClass.LANDSLIDE_SCAR), dtype=np.uint8)

    result = align_and_detect_changes(blank_t0, mask_t0, blank_t1, mask_t1, min_inliers=15)

    assert result.alignment_status == "UNALIGNED"
    assert result.inliers < 15
    assert result.homography is None
    assert result.deltas == []


def test_match_closest_keyframes_respects_20m_gps_radius() -> None:
    kfs_t0 = [
        {"frame_id": "F0-1", "lat": -0.478200, "lon": 100.341800},
        {"frame_id": "F0-2", "lat": -0.479500, "lon": 100.341800},
    ]
    kfs_t1 = [
        {"frame_id": "F1-1", "lat": -0.478250, "lon": 100.341820},  # ~6m from F0-1
        {"frame_id": "F1-2", "lat": -0.485000, "lon": 100.350000},  # >1km away
    ]
    pairs = match_closest_keyframes(kfs_t0, kfs_t1, max_distance_m=20.0)
    assert len(pairs) == 1
    assert pairs[0]["baseline_frame_id"] == "F0-1"
    assert pairs[0]["current_frame_id"] == "F1-1"
    assert pairs[0]["distance_m"] < 20.0
