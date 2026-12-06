"""Multi-Temporal Change Detection via AKAZE/ORB + RANSAC Homography.

Implements Section 1.4 of docs/DESIGN.md:
- Matches closest baseline (t0) and current (t1) keyframes within GPS radius (<= 20m).
- Extracts AKAZE keypoints (fallback ORB if < 50 keypoints) + Lowe's Ratio Test (0.75).
- Estimates 3x3 Homography with RANSAC (reproj threshold 5.0 px, min 15 inliers).
- Honestly returns alignment_status='UNALIGNED' when features are insufficient.
- Detects NEW_LANDSLIDE, FLOOD_EXPANSION, and CHANNEL_BLOCKAGE deltas.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal, Sequence

import cv2
import numpy as np

from edge.adapters.srt_parser import haversine_distance_m
from edge.domain.entities import HazardClass

ChangeType = Literal["NEW_LANDSLIDE", "FLOOD_EXPANSION", "CHANNEL_BLOCKAGE"]
AlignmentStatus = Literal["ALIGNED", "UNALIGNED"]


@dataclass(frozen=True)
class ChangeDelta:
    change_type: ChangeType
    pixel_count: int
    bbox_xywh: tuple[int, int, int, int]
    area_ratio: float


@dataclass(frozen=True)
class ChangeDetectionResult:
    alignment_status: AlignmentStatus
    detector_used: Literal["AKAZE", "ORB", "NONE"]
    matched_keypoints: int
    inliers: int
    homography: np.ndarray | None
    deltas: list[ChangeDelta]


def _create_akaze() -> Any | None:
    """Create AKAZE detector if available in the installed OpenCV build (4.x vs 5.x)."""
    if hasattr(cv2, "AKAZE_create"):
        return cv2.AKAZE_create()
    if hasattr(cv2, "AKAZE") and hasattr(cv2.AKAZE, "create"):
        return cv2.AKAZE.create()
    return None


def _extract_features(
    gray: np.ndarray,
) -> tuple[Literal["AKAZE", "ORB"], list[cv2.KeyPoint], np.ndarray | None]:
    akaze = _create_akaze()
    if akaze is not None:
        kp, des = akaze.detectAndCompute(gray, None)
        if des is not None and len(kp) >= 50:
            return "AKAZE", list(kp), des

    orb = cv2.ORB_create(nfeatures=1000)
    kp_orb, des_orb = orb.detectAndCompute(gray, None)
    return "ORB", list(kp_orb), des_orb


def _detect_delta_regions(
    delta_bin: np.ndarray,
    change_type: ChangeType,
    total_valid_pixels: int,
    min_pixels: int = 50,
) -> list[ChangeDelta]:
    contours, _ = cv2.findContours(delta_bin, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    results: list[ChangeDelta] = []
    denom = max(total_valid_pixels, 1)
    for cnt in contours:
        area = int(cv2.contourArea(cnt))
        if area < min_pixels:
            continue
        x, y, w, h = cv2.boundingRect(cnt)
        results.append(
            ChangeDelta(
                change_type=change_type,
                pixel_count=area,
                bbox_xywh=(int(x), int(y), int(w), int(h)),
                area_ratio=round(float(area / denom), 6),
            )
        )
    return results


def align_and_detect_changes(
    img_t0: np.ndarray,
    mask_t0: np.ndarray,
    img_t1: np.ndarray,
    mask_t1: np.ndarray,
    *,
    min_inliers: int = 15,
    ratio_thresh: float = 0.75,
    ransac_reproj_threshold: float = 5.0,
    min_delta_pixels: int = 50,
) -> ChangeDetectionResult:
    """Align baseline frame (t0) to current frame (t1) and extract semantic hazard deltas."""
    gray_t0 = cv2.cvtColor(img_t0, cv2.COLOR_BGR2GRAY) if img_t0.ndim == 3 else img_t0
    gray_t1 = cv2.cvtColor(img_t1, cv2.COLOR_BGR2GRAY) if img_t1.ndim == 3 else img_t1

    det_name, kp0, des0 = _extract_features(gray_t0)
    if det_name == "AKAZE":
        akaze = _create_akaze()
        kp1, des1 = akaze.detectAndCompute(gray_t1, None) if akaze is not None else ([], None)
    else:
        kp1, des1 = cv2.ORB_create(nfeatures=1000).detectAndCompute(gray_t1, None)

    if des0 is None or des1 is None or len(kp0) < min_inliers or len(kp1) < min_inliers:
        return ChangeDetectionResult(
            alignment_status="UNALIGNED",
            detector_used="NONE",
            matched_keypoints=0,
            inliers=0,
            homography=None,
            deltas=[],
        )

    matcher = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=False)
    knn_matches = matcher.knnMatch(des0, des1, k=2)

    good_matches = []
    for pair in knn_matches:
        if len(pair) == 2:
            m, n = pair
            if m.distance < ratio_thresh * n.distance:
                good_matches.append(m)

    if len(good_matches) < min_inliers:
        return ChangeDetectionResult(
            alignment_status="UNALIGNED",
            detector_used=det_name,
            matched_keypoints=len(good_matches),
            inliers=0,
            homography=None,
            deltas=[],
        )

    pts0 = np.float32([kp0[m.queryIdx].pt for m in good_matches]).reshape(-1, 1, 2)
    pts1 = np.float32([kp1[m.trainIdx].pt for m in good_matches]).reshape(-1, 1, 2)

    homography, inlier_mask = cv2.findHomography(
        pts0,
        pts1,
        cv2.RANSAC,
        ransacReprojThreshold=ransac_reproj_threshold,
    )
    inliers = int(inlier_mask.sum()) if inlier_mask is not None else 0

    if homography is None or inliers < min_inliers:
        return ChangeDetectionResult(
            alignment_status="UNALIGNED",
            detector_used=det_name,
            matched_keypoints=len(good_matches),
            inliers=inliers,
            homography=None,
            deltas=[],
        )

    h1, w1 = mask_t1.shape[:2]
    warped_mask_t0 = cv2.warpPerspective(
        mask_t0.astype(np.uint8),
        homography,
        (w1, h1),
        flags=cv2.INTER_NEAREST,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=255,
    )
    valid_overlap = warped_mask_t0 != 255
    total_valid = int(valid_overlap.sum())

    m1 = mask_t1.astype(np.uint8)
    deltas: list[ChangeDelta] = []

    # 1. NEW_LANDSLIDE: non-landslide in t0 -> landslide_scar (3) in t1
    new_landslide = (
        valid_overlap
        & (warped_mask_t0 != int(HazardClass.LANDSLIDE_SCAR))
        & (m1 == int(HazardClass.LANDSLIDE_SCAR))
    ).astype(np.uint8) * 255
    deltas.extend(_detect_delta_regions(new_landslide, "NEW_LANDSLIDE", total_valid, min_delta_pixels))

    # 2. FLOOD_EXPANSION: non-flood in t0 -> flood_galodo (2) in t1
    flood_expansion = (
        valid_overlap
        & (warped_mask_t0 != int(HazardClass.FLOOD_GALODO))
        & (m1 == int(HazardClass.FLOOD_GALODO))
    ).astype(np.uint8) * 255
    deltas.extend(_detect_delta_regions(flood_expansion, "FLOOD_EXPANSION", total_valid, min_delta_pixels))

    # 3. CHANNEL_BLOCKAGE: normal_water (1) in t0 -> debris_blocked_road (4) in t1
    channel_blockage = (
        valid_overlap
        & (warped_mask_t0 == int(HazardClass.NORMAL_WATER))
        & (m1 == int(HazardClass.DEBRIS_BLOCKED_ROAD))
    ).astype(np.uint8) * 255
    deltas.extend(_detect_delta_regions(channel_blockage, "CHANNEL_BLOCKAGE", total_valid, min_delta_pixels))

    return ChangeDetectionResult(
        alignment_status="ALIGNED",
        detector_used=det_name,
        matched_keypoints=len(good_matches),
        inliers=inliers,
        homography=homography,
        deltas=deltas,
    )


def match_closest_keyframes(
    baseline_keyframes: Sequence[dict[str, Any]],
    current_keyframes: Sequence[dict[str, Any]],
    *,
    max_distance_m: float = 20.0,
) -> list[dict[str, Any]]:
    """Pair each current keyframe with its closest baseline keyframe within `max_distance_m`."""
    pairs: list[dict[str, Any]] = []
    for cur in current_keyframes:
        best_base: dict[str, Any] | None = None
        best_dist = float("inf")
        for base in baseline_keyframes:
            dist = haversine_distance_m(
                float(base["lat"]),
                float(base["lon"]),
                float(cur["lat"]),
                float(cur["lon"]),
            )
            if dist < best_dist:
                best_dist = dist
                best_base = base
        if best_base is not None and best_dist <= max_distance_m:
            pairs.append(
                {
                    "baseline_frame_id": best_base["frame_id"],
                    "current_frame_id": cur["frame_id"],
                    "distance_m": round(best_dist, 3),
                }
            )
    return pairs
