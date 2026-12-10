"""Classical Computer Vision preprocessing: cached pinhole undistort, CLAHE-LAB, and Smart Keyframe Filter."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from edge.adapters.srt_parser import (
    SrtTelemetryPoint,
    haversine_distance_m,
    interpolate_telemetry_at,
)


@dataclass(frozen=True)
class CameraIntrinsics:
    camera_model: str
    image_width: int
    image_height: int
    camera_matrix: np.ndarray  # (3, 3) float64
    dist_coeffs: np.ndarray    # (5,) float64
    sensor_hfov_deg: float
    is_calibrated: bool

    def scaled_camera_matrix(self, width: int, height: int) -> np.ndarray:
        """Scale nominal intrinsic matrix to match actual video frame dimensions."""
        if width == self.image_width and height == self.image_height:
            return self.camera_matrix.copy()
        sx = float(width) / float(self.image_width)
        sy = float(height) / float(self.image_height)
        scaled = self.camera_matrix.copy()
        scaled[0, 0] *= sx
        scaled[0, 2] *= sx
        scaled[1, 1] *= sy
        scaled[1, 2] *= sy
        return scaled


@dataclass(frozen=True)
class FrameCandidate:
    frame_index: int
    timestamp_sec: float
    bgr_frame: np.ndarray
    telemetry: SrtTelemetryPoint
    blur_score: float


@dataclass(frozen=True)
class ExtractedKeyframe:
    frame_index: int
    timestamp_sec: float
    telemetry: SrtTelemetryPoint
    blur_score: float
    raw_bgr_frame: np.ndarray
    rgb_frame: np.ndarray


def load_camera_intrinsics(path: Path | str) -> CameraIntrinsics:
    """Load pinhole camera calibration parameters from JSON."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    camera_matrix = np.asarray(raw["camera_matrix"], dtype=np.float64)
    dist_coeffs = np.asarray(raw["dist_coeffs"], dtype=np.float64)
    if camera_matrix.shape != (3, 3):
        raise ValueError(f"Expected 3x3 camera_matrix, got {camera_matrix.shape}")
    return CameraIntrinsics(
        camera_model=str(raw["camera_model"]),
        image_width=int(raw["image_width"]),
        image_height=int(raw["image_height"]),
        camera_matrix=camera_matrix,
        dist_coeffs=dist_coeffs,
        sensor_hfov_deg=float(raw["sensor_hfov_deg"]),
        is_calibrated=bool(raw.get("is_calibrated", False)),
    )


def compute_blur_score(bgr_frame: np.ndarray) -> float:
    """Compute image sharpness via variance of the Laplacian: Var(∇² I_gray)."""
    gray = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def apply_clahe_lab(
    bgr_frame: np.ndarray,
    *,
    enable_clahe: bool = True,
    clip_limit: float = 2.0,
    tile_grid_size: tuple[int, int] = (8, 8),
    clahe: cv2.CLAHE | None = None,
) -> np.ndarray:
    """Normalize tropical illumination using CLAHE on the CIELAB L channel and return RGB."""
    if not enable_clahe:
        return cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)

    lab = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2LAB)
    l_chan, a_chan, b_chan = cv2.split(lab)
    clahe_op = clahe if clahe is not None else cv2.createCLAHE(
        clipLimit=clip_limit, tileGridSize=tile_grid_size
    )
    l_norm = clahe_op.apply(l_chan)
    merged = cv2.merge((l_norm, a_chan, b_chan))
    return cv2.cvtColor(merged, cv2.COLOR_LAB2RGB)


class CvPreprocessor:
    """Stateful OpenCV preprocessor with cached undistortion remap tables and reusable CLAHE."""

    def __init__(
        self,
        intrinsics: CameraIntrinsics | None = None,
        *,
        enable_clahe: bool = True,
        clip_limit: float = 2.0,
        tile_grid_size: tuple[int, int] = (8, 8),
    ) -> None:
        self._intrinsics = intrinsics
        self._enable_clahe = enable_clahe
        self._clip_limit = clip_limit
        self._tile_grid_size = tile_grid_size
        self._clahe = cv2.createCLAHE(clipLimit=clip_limit, tileGridSize=tile_grid_size)
        self._remap_cache: dict[tuple[int, int], tuple[np.ndarray, np.ndarray, np.ndarray]] = {}

    @property
    def enable_clahe(self) -> bool:
        return self._enable_clahe

    def _get_remap_tables(
        self, width: int, height: int
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        key = (width, height)
        cached = self._remap_cache.get(key)
        if cached is not None:
            return cached

        assert self._intrinsics is not None
        scaled_k = self._intrinsics.scaled_camera_matrix(width, height)
        new_k, _ = cv2.getOptimalNewCameraMatrix(
            scaled_k,
            self._intrinsics.dist_coeffs,
            (width, height),
            alpha=0.0,
            newImgSize=(width, height),
        )
        map1, map2 = cv2.initUndistortRectifyMap(
            scaled_k,
            self._intrinsics.dist_coeffs,
            None,
            new_k,
            (width, height),
            cv2.CV_16SC2,
        )
        self._remap_cache[key] = (map1, map2, new_k.astype(np.float64))
        return self._remap_cache[key]

    def get_effective_camera_matrix(self, width: int, height: int) -> np.ndarray:
        """Return the exact post-undistort camera intrinsic matrix (new_k) for georeferencing."""
        if self._intrinsics is None:
            return np.array(
                [[float(width) * 0.74, 0.0, width / 2.0], [0.0, float(width) * 0.74, height / 2.0], [0.0, 0.0, 1.0]],
                dtype=np.float64,
            )
        _, _, new_k = self._get_remap_tables(width, height)
        return new_k.copy()

    def undistort(self, bgr_frame: np.ndarray) -> np.ndarray:
        """Apply pinhole lens undistortion using cached remap tables."""
        if self._intrinsics is None:
            return bgr_frame
        height, width = bgr_frame.shape[:2]
        map1, map2, _ = self._get_remap_tables(width, height)
        return cv2.remap(bgr_frame, map1, map2, interpolation=cv2.INTER_LINEAR)

    def preprocess(self, bgr_frame: np.ndarray) -> np.ndarray:
        """Run full Layer 1 preprocessing: undistort -> CLAHE-LAB (optional) -> RGB."""
        _, rgb = self.preprocess_with_undistort(bgr_frame)
        return rgb

    def preprocess_with_undistort(self, bgr_frame: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Return (undistorted_bgr, preprocessed_rgb) so overlays/masks share the exact same geometry."""
        undistorted = self.undistort(bgr_frame)
        rgb = apply_clahe_lab(
            undistorted,
            enable_clahe=self._enable_clahe,
            clip_limit=self._clip_limit,
            tile_grid_size=self._tile_grid_size,
            clahe=self._clahe,
        )
        return undistorted, rgb


def _is_step_eligible(
    candidate: FrameCandidate,
    last_selected: FrameCandidate | None,
    min_gps_step_meters: float,
    fallback_interval_sec: float,
) -> bool:
    if last_selected is None:
        return True
    dist_m = haversine_distance_m(
        last_selected.telemetry.lat,
        last_selected.telemetry.lon,
        candidate.telemetry.lat,
        candidate.telemetry.lon,
    )
    if dist_m >= min_gps_step_meters:
        return True
    elapsed_sec = candidate.timestamp_sec - last_selected.timestamp_sec
    return elapsed_sec >= fallback_interval_sec


def select_smart_keyframes(
    candidates: list[FrameCandidate],
    *,
    min_gps_step_meters: float = 8.0,
    blur_threshold: float = 80.0,
    fallback_interval_sec: float = 1.5,
    blur_fallback_window_sec: float = 3.0,
) -> list[FrameCandidate]:
    """Select sharp keyframes spaced by GPS step (or hover time) with blurry-window fallback."""
    selected: list[FrameCandidate] = []
    last_selected: FrameCandidate | None = None
    blurry_window: list[FrameCandidate] = []

    for candidate in candidates:
        if not _is_step_eligible(
            candidate, last_selected, min_gps_step_meters, fallback_interval_sec
        ):
            continue

        if candidate.blur_score >= blur_threshold:
            selected.append(candidate)
            last_selected = candidate
            blurry_window.clear()
        else:
            blurry_window.append(candidate)
            window_span = blurry_window[-1].timestamp_sec - blurry_window[0].timestamp_sec
            if window_span >= blur_fallback_window_sec:
                best = max(blurry_window, key=lambda c: c.blur_score)
                selected.append(best)
                last_selected = best
                blurry_window.clear()

    # If the entire clip or trailing window had only blurry frames and nothing was selected yet
    if blurry_window and not selected:
        best = max(blurry_window, key=lambda c: c.blur_score)
        selected.append(best)

    return selected


def extract_keyframes_from_video(
    video_path: Path | str,
    telemetry_points: list[SrtTelemetryPoint],
    preprocessor: CvPreprocessor,
    *,
    min_gps_step_meters: float = 8.0,
    blur_threshold: float = 80.0,
    fallback_interval_sec: float = 1.5,
    blur_fallback_window_sec: float = 3.0,
) -> list[ExtractedKeyframe]:
    """Stream video frames, align GPS telemetry, filter blurry frames, and preprocess."""
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise FileNotFoundError(f"Unable to open video file: '{video_path}'")

    fps = float(cap.get(cv2.CAP_PROP_FPS))
    if fps <= 0.0:
        fps = 30.0

    selected: list[ExtractedKeyframe] = []
    last_selected_telemetry: SrtTelemetryPoint | None = None
    last_selected_ts: float | None = None
    blurry_window_start_ts: float | None = None
    best_blurry: FrameCandidate | None = None

    frame_idx = 0
    try:
        while True:
            ok, bgr_frame = cap.read()
            if not ok:
                break

            timestamp_sec = frame_idx / fps
            telemetry = interpolate_telemetry_at(telemetry_points, timestamp_sec)
            if telemetry is None:
                frame_idx += 1
                continue

            # Check GPS/time step before computing expensive operations
            if last_selected_telemetry is not None and last_selected_ts is not None:
                dist_m = haversine_distance_m(
                    last_selected_telemetry.lat,
                    last_selected_telemetry.lon,
                    telemetry.lat,
                    telemetry.lon,
                )
                elapsed_sec = timestamp_sec - last_selected_ts
                if dist_m < min_gps_step_meters and elapsed_sec < fallback_interval_sec:
                    frame_idx += 1
                    continue

            blur_score = compute_blur_score(bgr_frame)
            if blur_score >= blur_threshold:
                undistorted_bgr, rgb_frame = preprocessor.preprocess_with_undistort(bgr_frame)
                selected.append(
                    ExtractedKeyframe(
                        frame_index=frame_idx,
                        timestamp_sec=timestamp_sec,
                        telemetry=telemetry,
                        blur_score=blur_score,
                        raw_bgr_frame=undistorted_bgr,
                        rgb_frame=rgb_frame,
                    )
                )
                last_selected_telemetry = telemetry
                last_selected_ts = timestamp_sec
                blurry_window_start_ts = None
                best_blurry = None
            else:
                if blurry_window_start_ts is None:
                    blurry_window_start_ts = timestamp_sec
                if best_blurry is None or blur_score > best_blurry.blur_score:
                    best_blurry = FrameCandidate(
                        frame_index=frame_idx,
                        timestamp_sec=timestamp_sec,
                        bgr_frame=bgr_frame,
                        telemetry=telemetry,
                        blur_score=blur_score,
                    )
                window_span = timestamp_sec - blurry_window_start_ts
                if window_span >= blur_fallback_window_sec and best_blurry is not None:
                    undistorted_bgr, rgb_frame = preprocessor.preprocess_with_undistort(
                        best_blurry.bgr_frame
                    )
                    selected.append(
                        ExtractedKeyframe(
                            frame_index=best_blurry.frame_index,
                            timestamp_sec=best_blurry.timestamp_sec,
                            telemetry=best_blurry.telemetry,
                            blur_score=best_blurry.blur_score,
                            raw_bgr_frame=undistorted_bgr,
                            rgb_frame=rgb_frame,
                        )
                    )
                    last_selected_telemetry = best_blurry.telemetry
                    last_selected_ts = best_blurry.timestamp_sec
                    blurry_window_start_ts = None
                    best_blurry = None

            frame_idx += 1
    finally:
        cap.release()

    if best_blurry is not None and not selected:
        undistorted_bgr, rgb_frame = preprocessor.preprocess_with_undistort(best_blurry.bgr_frame)
        selected.append(
            ExtractedKeyframe(
                frame_index=best_blurry.frame_index,
                timestamp_sec=best_blurry.timestamp_sec,
                telemetry=best_blurry.telemetry,
                blur_score=best_blurry.blur_score,
                raw_bgr_frame=undistorted_bgr,
                rgb_frame=rgb_frame,
            )
        )

    return selected
