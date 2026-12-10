"""Unit tests for Task 5: Hardware Abstraction Layer (Mock, ONNX, Hailo fallback, Factory)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from edge.adapters.factory import create_inference_engine
from edge.adapters.inference_hailo import HailoInferenceEngine
from edge.adapters.inference_mock import MockInferenceEngine
from edge.adapters.inference_onnx import OnnxInferenceEngine, softmax_temperature_calibrated
from edge.config import EdgeSettings
from edge.ports.inference_port import (
    BaseInferenceEngine,
    SegmentationOutput,
    load_model_manifest,
)


def _make_sample_rgb_frame(height: int = 360, width: int = 640) -> np.ndarray:
    """Create a synthetic RGB aerial frame with forest, muddy flood, and landslide regions."""
    rgb = np.full((height, width, 3), (46, 86, 38), dtype=np.uint8)  # forest background
    rgb[:, 120:260] = (152, 92, 48)  # muddy orange-brown galodo flood
    rgb[100:240, 420:560] = (168, 68, 44)  # reddish landslide scar
    return rgb


def _create_tiny_test_onnx_model(path: Path) -> Path:
    """Build a genuine tiny 1x1 Conv2d ONNX model: (1,3,H,W) -> (1,6,H,W) logits."""
    import onnx
    from onnx import TensorProto, helper

    # 1x1 Conv mapping 3 RGB channels -> 6 class logits
    weights = np.array(
        [
            [-1.0, 2.0, -1.0],   # class 0: background (green)
            [-1.5, 0.2, 2.5],    # class 1: normal_water (blue)
            [2.0, 0.8, -1.0],    # class 2: flood_galodo (orange/muddy)
            [2.5, -1.0, -1.0],   # class 3: landslide_scar (reddish clay)
            [1.0, -1.0, 1.5],    # class 4: debris_blocked_road (purple/gray)
            [1.5, 1.5, -1.5],    # class 5: affected_structure (yellow/bright)
        ],
        dtype=np.float32,
    ).reshape(6, 3, 1, 1)
    bias = np.zeros((6,), dtype=np.float32)

    w_tensor = helper.make_tensor("W", TensorProto.FLOAT, weights.shape, weights.flatten().tolist())
    b_tensor = helper.make_tensor("B", TensorProto.FLOAT, bias.shape, bias.flatten().tolist())

    conv_node = helper.make_node("Conv", inputs=["input", "W", "B"], outputs=["logits"], kernel_shape=[1, 1])
    graph = helper.make_graph(
        [conv_node],
        "galodo_tiny_seg",
        inputs=[helper.make_tensor_value_info("input", TensorProto.FLOAT, [1, 3, "H", "W"])],
        outputs=[helper.make_tensor_value_info("logits", TensorProto.FLOAT, [1, 6, "H", "W"])],
        initializer=[w_tensor, b_tensor],
    )
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 13)])
    onnx.checker.check_model(model)
    onnx.save(model, str(path))
    return path


class TestModelManifestAndCalibration:
    def test_loads_model_manifest_json(self) -> None:
        manifest = load_model_manifest(Path("models/model_manifest.json"))
        assert manifest.num_classes == 6
        assert manifest.input_width == 512
        assert manifest.input_height == 512
        assert manifest.temperature > 0.0
        assert len(manifest.classes) == 6

    def test_temperature_scaling_softens_overconfident_logits(self) -> None:
        logits = np.array([[[[4.0]], [[1.0]], [[0.0]], [[0.0]], [[0.0]], [[0.0]]]], dtype=np.float32)
        probs_t1 = softmax_temperature_calibrated(logits, temperature=1.0)
        probs_t2 = softmax_temperature_calibrated(logits, temperature=2.0)

        assert np.allclose(probs_t1.sum(axis=1), 1.0, atol=1e-5)
        assert np.allclose(probs_t2.sum(axis=1), 1.0, atol=1e-5)
        # Higher temperature lowers peak confidence (reduces overconfidence)
        assert float(probs_t2[0, 0, 0, 0]) < float(probs_t1[0, 0, 0, 0])


class TestMockInferenceEngine:
    def test_mock_engine_returns_valid_segmentation_output_and_health(self) -> None:
        engine = MockInferenceEngine()
        engine.load()

        rgb = _make_sample_rgb_frame(360, 640)
        out = engine.predict(rgb)

        assert isinstance(out, SegmentationOutput)
        assert out.class_mask.shape == (360, 640)
        assert out.class_mask.dtype == np.uint8
        assert out.confidence_map.shape == (360, 640)
        assert out.confidence_map.dtype == np.float32
        assert int(out.class_mask.max()) <= 5
        assert float(out.confidence_map.min()) >= 0.0
        assert float(out.confidence_map.max()) <= 1.0
        assert out.inference_ms >= 0.0
        assert out.backend_name == "mock"
        assert engine.health()["status"] == "ONLINE"


class TestOnnxInferenceEngine:
    def test_onnx_engine_runs_real_onnxruntime_inference_with_temperature_scaling(
        self, tmp_path: Path
    ) -> None:
        onnx_path = _create_tiny_test_onnx_model(tmp_path / "tiny_galodo.onnx")
        manifest = load_model_manifest(Path("models/model_manifest.json"))

        engine = OnnxInferenceEngine(model_path=onnx_path, manifest=manifest)
        engine.load()

        rgb = _make_sample_rgb_frame(360, 640)
        out = engine.predict(rgb)

        assert out.class_mask.shape == (360, 640)
        assert out.class_mask.dtype == np.uint8
        assert out.confidence_map.shape == (360, 640)
        assert out.confidence_map.dtype == np.float32
        assert out.backend_name in {"onnx-cuda", "onnx-cpu"}
        assert out.inference_ms > 0.0
        assert engine.health()["status"] == "ONLINE"

    def test_onnx_engine_enforces_confidence_threshold_masking(self, tmp_path: Path) -> None:
        from dataclasses import replace

        onnx_path = _create_tiny_test_onnx_model(tmp_path / "tiny_thresh.onnx")
        base_manifest = load_model_manifest(Path("models/model_manifest.json"))
        strict_manifest = replace(base_manifest, confidence_threshold=0.99)

        engine = OnnxInferenceEngine(model_path=onnx_path, manifest=strict_manifest)
        engine.load()

        rgb = _make_sample_rgb_frame(128, 128)
        out = engine.predict(rgb)
        # With an unrealistically strict 0.99 threshold, low-certainty pixels must become background (0)
        assert int(out.class_mask.max()) == 0


class TestHailoAdapterAndFactory:
    def test_hailo_engine_degrades_gracefully_on_windows_without_hailo_platform(
        self, tmp_path: Path
    ) -> None:
        fallback_onnx = _create_tiny_test_onnx_model(tmp_path / "fallback.onnx")
        manifest = load_model_manifest(Path("models/model_manifest.json"))

        engine = HailoInferenceEngine(
            hef_path=tmp_path / "galodo_seg.hef",
            manifest=manifest,
            fallback_onnx_path=fallback_onnx,
        )
        engine.load()

        health = engine.health()
        assert health["status"] == "DEGRADED"
        assert "fallback" in health["detail"].lower()

        rgb = _make_sample_rgb_frame(240, 320)
        out = engine.predict(rgb)
        assert out.class_mask.shape == (240, 320)
        assert out.backend_name in {"onnx-cpu", "onnx-cuda", "mock"}

    def test_factory_switches_backend_transparently_via_settings(self, tmp_path: Path) -> None:
        mock_settings = EdgeSettings(
            _env_file=None,
            inference_backend="mock",
            model_path=tmp_path / "unused.mock",
            model_manifest_path=Path("models/model_manifest.json"),
        )
        mock_engine = create_inference_engine(mock_settings)
        assert isinstance(mock_engine, BaseInferenceEngine)
        assert isinstance(mock_engine, MockInferenceEngine)

        onnx_settings = EdgeSettings(
            _env_file=None,
            inference_backend="onnx",
            model_path=tmp_path / "galodo_seg.onnx",
            model_manifest_path=Path("models/model_manifest.json"),
        )
        onnx_engine = create_inference_engine(onnx_settings)
        assert isinstance(onnx_engine, OnnxInferenceEngine)

        hailo_settings = EdgeSettings(
            _env_file=None,
            inference_backend="hailo",
            model_path=tmp_path / "galodo_seg.hef",
            model_manifest_path=Path("models/model_manifest.json"),
        )
        hailo_engine = create_inference_engine(hailo_settings)
        assert isinstance(hailo_engine, HailoInferenceEngine)

    def test_manifest_includes_enable_clahe_and_onnx_validates_input_shape(self, tmp_path: Path) -> None:
        manifest = load_model_manifest(Path("models/model_manifest.json"))
        assert manifest.enable_clahe is True

        onnx_path = _create_tiny_test_onnx_model(tmp_path / "tiny_galodo.onnx")
        engine = OnnxInferenceEngine(model_path=onnx_path, manifest=manifest)
        engine.load()
        with pytest.raises(ValueError, match="Expected RGB frame"):
            engine.predict(np.zeros((64, 64), dtype=np.uint8))
