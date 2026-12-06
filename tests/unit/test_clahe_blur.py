"""Unit tests for Task 3: Cached pinhole undistort, CLAHE-LAB, and Smart Keyframe Filter."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pytest

from edge.adapters.cv_preprocess import (
    CameraIntrinsics,
    CvPreprocessor,
    FrameCandidate,
    apply_clahe_lab,
    compute_blur_score,
    extract_keyframes_from_video,
    load_camera_intrinsics,
    select_smart_keyframes,
)
from edge.adapters.srt_parser import SrtTelemetryPoint, parse_srt_file
from ml_colab.scripts.synthetic_srt_gen import generate_synthetic_lembah_anai_mission


def _make_sharp_bgr_image(width: int = 640, height: int = 360) -> np.ndarray:
    img = np.full((height, width, 3), (40, 80, 50), dtype=np.uint8)
    for x in range(20, width - 20, 40):
        cv2.line(img, (x, 10), (x, height - 10), (220, 210, 200), 2)
    for y in range(20, height - 20, 40):
        cv2.line(img, (10, y), (width - 10, y), (30, 50, 200), 2)
    cv2.rectangle(img, (100, 80), (260, 200), (240, 240, 240), -1)
    cv2.rectangle(img, (100, 80), (260, 200), (10, 10, 10), 3)
    return img


def _make_blurry_bgr_image(width: int = 640, height: int = 360) -> np.ndarray:
    sharp = _make_sharp_bgr_image(width, height)
    return cv2.GaussianBlur(sharp, (31, 31), sigmaX=12.0)


class TestCameraIntrinsicsAndUndistortCache:
    def test_loads_nominal_dji_mini_4_pro_intrinsics_json(self) -> None:
        intrinsics = load_camera_intrinsics(Path("models/camera_intrinsics.json"))
        assert isinstance(intrinsics, CameraIntrinsics)
        assert intrinsics.camera_model == "DJI_Mini_4_Pro_4K_Wide"
        assert intrinsics.image_width == 1920
        assert intrinsics.image_height == 1080
        assert intrinsics.camera_matrix.shape == (3, 3)
        assert intrinsics.is_calibrated is False

    def test_undistort_caches_remap_tables_per_resolution(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        intrinsics = load_camera_intrinsics(Path("models/camera_intrinsics.json"))
        preprocessor = CvPreprocessor(intrinsics=intrinsics, enable_clahe=True)

        call_count = 0
        original_init = cv2.initUndistortRectifyMap

        def counted_init(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            return original_init(*args, **kwargs)

        monkeypatch.setattr(cv2, "initUndistortRectifyMap", counted_init)

        frame = _make_sharp_bgr_image(640, 360)
        out1 = preprocessor.undistort(frame)
        out2 = preprocessor.undistort(frame)
        out3 = preprocessor.undistort(frame)

        assert out1.shape == frame.shape
        assert out2.shape == frame.shape
        assert out3.shape == frame.shape
        assert call_count == 1  # Remap tables computed once and reused from cache


class TestClaheLabNormalization:
    def test_apply_clahe_lab_modifies_only_l_channel_and_returns_rgb(self) -> None:
        # Low-contrast tropical shadow image in BGR
        bgr = np.zeros((240, 320, 3), dtype=np.uint8)
        bgr[:, :160] = (45, 70, 55)
        bgr[:, 160:] = (60, 95, 75)
        cv2.circle(bgr, (160, 120), 50, (50, 80, 110), -1)

        rgb_clahe = apply_clahe_lab(bgr, enable_clahe=True)
        assert rgb_clahe.shape == (240, 320, 3)
        assert rgb_clahe.dtype == np.uint8

        lab_before = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
        lab_after = cv2.cvtColor(rgb_clahe, cv2.COLOR_RGB2LAB)

        # L channel contrast should change; A and B chroma channels remain closely preserved
        assert not np.array_equal(lab_before[:, :, 0], lab_after[:, :, 0])
        assert np.mean(np.abs(lab_before[:, :, 1].astype(np.float32) - lab_after[:, :, 1].astype(np.float32))) < 2.0
        assert np.mean(np.abs(lab_before[:, :, 2].astype(np.float32) - lab_after[:, :, 2].astype(np.float32))) < 2.0

    def test_apply_clahe_lab_disabled_returns_exact_rgb_conversion_for_ablation(self) -> None:
        bgr = _make_sharp_bgr_image(320, 240)
        rgb_disabled = apply_clahe_lab(bgr, enable_clahe=False)
        expected_rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        assert np.array_equal(rgb_disabled, expected_rgb)


class TestBlurAndSmartKeyframeFilter:
    def test_laplacian_blur_score_separates_sharp_from_blurry_frames(self) -> None:
        sharp = _make_sharp_bgr_image(640, 360)
        blurry = _make_blurry_bgr_image(640, 360)

        sharp_score = compute_blur_score(sharp)
        blurry_score = compute_blur_score(blurry)

        assert sharp_score > 80.0
        assert blurry_score < 80.0
        assert sharp_score > blurry_score * 5.0

    def test_smart_keyframe_filter_drops_blurry_frames_and_respects_gps_step(self) -> None:
        # 5 frames moving ~10m North per step (0.00009 deg ~ 10m)
        sharp_img = _make_sharp_bgr_image(320, 180)
        blurry_img = _make_blurry_bgr_image(320, 180)
        base_lat, base_lon = -0.478215, 100.341892

        candidates = [
            FrameCandidate(
                frame_index=0,
                timestamp_sec=0.0,
                bgr_frame=sharp_img,
                telemetry=SrtTelemetryPoint(1, 0.0, base_lat, base_lon, 70.0, 412.5, 0.0),
                blur_score=compute_blur_score(sharp_img),
            ),
            # Only 2m away -> should be skipped due to min_gps_step_meters=8.0
            FrameCandidate(
                frame_index=1,
                timestamp_sec=0.2,
                bgr_frame=sharp_img,
                telemetry=SrtTelemetryPoint(2, 0.2, base_lat + 0.000018, base_lon, 70.0, 412.5, 0.0),
                blur_score=compute_blur_score(sharp_img),
            ),
            # 10m away, but blurry -> should be dropped
            FrameCandidate(
                frame_index=2,
                timestamp_sec=1.0,
                bgr_frame=blurry_img,
                telemetry=SrtTelemetryPoint(3, 1.0, base_lat + 0.00009, base_lon, 70.0, 412.5, 0.0),
                blur_score=compute_blur_score(blurry_img),
            ),
            # 20m away and sharp -> should be selected
            FrameCandidate(
                frame_index=3,
                timestamp_sec=2.0,
                bgr_frame=sharp_img,
                telemetry=SrtTelemetryPoint(4, 2.0, base_lat + 0.00018, base_lon, 70.0, 412.5, 0.0),
                blur_score=compute_blur_score(sharp_img),
            ),
        ]

        selected = select_smart_keyframes(
            candidates,
            min_gps_step_meters=8.0,
            blur_threshold=80.0,
            fallback_interval_sec=1.5,
            blur_fallback_window_sec=3.0,
        )

        assert [c.frame_index for c in selected] == [0, 3]

    def test_smart_keyframe_filter_picks_sharpest_fallback_when_entire_window_is_blurry(
        self,
    ) -> None:
        base_lat, base_lon = -0.478215, 100.341892
        blurry_img = _make_blurry_bgr_image(320, 180)

        candidates = [
            FrameCandidate(
                frame_index=i,
                timestamp_sec=float(i),
                bgr_frame=blurry_img,
                telemetry=SrtTelemetryPoint(
                    i + 1, float(i), base_lat + i * 0.0001, base_lon, 70.0, 412.5, 0.0
                ),
                blur_score=score,
            )
            for i, score in enumerate([12.0, 45.0, 22.0, 30.0])  # All < 80.0, best is idx=1 (45.0)
        ]

        selected = select_smart_keyframes(
            candidates,
            min_gps_step_meters=8.0,
            blur_threshold=80.0,
            blur_fallback_window_sec=3.0,
        )

        assert len(selected) >= 1
        assert selected[0].frame_index == 1
        assert selected[0].blur_score == pytest.approx(45.0)

    def test_extracts_preprocessed_keyframes_from_synthetic_sumbar_video(
        self, tmp_path: Path
    ) -> None:
        video_path, srt_path = generate_synthetic_lembah_anai_mission(
            output_dir=tmp_path,
            stem="test_lembah_anai",
            duration_sec=6,
            fps=5,
            width=640,
            height=360,
        )
        telemetry = parse_srt_file(srt_path)
        intrinsics = load_camera_intrinsics(Path("models/camera_intrinsics.json"))
        preprocessor = CvPreprocessor(intrinsics=intrinsics, enable_clahe=True)

        keyframes = extract_keyframes_from_video(
            video_path=video_path,
            telemetry_points=telemetry,
            preprocessor=preprocessor,
            min_gps_step_meters=8.0,
            blur_threshold=80.0,
        )

        assert len(keyframes) >= 4
        for kf in keyframes:
            assert kf.rgb_frame.shape == (360, 640, 3)
            assert kf.rgb_frame.dtype == np.uint8
            assert kf.blur_score >= 80.0
            assert -0.55 <= kf.telemetry.lat <= -0.40
