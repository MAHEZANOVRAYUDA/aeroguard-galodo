"""Hexagonal Hardware Abstraction Layer (HAL) port for Edge AI semantic segmentation."""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np


@dataclass(frozen=True)
class ModelManifest:
    model_version: str
    architecture: str
    input_width: int
    input_height: int
    input_layout: str
    num_classes: int
    temperature: float
    confidence_threshold: float
    mean: tuple[float, float, float]
    std: tuple[float, float, float]
    classes: tuple[str, ...]
    enable_clahe: bool = True


def load_model_manifest(path: Path | str) -> ModelManifest:
    """Load model version, normalization, and temperature calibration manifest."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    temperature = float(raw.get("temperature", 1.0))
    if temperature <= 0.0:
        raise ValueError(f"Model manifest temperature must be > 0, got {temperature}")
    mean_vals = raw.get("mean", [0.485, 0.456, 0.406])
    std_vals = raw.get("std", [0.229, 0.224, 0.225])
    return ModelManifest(
        model_version=str(raw["model_version"]),
        architecture=str(raw.get("architecture", "unknown")),
        input_width=int(raw["input_width"]),
        input_height=int(raw["input_height"]),
        input_layout=str(raw.get("input_layout", "NCHW")),
        num_classes=int(raw["num_classes"]),
        temperature=temperature,
        confidence_threshold=float(raw.get("confidence_threshold", 0.35)),
        mean=(float(mean_vals[0]), float(mean_vals[1]), float(mean_vals[2])),
        std=(float(std_vals[0]), float(std_vals[1]), float(std_vals[2])),
        classes=tuple(str(c) for c in raw["classes"]),
        enable_clahe=bool(raw.get("enable_clahe", True)),
    )


@dataclass(frozen=True)
class SegmentationOutput:
    class_mask: np.ndarray        # (H, W) uint8 containing class IDs 0..5
    confidence_map: np.ndarray    # (H, W) float32 calibrated via Temperature Scaling
    inference_ms: float           # Pure inference latency (ms)
    backend_name: str             # "onnx-cuda" | "onnx-cpu" | "hailo-8" | "hailo-8l" | "mock"


class BaseInferenceEngine(ABC):
    """Hardware-agnostic interface isolating Laptop ONNX from Raspberry Pi 5 Hailo NPU."""

    @abstractmethod
    def load(self) -> None:
        """Load model into memory/NPU and execute 1x warmup pass."""

    @abstractmethod
    def predict(self, rgb_frame: np.ndarray) -> SegmentationOutput:
        """Run semantic segmentation on an undistorted, CLAHE-normalized RGB frame."""

    @abstractmethod
    def health(self) -> dict[str, Any]:
        """Return backend health status, active provider/device, and optional NPU temperature."""
