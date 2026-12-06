"""Factory for zero-code-change switching between Mock, ONNX (Laptop), and Hailo (RPi 5)."""

from __future__ import annotations

from edge.adapters.inference_hailo import HailoInferenceEngine
from edge.adapters.inference_mock import MockInferenceEngine
from edge.adapters.inference_onnx import OnnxInferenceEngine
from edge.config import EdgeSettings
from edge.ports.inference_port import BaseInferenceEngine, ModelManifest, load_model_manifest


def _default_manifest() -> ModelManifest:
    return ModelManifest(
        model_version="galodo-seg-default",
        architecture="default",
        input_width=512,
        input_height=512,
        input_layout="NCHW",
        num_classes=6,
        temperature=1.0,
        confidence_threshold=0.35,
        mean=(0.485, 0.456, 0.406),
        std=(0.229, 0.224, 0.225),
        classes=(
            "background",
            "normal_water",
            "flood_galodo",
            "landslide_scar",
            "debris_blocked_road",
            "affected_structure",
        ),
    )


def create_inference_engine(settings: EdgeSettings) -> BaseInferenceEngine:
    """Instantiate the configured inference backend based strictly on EdgeSettings."""
    manifest = (
        load_model_manifest(settings.model_manifest_path)
        if settings.model_manifest_path.exists()
        else _default_manifest()
    )

    if settings.inference_backend == "mock":
        return MockInferenceEngine(model_version=manifest.model_version)

    if settings.inference_backend == "onnx":
        return OnnxInferenceEngine(
            model_path=settings.model_path,
            manifest=manifest,
            prefer_cuda=(settings.app_env == "laptop_dev"),
        )

    if settings.inference_backend == "hailo":
        return HailoInferenceEngine(
            hef_path=settings.model_path,
            manifest=manifest,
        )

    raise ValueError(f"Unsupported INFERENCE_BACKEND: '{settings.inference_backend}'")
